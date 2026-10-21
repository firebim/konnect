"""FastAPI 앱(server.md S1). 모든 API 경로는 /api로 시작한다.

실행: backend 폴더에서 `uv run --env-file ../.env uvicorn konnect.api.main:app --reload --host 127.0.0.1`
"""

import os
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.exc import DBAPIError

from konnect.account import mail
from konnect.api.deps import db_error
from konnect.api.routers import auth, community, health, me, notify, programs, reviews, signup


def app_origin(url):
    """APP_URL의 출처(스킴·호스트·포트). 브라우저가 보내는 Origin과 같은 모양이고 경로(/konnect)는 뺀다.

    적힌 값을 호스트·포트로 다시 만들어 같을 때만 받는다. 기본 포트(https의 443 등)·빈 포트·사용자 이름이 든 값(IPv6 주소도)은
    브라우저의 Origin과 모양이 달라 옛 브라우저의 POST가 모두 403이 되므로 켜지 않는다.
    """
    u = urlsplit((url or "").strip())
    origin = f"{u.scheme}://{u.netloc}".lower()
    try:
        port = "" if u.port in (None, {"http": 80, "https": 443}.get(u.scheme)) else f":{u.port}"
        ok = u.scheme in ("http", "https") and u.hostname and origin == f"{u.scheme}://{u.hostname}{port}"
    except ValueError:  # 포트가 숫자가 아니거나 범위 밖이다
        ok = False
    if not ok:
        raise RuntimeError("APP_URL이 없거나 맞지 않아 앱을 켜지 않는다. .env에 .env.example의 APP_URL 줄을 더한다(base 9절).")
    return origin


APP_ORIGIN = app_origin(os.environ.get("APP_URL"))


def server_error(request: Request, e: Exception):
    """예상 밖 예외의 500. 미들웨어 바깥 층이 내는 응답이라 no-store를 여기서 붙인다. 예외는 Starlette가 다시 던져 기록된다."""
    return PlainTextResponse("Internal Server Error", status_code=500, headers={"Cache-Control": "no-store"})


# 앱 전체 의존성: 인증번호 메일 사본 지우기가 남아 있으면 다시 해 본다(S8 ②). 미들웨어로 만들지 않는다(DB 오류 기록, 이벤트 루프).
app = FastAPI(
    title="konnect",
    exception_handlers={DBAPIError: db_error, Exception: server_error},
    dependencies=[Depends(mail.retry_cleanup)],
)
app.include_router(auth.router, prefix="/api")
app.include_router(community.router, prefix="/api")  # /api/me/…가 me.py보다 먼저다(community 9절)
app.include_router(health.router, prefix="/api")
app.include_router(me.router, prefix="/api")
app.include_router(notify.router, prefix="/api")
app.include_router(programs.router, prefix="/api")
app.include_router(reviews.router, prefix="/api")
app.include_router(signup.router, prefix="/api")


@app.middleware("http")
async def same_origin_no_store(request: Request, call_next):
    """GET·HEAD가 아닌 요청은 같은 출처에서 온 것만 받고, 응답은 모두 캐시하지 않는다(base 6-1절).

    10/28 뒤 다른 *.kookmin.ac.kr 페이지가 보낸 POST에도 SameSite=Lax 쿠키가 실려서 경로를 돌기 전에 막는다.
    DB를 쓰지 않는다(async 미들웨어에서 동기 세션은 이벤트 루프를 막는다).
    """
    if request.method not in ("GET", "HEAD") and not _same_origin(request.headers):
        response = JSONResponse({"detail": {"code": "cross_site"}}, status_code=403)
    else:
        response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


def _same_origin(headers):
    """Sec-Fetch-Site가 있으면 그것만 보고, 없으면(옛 브라우저) Origin을 본다. 둘 다 없으면 브라우저가 아닌 요청이다."""
    site = headers.get("sec-fetch-site")
    if site is not None:
        return site == "same-origin"
    origin = headers.get("origin")
    return origin is None or origin == APP_ORIGIN
