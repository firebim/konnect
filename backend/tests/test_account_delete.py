"""계정 지우기와 로그아웃·탈퇴·처음부터(server.md S17, account 명세 4-8·6-9·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 진짜 세션 쿠키로 한다. 늘린 쿠키와 지우는 쿠키가 한 응답에 같이 실리는지 보려는 것이다(S9 리뷰).
"""

from datetime import date, datetime, timedelta
from http.cookies import SimpleCookie

import pytest
from fastapi import Response
from sqlalchemy import event, func, select
from test_api_me import ALUMNI, NEW_STUDENT
from test_api_signup import EMAIL, REQUIRED, chose, fake_keys, send, started  # noqa: F401  fake_keys는 시험 도구다
from test_programs_query import ALL, record, rows
from test_tables_account import AT, add_user
from test_tables_notices import add_notice, board  # noqa: F401  board는 시험 도구다

from konnect.account import delete, mail
from konnect.account.delete import PURGE, TERMINATE, TerminateRefused, delete_user
from konnect.account.email import email_hash
from konnect.account.session import SESSION, current_user, login
from konnect.api.main import app
from konnect.account.signup import SIGNUP
from konnect.core.clock import KST
from konnect.core.tables.account import (
    account_warnings,
    alumni_provision_batches,
    alumni_provisions,
    consents,
    destruction_requests,
    objection_holds,
    sessions,
    termination_notices,
    termination_records,
    users,
)

NOV6 = datetime(2026, 11, 6, tzinfo=KST)


@pytest.fixture
def forgot(monkeypatch):
    """가짜 모듈의 forget_user를 목록에 더한다. 받은 인자와 그때 users 줄이 아직 있었는지를 남긴다."""
    calls = []

    def fake(conn, user_id, delete_reviews, hold_id):
        alive = conn.scalar(select(users.c.id).where(users.c.id == user_id)) is not None
        calls.append((user_id, delete_reviews, hold_id, alive))

    monkeypatch.setattr(delete, "FORGET", [*delete.FORGET, fake])
    return calls


def session_of(conn, uid):
    """로그인한 세션 쿠키 값."""
    response = Response()
    login(conn, response, uid)
    return SimpleCookie(response.headers["set-cookie"])[SESSION].value


def post(client, path, cookie, body=None):
    return client.post(path, json=body, headers={"cookie": cookie} if cookie else {})


def set_cookies(response):
    """Set-Cookie 줄마다 (이름, 값, max-age)."""
    return [(name, m.value, m["max-age"]) for h in response.headers.get_list("set-cookie") for name, m in SimpleCookie(h).items()]


def count(conn, table, uid):
    key = table.c.id if table is users else table.c.user_id
    return conn.scalar(select(func.count()).select_from(table).where(key == uid))


def left(conn, uid):
    return {t.name: count(conn, t, uid) for t in (users, consents, sessions)}


def with_rows(conn, **values):
    """동의 한 줄과 세션 한 줄이 있는 계정."""
    uid = add_user(conn, **values)
    conn.execute(consents.insert().values(user_id=uid, kind="opt_info", agreed=True, at=AT))
    session_of(conn, uid)
    return uid


GONE = {"users": 0, "consents": 0, "sessions": 0}


def test_delete_user(conn, forgot):
    uid = with_rows(conn, email="s17deltest01@gmail.com")
    other = with_rows(conn, email="s17deltest02@gmail.com")
    delete_user(conn, uid, reason="탈퇴", delete_reviews=False)
    assert left(conn, uid) == GONE
    assert left(conn, other) == {"users": 1, "consents": 1, "sessions": 1}
    # users 줄을 지우기 전에 불렀다. hold_id는 이의 검토 보관 줄이 없으면 None이다.
    assert forgot == [(uid, False, None, True)]


def test_delete_user_with_programs_rows(conn, board):
    # 진짜 programs 모듈로 지운다. forget_user가 목록에서 빠지면 외래 키 때문에 막힌다(S22에서 넘김).
    uid = with_rows(conn, email="s17deltest01@gmail.com")
    record(conn, uid, add_notice(conn))
    assert rows(conn, uid) == ALL
    delete_user(conn, uid, reason="탈퇴", delete_reviews=False)
    assert left(conn, uid) == GONE
    assert rows(conn, uid) == dict.fromkeys(ALL, 0)


