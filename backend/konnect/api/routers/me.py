"""내 정보와 학과 목록 API(account 명세 6-5·6-7·6-11절, server.md S10·S14). 모두 로그인이 필요하다(6-1절).

응답 모델은 gen:api가 /openapi.json으로 types.ts를 만들게 단다(base 6-3절). 입력 검사 모델(profile.py)을 다시 쓰지 않는다.
그 모델은 '올해부터 3년 뒤까지' 같은 검사가 있어 해가 바뀌면 저장된 값이 응답에서 걸린다.
"""

from typing import Literal

from fastapi import APIRouter, Body, Depends, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from konnect.account import profile
from konnect.account.delete import delete_user
from konnect.account.session import LoggedIn, logged_out
from konnect.api.deps import Conn, api_error
from konnect.api.routers.auth import drop_expired
from konnect.core import clock
from konnect.core.departments import DEPARTMENTS
from konnect.core.tables.account import users

router = APIRouter()


class MeGradPlan(BaseModel):
    year: int
    term: int


class MeStudent(BaseModel):
    is_intl: bool
    academic_status: str | None
    grad_plan: MeGradPlan | None
    semesters_done: int | None
    grade: int | None  # 온보딩 전(이수 학기 없음)은 None
    adm_year: int | None
    gpa: float | None
    credits: int | None
    langs: dict[str, str]
    topik: int | None
    income: int | None
    scholarships: list[str]
    interests: list[str]
    purposes: list[str]


class MeCareerPart(BaseModel):
    industry: str | None
    industry_etc: str | None
    jobs: list[str]
    job_etc: str | None


class MeCareer(MeCareerPart):
    status: str | None
    years: str | None
    prev: MeCareerPart | None


class MeAlumni(BaseModel):
    adm_year: int | None
    grad_year: int | None
    grad_term: int | None
    career: MeCareer | None


class Features(BaseModel):
    photo: bool
    delete_reviews: bool


class Me(BaseModel):
    """GET /api/me(6-5절). 가입(S12)·PATCH(S14)·온보딩(S15)·동의(S16)도 이 모양으로 돌려준다."""

    id: int
    role: Literal["student", "alumni"]
    name: str | None
    department: str | None
    photo_url: str | None
    onboarded: bool
    consents: dict[str, bool]
    notify_deadline: bool | None
    alumni_share_reask: bool
    features: Features
    student: MeStudent | None
    alumni: MeAlumni | None


class College(BaseModel):
    college: str
    departments: list[str]


# 정해진 때 도는 작업이 없어 GET /api/me가 올 때마다 로그인 확인보다 먼저 지난 인증 기록과 세션을 지운다(4-2절).
# /api/auth/*와 같은 함수이고 요청 거래와 따로 확정하므로 로그아웃 상태(스플래시)의 401에서도 남는다(S11).
@router.get("/me", response_model=Me, dependencies=[Depends(drop_expired)])
def get_me(user_id: LoggedIn, conn: Conn):
    return profile.read_me(conn, user_id)


# PATCH 칸과 이름이 다른 users 칸. grad_plan은 grad_plan_year·grad_plan_term 둘로 나눈다.
COLUMNS = {"grad_year": "alum_grad_year", "grad_term": "alum_grad_term"}


@router.patch("/me", response_model=Me)
def patch_me(user_id: LoggedIn, conn: Conn, body: dict = Body()):
    """보낸 칸만 검사해 저장한다(6-7절). 본문을 dict로 받아야 5·null·"abc"가 validate_patch 전에 422가 된다(S13)."""
    # 동의 거두기(S16)와 겹쳐 동의 없는 값이 다시 저장되지 않게 먼저 잠근다. 그 뒤 read_me의 문장은 확정된 동의를 본다.
    conn.execute(select(users.c.id).where(users.c.id == user_id).with_for_update())
    out = profile.validate_patch(profile.read_me(conn, user_id), body)  # 403은 확정되므로 쓰기 전에 검사한다
    values = {COLUMNS.get(k, k): v for k, v in out.items() if k != "grad_plan"}
    if "grad_plan" in out:
        plan = out["grad_plan"] or {}
        values |= {"grad_plan_year": plan.get("year"), "grad_plan_term": plan.get("term")}
    if values:
        conn.execute(users.update().where(users.c.id == user_id).values(values))
    return profile.read_me(conn, user_id)


@router.get("/departments", response_model=list[College])
def departments(user_id: LoggedIn):
    return [{"college": college, "departments": names} for college, names in DEPARTMENTS.items()]


class WithdrawIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    delete_reviews: bool


@router.post("/me/withdraw", status_code=204)
def withdraw(body: WithdrawIn, user_id: LoggedIn, conn: Conn) -> Response:
    """탈퇴(6-9절, 4-8절). '내 리뷰도 모두 지우기'는 2026-11-06부터다(6-10절과 같다)."""
    if body.delete_reviews and not clock.since(clock.NOV6):
        raise api_error(403, "not_yet")
    delete_user(conn, user_id, reason="탈퇴", delete_reviews=body.delete_reviews)
    return logged_out()


@router.post("/me/restart", status_code=204)
def restart(user_id: LoggedIn, conn: Conn) -> Response:
    """온보딩을 마치기 전 '처음부터'(6-9절). 잠근 뒤 보므로 다른 창에서 막 마친 온보딩의 계정을 지우지 않는다."""
    if conn.scalar(select(users.c.onboarded_at).where(users.c.id == user_id).with_for_update()):
        raise api_error(409, "already_onboarded")
    delete_user(conn, user_id, reason="처음부터", delete_reviews=False)
    return logged_out()
