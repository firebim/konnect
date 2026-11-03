"""피드백·문의 API와 답 알림(server.md S67, v2-1106 명세 3-8절·4절·5절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다. 팀 메일은 가짜로 바꿔 받은 제목·본문만 본다(바깥에 보내지 않는다)."""

import os
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_api_programs import error, login  # noqa: F401  login은 시험 도구다
from test_notify import box, fake  # noqa: F401  알림함의 programs·대화 셋을 비우는 시험 도구다
from test_tables_account import add_user

from konnect.account import mail, ops
from konnect.core.clock import KST
from konnect.core.tables.account import feedback, users

URL = "/api/feedback"
LATE = datetime(2026, 11, 3, 23, 59, tzinfo=KST)  # 한국 날짜로 11/3의 끝
f = feedback.c


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(mail, "send_team", lambda subject, body: out.append((subject, body)))
    return out


@pytest.fixture
def cli(conn, monkeypatch):
    """운영 명령을 이 시험의 거래에서 돌린다(test_account_ops.py와 같다)."""
    monkeypatch.setenv("OPS_DATABASE_URL", os.environ["DATABASE_URL"])
    monkeypatch.setattr(ops, "ops_session", lambda: Session(bind=conn, join_transaction_mode="create_savepoint"))
    return ops.main


def post(client, uid, kind="inquiry", body="학회 랭킹은 언제 바뀌나요?"):
    return client.post(URL, params={"me_id": uid}, json={"kind": kind, "body": body})


def rows(conn, uid):
    return conn.execute(select(f.id, f.kind, f.body, f.created_at, f.answer).where(f.user_id == uid).order_by(f.id)).all()


@pytest.mark.parametrize("role", ["student", "alumni"])
@pytest.mark.parametrize("kind, word", [("inquiry", "문의"), ("feedback", "피드백")])
def test_saved_and_team_mail_has_number_only(conn, client, login, fake_clock, sent, role, kind, word):
    uid = add_user(conn, role=role, name="김민지")
    login(uid)
    r = post(client, uid, kind, "  학회 랭킹은\n언제 바뀌나요?  ")
    assert r.status_code == 201
    fid = r.json()["id"]
    assert r.json() == {"id": fid}
    assert rows(conn, uid) == [(fid, kind, "학회 랭킹은\n언제 바뀌나요?", fake_clock.now, None)]  # 앞뒤 공백만 지운다
    # 내용·이름은 메일에 넣지 않는다(3-8절, 신고 메일과 같다)
    assert sent == [(f"[Konnect] {word} {fid}번 접수", "내용은 DB에서 확인해 주세요.")]


def test_1000_chars(conn, client, login, sent):
    uid = add_user(conn)
    login(uid)
    assert post(client, uid, body="가" * 1000).status_code == 201


def test_mail_failure_still_201(conn, client, login, monkeypatch, caplog):
    def fail(subject, body):
        raise mail.MailError("SMTPServerDisconnected")

    monkeypatch.setattr(mail, "send_team", fail)
    uid = add_user(conn)
    login(uid)
    r = post(client, uid)
    assert r.status_code == 201
    assert [x.id for x in rows(conn, uid)] == [r.json()["id"]]
    assert "피드백 메일을 보내지 못했다" in caplog.text


def test_20_a_day_by_korean_date(conn, client, login, fake_clock, sent):
    uid = add_user(conn)
    login(uid)
    fake_clock.now = LATE
    before = LATE - timedelta(days=1)  # 어제 보낸 것은 세지 않는다
    today = datetime(2026, 11, 3, tzinfo=KST)  # 한국 0시. UTC로는 11/2이다
    conn.execute(feedback.insert(), [{"user_id": uid, "kind": "feedback", "body": "어제", "created_at": before}])
    conn.execute(feedback.insert(), [{"user_id": uid, "kind": "feedback", "body": "오늘", "created_at": today}] * 19)
    assert post(client, uid).status_code == 201  # 오늘 20번째
    error(post(client, uid), 429, "too_many")
    assert len(rows(conn, uid)) == 21  # 넘긴 것은 저장하지 않는다
    assert len(sent) == 1
    other = add_user(conn, email="s67apitest02@gmail.com")  # 다른 사람은 따로 센다
    login(other)
    assert post(client, other).status_code == 201
    login(uid)
    fake_clock.now = LATE + timedelta(minutes=1)  # 한국 날짜가 바뀌면 다시 보낼 수 있다
    assert post(client, uid).status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "bug", "body": "본문"},
        {"kind": "inquiry", "body": ""},
        {"kind": "inquiry", "body": " \n "},  # 공백을 지우면 빈 글
        {"kind": "inquiry", "body": "가" * 1001},
        {"kind": "inquiry", "body": "가\x00나"},  # PostgreSQL이 받지 않아 500이 된다
        {"kind": "inquiry"},
        {"body": "본문"},
        {"kind": "inquiry", "body": "본문", "name": "김민지"},
        {"kind": "inquiry", "body": 5},
    ],
)
def test_bad_body_422(conn, client, login, sent, body):
    uid = add_user(conn)
    login(uid)
    assert client.post(URL, params={"me_id": uid}, json=body).status_code == 422
    assert rows(conn, uid) == []
    assert sent == []


