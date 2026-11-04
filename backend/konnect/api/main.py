"""FastAPI 앱(server.md S1). 모든 API 경로는 /api로 시작한다.

실행: backend 폴더에서 `uv run --env-file ../.env uvicorn konnect.api.main:app --reload --host 127.0.0.1`
"""

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.exc import DBAPIError
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware

from konnect.account import alumni, mail, profile
from konnect.api.deps import api_error, db_error
from konnect.api.routers import alumni_files, auth, board, chat, community, health, me, notify, programs, reviews, signup
from konnect.community.reviews import proof_dir
from konnect.notify import push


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
if os.environ.get("PHOTO_DIR"):  # 틀린 값이면 사진이 없는 사람의 탈퇴·해지까지 모두 500이 되므로 켜지 않는다(S36 리뷰)
    profile.photo_dir()
if os.environ.get("PROOF_DIR"):  # 틀린 값이면 참여 인증 사진이 있는 리뷰 지우기가 500이 된다(S54)
    proof_dir()
# 틀린 값이면 내려받기가 모두 500이 된다. 반복 작업이 도는 곳(교수님 서버)에서 비면 7일 지우기도 돌지 않는다(S35 재리뷰)
if os.environ.get("ALUMNI_FILE_DIR") or os.environ.get("NOTIFY_JOBS") == "true":
    alumni.file_dir()


def server_error(request: Request, e: Exception):
    """예상 밖 예외의 500. 미들웨어 바깥 층이 내는 응답이라 no-store를 여기서 붙인다. 예외는 Starlette가 다시 던져 기록된다."""
    return PlainTextResponse("Internal Server Error", status_code=500, headers={"Cache-Control": "no-store"})


class AsciiJSON(JSONResponse):
    """오류 응답(S37). 글자를 \\uXXXX로 적어, 보낸 짝 없는 서로게이트(\\ud800)가 실려도 UTF-8로 바꾸다 500이 되지 않는다."""

    def render(self, content):
        return json.dumps(content, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode()


def http_error(request: Request, e: HTTPException):
    """api_error와 Starlette의 404·405. 모양은 FastAPI 기본 {"detail": ...}과 같다."""
    return AsciiJSON({"detail": e.detail}, status_code=e.status_code, headers=e.headers)


def validation_error(request: Request, e: RequestValidationError):
    """값 형식 오류 422(base 6-1절). FastAPI 기본 모양에서 input을 빼고 앞의 10개만 돌려준다(S37).

    input은 보낸 값이고, 빠진 칸이면 본문 전체라 칸 수만큼 응답에 실린다. 화면은 422의 detail을 읽지 않는다.
    loc의 키는 앞 40자만 둔다. 모르는 키(extra_forbidden)와 dict 칸의 키는 보낸 그대로라 길 수 있다.
    """
    errors = [
        {**{k: v for k, v in err.items() if k != "input"}, "loc": [p[:40] if isinstance(p, str) else p for p in err["loc"]]}
        for err in e.errors()[:10]
    ]
    return AsciiJSON({"detail": jsonable_encoder(errors)}, status_code=422)


LIMIT = 64 * 1024  # 본문 상한(S37). account의 가장 큰 PATCH가 2KB, community의 가장 긴 글이 10KB 안쪽이다


# 사진 올리기. 방식마다 경로다. $는 끝 줄바꿈 앞에서도 맞는다
IMAGE_UPLOADS = {"PUT": re.compile(r"/api/(me/photo|reviews/[^/]+/proof)\Z"), "POST": re.compile(r"/api/chat/[^/]+/image\Z")}


class BodyLimit:
    """본문이 LIMIT를 넘으면 처리 전에 413 too_large(base 6-1절). 사진 올리기(PUT /api/me/photo, /api/reviews/{id}/proof,
    POST /api/chat/{id}/image)는 빼고 그 경로가 센다(image_body 5MB S36·S54, 대화 사진 1MB v2-1106 11-2절).

    Content-Length가 넘으면 경로를 부르지 않고 바로 답한다. 없으면(chunked) 읽은 바이트를 세다가 넘는 순간 api_error를 낸다.
    FastAPI는 본문을 읽다 난 HTTPException을 그대로 다시 던지므로 http_error가 그린다.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or ((upload := IMAGE_UPLOADS.get(scope["method"])) and upload.search(scope["path"])):
            return await self.app(scope, receive, send)
        length = Headers(scope=scope).get("content-length", "")
        if length.isdecimal() and int(length) > LIMIT:  # 숫자가 아니면 읽은 바이트로 센다
            return await http_error(None, api_error(413, "too_large"))(scope, receive, send)
        read = 0

        async def counted():
            nonlocal read
            message = await receive()
            read += len(message.get("body", b""))
            if read > LIMIT:
                raise api_error(413, "too_large")
            return message

        await self.app(scope, counted, send)


@asynccontextmanager
async def lifespan(app):
    """NOTIFY_JOBS가 참이면(교수님 서버만) 1분마다 깨는 반복 작업을 띄우고 꺼질 때 멈춘다(notify 5-3절, S58)."""
    task = asyncio.create_task(push.jobs()) if os.environ.get("NOTIFY_JOBS") == "true" else None
    yield
    if task:
        task.cancel()


# 앱 전체 의존성: 인증번호 메일 사본 지우기가 남아 있으면 다시 해 본다(S8 ②). 미들웨어로 만들지 않는다(DB 오류 기록, 이벤트 루프).
# BodyLimit는 아래 same_origin_no_store 안쪽에 돈다. 다른 출처 요청은 본문을 읽기 전에 막고, 413에도 no-store가 붙는다.
app = FastAPI(
    title="konnect",
    exception_handlers={
        HTTPException: http_error, RequestValidationError: validation_error, DBAPIError: db_error, Exception: server_error,
    },
    middleware=[Middleware(BodyLimit)],
    dependencies=[Depends(mail.retry_cleanup)],
    lifespan=lifespan,
)
app.include_router(alumni_files.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(board.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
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
    경로가 Cache-Control을 정한 응답만 그대로 둔다(대화 사진 보기, v2-1106 11-2절).

    10/28 뒤 다른 *.kookmin.ac.kr 페이지가 보낸 POST에도 SameSite=Lax 쿠키가 실려서 경로를 돌기 전에 막는다.
    DB를 쓰지 않는다(async 미들웨어에서 동기 세션은 이벤트 루프를 막는다).
    """
    if request.method not in ("GET", "HEAD") and not _same_origin(request.headers):
        response = JSONResponse({"detail": {"code": "cross_site"}}, status_code=403)
    else:
        response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    return response


def _same_origin(headers):
    """Sec-Fetch-Site가 있으면 그것만 보고, 없으면(옛 브라우저) Origin을 본다. 둘 다 없으면 브라우저가 아닌 요청이다."""
    site = headers.get("sec-fetch-site")
    if site is not None:
        return site == "same-origin"
    origin = headers.get("origin")
    return origin is None or origin == APP_ORIGIN
