"""가입 중 API(account 명세 6-4절, server.md S12). 로그인 없이 가입 중 쿠키로 부른다(4-4절).

약관 동의를 마칠 때까지 계정을 만들지 않는다(4-3절). 가입 완료 응답이 me.py의 `Me`라 auth.py에 두지 않는다
(me.py가 auth.py의 `drop_expired`를 가져다 써서 서로 불러오게 된다).
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from konnect.account import profile
from konnect.account.session import drop_cookie, login, write_cookie
from konnect.account.signup import SIGNUP, department, read_signup
from konnect.api.deps import Conn, api_error
from konnect.api.routers.auth import check_open, refuse_terminated
from konnect.api.routers.me import Me
from konnect.core import clock
from konnect.core.tables.account import users

router = APIRouter(prefix="/signup")
Signup = Annotated[dict, Depends(read_signup)]
OPTIONAL = {"student": ("opt_info",), "alumni": ("opt_career", "alumni_share")}  # 신분마다 받는 [선택](4-5절)


class State(BaseModel):
    sent_to: str
    role: Literal["student", "alumni"] | None
    department: str | None
    expires_at: datetime
    google: bool  # 구글 로그인으로 온 가입(쿠키에 sub가 있음). 화면은 Gmail이어도 아이디·인증번호 칸 없이 연다(3-2절)


class RoleIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    role: str  # 두 값이 아니면 422가 아니라 400 bad_role이다(6-4절)


class SignupIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    agreements: dict[str, bool]


def _state(data):
    """정리한 주소(email)는 주지 않는다."""
    expires_at = datetime.fromtimestamp(data["exp"], clock.KST)
    return State(
        sent_to=data["sent_to"], role=data["role"], department=department(), expires_at=expires_at, google=data.get("sub") is not None,
    )


@router.get("")
def get_signup(data: Signup) -> State:
    return _state(data)


@router.put("")
def choose_role(body: RoleIn, response: Response, data: Signup) -> State:
    if body.role not in OPTIONAL:
        raise api_error(400, "bad_role")
    data = data | {"role": body.role}
    write_cookie(response, SIGNUP, data)  # exp는 처음 값 그대로라 30분이 늘지 않는다
    return _state(data)


@router.post("", status_code=201, response_model=Me)
def finish(body: SignupIn, response: Response, data: Signup, conn: Conn):
    role, agreed = data["role"], body.agreements
    # 4xx는 쓰기 전에 낸다(get_conn은 4xx에서도 확정한다).
    # 가입 중 쿠키는 서명으로 30분 맞으므로 확인 뒤에 닫힌 가입이나 생긴 해지 기록을 여기서 다시 본다.
    check_open(data["email"])
    refuse_terminated(conn, data["email"])
    if role is None:
        raise api_error(400, "role_missing")
    if not (agreed.get("age14") and agreed.get("service")):
        raise api_error(400, "required_missing")
    if agreed.keys() - {"age14", "service", *OPTIONAL[role]}:
        raise api_error(400, "bad_consent")
    dept = department()
    if agreed.get("alumni_share") and dept is None:
        raise api_error(409, "no_department")
    now = clock.now()
    # 두 번 누르면(동시에 와도) 새로 만들지 않고 이미 있는 계정으로 로그인한다(4-3절). 동의도 처음 것만 남는다.
    sub = data.get("sub")
    uid = conn.scalar(
        insert(users).values(
            email=data["email"], google_sub=sub, role=role, department=dept, created_at=now,
            terms_version="2026-10-26", terms_agreed_at=now,
            notify_deadline=True, is_intl=False, langs={}, scholarships=[], interests=[], purposes=[], alumni_share_reask=False,
        ).on_conflict_do_nothing().returning(users.c.id)  # 이메일과 구글 번호 어느 쪽이 겹쳐도 넘어간다
    )
    if uid is None:
        # 같은 사람의 계정일 때만 로그인한다. 가입 중에 다른 구글 계정이 이 이메일을 차지했거나, 이 구글 계정이 다른 이메일로
        # 이미 가입했으면 거절한다(콜백의 account_mismatch와 같은 규칙). 줄을 쓰지 않았으므로 4xx를 내도 된다.
        row = conn.execute(select(users.c.id, users.c.google_sub).where(users.c.email == data["email"])).first()
        if row is None or row.google_sub not in (None, sub):
            # 이 쿠키로는 다시 보내도 같은 409다. 지워서 브라우저 '뒤로'로 로그인 단계에 돌아와 다시 약관까지 가도 되풀이되지 않게 한다(4-3절).
            # 오류 응답에는 response에 붙인 헤더가 실리지 않아, 지우기 전용 Response를 따로 만들어 그 헤더를 오류에 직접 싣는다.
            gone = Response()
            drop_cookie(gone, SIGNUP)
            err = api_error(409, "account_mismatch")
            err.headers = {"set-cookie": gone.headers["set-cookie"]}
            raise err
        uid = row.id
        if sub is not None and row.google_sub is None:
            conn.execute(update(users).where(users.c.id == uid, users.c.google_sub.is_(None)).values(google_sub=sub))
    else:
        for kind in OPTIONAL[role]:
            if agreed.get(kind):  # 가입 때 동의하지 않은 것은 거두기가 아니라 줄을 남기지 않는다(줄이 없으면 동의하지 않은 것)
                profile.record_consent(conn, uid, kind, True, dept)
    me = profile.read_me(conn, uid)
    login(conn, response, uid)  # 맨 끝에 부른다(S9)
    drop_cookie(response, SIGNUP)
    return me
