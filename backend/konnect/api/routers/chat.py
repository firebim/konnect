"""대화 API(community 명세 6-13~6-17절, server.md S45~). 모두 로그인이 필요하다(6-1절)."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from konnect.account.session import LoggedIn
from konnect.api.deps import Conn
from konnect.api.routers.community import Person, Program
from konnect.api.routers.reviews import BIGINT
from konnect.community import chat
from konnect.notify import push

router = APIRouter()


class NewChat(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    to_user: Annotated[int, Field(**BIGINT)]
    program_id: Annotated[int, Field(**BIGINT)] | None  # 빈 값이면 기타 질문
    anon: bool
    # 앞뒤 공백을 뺀 1~500자. NUL은 PostgreSQL이 받지 않아 500이 된다
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00]*$")]


class Sent(BaseModel):
    id: int
    status: Literal["pending"]


@router.post("/chat", status_code=201)
def ask(body: NewChat, user_id: LoggedIn, conn: Conn, background: BackgroundTasks) -> Sent:
    """대화 요청 보내기(6-13절). 차단당한 사람이 보내도 똑같이 `pending`이다(4-4절)."""
    rid, note = chat.ask(conn, user_id, body.to_user, body.program_id, body.anon, body.question)
    background.add_task(push.deliver, note)  # 확정한 뒤 응답 뒤에 보낸다
    return Sent(id=rid, status="pending")


class Anon(BaseModel):
    """익명으로 온 질문의 보낸 사람(4-1절)."""

    anon: Literal[True]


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
