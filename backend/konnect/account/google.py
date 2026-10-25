"""구글 계정 로그인(결정 2026-10-25-google-oauth-login, account 명세 3-2절). 서버가 인가 코드를 받는 방식이다.

공식 문서: https://developers.google.com/identity/openid-connect/openid-connect
흐름: begin()이 만든 주소로 구글에 보낸다 → 구글이 /api/auth/google/callback?code=&state=로 돌려보낸다 → finish()가
state를 확인하고 code를 id_token으로 바꿔 (구글 계정 번호 sub, 이메일)을 준다. 구글 토큰은 저장하지 않는다.

구글에 요청하는 범위는 openid와 email뿐이다. 이 밖의 범위를 더하면 '테스트 중'인 앱은 테스트 사용자 100명 제한과
7일 만료가 걸린다(기본 범위만 쓸 때의 예외가 사라진다). 범위를 늘리기 전에 결정 기록을 먼저 본다.
"""

import base64
import hmac
import json
import os
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import httpx

from konnect.account.session import read_cookie
from konnect.core import clock

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
SCOPE = "openid email"
OAUTH = "konnect_oauth"  # state·nonce를 담은 서명 쿠키. 구글에 다녀오는 10분 동안만 있다
TTL = timedelta(minutes=10)


# 구글이 로그인 요청을 막는 앱 안 브라우저(웹뷰)의 User-Agent 표지. 카카오톡·인스타그램·네이버 앱, 안드로이드 웹뷰('; wv)')
IN_APP = ("KAKAOTALK", "Instagram", "NAVER(inapp", "FBAN", "FBAV", "DaumApps", "; wv)")


def in_app_browser(user_agent):
    """구글은 앱 안에 넣은 웹뷰에서 온 로그인 요청을 403 disallowed_useragent로 막는다(OAuth 2.0 정책)."""
    return any(mark in user_agent for mark in IN_APP)


class GoogleError(Exception):
    """로그인을 이을 수 없다. code는 프론트가 아는 오류 코드(google_failed·email_unverified)다. 문장에 값을 담지 않는다."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _setting(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} 값이 비었다. .env나 Vercel 환경변수를 확인한다.")
    return value


def redirect_uri():
    """구글 콘솔 '승인된 리디렉션 URI'에 넣은 주소와 글자까지 같아야 한다. 교수님 서버는 APP_URL 뒤에 /konnect가 붙는다."""
    return os.environ["APP_URL"].rstrip("/") + "/api/auth/google/callback"


def begin():
    """(구글 로그인 주소, state·nonce를 담은 쿠키 값)을 만든다. 쿠키는 부른 쪽이 write_cookie로 붙인다.
    state는 돌아온 요청이 우리가 보낸 것인지 보고, nonce는 받은 id_token이 이 로그인의 것인지 본다."""
    _setting("GOOGLE_CLIENT_SECRET")  # 비밀번호만 빠졌을 때 구글 화면을 다 거친 뒤에야 멈추지 않게 미리 본다
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    query = urlencode({
        "client_id": _setting("GOOGLE_CLIENT_ID"), "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": SCOPE, "state": state, "nonce": nonce, "prompt": "select_account",
    })
    return f"{AUTH_URL}?{query}", {"state": state, "nonce": nonce, "exp": int((clock.now() + TTL).timestamp())}


def exchange(code):
    """인가 코드를 구글 토큰 주소에서 id_token으로 바꾼다. 구글과 직접 HTTPS로 주고받는다. 실패는 모두 GoogleError다.
    코드·비밀번호·응답 본문은 오류와 로그에 담지 않는다."""
    try:
        response = httpx.post(TOKEN_URL, data={
            "code": code, "client_id": _setting("GOOGLE_CLIENT_ID"), "client_secret": _setting("GOOGLE_CLIENT_SECRET"),
            "redirect_uri": redirect_uri(), "grant_type": "authorization_code",
        }, timeout=10)
        if response.status_code != 200:
            raise GoogleError("google_failed")
        token = response.json()["id_token"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise GoogleError("google_failed") from None
    if not isinstance(token, str):
        raise GoogleError("google_failed")
    return token


def claims_of(id_token, nonce):
    """id_token에서 (sub, email)을 꺼낸다. 구글 토큰 주소에서 직접 받은 토큰은 서명을 다시 확인하지 않아도 된다고
    공식 문서가 적었다(HTTPS와 client_secret으로 구글인 것이 확인된다). iss·aud·exp·nonce를 보고 email_verified를 본다.
    sub와 email이 없거나 문자열이 아니면 믿지 않는다.
    주의: exchange()가 구글에서 직접 받은 토큰에만 쓴다. 브라우저가 보낸 id_token(One Tap 등)에 쓰면 서명을 보지 않아 뚫린다."""
    try:
        body = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        sub, email = claims["sub"], claims["email"]
        valid = (
            claims["iss"] in ISSUERS and claims["aud"] == _setting("GOOGLE_CLIENT_ID") and claims["nonce"] == nonce
            and isinstance(claims["exp"], int) and claims["exp"] > clock.now().timestamp()
            and isinstance(sub, str) and sub and isinstance(email, str) and email
        )
    except (IndexError, ValueError, KeyError, TypeError):
        raise GoogleError("google_failed") from None
    if not valid:
        raise GoogleError("google_failed")
    if claims.get("email_verified") is not True:
        raise GoogleError("email_unverified")
    return sub, email


def finish(request, code, state):
    """콜백. state가 쿠키와 같은지 보고(구글에 코드를 보내기 전에) code를 id_token으로 바꿔 (sub, email)을 돌려준다."""
    saved = read_cookie(request, OAUTH)
    if saved is None or not code or not state or not hmac.compare_digest(state.encode(), saved["state"].encode()):
        raise GoogleError("google_failed")
    return claims_of(exchange(code), saved["nonce"])
