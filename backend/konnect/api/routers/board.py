"""Board API(v2-1106 명세 3-4절·4절, server.md S63~). 모두 로그인이 필요하다."""

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import select

from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.api.routers.community import Person
from konnect.api.routers.me import SameAccount
from konnect.api.routers.reviews import BIGINT
from konnect.community import board
from konnect.core.tables.account import users

router = APIRouter()

NO_NUL = r"^[^\x00]*$"  # NUL은 PostgreSQL이 받지 않아 500이 된다
# 글쓰기와 고치기가 같은 검사를 쓴다(13절). 앞뒤 공백을 뺀 길이로 센다
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40, pattern=NO_NUL)]
Schedule = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40, pattern=NO_NUL)] | None
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000, pattern=NO_NUL)]


class Request(BaseModel):
    id: int
    status: Literal["pending", "accepted", "declined"]  # 보낸 쪽에 보이는 상태


class Post(BaseModel):
    """Board 글(4절). 목록 한 줄과 상세가 같은 모양이다."""

    id: int
    cat: Literal["event", "job", "occasion", "meetup", "mixer"]
    sub: str
    target: Literal["student", "alumni", "anyone"] | None  # 행사·채용만 있다. 운영팀 행사는 빈 값이다
    title: str
    schedule: str | None
    due: date | None  # 운영팀 행사만
    host: str | None  # 운영팀 행사만
    author: Person | None  # 운영팀 행사는 None
    body: str
    created_at: datetime
    reactions: int
    reacted: bool
    mine: bool
    request: Request | None  # 채용 글에 내가 보낸 가장 최근 대화 요청. 없거나 다시 문의할 수 있으면 None(S65)


class Posts(BaseModel):
    items: list[Post]


class NewPost(BaseModel):
    """졸업생의 글(2절·3-4절·12-2절). 앞뒤 공백을 뺀 길이로 센다. 어기면 422다."""

    model_config = ConfigDict(strict=True, extra="forbid")
    cat: Literal["event", "job", "occasion", "meetup", "mixer"]
    sub: str
    target: Literal["student", "alumni", "anyone"] | None = None
    title: Title
    schedule: Schedule = None
    body: Body

    @model_validator(mode="after")
    def _sub_target(self):
        if self.sub not in board.SUBS[self.cat]:
            raise ValueError("이 종류에 없는 세부")
        if (self.cat in ("event", "job")) != (self.target is not None):
            raise ValueError("대상은 행사·채용에만 있다")
        return self


class EditPost(BaseModel):
    """내 글 고치기(13절). 세 칸 모두 보낸다. 종류·세부·대상은 반응이 그 기준으로 눌렸으므로 못 바꾸고, 오면 422다."""

    model_config = ConfigDict(strict=True, extra="forbid")
    title: Title
    schedule: Schedule
    body: Body


class Created(BaseModel):
    id: int


class Reaction(BaseModel):
    reactions: int
    reacted: bool


class Participant(BaseModel):
    """명단 한 줄(12-3절). 내 줄 말고는 이름이 가려져 있다."""

    name: str
    adm_year: int | None
    role: Literal["student", "alumni"]
    society: str | None
    me: bool


class Participants(BaseModel):
    items: list[Participant]


class Grads(BaseModel):
    society: str
    names: list[str]


class Credits(BaseModel):
    """졸업 정보 엔딩 크레딧(4절). 비면 `groups`가 빈 목록이고 화면이 칸을 숨긴다."""

    year: int
    total: int
    groups: list[Grads]


PostId = Annotated[int, Path(**BIGINT)]


def _role(conn, user_id, lock=False):
    query = select(users.c.role).where(users.c.id == user_id)
    role = conn.scalar(query.with_for_update(read=True) if lock else query)
    if role is None:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    return role


@router.get("/board")
def posts(tab: Literal["konnect", "news"], user_id: LoggedIn, conn: Conn) -> Posts:
    """Board 목록(3-4절). 졸업생만 부른다. 재학생에게는 메뉴가 없고 홈 슬라이드에서 글로 바로 들어온다."""
    role = _role(conn, user_id)
    if role != "alumni":
        raise api_error(403, "alumni_only")
    return Posts(items=board.listing(conn, user_id, role, tab))


