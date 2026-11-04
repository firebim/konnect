"""community API(community 명세 6절, server.md S41~). 모두 로그인이 필요하다(6-1절).
`/api/me/…`는 account `me.py`보다 먼저 등록한다(9절)."""

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from konnect.account.profile import Name, Society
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
    title: str  # 보이는 대표 공지는 제목이 빈 값이 아니다(programs 5절)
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


class Anon(BaseModel):
    """익명으로 온 질문의 보낸 사람(4-1절)."""

    anon: Literal[True]


class Activity(BaseModel):
    program: Program
    picked: bool
    auto: bool


class Activities(BaseModel):
    items: list[Activity]


class Picks(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-10절)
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
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 새 계정의 고른 것을 덮지 않게 아무것도 읽거나 바꾸기 전에 거절한다
        raise api_error(409, "account_changed")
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
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-22절)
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
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 새 계정의 하루 10번을 쓰지 않게 아무것도 읽거나 쓰기 전에 거절한다
        raise api_error(409, "account_changed")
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


class MyRank(BaseModel):
    role: str
    total: int
    rank: int | None
    score: int
    goal_rank: int | None
    goal_left: int | None
    progress: int
    waiting: int


class SocietyRank(BaseModel):
    name: str
    members: int
    score: int
    rank: int
    helped: int


class MySociety(BaseModel):
    society: str | None
    rank: int | None
    score: int | None
    goal_rank: int | None
    goal_left: int | None
    progress: int | None
    waiting: int


class Rank(BaseModel):
    season: Season
    societies: list[SocietyRank]
    me: MySociety


@router.get("/rank")
def ranking(user_id: LoggedIn, conn: Conn) -> Rank:
    """학회별 랭킹(v2-1106 3-2·4절). 보는 사람의 신분과 관계없이 같은 순위이고 `me`는 내 학회의 줄이다."""
    mine = conn.execute(select(users.c.society).where(users.c.id == user_id)).first()
    if mine is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    now = clock.now()
    rank.close_last(conn, now)
    return rank.ranking(conn, user_id, mine.society, now)


class RankRecord(BaseModel):
    season: str
    role: str
    rank: int
    total: int
    score: int


class RankHistory(BaseModel):
    items: list[RankRecord]


@router.get("/me/rank-history")
def rank_history(user_id: LoggedIn, conn: Conn) -> RankHistory:
    """지난 학기 기록(6-20절). 새 시즌 첫 요청이면 지난 시즌을 먼저 닫는다(4-7절)."""
    rank.close_last(conn, clock.now())
    return RankHistory(items=rank.history(conn, user_id))


class Junior(BaseModel):
    """답을 기다리는 후배 카드(6-18절)."""

    id: int
    status: Literal["pending", "accepted"]
    program: Program | None  # 기타 질문은 None
    from_review: bool
    question: str  # 후배의 가장 최근 글. 숨긴 글은 빈 값
    asked_at: datetime
    peer: Person | Anon | None  # 탈퇴한 상대는 None
    fast_until: datetime | None


class Todo(BaseModel):
    program: Program
    saved_count: int
    review_count: int


class Written(BaseModel):
    review_id: int
    program: Program
    score: int
    views: int
    helpful: int
    asked: int


class Share(BaseModel):
    waiting: list[Junior]
    todo: list[Todo]
    done: list[Written]
    has_activities: bool
    my_rank: MyRank
    career_check: bool


@router.get("/share")
def share_page(user_id: LoggedIn, conn: Conn) -> Share:
    """경험 나누기(6-18절). `my_rank`는 랭킹의 `me`와 같다."""
    role = conn.scalar(select(users.c.role).where(users.c.id == user_id))
    if role is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    now = clock.now()
    rank.close_last(conn, now)
    return share.share(conn, user_id, role, now)


