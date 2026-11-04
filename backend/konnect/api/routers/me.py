"""내 정보, 학과 목록과 프로필 사진 API(account 명세 6-5~6-8·6-10·6-11절, server.md S10·S14·S15·S16·S36), 피드백·문의(v2-1106 4절, S67).
모두 로그인이 필요하다(6-1절).

응답 모델은 gen:api가 /openapi.json으로 types.ts를 만들게 단다(base 6-3절). 입력 검사 모델(profile.py)을 다시 쓰지 않는다.
그 모델은 '올해부터 3년 뒤까지' 같은 검사가 있어 해가 바뀌면 저장된 값이 응답에서 걸린다.
"""

import hmac
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Path, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from konnect.account import feedback, ops, profile
from konnect.account.delete import alert_destruction, delete_user, request_destruction
from konnect.account.session import LoggedIn, logged_out
from konnect.api.deps import Conn, api_error
from konnect.api.routers.auth import drop_expired
from konnect.community import referral
from konnect.community.forget import unlink_proofs
from konnect.core import clock
from konnect.core.departments import DEPARTMENTS
from konnect.core.tables.account import users

router = APIRouter()


class MeGradPlan(BaseModel):
    year: int
    term: Literal[2, 8]


class MeStudent(BaseModel):
    is_intl: bool
    academic_status: Literal["재학", "휴학", "졸업예정"] | None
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
    status: Literal["재직 중", "창업 또는 프리랜서", "취업 준비 중", "대학원 진학", "기타"] | None
    years: str | None
    prev: MeCareerPart | None


class MeAlumni(BaseModel):
    adm_year: int | None
    grad_year: int | None
    grad_term: Literal[2, 8] | None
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
    # 프로필 카드 칸(v2-1106 3-1절). 온보딩을 마쳤는데 학회가 빈 값이면 화면이 학회 다시 묻는 창을 띄운다
    society: profile.Society | None
    intro: str | None
    wish: str | None
    student: MeStudent | None
    alumni: MeAlumni | None


class College(BaseModel):
    college: str
    departments: list[str]


# 정해진 때 도는 작업이 없어 GET /api/me가 올 때마다 로그인 확인보다 먼저 지난 인증 기록과 세션을 지운다(4-2절).
# /api/auth/*와 같은 함수이고 요청 거래와 따로 확정하므로 로그아웃 상태(스플래시)의 401에서도 남는다(S11).
# 운영 일 줄(5-1절, S30)도 같은 때 처리한다.
@router.get("/me", response_model=Me, dependencies=[Depends(drop_expired), Depends(ops.run_queue)])
def get_me(user_id: LoggedIn, conn: Conn):
    return profile.read_me(conn, user_id)


# PATCH 칸과 이름이 다른 users 칸. grad_plan은 grad_plan_year·grad_plan_term 둘로 나눈다.
COLUMNS = {"grad_year": "alum_grad_year", "grad_term": "alum_grad_term"}


def _save(conn, user_id, out, **more):
    """validate_patch가 돌려준 칸을 users 칸으로 바꿔 저장한다. more는 그대로 users 칸이다."""
    values = {COLUMNS.get(k, k): v for k, v in out.items() if k != "grad_plan"} | more
    if "grad_plan" in out:
        plan = out["grad_plan"] or {}
        values |= {"grad_plan_year": plan.get("year"), "grad_plan_term": plan.get("term")}
    if values:
        conn.execute(users.update().where(users.c.id == user_id).values(values))


class _MeId(BaseModel):
    """PATCH·온보딩·판정 본문의 me_id만 본다(account 6-6절, 6-7절, programs 6-6절). 나머지 칸은 validate_patch가 본다."""

    model_config = ConfigDict(strict=True)  # true·"1"을 1로 바꿔 주지 않는다
    me_id: int


def check_me_id(body: dict, user_id: int) -> None:
    """본문의 me_id가 세션의 사용자와 같은지 본다. 같으면 body에서 me_id를 지운다(호출한 쪽이 이 본문을 그대로 쓴다)."""
    try:
        me_id = _MeId.model_validate(body).me_id
    except ValidationError as e:  # input은 앱 전체 422 처리기가 뺀다(S37)
        raise RequestValidationError([{**err, "loc": ("body", *err["loc"])} for err in e.errors(include_url=False)]) from None
    if me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 잠그기도, 칸을 검사하기도 전에 거절한다
        raise api_error(409, "account_changed")
    del body["me_id"]  # users 칸이 아니라 validate_patch에서 403 not_allowed가 된다


