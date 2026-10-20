"""내 정보와 학과 목록 API(account 명세 6-5·6-11절, server.md S10). 모두 로그인이 필요하다(6-1절).

응답 모델은 gen:api가 /openapi.json으로 types.ts를 만들게 단다(base 6-3절). 입력 검사 모델(profile.py)을 다시 쓰지 않는다.
그 모델은 '올해부터 3년 뒤까지' 같은 검사가 있어 해가 바뀌면 저장된 값이 응답에서 걸린다.
"""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from konnect.account import profile
from konnect.account.codes import drop_expired_codes
from konnect.account.session import LoggedIn, drop_expired_sessions
from konnect.api.deps import Conn
from konnect.core.departments import DEPARTMENTS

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


def drop_expired(conn: Conn):
    """정해진 때 도는 작업이 없어 GET /api/me가 올 때마다 로그인 확인보다 먼저 지난 인증 기록과 세션을 지운다(4-2절, S7·S9).
    로그아웃 상태(스플래시)의 401에서도 get_conn이 4xx를 확정하므로 지운 것이 남는다."""
    drop_expired_codes(conn)
    drop_expired_sessions(conn)


@router.get("/me", response_model=Me, dependencies=[Depends(drop_expired)])
def get_me(user_id: LoggedIn, conn: Conn):
    return profile.read_me(conn, user_id)


@router.get("/departments", response_model=list[College])
def departments(user_id: LoggedIn):
    return [{"college": college, "departments": names} for college, names in DEPARTMENTS.items()]
