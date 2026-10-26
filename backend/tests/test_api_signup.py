"""가입 중 API(server.md S12, account 명세 4-3·4-5·6-4·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
가입 중 쿠키는 인증을 마친 때처럼 start_signup으로 만들어 요청 머리에 싣는다. 가짜 키와 가짜 시계를 쓴다.
"""

from datetime import date, datetime, timedelta
from http.cookies import SimpleCookie

import pytest
from fastapi import Response
from sqlalchemy import func, select
from test_tables_account import add_user

from konnect.account.email import email_hash
from konnect.account.session import SESSION
from konnect.account.signup import SIGNUP, start_signup
from konnect.core.clock import KST
from konnect.core.tables.account import consents, sessions, termination_records, users

EMAIL = "s12signup01@gmail.com"
SENT_TO = "S12.Signup01+abc@gmail.com"
REQUIRED = {"age14": True, "service": True}
NO_SIGNUP = (401, {"code": "no_signup"})
NOV7 = datetime(2026, 11, 7, tzinfo=KST)


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    # --env-file로 실행해도 .env의 값 대신 가짜 값을 쓴다.
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    monkeypatch.setenv("EMAIL_HASH_KEY", "test-email-hash-key-000000000000")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    monkeypatch.setenv("APP_URL", "http://127.0.0.1:5173")
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2000-01-01T00:00:00+09:00")
    monkeypatch.delenv("SIGNUP_TEST_EMAILS", raising=False)


def started():
    """처음 이메일의 인증을 마친 가입 중 쿠키 값(S11). 신분은 아직 고르지 않았다."""
    response = Response()
    start_signup(response, EMAIL, SENT_TO)
    return SimpleCookie(response.headers["set-cookie"])[SIGNUP].value


def send(client, method, value, body=None):
    return client.request(method, "/api/signup", json=body, headers={"cookie": f"{SIGNUP}={value}"})


def cookies_of(response):
    return {name: m for h in response.headers.get_list("set-cookie") for name, m in SimpleCookie(h).items()}


def chose(client, role):
    """신분을 고른 가입 중 쿠키 값."""
    return cookies_of(send(client, "PUT", started(), {"role": role}))[SIGNUP].value


def error(response):
    return response.status_code, response.json()["detail"]


def user_count(conn):
    return conn.scalar(select(func.count()).select_from(users).where(users.c.email == EMAIL))


def consent_rows(conn, uid):
    c = consents.c
    return conn.execute(select(c.kind, c.agreed, c.department).where(c.user_id == uid).order_by(c.id)).all()


def test_get_state(client, fake_clock):
    r = send(client, "GET", started())
    assert r.status_code == 200
    # 정리한 주소(EMAIL)는 주지 않는다
    assert r.json() == {
        "sent_to": SENT_TO, "role": None, "department": "경영정보학부", "expires_at": "2026-10-26T09:30:00+09:00", "google": False,
    }


def test_state_says_google_signup(client, fake_clock):
    # 구글 로그인으로 온 가입(쿠키에 sub가 있음)이면 Gmail이어도 화면이 아이디·인증번호 칸 없이 연다(account 3-2절)
    response = Response()
    start_signup(response, EMAIL, "S12.Signup01@gmail.com", "s12-google-sub")
    value = SimpleCookie(response.headers["set-cookie"])[SIGNUP].value
    assert send(client, "GET", value).json()["google"] is True
    r = send(client, "PUT", value, {"role": "student"})
    assert r.json()["google"] is True
    assert send(client, "GET", cookies_of(r)[SIGNUP].value).json()["google"] is True  # 약관에서 뒤로 와 다시 읽어도 구글 가입이다


@pytest.mark.parametrize(
    "method, body", [("GET", None), ("PUT", {"role": "student"}), ("POST", {"agreements": REQUIRED})]
)
def test_no_signup(client, conn, fake_clock, method, body):
    value = started()
    head, mac = value.split(".")
    assert error(send(client, method, f"{head}.{mac[:-1]}{'0' if mac[-1] != '0' else '1'}", body)) == NO_SIGNUP
    assert error(client.request(method, "/api/signup", json=body)) == NO_SIGNUP
    fake_clock.now += timedelta(minutes=30)
    assert error(send(client, method, value, body)) == NO_SIGNUP
    assert user_count(conn) == 0


