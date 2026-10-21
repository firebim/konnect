"""탈퇴 때 community가 지우는 것(community 명세 4-10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from sqlalchemy import func, select
from test_community_groups import people_ids, pick
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account.delete import delete_user
from konnect.core.tables.account import users
from konnect.core.tables.community import activity_picks


def count(conn, table, uid):
    return conn.scalar(select(func.count()).select_from(table).where(table.c.user_id == uid))


def test_delete_user_forgets_picks(conn, make):
    me, other = people_ids(conn, 2)
    pid = make()
    pick(conn, me, pid)
    pick(conn, other, pid)
    # 고른 활동이 남으면 users 줄을 지우지 못해 탈퇴·처음부터·시험 계정 지우기가 500이 된다(리뷰)
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)
    assert (count(conn, activity_picks, me), conn.scalar(select(func.count()).where(users.c.id == me))) == (0, 0)
    assert count(conn, activity_picks, other) == 1
