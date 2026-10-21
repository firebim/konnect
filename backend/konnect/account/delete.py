"""계정 지우기(account 명세 4-8절, server.md S17). 탈퇴, 처음부터, 운영 명령(S30·S32)이 같이 쓴다."""

from sqlalchemy import select

from konnect.core.tables.account import consents, sessions, users
from konnect.programs import query as programs

# 각 모듈의 forget_user(account 8절). users 줄을 지우기 전에 차례로 부른다. 인자가 모듈마다 달라 같은 모양으로 감싼다.
# community·notify는 자기 작업이 여기에 더한다.
FORGET = [
    lambda conn, user_id, delete_reviews, hold_id: programs.forget_user(conn, user_id),
]


def delete_user(conn, user_id, reason, delete_reviews):
    """한 거래 안에서 다른 모듈의 기록, 동의, 세션, users 줄을 차례로 지운다(4-8절 3·4단계).

    첫 문장에서 users 줄을 잠근다. 잠그지 않으면 forget_user와 users 삭제 사이에 같은 사람의 다른 요청(상세 열기·담기)이
    줄을 넣어 외래 키 오류로 되돌려진다(S22 리뷰). 연쇄 삭제가 없어 users 줄은 맨 끝에 지운다.
    해지 판정(1단계, reason을 쓴다)은 S31, 파기 요청 목록(2단계)은 S33, 프로필 사진 파일은 S36이 더한다.
    """
    conn.execute(select(users.c.id).where(users.c.id == user_id).with_for_update())
    for forget in FORGET:
        forget(conn, user_id, delete_reviews, None)  # hold_id: 이의 검토 보관 줄(S31)
    for table in (consents, sessions):
        conn.execute(table.delete().where(table.c.user_id == user_id))
    conn.execute(users.delete().where(users.c.id == user_id))