def test_logout(conn, client, fake_clock):
    uid = add_user(conn, email="s17deltest01@gmail.com")
    mine, other_device = session_of(conn, uid), session_of(conn, uid)
    r = post(client, "/api/auth/logout", f"{SESSION}={mine}; {SIGNUP}={started()}", {"push_endpoint": "https://push.example.invalid/abc"})
    assert r.status_code == 204
    # 로그인 쿠키만 지우고 가입 중 쿠키는 둔다(6-9절)
    assert set_cookies(r) == [(SESSION, "", "0")]
    assert count(conn, sessions, uid) == 1  # 이 기기의 세션만 지운다
    assert client.get("/api/me", headers={"cookie": f"{SESSION}={mine}"}).status_code == 401
    assert client.get("/api/me", headers={"cookie": f"{SESSION}={other_device}"}).status_code == 200


def test_logout_keeps_signup(client, fake_clock):
    # 가입 중에 /join을 새로고침하면 notify가 로그아웃을 부를 수 있다(6-9절)
    value = started()
    r = post(client, "/api/auth/logout", f"{SIGNUP}={value}", {})
    assert (r.status_code, set_cookies(r)) == (204, [(SESSION, "", "0")])
    assert client.get("/api/signup", headers={"cookie": f"{SIGNUP}={value}"}).status_code == 200


def test_logout_without_body(conn, client, fake_clock):
    # 본문 모양 때문에 422가 나면 세션이 남는다(S17 리뷰)
    uid = add_user(conn, email="s17deltest01@gmail.com")
    assert post(client, "/api/auth/logout", f"{SESSION}={session_of(conn, uid)}").status_code == 204
    assert count(conn, sessions, uid) == 0


@pytest.mark.parametrize("cookie", [None, f"{SESSION}=bad.cookie"])
def test_logout_without_session(client, fake_clock, cookie):
    assert post(client, "/api/auth/logout", cookie, {}).status_code == 204


def test_withdraw(conn, client, fake_clock, forgot, board):
    uid = with_rows(conn, email=EMAIL)
    record(conn, uid, add_notice(conn))
    r = post(client, "/api/me/withdraw", f"{SESSION}={session_of(conn, uid)}", {"me_id": uid, "delete_reviews": False})
    assert r.status_code == 204
    assert set_cookies(r) == [(SESSION, "", "0")]  # 늘린 쿠키는 싣지 않고 지우는 줄만 낸다(S9 리뷰)
    assert left(conn, uid) == GONE
    assert rows(conn, uid) == dict.fromkeys(ALL, 0)
    assert forgot == [(uid, False, None, True)]
    # 탈퇴한 이메일은 바로 다시 가입된다(4-8절)
    again = send(client, "POST", chose(client, "student"), {"agreements": REQUIRED})
    assert again.status_code == 201
    assert again.json()["id"] != uid


def test_withdraw_delete_reviews_before_nov6(conn, client, fake_clock, forgot):
    uid = with_rows(conn, email="s17deltest01@gmail.com")
    r = post(client, "/api/me/withdraw", f"{SESSION}={session_of(conn, uid)}", {"me_id": uid, "delete_reviews": True})
    assert (r.status_code, r.json()["detail"]) == (403, {"code": "not_yet"})
    assert left(conn, uid) == {"users": 1, "consents": 1, "sessions": 2}
    assert forgot == []


def test_withdraw_delete_reviews_from_nov6(conn, client, fake_clock, forgot):
    fake_clock.now = NOV6
    uid = with_rows(conn, email="s17deltest01@gmail.com")
    r = post(client, "/api/me/withdraw", f"{SESSION}={session_of(conn, uid)}", {"me_id": uid, "delete_reviews": True})
    assert r.status_code == 204
    assert forgot == [(uid, True, None, True)]


