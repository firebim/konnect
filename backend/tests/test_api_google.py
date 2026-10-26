"""구글 계정 로그인 API(결정 2026-10-25-google-oauth-login, account 명세 3-2·6-2절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
구글 서버는 부르지 않는다. 인가 코드를 id_token으로 바꾸는 google.exchange를 가짜로 바꾸고, id_token은 시험이 직접 만든다.
쿠키는 응답에서 읽어 요청 머리에 싣는다(Secure 쿠키라 TestClient가 http로 다시 보내지 않는다). 가짜 키와 가짜 시계를 쓴다.
"""

import base64
import json
from datetime import date, timedelta
from http.cookies import SimpleCookie
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import InvalidRequestError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.orm import Session
from test_tables_account import add_user

from konnect.account import codes, google
from konnect.account.email import email_hash
from konnect.account.google import OAUTH, GoogleError
from konnect.account.session import SESSION
from konnect.account.signup import SIGNUP
from konnect.api.routers import auth
from konnect.core import clock
from konnect.core.tables.account import sessions, termination_records, users

APP = "http://127.0.0.1:5173"
CLIENT_ID = "test-client-id.apps.googleusercontent.com"
SUB = "110000000000000000001"
EMAIL = "s40google01@gmail.com"


@pytest.fixture(autouse=True)
def fake_env(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    monkeypatch.setenv("EMAIL_HASH_KEY", "test-email-hash-key-000000000000")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)  # 없으면 서버로 본다
    monkeypatch.setenv("APP_URL", APP)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2000-01-01T00:00:00+09:00")
    monkeypatch.delenv("SIGNUP_TEST_EMAILS", raising=False)


@pytest.fixture
def exchanged(monkeypatch):
    """google.exchange를 가짜로 바꾼다. token은 돌려줄 id_token, error는 던질 GoogleError, codes는 받은 인가 코드."""
    box = SimpleNamespace(token=None, error=None, codes=[])

    def fake(code):
        box.codes.append(code)
        if box.error:
            raise box.error
        return box.token

    monkeypatch.setattr(google, "exchange", fake)
    return box


def id_token(nonce, **claims):
    payload = {
        "iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": SUB, "email": EMAIL, "email_verified": True,
        "nonce": nonce, "exp": int(clock.now().timestamp()) + 3600,
    } | claims
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    return f"header.{body}.signature"


def cookies_of(response):
    return {name: m for h in response.headers.get_list("set-cookie") for name, m in SimpleCookie(h).items()}


def cookie_data(morsel):
    body = morsel.value.partition(".")[0]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def begin(client):
    """로그인 시작. (구글로 보낸 주소의 값들, state·nonce를 담은 쿠키 값)."""
    r = client.get("/api/auth/google", follow_redirects=False)
    assert r.status_code == 302
    query = {k: v[0] for k, v in parse_qs(urlsplit(r.headers["location"]).query).items()}
    return r, query, cookies_of(r)[OAUTH].value


def go(client, exchanged, state=None, cookie=True, code="auth-code", token=True, **claims):
    """시작부터 콜백까지. claims로 id_token의 값을 바꾼다. 콜백 응답을 돌려준다."""
    _, query, oauth = begin(client)
    if token:
        exchanged.token = id_token(claims.pop("nonce", query["nonce"]), **claims)
    params = {"code": code, "state": query["state"] if state is None else state}
    headers = {"cookie": f"{OAUTH}={oauth}"} if cookie else {}
    return client.get("/api/auth/google/callback", params=params, headers=headers, follow_redirects=False)


def where(response):
    return response.status_code, response.headers["location"]


def user_count(conn):
    return conn.scalar(select(func.count()).select_from(users).where(users.c.google_sub == SUB))


# --- 시작 ---

def test_start_redirects_to_google(client):
    r, query, oauth = begin(client)
    assert r.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert query | {"state": "", "nonce": ""} == {
        "client_id": CLIENT_ID, "redirect_uri": f"{APP}/api/auth/google/callback", "response_type": "code",
        "scope": "openid email", "prompt": "select_account", "state": "", "nonce": "",
    }
    assert len(query["state"]) >= 32 and len(query["nonce"]) >= 32 and query["state"] != query["nonce"]
    saved = cookie_data(cookies_of(r)[OAUTH])
    assert (saved["state"], saved["nonce"]) == (query["state"], query["nonce"])
    assert "httponly" in r.headers["set-cookie"].lower()


