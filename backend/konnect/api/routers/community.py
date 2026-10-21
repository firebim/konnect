"""community API(community 명세 6절, server.md S41~). 모두 로그인이 필요하다(6-1절).
`/api/me/…`는 account `me.py`보다 먼저 등록한다(9절)."""

from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.community import groups
from konnect.core.tables.account import users
from konnect.programs.query import visible_ids

router = APIRouter()


class Program(BaseModel):
    """프로그램 칸(6-1절): programs `brief`의 네 칸."""

    id: int
    title: str | None
    category: str | None
    dept: str


class Activity(BaseModel):
    program: Program
    picked: bool
    auto: bool


class Activities(BaseModel):
    items: list[Activity]


class Picks(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    # ProgramId와 같은 범위(bigint 밖은 visible_ids에서 500, S38 리뷰). 개수 상한은 AI가 정함
    program_ids: list[Annotated[int, Field(ge=-(2**63), le=2**63 - 1)]] = Field(max_length=100)


@router.get("/me/activities")
def activities(user_id: LoggedIn, conn: Conn) -> Activities:
    """참여한 활동(6-10절). 묶음마다 한 줄이다(4-2절)."""
    return Activities(items=groups.activities(conn, user_id))


@router.put("/me/activities")
def put_activities(body: Picks, user_id: LoggedIn, conn: Conn) -> Activities:
    """직접 고른 것 전부를 바꾼다(6-10절). 보이지 않는 프로그램이 하나라도 있으면 바꾸지 않고 404다.
    pick 목록의 거르기는 보여 주기일 뿐이라 받은 식별자를 다시 거른다(S29 보안 리뷰)."""
    # users 줄을 배타 잠금으로 읽는다. 탈퇴(forget_user)가 고른 것을 지운 뒤 새 줄이 들어가 users 삭제가 막히지 않게 하고,
    # 같은 사람의 PUT 둘이 겹쳐 두 목록이 합쳐지거나 서로 지운 줄을 기다려 교착되지 않게 차례로 한다(리뷰)
    if conn.scalar(select(users.c.id).where(users.c.id == user_id).with_for_update()) is None:
        raise api_error(401, "not_logged_in")
    if len(visible_ids(conn, user_id, body.program_ids)) != len(body.program_ids):
        raise api_error(404, "program_not_found")
    groups.set_picks(conn, user_id, body.program_ids)
    return activities(user_id, conn)