@pytest.mark.parametrize("body", [{}, {"delete_reviews": "true"}, {"delete_reviews": False, "x": 1}])
def test_withdraw_shape_is_422(conn, client, fake_clock, body):
    uid = add_user(conn, email="s17deltest01@gmail.com")
    assert post(client, "/api/me/withdraw", f"{SESSION}={session_of(conn, uid)}", body).status_code == 422
    assert count(conn, users, uid) == 1


@pytest.mark.parametrize("path", ["/api/me/withdraw", "/api/me/restart"])
def test_needs_login(client, fake_clock, path):
    r = post(client, path, None, {"delete_reviews": False})
    assert (r.status_code, r.json()["detail"]) == (401, {"code": "not_logged_in"})


def test_restart(conn, client, fake_clock, forgot):
    uid = with_rows(conn, email=EMAIL, onboarded_at=None)
    r = post(client, "/api/me/restart", f"{SESSION}={session_of(conn, uid)}", {"me_id": uid})
    assert (r.status_code, set_cookies(r)) == (204, [(SESSION, "", "0")])
    assert left(conn, uid) == GONE
    assert forgot == [(uid, False, None, True)]
    # 같은 이메일로 처음부터 다시 가입된다
    assert send(client, "POST", chose(client, "alumni"), {"agreements": REQUIRED}).status_code == 201


def test_restart_after_onboarding(conn, client, fake_clock, forgot):
    uid = with_rows(conn, email="s17deltest01@gmail.com", onboarded_at=AT)
    r = post(client, "/api/me/restart", f"{SESSION}={session_of(conn, uid)}", {"me_id": uid})
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "already_onboarded"})
    assert left(conn, uid) == {"users": 1, "consents": 1, "sessions": 2}
    assert forgot == []


def test_restart_locks_before_reading_onboarded(conn, client, fake_clock):
    # 다른 창의 온보딩(S15)과 겹쳐도 마친 계정을 지우지 않게, users 줄을 잠그는 문장에서 onboarded를 본다(F33 ② 보안 리뷰)
    uid = add_user(conn, email="s17deltest01@gmail.com")
    cookie = f"{SESSION}={session_of(conn, uid)}"
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    assert post(client, "/api/me/restart", cookie, {"me_id": uid}).status_code == 204
    first = next(sql for sql in sqls if "FROM users" in sql)
    assert "onboarded_at" in first and "FOR UPDATE" in first


def test_onboarding_after_restart_is_401(conn, client, fake_clock, monkeypatch):
    # 로그인 확인을 지난 다른 창의 온보딩이 처음부터 뒤에 와도 지운 계정을 되살리지 않는다(F33 ② 보안 리뷰)
    uid = add_user(conn, email="s17deltest01@gmail.com")
    assert post(client, "/api/me/restart", f"{SESSION}={session_of(conn, uid)}", {"me_id": uid}).status_code == 204
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: uid)
    r = client.post("/api/me/onboarding", json={"me_id": uid} | NEW_STUDENT)
    assert (r.status_code, r.json()["detail"]) == (401, {"code": "not_logged_in"})
    assert count(conn, users, uid) == 0


# 탈퇴·처음부터의 me_id(6-9절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭이 새 계정을 지우지 못한다.
@pytest.mark.parametrize(
    "path, body, onboarded_at",
    [
        ("/api/me/withdraw", {"delete_reviews": False}, AT),
        ("/api/me/withdraw", {"delete_reviews": False}, None),
        ("/api/me/withdraw", {"delete_reviews": True}, AT),  # 11/6 전의 not_yet(403)보다 먼저다
        ("/api/me/restart", {}, None),
        ("/api/me/restart", {}, AT),  # already_onboarded(409)가 아니라 account_changed여야 옛 탭이 첫 탭으로 가 버리지 않는다
    ],
)
def test_other_account_is_refused(conn, client, fake_clock, forgot, path, body, onboarded_at):
    uid = with_rows(conn, email="s17deltest01@gmail.com", onboarded_at=onboarded_at)
    other = with_rows(conn, email="s17deltest02@gmail.com")
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    r = post(client, path, f"{SESSION}={session_of(conn, uid)}", {"me_id": other} | body)
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_changed"})
    assert set_cookies(r) == []  # 로그인 쿠키도 지우지 않는다
    assert left(conn, uid) == {"users": 1, "consents": 1, "sessions": 2}
    assert left(conn, other) == {"users": 1, "consents": 1, "sessions": 1}
    assert forgot == []
    assert not any("FOR UPDATE" in sql for sql in sqls)  # users 줄을 잠그기 전에 거절한다


