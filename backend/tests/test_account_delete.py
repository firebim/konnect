"""계정 지우기와 로그아웃·탈퇴·처음부터(server.md S17, account 명세 4-8·6-9·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 진짜 세션 쿠키로 한다. 늘린 쿠키와 지우는 쿠키가 한 응답에 같이 실리는지 보려는 것이다(S9 리뷰).
"""

from datetime import datetime
from http.cookies import SimpleCookie

import pytest
from fastapi import Response
from sqlalchemy import event, func, select
from test_api_me import NEW_STUDENT
from test_api_signup import EMAIL, REQUIRED, chose, fake_keys, send, started  # noqa: F401  fake_keys는 시험 도구다
from test_programs_query import ALL, record, rows
from test_tables_account import AT, add_user
from test_tables_notices import add_notice, board  # noqa: F401  board는 시험 도구다

from konnect.account import delete
from konnect.account.delete import delete_user
from konnect.account.session import SESSION, current_user, login
from konnect.api.main import app
from konnect.account.signup import SIGNUP
from konnect.core.clock import KST
from konnect.core.tables.account import consents, sessions, users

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
    # users 줄을 지우기 전에 불렀다. hold_id는 이의 검토 보관 줄(S31)이 생기기 전까지 None이다.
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
    r = post(client, "/api/me/withdraw", f"{SESSION}={session_of(conn, uid)}", {"delete_reviews": False})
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
    r = post(client, "/api/me/withdraw", f"{SESSION}={session_of(conn, uid)}", {"delete_reviews": True})
    assert (r.status_code, r.json()["detail"]) == (403, {"code": "not_yet"})
    assert left(conn, uid) == {"users": 1, "consents": 1, "sessions": 2}
    assert forgot == []


def test_withdraw_delete_reviews_from_nov6(conn, client, fake_clock, forgot):
    fake_clock.now = NOV6
    uid = with_rows(conn, email="s17deltest01@gmail.com")
    r = post(client, "/api/me/withdraw", f"{SESSION}={session_of(conn, uid)}", {"delete_reviews": True})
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
    r = post(client, "/api/me/restart", f"{SESSION}={session_of(conn, uid)}")
    assert (r.status_code, set_cookies(r)) == (204, [(SESSION, "", "0")])
    assert left(conn, uid) == GONE
    assert forgot == [(uid, False, None, True)]
    # 같은 이메일로 처음부터 다시 가입된다
    assert send(client, "POST", chose(client, "alumni"), {"agreements": REQUIRED}).status_code == 201


def test_restart_after_onboarding(conn, client, fake_clock, forgot):
    uid = with_rows(conn, email="s17deltest01@gmail.com", onboarded_at=AT)
    r = post(client, "/api/me/restart", f"{SESSION}={session_of(conn, uid)}")
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "already_onboarded"})
    assert left(conn, uid) == {"users": 1, "consents": 1, "sessions": 2}
    assert forgot == []


def test_restart_locks_before_reading_onboarded(conn, client, fake_clock):
    # 다른 창의 온보딩(S15)과 겹쳐도 마친 계정을 지우지 않게, users 줄을 잠그는 문장에서 onboarded를 본다(F33 ② 보안 리뷰)
    uid = add_user(conn, email="s17deltest01@gmail.com")
    cookie = f"{SESSION}={session_of(conn, uid)}"
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    assert post(client, "/api/me/restart", cookie).status_code == 204
    first = next(sql for sql in sqls if "FROM users" in sql)
    assert "onboarded_at" in first and "FOR UPDATE" in first


def test_onboarding_after_restart_is_401(conn, client, fake_clock, monkeypatch):
    # 로그인 확인을 지난 다른 창의 온보딩이 처음부터 뒤에 와도 지운 계정을 되살리지 않는다(F33 ② 보안 리뷰)
    uid = add_user(conn, email="s17deltest01@gmail.com")
    assert post(client, "/api/me/restart", f"{SESSION}={session_of(conn, uid)}").status_code == 204
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: uid)
    r = client.post("/api/me/onboarding", json=NEW_STUDENT)
    assert (r.status_code, r.json()["detail"]) == (401, {"code": "not_logged_in"})
    assert count(conn, users, uid) == 0
