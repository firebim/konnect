"""programs DB 함수(server.md S22, programs 명세 4-9절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import pytest
from sqlalchemy import func, select
from test_tables_account import AT, add_user, rejected
from test_tables_notices import add_notice, board  # noqa: F401  board는 시험 도구다

from konnect.core.tables.account import users
from konnect.core.tables.programs import program_views, saved_programs, task_checks
from konnect.programs.query import forget_student_plans, forget_user

ALL = {"saved_programs": 1, "program_views": 1, "task_checks": 1}


def record(conn, uid, pid):
    """담기·조회·준비할 일 체크를 한 줄씩 남긴다."""
    conn.execute(saved_programs.insert().values(user_id=uid, program_id=pid, notify=True, saved_at=AT))
    conn.execute(program_views.insert().values(user_id=uid, program_id=pid, viewed_at=AT))
    conn.execute(task_checks.insert().values(user_id=uid, program_id=pid, task_no=1, task_text="서류 내기", done_at=AT))


def rows(conn, uid):
    tables = (saved_programs, program_views, task_checks)
    return {t.name: conn.scalar(select(func.count()).select_from(t).where(t.c.user_id == uid)) for t in tables}


def views(conn, pid):
    return conn.scalar(select(func.count()).select_from(program_views).where(program_views.c.program_id == pid))


@pytest.fixture
def two_users(conn, board):
    """같은 프로그램에 기록을 남긴 나와 다른 사람."""
    pid = add_notice(conn)
    me, other = add_user(conn), add_user(conn, email="s22querytest02@gmail.com")
    record(conn, me, pid)
    record(conn, other, pid)
    return pid, me, other


def test_forget_user(conn, two_users):
    pid, me, other = two_users
    # 연쇄 삭제가 없어 기록이 남은 채로는 users 줄을 지우지 못한다.
    rejected(conn, users.delete().where(users.c.id == me))
    assert views(conn, pid) == 2
    forget_user(conn, me)
    assert rows(conn, me) == dict.fromkeys(ALL, 0)
    assert rows(conn, other) == ALL
    assert views(conn, pid) == 1  # 조회 수가 준다
    conn.execute(users.delete().where(users.c.id == me))


def test_forget_student_plans_keeps_views(conn, two_users):
    pid, me, other = two_users
    forget_student_plans(conn, me)
    assert rows(conn, me) == {"saved_programs": 0, "program_views": 1, "task_checks": 0}
    assert rows(conn, other) == ALL
    assert views(conn, pid) == 2