@pytest.mark.parametrize("path, body", [("/api/me/withdraw", {"delete_reviews": False}), ("/api/me/restart", {})])
@pytest.mark.parametrize("me_id", [None, "1", True, 1.5])  # None은 칸을 뺀다
def test_me_id_must_be_int(conn, client, fake_clock, forgot, path, body, me_id):
    uid = add_user(conn, email="s17deltest01@gmail.com", onboarded_at=None)
    r = post(client, path, f"{SESSION}={session_of(conn, uid)}", body | ({} if me_id is None else {"me_id": me_id}))
    assert r.status_code == 422
    assert count(conn, users, uid) == 1
    assert forgot == []


@pytest.mark.parametrize(
    "path, body",
    [
        ("/api/me/withdraw", {}),
        ("/api/me/withdraw", {"delete_reviews": "true"}),
        ("/api/me/withdraw", {"delete_reviews": False, "x": 1}),
        ("/api/me/restart", {"x": 1}),
    ],
)
def test_body_shape_with_me_id_is_422(conn, client, fake_clock, forgot, path, body):
    # me_id가 맞아도 나머지 칸이 틀리면 지우지 않는다(me_id 때문이 아니라 이 칸 때문에 422인지 본다)
    uid = add_user(conn, email="s17deltest01@gmail.com", onboarded_at=None)
    assert post(client, path, f"{SESSION}={session_of(conn, uid)}", {"me_id": uid} | body).status_code == 422
    assert count(conn, users, uid) == 1
    assert forgot == []


# 해지 판정(4-8절 1단계, 4-9절, S31). 한국 시각 8시는 UTC로 전날이라, 날짜를 한국 시간으로 세는지 함께 본다.
NOTIFIED = datetime(2026, 10, 26, 8, 0, tzinfo=KST)


def noticed(conn, notified_at=NOTIFIED, objection_at=None):
    """경고 한 줄과 해지 알림이 있는 계정. 두 줄이 지워지지 않으면 users 줄도 외래 키에 막힌다."""
    uid = with_rows(conn, email=EMAIL)
    conn.execute(account_warnings.insert().values(user_id=uid, reason="욕설", warned_at=notified_at))
    conn.execute(
        termination_notices.insert().values(user_id=uid, reason="다시 욕설", notified_at=notified_at, objection_at=objection_at)
    )
    return uid


def records(conn):
    return conn.execute(select(termination_records).where(termination_records.c.email_hash == email_hash(EMAIL))).all()


def holds(conn):
    return conn.execute(select(objection_holds).where(objection_holds.c.email == EMAIL)).all()


@pytest.mark.parametrize(
    ("notified_at", "withdrawn_at", "expires_at"),
    [
        # 알린 날을 빼고 7일째(11/2)가 끝날 때까지가 이의 기간이다(약관 제10조 3항)
        (NOTIFIED, datetime(2026, 11, 2, 23, 59, tzinfo=KST), date(2027, 5, 2)),
        # 6개월 뒤에 같은 날이 없으면 그 달 말일이다
        (datetime(2026, 12, 29, 9, 0, tzinfo=KST), datetime(2026, 12, 31, 9, 0, tzinfo=KST), date(2027, 6, 30)),
    ],
)
def test_withdraw_in_objection_period_is_termination(conn, fake_clock, forgot, notified_at, withdrawn_at, expires_at):
    uid = noticed(conn, notified_at)
    fake_clock.now = withdrawn_at
    delete_user(conn, uid, reason="탈퇴", delete_reviews=False)
    # 해지된 날은 탈퇴한 날이다(4-9절)
    assert [r._asdict() for r in records(conn)] == [
        {
            "email_hash": email_hash(EMAIL),
            "reason": "다시 욕설",
            "notified_at": notified_at,
            "terminated_at": withdrawn_at,
            "expires_at": expires_at,
        }
    ]
    assert holds(conn) == []
    assert forgot == [(uid, False, None, True)]
    assert left(conn, uid) == GONE