def test_start_each_time_new_state(client):
    assert begin(client)[1]["state"] != begin(client)[1]["state"]


def test_redirect_uri_follows_app_url_path(client, monkeypatch):
    # 교수님 서버는 주소 뒤에 /konnect가 붙는다(base 명세 9절). 구글 콘솔에 넣은 주소와 같아야 한다.
    monkeypatch.setenv("APP_URL", "https://kitri.kookmin.ac.kr/konnect")
    assert begin(client)[1]["redirect_uri"] == "https://kitri.kookmin.ac.kr/konnect/api/auth/google/callback"


def test_start_drops_leftover_signup_cookie(client):
    # 공용 PC에서 앞 사람이 가입을 마치지 않고 떠났을 수 있다. 새 로그인이 그 사람의 가입 중 쿠키를 물려받지 않게 지운다.
    r = client.get("/api/auth/google", headers={"cookie": f"{SIGNUP}=left-over"}, follow_redirects=False)
    assert cookies_of(r)[SIGNUP]["max-age"] == "0"


@pytest.mark.parametrize("agent", [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 KAKAOTALK 10.4.3",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Instagram 320.0.0.12.100",
    "Mozilla/5.0 (Linux; Android 14; SM-S911N) AppleWebKit/537.36 Chrome/124.0 Mobile Safari/537.36 NAVER(inapp; search; 2000; 12.0.0)",
    "Mozilla/5.0 (Linux; Android 14; SM-S911N Build/UP1A; wv) AppleWebKit/537.36 Version/4.0 Chrome/124.0 Mobile Safari/537.36",
])
def test_start_in_app_browser_is_not_sent_to_google(client, agent):
    # 구글은 앱 안 브라우저(웹뷰)의 로그인 요청을 403 disallowed_useragent로 막는다. 보내기 전에 알려 준다.
    r = client.get("/api/auth/google", headers={"user-agent": agent}, follow_redirects=False)
    assert where(r) == (302, f"{APP}/login?error=in_app_browser")
    assert OAUTH not in cookies_of(r)


def test_start_normal_browser_is_sent_to_google(client):
    agent = "Mozilla/5.0 (Linux; Android 14; SM-S911N) AppleWebKit/537.36 Chrome/124.0 Mobile Safari/537.36"
    r = client.get("/api/auth/google", headers={"user-agent": agent}, follow_redirects=False)
    assert r.headers["location"].startswith("https://accounts.google.com/")


def test_start_without_client_secret_stops(client, monkeypatch):
    # 비밀번호만 빠졌을 때 구글 화면을 다 거친 뒤에야 멈추지 않는다.
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "")
    with pytest.raises(RuntimeError, match="GOOGLE_CLIENT_SECRET"):
        client.get("/api/auth/google", follow_redirects=False)


def test_redirect_routes_have_no_body_schema():
    # 화면이 api()로 부르지 않는 이동 주소라 gen:api가 unknown 응답형을 만들지 않게 한다(base 6-3절).
    from konnect.api.main import app

    for path in ("/api/auth/google", "/api/auth/google/callback"):
        assert "content" not in app.openapi()["paths"][path]["get"]["responses"]["302"]


