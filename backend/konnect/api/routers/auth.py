"""로그인 API(account 명세 6-2, 6-3절, server.md S11). 로그인 없이 부른다(4-4절).

구글 계정 로그인(/google, /google/callback)과, 파일럿이 끝날 때까지 남겨 두는 인증번호 받기·확인이 있다.
가입 열기 전 막기(2-2절)와 해지된 이메일의 다시 가입 거절(4-9절)도 여기서 한다.
"""

import logging
import os
import traceback
from datetime import datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from konnect.account import codes, google, mail, ops
from konnect.account.email import EmailError, email_hash, normalize_address, normalize_email
from konnect.account.session import drop_cookie, drop_expired_sessions, logged_out, login, logout, write_cookie
from konnect.account.signup import SIGNUP, signup_open_at, start_signup
from konnect.api.deps import Conn, api_error, commit_checked, log_db_error
from konnect.core import clock, db
from konnect.core.tables.account import termination_records, users
from konnect.notify import push

log = logging.getLogger(__name__)
ended = termination_records.c


def drop_expired():
    """처리 전에 지난 인증번호·세션과 6개월 지난 해지 기록을 지운다(4-2절, 4-9절).

    요청 거래와 따로 바로 확정한다. 요청 거래 안에서 지우면 지운 줄의 잠금을 메일을 보내는 동안 쥐어
    그 줄 주인의 받기·확인이 기다린다(S7 리뷰).

    정리 일이라 DB 오류로 실패해도 기록만 남기고 요청을 잇는다(다음 요청이 다시 지운다). 만료는 check_code·current_user·
    refuse_terminated가 스스로 보므로 건너뛰어도 검사가 약해지지 않는다. 막으면 구글 콜백이 쿠키를 지우기 전에 500이 된다(6-13절).
    """
    try:
        with db.open_session() as s, s.begin():
            codes.drop_expired_codes(s)
            drop_expired_sessions(s)
            s.execute(delete(termination_records).where(ended.expires_at <= clock.now().date()))
    except (DBAPIError, PoolTimeout) as e:  # DB 오류뿐이다. 문장을 잘못 만든 것 같은 코드 버그는 삼키지 않는다
        log_failed("drop_expired", e)


def log_failed(where, e):
    """DB 오류는 종류·SQLSTATE·제약 이름만(log_db_error), 그 밖의 예외는 종류와 난 자리(파일·줄·함수)만 남긴다.
    오류 글에는 이메일 같은 값이 있을 수 있어 싣지 않는다."""
    if isinstance(e, DBAPIError):
        log_db_error(where, e)
        return
    frames = traceback.extract_tb(e.__traceback__)
    spot = f" {os.path.basename(frames[-1].filename)}:{frames[-1].lineno} {frames[-1].name}" if frames else ""
    log.error("%s 오류: %s%s", where, type(e).__name__, spot)


router = APIRouter(prefix="/auth", dependencies=[Depends(drop_expired), Depends(ops.run_queue)])


class CodeIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    email_id: str


class VerifyIn(CodeIn):
    code: Annotated[str, Field(pattern=r"^[0-9]{6}$")]  # \d는 '٤' 같은 숫자도 받는다(S7 보안 리뷰)


class LogoutIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    push_endpoint: str | None = None  # 이 기기의 휴대폰 알림 구독 주소(6-9절). 길이는 remove_endpoint가 본다


class Sent(BaseModel):
    sent_to: str
    expires_at: datetime
    resend_at: datetime


class Member(BaseModel):
    result: Literal["member"] = "member"
    role: str
    onboarded: bool


class New(BaseModel):
    result: Literal["new"] = "new"


def check_open(email):
    """가입 막기(2-2절). SIGNUP_OPEN_AT 전에는 시험 명단(정리한 주소로 견준다) 밖의 이메일에 403 signup_closed.
    받기·확인과 가입 완료(S12)가 부른다.

    설정이 없거나 틀리면 막기를 풀지 않고 RuntimeError다(받기·확인은 500, 구글 콜백은 google_failed). 문장에는 변수 이름만 적는다.
    연 뒤에는 명단을 읽지 않는다.
    """
    open_at = signup_open_at()
    if clock.now() >= open_at:
        return
    try:
        listed = {normalize_address(e) for e in os.environ.get("SIGNUP_TEST_EMAILS", "").split(",") if e.strip()}
    except EmailError:
        raise RuntimeError("SIGNUP_TEST_EMAILS에 주소가 맞지 않는 항목이 있다.") from None
    if email not in listed:
        raise api_error(403, "signup_closed", open_at=open_at)


