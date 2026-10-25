# 로그인 상태(account 명세 4-4, 10절, 작업 목록 server.md S9) 시험. 가짜 키와 가짜 시계를 쓴다.
import base64
import hashlib
import json
from datetime import timedelta
from http.cookies import SimpleCookie

import pytest
from fastapi import FastAPI, Response
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_tables_account import add_user

from konnect.account.session import SESSION, LoggedIn, current_user, drop_expired_sessions, login, write_cookie
from konnect.api.deps import Conn
from konnect.api.main import app
from konnect.core.tables.account import sessions

DAY = timedelta(days=1)
# 로그인이 없어도 되는 경로(4-4절). /api/alumni-files/는 앞부분으로 본다.
PUBLIC = {
    "/api/health", "/api/auth/code", "/api/auth/verify", "/api/auth/logout", "/api/signup",
    "/api/auth/google", "/api/auth/google/callback",  # 구글 로그인(로그인 전에 부르는 경로)
}

# 로그인과 로그인이 필요한 요청만 있는 시험용 앱. 진짜 app에 경로를 붙이지 않는다.
probe = FastAPI()


@probe.post("/login/{user_id}")
def do_login(user_id: int, response: Response, conn: Conn):
    login(conn, response, user_id)


@probe.get("/me")
def me(user_id: LoggedIn):
    return {"user_id": user_id}


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    # --env-file로 실행해도 .env의 값 대신 가짜 키를 쓴다.
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    monkeypatch.setenv("EMAIL_HASH_KEY", "test-email-hash-key-000000000000")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)  # 없으면 서버로 본다
    monkeypatch.setenv("APP_URL", "http://127.0.0.1:5173")  # .env의 APP_URL에 경로가 있어도 쿠키 Path는 "/"로 본다


@pytest.fixture
def web(conn):
    # Secure 쿠키라 http인 시험 주소로는 쿠키 통이 보내지 않는다. 쿠키는 늘 직접 실어 보낸다.
    return TestClient(probe)


@pytest.fixture
def user(conn):
    return add_user(conn, email="s9sessiontest01@gmail.com")


def cookie_of(response):
    return SimpleCookie(response.headers["set-cookie"])[SESSION]


def logged_in(web, user):
    return cookie_of(web.post(f"/login/{user}"))


def get_me(web, value):
    return web.get("/me", headers={"cookie": f"{SESSION}={value}".encode()})  # bytes라야 ASCII가 아닌 글자도 실린다


def not_logged_in(response):
    assert (response.status_code, response.json()) == (401, {"detail": {"code": "not_logged_in"}})


def rows(conn):
    return conn.execute(select(sessions)).all()


def test_login(conn, web, user, fake_clock, monkeypatch):
    cookie = logged_in(web, user)
    assert (cookie["httponly"], cookie["samesite"], cookie["secure"], cookie["path"]) == (True, "lax", True, "/")
    assert cookie["max-age"] == str(90 * 86400)
    [row] = rows(conn)
    assert (row.user_id, row.max_expires_at) == (user, fake_clock.now + 365 * DAY)
    assert len(row.token_hash) == 64 and row.token_hash not in cookie.value  # 토큰의 SHA256만 둔다
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.setenv("APP_URL", "https://kitri.kookmin.ac.kr/konnect")
    cookie = logged_in(web, user)
    assert (cookie["secure"], cookie["path"]) == ("", "/konnect")


def test_request_extends_cookie_not_row(conn, web, user, fake_clock):
    old = logged_in(web, user).value
    before = rows(conn)
    fake_clock.now += 30 * DAY
    response = get_me(web, old)
    assert response.json() == {"user_id": user}
    new = cookie_of(response)
    assert new["max-age"] == str(90 * 86400)
    assert rows(conn) == before  # 요청이 와도 sessions 줄을 고쳐 쓰지 않는다
    fake_clock.now += 60 * DAY  # 로그인 90일 뒤: 처음 쿠키는 지났고 늘린 쿠키는 된다
    not_logged_in(get_me(web, old))
    assert get_me(web, new.value).status_code == 200


def test_90_days_without_request(web, user, fake_clock):
    value = logged_in(web, user).value
    fake_clock.now += 90 * DAY - timedelta(seconds=1)
    assert get_me(web, value).status_code == 200
    fake_clock.now += timedelta(seconds=1)
    not_logged_in(get_me(web, value))


def test_one_year_after_login(web, user, fake_clock):
    login_at = fake_clock.now
    value = logged_in(web, user).value
    for _ in range(4):  # 80일마다 열면 계속 로그인돼 있다
        fake_clock.now += 80 * DAY
        cookie = cookie_of(get_me(web, value))
        value = cookie.value
    assert cookie["max-age"] == str(45 * 86400)  # 320일째: 최대 만료(로그인 + 1년)를 넘지 않는다
    fake_clock.now = login_at + 365 * DAY
    not_logged_in(get_me(web, value))
    # 쿠키 만료를 멀리 적어 서명해도 DB의 최대 만료로 막는다.
    response = Response()
    write_cookie(response, SESSION, {"token": _token(value), "exp": int((fake_clock.now + DAY).timestamp())})
    not_logged_in(get_me(web, cookie_of(response).value))


def _token(value):
    """쿠키 값에서 토큰을 꺼낸다."""
    body = value.split(".")[0]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))["token"]


def test_tampered_or_unknown(conn, web, user, fake_clock):
    value = logged_in(web, user).value
    body, mac = value.split(".")
    not_logged_in(get_me(web, f"{body}.{mac[:-1]}{'0' if mac[-1] != '0' else '1'}"))
    not_logged_in(get_me(web, f"{body}.{mac}é"))
    not_logged_in(web.get("/me"))
    conn.execute(sessions.delete())  # 로그아웃·탈퇴로 줄이 지워진 쿠키
    not_logged_in(get_me(web, value))


def test_drop_expired_sessions(conn, web, user, fake_clock):
    logged_in(web, user)
    fake_clock.now += 30 * DAY
    second = hashlib.sha256(_token(logged_in(web, user).value).encode()).hexdigest()
    fake_clock.now += 335 * DAY  # 첫 로그인 1년 뒤
    drop_expired_sessions(conn)
    assert [row.token_hash for row in rows(conn)] == [second]


def needs_login(dependant):
    return any(d.call is current_user or needs_login(d) for d in dependant.dependencies)


def api_routes(routes):
    """(전체 경로, 의존성)을 낸다. include_router가 감싼 라우터는 풀어서 접두 경로가 붙은 경로를 본다."""
    for r in routes:
        if isinstance(r, APIRoute):
            yield r.path, r.dependant
        elif hasattr(r, "effective_route_contexts"):
            for c in r.effective_route_contexts():
                yield c.path, c.dependant


def test_api_routes_need_login():
    # 경로가 늘어도 이 시험이 지킨다. 로그인 없는 목록(4-4절) 밖의 /api 경로는 모두 로그인 확인을 거친다.
    found = {p: needs_login(d) for p, d in api_routes(app.routes) if p.startswith("/api/")}
    assert {"/api/health", "/api/me"} <= found.keys()  # 감싼 라우터까지 보지 못하면 0개라 아무것도 못 지킨다
    open_routes = [p for p, ok in found.items() if not ok]
    assert [p for p in open_routes if p not in PUBLIC and not p.startswith("/api/alumni-files/")] == []
    # 검사가 로그인 확인이 없는 경로를 잡는지 본다.
    by_path = {p: needs_login(d) for p, d in api_routes(probe.routes)}
    assert by_path == {"/login/{user_id}": False, "/me": True}