class Summary(BaseModel):
    chat_dot: bool
    request_count: int  # 채팅 요청 탭의 줄 수
    new_request: bool
    waiting: int
    my_reviews: int
    activities: int


@router.get("/community/summary")
def summary(user_id: LoggedIn, conn: Conn) -> Summary:
    """메뉴 점과 마이페이지 칸의 수(6-21절). 언제 물을지는 shell이 정한다(4-11절)."""
    if conn.scalar(select(users.c.id).where(users.c.id == user_id)) is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    rank.close_last(conn, clock.now())
    return share.summary(conn, user_id)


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
    """선배에게 질문하기·함께 경험한 사람(6-11절). 졸업생이 봐도 `status`·`request_id`를 준다(v2-1106 3-6절)."""
    if conn.scalar(select(users.c.id).where(users.c.id == user_id)) is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    return share.seniors(conn, user_id, program_id)


class Button(BaseModel):
    kind: Literal["request", "request_locked", "chat", "pending", "declined", "blocked", "none"]
    request_id: int | None


class RecentReview(BaseModel):
    id: int
    program_title: str | None
    score: int
    body: str


class WrittenReview(RecentReview):
    """사람 프로필 화면의 쓴 리뷰 전체 한 줄(v2-1106 11-4절)."""

    tip: str
    recommend: bool


class Profile(BaseModel):
    person: Person
    career_line: str | None
    society: Society | None  # 프로필 카드 칸(v2-1106 3-1절). 희망 진로는 졸업생 것도 저장된 그대로 준다
    intro: str | None
    wish: str | None
    resp: Resp | None
    stats: dict[str, int]
    score: int
    activities: list[Program]
    recent_reviews: list[RecentReview]
    reviews: list[WrittenReview]  # 보는 사람에게 보이는 리뷰 전체, 처음 쓴 때가 늦은 순
    asked: list[Program]  # 이 사람이 나에게 보낸 실명 대화 요청의 활동(같은 묶음은 한 번)
    connected: bool
    button: Button


class Contact(BaseModel):
    person: Person
    society: Society
    me: bool


class Contacts(BaseModel):
    items: list[Contact]


@router.get("/contacts")
def contacts(role: Literal["student", "alumni"], user_id: LoggedIn, conn: Conn) -> Contacts:
    """연락처 목록(v2-1106 3-3·4절). 보는 사람의 신분과 관계없이 같다."""
    if conn.scalar(select(users.c.id).where(users.c.id == user_id)) is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    return Contacts(items=share.contacts(conn, user_id, role))


class Topic(BaseModel):
    program_id: int | None
    title: str | None
    status: Literal["none", "pending", "declined", "connected", "blocked"]


class Topics(BaseModel):
    items: list[Topic]


PersonId = Annotated[int, Path(ge=-(2**63), le=2**63 - 1)]  # ProgramId와 같은 범위(bigint 밖은 500)
FromId = Annotated[int | None, Query(ge=-(2**63), le=2**63 - 1)]  # 조건에 맞지 않으면 없는 것처럼 답한다(6-12절)


@router.get("/people/{person_id}")
def person(person_id: PersonId, user_id: LoggedIn, conn: Conn, program_id: FromId = None, request_id: FromId = None) -> Profile:
    """사람 프로필(6-12절). 선배 목록에서 열면 `program_id`, 대화방에서 열면 `request_id`, 랭킹에서 열면 둘 다 없다."""
    if conn.scalar(select(users.c.id).where(users.c.id == user_id)) is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    return share.profile(conn, user_id, person_id, program_id, request_id)


@router.get("/people/{person_id}/topics")
def topics(person_id: PersonId, user_id: LoggedIn, conn: Conn) -> Topics:
    """대화 요청 창의 칩(6-12절). `status`가 `none`인 것만 고를 수 있다."""
    if conn.scalar(select(users.c.id).where(users.c.id == user_id)) is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    return Topics(items=share.topics(conn, user_id, person_id))