def test_start_without_client_id_stops(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", " ")
    with pytest.raises(RuntimeError, match="GOOGLE_CLIENT_ID"):
        client.get("/api/auth/google", follow_redirects=False)


# --- 콜백: 성공 ---

def test_new_google_account_starts_signup(client, conn, exchanged):
    r = go(client, exchanged, email="Konnect.Sample01@Gmail.com", sub=SUB)
    assert where(r) == (302, f"{APP}/login?signup=1")
    assert exchanged.codes == ["auth-code"]
    jar = cookies_of(r)
    assert SESSION not in jar and user_count(conn) == 0  # 약관 동의를 마칠 때까지 계정을 만들지 않는다
    data = cookie_data(jar[SIGNUP])
    assert (data["email"], data["sent_to"], data["role"], data["sub"]) == (
        "konnectsample01@gmail.com", "Konnect.Sample01@Gmail.com", None, SUB)
    assert jar[OAUTH]["max-age"] == "0"  # state는 한 번만 쓴다


def test_any_domain_keeps_dots_and_plus(client, exchanged):
    r = go(client, exchanged, email="John.Doe+x@Kookmin.AC.KR")
    assert cookie_data(cookies_of(r)[SIGNUP])["email"] == "john.doe+x@kookmin.ac.kr"


def test_member_by_sub_logs_in(client, conn, exchanged):
    uid = add_user(conn, email="s40google02@gmail.com", google_sub=SUB)
    r = go(client, exchanged, email="somebody.else@corp.example.com")  # 이메일이 바뀌어도 구글 번호로 찾는다
    assert where(r) == (302, f"{APP}/")
    assert conn.scalar(select(sessions.c.user_id)) == uid
    assert SESSION in cookies_of(r) and SIGNUP not in cookies_of(r)
    assert conn.scalar(select(users.c.email).where(users.c.id == uid)) == "s40google02@gmail.com"  # 이메일은 그대로 둔다


def test_otp_member_gets_sub_on_first_google_login(client, conn, exchanged):
    # 인증번호로 가입한 계정(구글 번호가 비어 있음)은 같은 이메일이면 이어서 쓰고 구글 번호를 채운다.
    uid = add_user(conn, email="konnectsample01@gmail.com")
    r = go(client, exchanged, email="Konnect.Sample01@gmail.com")
    assert where(r) == (302, f"{APP}/")
    assert conn.scalar(select(users.c.google_sub).where(users.c.id == uid)) == SUB
    assert conn.scalar(select(func.count()).select_from(users).where(users.c.email == "konnectsample01@gmail.com")) == 1


def test_login_cookie_works_for_me(client, conn, exchanged):
    add_user(conn, email="s40google02@gmail.com", google_sub=SUB)
    r = go(client, exchanged)
    me = client.get("/api/me", headers={"cookie": f"{SESSION}={cookies_of(r)[SESSION].value}"})
    assert me.status_code == 200


def test_redirects_keep_app_url_path(client, conn, exchanged, monkeypatch):
    monkeypatch.setenv("APP_URL", "https://kitri.kookmin.ac.kr/konnect")
    assert where(go(client, exchanged)) == (302, "https://kitri.kookmin.ac.kr/konnect/login?signup=1")
    assert where(go(client, exchanged, email_verified=False)) == (302, "https://kitri.kookmin.ac.kr/konnect/login?error=email_unverified")


# --- 콜백: 이을 수 없을 때. 어느 쪽이든 계정도 로그인도 만들지 않고 /login?error=...로 돌려보낸다 ---

def failed(r, code, extra=""):
    assert where(r) == (302, f"{APP}/login?error={code}{extra}")
    jar = cookies_of(r)
    assert SESSION not in jar and SIGNUP not in jar
    assert jar[OAUTH]["max-age"] == "0"


def test_wrong_state(client, exchanged):
    failed(go(client, exchanged, state="forged"), "google_failed")
    assert exchanged.codes == []  # 구글에 코드를 보내지 않는다


def test_no_state_param(client, exchanged):
    _, _, oauth = begin(client)
    r = client.get("/api/auth/google/callback", params={"code": "c"}, headers={"cookie": f"{OAUTH}={oauth}"}, follow_redirects=False)
    failed(r, "google_failed")


def test_no_oauth_cookie(client, exchanged):
    # 다른 브라우저로 열었거나 10분이 지났다.
    r = go(client, exchanged, cookie=False)
    assert where(r) == (302, f"{APP}/login?error=google_failed")
    assert exchanged.codes == []


def test_expired_oauth_cookie(client, exchanged, fake_clock):
    _, query, oauth = begin(client)
    fake_clock.now += timedelta(minutes=11)
    r = client.get("/api/auth/google/callback", params={"code": "c", "state": query["state"]},
                   headers={"cookie": f"{OAUTH}={oauth}"}, follow_redirects=False)
    assert where(r) == (302, f"{APP}/login?error=google_failed")


def test_tampered_oauth_cookie(client, exchanged):
    _, query, oauth = begin(client)
    r = client.get("/api/auth/google/callback", params={"code": "c", "state": query["state"]},
                   headers={"cookie": f"{OAUTH}={oauth[:-1]}x"}, follow_redirects=False)
    assert where(r) == (302, f"{APP}/login?error=google_failed")


@pytest.mark.parametrize("claims", [
    {"nonce": "other-nonce"},
    {"aud": "someone-elses-client-id"},
    {"iss": "https://evil.example.com"},
    {"exp": 1},
    {"sub": ""},
    {"email": ""},
    {"email": None},
    {"email": "a b@corp.com"},  # 정리할 수 없는 주소
    {"email_verified": "true"},  # 불리언이 아니면 믿지 않는다
])
def test_bad_id_token(client, conn, exchanged, claims):
    failed(go(client, exchanged, **claims), "google_failed" if "email_verified" not in claims else "email_unverified")
    assert user_count(conn) == 0


def test_garbage_id_token(client, exchanged):
    for bad in ("", "not-a-jwt", "a.b.c", "a.!!!.c"):
        exchanged.token = bad
        _, query, oauth = begin(client)
        r = client.get("/api/auth/google/callback", params={"code": "c", "state": query["state"]},
                       headers={"cookie": f"{OAUTH}={oauth}"}, follow_redirects=False)
        failed(r, "google_failed")


def test_unverified_email(client, exchanged):
    failed(go(client, exchanged, email_verified=False), "email_unverified")


def test_exchange_failure(client, exchanged):
    exchanged.error = GoogleError("google_failed")
    failed(go(client, exchanged, token=False), "google_failed")


def test_user_cancelled_at_google(client, exchanged):
    _, query, oauth = begin(client)
    r = client.get("/api/auth/google/callback", params={"error": "access_denied", "state": query["state"]},
                   headers={"cookie": f"{OAUTH}={oauth}"}, follow_redirects=False)
    failed(r, "google_denied")
    assert exchanged.codes == []


def test_other_google_error_is_not_cancel(client, exchanged, caplog):
    # 학교 관리자가 외부 앱을 막은 경우(admin_policy_enforced) 등을 '취소'로 보이지 않게 하고, 원인을 기록에 남긴다.
    _, query, oauth = begin(client)
    r = client.get("/api/auth/google/callback", params={"error": "admin_policy_enforced", "state": query["state"]},
                   headers={"cookie": f"{OAUTH}={oauth}"}, follow_redirects=False)
    failed(r, "google_failed")
    assert "admin_policy_enforced" in caplog.text


def test_same_email_other_google_account(client, conn, exchanged):
    # 이메일이 다른 사람에게 넘어간 경우. 남의 계정으로 들어가지 않는다.
    add_user(conn, email="konnectsample01@gmail.com", google_sub="999999999999999999999")
    failed(go(client, exchanged, email="konnect.sample01@gmail.com"), "account_mismatch")
    assert conn.scalar(select(func.count()).select_from(sessions)) == 0


def test_non_gmail_row_without_sub_is_not_linked(client, conn, exchanged):
    # 구글 번호가 비어 있는 계정은 인증번호로 가입한 Gmail 계정뿐이다. 그 밖의 주소는 이메일만으로 잇지 않는다.
    add_user(conn, email="s40corp01@corp.example.com")
    failed(go(client, exchanged, email="s40corp01@corp.example.com"), "account_mismatch")
    assert conn.scalar(select(users.c.google_sub).where(users.c.email == "s40corp01@corp.example.com")) is None


def test_unexpected_error_drops_oauth_cookie_and_undoes_writes(client, conn, exchanged, monkeypatch, caplog):
    # 계정을 잇는 문장까지 쓴 뒤 로그인에서 터져도 500으로 끝나지 않는다. 쿠키를 지우고 쓴 줄은 되돌린다(명세 6-13절).
    add_user(conn, email=EMAIL)

    def boom(*args):
        raise RuntimeError(f"{EMAIL} 내부 오류")

    monkeypatch.setattr(auth, "login", boom)
    failed(go(client, exchanged), "google_failed")
    assert conn.execute(select(users.c.google_sub).where(users.c.email == EMAIL)).one() == (None,)  # 줄은 있고 번호만 되돌려졌다
    # 오류 글에는 이메일이 있을 수 있어 종류와 난 자리(파일·줄·함수)만 남긴다
    assert "RuntimeError" in caplog.text and "test_api_google.py" in caplog.text and " boom" in caplog.text
    assert EMAIL not in caplog.text


def test_db_error_drops_oauth_cookie(client, conn, exchanged, monkeypatch, caplog):
    # 깨진 거래는 get_conn이 확정하지 못해 500을 내므로, 되돌려야 쿠키를 지우는 응답이 나간다.
    def broken(conn, email):
        conn.execute(text("SELECT 1 / 0"))

    monkeypatch.setattr(auth, "refuse_terminated", broken)
    failed(go(client, exchanged), "google_failed")
    assert "22012" in caplog.text  # division_by_zero. DB 오류는 SQLSTATE만 남긴다


def db_error():
    return OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_commit_failure_drops_oauth_cookie(client, conn, exchanged, monkeypatch):
    # 거래 확정이 경로를 마친 뒤 get_conn에서 실패하면 500이 되어 쿠키를 지우는 응답이 버려진다. 확정도 try 안에서 한다.
    add_user(conn, email=EMAIL)

    real, calls = Session.commit, []

    def broken(self):
        calls.append(1)
        if len(calls) == 1:  # 되돌린 뒤 get_conn의 빈 확정까지 터지게 하지 않는다
            raise db_error()
        real(self)

    _, query, oauth = begin(client)  # 시작 요청은 그대로 두고 콜백만 확정을 터뜨린다
    exchanged.token = id_token(query["nonce"])
    monkeypatch.setattr(Session, "commit", broken)
    r = client.get("/api/auth/google/callback", params={"code": "c", "state": query["state"]},
                   headers={"cookie": f"{OAUTH}={oauth}"}, follow_redirects=False)
    failed(r, "google_failed")
    assert conn.execute(select(users.c.google_sub).where(users.c.email == EMAIL)).one() == (None,)


def test_rollback_failure_still_logs_first_error(client, conn, exchanged, monkeypatch, caplog):
    # 되돌리다 또 실패해 500이 나도, 처음 오류의 기록은 남는다(기록을 되돌리기 앞에 한다).
    add_user(conn, email=EMAIL)

    def boom(*args):
        raise RuntimeError(f"{EMAIL} 내부 오류")

    def broken(self):
        raise db_error()

    monkeypatch.setattr(auth, "login", boom)
    monkeypatch.setattr(Session, "rollback", broken)
    assert go(client, exchanged).status_code == 500
    assert "RuntimeError" in caplog.text and EMAIL not in caplog.text


def test_rollback_failure_does_not_chain_first_error(monkeypatch):
    # 되돌리기가 DB 오류가 아닌 예외로 실패하면 server_error가 예외를 다시 던져 사슬째 기록된다. 처음 오류의 글(이메일 등)이
    # 사슬로 붙지 않게 되돌리기를 except 밖에서 한다. TestClient는 예외를 다시 감싸 사슬을 바꾸므로 경로 함수를 직접 부른다.
    def boom(*args):
        raise RuntimeError(f"{EMAIL} 내부 오류")

    def broken():
        raise ValueError("되돌리기 실패")

    monkeypatch.setattr(google, "finish", boom)
    with pytest.raises(ValueError) as raised:
        auth.google_callback(request=None, conn=SimpleNamespace(rollback=broken), code="c", state="s", error=None)
    assert raised.value.__context__ is None


def test_cleanup_code_bug_is_not_swallowed(client, monkeypatch):
    # 지우기에서 삼키는 것은 DB 오류뿐이다. 문장을 잘못 만든 것 같은 코드 버그는 500으로 드러나야 한다.
    def broken(conn):
        raise InvalidRequestError("코드 버그")

    monkeypatch.setattr(codes, "drop_expired_codes", broken)
    with pytest.raises(InvalidRequestError):
        client.post("/api/auth/logout", json={})


@pytest.mark.parametrize("error", [db_error(), PoolTimeout("QueuePool limit")])
@pytest.mark.parametrize("send", [lambda c: c.get("/api/me"), lambda c: c.post("/api/auth/logout", json={})],
                         ids=["me", "logout"])
def test_expired_cleanup_failure_does_not_stop_requests(client, monkeypatch, caplog, error, send):
    # 지난 번호·세션 지우기는 정리 일이다. DB 오류로 실패해도 기록만 남기고 요청은 이어 간다(다음 요청이 다시 지운다).
    def broken(conn):
        raise error

    monkeypatch.setattr(codes, "drop_expired_codes", broken)
    assert send(client).status_code in (204, 401)  # 로그아웃 상태의 정상 응답. 500이 아니다
    assert "drop_expired" in caplog.text


def test_db_down_callback_ends_as_google_failed(client, exchanged, monkeypatch):
    # DB에 닿지 못할 때(지우기도 첫 DB 문장도 실패)도 주소창에 500이 아니라 로그인 화면의 오류로 돌려보내고 쿠키를 지운다.
    def broken(*args):
        raise db_error()

    monkeypatch.setattr(codes, "drop_expired_codes", broken)
    monkeypatch.setattr(auth, "refuse_terminated", broken)
    failed(go(client, exchanged), "google_failed")


def test_signup_closed_before_open(client, conn, exchanged, monkeypatch, fake_clock):
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2026-10-27T00:00:00+09:00")
    open_at = "&open_at=2026-10-27T00%3A00%3A00%2B09%3A00"  # 화면이 날짜를 서버 값으로 그린다
    failed(go(client, exchanged), "signup_closed", open_at)
    monkeypatch.setenv("SIGNUP_TEST_EMAILS", EMAIL)  # 시험 명단은 열기 전에도 들어온다
    assert where(go(client, exchanged)) == (302, f"{APP}/login?signup=1")


def test_test_list_takes_other_domains(client, conn, exchanged, monkeypatch, fake_clock):
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2026-10-27T00:00:00+09:00")
    monkeypatch.setenv("SIGNUP_TEST_EMAILS", "Konnect.Sample02@Kookmin.ac.kr")  # Gmail이 아니어도 명단에 적는다
    failed(go(client, exchanged), "signup_closed", "&open_at=2026-10-27T00%3A00%3A00%2B09%3A00")
    assert where(go(client, exchanged, email="konnect.sample02@kookmin.ac.kr")) == (302, f"{APP}/login?signup=1")


def test_terminated_cannot_rejoin(client, conn, exchanged, fake_clock):
    conn.execute(termination_records.insert().values(
        email_hash=email_hash(EMAIL), reason="시험", notified_at=fake_clock.now - timedelta(days=7),
        terminated_at=fake_clock.now, expires_at=date(2027, 4, 26),
    ))
    failed(go(client, exchanged), "terminated", "&until=2027-04-25")


# --- 가입 끝내기에서 구글 번호를 남긴다 ---

def test_signup_finish_stores_google_sub(client, conn, exchanged):
    r = go(client, exchanged, email="Konnect.Sample01@gmail.com")
    signup = cookies_of(r)[SIGNUP].value
    chosen = client.put("/api/signup", json={"role": "student"}, headers={"cookie": f"{SIGNUP}={signup}"})
    signup = cookies_of(chosen)[SIGNUP].value
    done = client.post("/api/signup", json={"agreements": {"age14": True, "service": True}}, headers={"cookie": f"{SIGNUP}={signup}"})
    assert done.status_code == 201
    row = conn.execute(select(users.c.email, users.c.google_sub).where(users.c.google_sub == SUB)).one()
    assert tuple(row) == ("konnectsample01@gmail.com", SUB)
    # 다시 구글로 로그인하면 이 계정으로 들어간다.
    assert where(go(client, exchanged, email="Konnect.Sample01@gmail.com")) == (302, f"{APP}/")


def chosen_signup(client, exchanged, **claims):
    """콜백을 거쳐 역할까지 고른 가입 중 쿠키 머리."""
    signup = cookies_of(go(client, exchanged, **claims))[SIGNUP].value
    chosen = client.put("/api/signup", json={"role": "student"}, headers={"cookie": f"{SIGNUP}={signup}"})
    return {"cookie": f"{SIGNUP}={cookies_of(chosen)[SIGNUP].value}"}


def finish(client, headers):
    return client.post("/api/signup", json={"agreements": {"age14": True, "service": True}}, headers=headers)


def test_finish_refuses_when_email_taken_by_other_google_account(client, conn, exchanged):
    headers = chosen_signup(client, exchanged)
    add_user(conn, email=EMAIL, google_sub="999999999999999999999")  # 가입 중에 이메일을 다른 구글 계정이 차지했다
    r = finish(client, headers)
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_mismatch"})
    assert SESSION not in cookies_of(r) and conn.scalar(select(func.count()).select_from(sessions)) == 0


def test_finish_refuses_when_google_account_has_other_email(client, conn, exchanged):
    headers = chosen_signup(client, exchanged)
    add_user(conn, email="s40google09@gmail.com", google_sub=SUB)  # 같은 구글 계정이 다른 이메일로 이미 가입했다
    r = finish(client, headers)
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_mismatch"})
    assert conn.scalar(select(func.count()).select_from(users).where(users.c.email == EMAIL)) == 0


def test_finish_mismatch_drops_signup_cookie(client, conn, exchanged):
    headers = chosen_signup(client, exchanged)
    add_user(conn, email=EMAIL, google_sub="999999999999999999999")
    r = finish(client, headers)
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_mismatch"})
    assert cookies_of(r)[SIGNUP]["max-age"] == "0"  # 같은 쿠키로는 다시 보내도 같은 409라 지운다(브라우저 '뒤로'로 되풀이되지 않게)
    assert SIGNUP not in client.cookies  # 쿠키가 Secure라 TestClient는 http 요청에 싣지 않는다. 다시 보내 401을 보는 것으로는 확인할 수 없다


def test_finish_twice_logs_in_same_account(client, conn, exchanged):
    headers = chosen_signup(client, exchanged)
    first, second = finish(client, headers), finish(client, headers)
    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json() == second.json() and user_count(conn) == 1


def test_finish_fills_sub_of_account_without_one(client, conn, exchanged):
    headers = chosen_signup(client, exchanged)
    add_user(conn, email=EMAIL)  # 가입 중에 인증번호로 만든 같은 이메일 계정(번호 없음)
    assert finish(client, headers).status_code == 201
    assert user_count(conn) == 1


# --- google.exchange: 구글 토큰 주소에 보내는 요청 ---

def test_exchange_posts_form_to_google(monkeypatch):
    seen = {}

    def fake_post(url, data, timeout):
        seen.update(url=url, data=data, timeout=timeout)
        return SimpleNamespace(status_code=200, json=lambda: {"id_token": "the-token", "access_token": "ignored"})

    monkeypatch.setattr(google.httpx, "post", fake_post)
    assert google.exchange("auth-code") == "the-token"
    assert seen["url"] == "https://oauth2.googleapis.com/token"
    assert seen["data"] == {
        "code": "auth-code", "client_id": CLIENT_ID, "client_secret": "test-client-secret",
        "redirect_uri": f"{APP}/api/auth/google/callback", "grant_type": "authorization_code",
    }
    assert seen["timeout"] > 0


@pytest.mark.parametrize("response", [
    SimpleNamespace(status_code=400, json=lambda: {"error": "invalid_grant"}),
    SimpleNamespace(status_code=200, json=lambda: {}),
    SimpleNamespace(status_code=200, json=lambda: (_ for _ in ()).throw(ValueError("not json"))),
])
def test_exchange_bad_response(monkeypatch, response):
    monkeypatch.setattr(google.httpx, "post", lambda url, data, timeout: response)
    with pytest.raises(GoogleError) as e:
        google.exchange("auth-code")
    assert e.value.code == "google_failed"
    assert "test-client-secret" not in str(e.value) and "auth-code" not in str(e.value)


def test_exchange_network_error(monkeypatch):
    def boom(url, data, timeout):
        raise google.httpx.ConnectError("down")

    monkeypatch.setattr(google.httpx, "post", boom)
    with pytest.raises(GoogleError) as e:
        google.exchange("auth-code")
    assert e.value.code == "google_failed"