def test_put_role_keeps_exp(client, fake_clock):
    value = started()
    fake_clock.now += timedelta(minutes=10)
    r = send(client, "PUT", value, {"role": "alumni"})
    assert r.json() == {
        "sent_to": SENT_TO, "role": "alumni", "department": "경영정보학부", "expires_at": "2026-10-26T09:30:00+09:00", "google": False,
    }
    cookie = cookies_of(r)[SIGNUP]
    assert cookie["max-age"] == str(20 * 60)  # 30분이 늘지 않는다
    assert send(client, "GET", cookie.value).json()["role"] == "alumni"
    assert send(client, "PUT", cookie.value, {"role": "student"}).json()["role"] == "student"  # 다시 고를 수 있다
    fake_clock.now += timedelta(minutes=20)
    assert error(send(client, "GET", cookie.value)) == NO_SIGNUP


@pytest.mark.parametrize("role", ["admin", "", "Student"])
def test_bad_role(client, fake_clock, role):
    r = send(client, "PUT", started(), {"role": role})
    assert error(r) == (400, {"code": "bad_role"})
    assert SIGNUP not in cookies_of(r)


@pytest.mark.parametrize("body", [{"role": 5}, {"role": None}, {}])
def test_role_shape_is_422(client, fake_clock, body):
    assert send(client, "PUT", started(), body).status_code == 422


@pytest.mark.parametrize(
    "role, agreements, code",
    [
        (None, REQUIRED, "role_missing"),
        ("student", {"age14": True, "service": False}, "required_missing"),
        ("student", {"service": True, "opt_info": True}, "required_missing"),
        ("alumni", {"age14": False, "service": True}, "required_missing"),
        ("student", REQUIRED | {"opt_career": False}, "bad_consent"),
        ("student", REQUIRED | {"marketing": True}, "bad_consent"),
        ("alumni", REQUIRED | {"opt_info": True}, "bad_consent"),
    ],
)
def test_post_errors(client, conn, fake_clock, role, agreements, code):
    value = chose(client, role) if role else started()
    assert error(send(client, "POST", value, {"agreements": agreements})) == (400, {"code": code})
    assert user_count(conn) == 0


@pytest.mark.parametrize("body", [{"agreements": REQUIRED | {"opt_info": "true"}}, {"agreements": {"age14": 1, "service": 1}}, {}])
def test_post_shape_is_422(client, conn, fake_clock, body):
    assert send(client, "POST", chose(client, "student"), body).status_code == 422
    assert user_count(conn) == 0


def test_post_student(client, conn, fake_clock):
    r = send(client, "POST", chose(client, "student"), {"agreements": REQUIRED | {"opt_info": True}})
    assert r.status_code == 201
    me = r.json()
    user = conn.execute(select(users).where(users.c.email == EMAIL)).one()
    assert (me["id"], me["role"], me["department"], me["onboarded"]) == (user.id, "student", "경영정보학부", False)
    assert (me["consents"], me["notify_deadline"], me["student"]["is_intl"]) == ({"opt_info": True}, True, False)
    now = fake_clock.now
    assert (user.created_at, user.terms_version, user.terms_agreed_at) == (now, "2026-10-26", now)
    assert (user.name, user.onboarded_at, user.alumni_share_reask) == (None, None, False)
    assert consent_rows(conn, user.id) == [("opt_info", True, None)]
    cookies = cookies_of(r)
    assert (cookies[SIGNUP].value, cookies[SIGNUP]["max-age"]) == ("", "0")  # 가입 중 쿠키를 지운다
    # 붙인 세션 쿠키로 로그인돼 있다
    again = client.get("/api/me", headers={"cookie": f"{SESSION}={cookies[SESSION].value}"})
    assert (again.status_code, again.json()) == (200, me)


def test_post_alumni_consents(client, conn, fake_clock):
    agreements = REQUIRED | {"opt_career": True, "alumni_share": True}
    me = send(client, "POST", chose(client, "alumni"), {"agreements": agreements}).json()
    assert (me["role"], me["consents"], me["notify_deadline"]) == ("alumni", {"opt_career": True, "alumni_share": True}, None)
    # 동문 정보 줄에는 그때의 받는 학과 이름을 적는다(4-5절)
    assert consent_rows(conn, me["id"]) == [("opt_career", True, None), ("alumni_share", True, "경영정보학부")]


