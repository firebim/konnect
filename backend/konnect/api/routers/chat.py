"""대화 API(community 명세 6-13~6-17절, server.md S45~). 모두 로그인이 필요하다(6-1절)."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Path, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.api.routers.community import Anon, Person, Program
from konnect.api.routers.me import SameAccount
from konnect.api.routers.reviews import BIGINT
from konnect.community import chat, reports
from konnect.notify import push

router = APIRouter()


class NewChat(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-13절)
    to_user: Annotated[int, Field(**BIGINT)]
    program_id: Annotated[int, Field(**BIGINT)] | None  # 빈 값이면 기타 질문
    board_post_id: Annotated[int, Field(**BIGINT)] | None = None  # 채용 문의의 글(v2-1106 3-6절). 받는 사람은 그 글쓴이다
    anon: bool
    # 앞뒤 공백을 뺀 1~500자, 채용 문의는 1~1500자(3-6절). NUL은 PostgreSQL이 받지 않아 500이 된다
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500, pattern=r"^[^\x00]*$")]

    @model_validator(mode="after")
    def _question_length(self):
        if self.board_post_id is None and len(self.question) > 500:
            raise ValueError("채용 문의가 아니면 500자까지")
        return self


class Asked(BaseModel):
    id: int
    status: Literal["pending"]


@router.post("/chat", status_code=201)
def ask(body: NewChat, user_id: LoggedIn, conn: Conn, background: BackgroundTasks) -> Asked:
    """대화 요청 보내기(6-13절). 차단당한 사람이 보내도 똑같이 `pending`이다(4-4절)."""
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 새 계정의 이름으로 나가지 않게 아무것도 읽거나 쓰기 전에 거절한다
        raise api_error(409, "account_changed")
    rid, note = chat.ask(conn, user_id, body.to_user, body.program_id, body.anon, body.question, body.board_post_id)
    background.add_task(push.deliver, note)  # 확정한 뒤 응답 뒤에 보낸다
    return Asked(id=rid, status="pending")


class BoardPost(BaseModel):
    id: int
    title: str


class Last(BaseModel):
    text: str  # 숨긴 글은 빈 값
    mine: bool
    hidden: bool
    at: datetime


class Room(BaseModel):
    id: int
    asker: bool
    peer: Person | Anon | None  # 탈퇴한 상대는 None
    program: Program | None  # 기타 질문은 None
    board_post: BoardPost | None  # 채용 문의의 글. 아니거나 지금 볼 수 없는 글(숨김·지움)이면 None(v2-1106 3-6절)
    last: Last
    unread: int
    ended: Literal["left", "withdrawn"] | None


class SentRoom(Room):
    status: Literal["pending", "declined"]


class Rooms(BaseModel):
    rooms: list[Room]
    received: list[Room]
    sent: list[SentRoom]


@router.get("/chat")
def rooms(user_id: LoggedIn, conn: Conn) -> Rooms:
    """채팅 목록(6-14절). 안읽음 탭은 화면이 `rooms`에서 고른다."""
    return Rooms(**chat.listing(conn, user_id))


ChatId = Annotated[int, Path(**BIGINT)]


class Message(Last):
    id: int


class ChatRoom(BaseModel):
    id: int
    asker: bool
    status: Literal["pending", "accepted", "declined"]
    anon: bool
    peer: Person | Anon | None  # 탈퇴한 상대는 None
    program: Program | None  # 기타 질문은 None
    board_post: BoardPost | None  # 채용 문의의 글. 아니거나 지금 볼 수 없는 글(숨김·지움)이면 None(v2-1106 3-6절)
    ended: Literal["left", "withdrawn"] | None
    thanked: bool
    can_thank: bool
    messages: list[Message]


class NewMessage(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-16절)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]*$")]


@router.get("/chat/{chat_id}")
def room(chat_id: ChatId, user_id: SameAccount, conn: Conn, after: Annotated[int | None, Query(**BIGINT)] = None) -> ChatRoom:
    """대화방(6-15절). 화면이 열려 있는 동안 3초마다 `after`로 새 글만 묻는다(4-11절).
    받을 때마다 읽은 위치와 '보는 중'을 옮기므로 읽기지만 쿼리 me_id를 받는다. 다르면 방을 보기 전에 거절한다."""
    return ChatRoom(**chat.room(conn, user_id, chat_id, after))


@router.post("/chat/{chat_id}/messages", status_code=201)
def write(chat_id: ChatId, body: NewMessage, user_id: LoggedIn, conn: Conn, background: BackgroundTasks) -> Message:
    """글 보내기(6-16절). 409 `room_closed`면 화면이 방을 다시 받는다."""
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 새 계정의 방에 글이 남지 않게 아무것도 읽거나 쓰기 전에 거절한다
        raise api_error(409, "account_changed")
    msg, note = chat.write(conn, user_id, chat_id, body.text)
    background.add_task(push.deliver, note)  # 확정한 뒤 응답 뒤에 보낸다
    return Message(**msg)


class Decided(BaseModel):
    status: Literal["pending", "declined"]


class Thanked(BaseModel):
    thanked: Literal[True]


# 수락·거절·되돌리기·도움이 됐어요·나가기·차단·신고는 본문이 없어 me_id를 쿼리로 받는다(6-17절). 빠졌거나 다르면 방을 보기 전에 거절한다.
@router.post("/chat/{chat_id}/accept")
def accept(chat_id: ChatId, user_id: SameAccount, conn: Conn, background: BackgroundTasks) -> ChatRoom:
    """수락(6-17절). 409 `not_pending`이면 화면이 방을 다시 받는다."""
    shown, note = chat.accept(conn, user_id, chat_id)
    background.add_task(push.deliver, note)  # 확정한 뒤 응답 뒤에 보낸다
    return ChatRoom(**shown)


@router.post("/chat/{chat_id}/decline")
def decline(chat_id: ChatId, user_id: SameAccount, conn: Conn) -> Decided:
    """거절(6-17절). 화면은 4초 동안 '되돌리기'를 보인다."""
    chat.decline(conn, user_id, chat_id)
    return Decided(status="declined")


@router.post("/chat/{chat_id}/undo-decline")
def undo_decline(chat_id: ChatId, user_id: SameAccount, conn: Conn) -> Decided:
    """거절 되돌리기(6-17절). 60초가 지났으면 409 `too_late`."""
    chat.undo_decline(conn, user_id, chat_id)
    return Decided(status="pending")


@router.post("/chat/{chat_id}/thanks")
def thank(chat_id: ChatId, user_id: SameAccount, conn: Conn) -> Thanked:
    """도움이 됐어요(6-17절). 되돌릴 수 없다."""
    chat.thank(conn, user_id, chat_id)
    return Thanked(thanked=True)


@router.post("/chat/{chat_id}/leave", status_code=204)
def leave(chat_id: ChatId, user_id: SameAccount, conn: Conn) -> None:
    """대화방 나가기(6-17절). 화면은 채팅 목록으로 간다."""
    chat.leave(conn, user_id, chat_id)


@router.post("/chat/{chat_id}/block", status_code=204)
def block(chat_id: ChatId, user_id: SameAccount, conn: Conn) -> None:
    """차단(6-17절). 되돌릴 수 없다. 화면은 채팅 목록으로 간다."""
    chat.block(conn, user_id, chat_id)


@router.post("/chat/{chat_id}/report", status_code=204)
def report(chat_id: ChatId, user_id: SameAccount, conn: Conn, background: BackgroundTasks) -> None:
    """대화 신고(6-17절). 화면은 '신고를 접수했어요'만 보이고 대화는 그대로다."""
    if (report_id := chat.report(conn, user_id, chat_id)) is not None:
        background.add_task(reports.alert, "chat", chat_id, report_id)  # 확정한 뒤 응답 뒤에 보낸다
