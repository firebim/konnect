"""운영 일 줄과 시험 계정 지우기(server.md S30, account 명세 5-1·2-2·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, text
from sqlalchemy.orm import Session
from test_account_delete import ALERT, GONE, forgot, left, provide, requests, with_rows  # noqa: F401  forgot은 시험 도구다
from test_api_signup import fake_keys  # noqa: F401  시험 도구다
from test_tables_account import USER

from konnect.account import mail, ops
from konnect.api.deps import Conn
from konnect.api.main import app
from konnect.core.clock import KST
from konnect.core.tables.account import account_warnings, login_codes, ops_queue, termination_notices, users

OPEN = datetime(2026, 10, 26, tzinfo=KST)
q = ops_queue.c


@pytest.fixture(autouse=True)
def opened(fake_keys, monkeypatch, conn):  # noqa: F811  fake_keys 뒤에 연 시각을 바꾼다
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2026-10-26T00:00:00+09:00")
    conn.execute(ops_queue.delete())


@pytest.fixture
def alerts(monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "send_team", lambda subject, body: sent.append((subject, body)))
    return sent


def queue(conn, action="purge-test-accounts", **values):
    return conn.scalar(ops_queue.insert().values(action=action, **values).returning(q.id))


def rows(conn):
    return conn.execute(select(q.action, q.error).order_by(q.id)).all()


def add_code(conn, now):
    conn.execute(login_codes.insert().values(
        email_key="0" * 64, code_hash="1" * 64, code_expires_at=now + timedelta(minutes=5), sent_at=now, wrong_count=0,
    ))


@pytest.mark.parametrize("send", [lambda c: c.get("/api/me"), lambda c: c.post("/api/auth/logout", json={})],
                         ids=["me", "auth"])
def test_purge_test_accounts(conn, client, fake_clock, alerts, forgot, send):  # noqa: F811
    # 가짜 시계는 10/26 9시다. 0시를 넘겨 처리돼도 10/26 전에 만든 시험 계정만 지운다(S30 보안 재리뷰)
    test = with_rows(conn, email="s30opstest01@gmail.com", created_at=OPEN - timedelta(seconds=1))
    real = with_rows(conn, email="s30opstest02@gmail.com", created_at=OPEN)
    add_code(conn, fake_clock.now)
    queue(conn)
    assert send(client).status_code in (204, 401)
    assert left(conn, test) == GONE
    assert left(conn, real) == {"users": 1, "consents": 1, "sessions": 1}
    assert forgot == [(test, True, None, True)]  # 리뷰도 '탈퇴한 사용자'로 남기지 않는다(delete_reviews)
    assert conn.scalar(select(func.count()).select_from(login_codes)) == 0
    assert rows(conn) == [] and alerts == []


@pytest.mark.parametrize("value", ["2026-11-01T00:00:00+09:00", "2000-01-01T00:00:00+09:00"], ids=["late", "example"])
def test_purge_refuses_other_open_at(conn, client, fake_clock, alerts, monkeypatch, value):
    # 늦은 값이면 실제 계정이 지워지고, 예시 값이면 아무것도 지우지 않고 줄만 사라지므로 지우지 않는다(S30 리뷰)
    monkeypatch.setenv("SIGNUP_OPEN_AT", value)
    uid = with_rows(conn, email="s30opstest01@gmail.com", created_at=OPEN - timedelta(days=1))
    add_code(conn, fake_clock.now)
    queue(conn)
    client.get("/api/me")
    assert rows(conn) == [("purge-test-accounts", "OpenAtChanged")] and len(alerts) == 1
    assert left(conn, uid) == {"users": 1, "consents": 1, "sessions": 1}
    assert conn.scalar(select(func.count()).select_from(login_codes)) == 1


def test_purge_deletes_codes_before_locking_users(conn):
    # 인증 확인(login_codes → users)과 같은 순서로 잠가 서로 기다리다 교착하지 않는다(S30 보안 리뷰)
    with_rows(conn, email="s30opstest01@gmail.com", created_at=OPEN - timedelta(days=1))
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    ops.purge_test_accounts(conn, None, {})
    codes = next(i for i, sql in enumerate(sqls) if sql.startswith("DELETE FROM login_codes"))
    lock = next(i for i, sql in enumerate(sqls) if "FROM users" in sql and "FOR UPDATE" in sql)
    assert codes < lock


def test_purge_alerts_destruction_after_commit(conn, client, fake_clock, alerts):
    # 운영 일이 올린 파기 요청도 거래를 확정한 뒤 알린다(5-3절). 해지(S32)도 같은 길이다
    uid = with_rows(conn, email="s30opstest01@gmail.com", created_at=OPEN - timedelta(seconds=1), role="alumni", name="김선배", adm_year=2015)
    provide(conn, uid)
    queue(conn)
    client.get("/api/me")
    assert rows(conn) == [] and len(requests(conn)) == 1
    assert [subject for subject, _ in alerts] == [ALERT.format(1)]


def test_other_requests_do_not_run_queue(conn, client, fake_clock, alerts):
    queue(conn)
    client.get("/api/health")
    assert rows(conn) == [("purge-test-accounts", None)]


def test_failure_keeps_row_and_alerts_once(conn, client, fake_clock, alerts, monkeypatch):
    calls = []

    def boom(s, email, args):
        calls.append(email)
        s.execute(ops_queue.update().values(args={"half": "done"}))  # 실패하면 처리한 것은 되돌린다
        raise ValueError("s30opstest01@gmail.com")  # 예외 글에는 이메일이 있을 수 있다

    monkeypatch.setitem(ops.ACTIONS, "purge-test-accounts", boom)
    qid = queue(conn)
    client.get("/api/me")
    assert rows(conn) == [("purge-test-accounts", "ValueError")]
    assert conn.scalar(select(q.args)) == {}
    assert len(alerts) == 1 and f"{qid}번" in alerts[0][1] and "ValueError" in alerts[0][1]
    assert "NULL로 비우면" in alerts[0][1]  # 빈 글자('')로 비우면 다시 처리하지 않는다(S30 보안 리뷰)
    assert "s30opstest01" not in str(alerts)

    client.get("/api/me")  # error가 있는 줄은 다시 처리하지 않고 알림도 다시 보내지 않는다
    assert len(calls) == 1 and len(alerts) == 1

    monkeypatch.setitem(ops.ACTIONS, "purge-test-accounts", ops.purge_test_accounts)  # 원인을 고치고
    conn.execute(ops_queue.update().values(error=None))  # error를 비우면 다시 처리한다
    client.get("/api/me")
    assert rows(conn) == [] and len(alerts) == 1


def test_db_error_keeps_only_kind(conn, client, fake_clock, alerts, monkeypatch, caplog):
    # DB 오류의 DETAIL에는 줄의 값(이메일)이 그대로 있다. error·알림·기록에는 종류·SQLSTATE·제약 이름만 넣는다(S5 리뷰)
    def bad(s, email, args):
        s.execute(users.insert().values(**USER | {"email": "s30.secret@kookmin.ac.kr"}))

    monkeypatch.setitem(ops.ACTIONS, "purge-test-accounts", bad)
    queue(conn)
    client.get("/api/me")  # SAVEPOINT를 되돌려 깨진 거래가 아니라 error를 적을 수 있다
    assert rows(conn) == [("purge-test-accounts", "CheckViolation sqlstate=23514 제약=ck_users_email")]
    assert "secret" not in str(alerts) + caplog.text


def test_email_is_normalized_and_s32_actions_wait(conn, client, fake_clock, alerts, monkeypatch):
    seen = []
    monkeypatch.setitem(ops.ACTIONS, "fix-department", lambda s, email, args: seen.append((email, args)))
    queue(conn, "fix-department", email=" S30.OpsTest01+x@Gmail.com ", args={"department": "경영정보학부"})
    queue(conn, "terminate", email="s30opstest01")
    client.get("/api/me")
    assert seen == [("s30opstest01@gmail.com", {"department": "경영정보학부"})]  # 사람이 적은 주소를 정리해 넘긴다
    assert rows(conn) == [("terminate", "NotImplementedError")]  # 해지·이의 결과·학과 고치기는 S32가 더한다


def test_bad_email_fails_row(conn, client, fake_clock, alerts, monkeypatch):
    monkeypatch.setitem(ops.ACTIONS, "terminate", lambda s, email, args: None)
    queue(conn, "terminate", email="s30opstest01@kookmin.ac.kr")
    client.get("/api/me")
    assert rows(conn) == [("terminate", "EmailError")]


def test_alert_failure_is_logged(conn, client, fake_clock, monkeypatch, caplog):
    def fail(subject, body):
        raise mail.MailError("SMTPAuthenticationError 535")

    monkeypatch.setattr(mail, "send_team", fail)
    queue(conn, "terminate")
    assert client.get("/api/me").status_code == 401  # 요청은 그대로 이어진다
    assert rows(conn) == [("terminate", "NotImplementedError")] and "알림을 보내지 못했다" in caplog.text


# 진짜 app과 같은 처리기에 운영 일 의존성만 붙인 시험용 앱. 진짜 app에 경로를 붙이지 않는다(S9).
probe = FastAPI(dependencies=[Depends(ops.run_queue)], exception_handlers=app.exception_handlers)


@probe.post("/boom")
def boom(session: Conn):
    session.execute(text("SELECT 1"))
    raise RuntimeError("예상 밖 예외")


def test_committed_apart_from_request(conn, fake_clock, alerts):
    uid = with_rows(conn, email="s30opstest01@gmail.com", created_at=OPEN - timedelta(days=1))
    queue(conn)
    r = TestClient(probe, raise_server_exceptions=False).post("/boom")
    assert r.status_code == 500  # 요청은 되돌려져도 처리는 남는다
    assert left(conn, uid) == GONE and rows(conn) == []


def test_skips_row_locked_by_other_request(engine, conn, alerts, caplog):
    # 다른 요청이 처리 중인 줄은 기다리지도 다시 처리하지도 않는다. 다른 연결이 그 줄을 보려면 확정해야 해서 끝나면 지운다.
    with engine.connect() as other:
        qid = other.scalar(ops_queue.insert().values(action="terminate").returning(q.id))
        other.commit()
        try:
            other.execute(select(q.id).where(q.id == qid).with_for_update())
            conn.execute(text("SET lock_timeout = '1s'"))  # 기다리는 코드면 멈추지 않고 오류로 드러나게 한다
            ops.run_queue()
            other.rollback()
            assert other.scalar(select(q.error).where(q.id == qid)) is None
            assert alerts == [] and "DB 오류" not in caplog.text
        finally:
            other.rollback()
            other.execute(ops_queue.delete().where(q.id == qid))
            other.commit()


# 운영 명령(S34). 이사 뒤 교수님 서버에서 자기 운영 파일로 `python -m konnect.account.ops <명령>`을 돌린다(5-1절).
BACKEND = Path(__file__).parents[1]
EMAIL = "s34opstest01@gmail.com"
w, n = account_warnings.c, termination_notices.c


@pytest.fixture
def cli(conn, monkeypatch):
    """운영 명령을 이 시험의 거래에서 돌린다. 명령이 확정해도 SAVEPOINT라 시험이 끝나면 남지 않는다."""
    monkeypatch.setenv("OPS_DATABASE_URL", os.environ["DATABASE_URL"])
    monkeypatch.setattr(ops, "ops_session", lambda: Session(bind=conn, join_transaction_mode="create_savepoint"))
    return ops.main


def test_warn_shows_earlier_count(conn, cli, capsys, fake_clock):
    uid = with_rows(conn, email=EMAIL)
    cli(["warn", "--email", " S34.OpsTest01+x@Gmail.com ", "--reason", "욕설"])  # 4-1절대로 정리해 찾는다
    assert "앞 경고 0번" in capsys.readouterr().out
    cli(["warn", "--email", "s34opstest01", "--reason", "다시 욕설"])
    assert "앞 경고 1번" in capsys.readouterr().out
    assert conn.execute(select(w.reason, w.warned_at).where(w.user_id == uid).order_by(w.id)).all() == [
        ("욕설", fake_clock.now), ("다시 욕설", fake_clock.now)]


def test_notify_termination(conn, cli, fake_clock):
    uid = with_rows(conn, email=EMAIL)
    cli(["notify-termination", "--email", EMAIL, "--reason", "다시 욕설"])
    fake_clock.now += timedelta(days=1)
    with pytest.raises(SystemExit, match="already_notified"):  # 덮어쓰면 이의 기간이 다시 시작된다
        cli(["notify-termination", "--email", EMAIL, "--reason", "또 욕설"])
    assert conn.execute(select(n.reason, n.notified_at, n.objection_at).where(n.user_id == uid)).all() == [
        ("다시 욕설", fake_clock.now - timedelta(days=1), None)]


def test_record_objection(conn, cli, fake_clock):
    uid = with_rows(conn, email=EMAIL)
    with pytest.raises(SystemExit, match="no_notice"):
        cli(["record-objection", "--email", EMAIL])
    cli(["notify-termination", "--email", EMAIL, "--reason", "다시 욕설"])
    fake_clock.now += timedelta(days=2)
    cli(["record-objection", "--email", EMAIL])
    first = fake_clock.now
    fake_clock.now += timedelta(days=1)
    with pytest.raises(SystemExit, match="already_objected"):  # 처음 받은 일시를 남긴다
        cli(["record-objection", "--email", EMAIL])
    assert conn.scalar(select(n.objection_at).where(n.user_id == uid)) == first


@pytest.mark.parametrize("argv", [["warn", "--reason", "욕설"], ["notify-termination", "--reason", "욕설"], ["record-objection"]])
def test_no_user_writes_nothing(conn, cli, fake_clock, argv):
    with pytest.raises(SystemExit, match="no_user"):
        cli([*argv, "--email", EMAIL])
    assert conn.scalar(select(func.count()).select_from(account_warnings).where(w.reason == "욕설")) == 0


def test_bad_email_stops(cli, fake_clock):
    with pytest.raises(SystemExit, match="email_kookmin"):
        cli(["warn", "--email", "s34opstest01@kookmin.ac.kr", "--reason", "욕설"])


def test_missing_value_stops_before_db(cli, monkeypatch):
    monkeypatch.delenv("OPS_DATABASE_URL")
    monkeypatch.setattr(ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    with pytest.raises(SystemExit, match="OPS_DATABASE_URL"):
        cli(["warn", "--email", EMAIL, "--reason", "욕설"])


def test_runs_without_service_values():
    # 운영 파일에는 자기 DB 계정만 있다. 서비스 키와 서비스 DATABASE_URL 없이 DB까지 가서 '없는 사람'으로 멈추는지 본다
    service = {"DATABASE_URL", "AUTH_SECRET", "EMAIL_HASH_KEY", "APP_URL", "SMTP_HOST", "SMTP_PASSWORD", "TEAM_GMAIL"}
    env = {k: v for k, v in os.environ.items() if k not in service}
    env |= {"OPS_DATABASE_URL": os.environ["DATABASE_URL"], "PYTHONIOENCODING": "utf-8"}  # 자식의 오류 글을 UTF-8로 읽는다
    cmd = [sys.executable, "-m", "konnect.account.ops", "warn", "--email", "s34nobody01", "--reason", "욕설"]
    r = subprocess.run(cmd, cwd=BACKEND, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1 and "no_user" in r.stderr, r.stderr
