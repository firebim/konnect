"""내 정보 읽기와 값 검사(account 4-5·4-6·6-5·6-7·8절).

`read_me`는 `GET /api/me` 모양(S10)이고 가입(S12)·`PATCH`(S14)·온보딩(S15)·동의(S16)가 응답으로 쓴다.
`public_profile`은 다른 사람에게 보이는 값이고 community가 쓴다.
`PATCH /api/me`(S14), 온보딩(S15), programs 판정 물어보기(S27)가 `validate_patch` 하나를 같이 쓴다(DEC-512).
`validate_patch`는 DB를 읽지 않는다. '올해'는 한국 시간이다(`clock.now()`).
"""

import os
import re
import unicodedata
from pathlib import Path
from typing import Annotated, Literal, get_args

from fastapi.exceptions import RequestValidationError
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, ValidationError, model_validator
from sqlalchemy import select

from konnect.api.deps import api_error
from konnect.core import clock
from konnect.core.departments import DEPARTMENTS
from konnect.core.tables import SOCIETIES
from konnect.core.tables.account import consents as consent_log  # validate_patch의 지역 변수 consents와 겹치지 않게
from konnect.core.tables.account import users

DEPARTMENT_NAMES = {name for names in DEPARTMENTS.values() for name in names}
INTERESTS = {False: {"sch", "job", "intl", "club", "acad"}, True: {"sch", "job", "club", "acad", "kor"}}  # is_intl마다(base 7절)
OPT_INFO = ("gpa", "credits", "langs", "topik", "income", "scholarships")  # opt_info에 동의해야 받는 칸(4-5절)
LANG_INT = {"TOEIC": (10, 990), "TOEFL iBT": (0, 120), "TOEIC Speaking": (0, 200)}
IELTS = {f"{x / 2:.1f}" for x in range(8, 19)}  # "4.0"~"9.0", 0.5 간격
OPIC = {"NL", "NM", "NH", "IL", "IM1", "IM2", "IM3", "IH", "AL"}


def _check(ok, why):
    def check(v):
        if not ok(v):
            raise ValueError(why)
        return v
    return AfterValidator(check)


def _lang_ok(test, score):
    if test in LANG_INT:  # 0으로 시작하지 않는 정수 글자(프론트 validate.ts와 같다). 세 자리면 990까지 된다.
        lo, hi = LANG_INT[test]
        return bool(re.fullmatch(r"0|[1-9][0-9]{0,2}", score)) and lo <= int(score) <= hi
    return score in (IELTS if test == "IELTS" else OPIC)


# 길이(기본은 고를 수 있는 값 수)는 항목 검사 전에 봐서 넘으면 오류 하나로 멈춘다. 보지 않으면 잘못된 항목마다
# 422 오류가 하나씩 생겨 응답이 수십 MB가 된다(S14 보안 리뷰). Field를 _check 뒤에 두면 항목 검사 뒤에 본다.
def _unique(item, n=None):
    return Annotated[
        list[item], Field(max_length=n or len(get_args(item))), _check(lambda xs: len(set(xs)) == len(xs), "같은 값이 두 번 있다"),
    ]


def _at_most(n):
    """dict 크기를 항목 검사 전에 본다. Field(max_length)는 dict에서는 항목 검사 뒤에 봐서 잘못된 키마다 오류가 생긴다."""
    def check(v):
        if isinstance(v, dict) and len(v) > n:
            raise ValueError(f"{n}개까지다")
        return v
    return BeforeValidator(check)


# 앞뒤 공백을 뺀 1~n자. 이름과 경력의 '기타' 칸은 남에게 보이므로 제어·서식·줄 구분 문자(NUL, 줄바꿈, 글자 방향 바꾸기 U+202E,
# 폭 없는 공백 U+200B 등)와 정해지지 않은 글자는 받지 않는다. NUL은 PostgreSQL이 저장을 거절해 500이 된다.
BAD_CHARS = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}  # 유니코드 일반 분류
# 분류로는 걸리지 않지만 빈 이름처럼 보이는 글자: 한글 채움 문자 넷, 결합 문자 이음표, 빈 점자
BLANKS = set(map(chr, (0x3164, 0x115F, 0x1160, 0xFFA0, 0x034F, 0x2800)))


