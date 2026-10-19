# 인증번호 메일 사본 지우기(account 명세 4-2절, 작업 목록 server.md S8 ②) 시험.
# 가짜 imaplib.IMAP4_SSL만 쓰고 메일 서버에 연결하지 않는다. 표시(mail_cleanup)는 개발용 DB에서 시험마다 되돌린다.
import imaplib
import ssl
from datetime import timedelta
from email.header import Header

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.exc import TimeoutError as PoolTimeout

from konnect.account import mail
from konnect.api.deps import Conn
from konnect.api.main import app
from konnect.core import db
from konnect.core.tables.account import mail_cleanup

CODE_MAIL = "[Konnect] 인증번호 482913"
ALERT = "[Konnect] 인증번호 메일 사본 지우기 실패"
# Gmail 한국어 설정처럼 이름이 바뀐 폴더. 이름이 아니라 특수 용도 표시로 찾아야 한다.
SENT, TRASH = '"[Gmail]/&vPSwuNO4ycDVaA-"', '"[Gmail]/&1zTJwNG1-"'


class FakeImap:
    """가짜 imaplib.IMAP4_SSL. boxes는 폴더 이름 → {UID: 제목}, fail은 연결할 때 낼 예외다."""

    boxes, fail, tries, next_uid = {}, None, 0, 100

    def __init__(self, host, port=993, *, ssl_context=None, timeout=None):
        FakeImap.tries += 1
        self.args = (host, port, ssl_context, timeout)
        if FakeImap.fail:
            raise FakeImap.fail

    def login(self, user, password):
        return "OK", [b"ok"]

    def list(self):
        return "OK", [
            b'(\\HasNoChildren) "/" "INBOX"',
            b'(\\HasNoChildren \\Sent) "/" ' + SENT.encode(),
            b'(\\All \\HasNoChildren) "/" "[Gmail]/&yATMtLz0rQDVaA-"',
            b'(\\HasNoChildren \\Trash) "/" ' + TRASH.encode(),
        ]

    def select(self, box):
        self.box = FakeImap.boxes[box]
        return "OK", [str(len(self.box)).encode()]

    def uid(self, command, *args):
        box = self.box
        if command == "SEARCH":  # Gmail처럼 부분 일치. 정확한 기준은 코드가 거른다
            assert args == ("SUBJECT", "Konnect")
            return "OK", [" ".join(str(u) for u, s in box.items() if "Konnect" in s).encode()]
        uids = [int(u) for u in args[0].split(",")]
        if command == "FETCH":
            data = []
            for n, u in enumerate(uids, 1):
                head = f"{n} (UID {u} BODY[HEADER.FIELDS (SUBJECT)] {{40}}".encode()
                data += [(head, f"Subject: {Header(box[u], 'utf-8').encode()}\r\n\r\n".encode()), b")"]
            return "OK", data
        if command == "MOVE":
            for u in uids:
                FakeImap.next_uid += 1
                FakeImap.boxes[args[1]][FakeImap.next_uid] = box.pop(u)
        elif command == "STORE":
            assert args[1:] == ("+FLAGS.SILENT", r"(\Deleted)")
            self.deleted = uids
        elif command == "EXPUNGE":
            assert uids == self.deleted  # 표시한 우리 메일만 지운다
            for u in uids:
                del box[u]
        return "OK", [None]

    def logout(self):
        return "BYE", [b""]


@pytest.fixture(autouse=True)
def fake_imap(monkeypatch, conn, fake_clock):
    FakeImap.boxes = {SENT: {1: CODE_MAIL, 2: ALERT, 3: "Konnect 회의록"}, TRASH: {7: "[Konnect] 인증번호 111111", 8: "다른 메일"}}
    FakeImap.fail, FakeImap.tries = None, 0
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeImap)
    for name, value in {"SMTP_HOST": "smtp.example.com", "IMAP_HOST": "imap.example.com", "COOKIE_SECURE": "1",
                        "SMTP_USER": "team@example.com", "SMTP_PASSWORD": "fake-app-password"}.items():
        monkeypatch.setenv(name, value)
    conn.execute(delete(mail_cleanup))


@pytest.fixture
def alerts(monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "send_team", lambda subject, body: sent.append((subject, body)))
    return sent


def marks(conn):
    return conn.execute(select(func.count()).select_from(mail_cleanup)).scalar_one()


def test_moves_to_trash_and_deletes(conn, alerts):
    mail.clean_copies()
    # 인증번호 메일만 휴지통으로 옮겨 지운다. 실패 알림과 다른 메일은 둔다. 휴지통에 남은 지난 사본도 지운다.
    assert FakeImap.boxes == {SENT: {2: ALERT, 3: "Konnect 회의록"}, TRASH: {8: "다른 메일"}}
    assert marks(conn) == 0 and alerts == []


def test_deletes_as_many_oldest_marks_as_copies(conn, fake_clock, alerts):
    # 다른 메일의 표시가 먼저 있는데 이번에 1통만 지웠으면 가장 오래된 표시 하나만 지운다(못 본 메일의 표시는 남긴다)
    older = fake_clock.now - timedelta(minutes=1)
    conn.execute(insert(mail_cleanup).values(since=older, last_try_at=older, alerted=False))
    FakeImap.boxes[TRASH] = {8: "다른 메일"}
    mail.clean_copies()
    assert conn.execute(select(mail_cleanup.c.since)).scalars().all() == [fake_clock.now]


