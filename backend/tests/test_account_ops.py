"""운영 일 줄과 시험 계정 지우기, 해지·이의 결과·학과 고치기(server.md S30·S32, account 명세 5-1·2-2·10절).
개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from test_account_delete import (  # noqa: F401  forgot은 시험 도구다
    ALERT,
    GONE,
    NOTIFIED,
    SENT_TO,
    count,
    forgot,
    holds,
    left,
    noticed,
    provide,
    records,
    requests,
    with_rows,
)
from test_account_alumni_files import add_file, folder  # noqa: F401  folder는 시험 도구다
from test_api_signup import EMAIL, fake_keys  # noqa: F401  시험 도구다
from test_community_chat import ask, say
from test_community_groups import REVIEW
from test_tables_account import AT, USER, add_user
from test_tables_notices import add_notice, board  # noqa: F401  board는 시험 도구다

from konnect.account import mail, ops, profile
from konnect.account.delete import delete_user
from konnect.api.deps import Conn
from konnect.api.main import app
from konnect.community import forget
from konnect.core.clock import KST
from konnect.core.tables.account import (
    account_warnings,
    alumni_provisions,
    consents,
    destruction_requests,
    login_codes,
    objection_holds,
    ops_queue,
    termination_notices,
    termination_records,
    users,
)
from konnect.core.tables.community import chat_requests, report_holds, reports, review_proofs, reviews

OPEN = datetime(2026, 10, 27, tzinfo=KST)
q = ops_queue.c


@pytest.fixture(autouse=True)
def opened(fake_keys, monkeypatch, conn):  # noqa: F811  fake_keys 뒤에 연 시각을 바꾼다
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2026-10-27T00:00:00+09:00")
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


def test_purge_leaves_no_community_rows(conn, fake_clock, board):
    # 진짜 community 모듈로: 시험 계정의 리뷰·대화가 '탈퇴한 사용자'로도 남지 않는다(S30 'community가 생기면', S53).
    # 처리 전 신고가 있어도 신고한 시험 계정이 함께 지워져 대화도 지워진다
    a, b = (with_rows(conn, email=f"s53purge0{n}@gmail.com", created_at=OPEN - timedelta(days=1)) for n in (1, 2))
    rid = conn.scalar(reviews.insert().values(REVIEW | {"user_id": a, "program_id": add_notice(conn)}).returning(reviews.c.id))
    talk = ask(conn, a, b, None, status="accepted")
    say(conn, talk, "from", "질문", hidden_at=AT)
    say(conn, talk, "to", "답")
    conn.execute(reports.insert().values(kind="chat", request_id=talk, reporter_id=b, created_at=AT))
    ops.purge_test_accounts(conn, None, {})
    assert conn.scalar(select(func.count()).where(reviews.c.id == rid)) == 0
    assert conn.scalar(select(func.count()).where(chat_requests.c.id == talk)) == 0
    # 숨긴 메시지 보관 줄(4-10절)도 6개월 남기지 않는다(S53 리뷰)
    assert conn.scalar(select(func.count()).where(report_holds.c.writer_email == "s53purge01@gmail.com")) == 0


def test_purge_leaves_rows_of_earlier_withdrawn_test_accounts(conn, fake_clock, board):
    # 시험 계정 지우기 전에 탈퇴해 본 시험 계정의 리뷰('탈퇴한 사용자')와 숨긴 메시지 보관 줄도 남지 않는다(5-1절 '남김없이', S53 재리뷰)
    a, b = (with_rows(conn, email=f"s53purge0{n}@gmail.com", created_at=OPEN - timedelta(days=1)) for n in (3, 4))
    fake_clock.now = OPEN - timedelta(hours=1)
    row = REVIEW | {"user_id": a, "program_id": add_notice(conn), "created_at": fake_clock.now}
    rid = conn.scalar(reviews.insert().values(row).returning(reviews.c.id))
    say(conn, ask(conn, a, b, None, status="accepted"), "from", "질문", hidden_at=AT)
    delete_user(conn, a, reason="탈퇴", delete_reviews=False)
    fake_clock.now = AT
    # 0시를 넘겨 처리되면 실제 이용자의 줄이 있다. 연 시각에 쓴 리뷰와 10/27에 탈퇴한 사람의 보관 줄(6개월 뒤 만료)은 남는다(S53 재리뷰 2)
    real = with_rows(conn, email="s53purge05@gmail.com", created_at=OPEN)
    row = REVIEW | {"user_id": real, "program_id": add_notice(conn, post_no="2"), "created_at": OPEN}
    kept = conn.scalar(reviews.insert().values(row).returning(reviews.c.id))
    conn.execute(report_holds.insert().values(data={}, writer_email="s53purge06@gmail.com", expires_at=date(2027, 4, 27)))
    ops.purge_test_accounts(conn, None, {})
    assert conn.scalar(select(func.count()).where(reviews.c.id == rid)) == 0
    assert conn.scalar(select(func.count()).where(report_holds.c.writer_email == "s53purge03@gmail.com")) == 0
    assert conn.scalar(select(func.count()).where(reviews.c.id == kept)) == 1
    assert conn.scalar(select(func.count()).where(report_holds.c.writer_email == "s53purge06@gmail.com")) == 1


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
        # 정리하지 않은(도메인이 대문자인) 주소로 CHECK를 어긴다. 모든 구글 계정을 받게 된 뒤로 kookmin.ac.kr 주소는 어기지 않는다
        s.execute(users.insert().values(**USER | {"email": "s30.secret@KOOKMIN.ac.kr"}))

    monkeypatch.setitem(ops.ACTIONS, "purge-test-accounts", bad)
    queue(conn)
    client.get("/api/me")  # SAVEPOINT를 되돌려 깨진 거래가 아니라 error를 적을 수 있다
    assert rows(conn) == [("purge-test-accounts", "CheckViolation sqlstate=23514 제약=ck_users_address")]
    assert "secret" not in str(alerts) + caplog.text


def test_email_is_normalized(conn, client, fake_clock, alerts, monkeypatch):
    seen = []
    monkeypatch.setitem(ops.ACTIONS, "fix-department", lambda s, email, args: seen.append((email, args)))
    queue(conn, "fix-department", email=" S30.OpsTest01+x@Gmail.com ", args={"department": "경영정보학부"})
    queue(conn, "terminate", email="s30opstest01")
    client.get("/api/me")
    assert seen == [("s30opstest01@gmail.com", {"department": "경영정보학부"})]  # 사람이 적은 주소를 정리해 넘긴다
    assert rows(conn) == [("terminate", "Refused: no_user")]


def test_bad_email_fails_row(conn, client, fake_clock, alerts, monkeypatch):
    monkeypatch.setitem(ops.ACTIONS, "terminate", lambda s, email, args: None)
    queue(conn, "terminate", email="s30opstest01@kookmin")  # 도메인에 점이 없다
    client.get("/api/me")
    assert rows(conn) == [("terminate", "EmailError")]


def test_other_domain_email_is_kept(conn, client, fake_clock, alerts, monkeypatch):
    seen = []
    monkeypatch.setitem(ops.ACTIONS, "fix-department", lambda s, email, args: seen.append((email, args)))
    queue(conn, "fix-department", email=" S30.OpsTest01+x@Kookmin.AC.kr ", args={})
    client.get("/api/me")
    assert seen == [("s30.opstest01+x@kookmin.ac.kr", {})]  # 소문자로만 맞춘다. 점과 '+'는 지우지 않는다
    assert rows(conn) == []


def test_alert_failure_is_logged(conn, client, fake_clock, monkeypatch, caplog):
    def fail(subject, body):
        raise mail.MailError("SMTPAuthenticationError 535")

    monkeypatch.setattr(mail, "send_team", fail)
    queue(conn, "terminate")
    assert client.get("/api/me").status_code == 401  # 요청은 그대로 이어진다
    assert rows(conn) == [("terminate", "Refused: no_user")] and "알림을 보내지 못했다" in caplog.text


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


# 해지·이의 결과·학과 고치기(S32, 5-1절 표). 가짜 시계는 10/26 9시이고 해지 알림은 그날 8시(NOTIFIED)다.
AFTER = datetime(2026, 11, 3, tzinfo=KST)  # 이의 기간(알린 날을 빼고 7일)이 끝난 다음 날
OBJECTED = NOTIFIED + timedelta(days=2)
WITHDRAWN = datetime(2026, 10, 29, 9, 0, tzinfo=KST)


def run(conn, client, action, **values):
    queue(conn, action, email=EMAIL, **values)
    client.get("/api/me")


def ended(conn):
    return [(r.reason, r.notified_at, r.terminated_at, r.expires_at) for r in records(conn)]


def test_terminate(conn, client, fake_clock, alerts):
    uid = noticed(conn)
    provide(conn, uid)
    fake_clock.now = AFTER
    run(conn, client, "terminate")
    assert rows(conn) == []
    assert ended(conn) == [("다시 욕설", NOTIFIED, AFTER, date(2027, 5, 3))]  # 해지된 날은 실행한 날이다
    assert left(conn, uid) == GONE
    # delete_user가 올린 파기 요청 줄을 돌려줘야 run_queue가 확정한 뒤 알린다(S33에서 넘김)
    assert (len(requests(conn)), [subject for subject, _ in alerts]) == (1, ["[Konnect 파기] 동문 정보 파기 요청 1건(기한 11월 8일)"])


@pytest.mark.parametrize(
    ("make", "now", "error"),
    [
        (lambda conn: None, AFTER, "Refused: no_user"),
        (lambda conn: with_rows(conn, email=EMAIL), AFTER, "TerminateRefused: no_notice"),
        (noticed, datetime(2026, 11, 2, 23, 59, tzinfo=KST), "TerminateRefused: objection_period"),
        # 이의를 적었으면 결과(objection-result)로만 해지한다. delete_user는 둘을 가르지 못한다(S31에서 넘김)
        (lambda conn: noticed(conn, objection_at=OBJECTED), AFTER, "Refused: objection_pending"),
    ],
    ids=["no_user", "no_notice", "objection_period", "objection_pending"],
)
def test_terminate_refused(conn, client, fake_clock, alerts, make, now, error):
    uid = make(conn)
    fake_clock.now = now
    run(conn, client, "terminate")
    assert rows(conn) == [("terminate", error)]  # 거절 이유는 영문 코드라 그대로 적는다
    assert ended(conn) == []
    assert uid is None or count(conn, users, uid) == 1


def test_objection_result_terminate(conn, client, fake_clock, alerts):
    uid = noticed(conn, objection_at=OBJECTED)
    fake_clock.now = AFTER
    run(conn, client, "objection-result", args={"result": "terminate"})
    assert rows(conn) == []
    assert ended(conn) == [("다시 욕설", NOTIFIED, AFTER, date(2027, 5, 3))]
    assert left(conn, uid) == GONE


def test_objection_result_cancel(conn, client, fake_clock, alerts):
    uid = noticed(conn, objection_at=OBJECTED)
    run(conn, client, "objection-result", args={"result": "cancel"})
    assert rows(conn) == []
    assert (count(conn, termination_notices, uid), ended(conn)) == (0, [])
    # 계정과 경고는 남는다. 경고는 다시 어겼는지 보는 데 쓴다(4-7절)
    assert count(conn, account_warnings, uid) == 1
    assert left(conn, uid) == {"users": 1, "consents": 1, "sessions": 1}


AGAIN = datetime(2026, 11, 20, 9, 0, tzinfo=KST)  # 다시 가입해 또 알림·이의·탈퇴한 때


def hold(conn, notified_at=NOTIFIED, withdrawn_at=WITHDRAWN):
    conn.execute(objection_holds.insert().values(
        email=EMAIL, reason="다시 욕설", notified_at=notified_at, objection_at=notified_at, withdrawn_at=withdrawn_at,
    ))


# 해지된 날은 탈퇴한 날이다(4-9절)
@pytest.mark.parametrize(("result", "expected"), [("terminate", [("다시 욕설", NOTIFIED, WITHDRAWN, date(2027, 4, 29))]),
                                                  ("cancel", [])])
def test_objection_result_after_withdrawal(conn, client, fake_clock, alerts, result, expected):
    hold(conn)
    fake_clock.now = AFTER
    run(conn, client, "objection-result", args={"result": result})
    assert rows(conn) == []
    assert (ended(conn), holds(conn)) == (expected, [])


@pytest.mark.parametrize(
    ("make", "now", "result", "error"),
    [
        # 탈퇴했어도 이의 기간이 끝나야 해지한다(약관 제10조 3항)
        (lambda conn: None, datetime(2026, 11, 2, 23, 59, tzinfo=KST), "terminate", "TerminateRefused: objection_period"),
        # 같은 Gmail로 다시 가입해 또 탈퇴하면(약관 제4조 4항) 어느 건의 결과인지 이메일로 가르지 못한다(S32 리뷰, 개발자 정함)
        (lambda conn: hold(conn, AGAIN, AGAIN), datetime(2026, 11, 30, tzinfo=KST), "cancel", "Refused: ambiguous"),
        # 다시 만든 계정이 있으면 해지 기록이 그 계정의 로그인과 탈퇴를 막는다(S32 리뷰, 개발자 정함)
        (lambda conn: with_rows(conn, email=EMAIL), AFTER, "terminate", "Refused: ambiguous"),
    ],
    ids=["objection_period", "two_holds", "new_account"],
)
def test_objection_result_after_withdrawal_refused(conn, client, fake_clock, alerts, make, now, result, error):
    hold(conn)
    make(conn)
    before = holds(conn)
    fake_clock.now = now
    run(conn, client, "objection-result", args={"result": result})
    assert rows(conn) == [("objection-result", error)]
    assert (ended(conn), holds(conn)) == ([], before)


@pytest.mark.parametrize("result", ["terminate", "cancel"])
def test_objection_result_releases_held_reviews(conn, client, fake_clock, alerts, board, result):
    uid = noticed(conn, objection_at=OBJECTED)
    row = REVIEW | {"user_id": uid, "program_id": add_notice(conn), "hidden_at": AT}
    rid = conn.scalar(reviews.insert().values(row).returning(reviews.c.id))
    fake_clock.now = WITHDRAWN
    delete_user(conn, uid, reason="탈퇴", delete_reviews=False)
    [h] = holds(conn)
    assert conn.scalar(select(reviews.c.hold_id).where(reviews.c.id == rid)) == h.id
    fake_clock.now = AFTER
    run(conn, client, "objection-result", args={"result": result})
    # 이의 중 탈퇴로 둔 숨긴 리뷰는 결과가 해지든 아니든 지운다(community 4-10절, S32에서 넘김)
    assert (rows(conn), holds(conn)) == ([], [])
    assert conn.scalar(select(func.count()).where(reviews.c.id == rid)) == 0


@pytest.mark.parametrize(
    ("make", "args", "error"),
    [
        (lambda conn: noticed(conn, objection_at=OBJECTED), {"result": "terminated"}, "Refused: bad_result"),
        (lambda conn: noticed(conn, objection_at=OBJECTED), {}, "Refused: bad_result"),
        (noticed, {"result": "terminate"}, "Refused: no_objection"),
        (lambda conn: None, {"result": "cancel"}, "Refused: no_user"),
        # 이의를 냈어도 기간(알린 날을 빼고 7일)이 끝나야 해지한다(약관 제10조 3항). 가짜 시계는 알린 날이다
        (lambda conn: noticed(conn, objection_at=OBJECTED), {"result": "terminate"}, "TerminateRefused: objection_period"),
    ],
    ids=["bad_result", "no_result", "no_objection", "no_user", "objection_period"],
)
def test_objection_result_refused(conn, client, fake_clock, alerts, make, args, error):
    uid = make(conn)
    run(conn, client, "objection-result", args=args)
    assert rows(conn) == [("objection-result", error)]
    assert ended(conn) == []
    assert uid is None or count(conn, termination_notices, uid) == 1


PREV = {"industry": "금융", "industry_etc": None, "jobs": ["기획"], "job_etc": None}
CAREER = {"status": "재직 중", "industry": "IT·플랫폼", "industry_etc": None, "jobs": ["개발"], "job_etc": None,
          "years": "4~7년 차", "prev": PREV}
NO_STATUS = {"status": None, "industry": None, "industry_etc": None, "jobs": [], "job_etc": None, "years": None, "prev": PREV}
NEW = "경제학과"
OTHER_TO = "mis.office@kookmin.ac.kr"


@pytest.fixture
def dept_mails(monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "send_department", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def alumnus(conn, agreed=True, career=CAREER):
    uid = add_user(conn, email=EMAIL, role="alumni", department="경영정보학부", career=career)
    if agreed:
        conn.execute(consents.insert().values(user_id=uid, kind="alumni_share", agreed=True, department="경영정보학부", at=AT))
    return uid


def shares(conn, uid):
    c = consents.c
    return conn.execute(select(c.agreed, c.department).where(c.user_id == uid, c.kind == "alumni_share").order_by(c.id)).all()


def given(conn, uid):
    return count(conn, alumni_provisions, uid)


def test_fix_department(conn, client, fake_clock, alerts, dept_mails):
    uid = alumnus(conn)
    provide(conn, uid)
    provide(conn, uid, name="김바꿈")
    conn.execute(alumni_provisions.update().where(alumni_provisions.c.name == "김바꿈").values(sent_to=OTHER_TO))
    provide(conn, uid, department="행정학과")  # 다른 학과에 준 기록도 동의가 꺼지면 파기를 요청한다(처리방침 제5조)
    # 동의를 거둬 올린 처리 전 줄은 아래 메일이 대신한다
    # 제공 기록이 없는 학과의 줄은 메일이 대신하지 않으므로 남긴다(S32 재리뷰)
    conn.execute(destruction_requests.insert(), [
        {"user_id": uid, "department": d, "name": "김선배", "student_no": "15", "added_at": AT} for d in ("경영정보학부", "법학부")
    ])
    run(conn, client, "fix-department", args={"department": NEW})
    assert rows(conn) == []
    # 학과에 준 기록은 그 자리에서 학과·받는 주소마다 파기를 요청하고 지운다. 파기 요청 목록에는 올리지 않는다(DEC-236)
    subject = "[Konnect 파기] 동문 정보 파기 요청 ({})"
    assert [(to, s) for to, s, _ in dept_mails] == [
        (OTHER_TO, subject.format("경영정보학부")), (SENT_TO, subject.format("경영정보학부")), (SENT_TO, subject.format("행정학과")),
    ]
    assert "- 김바꿈 (15학번)" in dept_mails[0][2] and "- 김선배 (15학번)" in dept_mails[1][2]
    assert "경영정보학부에 드린 동문 정보" in dept_mails[1][2] and "김바꿈" not in dept_mails[1][2]
    assert "행정학과에 드린 동문 정보" in dept_mails[2][2]
    assert (given(conn, uid), [r.department for r in requests(conn)], alerts) == (0, ["법학부"], [])
    me = profile.read_me(conn, uid)
    assert (me["department"], me["consents"]["alumni_share"], me["alumni_share_reask"]) == (NEW, False, True)
    assert shares(conn, uid) == [(True, "경영정보학부"), (False, "경영정보학부")]  # 거둠 줄은 예전 학과 이름이다
    assert conn.scalar(select(users.c.career).where(users.c.id == uid)) == CAREER | {"years": None, "prev": None}


def test_fix_department_without_consent(conn, client, fake_clock, alerts, dept_mails):
    uid = alumnus(conn, agreed=False, career=NO_STATUS)
    run(conn, client, "fix-department", args={"department": NEW})
    assert (rows(conn), dept_mails) == ([], [])
    me = profile.read_me(conn, uid)
    assert (me["department"], me["alumni_share_reask"]) == (NEW, True)
    assert shares(conn, uid) == []  # 동의한 적 없이 거두기 줄을 쌓지 않는다(S16과 같다)
    # 이전 경력을 지우면 지금 상태가 없어 남는 것이 없다(S16과 같다)
    assert conn.scalar(select(users.c.career).where(users.c.id == uid)) is None


def test_fix_department_locks_before_reading_consent(conn, fake_clock, dept_mails):
    # 같이 온 동의 API의 동의 줄이 거둠 줄 뒤에 쌓이게 users 줄을 먼저 잠근다(S16에서 넘김)
    alumnus(conn)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    ops.fix_department(conn, EMAIL, {"department": NEW})
    first = next(sql for sql in sqls if "FROM users" in sql or "FROM consents" in sql)
    assert "FROM users" in first and "FOR UPDATE" in first


def test_fix_department_stops_when_mail_fails(conn, client, fake_clock, alerts, monkeypatch):
    def fail(to, subject, body):
        raise mail.MailError("SMTPServerDisconnected")

    monkeypatch.setattr(mail, "send_department", fail)
    uid = alumnus(conn)
    provide(conn, uid)
    run(conn, client, "fix-department", args={"department": NEW})
    assert rows(conn) == [("fix-department", "MailError")]
    # 메일을 보내지 못하면 학과도 고치지 않는다(5-1절)
    me = profile.read_me(conn, uid)
    assert (me["department"], me["consents"]["alumni_share"], me["alumni_share_reask"]) == ("경영정보학부", True, False)
    assert (given(conn, uid), shares(conn, uid)) == (1, [(True, "경영정보학부")])


@pytest.mark.parametrize(
    ("role", "args", "error"),
    [
        ("alumni", {"department": "없는학과"}, "Refused: bad_department"),
        ("alumni", {}, "Refused: bad_department"),
        ("alumni", {"department": "경영정보학부"}, "Refused: same_department"),  # 맞는 학과에 파기를 요청하지 않게
        ("student", {"department": NEW}, "Refused: not_alumni"),
        (None, {"department": NEW}, "Refused: no_user"),
    ],
    ids=["bad_department", "no_department", "same_department", "not_alumni", "no_user"],
)
def test_fix_department_refused(conn, client, fake_clock, alerts, dept_mails, role, args, error):
    uid = role and add_user(conn, email=EMAIL, role=role, department="경영정보학부")
    run(conn, client, "fix-department", args=args)
    assert (rows(conn), dept_mails) == ([("fix-department", error)], [])
    assert uid is None or conn.scalar(select(users.c.department).where(users.c.id == uid)) == "경영정보학부"


# 운영 명령(S34). 이사 뒤 교수님 서버에서 자기 운영 파일로 `python -m konnect.account.ops <명령>`을 돌린다(5-1절).
BACKEND = Path(__file__).parents[1]
ME = "s34opstest01@gmail.com"
w, n = account_warnings.c, termination_notices.c


@pytest.fixture
def cli(conn, monkeypatch):
    """운영 명령을 이 시험의 거래에서 돌린다. 명령이 확정해도 SAVEPOINT라 시험이 끝나면 남지 않는다."""
    monkeypatch.setenv("OPS_DATABASE_URL", os.environ["DATABASE_URL"])
    monkeypatch.setattr(ops, "ops_session", lambda: Session(bind=conn, join_transaction_mode="create_savepoint"))
    return ops.main


def test_warn_shows_earlier_count(conn, cli, capsys, fake_clock):
    uid = with_rows(conn, email=ME)
    cli(["warn", "--email", " S34.OpsTest01+x@Gmail.com ", "--reason", "욕설"])  # 4-1절대로 정리해 찾는다
    assert "앞 경고 0번" in capsys.readouterr().out
    cli(["warn", "--email", "s34opstest01", "--reason", "다시 욕설"])
    assert "앞 경고 1번" in capsys.readouterr().out
    assert conn.execute(select(w.reason, w.warned_at).where(w.user_id == uid).order_by(w.id)).all() == [
        ("욕설", fake_clock.now), ("다시 욕설", fake_clock.now)]


def test_notify_termination(conn, cli, fake_clock):
    uid = with_rows(conn, email=ME)
    cli(["notify-termination", "--email", ME, "--reason", "다시 욕설"])
    fake_clock.now += timedelta(days=1)
    with pytest.raises(SystemExit, match="already_notified"):  # 덮어쓰면 이의 기간이 다시 시작된다
        cli(["notify-termination", "--email", ME, "--reason", "또 욕설"])
    assert conn.execute(select(n.reason, n.notified_at, n.objection_at).where(n.user_id == uid)).all() == [
        ("다시 욕설", fake_clock.now - timedelta(days=1), None)]


def test_record_objection(conn, cli, fake_clock):
    uid = with_rows(conn, email=ME)
    with pytest.raises(SystemExit, match="no_notice"):
        cli(["record-objection", "--email", ME])
    cli(["notify-termination", "--email", ME, "--reason", "다시 욕설"])
    fake_clock.now += timedelta(days=2)
    cli(["record-objection", "--email", ME])
    first = fake_clock.now
    fake_clock.now += timedelta(days=1)
    with pytest.raises(SystemExit, match="already_objected"):  # 처음 받은 일시를 남긴다
        cli(["record-objection", "--email", ME])
    assert conn.scalar(select(n.objection_at).where(n.user_id == uid)) == first


def test_record_objection_at(conn, cli, fake_clock):
    # 이의 기간 마지막 날(알린 날을 빼고 7일째) 밤에 받은 메일을 다음 날 적는다. 기간은 받은 일시로 본다
    uid = with_rows(conn, email=ME)
    cli(["notify-termination", "--email", ME, "--reason", "다시 욕설"])
    fake_clock.now = AFTER + timedelta(hours=9)
    cli(["record-objection", "--email", ME, "--at", "2026-11-02T23:50+09:00"])
    assert conn.scalar(select(n.objection_at).where(n.user_id == uid)) == datetime(2026, 11, 2, 23, 50, tzinfo=KST)


@pytest.mark.parametrize(
    ("at", "error"),
    [
        # 기간이 지난 이의를 적으면 그 뒤 탈퇴가 보관 줄로 남는다(4-9절은 해지로 보지 않아 모두 지운다, S34 리뷰)
        ([], "objection_period_over"),
        (["--at", "2026-11-03T00:00+09:00"], "objection_period_over"),
        (["--at", "2026-10-26T08:59+09:00"], "bad_at"),  # 알리기 전
        (["--at", "2026-11-03T09:01+09:00"], "bad_at"),  # 앞으로의 일시
    ],
    ids=["now_after_period", "at_after_period", "before_notice", "future"],
)
def test_record_objection_refused(conn, cli, fake_clock, at, error):
    uid = with_rows(conn, email=ME)
    cli(["notify-termination", "--email", ME, "--reason", "다시 욕설"])
    fake_clock.now = AFTER + timedelta(hours=9)
    with pytest.raises(SystemExit, match=error):
        cli(["record-objection", "--email", ME, *at])
    assert conn.scalar(select(n.objection_at).where(n.user_id == uid)) is None


@pytest.mark.parametrize("argv", [["--at", "2026-11-02T23:50"], ["--at", "어제"], ["--reason", " "]],
                         ids=["at_without_timezone", "at_not_time", "blank_reason"])
def test_bad_argument_stops(cli, argv):
    # 시간대가 없으면 UTC로 읽혀 기간이 하루 어긋날 수 있다. 빈 사유는 해지 기록의 사유(4-9절)를 비운다
    command = "record-objection" if argv[0] == "--at" else "notify-termination"
    with pytest.raises(SystemExit) as e:
        cli([command, "--email", ME, *argv])
    assert e.value.code == 2  # 인자 오류


@pytest.mark.parametrize("argv", [["warn", "--reason", "욕설"], ["notify-termination", "--reason", "욕설"], ["record-objection"]])
def test_no_user_writes_nothing(conn, cli, fake_clock, argv):
    with pytest.raises(SystemExit, match="no_user"):
        cli([*argv, "--email", ME])
    assert conn.scalar(select(func.count()).select_from(account_warnings).where(w.reason == "욕설")) == 0


def test_bad_email_stops(cli, fake_clock):
    with pytest.raises(SystemExit, match="email_invalid"):
        cli(["warn", "--email", "s34opstest01@kookmin", "--reason", "욕설"])  # 도메인에 점이 없다


def test_other_domain_email_is_looked_up(conn, cli, capsys, fake_clock):
    with_rows(conn, email="s34.ops@kookmin.ac.kr")
    cli(["warn", "--email", " S34.Ops@Kookmin.ac.kr ", "--reason", "욕설"])
    assert "앞 경고 0번" in capsys.readouterr().out


def test_missing_value_stops_before_db(cli, monkeypatch):
    monkeypatch.delenv("OPS_DATABASE_URL")
    monkeypatch.setattr(ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    with pytest.raises(SystemExit, match="OPS_DATABASE_URL"):
        cli(["warn", "--email", ME, "--reason", "욕설"])


@pytest.mark.parametrize(
    "account",
    [
        "konnect_app:", "konnect_owner:", "postgres:", "postgres.abcdefghij:",
        ":",  # 비우면 PGUSER나 OS 계정 이름으로 붙는다
        "ops_1:konnect?user=konnect_app",  # psycopg는 쿼리의 user로 덮어쓴다(재리뷰)
    ],
)
def test_service_account_stops(cli, monkeypatch, account):
    # 서비스·소유 계정으로 돌면 접속기록이 사람마다 남지 않는다. Supabase는 postgres·postgres.<번호>다(5-1절, base 6절)
    user, query = account.split(":")
    monkeypatch.setenv("OPS_DATABASE_URL", f"postgresql+psycopg://{user}:fake-pw-x@127.0.0.1:5432/{query or 'konnect'}")
    monkeypatch.setattr(ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    with pytest.raises(SystemExit, match="사람 계정") as e:
        cli(["warn", "--email", ME, "--reason", "욕설"])
    assert "fake-pw-x" not in str(e.value)


def test_bad_url_hides_value(cli, monkeypatch):
    monkeypatch.setenv("OPS_DATABASE_URL", "fake-pw-x")
    with pytest.raises(SystemExit, match="OPS_DATABASE_URL") as e:
        cli(["warn", "--email", ME, "--reason", "욕설"])
    assert "fake-pw-x" not in str(e.value)


def test_db_error_shows_only_kind(cli, monkeypatch):
    # DB 오류의 DETAIL에는 줄의 값(이메일)이 있다. 종류·SQLSTATE·제약 이름만 보여 준다(S5 리뷰)
    def bad(s, email, args):
        s.execute(users.insert().values(**USER | {"email": "s34.secret@KOOKMIN.ac.kr"}))  # 정리하지 않은 주소(위와 같다)

    monkeypatch.setitem(ops.COMMANDS, "warn", (bad, ()))
    with pytest.raises(SystemExit) as e:
        cli(["warn", "--email", ME, "--reason", "욕설"])
    assert str(e.value) == "DB 오류로 되돌렸다: CheckViolation sqlstate=23514 제약=ck_users_address"


# 해지·이의 결과·학과 고치기는 S32 함수를 그대로 부른다. 보내기는 alerts·dept_mails가 가로챈다
SMTP_VALUES = {"SMTP_HOST": "smtp.example.invalid", "SMTP_USER": "team@example.com", "SMTP_PASSWORD": "fake-pw",
               "MAIL_FROM": "Konnect <team@example.com>", "TEAM_GMAIL": "team@example.com"}


@pytest.fixture
def ops_file(monkeypatch, tmp_path):
    """운영 파일의 필요한 값. 사진 폴더는 이 시험의 빈 폴더다(프로필 사진과 참여 인증 사진은 이름 모양이 달라 겹치지 않는다)."""
    for name, value in SMTP_VALUES.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    monkeypatch.setenv("PROOF_DIR", str(tmp_path))


def test_cli_terminate(conn, cli, fake_clock, alerts, ops_file, tmp_path):
    uid = noticed(conn)
    provide(conn, uid)
    (photo := tmp_path / f"{uid}.jpg").write_bytes(b"x")
    fake_clock.now = AFTER
    cli(["terminate", "--email", EMAIL])
    assert ended(conn) == [("다시 욕설", NOTIFIED, AFTER, date(2027, 5, 3))] and left(conn, uid) == GONE
    assert not photo.exists()  # 운영 파일의 PHOTO_DIR로 사진도 지운다(5-1절 표)
    # delete_user가 올린 파기 요청 줄을 확정한 뒤 알린다(S33에서 넘김)
    assert [subject for subject, _ in alerts] == ["[Konnect 파기] 동문 정보 파기 요청 1건(기한 11월 8일)"]


def test_cli_terminate_refused(conn, cli, fake_clock, alerts, ops_file):
    uid = noticed(conn)
    with pytest.raises(SystemExit, match="TerminateRefused: objection_period"):
        cli(["terminate", "--email", EMAIL])
    assert count(conn, users, uid) == 1 and alerts == []


def test_cli_objection_result_terminate(conn, cli, fake_clock, alerts, ops_file):
    uid = noticed(conn, objection_at=OBJECTED)
    fake_clock.now = AFTER
    cli(["objection-result", "--email", EMAIL, "--terminate"])
    assert ended(conn) == [("다시 욕설", NOTIFIED, AFTER, date(2027, 5, 3))] and left(conn, uid) == GONE


def proof_of(conn, uid, folder):
    """그 사람의 리뷰 하나에 올린 참여 인증 사진 파일."""
    rid = conn.scalar(reviews.insert().values(REVIEW | {"user_id": uid, "program_id": add_notice(conn)}).returning(reviews.c.id))
    (path := folder / f"proof-{rid}.{'a' * 22}.jpg").write_bytes(b"x")
    conn.execute(review_proofs.insert().values(review_id=rid, path=path.name, uploaded_at=AT))
    return path


def test_terminate_removes_proof(conn, client, fake_clock, alerts, board, monkeypatch, tmp_path):
    # 서비스의 ops_queue도 확정한 뒤 참여 인증 사진을 지운다(S54 ②)
    monkeypatch.setenv("PROOF_DIR", str(tmp_path))
    photo = proof_of(conn, noticed(conn), tmp_path)
    fake_clock.now = AFTER
    run(conn, client, "terminate")
    assert rows(conn) == [] and not photo.exists()


def test_cli_terminate_removes_proof(conn, cli, fake_clock, alerts, board, ops_file, tmp_path):
    photo = proof_of(conn, noticed(conn), tmp_path)
    fake_clock.now = AFTER
    cli(["terminate", "--email", EMAIL])
    assert not photo.exists()  # 운영 파일의 PROOF_DIR로 지운다(5-1절 표)


@pytest.mark.parametrize("argv", [["terminate"], ["objection-result", "--terminate"]], ids=["terminate", "objection_result"])
def test_cli_needs_proof_dir(cli, monkeypatch, ops_file, tmp_path, argv):
    monkeypatch.setattr(ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    monkeypatch.delenv("PROOF_DIR", raising=False)
    with pytest.raises(SystemExit, match="운영 파일에 PROOF_DIR 값이 없어"):
        cli([*argv, "--email", EMAIL])
    monkeypatch.setenv("PROOF_DIR", str(tmp_path / "없음"))  # 틀린 폴더면 사진이 남으므로 DB에 붙기 전에 멈춘다
    with pytest.raises(SystemExit, match="PROOF_DIR"):
        cli([*argv, "--email", EMAIL])


def test_cli_objection_cancel_needs_no_values(conn, cli, fake_clock, monkeypatch):
    # 해지를 거두면 줄만 지워 EMAIL_HASH_KEY·SMTP 값이 없어도 된다(5-1절 표, 10/22 사용자 정함)
    for name in ("EMAIL_HASH_KEY", "PHOTO_DIR", *SMTP_VALUES):
        monkeypatch.delenv(name, raising=False)
    uid = noticed(conn, objection_at=OBJECTED)
    cli(["objection-result", "--email", EMAIL, "--cancel"])
    assert (count(conn, termination_notices, uid), count(conn, users, uid)) == (0, 1)


@pytest.mark.parametrize("argv", [[], ["--terminate", "--cancel"]], ids=["none", "both"])
def test_cli_objection_result_needs_one(cli, argv):
    with pytest.raises(SystemExit) as e:
        cli(["objection-result", "--email", EMAIL, *argv])
    assert e.value.code == 2


def test_cli_fix_department(conn, cli, fake_clock, alerts, dept_mails, ops_file):
    uid = alumnus(conn)
    provide(conn, uid)
    cli(["fix-department", "--email", EMAIL, "--department", NEW])
    assert conn.scalar(select(users.c.department).where(users.c.id == uid)) == NEW
    assert [to for to, _, _ in dept_mails] == [SENT_TO]


def test_cli_fix_department_mail_failure(conn, cli, fake_clock, alerts, ops_file, monkeypatch):
    def fail(to, subject, body):
        raise mail.MailError("SMTPAuthenticationError 535")

    monkeypatch.setattr(mail, "send_department", fail)
    uid = alumnus(conn)
    provide(conn, uid)
    with pytest.raises(SystemExit, match="MailError: SMTPAuthenticationError 535"):
        cli(["fix-department", "--email", EMAIL, "--department", NEW])
    # 메일을 보내지 못하면 학과도 고치지 않고 멈춘다(5-1절, DEC-236)
    assert conn.scalar(select(users.c.department).where(users.c.id == uid)) == "경영정보학부" and given(conn, uid) == 1


@pytest.mark.parametrize(
    ("argv", "named"),
    [
        (["terminate"], "EMAIL_HASH_KEY, SMTP_HOST, SMTP_USER, SMTP_PASSWORD, MAIL_FROM, TEAM_GMAIL, PHOTO_DIR"),
        (["objection-result", "--terminate"], "EMAIL_HASH_KEY, SMTP_HOST, SMTP_USER, SMTP_PASSWORD, MAIL_FROM, TEAM_GMAIL, PHOTO_DIR"),
        (["fix-department", "--department", NEW], "SMTP_HOST, SMTP_USER, SMTP_PASSWORD, MAIL_FROM 값"),
    ],
    ids=["terminate", "objection_result", "fix_department"],
)
def test_needs_are_named(cli, monkeypatch, argv, named):
    for name in ("EMAIL_HASH_KEY", "PHOTO_DIR", *SMTP_VALUES):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    with pytest.raises(SystemExit, match=named):
        cli([*argv, "--email", EMAIL])


def test_bad_photo_dir_stops_before_db(cli, ops_file, monkeypatch, tmp_path):
    # 폴더가 틀리면 사진이 없는 사람의 해지까지 멈추므로 DB에 붙기 전에 본다(S36에서 넘김)
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path / "없음"))
    monkeypatch.setattr(ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    with pytest.raises(SystemExit, match="PHOTO_DIR"):
        cli(["terminate", "--email", EMAIL])


def test_runs_with_ops_file_only():
    # 운영 파일에는 자기 DB 계정만 있다. OS 값 밖의 .env 값 없이 DB까지 가서 '없는 사람'으로 멈추는지 본다
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME") if k in os.environ}
    env |= {"OPS_DATABASE_URL": os.environ["DATABASE_URL"], "PYTHONIOENCODING": "utf-8"}  # 자식의 오류 글을 UTF-8로 읽는다
    cmd = [sys.executable, "-m", "konnect.account.ops", "warn", "--email", "s34nobody01", "--reason", "욕설"]
    r = subprocess.run(cmd, cwd=BACKEND, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1 and "no_user" in r.stderr, r.stderr


# 이메일 없이 도는 운영 명령(S34 ②, 5-1절 표)
ADDED = datetime(2026, 10, 27, 9, 0, tzinfo=KST)  # 파기 요청 줄을 올린 때. 기한은 11월 1일


def add_request(conn, uid=None, department="경영정보학부", added_at=ADDED):
    return conn.scalar(destruction_requests.insert().values(
        user_id=uid, department=department, name="김선배", student_no="15", added_at=added_at,
    ).returning(destruction_requests.c.id))


def test_destruction_list_shows_due(conn, cli, capsys, fake_clock, folder):
    late = add_request(conn, added_at=ADDED - timedelta(days=1))
    due = add_request(conn)
    fake_clock.now = datetime(2026, 11, 1, 23, 0, tzinfo=KST)  # 기한 날은 아직 지나지 않았다
    cli(["destruction-list"])
    out = capsys.readouterr().out
    assert f"{late}번 경영정보학부 김선배 15학번, 올린 날 10월 26일, 기한 10월 31일 ← 기한 지남\n" in out
    assert f"{due}번 경영정보학부 김선배 15학번, 올린 날 10월 27일, 기한 11월 1일\n" in out


def test_destruction_list_shows_before_dropping(conn, cli, capsys, fake_clock, folder, monkeypatch):
    # 뒤의 지우기가 실패하거나 잠금을 기다려도 기한은 본다(S34 ② 리뷰)
    req = add_request(conn)

    def fail(_conn):
        raise OperationalError("DELETE", {}, Exception("lock"))

    monkeypatch.setattr(forget, "purge_expired", fail)
    with pytest.raises(SystemExit, match="DB 오류로 되돌렸다"):
        cli(["destruction-list"])
    assert f"{req}번 경영정보학부 김선배 15학번" in capsys.readouterr().out


def test_destruction_list_drops_expired(conn, cli, fake_clock, folder, monkeypatch):
    # 줄마다 보관 기한은 각 함수의 시험이 본다. 여기서는 명령이 모두 부르는지 본다(5-1절 표)
    now = fake_clock.now = datetime(2026, 11, 3, 9, 0, tzinfo=KST)
    add_file(conn, folder, "old", (old := f"{'a' * 32}.7z"), now - timedelta(days=8))
    t = termination_records.c
    for key, expires in (("a", now.date()), ("b", now.date() + timedelta(days=1))):
        conn.execute(termination_records.insert().values(
            email_hash=key * 64, reason="욕설", notified_at=AT, terminated_at=AT, expires_at=expires))
    add_code(conn, now - timedelta(minutes=10))
    purged = []
    monkeypatch.setattr(forget, "purge_expired", purged.append)
    cli(["destruction-list"])
    assert not (folder / old).exists() and len(purged) == 1
    assert conn.scalars(select(t.email_hash).where(t.email_hash.in_(["a" * 64, "b" * 64]))).all() == ["b" * 64]
    assert conn.scalar(select(func.count()).select_from(login_codes).where(login_codes.c.email_key == "0" * 64)) == 0


def test_destruction_list_needs_alumni_file_dir(cli, monkeypatch, tmp_path):
    monkeypatch.setattr(ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    monkeypatch.delenv("ALUMNI_FILE_DIR", raising=False)
    with pytest.raises(SystemExit, match="운영 파일에 ALUMNI_FILE_DIR 값이 없어"):
        cli(["destruction-list"])
    monkeypatch.setenv("ALUMNI_FILE_DIR", str(tmp_path / "없음"))  # 틀린 폴더면 7일 지난 파일이 남는다
    with pytest.raises(SystemExit, match="ALUMNI_FILE_DIR"):
        cli(["destruction-list"])


def test_destruction_done(conn, cli, capsys, fake_clock):
    uid = alumnus(conn)
    provide(conn, uid)
    provide(conn, uid, department=NEW)
    req = add_request(conn, uid)
    provide(conn, uid)  # 줄을 올린 뒤 다시 동의해 준 기록은 남는다(DIFF-162)
    p = alumni_provisions.c
    later = ADDED + timedelta(days=1)
    conn.execute(alumni_provisions.update().where(p.id == conn.scalar(select(func.max(p.id)))).values(provided_at=later))
    cli(["destruction-done", "--id", str(req)])
    assert conn.execute(select(p.department, p.provided_at).where(p.user_id == uid).order_by(p.id)).all() == [
        (NEW, AT), ("경영정보학부", later)]
    assert count(conn, destruction_requests, uid) == 0
    # 번호를 잘못 넣었으면 보고 알아챈다(S34 ② 리뷰)
    assert f"지웠다: {req}번 경영정보학부 김선배 15학번, 올린 날 10월 27일, 기한 11월 1일, 제공 기록 1건" in capsys.readouterr().out


def test_destruction_done_after_withdrawal(conn, cli, fake_clock):
    req = add_request(conn)  # 탈퇴해 사람 번호를 비운 줄. 제공 기록은 탈퇴 때 지웠다
    cli(["destruction-done", "--id", str(req)])
    assert conn.scalar(select(func.count()).where(destruction_requests.c.id == req)) == 0


def test_destruction_done_unknown_id(cli, fake_clock):
    with pytest.raises(SystemExit, match="Refused: no_request"):
        cli(["destruction-done", "--id", "0"])


def test_destruction_done_locks_user_first(conn, fake_clock):
    # delete_user는 users → 제공 기록 → 파기 요청 줄 순서다. 거꾸로 잠그면 같은 사람의 탈퇴와 교착한다(S33 리뷰)
    req = add_request(conn, alumnus(conn))
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    ops.destruction_done(conn, None, {"id": req})
    locks = [sql for sql in sqls if "FOR UPDATE" in sql]
    assert "FROM users" in locks[0] and "FROM destruction_requests" in locks[1]


def test_service_end(conn, cli, fake_clock, alerts, ops_file):
    one = alumnus(conn)
    provide(conn, one)
    provide(conn, one, department=NEW)
    two = add_user(conn, email="s34opstest02@gmail.com", role="alumni", department="경영정보학부")
    provide(conn, two, name="이선배", student_no="16")
    add_user(conn, email="s34opstest03@gmail.com")  # 준 적 없는 사람
    fake_clock.now = ADDED
    cli(["service-end"])
    assert [(r.user_id, r.department) for r in requests(conn) if r.user_id in (one, two)] == [
        (one, "경영정보학부"), (one, NEW), (two, "경영정보학부")]
    # 확정한 뒤 한 통으로 알린다(S33 리뷰)
    assert [subject for subject, _ in alerts] == ["[Konnect 파기] 동문 정보 파기 요청 3건(기한 11월 1일)"]


def test_service_end_locks_users_first(conn, fake_clock):
    # 탈퇴처럼 users 줄을 잠근 뒤 제공 기록을 읽는다(S33 리뷰)
    provide(conn, alumnus(conn))
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    ops.service_end(conn, None, {})
    first = next(sql for sql in sqls if "alumni_provisions" in sql)
    assert first.startswith("SELECT users.id") and "FOR UPDATE" in first


PEOPLE = ["s34opstest01@gmail.com", "s34opstest02@gmail.com", "s34opstest03@gmail.com"]


def body_file(tmp_path, text="약관이 바뀝니다.\n"):
    # 서버의 PowerShell 5.1처럼 BOM을 붙인다. 본문에는 들어가지 않는다(S34 ② 리뷰)
    (path := tmp_path / "안내.txt").write_text(text, encoding="utf-8-sig")
    return str(path)


def test_notice_mail(conn, cli, capsys, fake_clock, ops_file, tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "send_user", lambda to, subject, body: sent.append((to, subject, body)))
    for e in PEOPLE:
        add_user(conn, email=e)
    cli(["notice-mail", "--subject", "[Konnect] 약관 변경 안내", "--body-file", body_file(tmp_path)])
    # 한 사람에 한 통씩 따로 보낸다(5-1절 표). 받는 사람끼리 주소를 보지 못한다
    assert [m for m in sent if m[0] in PEOPLE] == [(e, "[Konnect] 약관 변경 안내", "약관이 바뀝니다.\n") for e in PEOPLE]
    assert f"{len(sent)}명에게 보냈다." in capsys.readouterr().out


@pytest.mark.parametrize(("error", "why"), [(mail.MailError("SMTPDataError 550"), "MailError: SMTPDataError 550"),
                                            (KeyboardInterrupt(), "KeyboardInterrupt")], ids=["mail_error", "ctrl_c"])
def test_notice_mail_stops_and_resumes(conn, cli, fake_clock, ops_file, tmp_path, monkeypatch, error, why):
    ids = [add_user(conn, email=e) for e in PEOPLE]
    sent, fail = [], {PEOPLE[1]}

    def send(to, subject, body):
        if to in fail:
            raise error
        sent.append(to)

    monkeypatch.setattr(mail, "send_user", send)
    argv = ["notice-mail", "--subject", "안내", "--body-file", body_file(tmp_path)]
    # 멈춘 사람 번호도 보인다. 그 사람에게 계속 실패하면 그 번호로 건너뛴다
    with pytest.raises(SystemExit, match=rf"{ids[1]}번에서 멈췄다\({why}\)\. 이어서 보내려면 --after-id {ids[0]}$"):
        cli(argv)
    fail.clear()
    cli([*argv, "--after-id", str(ids[0])])
    assert [to for to in sent if to in PEOPLE] == PEOPLE  # 받은 사람에게 다시 보내지 않는다


@pytest.mark.parametrize("argv", [["--subject", " "], ["--body-file", "없음.txt"], ["--body-file", "빈.txt"]],
                         ids=["blank_subject", "no_file", "blank_body"])
def test_notice_mail_bad_argument_stops(cli, tmp_path, monkeypatch, argv):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "빈.txt").write_text(" \n", encoding="utf-8")
    args = {"--subject": "안내", "--body-file": body_file(tmp_path)} | dict([argv])
    with pytest.raises(SystemExit) as e:
        cli(["notice-mail", *[x for pair in args.items() for x in pair]])
    assert e.value.code == 2  # 인자 오류. DB에 붙기 전이다


@pytest.mark.parametrize(
    ("argv", "named"),
    [
        (["service-end"], "SMTP_HOST, SMTP_USER, SMTP_PASSWORD, MAIL_FROM, TEAM_GMAIL 값"),
        (["notice-mail", "--subject", "안내"], "SMTP_HOST, SMTP_USER, SMTP_PASSWORD, MAIL_FROM 값"),
    ],
    ids=["service_end", "notice_mail"],
)
def test_mail_commands_need_smtp(cli, monkeypatch, tmp_path, argv, named):
    for name in SMTP_VALUES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    with pytest.raises(SystemExit, match=named):
        cli([*argv, *(["--body-file", body_file(tmp_path)] if argv[0] == "notice-mail" else [])])