@pytest.mark.parametrize("params", [{}, {"me_id": "abc"}])
def test_me_id_missing_422(conn, client, login, sent, params):
    uid = add_user(conn)
    login(uid)
    assert client.post(URL, params=params, json={"kind": "inquiry", "body": "본문"}).status_code == 422
    assert rows(conn, uid) == []


def test_other_account_409_and_nothing_saved(conn, client, login, sent):
    uid = add_user(conn)
    other = add_user(conn, email="s67apitest02@gmail.com")
    login(uid)
    error(post(client, other), 409, "account_changed")
    assert rows(conn, uid) == rows(conn, other) == []
    assert sent == []


def test_needs_login(client, sent, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    error(post(client, 1), 401, "not_logged_in")


def test_withdrawn_before_save_401(conn, client, login, sent):
    uid = add_user(conn)
    login(uid)
    conn.execute(users.delete().where(users.c.id == uid))  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
    error(post(client, uid), 401, "not_logged_in")
    assert sent == []


@pytest.mark.parametrize("role", ["student", "alumni"])
@pytest.mark.parametrize("kind, title", [("inquiry", "문의에 답했어요"), ("feedback", "의견에 답했어요")])
def test_reply_becomes_alert(conn, client, login, sent, cli, fake, box, fake_clock, role, kind, title):
    uid = add_user(conn, role=role)
    login(uid)
    fid = post(client, uid, kind).json()["id"]
    unanswered = post(client, uid).json()["id"]  # 답이 없는 것은 알림이 아니다
    assert client.get("/api/alerts").json() == {"items": []}
    fake_clock.now += timedelta(hours=1)
    cli(["feedback-reply", str(fid), "  다음 학기 첫날에 바뀌어요.  "])
    assert conn.execute(select(f.answer, f.answered_at).where(f.id == fid)).one() == ("다음 학기 첫날에 바뀌어요.", fake_clock.now)
    assert conn.execute(select(f.answer).where(f.id == unanswered)).scalar() is None
    item = {
        "key": f"feedback:{fid}", "kind": "feedback", "label": "피드백·문의", "title": title, "sub": "다음 학기 첫날에 바뀌어요.",
        "category": None, "at": fake_clock.now.isoformat(), "read": False, "link": None,  # 누르면 갈 곳이 없다
    }
    assert client.get("/api/alerts").json() == {"items": [item]}
    r = client.post("/api/alerts/read", json={"me_id": uid, "key": f"feedback:{fid}"})
    assert (r.status_code, r.content) == (204, b"")
    assert client.get("/api/alerts").json() == {"items": [item | {"read": True}]}
    other = add_user(conn, email="s67apitest02@gmail.com")  # 남의 답은 보이지 않는다
    login(other)
    assert client.get("/api/alerts").json() == {"items": []}


def test_reply_again_is_unread(conn, client, login, sent, cli, fake, box, fake_clock):
    # 답을 고치면 온 시각이 바뀐 새 알림이다. 읽음 줄이 옛 시각으로 남으면 반복 작업이 그 시각으로 지운 뒤 안 읽음으로 돌아간다
    uid = add_user(conn)
    login(uid)
    fid = post(client, uid).json()["id"]
    cli(["feedback-reply", str(fid), "첫 답"])
    client.post("/api/alerts/read", json={"me_id": uid, "key": f"feedback:{fid}"})
    fake_clock.now += timedelta(days=1)
    cli(["feedback-reply", str(fid), "고친 답"])
    got = client.get("/api/alerts").json()["items"]
    assert [(x["sub"], x["at"], x["read"]) for x in got] == [("고친 답", fake_clock.now.isoformat(), False)]
    client.post("/api/alerts/read", json={"me_id": uid, "key": f"feedback:{fid}"})
    assert client.get("/api/alerts").json()["items"][0]["read"] is True


def test_reply_alert_30_days(conn, client, login, sent, cli, fake, box, fake_clock):
    uid = add_user(conn)
    login(uid)
    fid = post(client, uid).json()["id"]
    cli(["feedback-reply", str(fid), "답"])
    fake_clock.now += timedelta(days=30)  # 반복 작업이 지우는 경계(alerts.KEEP)와 같다
    assert [x["key"] for x in client.get("/api/alerts").json()["items"]] == [f"feedback:{fid}"]
    fake_clock.now += timedelta(seconds=1)
    assert client.get("/api/alerts").json() == {"items": []}


def test_reply_refused(conn, cli, fake_clock):
    uid = add_user(conn)
    fid = conn.scalar(feedback.insert().values(user_id=uid, kind="inquiry", body="본문", created_at=fake_clock.now).returning(f.id))
    with pytest.raises(SystemExit, match="no_feedback"):
        cli(["feedback-reply", str(fid + 1000), "답"])
    for answer in ("가" * 501, "  "):  # 500자까지, 빈 답은 받지 않는다
        with pytest.raises(SystemExit):
            cli(["feedback-reply", str(fid), answer])
    assert conn.execute(select(f.answer, f.answered_at).where(f.id == fid)).one() == (None, None)
    cli(["feedback-reply", str(fid), "가" * 500])
    assert conn.scalar(select(f.answer).where(f.id == fid)) == "가" * 500
