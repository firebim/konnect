"""대화 요청의 건 상태와 알림함의 대화 셋(server.md S45·S46, community 명세 4-4·8-2·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import timedelta

import pytest
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.chat import chat_alert_items, status
from konnect.core import clock
from konnect.core.tables.community import chat_blocks, chat_messages, chat_requests


def person(conn, n, role="student", **values):
    return add_user(conn, email=f"s45chat{n:02}@gmail.com", role=role, **values)


def ask(conn, from_user, to_user, pid, **values):
    """대화 요청의 번호. 기타 질문은 `pid`가 None이다."""
    row = {"from_user": from_user, "to_user": to_user, "program_id": pid, "anon": False, "status": "pending", "silent": False}
    row["created_at"] = clock.now()
    return conn.scalar(chat_requests.insert().values(row | values).returning(chat_requests.c.id))


def block(conn, user_id, blocked_id, anon_only=False):
    conn.execute(chat_blocks.insert().values(user_id=user_id, blocked_id=blocked_id, anon_only=anon_only, created_at=clock.now()))


def say(conn, rid, side, text="글", minutes=0, **values):
    """대화의 글 번호. `side`는 쓴 쪽(`from` 보낸 쪽, `to` 받은 쪽)이고 시각은 지금부터 `minutes`분 뒤다."""
    row = {"request_id": rid, "side": side, "text": text, "created_at": clock.now() + timedelta(minutes=minutes)}
    return conn.scalar(chat_messages.insert().values(row | values).returning(chat_messages.c.id))


def read_to(conn, rid, **values):
    """읽은 위치(`from_read_id`·`to_read_id`)를 옮긴다."""
    conn.execute(chat_requests.update().where(chat_requests.c.id == rid).values(**values))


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


def test_chat_alert_items(conn, make, fake_clock):
    me, senior, junior = person(conn, 1, name="나학생"), person(conn, 2, "alumni", name="박선배"), person(conn, 3, name="김후배")
    pid = make(title="s46 현장실습")
    now = clock.now()
    anon = ask(conn, junior, me, None, anon=True)
    say(conn, anon, "from", "익명 질문")
    named = ask(conn, junior, me, pid)
    say(conn, named, "from", "실명 질문", hidden_at=now)
    ask(conn, junior, me, pid, status="declined", silent=True)  # 차단당한 사람이 보낸 요청은 없다(DIFF-094)
    ask(conn, junior, me, None, status="declined")  # 거절한 요청
    room = ask(conn, me, senior, pid, status="accepted", decided_at=now + timedelta(minutes=1))
    ask(conn, me, senior, None, status="accepted", decided_at=now, from_state="left")  # 내가 끝낸 대화는 없다
    say(conn, ask(conn, me, senior, None), "from")  # 수락 전
    answer = say(conn, room, "to", "선배 답", minutes=2)
    hidden = say(conn, room, "to", "숨긴 답", minutes=3, hidden_at=now)
    read_to(conn, room, from_read_id=answer)
    talk = ask(conn, junior, me, pid, anon=True, status="accepted")
    anon_msg = say(conn, talk, "from", "익명 글")
    left = ask(conn, junior, me, None, status="accepted", to_state="left")
    gone = say(conn, left, "from", "내가 나간 방의 글")
    withdrawn = ask(conn, None, me, None, status="accepted", from_state="withdrawn")
    last = say(conn, withdrawn, "from", "탈퇴한 사람의 글")

    got = chat_alert_items(conn, me, [answer, hidden, anon_msg, gone, last, 2**62])
    assert got["asks"] == [
        {"request_id": anon, "name": "익명 후배", "topic": "기타 질문", "text": "익명 질문", "at": now},  # 보낸 사람이 드러나지 않는다
        {"request_id": named, "name": "김후배", "topic": "s46 현장실습", "text": "", "at": now},  # 숨긴 글은 빈 값
    ]
    assert got["accepted"] == [{"request_id": room, "name": "박선배", "topic": "s46 현장실습", "at": now + timedelta(minutes=1)}]
    one = {"request_id": room, "name": "박선배", "from_senior": True}
    assert sorted(got["messages"], key=lambda x: x["msg_id"]) == [
        one | {"msg_id": answer, "text": "선배 답", "at": now + timedelta(minutes=2), "read": True},
        one | {"msg_id": hidden, "text": "", "at": now + timedelta(minutes=3), "read": False},
        {"msg_id": anon_msg, "request_id": talk, "name": "익명 후배", "from_senior": False, "text": "익명 글", "at": now, "read": False},
        {"msg_id": last, "request_id": withdrawn, "name": "탈퇴한 사용자", "from_senior": False, "text": "탈퇴한 사람의 글", "at": now, "read": False},
    ]
    assert chat_alert_items(conn, senior, [answer])["messages"] == []  # 내가 쓴 글은 없다


def test_chat_alert_items_without_first_question(conn):
    me, junior = person(conn, 1), person(conn, 3)
    ask(conn, junior, me, None)  # 운영팀이 첫 질문을 지웠다(5절 3번)
    assert [a["text"] for a in chat_alert_items(conn, me, [])["asks"]] == [""]
