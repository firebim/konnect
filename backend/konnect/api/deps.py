"""API 공통: 오류 응답, 요청마다 DB 거래, DB 오류 기록(server.md S1)."""

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import PlainTextResponse
from psycopg import pq
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from konnect.core import db

log = logging.getLogger(__name__)


def api_error(status, code, **fields):
    """오류 응답 {"detail": {"code": code, ...}}(account 6-1절). `raise api_error(403, "signup_closed", open_at=...)`.

    시각 같은 값은 JSON 글로 바꿔 싣는다.
    """
    return HTTPException(status, jsonable_encoder({"code": code, **fields}))


def get_conn():
    """요청 하나에 DB 거래 하나. 정상 응답과 4xx는 확정하고, 그 밖의 예외(5xx)는 되돌린다.

    4xx에서도 확정해야 인증번호 틀린 횟수(S7)가 남는다. 그래서 4xx를 내는 갈래는 쓰기 전에 검사한다.
    DB 오류를 잡아 응답을 내는 갈래는 그 문장을 `with session.begin_nested():`로 감싼다. 감싸지 않으면
    PostgreSQL이 거래 전체를 깨뜨리고, 깨진 거래를 확정하면 오류 없이 앞서 쓴 줄까지 사라진다. 그래서 깨진 거래는 500을 낸다.
    요청 전체를 되돌리고 DB를 쓰지 않는 응답을 낼 때는 `session.rollback()` 뒤에 응답한다(auth.google_callback). 앞서 쓴 줄까지 지워야 해서다.
    확정이 실패해도 응답을 골라야 하는 경로는 경로 안에서 `commit_checked(session)`까지 한다(auth.google_callback). 그 뒤 이 함수의 확정은 할 일이 없다.
    DB 오류를 다른 예외로 바꿀 때는 `from None`으로 낸다. 500이 되면 예외 사슬째 기록돼 오류 글의 DETAIL(이메일 등)이 남는다.
    연결은 첫 문장을 보낼 때 연다.
    """
    with db.open_session() as session:
        try:
            yield session
        except HTTPException as e:
            if e.status_code < 500:
                commit_checked(session)
            raise
        commit_checked(session)


def commit_checked(session):
    if session.in_transaction():
        status = session.connection().connection.driver_connection.info.transaction_status
        if status == pq.TransactionStatus.INERROR:
            # from None: 앞의 DB 오류가 사슬째 기록되지 않게 한다.
            raise RuntimeError("DB 오류로 깨진 거래라 확정하지 않는다(그 문장을 begin_nested로 감싼다)") from None
    session.commit()


# scope="function": 응답을 보내기 전에 확정한다. 확정이 실패하면 200 대신 500이 나간다.
# 경로는 Depends(get_conn)이 아니라 Conn으로 받는다. scope가 다르면 한 요청에 세션이 둘 생긴다.
# Conn을 받는 경로는 async def가 아니라 def로 쓴다. 동기 세션이 이벤트 루프를 막는다.
Conn = Annotated[Session, Depends(get_conn, scope="function")]


def log_db_error(where, e):
    """DB 오류는 종류·SQLSTATE·제약 이름만 기록한다. 오류 글의 DETAIL에는 이메일 같은 값이 그대로 있다."""
    orig = e.orig
    constraint = getattr(getattr(orig, "diag", None), "constraint_name", None)
    log.error("DB 오류 %s: %s sqlstate=%s 제약=%s", where, type(orig).__name__, getattr(orig, "sqlstate", None), constraint)


def db_error(request: Request, e: DBAPIError):
    """잡지 않은 DB 오류의 처리기(api/main.py). 기본 처리는 오류 글 전체를 서버 기록에 남긴다."""
    route = request.scope.get("route")
    log_db_error(route.path if route else request.method, e)
    return PlainTextResponse("Internal Server Error", status_code=500)
