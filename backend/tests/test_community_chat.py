"""대화 요청의 건 상태(server.md S45, community 명세 4-4·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import timedelta

import pytest
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.chat import status
from konnect.core import clock
from konnect.core.tables.community import chat_blocks, chat_requests


def person(conn, n, role="student", **values):
    return add_user(conn, email=f"s45chat{n:02}@gmail.com", role=role, **values)


def ask(conn, from_user, to_user, pid, **values):
    """대화 요청의 번호. 기타 질문은 `pid`가 None이다."""
    row = {"from_user": from_user, "to_user": to_user, "program_id": pid, "anon": False, "status": "pending", "silent": False}
    row["created_at"] = clock.now()
    return conn.scalar(chat_requests.insert().values(row | values).returning(chat_requests.c.id))


def block(conn, user_id, blocked_id, anon_only=False):
    conn.execute(chat_blocks.insert().values(user_id=user_id, blocked_id=blocked_id, anon_only=anon_only, created_at=clock.now()))


@pytest.mark.parametrize(
    ("values", "want"),
    [
        ({}, "pending"),
        ({"status": "declined"}, "declined"),
        ({"status": "accepted"}, "connected"),
        ({"status": "accepted", "to_state": "left"}, "none"),  # 상대가 나갔다
        ({"status": "accepted", "to_state": "blocked"}, "none"),  # 상대가 나를 차단했다
        ({"status": "accepted", "from_state": "left"}, "none"),  # 내가 나갔다
    ],
)
def test_status(conn, make, values, want):
    v, s = person(conn, 1), person(conn, 2, "alumni")
    pid = make()
    rid = ask(conn, v, s, pid, **values)
    assert status(conn, v, s, pid) == (want, rid if want == "connected" else None)


def test_same_group_is_same_case(conn, make):
    v, s = person(conn, 1), person(conn, 2)
    old, new, other = make(series_key="s45-camp"), make(series_key="s45-camp"), make()
    assert status(conn, v, s, new) == ("none", None)
    ask(conn, v, s, old)
    assert status(conn, v, s, new) == ("pending", None)  # 같은 series_key의 다른 해 공지는 같은 건
    assert status(conn, v, s, other) == ("none", None)  # 다른 활동은 따로
    assert status(conn, v, s, None) == ("none", None)  # 기타 질문도 따로
    ask(conn, v, s, None, status="declined")
    assert status(conn, v, s, None) == ("declined", None)
    assert status(conn, person(conn, 3), s, new) == ("none", None)  # 남이 보낸 요청은 상관없다
    assert status(conn, v, s, 2**62) == ("none", None)  # 없는 공지는 없는 것처럼(6-12절)


def test_newest_room_i_did_not_leave(conn, make):
    v, s = person(conn, 1), person(conn, 2)
    pid = make()
    ask(conn, v, s, pid, status="accepted", from_state="left")
    ask(conn, v, s, pid, status="accepted", to_state="left")  # 끝난 방은 내가 나갈 때까지 남는다
    assert status(conn, v, s, pid) == ("none", None)
    ask(conn, v, s, pid)
    assert status(conn, v, s, pid) == ("pending", None)


def test_blocked_is_person_level(conn, make):
    v, s = person(conn, 1), person(conn, 2)
    pid = make()
    block(conn, v, s, anon_only=True)  # 익명으로 온 질문의 방에서 한 차단은 그 방에만
    assert status(conn, v, s, pid) == ("none", None)
    block(conn, v, s)
    assert status(conn, v, s, pid) == ("blocked", None)
    assert status(conn, v, s, None) == ("blocked", None)
    assert status(conn, s, v, pid) == ("none", None)  # 차단당한 쪽에는 드러나지 않는다


def test_silent_is_pending_for_a_day(conn, make, fake_clock):
    v, s = person(conn, 1), person(conn, 2)
    pid = make()
    ask(conn, v, s, pid, status="declined", silent=True)  # 차단당한 사람이 보낸 요청(4-4절)
    fake_clock.now += timedelta(hours=24) - timedelta(seconds=1)
    assert status(conn, v, s, pid) == ("pending", None)
    fake_clock.now += timedelta(seconds=1)
    assert status(conn, v, s, pid) == ("declined", None)
