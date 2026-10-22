"""대화 API(community 명세 6-13~6-17절, server.md S45~). 모두 로그인이 필요하다(6-1절)."""

from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from konnect.account.session import LoggedIn
from konnect.api.deps import Conn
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
