"""대화 요청 API(server.md S45, community 명세 6-13·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다. notify 호출은 가짜 함수로 센다(10절).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select
from test_api_programs import error, login  # noqa: F401  login은 시험 도구다
from test_community_chat import ask, block, person
from test_community_groups import pick
from test_notify import FCM, KEYS, sent, sent_to  # noqa: F401  sent는 시험 도구다
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.chat import status
from konnect.core.tables.community import chat_messages, chat_requests
from konnect.notify import alerts, push

QUESTION = "준비 기간은 얼마나 걸렸나요?"


@pytest.fixture
def calls(monkeypatch):
    """notify에 넘긴 것. 첫 질문에는 `message_sent`를 부르지 않는다(8-2절. S56 전이라 그 함수가 아직 없을 수 있다)."""
    got = []
    monkeypatch.setattr(alerts, "request_received", lambda conn, *args: got.append(("request_received", *args)))
    monkeypatch.setattr(alerts, "message_sent", lambda conn, *args: got.append(("message_sent", *args)), raising=False)
    return got


@pytest.fixture
def junior(conn, login):
    uid = person(conn, 1, name="김후배")
    login(uid)
    return uid


@pytest.fixture
def senior(conn):
    return person(conn, 2, "alumni", name="박선배")


def send(client, to_user, pid, anon=False, question=QUESTION):
    return client.post("/api/chat", json={"to_user": to_user, "program_id": pid, "anon": anon, "question": question})


def row(conn, rid):
    c = chat_requests.c
    return tuple(conn.execute(select(c.from_user, c.to_user, c.program_id, c.anon, c.status, c.silent).where(c.id == rid)).one())


def test_send(conn, client, junior, senior, make, calls):
    pid = make(title="s45 현장실습")
    pick(conn, senior, pid)
    block(conn, senior, person(conn, 3))  # 남의 차단은 상관없다
    got = send(client, senior, pid, question=f" {QUESTION} ")
    rid = got.json()["id"]
    assert (got.status_code, got.json()) == (201, {"id": rid, "status": "pending"})
    assert row(conn, rid) == (junior, senior, pid, False, "pending", False)
    m = chat_messages.c
    assert conn.execute(select(m.side, m.text).where(m.request_id == rid)).all() == [("from", QUESTION)]  # 첫 질문이 첫 글
    assert calls == [("request_received", senior, rid, "김후배", False, "s45 현장실습", QUESTION)]


def test_send_anon_other_question(conn, client, junior, senior, make, calls):
    pick(conn, senior, make())  # 열 수 있는 사람(S50 ②)
    got = send(client, senior, None, anon=True)
    rid = got.json()["id"]
    assert row(conn, rid) == (junior, senior, None, True, "pending", False)
    assert calls == [("request_received", senior, rid, "익명 후배", True, "기타 질문", QUESTION)]  # 보낸 사람이 드러나지 않는다


def test_topic_is_group_name(conn, client, junior, senior, make, calls):
    old = make(series_key="s45-camp", title="2025 캠프", posted_at=date(2025, 7, 1))
    make(series_key="s45-camp", title="2026 캠프", posted_at=date(2026, 7, 1))
    pick(conn, senior, old)
    assert send(client, senior, old).status_code == 201
    assert calls[0][5] == "2026 캠프"  # 묶음의 이름(4-2절)


def test_topic_is_what_senior_sees(conn, client, login, senior, make, calls):
    login(person(conn, 3, is_intl=True, name="이유학"))  # 온보딩 전(이름 없음)은 보낼 수 없다(S56, 10/22 사용자 정함)
    club = make(series_key="s45-kor", title="s45 동아리", posted_at=date(2026, 7, 1))
    make(series_key="s45-kor", title="s45 한국어", posted_at=date(2026, 9, 1), category="한국어·문화")
    kor = make(title="s45 한국어 캠프", category="한국어·문화")
    pick(conn, senior, club)
    pick(conn, senior, kor)
    assert send(client, senior, club, anon=True).status_code == 201
    assert calls[0][5] == "s45 동아리"  # 알림을 보는 선배에게 보이는 이름. 익명이어도 유학생인지 드러나지 않는다
    assert send(client, senior, kor, anon=True).status_code == 201
    assert calls[1][5] == "s45 한국어 캠프"  # 선배에게 보이는 대표가 없으면 보낸 쪽 이름


def test_errors(conn, client, login, junior, senior, make, calls):
    pid = make()
    pick(conn, senior, pid)
    error(send(client, junior, None), 400, "self")
    error(send(client, senior, make()), 400, "bad_topic")  # 받는 사람의 참여한 활동이 아니다
    hidden = make(category="화면에서 뺌")
    pick(conn, senior, hidden)
    error(send(client, senior, hidden), 400, "bad_topic")  # 보내는 사람에게 보이지 않는다(칩에도 없다)
    error(send(client, senior, 2**62), 400, "bad_topic")  # 없는 공지
    error(send(client, 2**62, None), 404, "person_not_found")
    login(person(conn, 3, "alumni"))
    error(send(client, senior, pid), 403, "alumni_cannot_request")
    assert calls == []
    assert send(client, senior, None, question=" ").status_code == 422
    assert send(client, senior, None, question="가" * 501).status_code == 422


@pytest.mark.parametrize("values", [{}, {"status": "declined"}, {"status": "accepted"}, {"status": "declined", "silent": True}])
def test_already_requested(conn, client, junior, senior, make, calls, values):
    pid, other = make(), make()
    pick(conn, senior, pid)
    pick(conn, senior, other)
    ask(conn, junior, senior, pid, **values)
    error(send(client, senior, pid), 409, "already_requested")
    error(send(client, senior, pid, anon=True), 409, "already_requested")  # 익명이어도 같은 건
    assert send(client, senior, other).status_code == 201  # 다른 활동이면 같은 선배에게도 된다
    assert send(client, senior, None).status_code == 201  # 기타 질문도 따로다


@pytest.mark.parametrize("ended", [{"from_state": "left"}, {"to_state": "left"}, {"to_state": "blocked"}])
def test_again_after_room_ended(conn, client, junior, senior, make, calls, ended):
    pid = make()
    pick(conn, senior, pid)
    old = ask(conn, junior, senior, pid, status="accepted", **ended)
    got = send(client, senior, pid)
    assert got.status_code == 201 and got.json()["id"] != old  # 새 방이 생긴다


def test_blocked_by_me(conn, client, junior, senior, make, calls):
    pick(conn, senior, make())  # 열 수 있는 사람(S50 ②)
    block(conn, junior, senior)
    error(send(client, senior, None), 409, "blocked_by_me")
    other = person(conn, 3)
    pick(conn, other, make())
    block(conn, junior, other, anon_only=True)  # 익명 질문을 보낸 사람이 누구인지 드러나지 않게 보통대로 간다
    assert send(client, other, None).status_code == 201


@pytest.mark.parametrize(
    ("anon_only", "anon", "silent"),
    [
        (False, False, True),  # 사람 단위 차단: 실명 요청도
        (False, True, True),  # 익명 요청도(12절 질문 3)
        (True, True, True),  # 익명 방에서 한 차단: 뒤 익명 요청만
        (True, False, False),  # 실명 요청은 보통대로
    ],
)
def test_blocked_sender_is_silent(conn, client, junior, senior, make, calls, anon_only, anon, silent):
    pid = make()
    pick(conn, senior, pid)
    block(conn, senior, junior, anon_only)
    got = send(client, senior, pid, anon=anon)
    rid = got.json()["id"]
    assert (got.status_code, got.json()) == (201, {"id": rid, "status": "pending"})  # 차단이 드러나지 않는다
    assert row(conn, rid)[3:] == ((anon, "declined", True) if silent else (anon, "pending", False))
    assert [c[0] for c in calls] == ([] if silent else ["request_received"])
    m = chat_messages.c
    assert conn.scalars(select(m.text).where(m.request_id == rid)).all() == [QUESTION]


def test_silent_is_declined_after_a_day(conn, client, junior, senior, make, calls, fake_clock):
    pid = make()
    pick(conn, senior, pid)
    block(conn, senior, junior)
    assert send(client, senior, pid).status_code == 201
    fake_clock.now += timedelta(hours=24) - timedelta(seconds=1)
    assert status(conn, junior, senior, pid) == ("pending", None)  # 12절 질문 4
    error(send(client, senior, pid), 409, "already_requested")
    fake_clock.now += timedelta(seconds=1)
    assert status(conn, junior, senior, pid) == ("declined", None)
    error(send(client, senior, pid), 409, "already_requested")
    assert calls == []


def test_send_pushes_to_senior(conn, client, junior, senior, make, sent):
    # 새 질문 휴대폰 알림은 확정·응답 뒤 BackgroundTasks가 선배 기기로 보낸다(server.md S45 'S56에서 넘김', 10/22 사용자 정함)
    pick(conn, senior, make())  # 열 수 있는 사람(S50 ②)
    push.save(conn, senior, FCM, **KEYS)
    rid = send(client, senior, None).json()["id"]
    note = {"title": "김후배 님이 질문을 보냈어요", "body": f"기타 질문 · {QUESTION}", "path": f"chat/{rid}", "tag": f"chat:{rid}"}
    assert sent_to(sent) == [(FCM, note)]


def test_needs_onboarding(conn, client, login, senior, calls):
    # 온보딩 전(이름 없음)에는 요청을 받지 않는다. 알림 제목에 넣을 이름이 없다(10/22 사용자 정함, S56 리뷰)
    login(person(conn, 4))
    for anon in (False, True):
        error(send(client, senior, None, anon=anon), 403, "onboarding_required")
    assert conn.scalar(select(chat_requests.c.id).where(chat_requests.c.to_user == senior)) is None
    assert calls == []


def test_only_openable(conn, client, junior, calls):
    # 열 수 있는 사람(6-12절)이 아니면 없는 사람과 같은 404다. 번호를 바꿔 가며 가입자를 알아내지 못하게 한다(server.md S45에서 넘김)
    stranger = person(conn, 3, "alumni")
    for anon in (False, True):
        error(send(client, stranger, None, anon=anon), 404, "person_not_found")
    assert conn.scalar(select(chat_requests.c.id).where(chat_requests.c.to_user == stranger)) is None
    assert calls == []