@pytest.mark.parametrize(("fail", "sent_alerts"), [(None, []), (OSError("연결 안 됨"), [ALERT])])
def test_db_timeout_still_cleans(monkeypatch, conn, alerts, caplog, fail, sent_alerts):
    # 연결 묶음 대기 초과로 표시를 적지 못해도 예외 없이 지우기는 해 보고, 실패하면 알린다
    real, calls = db.open_session, []

    def first_times_out():
        calls.append(1)
        if len(calls) == 1:
            raise PoolTimeout("QueuePool limit")
        return real()

    monkeypatch.setattr(db, "open_session", first_times_out)
    FakeImap.fail = fail
    mail.clean_copies()
    assert FakeImap.tries == 1 and "TimeoutError" in caplog.text
    assert [s for s, _ in alerts] == sent_alerts
    if fail is None:
        assert CODE_MAIL not in FakeImap.boxes[SENT].values()


def test_retry_db_timeout_does_not_raise(monkeypatch):
    def timeout():
        raise PoolTimeout("QueuePool limit")

    monkeypatch.setattr(db, "open_session", timeout)
    mail.retry_cleanup()  # 요청은 그대로 이어진다


def test_connects_with_verified_tls(monkeypatch, alerts):
    seen = []
    monkeypatch.setattr(FakeImap, "logout", lambda self: seen.append(self.args))
    mail.clean_copies()
    host, port, context, timeout = seen[0]
    assert (host, port, timeout) == ("imap.example.com", 993, mail.TIMEOUT)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


def test_failure_marks_alerts_once_and_retries(conn, client, fake_clock, alerts, caplog):
    FakeImap.fail = imaplib.IMAP4.error("LOGIN failed team@example.com")
    mail.clean_copies()  # 예외를 내지 않는다(보내기는 성공)
    assert marks(conn) == 1 and [s for s, _ in alerts] == [ALERT]
    fake_clock.now += timedelta(minutes=1)
    mail.clean_copies()  # 다음 메일도 실패: 표시는 늘고 알림은 다시 가지 않는다
    assert marks(conn) == 2 and len(alerts) == 1
    assert "team@example.com" not in caplog.text and "482913" not in caplog.text

    fake_clock.now += timedelta(minutes=9)
    client.get("/api/health")  # 10분이 지나지 않아 다시 해 보지 않는다
    assert FakeImap.tries == 2

    FakeImap.fail = None
    fake_clock.now += timedelta(minutes=1)
    assert client.get("/api/health").status_code == 200  # 다음 요청 때 다시 지운다
    assert FakeImap.tries == 3 and marks(conn) == 0
    assert CODE_MAIL not in FakeImap.boxes[SENT].values()


def test_alert_failure_alerts_next_time(monkeypatch, conn, fake_clock, alerts):
    FakeImap.fail = OSError("연결 안 됨")

    def broken(subject, body):
        raise mail.MailError("SMTPException")

    monkeypatch.setattr(mail, "send_team", broken)
    mail.clean_copies()
    monkeypatch.setattr(mail, "send_team", lambda subject, body: alerts.append(subject))
    fake_clock.now += timedelta(minutes=1)
    mail.clean_copies()
    assert alerts == [ALERT] and marks(conn) == 2


def test_zero_copies_keeps_mark_then_gives_up(conn, client, fake_clock, alerts, caplog):
    FakeImap.boxes[SENT], FakeImap.boxes[TRASH] = {}, {}
    mail.clean_copies()
    assert marks(conn) == 1 and alerts == []  # 0통은 성공이 아니다. 사본이 늦게 생길 수 있다

    fake_clock.now += timedelta(minutes=10)
    client.get("/api/health")
    assert FakeImap.tries == 2 and marks(conn) == 1

    fake_clock.now += timedelta(days=1)
    client.get("/api/health")  # 보낸 지 1일이 지나도 0통이면 표시를 지우고 기록한다
    assert marks(conn) == 0 and "0통" in caplog.text


def test_retry_does_not_wait_for_lock(engine, conn, fake_clock, caplog):
    # 다른 거래가 표시를 고치는 중이면 요청은 잠금을 기다리지 않고 건너뛴다(모든 API 요청이 이 길을 지난다)
    old = fake_clock.now - timedelta(minutes=10)
    conn.execute(insert(mail_cleanup).values(since=old, last_try_at=old, alerted=False))
    conn.execute(text("SET lock_timeout = '1s'"))  # 기다리는 코드면 멈추지 않고 오류로 드러나게 한다
    with engine.connect() as other, other.begin():
        other.execute(select(func.pg_advisory_xact_lock(mail.LOCK)))
        mail.retry_cleanup()
    assert FakeImap.tries == 0 and "DB 오류" not in caplog.text


def test_dev_pc_without_smtp_does_nothing(monkeypatch, conn):
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("COOKIE_SECURE", "0")
    mail.clean_copies()  # 메일 대신 찍었으니 지울 사본이 없다
    assert FakeImap.tries == 0 and marks(conn) == 0


# 진짜 app과 같은 앱 전체 의존성을 쓰는 시험용 앱. 진짜 app에 경로를 붙이지 않는다(S9).
probe = FastAPI(dependencies=app.router.dependencies, exception_handlers=app.exception_handlers)


@probe.post("/boom")
def boom(session: Conn):
    session.execute(text("SELECT 1"))
    raise RuntimeError("예상 밖 예외")


def test_retry_is_committed_apart_from_request(conn, fake_clock, alerts):
    FakeImap.fail = OSError("연결 안 됨")
    mail.clean_copies()
    FakeImap.fail = None
    fake_clock.now += timedelta(minutes=10)
    r = TestClient(probe, raise_server_exceptions=False).post("/boom")
    assert r.status_code == 500  # 요청은 되돌려져도 다시 지운 결과는 남는다
    assert FakeImap.tries == 2 and marks(conn) == 0