def test_withdraw_after_objection_period_is_not_termination(conn, fake_clock, forgot):
    # 기간이 지났는데 아직 해지하지 않은 사이의 탈퇴는 해지로 보지 않는다(12절 질문 2)
    uid = noticed(conn)
    fake_clock.now = datetime(2026, 11, 3, tzinfo=KST)
    delete_user(conn, uid, reason="탈퇴", delete_reviews=False)
    assert (records(conn), holds(conn)) == ([], [])
    assert forgot == [(uid, False, None, True)]
    assert left(conn, uid) == GONE


def test_withdraw_during_objection_keeps_hold(conn, fake_clock, forgot):
    # 이의 기간이 지나도 결과가 나오기 전이면 보관한다(4-9절)
    objection_at = NOTIFIED + timedelta(days=2)
    uid = noticed(conn, objection_at=objection_at)
    fake_clock.now = datetime(2026, 11, 5, 9, 0, tzinfo=KST)
    delete_user(conn, uid, reason="탈퇴", delete_reviews=False)
    [hold] = holds(conn)
    assert hold._asdict() == {
        "id": hold.id,
        "email": EMAIL,
        "reason": "다시 욕설",
        "notified_at": NOTIFIED,
        "objection_at": objection_at,
        "withdrawn_at": fake_clock.now,
    }
    assert records(conn) == []
    assert forgot == [(uid, False, hold.id, True)]  # 관련 게시물을 결과가 나올 때까지 두라고 넘긴다
    assert left(conn, uid) == GONE


@pytest.mark.parametrize("objection_at", [None, NOTIFIED + timedelta(days=2)])
def test_terminate_records(conn, fake_clock, forgot, objection_at):
    # 운영 명령의 해지(S32): 이의 없이 기간이 끝난 다음 날(알린 날 + 8일), 또는 이의 검토 결과가 해지일 때. 해지된 날은 실행한 날이다
    uid = noticed(conn, objection_at=objection_at)
    fake_clock.now = datetime(2026, 11, 3, tzinfo=KST)
    delete_user(conn, uid, reason=TERMINATE, delete_reviews=False)
    assert [(r.terminated_at, r.expires_at) for r in records(conn)] == [(fake_clock.now, date(2027, 5, 3))]
    assert holds(conn) == []
    assert forgot == [(uid, False, None, True)]
    assert left(conn, uid) == GONE


@pytest.mark.parametrize(
    ("has_notice", "now", "code"),
    [
        (False, datetime(2026, 11, 10, tzinfo=KST), "no_notice"),  # 알리지 않고 해지하면 기록 없이 지워진다
        (True, datetime(2026, 11, 2, 23, 59, tzinfo=KST), "objection_period"),  # 이의 기간이 끝나기 전(약관 제10조 3항)
    ],
)
def test_terminate_refused(conn, fake_clock, forgot, has_notice, now, code):
    uid = noticed(conn) if has_notice else with_rows(conn, email=EMAIL)
    fake_clock.now = now
    with pytest.raises(TerminateRefused, match=f"^{code}$"):
        delete_user(conn, uid, reason=TERMINATE, delete_reviews=False)
    assert (count(conn, users, uid), records(conn), forgot) == (1, [], [])


def test_terminate_refused_in_period_with_objection(conn, fake_clock, forgot):
    # 이의를 냈어도 이의 기간이 끝나야 해지한다(약관 제10조 3항, S32 개발자 정함)
    uid = noticed(conn, objection_at=NOTIFIED + timedelta(days=2))
    fake_clock.now = datetime(2026, 11, 2, 23, 59, tzinfo=KST)
    with pytest.raises(TerminateRefused, match="^objection_period$"):
        delete_user(conn, uid, reason=TERMINATE, delete_reviews=False)
    assert (count(conn, users, uid), records(conn), forgot) == (1, [], [])


