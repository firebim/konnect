"""API 공통: 오류 응답과 요청마다 DB 거래(server.md S1)."""

from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from konnect.core import db


def api_error(status, code, **fields):
    """오류 응답 {"detail": {"code": code, ...}}(account 6-1절). `raise api_error(403, "signup_closed", open_at=...)`."""
    return HTTPException(status, {"code": code, **fields})


def get_conn():
    """요청 하나에 DB 거래 하나. 정상 응답과 4xx는 확정하고, 그 밖의 예외(5xx)는 되돌린다.

    4xx에서도 확정해야 인증번호 틀린 횟수(S7)가 남는다. 그래서 4xx를 내는 갈래는 쓰기 전에 검사한다.
    연결은 첫 문장을 보낼 때 연다.
    """
    with db.open_session() as session:
        try:
            yield session
        except HTTPException as e:
            if e.status_code < 500:
                session.commit()
            raise
        session.commit()


# scope="function": 응답을 보내기 전에 확정한다. 확정이 실패하면 200 대신 500이 나간다.
Conn = Annotated[Session, Depends(get_conn, scope="function")]