def refuse_terminated(conn, email):
    """해지된 날 + 6개월(expires_at)이 지나지 않았으면 403 terminated와 until(4-9절). 확인과 가입 완료(S12)가 부른다."""
    until = conn.scalar(
        select(func.max(ended.expires_at)).where(ended.email_hash == email_hash(email), ended.expires_at > clock.now().date())
    )
    if until:
        raise api_error(403, "terminated", until=until - timedelta(days=1))


@router.post("/code")
def ask_code(body: CodeIn, response: Response, background: BackgroundTasks, conn: Conn) -> Sent:
    try:
        email, sent_to = normalize_email(body.email_id)
    except EmailError as e:
        raise api_error(400, e.code) from None
    check_open(email)
    code, expires_at, resend_at = codes.new_code(conn, email)
    try:
        mail.send_code(sent_to, code)
    except mail.MailError as e:
        log.error("인증번호 메일을 보내지 못했다: %s", e)  # 문장에는 실패 종류만 있다
        # 5xx라 get_conn이 되돌려 앞 번호와 다시 받기 간격이 그대로 남는다.
        raise api_error(502, "mail_failed") from None
    # 보낸 뒤에는 확정만 남는다. 확정이 실패하면(DB 끊김) 받은 번호가 맞지 않아 다시 받는다(S1 리뷰).
    # 사본 지우기 표시는 요청 거래에 적어 응답과 함께 확정하고, 지우기는 응답 뒤에 돈다. 요청 연결을 놓은 뒤라 IMAP 동안
    # 줄 잠금과 연결을 쥐지 않는다(S8 ② 리뷰). 응답 뒤 작업이 돌지 못해도 표시가 남아 다음 요청이 다시 지운다(4-2절).
    background.add_task(mail.clean_marked, mail.mark_copies(conn))
    drop_cookie(response, SIGNUP)
    return Sent(sent_to=sent_to, expires_at=expires_at, resend_at=resend_at)


@router.post("/verify")
def verify(body: VerifyIn, response: Response, conn: Conn) -> Member | New:
    try:
        email, sent_to = normalize_email(body.email_id)
    except EmailError:
        raise api_error(400, "code_expired") from None  # 그 주소로 보낸 번호는 없다(6-3절 '받은 번호가 없다')
    check_open(email)
    codes.check_code(conn, email, body.code)
    refuse_terminated(conn, email)  # 맞은 번호는 이미 지웠다(쓰인 번호다)
    user = conn.execute(
        select(users.c.id, users.c.role, users.c.onboarded_at, users.c.google_sub).where(users.c.email == email)
    ).first()
    if user is not None and user.google_sub is not None:
        raise api_error(403, "use_google")  # 구글로 가입한 계정은 구글로만 들어온다(메일함만 읽어서 들어오지 못하게)
    if user is None:
        start_signup(response, email, sent_to)
        return New()
    login(conn, response, user.id)
    return Member(role=user.role, onboarded=user.onboarded_at is not None)


@router.get("/google", status_code=302, response_class=RedirectResponse)
def google_start(request: Request) -> Response:
    """구글 로그인을 시작한다(결정 2026-10-25-google-oauth-login). 로그인 화면의 '구글로 계속하기'가 이 주소로 이동한다."""
    if google.in_app_browser(request.headers.get("user-agent", "")):
        # 구글은 앱 안 브라우저(카카오톡 등)의 로그인 요청을 막는다. 구글 오류 화면 대신 우리 화면에서 알려 준다.
        return RedirectResponse(os.environ["APP_URL"].rstrip("/") + "/login?error=in_app_browser", status_code=302)
    url, data = google.begin()
    response = RedirectResponse(url, status_code=302)
    write_cookie(response, google.OAUTH, data)
    drop_cookie(response, SIGNUP)  # 앞 사람이 가입을 마치지 않고 떠났어도 그 쿠키를 물려받지 않는다(ask_code와 같다)
    return response