@pytest.mark.parametrize("objection_at", [None, NOTIFIED + timedelta(days=2)])
def test_purge_skips_termination(conn, fake_clock, forgot, objection_at):
    # 시험 계정 지우기(S30)는 판정을 건너뛴다. 팀원 Gmail로 해지 기록이나 보관 줄이 남으면 안 된다(S30 보안 리뷰)
    uid = noticed(conn, objection_at=objection_at)
    fake_clock.now = NOTIFIED + timedelta(days=3)
    delete_user(conn, uid, reason=PURGE, delete_reviews=True)
    assert (records(conn), holds(conn)) == ([], [])
    assert forgot == [(uid, True, None, True)]
    assert left(conn, uid) == GONE


# 파기 요청 목록(4-8절 2단계, 5-3절, S33). 가짜 시계는 10/26 9시라 기한(올린 날 + 5일)은 10/31이다.
SENT_TO = "mis@kookmin.ac.kr"
ALERT = "[Konnect 파기] 동문 정보 파기 요청 {}건(기한 10월 31일)"


@pytest.fixture
def alerts(monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "send_team", lambda subject, body: sent.append((subject, body)))
    return sent


def provide(conn, uid, department="경영정보학부", name="김선배", student_no="15"):
    """그 학과에 준 제공 기록 한 줄과 그 묶음 기록(4-10절). 이름·학번은 준 때의 값이다."""
    b = alumni_provision_batches
    batch = conn.scalar(
        b.insert().values(department=department, sent_to=SENT_TO, provided_at=AT, count=1, fields=["이름"]).returning(b.c.id)
    )
    conn.execute(
        alumni_provisions.insert().values(
            user_id=uid, department=department, sent_to=SENT_TO, provided_at=AT, batch_id=batch, name=name, student_no=student_no
        )
    )


def requests(conn):
    d = destruction_requests.c
    got = conn.execute(select(d.user_id, d.department, d.name, d.student_no, d.added_at)).all()
    return sorted(got, key=lambda r: (r.user_id or 0, r.department))  # 비운 사람 번호가 앞이다


def withdraw(client, conn, uid):
    return post(client, "/api/me/withdraw", f"{SESSION}={session_of(conn, uid)}", {"me_id": uid, "delete_reviews": False})


def put_share(client, conn, uid, agreed, me_id=None):
    cookie = f"{SESSION}={session_of(conn, uid)}"
    body = {"me_id": uid if me_id is None else me_id, "agreed": agreed}
    return client.put("/api/me/consents/alumni_share", json=body, headers={"cookie": cookie})


def test_withdraw_turns_provisions_into_requests(conn, client, fake_clock, alerts):
    uid = add_user(conn, email=EMAIL, **ALUMNI)
    provide(conn, uid, name="김예전")  # 준 뒤 이름을 바꿨다. 학과가 받은 값으로 적는다
    provide(conn, uid)  # 같은 학과에 두 번 줬어도 한 줄이고, 받은 값을 모두 적는다
    provide(conn, uid, "경영학부")
    # 다른 사람의 처리 전 줄은 이 사람의 줄을 막지 않는다
    other = add_user(conn, email="s33deltest02@gmail.com", **ALUMNI)
    provide(conn, other)
    conn.execute(destruction_requests.insert().values(user_id=other, department="경영정보학부", name="김선배", student_no="15", added_at=AT))
    assert withdraw(client, conn, uid).status_code == 204
    # 학과마다 한 줄(학과, 이름, 학번, 올린 날)이고, 그 사람의 제공 기록은 이 줄만 남는다. 사람 번호는 비운다(7절)
    now = fake_clock.now
    assert requests(conn) == [
        (None, "경영정보학부", "김선배, 김예전", "15", now),
        (None, "경영학부", "김선배", "15", now),
        (other, "경영정보학부", "김선배", "15", AT),
    ]
    assert (count(conn, alumni_provisions, uid), count(conn, alumni_provisions, other)) == (0, 1)
    assert conn.scalar(select(func.count()).select_from(alumni_provision_batches)) == 4  # 묶음 기록은 계속 둔다
    # 거래가 끝난 뒤 한 통이다(5-3절)
    [(subject, body)] = alerts
    assert subject == ALERT.format(2)
    assert "경영정보학부 김선배, 김예전 15학번, 올린 날 10월 26일, 기한 10월 31일" in body


