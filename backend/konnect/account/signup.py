"""가입 중 쿠키(account 명세 4-3절, server.md S9). 약관 동의를 마칠 때까지 계정을 만들지 않고,
인증된 이메일과 재학생·졸업생 선택만 서명한 쿠키에 30분 둔다. 서버에 지울 것이 남지 않는다.

`PUT /api/signup`(S12)은 `write_cookie(response, SIGNUP, data | {"role": role})`로 exp를 그대로 두고 다시 서명한다.
인증번호 받기(S11)와 가입 완료(S12)는 `drop_cookie(response, SIGNUP)`로 지운다.
"""

from datetime import timedelta

from fastapi import Request, Response

from konnect.account.session import read_cookie, write_cookie
from konnect.api.deps import api_error
from konnect.core import clock

SIGNUP = "konnect_signup"
TTL = timedelta(minutes=30)


def start_signup(response: Response, email, sent_to):
    """처음 이메일의 인증을 마쳤을 때(S11). email은 정리한 주소, sent_to는 적은 주소(인증번호를 보낸 주소)다."""
    exp = int((clock.now() + TTL).timestamp())
    write_cookie(response, SIGNUP, {"email": email, "sent_to": sent_to, "role": None, "exp": exp})


def read_signup(request: Request):
    """가입 중 상태 {email, sent_to, role, exp}. 없거나 서명이 틀리거나 지났으면 401 no_signup. 의존성으로도 쓴다."""
    data = read_cookie(request, SIGNUP)
    if data is None:
        raise api_error(401, "no_signup")
    return data
