"""가입 중 쿠키(account 명세 4-3절, server.md S9). 약관 동의를 마칠 때까지 계정을 만들지 않고,
인증된 이메일과 재학생·졸업생 선택만 서명한 쿠키에 30분 둔다. 서버에 지울 것이 남지 않는다.

`PUT /api/signup`(S12)은 `write_cookie(response, SIGNUP, data | {"role": role})`로 exp를 그대로 두고 다시 서명한다.
인증번호 받기(S11)와 가입 완료(S12)는 `drop_cookie(response, SIGNUP)`로 지운다.
가입 완료가 409 `account_mismatch`로 거절될 때도 지운다(같은 쿠키로는 다시 보내도 같은 409다).
"""

import os
from datetime import datetime, timedelta

from fastapi import Request, Response

from konnect.account.session import read_cookie, write_cookie
from konnect.api.deps import api_error
from konnect.core import clock

SIGNUP = "konnect_signup"
TTL = timedelta(minutes=30)


def start_signup(response: Response, email, sent_to, sub=None):
    """처음 이메일의 인증을 마쳤을 때(S11). email은 정리한 주소, sent_to는 적은 주소(인증번호를 보낸 주소)다.
    구글 계정으로 로그인했으면 sub(구글 계정 번호)도 쿠키에 두고, 가입 완료(S12)가 users.google_sub에 넣는다."""
    exp = int((clock.now() + TTL).timestamp())
    write_cookie(response, SIGNUP, {"email": email, "sent_to": sent_to, "role": None, "exp": exp} | ({"sub": sub} if sub else {}))


def read_signup(request: Request):
    """가입 중 상태 {email, sent_to, role, exp}. 없거나 서명이 틀리거나 지났으면 401 no_signup. 의존성으로도 쓴다."""
    data = read_cookie(request, SIGNUP)
    if data is None:
        raise api_error(401, "no_signup")
    return data


def signup_open_at():
    """SIGNUP_OPEN_AT(2-2절). 가입 막기(S11)와 시험 계정 지우기(S30)가 쓴다."""
    try:
        at = datetime.fromisoformat(os.environ.get("SIGNUP_OPEN_AT", "").strip())
    except ValueError:
        at = None
    if at is None or at.tzinfo is None:
        raise RuntimeError("SIGNUP_OPEN_AT이 없거나 시간대(+09:00)가 없다. .env나 Vercel 환경변수를 확인한다.")
    return at.astimezone(clock.KST)


def department():
    """계정을 만들 때 넣을 학과. 11/6 시연까지만 경영정보학부로 미리 채우고 그 뒤에는 비운다(PLAN-389, 4-3절).
    11/6 뒤 학과를 받는 방법은 그때 정한다(INT-018)."""
    return "경영정보학부" if clock.today() <= clock.NOV6 else None