@router.patch("/me", response_model=Me)
def patch_me(user_id: LoggedIn, conn: Conn, body: dict = Body()):
    """보낸 칸만 검사해 저장한다(6-7절). 본문을 dict로 받아야 5·null·"abc"가 validate_patch 전에 422가 된다(S13)."""
    check_me_id(body, user_id)
    # 동의 거두기(S16)와 겹쳐 동의 없는 값이 다시 저장되지 않게 먼저 잠근다. 그 뒤 read_me의 문장은 확정된 동의를 본다.
    conn.execute(select(users.c.id).where(users.c.id == user_id).with_for_update())
    _save(conn, user_id, profile.validate_patch(profile.read_me(conn, user_id), body))  # 403은 확정되므로 쓰기 전에 검사한다
    return profile.read_me(conn, user_id)


class _StudentStart(BaseModel):
    """온보딩 필수 칸(6-6절, 학회는 v2-1106 3-1절)이 있는지와 semester_now만 본다. 나머지 값 검사는 validate_patch가 한다."""

    model_config = ConfigDict(strict=True)  # true·"3"을 3으로 바꿔 주지 않는다
    name: Any
    academic_status: Any
    semester_now: Annotated[int, Field(ge=1, le=8)]
    adm_year: Any
    society: Any


class _AlumniStart(BaseModel):
    name: Any
    adm_year: Any
    grad_year: Any
    society: Any
    # true·"5"·bigint 밖은 422. 밖의 값은 DB에 넘기면 500이 난다.
    referrer_id: Annotated[int, Field(strict=True, ge=-(2**63), le=2**63 - 1)] | None = None


@router.post("/me/onboarding", response_model=Me)
def onboarding(user_id: LoggedIn, conn: Conn, body: dict = Body()):
    """온보딩을 마친다(6-6절). 필수 칸 말고는 PATCH와 같은 칸·검사다(validate_patch)."""
    check_me_id(body, user_id)  # already_onboarded보다 먼저다. 옛 탭이 그것을 받으면 첫 탭으로 가 버려 계정이 바뀐 줄 모른다
    # 두 번 눌러 겹쳐 와도 뒤의 요청이 앞의 온보딩을 보고 409가 되게, 동의 거두기(S16)와도 겹치지 않게 먼저 잠근다.
    conn.execute(select(users.c.id).where(users.c.id == user_id).with_for_update())
    me = profile.read_me(conn, user_id)
    if me["onboarded"]:
        raise api_error(409, "already_onboarded")
    student = me["role"] == "student"
    try:
        (_StudentStart if student else _AlumniStart).model_validate(body)
    except ValidationError as e:  # input은 앱 전체 422 처리기가 뺀다(S37)
        raise RequestValidationError([{**err, "loc": ("body", *err["loc"])} for err in e.errors(include_url=False)]) from None
    sent = dict(body)
    referrer = None if student else sent.pop("referrer_id", None)
    if student:
        sent["semesters_done"] = sent.pop("semester_now") - 1  # 몇 학기 차 → 이수 학기(PLAN-528)
    else:
        sent.setdefault("grad_term", 2)  # 졸업 달은 묻지 않고 2월로 둔다(3-6절)
    out = profile.validate_patch(me, sent)
    if referrer is not None:  # 4xx도 확정되므로 값 검사 뒤, users를 쓰기 전에 저장한다
        # 400과 200의 차이로 그 번호가 온보딩한 졸업생인지 드러나지만 따로 막지 않는다(S52, 개발자 확인). 200이면 이 계정은
        # 온보딩이 끝나 409가 되므로 한 계정이 알아내는 '있음'은 하나이고, 드러나는 것도 이름·학과 없는 그 한 비트다.
        try:
            referral.save_referral(conn, user_id, referrer)
        except referral.BadReferrer:
            raise api_error(400, "bad_referrer") from None
    _save(conn, user_id, out, onboarded_at=clock.now())
    return profile.read_me(conn, user_id)


@router.get("/departments", response_model=list[College])
def departments(user_id: LoggedIn):
    return [{"college": college, "departments": names} for college, names in DEPARTMENTS.items()]


class ConsentIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")  # "true"·1은 참거짓이 아니다(가입과 같다)
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-8절)
    agreed: bool


@router.put("/me/consents/{kind}", response_model=Me)
def put_consent(kind: str, body: ConsentIn, user_id: LoggedIn, conn: Conn, background: BackgroundTasks):
    """[선택] 동의하기·거두기(6-8절). 바뀔 때만 한 줄 쌓고, 거두면 그 동의로 받은 값을 바로 지운다(4-5절).
    alumni_share를 거두면 정보를 준 학과를 파기 요청 목록에 올리고 응답 뒤(확정한 뒤) 알린다(5-3절, S33)."""
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 아무것도 읽거나 바꾸기 전에 거절한다
        raise api_error(409, "account_changed")
    # 같이 온 PATCH(S14)가 지운 값을 다시 쓰지 않게 먼저 잠근다. 오류는 쓰기 전에 낸다(get_conn은 4xx에서도 확정한다).
    career = conn.scalar(select(users.c.career).where(users.c.id == user_id).with_for_update())
    me = profile.read_me(conn, user_id)
    if kind not in me["consents"]:  # 신분마다 받는 동의만 있다
        raise api_error(404, "bad_kind")
    if kind == "alumni_share" and body.agreed and me["department"] is None:
        raise api_error(409, "no_department")
    # 같은 답은 줄을 쌓지 않는다. 되풀이해 줄을 늘리지 못하고, 동의한 적 없이 거두는 것은 거두기가 아니다(가입 S12와 같다).
    # 값 지우기와 다시 묻기 끄기는 같은 답이어도 한다.
    if me["consents"][kind] != body.agreed:
        profile.record_consent(conn, user_id, kind, body.agreed, me["department"])
        if kind == "alumni_share" and not body.agreed:
            background.add_task(alert_destruction, request_destruction(conn, user_id))
    values = {"alumni_share_reask": False} if kind == "alumni_share" else {}  # 답이 어느 쪽이든 다시 묻지 않는다
    if not body.agreed and kind == "opt_info":
        values |= dict.fromkeys(profile.OPT_INFO) | {"langs": {}, "scholarships": []}
    elif not body.agreed and kind == "opt_career":
        values["career"] = None
    elif not body.agreed and kind == "alumni_share" and career:
        # 연차·이전 경력을 지운다. 지금 상태가 없으면 남는 것이 없어 null이다(6-5절)
        values["career"] = (career | {"years": None, "prev": None}) if career["status"] else None
    if values:
        conn.execute(users.update().where(users.c.id == user_id).values(values))
    return profile.read_me(conn, user_id)


class MeIdIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-9절)


class WithdrawIn(MeIdIn):
    delete_reviews: bool


@router.post("/me/withdraw", status_code=204)
def withdraw(body: WithdrawIn, user_id: LoggedIn, conn: Conn, background: BackgroundTasks) -> Response:
    """탈퇴(6-9절, 4-8절). '내 리뷰도 모두 지우기'는 2026-11-06부터다(6-10절과 같다).
    파기 요청 알림은 응답 뒤에 보낸다. 요청 거래는 응답 전에 확정되므로(Conn) 되돌려진 줄을 알리지 않는다."""
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 새 계정을 지우지 않게 아무것도 하기 전에 거절한다
        raise api_error(409, "account_changed")
    if body.delete_reviews and not clock.since(clock.NOV6):
        raise api_error(403, "not_yet")
    _after(background, delete_user(conn, user_id, reason="탈퇴", delete_reviews=body.delete_reviews))
    return logged_out()


@router.post("/me/restart", status_code=204)
def restart(body: MeIdIn, user_id: LoggedIn, conn: Conn, background: BackgroundTasks) -> Response:
    """온보딩을 마치기 전 '처음부터'(6-9절). 잠근 뒤 보므로 다른 창에서 막 마친 온보딩의 계정을 지우지 않는다."""
    if body.me_id != user_id:  # 계정 확인이 already_onboarded보다 먼저다. 옛 탭이 다른 계정의 마침을 '내 온보딩 마침'으로 읽지 않게 한다
        raise api_error(409, "account_changed")
    if conn.scalar(select(users.c.onboarded_at).where(users.c.id == user_id).with_for_update()):
        raise api_error(409, "already_onboarded")
    _after(background, delete_user(conn, user_id, reason="처음부터", delete_reviews=False))
    return logged_out()


