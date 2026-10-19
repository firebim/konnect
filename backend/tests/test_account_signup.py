# 가입 중 쿠키(account 명세 4-3, 10절, 작업 목록 server.md S9) 시험. 가짜 키와 가짜 시계를 쓴다.
from datetime import timedelta
from http.cookies import SimpleCookie

import pytest
from fastapi import HTTPException, Request, Response

from konnect.account.session import SESSION, write_cookie
from konnect.account.signup import SIGNUP, read_signup, start_signup


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    # --env-file로 실행해도 .env의 값 대신 가짜 키를 쓴다.
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    monkeypatch.setenv("EMAIL_HASH_KEY", "test-email-hash-key-000000000000")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)  # 없으면 서버로 본다
    monkeypatch.setenv("APP_URL", "http://127.0.0.1:5173")  # .env의 APP_URL에 경로가 있어도 쿠키 Path는 "/"로 본다


def started():
    response = Response()
    start_signup(response, "konnectsample01@gmail.com", "Konnect.Sample01+abc@gmail.com")
    return SimpleCookie(response.headers["set-cookie"])[SIGNUP]


def request_with(value, name=SIGNUP):
    return Request({"type": "http", "headers": [(b"cookie", f"{name}={value}".encode())]})


def no_signup(request):
    with pytest.raises(HTTPException) as e:
        read_signup(request)
    assert (e.value.status_code, e.value.detail) == (401, {"code": "no_signup"})


def test_read_back(fake_clock):
    data = read_signup(request_with(started().value))
    assert data == {
        "email": "konnectsample01@gmail.com",
        "sent_to": "Konnect.Sample01+abc@gmail.com",
        "role": None,
        "exp": int((fake_clock.now + timedelta(minutes=30)).timestamp()),
    }


def test_cookie_flags(fake_clock, monkeypatch):
    cookie = started()
    assert (cookie["httponly"], cookie["samesite"], cookie["secure"]) == (True, "lax", True)
    assert (cookie["max-age"], cookie["path"]) == ("1800", "/")
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.setenv("APP_URL", "https://kitri.kookmin.ac.kr/konnect")
    cookie = started()
    assert (cookie["secure"], cookie["path"]) == ("", "/konnect")


def test_expires_in_30_minutes(fake_clock):
    value = started().value
    fake_clock.now += timedelta(minutes=29, seconds=59)
    assert read_signup(request_with(value))["role"] is None
    fake_clock.now += timedelta(seconds=1)
    no_signup(request_with(value))


def test_tampered(fake_clock):
    body, mac = started().value.split(".")
    no_signup(request_with(f"{body}.{mac[:-1]}{'0' if mac[-1] != '0' else '1'}"))
    no_signup(request_with(f"{body}x.{mac}"))
    no_signup(request_with(f"{body}.{mac}é"))  # ASCII가 아닌 글자도 500이 아니라 401이다
    no_signup(request_with("garbage"))
    no_signup(Request({"type": "http", "headers": []}))


def test_session_cookie_is_not_signup(fake_clock):
    # 같은 키로 서명해도 용도가 다르면 맞지 않는다(S6 보안 리뷰).
    response = Response()
    data = {"email": "konnectsample01@gmail.com", "sent_to": "a@gmail.com", "role": "student"}
    write_cookie(response, SESSION, data | {"exp": int((fake_clock.now + timedelta(days=1)).timestamp())})
    no_signup(request_with(SimpleCookie(response.headers["set-cookie"])[SESSION].value))
