"""내 정보와 학과 목록 API(account 명세 6-5·6-11절, server.md S10). 모두 로그인이 필요하다(6-1절)."""

from fastapi import APIRouter

from konnect.account import profile
from konnect.account.codes import drop_expired_codes
from konnect.account.session import LoggedIn, drop_expired_sessions
from konnect.api.deps import Conn
from konnect.core.departments import DEPARTMENTS

router = APIRouter()


@router.get("/me")
def get_me(user_id: LoggedIn, conn: Conn):
    # 정해진 때 도는 작업이 없어 처리 전에 지난 인증 기록과 세션을 지운다(4-2절, S7·S9).
    drop_expired_codes(conn)
    drop_expired_sessions(conn)
    return profile.read_me(conn, user_id)


@router.get("/departments")
def departments(user_id: LoggedIn):
    return [{"college": college, "departments": names} for college, names in DEPARTMENTS.items()]
