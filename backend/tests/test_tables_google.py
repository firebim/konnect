"""구글 계정 로그인으로 바뀐 이메일 칸과 users.google_sub(결정 2026-10-25-google-oauth-login, account 명세 4-1·7절).
모든 구글 계정을 받으므로 users.email·objection_holds.email·report_holds.writer_email은 Gmail 밖의 정리한 주소도 받는다.
Gmail은 전과 같이 정리한 주소(점·'+' 없음, gmail.com)만 받는다. 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import pytest
from test_tables_account import AT, USER, add_user, rejected

from konnect.core.tables.account import objection_holds, users
from konnect.core.tables.community import report_holds

HOLD = {"reason": "사유", "notified_at": AT, "objection_at": AT, "withdrawn_at": AT}


@pytest.mark.parametrize("email", ["john.doe+x@kookmin.ac.kr", "a.b@corp.example.com", "s5tabletest02@gmail.com"])
def test_users_accept_normalized_address(conn, email):
    add_user(conn, email=email)


@pytest.mark.parametrize("bad", [
    "John.Doe@kookmin.ac.kr",  # 대문자
    "a@corp", "a@corp..com", "@corp.com", "a b@corp.com", " a@corp.com", "a@c orp.com",
    "a@회사.com", "홍길동@corp.com",  # ASCII만
    "a@googlemail.com", "a.b@gmail.com", "a+b@gmail.com", "A@gmail.com",  # Gmail은 정리한 주소만
])
def test_users_reject_unnormalized_address(conn, bad):
    rejected(conn, users.insert().values(**USER | {"email": bad}))


def test_hold_tables_accept_any_domain(conn):
    # 이의 결과(S32)와 신고 보관(S39)은 users.email을 옮겨 두므로 같은 모양을 받는다.
    conn.execute(objection_holds.insert().values(email="john.doe+x@kookmin.ac.kr", **HOLD))
    rejected(conn, objection_holds.insert().values(email="John.Doe@kookmin.ac.kr", **HOLD))
    rejected(conn, objection_holds.insert().values(email="john.doe@googlemail.com", **HOLD))
    hold = report_holds.insert().values(data={"messages": []}, expires_at=AT.date())
    conn.execute(hold.values(writer_email="john.doe+x@kookmin.ac.kr"))
    rejected(conn, hold.values(writer_email="John.Doe@kookmin.ac.kr"))


def test_google_sub_is_unique_but_may_be_empty(conn):
    # 인증번호로 가입한 계정은 구글 계정 번호가 비어 있다(처음 구글로 로그인하면 채운다).
    add_user(conn, email="s5tabletest02@gmail.com")
    add_user(conn, email="s5tabletest03@gmail.com")
    add_user(conn, email="s5tabletest04@gmail.com", google_sub="110000000000000000001")
    rejected(conn, users.insert().values(**USER | {"email": "s5tabletest05@gmail.com", "google_sub": "110000000000000000001"}))