def _shown(s):
    """첫 글자가 결합 문자(분류 M)면 받지 않는다. 앞 글자에 붙거나, 그 글자 하나로는 빈 칸처럼 보인다(이체자 선택자 U+FE0F 등).
    공백·위의 글자는 이미 막으므로 첫 글자는 늘 보이는 글자다. 결합 문자를 통째로 막으면 힌디어·태국어 이름이 막힌다."""
    return unicodedata.category(s[0])[0] != "M" and not any(c in BLANKS or unicodedata.category(c) in BAD_CHARS for c in s)


def _text(n):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=n), _check(_shown, "쓸 수 없는 글자가 있다"),
    ]


def _blank(n):
    """앞뒤 공백을 뺀 0~n자. 빈 글은 None으로 저장한다(한 줄 소개·희망 진로, v2-1106 3-1절). 남에게 보이므로 글자는 _text와 같다."""
    return Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=n), _check(lambda s: not s or _shown(s), "쓸 수 없는 글자가 있다"),
        AfterValidator(lambda s: s or None),
    ] | None


Name = _text(20)
Society = Literal[(*SOCIETIES, "무소속")]  # users.society가 받는 여섯 값(v2-1106 2절)
Year = Annotated[int, _check(lambda y: 1990 <= y <= clock.now().year, "1990년부터 올해까지다")]
Term = Annotated[int, _check(lambda m: m in (2, 8), "2월 또는 8월이다")]  # Literal[2, 8]은 strict여도 2.0을 받는다