def test_withdraw_without_provisions_sends_no_alert(conn, client, fake_clock, alerts):
    uid = add_user(conn, email=EMAIL, **ALUMNI)
    assert withdraw(client, conn, uid).status_code == 204
    assert (requests(conn), alerts) == ([], [])


def test_withdraw_alumni_share_requests_destruction(conn, client, fake_clock, alerts):
    # 동의를 거둘 때도 같은 목록에 올린다(DIFF-161). 제공 기록은 학과에 요청한 뒤 지운다(destruction-done, S34)
    uid = add_user(conn, email=EMAIL, **ALUMNI)
    conn.execute(consents.insert().values(user_id=uid, kind="alumni_share", agreed=True, department="경영정보학부", at=AT))
    provide(conn, uid)
    assert put_share(client, conn, uid, False).status_code == 200
    assert requests(conn) == [(uid, "경영정보학부", "김선배", "15", fake_clock.now)]
    assert count(conn, alumni_provisions, uid) == 1
    assert [subject for subject, _ in alerts] == [ALERT.format(1)]
    # 같은 답은 거두기가 아니고, 처리 전 줄이 있으면 탈퇴해도 더 올리지 않는다
    assert put_share(client, conn, uid, False).status_code == 200
    assert withdraw(client, conn, uid).status_code == 204
    assert requests(conn) == [(None, "경영정보학부", "김선배", "15", fake_clock.now)]
    assert len(alerts) == 1


def test_withdraw_alumni_share_from_other_account_is_refused(conn, client, fake_clock, alerts):
    # 다른 탭에서 계정이 바뀐 뒤 옛 탭이 거두기를 보내면, 제공 기록이 있어도 파기 요청도 알림도 남기지 않는다(6-8절)
    uid = add_user(conn, email=EMAIL, **ALUMNI)
    conn.execute(consents.insert().values(user_id=uid, kind="alumni_share", agreed=True, department="경영정보학부", at=AT))
    provide(conn, uid)
    r = put_share(client, conn, uid, False, me_id=uid + 1)
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "account_changed"}})
    assert requests(conn) == []
    assert alerts == []
    assert count(conn, alumni_provisions, uid) == 1
    assert put_share(client, conn, uid, False).status_code == 200  # 같은 번호면 거두어진다


def test_rolled_back_withdrawal_sends_no_alert(conn, client, fake_clock, alerts, monkeypatch):
    # 확정하지 못한 거래가 올린 줄은 알리지 않는다(응답 뒤 작업은 Conn을 확정한 뒤에만 돈다)
    def boom(conn, user_id, delete_reviews, hold_id):
        raise RuntimeError("forget_user 실패")

    monkeypatch.setattr(delete, "FORGET", [boom])
    uid = add_user(conn, email=EMAIL, **ALUMNI)
    provide(conn, uid)
    with pytest.raises(RuntimeError):
        withdraw(client, conn, uid)
    assert (count(conn, users, uid), requests(conn), alerts) == (1, [], [])


def test_alert_failure_keeps_withdrawal(conn, client, fake_clock, monkeypatch):
    def fail(subject, body):
        raise mail.MailError("SMTP_HOST가 비었다")

    monkeypatch.setattr(mail, "send_team", fail)
    uid = add_user(conn, email=EMAIL, **ALUMNI)
    provide(conn, uid)
    assert withdraw(client, conn, uid).status_code == 204
    # 줄은 남아 책임자가 매일 destruction-list로 본다(5-3절)
    assert (count(conn, users, uid), len(requests(conn))) == (0, 1)