@router.post("/board", status_code=201)
def write(body: NewPost, user_id: SameAccount, conn: Conn) -> Created:
    """글쓰기(3-4절). 쿼리의 me_id가 다르면 아무것도 하기 전에 409다.
    탈퇴와 겹쳐 글을 넣을 때 외래 키 오류(500)가 나지 않게 users 줄을 FOR SHARE로 읽는다."""
    if _role(conn, user_id, lock=True) != "alumni":
        raise api_error(403, "alumni_only")
    return Created(id=board.write(conn, user_id, body.model_dump()))


@router.get("/board/picks")
def picks(user_id: LoggedIn, conn: Conn, cat: Literal["all", "event", "job", "mixer"] = "all") -> Posts:
    """재학생 홈 슬라이드(3-5절). 졸업생에게도 같은 글을 준다(졸업생 화면에는 홈이 없다).
    `cat`은 슬라이드 종류(11-5절, 12-2절)이고 다른 값은 422다."""
    return Posts(items=board.picks(conn, user_id, cat))


@router.get("/board/credits")
def credits(user_id: LoggedIn, conn: Conn) -> Credits:
    """졸업 정보(3-7절). 졸업생만 부른다(Notice 맨 위). 이름은 운영 명령으로 넣은 그대로다."""
    if _role(conn, user_id) != "alumni":
        raise api_error(403, "alumni_only")
    return Credits(**board.grads(conn))


# /board/picks·/board/credits(S64·S66)는 이 경로보다 위에 둔다. 아래에 두면 글 번호로 읽혀 422다
@router.get("/board/{post_id}")
def post(post_id: PostId, user_id: LoggedIn, conn: Conn) -> Post:
    """글 상세(3-4절). 없거나 숨겼거나 볼 수 없는 글은 모두 404다. 지난 행사도 열린다."""
    found = board.detail(conn, user_id, _role(conn, user_id), post_id)
    if found is None:
        raise api_error(404, "post_not_found")
    return Post(**found)


@router.patch("/board/{post_id}")
def edit(post_id: PostId, body: EditPost, user_id: SameAccount, conn: Conn) -> Post:
    """내 글 고치기(13절). 쿼리의 me_id가 다르면 아무것도 하기 전에 409다. 볼 수 없는 글(숨긴 내 글 포함)은 404,
    남의 글과 운영팀 행사는 403 `not_author`다."""
    found = board.edit(conn, user_id, _role(conn, user_id), post_id, body.model_dump())
    if found is None:
        raise api_error(404, "post_not_found")
    return Post(**found)


@router.delete("/board/{post_id}", status_code=204)
def remove(post_id: PostId, user_id: SameAccount, conn: Conn) -> None:
    """내 글 지우기(13절). 숨기지 않고 줄을 지운다. 이미 지운 글은 404다. 그 밖은 고치기와 같다."""
    if board.remove(conn, user_id, _role(conn, user_id), post_id) is None:
        raise api_error(404, "post_not_found")


@router.get("/board/{post_id}/people")
def participants(post_id: PostId, user_id: LoggedIn, conn: Conn) -> Participants:
    """참여자 명단(12-3절). 볼 수 없는 글은 404, 채용·경조사는 쓴 사람이 아니면 403 `not_author`다."""
    found = board.people(conn, user_id, _role(conn, user_id), post_id)
    if found is None:
        raise api_error(404, "post_not_found")
    return Participants(items=found)


@router.put("/board/{post_id}/reaction")
def react(post_id: PostId, user_id: SameAccount, conn: Conn) -> Reaction:
    return _react(conn, user_id, post_id, True)


@router.delete("/board/{post_id}/reaction")
def unreact(post_id: PostId, user_id: SameAccount, conn: Conn) -> Reaction:
    return _react(conn, user_id, post_id, False)


def _react(conn, user_id, post_id, on):
    """반응(3-4절). 쿼리의 me_id가 다르면 아무것도 하기 전에 409다. 볼 수 없는 글은 404, 대상이 아닌 글은 403 `not_target`(10-2절),
    다른 학회 모임은 403 `society_only`다(12-2절).
    탈퇴와 겹쳐 반응을 넣을 때 외래 키 오류(500)가 나지 않게 users 줄을 FOR SHARE로 읽는다."""
    found = board.react(conn, user_id, _role(conn, user_id, lock=True), post_id, on)
    if found is None:
        raise api_error(404, "post_not_found")
    return Reaction(**found)
