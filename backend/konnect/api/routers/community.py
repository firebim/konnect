"""community API(community 명세 6절, server.md S52~). 모두 로그인이 필요하다(account 6-1절)."""

from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from konnect.account.profile import Name
from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.community import referral
from konnect.core.tables.account import users

router = APIRouter()


class ReferrerSearch(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    adm_year: Annotated[int, Field(ge=1000, le=9999)]
    name: Name  # 저장된 이름과 같은 규칙. NUL 같은 글자는 PostgreSQL이 거절해 500이 되므로 422로 막는다


class Referrer(BaseModel):
    id: int
    name: str
    department: str | None
    adm_year: int


class ReferrerList(BaseModel):
    items: list[Referrer]
    left: int


@router.post("/referrers/search", response_model=ReferrerList)
def search_referrers(user_id: LoggedIn, conn: Conn, body: ReferrerSearch):
    """졸업생 온보딩의 추천인 찾기(6-22절). 이름이 접속 기록에 남지 않게 본문으로 받는다."""
    # 졸업생이 아니면 횟수를 쓰기 전에 막는다. 4xx도 확정되므로 429에서도 횟수는 그대로 남는다.
    # 탈퇴(forget_user)와 겹쳐 횟수를 넣을 때 외래 키 오류(500)가 나지 않게 users 줄을 FOR SHARE로 읽는다(programs.py와 같다).
    role = conn.scalar(select(users.c.role).where(users.c.id == user_id).with_for_update(read=True))
    if role is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    if role != "alumni":
        raise api_error(403, "alumni_only")
    try:
        items, left = referral.search(conn, user_id, body.adm_year, body.name)
    except referral.SearchLimit:
        raise api_error(429, "search_limit") from None
    return {"items": items, "left": left}
