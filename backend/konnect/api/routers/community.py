"""community API(community 명세 6절, server.md S41~). 모두 로그인이 필요하다(6-1절).
`/api/me/…`는 account `me.py`보다 먼저 등록한다(9절)."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from konnect.account.profile import Name
from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.api.routers.programs import ProgramId
from konnect.community import groups, rank, referral, share
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.programs.query import visible_ids

router = APIRouter()


class Program(BaseModel):
    """프로그램 칸(6-1절): programs `brief`의 네 칸."""

    id: int
    title: str | None
    category: str | None
    dept: str


class Person(BaseModel):
    """사람 칸(6-1절)."""

    id: int
    name: str | None
    role: str
    department: str | None
    adm_year: int | None
    photo_url: str | None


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


class Season(BaseModel):
    name: str
    start: date
    end: date
    days_left: int
    progress: int


class Ranked(BaseModel):
    person: Person
    rank: int
    score: int
    title: str
    me: bool


class Podium(Ranked):
    helped: int | None


class Listed(Ranked):
    move: int


class MyRank(BaseModel):
    role: str
    total: int
    rank: int | None
    score: int
    goal_rank: int | None
    goal_left: int | None
    progress: int
    waiting: int


class Rank(BaseModel):
    role: str
    season: Season
    total: int
    podium: list[Podium]
    list: list[Listed]
    me: MyRank


@router.get("/rank")
def ranking(role: Literal["student", "alumni"], user_id: LoggedIn, conn: Conn) -> Rank:
    """랭킹(6-19절). `me`는 보고 있는 탭과 관계없이 내 신분의 순위다."""
    mine = conn.scalar(select(users.c.role).where(users.c.id == user_id))
    if mine is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    return rank.ranking(conn, role, user_id, mine, clock.now())


class Resp(BaseModel):
    days: int | None
    accept_rate: int | None


class ReviewLink(BaseModel):
    id: int
    score: int


class Senior(BaseModel):
    person: Person
    term: str | None
    resp: Resp | None
    helped: int
    review: ReviewLink | None
    status: Literal["none", "pending", "declined", "connected", "blocked"] | None
    request_id: int | None


class Seniors(BaseModel):
    program: Program
    items: list[Senior]


@router.get("/programs/{program_id}/seniors")
def seniors(program_id: ProgramId, user_id: LoggedIn, conn: Conn) -> Seniors:
    """선배에게 질문하기·함께 경험한 사람(6-11절). 졸업생이 보면 `status`·`request_id`가 `null`이다."""
    role = conn.scalar(select(users.c.role).where(users.c.id == user_id))
    if role is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    return share.seniors(conn, user_id, role, program_id)