def _after(background, deleted):
    """delete_user가 돌려준 것을 응답 뒤(확정 뒤)에 처리한다. 사진 지우기는 예외를 내지 않아 먼저 둔다."""
    requested, proofs = deleted
    background.add_task(unlink_proofs, proofs)
    background.add_task(alert_destruction, requested)


# 프로필 사진(6-10절, 2026-11-06부터). 형식마다 파일 앞 바이트와 응답 형식이다.
IMAGES = {"jpg": (b"\xff\xd8\xff", "image/jpeg"), "png": (b"\x89PNG\r\n\x1a\n", "image/png")}
IMAGE_LIMIT = 5 * 1024 * 1024
IMAGE_CONTENT = {media: {"schema": {"type": "string", "format": "binary"}} for _, media in IMAGES.values()}


def _photo_open():
    if not clock.since(clock.NOV6):
        raise api_error(403, "not_yet")


async def read_body(request: Request, conn, limit):
    """본문을 그대로 받는다. `limit` 바이트를 넘으면 413이다(Content-Length가 없는 chunked도 읽은 바이트로 센다).
    image_body와 대화 사진(v2-1106 11-2절)이 쓴다.
    본문을 받기 전에 그때까지의 거래를 확정한다. 잠금(FOR UPDATE)과 그 잠금에 기대는 검사는 본문을 받은 뒤 경로 안에서 한다."""
    # 본문을 받는 동안 DB 연결을 붙잡지 않게, 로그인 확인이 연 거래를 확정해 연결을 묶음에 돌려준다. 느린 업로드 몇 개로
    # 연결 묶음(15개)이 바닥나면 모든 API가 멈춘다(S36 리뷰). 경로는 다음 문장에서 새 거래를 연다.
    await run_in_threadpool(conn.commit)
    length = request.headers.get("content-length", "")
    if length.isdecimal() and int(length) > limit:
        raise api_error(413, "too_large")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise api_error(413, "too_large")
    return body


async def image_body(request: Request, conn: Conn):
    """그림 본문과 확장자. multipart 없이 본문을 그대로 받는다(6-10절). 참여 인증 사진(S54)도 쓴다.
    11/6 전이면 403, 5MB를 넘으면 413, 앞 바이트가 JPEG·PNG가 아니면 400.
    EXIF는 빼지 않는다. 화면이 다시 그려 빼고(시안과-다른-것 79번), 원본이 남는 것은 본인이 API를 바로 부를 때뿐이다(S36 사용자 정함).

    경로 인자에서 로그인(LoggedIn) 뒤에 둔다. 로그인 없는 요청은 본문을 읽기 전에 401이다.
    """
    _photo_open()
    body = await read_body(request, conn, IMAGE_LIMIT)
    ext = next((ext for ext, (magic, _) in IMAGES.items() if body.startswith(magic)), None)
    if ext is None:
        raise api_error(400, "bad_image")
    return body, ext


def _same_account(user_id: LoggedIn, me_id: int) -> int:
    """쿼리의 me_id(화면이 아는 내 계정 번호)가 세션의 사용자와 같은지 본다(6-10절). 본문이 그림이라 me_id를 본문에 못 싣는다.
    다르면 다른 탭에서 계정이 바뀐 것이라 아무것도 하기 전에 거절한다. 빠졌거나 정수가 아니면 FastAPI가 422다."""
    if me_id != user_id:
        raise api_error(409, "account_changed")
    return user_id


SameAccount = Annotated[int, Depends(_same_account)]


async def _photo_body(request: Request, conn: Conn, _: SameAccount):
    """계정 확인이 먼저다. me_id가 빠졌거나 다르면 날짜(not_yet)도 본문도 보지 않는다. image_body는 참여 인증 사진(S54)도 쓰므로 me_id는 여기서 본다."""
    return await image_body(request, conn)


class PhotoOut(BaseModel):
    photo_url: str | None