class _Strict(BaseModel):
    # 자료형을 바꿔 주지 않는다("3"→3, 1→true 안 함). grad_plan 안의 모르는 칸은 422다
    # (바깥의 모르는 칸은 validate_patch가 먼저 403 not_allowed로 막는다).
    model_config = ConfigDict(strict=True, extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _known_keys(cls, data):
        """모르는 칸이 있으면 오류 하나로 멈춘다. extra="forbid"만 두면 모르는 키마다 422 오류가 생긴다(S14 보안 리뷰)."""
        if isinstance(data, dict) and not data.keys() <= cls.model_fields.keys():
            raise ValueError("모르는 칸이 있다")
        return data


class _Card(_Strict):
    """프로필 카드 칸(v2-1106 3-1절). 두 신분 모두 같다. 학회는 빈 값으로 바꾸지 못하고(null이면 422), 온보딩에서는 필수다."""

    society: Society = None
    intro: _blank(40) = None
    wish: _blank(30) = None  # 졸업생도 저장한다(카드에는 재학생만 보인다)


class GradPlan(_Strict):
    year: Annotated[int, _check(lambda y: 0 <= y - clock.now().year <= 3, "올해부터 3년 뒤까지다")]
    term: Term


class StudentPatch(_Card):
    # 기본값 None은 '보내지 않음'이다. 보낸 칸만 model_fields_set에 남고, 필수 칸에 null을 보내면 422다.
    name: Name = None
    department: Annotated[str, _check(DEPARTMENT_NAMES.__contains__, "학과 목록에 없다")] = None  # 비울 수 없다(3-8절)
    is_intl: bool = None
    academic_status: Literal["재학", "휴학", "졸업예정"] = None
    grad_plan: GradPlan | None = None
    semesters_done: Annotated[int, Field(ge=0, le=8)] = None
    adm_year: Year = None
    gpa: Annotated[
        float, Field(ge=0, le=4.5, allow_inf_nan=False), _check(lambda x: round(x, 2) == x, "소수 둘째 자리까지다"),
    ] | None = None
    credits: Annotated[int, Field(ge=0, le=30)] | None = None
    langs: Annotated[
        dict[Literal["TOEIC", "TOEFL iBT", "IELTS", "TOEIC Speaking", "OPIc"], str],
        _check(lambda v: all(_lang_ok(t, s) for t, s in v.items()), "어학 점수가 범위 밖이다"), _at_most(5),
    ] = None
    topik: Annotated[int, Field(ge=0, le=6)] | None = None  # 0은 '아직 없어요'
    income: Annotated[int, Field(ge=1, le=10)] | None = None
    scholarships: _unique(Literal["국가장학금", "교내 성적장학금", "교내 근로장학금", "외부 장학금"]) = None
    interests: _unique(Literal["sch", "job", "intl", "club", "acad", "kor"]) = None
    purposes: _unique(Literal["진로 탐색", "프로젝트 경험", "취업 준비", "해외 경험", "장학·생활비", "전공 심화"]) = None
    notify_deadline: bool = None

    @model_validator(mode="after")
    def _with_saved(self, info):
        """보낸 칸과 저장된 칸(info.context, GET /api/me의 student)을 합친 값으로 본다."""
        saved, sent = info.context, self.model_fields_set
        status = self.academic_status if "academic_status" in sent else saved["academic_status"]
        plan = self.grad_plan if "grad_plan" in sent else saved["grad_plan"]
        if status == "졸업예정" and plan is None:
            raise ValueError("졸업예정이면 졸업 예정 시점이 있어야 한다")
        intl = self.is_intl if "is_intl" in sent else saved["is_intl"]
        if "interests" in sent and not set(self.interests) <= INTERESTS[intl]:
            raise ValueError("신분에 없는 관심 분야다")
        return self


Etc = _text(30)


class CareerPart(_Strict):
    # 경력 값(4-6절). 이전 경력(prev)과 지금 경력이 같이 쓴다. 칸은 모두 보내야 한다(빈 값은 null, 직무는 []).
    industry: Literal[
        "IT·플랫폼", "IT 서비스·SI·컨설팅", "금융", "경영·전략 컨설팅", "제조·전자·자동차", "유통·소비재·커머스",
        "미디어·콘텐츠·엔터", "공공기관·공기업", "스타트업", "교육·연구", "기타",
    ] | None
    industry_etc: Etc | None
    jobs: _unique(Literal[
        "기획", "데이터", "개발", "IT 컨설팅·시스템", "디자인", "마케팅", "영업·사업개발", "경영지원", "금융 전문직",
        "SCM·구매·물류", "기타",
    ], 2)
    job_etc: Etc | None

    @model_validator(mode="after")
    def _etc(self):
        """'기타'를 골랐을 때만 _etc가 있다."""
        if (self.industry == "기타") != (self.industry_etc is not None) or ("기타" in self.jobs) != (self.job_etc is not None):
            raise ValueError("'기타'를 고른 칸에만 적은 글이 있다")
        return self


class Career(CareerPart):
    status: Literal["재직 중", "창업 또는 프리랜서", "취업 준비 중", "대학원 진학", "기타"] | None
    years: Literal["1~3년 차", "4~7년 차", "8년 차 이상"] | None
    prev: CareerPart | None

    @model_validator(mode="after")
    def _working(self):
        """업종·직무·연차는 '재직 중'·'창업 또는 프리랜서'일 때만 있다."""
        if self.status not in ("재직 중", "창업 또는 프리랜서") and (self.industry or self.jobs or self.years):
            raise ValueError("일하지 않으면 업종·직무·연차가 없다")
        return self


class AlumniPatch(_Card):
    name: Name = None
    adm_year: Annotated[int, _check(lambda y: 1980 <= y < clock.now().year, "1980년부터 작년까지다")] = None
    grad_year: Annotated[int, _check(lambda y: 1980 < y <= clock.now().year, "1981년부터 올해까지다")] = None
    grad_term: Term = None
    career: Career | None = None

    @model_validator(mode="after")
    def _with_saved(self, info):
        """졸업 연도는 입학년도 다음 해부터다. 보낸 칸과 저장된 칸(GET /api/me의 alumni)을 합친 값으로 본다."""
        saved, sent = info.context, self.model_fields_set
        adm = self.adm_year if "adm_year" in sent else saved["adm_year"]
        grad = self.grad_year if "grad_year" in sent else saved["grad_year"]
        if adm is not None and grad is not None and grad <= adm:  # 온보딩 전에는 저장된 값이 null이다
            raise ValueError("졸업 연도는 입학년도 다음 해부터다")
        return self


def validate_patch(me, sent):
    """보낸 칸(sent)을 검사해 저장할 칸만 dict로 돌려준다. me는 저장된 내 정보(GET /api/me 모양, 6-5절)다.

    오류는 이 순서다: 신분에 없는 칸 403 `not_allowed` → 범위 밖·필수를 비움 422(FastAPI 기본 모양)
    → 동의하지 않은 [선택] 칸에 값 403 `consent_required`. 빈 값(null, [], {})은 동의 없이 받는다(6-6절).
    정리로 바뀐 칸도 돌려준다: 졸업예정이 아니면 `grad_plan`을 비우고, 신분만 바꾸면 새 신분에 없는 관심 분야를 지운다(4-6절, 3-10절).
    빈 경력은 null로 돌려준다(6-5절 '비었으면 null'): 칸이 모두 빈 이전 경력은 null로, 지금 상태도 이전 경력도 없으면 경력을 null로.
    """
    student = me["role"] == "student"
    model, saved = (StudentPatch, me["student"]) if student else (AlumniPatch, me["alumni"])
    for field in sent:
        if field not in model.model_fields:
            raise api_error(403, "not_allowed", field=field[:40])  # 보낸 키라 길 수 있다(422 loc과 같이 자른다, S37)
    try:
        out = model.model_validate(sent, context=saved).model_dump(exclude_unset=True)
    except ValidationError as e:
        raise RequestValidationError([{**err, "loc": ("body", *err["loc"])} for err in e.errors(include_url=False)]) from None
    consents = me["consents"]
    if not student:
        career = out.get("career")
        if career and career["prev"] and not any(career["prev"].values()):
            career["prev"] = None
        if career and career["status"] is None and career["prev"] is None:
            out["career"] = career = None
        if career and not consents["opt_career"]:
            raise api_error(403, "consent_required", consent="opt_career")
        if career and (career["years"] or career["prev"]) and not consents["alumni_share"]:
            raise api_error(403, "consent_required", consent="alumni_share")
        return out
    if not consents["opt_info"] and any(out[f] not in (None, [], {}) for f in OPT_INFO if f in out):
        raise api_error(403, "consent_required", consent="opt_info")
    if {"academic_status", "grad_plan"} & out.keys() and out.get("academic_status", saved["academic_status"]) != "졸업예정":
        out["grad_plan"] = None
    if "is_intl" in out and "interests" not in out:
        out["interests"] = [k for k in saved["interests"] if k in INTERESTS[out["is_intl"]]]
    return out


def grade(semesters_done):
    """학년 = min(4, 이수 학기 ÷ 2의 몫 + 1)(4-6절). 온보딩 전이라 이수 학기가 없으면 None."""
    return None if semesters_done is None else min(4, semesters_done // 2 + 1)


def _agreed(conn, user_ids, kinds):
    """{(사람 번호, kind): 지금 동의}. kind마다 마지막 줄(id 순)이고, 줄이 없으면 동의하지 않은 것이다(4-5절).
    사람·kind마다 인덱스(user_id, kind, id)를 거꾸로 한 줄만 읽는다. DISTINCT ON은 PostgreSQL 17에서 그 사람의 줄을 전부 읽어
    줄을 부풀린 사람이 실린 public_profile이 느려진다(S16 재리뷰, S33)."""
    c = consent_log.c

    def last(kind):
        latest = select(c.agreed).where(c.user_id == users.c.id, c.kind == kind).order_by(c.id.desc()).limit(1)
        return latest.scalar_subquery().label(kind)

    rows = conn.execute(select(users.c.id, *map(last, kinds)).where(users.c.id.in_(user_ids)))
    return {(r.id, kind): bool(r._mapping[kind]) for r in rows for kind in kinds}


def record_consent(conn, user_id, kind, agreed, department):
    """[선택] 동의·거두기를 consents에 한 줄 쌓는다(4-5절). 가입(S12)·동의 API(S16)·운영 명령(S32)이 같이 쓴다.
    department는 그 사람의 학과이고 동문 정보 줄에만 받는 학과 이름으로 적는다."""
    conn.execute(consent_log.insert().values(
        user_id=user_id, kind=kind, agreed=agreed, department=department if kind == "alumni_share" else None, at=clock.now(),
    ))


def read_me(conn, user_id):
    """GET /api/me 모양(6-5절). 동의하지 않은 칸은 DB에 값이 있어도 비운다(동의를 거두면 지우는 S16이 틀려도 새지 않게)."""
    r = conn.execute(select(users).where(users.c.id == user_id)).first()
    if r is None:  # 로그인을 확인한 뒤 같은 사람의 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    student = r.role == "student"
    kinds = ("opt_info",) if student else ("opt_career", "alumni_share")
    agreed = _agreed(conn, [user_id], kinds)
    ok = {kind: agreed.get((user_id, kind), False) for kind in kinds}  # 그 사이 탈퇴가 확정되면 줄이 없다
    on = clock.since(clock.NOV6)
    me = {
        "id": r.id, "role": r.role, "name": r.name, "department": r.department,
        "photo_url": photo_url(r.id, r.photo_path) if on else None,
        "onboarded": r.onboarded_at is not None, "consents": ok,
        "notify_deadline": r.notify_deadline if student else None, "alumni_share_reask": r.alumni_share_reask,
        "features": {"photo": on, "delete_reviews": on}, "society": r.society, "intro": r.intro, "wish": r.wish,
        "student": None, "alumni": None,
    }
    if not student:
        me["alumni"] = {"adm_year": r.adm_year, "grad_year": r.alum_grad_year, "grad_term": r.alum_grad_term, "career": _career(r.career, ok)}
        return me
    me["student"] = {
        "is_intl": r.is_intl, "academic_status": r.academic_status,
        "grad_plan": None if r.grad_plan_year is None else {"year": r.grad_plan_year, "term": r.grad_plan_term},
        "semesters_done": r.semesters_done, "grade": grade(r.semesters_done), "adm_year": r.adm_year,
        "gpa": None if r.gpa is None else float(r.gpa), "credits": r.credits, "langs": r.langs, "topik": r.topik,
        "income": r.income, "scholarships": r.scholarships, "interests": r.interests, "purposes": r.purposes,
    }
    if not ok["opt_info"]:
        me["student"] |= dict.fromkeys(OPT_INFO) | {"langs": {}, "scholarships": []}
    return me


def _career(career, ok):
    """동의한 칸만 남긴 경력. 연차·이전 경력은 alumni_share에도 동의해야 있고, 남은 것이 없으면 None이다(4-5절, 6-5절)."""
    if not career or not ok["opt_career"]:
        return None
    if not ok["alumni_share"]:
        career = career | {"years": None, "prev": None}
    return career if career["status"] or career["prev"] else None


def public_profile(conn, user_ids):
    """다른 사람에게 보이는 값만 준다(8절). {사람 번호: 값}이고 없는 사람(탈퇴)은 빠진다.
    성적·소득분위·장학금·관심 정보는 읽지도 않는다. 사진(S36)과 경력 한 줄은 2026-11-06부터다.
    학회·한 줄 소개·희망 진로는 프로필 카드에 보인다(v2-1106 3-1절, 6절)."""
    c = users.c
    rows = conn.execute(
        select(c.id, c.name, c.role, c.department, c.adm_year, c.career, c.photo_path, c.society, c.intro, c.wish)
        .where(c.id.in_(user_ids))
    )
    on = clock.since(clock.NOV6)
    agreed = _agreed(conn, user_ids, ["opt_career"]) if on else {}
    return {
        r.id: {
            "id": r.id, "name": r.name, "role": r.role, "department": r.department, "adm_year": r.adm_year,
            "photo_url": photo_url(r.id, r.photo_path) if on else None,
            "career_line": _career_line(r.career) if agreed.get((r.id, "opt_career")) else None,
            "society": r.society, "intro": r.intro, "wish": r.wish,
        }
        for r in rows
    }


def _career_line(career):
    """'지금 상태 · 업종 · 직무'. 직무가 둘이면 '·'로 잇고 '기타'는 적은 글이다. 연차·이전 경력은 넣지 않는다(DIFF-121).
    시안 careerSummary(konnect_ui.html:2147)에서 연차를 뺐다."""
    if not career or not career["status"]:
        return None
    industry = career["industry_etc"] if career["industry"] == "기타" else career["industry"]
    jobs = "·".join(career["job_etc"] if j == "기타" else j for j in career["jobs"])
    return " · ".join(filter(None, (career["status"], industry, jobs)))


def photo_url(user_id, photo_path):
    """사진 주소(6-10절). 앞부분 없이 준다. photo_path는 '{사람 번호}.{짐작할 수 없는 값}.{jpg|png}'이고 가운데 값이 v다.
    사진 GET은 v가 맞을 때만 그림을 줘서, 사람 번호를 차례로 넣어서는 받지 못한다(S36 보안 리뷰)."""
    return f"/api/users/{user_id}/photo?v={photo_path.split('.')[1]}" if photo_path else None


def photo_dir():
    """사진 폴더. PHOTO_DIR은 웹 폴더 밖이다(base 4절).
    비었거나 상대 경로면 서버를 켠 폴더(웹 폴더 안일 수 있다)에 쓰고, 없는 폴더면 지우기가 조용히 지나가므로 멈춘다."""
    folder = Path(os.environ.get("PHOTO_DIR", ""))
    if not folder.is_absolute() or not folder.is_dir():
        raise RuntimeError("PHOTO_DIR이 비었거나, 절대 경로가 아니거나, 없는 폴더다. .env.example의 PHOTO_DIR 줄을 본다.")
    return folder
