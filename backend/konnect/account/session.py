"""로그인 상태(account 명세 4-4절, server.md S9)와 서명한 쿠키. 가입 중 쿠키(signup.py)도 이 서명을 쓴다.

쿠키 값은 `base64url(JSON).hex(HMAC-SHA256(AUTH_SECRET, "쿠키 이름:" + 앞 글자))`이고 JSON에 만료 `exp`(Unix 초)가 있다.
쿠키 이름을 서명 입력 앞에 붙여, 같은 키로 서명한 다른 쿠키를 대신 쓰지 못하게 한다(S6 보안 리뷰).
DB `sessions`에는 토큰의 SHA256, 사람 번호, 최대 만료(로그인 + 1년)만 두고 고쳐 쓰지 않는다. 연장은 쿠키로만 한다.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import timedelta
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Request, Response
from sqlalchemy import select

from konnect.account.email import secret
from konnect.api.deps import Conn, api_error
from konnect.core import clock
from konnect.core.tables.account import sessions

SESSION = "konnect_session"
KEEP = timedelta(days=90)  # 요청마다 다시 늘린다(DIFF-220)
MAX = timedelta(days=365)  # 로그인한 날부터 1년(DIFF-248)


def _mac(name, body):
    return hmac.new(secret("AUTH_SECRET"), f"{name}:{body}".encode(), hashlib.sha256).hexdigest()


def write_cookie(response: Response, name, data):
    """data를 서명해 쿠키로 붙인다. data["exp"](Unix 초)까지 쓴다. Path는 APP_URL의 경로(base 8절)다.
    '=' 없이 적는다('='가 있으면 Starlette가 값을 따옴표로 감싼다)."""
    body = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
    max_age = data["exp"] - int(clock.now().timestamp())
    response.set_cookie(name, f"{body}.{_mac(name, body)}", max_age=max_age, **_flags())


def read_cookie(request: Request, name):
    """서명이 맞고 exp가 지나지 않았으면 data, 아니면 None. 앞 글자를 풀기 전에 서명을 본다.
    bytes로 견준다. str은 ASCII가 아닌 글자가 오면 compare_digest가 TypeError(500)를 낸다."""
    body, _, mac = request.cookies.get(name, "").partition(".")
    if not hmac.compare_digest(mac.encode(), _mac(name, body).encode()):
        return None
    data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    return data if data["exp"] > clock.now().timestamp() else None


def drop_cookie(response: Response, name):
    """쿠키를 지운다. 붙일 때와 같은 Path여야 브라우저가 지운다."""
    response.delete_cookie(name, **_flags())


def _flags():
    # Secure는 COOKIE_SECURE가 정확히 "0"일 때만 뗀다(비면 서버, S6·S8과 같다). APP_URL은 앱이 켜질 때 검사했다(api/main.py).
    path = urlsplit(os.environ["APP_URL"]).path.rstrip("/") or "/"
    return {"path": path, "secure": os.environ.get("COOKIE_SECURE") != "0", "httponly": True, "samesite": "lax"}


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login(conn, response: Response, user_id):
    """세션 줄을 만들고 로그인 쿠키를 붙인다. 다시 로그인(S11)과 가입 완료(S12)가 부른다.
    경로의 맨 끝에 부른다. 부른 뒤 4xx를 내면 get_conn이 줄은 확정하는데 쿠키는 버려져, 쓰이지 않는 줄이 1년 남는다."""
    token = secrets.token_urlsafe(32)
    now = clock.now()
    conn.execute(sessions.insert().values(token_hash=_hash(token), user_id=user_id, max_expires_at=now + MAX))
    write_cookie(response, SESSION, {"token": token, "exp": int((now + KEEP).timestamp())})


def current_user(request: Request, response: Response, conn: Conn):
    """로그인이 필요한 API의 의존성. 서명, DB 줄, 쿠키 만료, 최대 만료를 모두 보고 사람 번호를 준다.
    하나라도 어긋나면 401 not_logged_in. 통과하면 만료를 '지금 + 90일'(최대 만료를 넘지 않게)로 바꾼 쿠키를 다시 보낸다.
    경로가 4xx·422를 내거나 Response를 직접 돌려주면 다시 보낸 쿠키가 실리지 않는다(다른 요청이 늘린다)."""
    data = read_cookie(request, SESSION)
    row = data and conn.execute(
        select(sessions.c.user_id, sessions.c.max_expires_at).where(sessions.c.token_hash == _hash(data["token"]))
    ).first()
    now = clock.now()
    if not row or row.max_expires_at <= now:
        raise api_error(401, "not_logged_in")
    write_cookie(response, SESSION, data | {"exp": int(min(now + KEEP, row.max_expires_at).timestamp())})
    return row.user_id


LoggedIn = Annotated[int, Depends(current_user)]


def logout(conn, request: Request):
    """이 쿠키의 세션 줄만 지운다(6-9절). 다른 기기의 세션은 둔다. 쿠키가 없거나 틀리거나 지났으면 할 일이 없다."""
    data = read_cookie(request, SESSION)
    if data:
        conn.execute(sessions.delete().where(sessions.c.token_hash == _hash(data["token"])))


def logged_out():
    """로그인 쿠키를 지운 204 응답(로그아웃·탈퇴·처음부터, 6-9절). 응답을 새로 만들어 돌려주므로 current_user가 늘려 붙인
    쿠키는 실리지 않고 Set-Cookie가 한 줄만 나간다(S9 리뷰, RFC 6265 4.1.1). 가입 중 쿠키는 지우지 않는다."""
    response = Response(status_code=204)
    drop_cookie(response, SESSION)
    return response


def drop_expired_sessions(conn):
    """최대 만료가 지난 세션 줄을 지운다. 두면 max_expires_at − 1년으로 로그인 날짜가 남는다(S5 리뷰, DEC-257).
    S7의 지난 인증 기록 지우기와 같은 때(/api/auth/*, GET /api/me) 부른다."""
    conn.execute(sessions.delete().where(sessions.c.max_expires_at <= clock.now()))