@pytest.mark.parametrize(
    "role, agreements",
    [("student", REQUIRED), ("student", REQUIRED | {"opt_info": False}), ("alumni", REQUIRED | {"opt_career": False, "alumni_share": False})],
)
def test_not_agreed_leaves_no_rows(client, conn, fake_clock, role, agreements):
    me = send(client, "POST", chose(client, role), {"agreements": agreements}).json()
    assert set(me["consents"].values()) == {False}
    assert consent_rows(conn, me["id"]) == []


def test_double_press_logs_into_same_account(client, conn, fake_clock):
    value = chose(client, "student")
    first = send(client, "POST", value, {"agreements": REQUIRED | {"opt_info": True}})
    second = send(client, "POST", value, {"agreements": REQUIRED})
    assert (second.status_code, second.json()) == (201, first.json())
    uid = first.json()["id"]
    assert user_count(conn) == 1
    assert consent_rows(conn, uid) == [("opt_info", True, None)]  # 두 번째 동의는 쌓지 않는다
    assert conn.scalar(select(func.count()).select_from(sessions).where(sessions.c.user_id == uid)) == 2
    assert cookies_of(second)[SESSION].value


def test_existing_account_with_other_role(client, conn, fake_clock):
    # 가입 중에 같은 이메일의 계정이 생겼으면 그 계정으로 로그인한다(4-3절)
    uid = add_user(conn, email=EMAIL, role="alumni")
    r = send(client, "POST", chose(client, "student"), {"agreements": REQUIRED | {"opt_info": True}})
    assert (r.status_code, r.json()["id"], r.json()["role"]) == (201, uid, "alumni")
    assert consent_rows(conn, uid) == []


def test_terminated_after_cookie(client, conn, fake_clock):
    # 가입 중 쿠키는 서명으로 30분 맞으므로, 그 사이 생긴 해지 기록도 가입 완료에서 다시 본다(4-9절)
    value = chose(client, "student")
    conn.execute(termination_records.insert().values(
        email_hash=email_hash(EMAIL), reason="시험", notified_at=fake_clock.now - timedelta(days=8),
        terminated_at=fake_clock.now, expires_at=date(2027, 4, 26),
    ))
    r = send(client, "POST", value, {"agreements": REQUIRED})
    assert error(r) == (403, {"code": "terminated", "until": "2027-04-25"})
    assert user_count(conn) == 0


def test_signup_closed_after_cookie(client, conn, fake_clock, monkeypatch):
    # 10/25 시험 계정을 지우고 시험 명단을 비운 뒤, 그 전에 받은 쿠키로 계정이 생기지 않는다(2-2절)
    fake_clock.now = datetime(2026, 10, 25, 23, 0, tzinfo=KST)
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2026-10-26T00:00:00+09:00")
    monkeypatch.setenv("SIGNUP_TEST_EMAILS", "s12.signup01@gmail.com")
    value = chose(client, "student")
    monkeypatch.setenv("SIGNUP_TEST_EMAILS", "")
    r = send(client, "POST", value, {"agreements": REQUIRED})
    assert error(r) == (403, {"code": "signup_closed", "open_at": "2026-10-26T00:00:00+09:00"})
    assert user_count(conn) == 0
    monkeypatch.setenv("SIGNUP_TEST_EMAILS", "s12.signup01@gmail.com")
    assert send(client, "POST", value, {"agreements": REQUIRED}).status_code == 201


def test_department_until_nov6(client, conn, fake_clock):
    fake_clock.now = NOV7 - timedelta(seconds=1)
    assert send(client, "GET", started()).json()["department"] == "경영정보학부"
    # 11/6 시연까지만 미리 채운다(PLAN-389). 학과가 없으면 동문 정보 제공에 동의할 수 없다
    fake_clock.now = NOV7
    assert send(client, "GET", started()).json()["department"] is None
    value = chose(client, "alumni")
    r = send(client, "POST", value, {"agreements": REQUIRED | {"opt_career": True, "alumni_share": True}})
    assert error(r) == (409, {"code": "no_department"})
    assert user_count(conn) == 0
    me = send(client, "POST", value, {"agreements": REQUIRED | {"opt_career": True, "alumni_share": False}}).json()
    assert me["department"] is None
    assert consent_rows(conn, me["id"]) == [("opt_career", True, None)]
