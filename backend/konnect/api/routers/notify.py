"""notify API(notify 명세 6절, server.md S55~S57). 모두 로그인이 필요하다(6-1절)."""

import os
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.core import clock
from konnect.notify import alerts, push

router = APIRouter()

Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+={0,2}$", max_length=200)]  # 브라우저가 준 base64url


class Keys(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    p256dh: Key
    auth: Key


class SubIn(BaseModel):
    """브라우저의 PushSubscription.toJSON()에 me_id를 더한 것(6-5절)."""

    model_config = ConfigDict(strict=True, extra="forbid")
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-5절)
    endpoint: str  # 모양·길이는 경로가 보고 400 bad_endpoint를 낸다
    keys: Keys
    expirationTime: float | None = None  # 브라우저가 넣는 칸. 받고 쓰지 않는다


class Alert(BaseModel):
    key: str
    kind: Literal["msg", "req", "acc", "due", "task", "rec", "feedback"]
    label: str
    title: str
    sub: str
    category: str | None  # 새 프로그램만
    at: datetime
    read: bool
    link: str | None  # 피드백·문의 답은 누르면 갈 곳이 없다(v2-1106 3-8절)


class Alerts(BaseModel):
    items: list[Alert]


ID = "[0-9]{1,18}"  # 자릿수를 둬 아주 긴 값이 500이 아니라 422로 끝난다(S40 DB 리뷰)


class ReadIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-3절)
    key: Annotated[str, Field(pattern=rf"^(?:(?:msg|req|acc|rec|feedback):{ID}|(?:due|task):{ID}:{ID})$")]  # 4-1절 모양


@router.get("/alerts")
def alert_list(user_id: LoggedIn, conn: Conn) -> Alerts:
    """알림함 목록(6-2절). 새 알림 점도 이것으로 센다(3-4절)."""
    return Alerts(items=alerts.alert_list(conn, user_id))


@router.post("/alerts/read", status_code=204)
def read(body: ReadIn, user_id: LoggedIn, conn: Conn) -> None:
    """알림 하나를 읽음으로 적는다(6-3절). 이미 읽었거나 지금 목록에 없는 키도 204다."""
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 새 계정의 알림을 읽음으로 적지 않게 아무것도 읽거나 쓰기 전에 거절한다
        raise api_error(409, "account_changed")
    alerts.mark_read(conn, user_id, body.key)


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
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 이 기기의 구독이 새 계정으로 옮겨지지 않게 주소를 보기 전에 거절한다
        raise api_error(409, "account_changed")
    if not push.valid_endpoint(body.endpoint):
        raise api_error(400, "bad_endpoint")
    push.save(conn, user_id, body.endpoint, body.keys.p256dh, body.keys.auth)
