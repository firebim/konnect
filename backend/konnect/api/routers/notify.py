"""notify API(notify 명세 6절, server.md S55~S57). 모두 로그인이 필요하다(6-1절)."""

import os
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.core import clock
from konnect.notify import push

router = APIRouter()

Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+={0,2}$", max_length=200)]  # 브라우저가 준 base64url


class Keys(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    p256dh: Key
    auth: Key


class SubIn(BaseModel):
    """브라우저의 PushSubscription.toJSON() 그대로(6-5절)."""

    model_config = ConfigDict(strict=True, extra="forbid")
    endpoint: str  # 모양·길이는 경로가 보고 400 bad_endpoint를 낸다
    keys: Keys
    expirationTime: float | None = None  # 브라우저가 넣는 칸. 받고 쓰지 않는다


class PushKey(BaseModel):
    public_key: str
    deadline_push: bool


@router.get("/push/key")
def push_key(user_id: LoggedIn) -> PushKey:
    """VAPID 공개 키와 마감 휴대폰 알림을 보내는 날인지(6-4절)."""
    key = os.environ.get("VAPID_PUBLIC_KEY")
    if not key:
        raise RuntimeError("VAPID_PUBLIC_KEY가 없다. .env에 .env.example의 VAPID 줄을 더한다(notify 9절).")
    return PushKey(public_key=key, deadline_push=clock.since(clock.NOV6))


@router.put("/push/subs", status_code=204)
def save_sub(body: SubIn, user_id: LoggedIn, conn: Conn) -> None:
    """이 기기의 구독을 저장한다(6-5절, 5-1절)."""
    if not push.valid_endpoint(body.endpoint):
        raise api_error(400, "bad_endpoint")
    push.save(conn, user_id, body.endpoint, body.keys.p256dh, body.keys.auth)
