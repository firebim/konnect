"""탈퇴·해지 때 community가 지우는 것(community 명세 4-10절, 8-2절). account delete_user가 users 줄을 지우기 전에 부른다.

지금은 고른 활동과 찾기 횟수·추천인(S52)만 지운다. 리뷰·대화·차단·신고 등 나머지는 S53이 더한다.
"""

from konnect.community import referral
from konnect.core.tables.community import activity_picks


def forget_user(conn, user_id, delete_reviews, hold_id):
    conn.execute(activity_picks.delete().where(activity_picks.c.user_id == user_id))
    referral.forget_user(conn, user_id)