@router.get("/google/callback", status_code=302, response_class=RedirectResponse)
def google_callback(
    request: Request, conn: Conn, code: str | None = None, state: str | None = None, error: str | None = None
) -> Response:
    """구글이 돌려보낸 요청. 브라우저가 주소창으로 온 것이라 JSON 오류를 보일 수 없다. 못 이으면 /login?error=<코드>로 보낸다
    (google_failed, google_denied, email_unverified, account_mismatch, signup_closed(+open_at), terminated(+until)).
    돌아갈 곳은 APP_URL뿐이다.

    구글 계정 번호(sub)로 계정을 찾고, 없으면 같은 이메일의 계정(인증번호로 가입해 번호가 비어 있음)에 번호를 채운다.
    같은 이메일인데 번호가 다르면 이메일이 다른 사람에게 넘어간 것일 수 있어 들이지 않는다(구글 공식 문서: 이메일은 식별자가 아니다).
    계정이 없으면 약관 동의를 마칠 때까지 만들지 않고 가입 중 쿠키만 둔다(S12가 sub를 users에 넣는다).
    """

    def back(path):
        response = RedirectResponse(os.environ["APP_URL"].rstrip("/") + path, status_code=302)
        drop_cookie(response, google.OAUTH)  # state는 한 번만 쓴다
        return response

    def refused(reason, **query):
        log.warning("구글 로그인을 이을 수 없다: %s", reason)  # 문장에는 실패 종류만 있다
        return back("/login?" + urlencode({"error": reason, **query}))

    def sign_in():
        if error:
            # 취소(access_denied)만 '취소'로 보이고, 학교 관리자가 외부 앱을 막은 경우 같은 나머지는 원인을 기록에 남긴다
            log.warning("구글이 로그인을 돌려보내지 않았다: %.64r", error)
            return refused("google_denied" if error == "access_denied" else "google_failed")
        try:
            sub, address = google.finish(request, code, state)
            email = normalize_address(address)
        except google.GoogleError as e:
            return refused(e.code)
        except EmailError:
            return refused("google_failed")
        try:
            check_open(email)
            refuse_terminated(conn, email)
        except HTTPException as e:
            return refused(e.detail["code"], **{k: v for k, v in e.detail.items() if k in ("until", "open_at")})
        c = users.c
        uid = conn.scalar(select(c.id).where(c.google_sub == sub))
        if uid is None and email.endswith("@gmail.com"):
            # 인증번호로 가입한 옛 계정(Gmail, 구글 번호가 비어 있음)을 이어 번호를 채운다. 한 문장이라 동시에 와도 한 번만 채운다.
            uid = conn.scalar(
                update(users).where(c.email == email, c.google_sub.is_(None)).values(google_sub=sub).returning(c.id)
            )
        if uid is None and conn.scalar(select(c.id).where(c.email == email)) is not None:
            return refused("account_mismatch")  # 다른 구글 계정의 이메일이다. 이메일이 다른 사람에게 넘어간 것일 수 있다
        if uid is None:
            response = back("/login?signup=1")
            start_signup(response, email, address, sub)
        else:
            response = back("/")
            login(conn, response, uid)  # 맨 끝에 부른다(S9)
        return response

    try:
        response = sign_in()
        commit_checked(conn)  # get_conn의 확정은 경로가 끝난 뒤라 여기서 실패하면 500이 되어 쿠키를 지우는 응답이 버려진다
        return response
    except Exception as e:
        log_failed("google_callback", e)  # 되돌리기가 또 실패해 500이 나도 처음 오류는 남도록 앞에 한다
    # except 밖에서 되돌린다. 안에서 하면 되돌리기가 DB 오류가 아닌 예외로 실패할 때 처음 오류의 글(이메일 등)이 사슬째 기록된다.
    conn.rollback()  # 깨진 거래는 get_conn이 확정하지 못해 500을 내므로, 되돌려야 쿠키를 지우는 응답이 나간다
    return refused("google_failed")


@router.post("/logout", status_code=204)
def logout_route(request: Request, conn: Conn, body: LogoutIn | None = None) -> Response:
    """세션이 없어도 204(6-9절). 로그인 쿠키만 지우고 가입 중 쿠키는 둔다. 가입 중에 /join을 새로고침하면
    notify가 로그아웃을 부를 수 있어, 지우면 약관 동의를 되살리지 못한다.
    본문이 없어도 받는다. 본문 모양 때문에 422가 나면 세션이 남는다(S17 리뷰).
    구독 주소가 있으면 세션이 없어도 그 구독을 지운다. 로그인이 풀린 기기도 부른다(notify 3-9절, 8-2절)."""
    logout(conn, request)
    if body and body.push_endpoint:
        push.remove_endpoint(conn, body.push_endpoint)
    return logged_out()