@router.put("/me/photo", response_model=PhotoOut, openapi_extra={"requestBody": {"required": True, "content": IMAGE_CONTENT}})
def put_photo(
    user_id: LoggedIn, conn: Conn, background: BackgroundTasks, image: Annotated[tuple[bytes, str], Depends(_photo_body)]
):
    """파일 이름 가운데에 짐작할 수 없는 값을 넣어 주소의 v로 쓴다. 옛 파일은 거래를 확정한 뒤(응답 뒤) 지운다."""
    body, ext = image
    row = conn.execute(select(users.c.photo_path).where(users.c.id == user_id).with_for_update()).first()
    if row is None:  # 로그인을 확인한 뒤 같은 사람의 탈퇴가 먼저 확정됐다. 지운 사람의 사진을 남기지 않는다
        raise api_error(401, "not_logged_in")
    name = f"{user_id}.{secrets.token_urlsafe(16)}.{ext}"
    (profile.photo_dir() / name).write_bytes(body)
    conn.execute(users.update().where(users.c.id == user_id).values(photo_path=name))
    if row.photo_path:  # 지우지 못하면 남은 파일은 탈퇴 때 delete_user가 거둔다
        background.add_task((profile.photo_dir() / row.photo_path).unlink, missing_ok=True)
    return {"photo_url": profile.photo_url(user_id, name)}


@router.delete("/me/photo", response_model=PhotoOut)
def delete_photo(user_id: SameAccount, conn: Conn, background: BackgroundTasks):
    _photo_open()
    old = conn.scalar(select(users.c.photo_path).where(users.c.id == user_id).with_for_update())
    if old:
        conn.execute(users.update().where(users.c.id == user_id).values(photo_path=None))
        background.add_task((profile.photo_dir() / old).unlink, missing_ok=True)
    return {"photo_url": None}


@router.get("/users/{uid}/photo", response_class=Response, responses={200: {"content": dict.fromkeys(IMAGE_CONTENT, {})}})
def get_photo(uid: Annotated[int, Path(ge=-(2**63), le=2**63 - 1)], user_id: LoggedIn, conn: Conn, v: str = ""):
    """사진 그림(community가 씀). v가 저장한 값과 같을 때만 준다. 형식은 저장할 때 앞 바이트로 확인한 것으로 고정하고
    nosniff를 붙인다(앞 바이트 검사만으로는 그림에 섞은 HTML을 막지 못한다). 다른 사이트의 <img>로는 받지 못하게 CORP를 붙인다.
    캐시는 다른 /api 응답처럼 no-store다(S36 사용자 정함).

    파일을 통째로 읽고 바로 닫는다. Windows는 열린 파일을 지우지 못해, 보내는 동안 열어 두면 사진 바꾸기·탈퇴의 지우기가 실패한다.
    """
    _photo_open()
    name = conn.scalar(select(users.c.photo_path).where(users.c.id == uid))
    if not name or not hmac.compare_digest(name.split(".")[1].encode(), v.encode()):
        raise api_error(404, "no_photo")
    try:
        data = (profile.photo_dir() / name).read_bytes()
    except FileNotFoundError:  # 탈퇴가 파일을 지운 뒤 거래가 되돌려졌을 수 있다
        raise api_error(404, "no_photo") from None
    headers = {"X-Content-Type-Options": "nosniff", "Cross-Origin-Resource-Policy": "same-origin"}
    return Response(data, media_type=IMAGES[name.rsplit(".", 1)[1]][1], headers=headers)


class FeedbackIn(BaseModel):
    """POST /api/feedback(v2-1106 4절). me_id는 쿼리로 온다. 글은 앞뒤 공백을 뺀 1~1000자이고 줄바꿈은 받는다.
    NUL은 PostgreSQL이 받지 않아 500이 된다(리뷰 글과 같다)."""

    model_config = ConfigDict(strict=True, extra="forbid")
    kind: Literal["feedback", "inquiry"]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]*$")]


class FeedbackId(BaseModel):
    id: int


@router.post("/feedback", status_code=201)
def send_feedback(body: FeedbackIn, me_id: int, user_id: LoggedIn, conn: Conn, background: BackgroundTasks) -> FeedbackId:
    """피드백·문의를 저장하고 확정한 뒤 팀 Gmail로 알린다(3-8절). 메일이 실패해도 응답은 같다.
    me_id는 칸 검사 뒤에 본다(로그인 401, 칸 모양 422, me_id 409 순서). 다르면 아무것도 저장하지 않는다."""
    if me_id != user_id:
        raise api_error(409, "account_changed")
    feedback_id = feedback.add(conn, user_id, body.kind, body.body)
    background.add_task(feedback.alert, body.kind, feedback_id)  # 확정한 뒤 응답 뒤에 보낸다
    return FeedbackId(id=feedback_id)
