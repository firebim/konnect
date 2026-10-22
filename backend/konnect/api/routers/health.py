"""GET /api/health: 로그인 없이 DB에 닿는지 본다(base 2단계 5절)."""

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from konnect.api.deps import Conn, api_error, log_db_error

router = APIRouter()


class Health(BaseModel):
    status: str
    db: int


@router.get("/health")
def health(session: Conn) -> Health:
    try:
        one = session.execute(text("SELECT 1")).scalar_one()
    except OperationalError as e:
        log_db_error("health", e)
        raise api_error(503, "db_unavailable") from None  # 오류 문구(호스트 등)를 응답에 싣지 않는다.
    return Health(status="ok", db=one)
