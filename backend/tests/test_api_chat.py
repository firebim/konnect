"""대화 요청과 채팅 목록 API(server.md S45·S46, community 명세 6-13·6-14·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다. notify 호출은 가짜 함수로 센다(10절).
"""

from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, text, update
from test_api_board import event, post as board_post
from test_api_programs import error, login, mine as logged_in_id  # noqa: F401  login은 시험 도구다
from test_community_chat import ask, block, person, read_to, say
from test_community_groups import pick
from test_community_rank import done
from test_notify import FCM, KEYS, sent, sent_to  # noqa: F401  sent는 시험 도구다
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account import mail
from konnect.community import rank
from konnect.community.chat import chat_alert_items, status
from konnect.community.share import resp, share
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_blocks, chat_images, chat_messages, chat_requests, reports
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
    return client.post("/api/chat", json={"me_id": logged_in_id(), "to_user": to_user, "program_id": pid, "anon": anon, "question": question})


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


def test_errors(conn, client, junior, senior, make, calls):
    pid = make()
    pick(conn, senior, pid)
    error(send(client, junior, None), 400, "self")
    error(send(client, senior, make()), 400, "bad_topic")  # 받는 사람의 참여한 활동이 아니다
    hidden = make(category="화면에서 뺌")
    pick(conn, senior, hidden)
    error(send(client, senior, hidden), 400, "bad_topic")  # 보내는 사람에게 보이지 않는다(칩에도 없다)
    error(send(client, senior, 2**62), 400, "bad_topic")  # 없는 공지
    error(send(client, 2**62, None), 404, "person_not_found")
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


@pytest.mark.parametrize(("sender_role", "to_role"), [("alumni", "student"), ("alumni", "alumni"), ("student", "student")])
@pytest.mark.parametrize("anon", [False, True])
def test_send_anyone_to_anyone(conn, client, login, make, calls, sender_role, to_role, anon):
    # 재학생·졸업생 누구나 누구에게나, 익명도 누구나 보낸다. 새 질문은 받은 사람에게 간다(v2-1106 3-6절, 2026-11-02 개발자 결정)
    sender, to = person(conn, 5, sender_role, name="최보냄"), person(conn, 6, to_role, name="정받음")
    pid = make(title="s65 동아리")
    pick(conn, to, pid)  # 열 수 있는 사람(S50 ②)
    login(sender)
    got = send(client, to, pid, anon=anon)
    rid = got.json()["id"]
    assert (got.status_code, got.json()) == (201, {"id": rid, "status": "pending"})
    assert row(conn, rid) == (sender, to, pid, anon, "pending", False)
    assert calls == [("request_received", to, rid, "익명 후배" if anon else "최보냄", anon, "s65 동아리", QUESTION)]
    error(send(client, sender, None), 400, "self")  # 나 자신은 지금처럼


def test_score_by_direction(conn, fake_clock):
    # 점수는 그대로다: 응답·빠른 응답은 졸업생만 받고 재학생이 답해도 없다. 응답 만족은 받은 사람 누구나다(v2-1106 3-6절)
    alum, other, student = person(conn, 5, "alumni"), person(conn, 6, "alumni"), person(conn, 7)
    for to in (student, other):
        rid = ask(conn, alum, to, None, status="accepted", thanked_at=fake_clock.now)
        say(conn, rid, "from")
        say(conn, rid, "to", minutes=1)
    later = fake_clock.now + timedelta(minutes=2)
    assert rank.stats(conn, "student", later) == {student: {"reviews": 0, "first_review": 0, "helpful": 0, "satisfied": 1}}
    want = {"reviews": 0, "first_review": 0, "helpful": 0, "satisfied": 1, "answers": 1, "fast": 1, "referred": 0}
    assert rank.stats(conn, "alumni", later) == {other: want}  # 보낸 졸업생은 점수가 없다


def test_accept_alerts_alumni_sender(conn, client, login, sent):
    # 대화 연결 알림은 신분과 관계없이 보낸 사람에게 간다(v2-1106 3-6절)
    alum, student = person(conn, 5, "alumni", name="최선배"), person(conn, 6, name="정후배")
    rid = ask(conn, alum, student, None)
    say(conn, rid, "from", QUESTION)
    push.save(conn, alum, FCM, **KEYS)
    login(student)
    assert act(client, rid, "accept").status_code == 200
    assert [n["tag"] for _, n in sent_to(sent)] == [f"chat:{rid}"]  # 휴대폰 알림은 보낸 졸업생의 기기로
    assert [a["key"] for a in alerts.alert_list(conn, alum)] == [f"acc:{rid}"]  # 알림함에도


def test_block_alumni_sender(conn, client, login, calls):
    # 재학생이 받은 졸업생 요청도 차단 규칙이 같다: 차단한 뒤 그 졸업생의 요청은 숨긴 요청으로 들어간다(4-4절)
    alum, student = person(conn, 5, "alumni", name="최선배"), person(conn, 6, name="정후배")
    rid = ask(conn, alum, student, None, status="accepted")
    login(student)
    assert act(client, rid, "block").status_code == 204
    login(alum)
    got = send(client, student, None)  # 내가 보낸 요청의 받는 사람이라 열 수 있다
    assert got.status_code == 201
    assert row(conn, got.json()["id"])[4:] == ("declined", True)
    assert calls == []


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


PERSON = {"id", "name", "role", "department", "adm_year", "photo_url"}  # 사람 칸(6-1절). 경력 한 줄은 없다


def test_chat_list(conn, client, junior, senior, make, fake_clock):
    pid = make(title="s46 현장실습")
    other = person(conn, 3, name="이선배")
    room = ask(conn, junior, senior, pid, status="accepted")
    say(conn, room, "from", QUESTION)
    first = say(conn, room, "to", "답 1", minutes=2)
    say(conn, room, "to", "답 2", minutes=3)
    read_to(conn, room, from_read_id=first)
    left = ask(conn, junior, other, None, status="accepted", to_state="left")  # 상대가 나갔거나 나를 차단했다
    say(conn, left, "to", "숨긴 글", minutes=1, hidden_at=clock.now())
    gone = ask(conn, junior, None, None, status="accepted", to_state="withdrawn")  # 상대가 탈퇴했다
    say(conn, gone, "from", "잘 지내세요", minutes=4)
    say(conn, ask(conn, junior, senior, None, status="accepted", from_state="left"), "from", minutes=9)  # 내가 나간 방은 없다
    pending = ask(conn, junior, other, pid)
    say(conn, pending, "from", QUESTION, minutes=5)
    declined = ask(conn, junior, other, None, status="declined")
    say(conn, declined, "from", QUESTION, minutes=6)
    silent = ask(conn, junior, senior, make(), status="declined", silent=True)  # 차단당해 숨긴 요청
    say(conn, silent, "from", QUESTION, minutes=7)

    got = client.get("/api/chat").json()
    assert [r["id"] for r in got["rooms"]] == [gone, room, left]  # 마지막 글이 최근인 순
    assert got["received"] == []
    assert [(r["id"], r["status"]) for r in got["sent"]] == [(silent, "pending"), (declined, "declined"), (pending, "pending")]
    r = got["rooms"][1]
    assert (r["asker"], r["peer"]["id"], r["peer"]["name"], set(r["peer"])) == (True, senior, "박선배", PERSON)
    assert (r["program"]["id"], r["program"]["title"], set(r["program"])) == (pid, "s46 현장실습", {"id", "title", "category", "dept"})
    assert r["last"] == {"text": "답 2", "mine": False, "hidden": False, "at": "2026-10-26T09:03:00+09:00"}
    assert (r["unread"], r["ended"]) == (1, None)  # 읽은 위치 뒤의 상대 글
    r = got["rooms"][2]
    assert (r["program"], r["last"]["text"], r["last"]["hidden"], r["unread"], r["ended"]) == (None, "", True, 1, "left")
    r = got["rooms"][0]
    assert (r["peer"], r["last"]["mine"], r["unread"], r["ended"]) == (None, True, 0, "withdrawn")
    r = got["sent"][2]
    assert (r["peer"]["id"], r["program"]["id"], r["unread"], r["ended"]) == (other, pid, 0, None)

    fake_clock.now += timedelta(hours=24)
    assert client.get("/api/chat").json()["sent"][0]["status"] == "declined"  # 숨긴 요청은 24시간 뒤 미수락(12절 질문 4)


def test_chat_list_received(conn, client, login, junior, senior, make):
    pid = make(title="s46 현장실습")
    anon = ask(conn, junior, senior, None, anon=True)
    say(conn, anon, "from", "익명 질문", minutes=2)
    talk = ask(conn, junior, senior, pid, anon=True, status="accepted")
    say(conn, talk, "from", "익명 대화", minutes=1)
    named = ask(conn, person(conn, 3, name="이후배"), senior, pid)
    say(conn, named, "from", QUESTION)
    for values in ({"status": "declined"}, {"status": "declined", "silent": True}):  # 거절한 것과 차단당한 사람이 보낸 것은 없다
        say(conn, ask(conn, junior, senior, pid, **values), "from", minutes=3)
    login(senior)
    got = client.get("/api/chat")
    body = got.json()
    assert ([r["id"] for r in body["rooms"]], [r["id"] for r in body["received"]], body["sent"]) == ([talk], [anon, named], [])
    assert body["rooms"][0]["peer"] == body["received"][0]["peer"] == {"anon": True}
    assert (body["received"][0]["asker"], body["received"][0]["unread"]) == (False, 1)
    assert body["received"][1]["peer"]["name"] == "이후배"
    assert "김후배" not in got.text  # 익명으로 보낸 사람이 드러나지 않는다(10절 '익명')


def test_chat_list_topic(conn, client, login, senior, make):
    login(senior)
    assert client.get("/api/chat").json() == {"rooms": [], "received": [], "sent": []}
    intl = person(conn, 3, is_intl=True)
    old = make(series_key="s46-camp", title="2025 캠프", posted_at=date(2025, 7, 1))
    make(series_key="s46-camp", title="2026 캠프", posted_at=date(2026, 7, 1))
    kor = make(title="s46 한국어 캠프", category="한국어·문화")
    say(conn, ask(conn, intl, senior, old), "from")
    say(conn, ask(conn, intl, senior, kor), "from", minutes=1)
    got = client.get("/api/chat").json()["received"]
    assert [r["program"]["title"] for r in got] == ["s46 한국어 캠프", "2026 캠프"]  # 보이는 대표가 없으면 적힌 공지, 있으면 묶음의 이름


@pytest.fixture
def viewed(monkeypatch):
    """notify `chat_viewing`에 넘긴 (사람, 대화) 번호(4-11절)."""
    got = []
    monkeypatch.setattr(alerts, "chat_viewing", lambda conn, *args: got.append(args))
    return got


def get_room(client, rid, **params):
    """대화방 받기. 화면은 방을 열 때 잡은 내 번호를 싣는다(6-15절)."""
    return client.get(f"/api/chat/{rid}", params={"me_id": logged_in_id(), **params})


def read_ids(conn, rid):
    c = chat_requests.c
    return tuple(conn.execute(select(c.from_read_id, c.to_read_id).where(c.id == rid)).one())


def test_room(conn, client, junior, senior, make, fake_clock, viewed):
    pid = make(title="s46 현장실습")
    room = ask(conn, junior, senior, pid, status="accepted")
    q = say(conn, room, "from", QUESTION)
    a = say(conn, room, "to", "답 1", minutes=2)
    h = say(conn, room, "to", "숨긴 답", minutes=3, hidden_at=clock.now())

    body = get_room(client, room).json()
    assert {k: body[k] for k in ("id", "asker", "status", "anon", "ended", "thanked", "can_thank")} == {
        "id": room, "asker": True, "status": "accepted", "anon": False, "ended": None, "thanked": False, "can_thank": True,
    }
    assert (body["peer"]["id"], body["peer"]["name"], set(body["peer"])) == (senior, "박선배", PERSON)
    assert (body["program"]["id"], body["program"]["title"]) == (pid, "s46 현장실습")
    plain = {"kind": "text", "image_url": None}  # v2-1106 11-2절(S71)
    assert body["messages"] == [
        {"id": q, "mine": True, "text": QUESTION, "at": "2026-10-26T09:00:00+09:00", "hidden": False} | plain,
        {"id": a, "mine": False, "text": "답 1", "at": "2026-10-26T09:02:00+09:00", "hidden": False} | plain,
        {"id": h, "mine": False, "text": "", "at": "2026-10-26T09:03:00+09:00", "hidden": True} | plain,  # 숨긴 글은 빈 값
    ]
    assert read_ids(conn, room) == (h, None)  # 받을 때마다 내 읽은 위치를 마지막 글로 옮긴다

    n = say(conn, room, "to", "답 2", minutes=4)
    body = get_room(client, room, after=a).json()
    assert [m["id"] for m in body["messages"]] == [h, n]  # after 뒤 글만, 나머지 칸은 늘 준다
    assert (body["status"], body["peer"]["id"], body["can_thank"]) == ("accepted", senior, True)
    assert read_ids(conn, room) == (n, None)
    assert get_room(client, room, after=n).json()["messages"] == []
    assert read_ids(conn, room) == (n, None)
    assert viewed == [(junior, room)] * 3  # 열 때와 after로 물을 때마다


def test_room_received_anon(conn, client, login, junior, senior, viewed):
    rid = ask(conn, junior, senior, None, anon=True)
    q = say(conn, rid, "from", "익명 질문")
    login(senior)
    got = get_room(client, rid)
    body = got.json()
    # 받은 요청의 첫 질문은 수락 전에도 보인다(3-11절)
    assert {k: body[k] for k in ("asker", "status", "anon", "peer", "program", "ended", "can_thank")} == {
        "asker": False, "status": "pending", "anon": True, "peer": {"anon": True}, "program": None, "ended": None, "can_thank": False,
    }
    assert body["messages"][0]["mine"] is False
    assert "김후배" not in got.text  # 익명으로 보낸 사람이 드러나지 않는다(10절 '익명')
    assert read_ids(conn, rid) == (None, q)
    assert viewed == [(senior, rid)]


@pytest.mark.parametrize(
    ("values", "ended", "thanked", "can_thank"),
    [
        ({"to_state": "left"}, "left", False, False),  # 상대가 나갔다
        ({"to_state": "blocked"}, "left", False, False),  # 상대가 나를 차단했다. 차단을 드러내지 않는다(3-11절)
        ({"to_state": "withdrawn"}, "withdrawn", False, False),  # 상대가 탈퇴했다
        ({"thanked_at": clock.now()}, None, True, False),  # 한 번만
    ],
)
def test_room_ended_and_thanks(conn, client, junior, senior, viewed, values, ended, thanked, can_thank):
    rid = ask(conn, junior, None if ended == "withdrawn" else senior, None, status="accepted", **values)
    say(conn, rid, "from", QUESTION)
    say(conn, rid, "to", "답", minutes=1)
    body = get_room(client, rid).json()
    assert (body["ended"], body["thanked"], body["can_thank"]) == (ended, thanked, can_thank)
    if ended == "withdrawn":
        assert body["peer"] is None


def test_room_silent_is_pending_for_a_day(conn, client, junior, senior, fake_clock, viewed):
    # 차단당해 숨긴 요청은 보낸 쪽 어디에서나 처음 24시간 대기 중, 그 뒤 미수락이다(10절 '대화 요청', 12절 질문 4)
    rid = ask(conn, junior, senior, None, status="declined", silent=True)
    say(conn, rid, "from", QUESTION)
    assert get_room(client, rid).json()["status"] == "pending"
    fake_clock.now += timedelta(hours=24)
    assert get_room(client, rid).json()["status"] == "declined"


def test_can_thank_only_after_peer(conn, client, login, junior, senior, viewed):
    rid = ask(conn, junior, senior, None, status="accepted")
    say(conn, rid, "to", "답")
    say(conn, rid, "from", "고마워요", minutes=1)
    assert get_room(client, rid).json()["can_thank"] is False  # 마지막 글이 내 글
    pending = ask(conn, junior, senior, None)
    say(conn, pending, "to", "답")
    assert get_room(client, pending).json()["can_thank"] is False  # 수락 전
    login(senior)
    assert get_room(client, rid).json()["can_thank"] is False  # 받은 쪽은 누르지 않는다


def test_room_not_found(conn, client, junior, senior, viewed, calls):
    other = person(conn, 3, name="이후배")
    rooms = [
        ask(conn, other, senior, None, status="accepted"),  # 남의 방
        ask(conn, junior, senior, None, status="accepted", from_state="left"),  # 내가 나간 방
        ask(conn, junior, senior, None, status="accepted", from_state="blocked"),  # 내가 차단한 방
        ask(conn, senior, junior, None, status="declined"),  # 내가 거절한 받은 요청(3-10절 '어디에도 없다')
        ask(conn, senior, junior, None, status="declined", silent=True),  # 차단당한 사람이 보낸 요청
    ]
    for rid in rooms:
        say(conn, rid, "from")
    for rid in [*rooms, 2**62]:
        error(get_room(client, rid), 404, "room_not_found")
        error(client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "글"}), 404, "room_not_found")
    assert (viewed, calls) == ([], [])
    assert get_room(client, 2**63).status_code == 422  # bigint 밖은 500이 아니라 422
    assert get_room(client, rooms[0], after=2**63).status_code == 422


def test_send_message(conn, client, login, junior, senior, fake_clock, calls):
    rid = ask(conn, junior, senior, None, status="accepted")
    say(conn, rid, "from", QUESTION)
    got = client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "  서류는 언제 준비하셨어요?\n"})
    assert got.status_code == 201
    mid = got.json()["id"]
    assert got.json() == {
        "id": mid, "mine": True, "text": "서류는 언제 준비하셨어요?", "at": "2026-10-26T09:00:00+09:00", "hidden": False,
        "kind": "text", "image_url": None,  # v2-1106 11-2절(S71)
    }
    m = chat_messages.c
    assert tuple(conn.execute(select(m.side, m.text).where(m.id == mid)).one()) == ("from", "서류는 언제 준비하셨어요?")
    login(senior)
    sid = client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "마감 일주일 전에요."}).json()["id"]
    assert calls == [
        ("message_sent", senior, rid, mid, "김후배", False, False, "서류는 언제 준비하셨어요?"),
        ("message_sent", junior, rid, sid, "박선배", False, True, "마감 일주일 전에요."),  # from_senior는 글쓴이가 받은 쪽인지
    ]


def test_send_message_anon(conn, client, login, junior, senior, calls):
    rid = ask(conn, junior, senior, None, anon=True, status="accepted")
    client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "글"})
    login(senior)
    client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "답"})
    # notify에 넘기는 이름에도 익명으로 보낸 사람이 없다(10절 '익명')
    assert [c[4:6] for c in calls] == [("익명 후배", True), ("박선배", True)]


@pytest.mark.parametrize("text", ["", "   ", pytest.param("가" * 1001, id="1001자"), pytest.param("글" + chr(0), id="NUL")])
def test_send_message_bad_text(conn, client, junior, senior, calls, text):
    rid = ask(conn, junior, senior, None, status="accepted")
    assert client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": text}).status_code == 422
    assert client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "가" * 1000}).status_code == 201


@pytest.mark.parametrize(
    "values",
    [
        {},  # 대기 중
        {"status": "declined"},
        {"status": "declined", "silent": True},
        {"status": "accepted", "to_state": "left"},
        {"status": "accepted", "to_state": "blocked"},
        {"status": "accepted", "to_state": "withdrawn"},
    ],
)
def test_send_message_room_closed(conn, client, junior, senior, calls, values):
    rid = ask(conn, junior, None if values.get("to_state") == "withdrawn" else senior, None, **values)
    say(conn, rid, "from", QUESTION)
    error(client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "글"}), 409, "room_closed")
    assert conn.scalar(select(chat_messages.c.id).where(chat_messages.c.request_id == rid, chat_messages.c.text == "글")) is None
    assert calls == []


def test_pending_receiver_cannot_send(conn, client, login, junior, senior, calls):
    rid = ask(conn, junior, senior, None)
    login(senior)
    error(client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "글"}), 409, "room_closed")  # 대기 중에는 받은 쪽도 못 보낸다(4-4절)


def test_send_message_pushes(conn, client, login, junior, senior, sent, fake_clock):
    # 글 휴대폰 알림은 확정·응답 뒤 BackgroundTasks가 보낸다. 상대가 그 대화방을 보고 있으면 보내지 않는다(S46 'S56에서 넘김')
    rid = ask(conn, junior, senior, None, status="accepted")
    push.save(conn, senior, FCM, **KEYS)
    client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "첫 글"})
    note = {"title": "김후배 님이 메시지를 보냈어요", "body": "첫 글", "path": f"chat/{rid}", "tag": f"chat:{rid}"}
    assert sent_to(sent) == [(FCM, note)]
    login(senior)
    get_room(client, rid)  # 선배가 대화방을 연다
    login(junior)
    client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "둘째 글"})
    assert len(sent.calls) == 1


def test_chat_list_room_without_messages(conn, client, junior, senior, fake_clock):
    # 운영팀이 글을 지웠거나(5절 3번) 탈퇴 때 숨긴 글을 옮겨(4-10절) 글이 없는 방이 있어도 목록이 열린다
    ask(conn, junior, senior, None)
    want = {"text": "", "mine": False, "hidden": True, "at": "2026-10-26T09:00:00+09:00"}
    assert [r["last"] for r in client.get("/api/chat").json()["sent"]] == [want]


def act(client, rid, action):
    """대화방 동작(6-17절). 일곱 동작 모두 쿼리 `me_id`를 받는다."""
    return client.post(f"/api/chat/{rid}/{action}", params={"me_id": logged_in_id()})


def test_chat_list_accepted_room_on_top(conn, client, login, junior, senior, fake_clock):
    # 수락은 글을 만들지 않는다. 오래된 요청을 수락해도 두 쪽 목록에서 수락한 시각으로 맨 위에 온다
    old = ask(conn, junior, senior, None)
    say(conn, old, "from")
    room = ask(conn, person(conn, 3), senior, None, status="accepted")
    say(conn, room, "from", minutes=1)
    waiting = ask(conn, person(conn, 4), senior, None)
    say(conn, waiting, "from", minutes=2)
    fake_clock.now += timedelta(minutes=10)
    login(senior)
    assert act(client, old, "accept").status_code == 200

    def times():
        body = client.get("/api/chat").json()
        return [(r["id"], r["last"]["at"]) for r in body["rooms"]], [(r["id"], r["last"]["at"]) for r in body["received"]]

    # 전체 탭은 `last.at`으로 받은 요청과 합치므로 이 값이 수락 시각이어야 맨 위다. 받은 요청의 시각은 그대로다
    accepted_at = "2026-10-26T09:10:00+09:00"
    assert times() == ([(old, accepted_at), (room, "2026-10-26T09:01:00+09:00")], [(waiting, "2026-10-26T09:02:00+09:00")])
    login(junior)
    assert [r["id"] for r in client.get("/api/chat").json()["rooms"]] == [old]
    # 수락 뒤에 글이 오면 다시 마지막 글 시각이다
    say(conn, room, "to", minutes=1)
    login(senior)
    assert times()[0] == [(room, "2026-10-26T09:11:00+09:00"), (old, accepted_at)]


def room_row(conn, rid):
    return conn.execute(select(chat_requests).where(chat_requests.c.id == rid)).first()


def test_accept(conn, client, login, junior, senior, make, sent, fake_clock):
    # 수락하면 6-15절 방을 주고, 확정 뒤 보낸 후배에게 '대화 요청 수락' 휴대폰 알림이 간다(S47 'S56에서 넘김')
    pid = make(title="s47 현장실습")
    rid = ask(conn, junior, senior, pid)
    q = say(conn, rid, "from", QUESTION)
    push.save(conn, junior, FCM, **KEYS)
    login(senior)
    got = act(client, rid, "accept")
    body = got.json()
    assert got.status_code == 200
    assert (body["id"], body["asker"], body["status"], body["ended"], body["can_thank"]) == (rid, False, "accepted", None, False)
    assert [m["id"] for m in body["messages"]] == [q]
    r = room_row(conn, rid)
    assert (r.status, r.decided_at) == ("accepted", fake_clock.now)  # 알림함의 '수락' 시각이다(S47 'S46에서 넘김')
    note = {"title": "박선배 선배가 대화 요청을 수락했어요", "body": "s47 현장실습 · 곧 답변이 올 거예요", "path": f"chat/{rid}", "tag": f"chat:{rid}"}
    assert sent_to(sent) == [(FCM, note)]
    error(act(client, rid, "accept"), 409, "not_pending")  # 이미 처리됨
    error(act(client, rid, "decline"), 409, "not_pending")
    assert len(sent.calls) == 1


def test_decline_and_undo(conn, client, login, junior, senior, fake_clock):
    rid = ask(conn, junior, senior, None)
    say(conn, rid, "from", QUESTION)
    login(senior)
    got = act(client, rid, "decline")
    assert (got.status_code, got.json()) == (200, {"status": "declined"})
    # 거절한 받은 요청은 어디에도 없고(3-10절) 보낸 쪽에는 미수락이다(10절 '거절')
    assert client.get("/api/chat").json()["received"] == []
    error(get_room(client, rid), 404, "room_not_found")
    login(junior)
    assert [(r["id"], r["status"]) for r in client.get("/api/chat").json()["sent"]] == [(rid, "declined")]
    login(senior)
    fake_clock.now += timedelta(seconds=59)
    got = act(client, rid, "undo-decline")
    assert (got.status_code, got.json()) == (200, {"status": "pending"})  # 60초 안이면 대기 중으로 되돌린다
    assert [r["id"] for r in client.get("/api/chat").json()["received"]] == [rid]
    assert act(client, rid, "undo-decline").json() == {"status": "pending"}  # 두 번 눌러도 대기 중이다(AI가 정함)
    assert (room_row(conn, rid).status, room_row(conn, rid).decided_at) == ("pending", None)
    act(client, rid, "decline")
    fake_clock.now += timedelta(seconds=60)
    error(act(client, rid, "undo-decline"), 409, "too_late")
    error(act(client, rid, "accept"), 409, "not_pending")
    assert room_row(conn, rid).status == "declined"


@pytest.mark.parametrize("action", ["accept", "decline", "undo-decline", "thanks", "leave", "report"])
def test_actions_room_not_found(conn, client, junior, senior, action):
    other = person(conn, 3, name="이후배")
    rooms = [
        ask(conn, other, senior, None, status="accepted"),  # 남의 방
        ask(conn, junior, senior, None, status="accepted", from_state="left"),  # 내가 나간 방
        ask(conn, senior, junior, None, status="declined", silent=True),  # 차단당한 사람이 보낸 요청
    ]
    for rid in rooms:
        say(conn, rid, "to")
    for rid in [*rooms, 2**62]:
        error(act(client, rid, action), 404, "room_not_found")
    assert act(client, 2**63, action).status_code == 422  # bigint 밖은 500이 아니라 422
    assert conn.scalar(select(func.count()).where(reports.c.reporter_id == junior)) == 0


def test_actions_for_one_side(conn, client, login, junior, senior):
    # 수락·거절·되돌리기는 받은 쪽만, 도움이 됐어요는 보낸 쪽만 된다. 다른 쪽이 부르면 404다(6-17절)
    pending = ask(conn, junior, senior, None)
    accepted = ask(conn, junior, senior, None, status="accepted")
    say(conn, accepted, "to", "답")
    for action in ("accept", "decline", "undo-decline"):
        error(act(client, pending, action), 404, "room_not_found")
    login(senior)
    error(act(client, accepted, "thanks"), 404, "room_not_found")
    assert (room_row(conn, pending).status, room_row(conn, accepted).thanked_at) == ("pending", None)


def test_thanks(conn, client, junior, senior, fake_clock):
    rid = ask(conn, junior, senior, None, status="accepted")
    say(conn, rid, "from", QUESTION)
    say(conn, rid, "to", "답", minutes=1)
    got = act(client, rid, "thanks")
    assert (got.status_code, got.json()) == (200, {"thanked": True})
    assert room_row(conn, rid).thanked_at == fake_clock.now
    error(act(client, rid, "thanks"), 409, "cannot_thank")  # 대화마다 한 번(10절 '도움이 됐어요(대화)')


@pytest.mark.parametrize(
    ("values", "last"),
    [
        ({"status": "pending"}, "to"),  # 수락 전
        ({}, "from"),  # 마지막 글이 내 글
        ({"to_state": "left"}, "to"),  # 상대가 나갔다
        ({"to_state": "blocked"}, "to"),
        ({"to_state": "withdrawn"}, "to"),
    ],
)
def test_cannot_thank(conn, client, junior, senior, values, last):
    rid = ask(conn, junior, None if values.get("to_state") == "withdrawn" else senior, None, **{"status": "accepted"} | values)
    say(conn, rid, "to", "답")
    say(conn, rid, last, "글", minutes=1)
    error(act(client, rid, "thanks"), 409, "cannot_thank")
    assert room_row(conn, rid).thanked_at is None


def test_leave_and_delete(conn, client, login, junior, senior, sent):
    rid = ask(conn, junior, senior, None, status="accepted")
    say(conn, rid, "from", QUESTION)
    login(senior)
    client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "답"})  # 후배에게 새 메시지 알림 줄이 생긴다
    get_room(client, rid)  # 선배의 보는 중 줄이 생긴다
    login(junior)
    got = act(client, rid, "leave")
    assert (got.status_code, got.content) == (204, b"")
    assert room_row(conn, rid).from_state == "left"
    error(get_room(client, rid), 404, "room_not_found")  # 나간 쪽에는 어디에도 없다(4-4절)
    assert client.get("/api/chat").json()["rooms"] == []
    login(senior)
    assert get_room(client, rid).json()["ended"] == "left"  # 상대의 대화방은 남는다
    assert act(client, rid, "leave").status_code == 204
    # 두 쪽이 다 나가면 방과 글이 DB에 없다(10절 '나가기와 지우기')
    assert room_row(conn, rid) is None
    assert conn.scalar(select(func.count()).where(chat_messages.c.request_id == rid)) == 0


@pytest.mark.parametrize("state", ["left", "blocked", "withdrawn"])
def test_leave_after_peer_ended(conn, client, junior, senior, state):
    # 상대가 나갔거나 차단했거나 탈퇴했으면 내가 나갈 때 두 쪽이 다 차서 지운다(4-4절 '지우기')
    rid = ask(conn, junior, None if state == "withdrawn" else senior, None, status="accepted", to_state=state)
    say(conn, rid, "from", QUESTION)
    assert act(client, rid, "leave").status_code == 204
    assert room_row(conn, rid) is None


@pytest.mark.parametrize("values", [{}, {"status": "declined"}, {"status": "declined", "silent": True}])
def test_leave_not_allowed(conn, client, login, junior, senior, make, values):
    # 대기 중·미수락 방은 나갈 수 없고 같은 건으로 다시 요청할 수도 없다. 나갈 수 있으면 차단당한 사람이
    # 나가고 다시 요청하기를 되풀이해 선배의 수락률을 깎는다(S47 'S50 보안 재리뷰에서 넘김')
    pid = make()
    pick(conn, senior, pid)
    rid = ask(conn, junior, senior, pid, **values)
    error(act(client, rid, "leave"), 409, "not_allowed")
    error(send(client, senior, pid), 409, "already_requested")
    if not values:
        login(senior)
        error(act(client, rid, "leave"), 409, "not_allowed")  # 받은 대기 중 요청
    assert (room_row(conn, rid).from_state, room_row(conn, rid).to_state) == (None, None)


@pytest.fixture
def mails(monkeypatch):
    got = []
    monkeypatch.setattr(mail, "send_team", lambda subject, body: got.append((subject, body)))
    return got


def test_report(conn, client, junior, senior, mails):
    rid = ask(conn, junior, senior, None, status="accepted")
    say(conn, rid, "to", "신고할 글")
    for _ in range(2):
        got = act(client, rid, "report")
        assert (got.status_code, got.content) == (204, b"")
    # 같은 사람의 두 번째 신고는 줄·메일을 더 만들지 않고, 메일에는 번호뿐이다(4-9절, 10절 '신고')
    [row] = conn.execute(select(reports).where(reports.c.reporter_id == junior)).all()
    assert (row.kind, row.review_id, row.request_id, row.done_at) == ("chat", None, rid, None)
    assert mails == [(f"[Konnect] 대화 {rid}번 신고 접수", f"신고 번호 {row.id}. 내용은 DB에서 확인해 주세요.")]


def report_with(client, rid, reason, detail="", me_id=None):
    """사유를 싣는 신고(v2-1106 11-3절). 쿼리 me_id는 옛 화면과 같고 본문에도 싣는다."""
    me = logged_in_id()
    body = {"me_id": me if me_id is None else me_id, "reason": reason, "detail": detail}
    return client.post(f"/api/chat/{rid}/report", params={"me_id": me}, json=body)


def reasons(conn, reporter):
    return conn.execute(select(reports.c.reason, reports.c.detail).where(reports.c.reporter_id == reporter)).all()


@pytest.mark.parametrize(("reason", "detail", "saved"), [
    *[(x, "", None) for x in ("abuse", "harass", "spam", "privacy", "fraud")],
    ("other", "가", "가"), ("other", "가" * 300, "가" * 300), ("other", " 돈을 보내 달래요 ", "돈을 보내 달래요"),
], ids=["abuse", "harass", "spam", "privacy", "fraud", "other-1", "other-300", "other-strip"])
def test_report_reason(conn, client, junior, senior, mails, reason, detail, saved):
    rid = ask(conn, junior, senior, None, status="accepted")
    got = report_with(client, rid, reason, detail)
    assert (got.status_code, got.content) == (204, b"")
    assert reasons(conn, junior) == [(reason, saved)]
    # 메일 제목·본문은 지금처럼 번호뿐이고 사유도 내용도 없다. 운영팀은 DB에서 본다(11-3절)
    [report_id] = conn.scalars(select(reports.c.id).where(reports.c.reporter_id == junior)).all()
    assert mails == [(f"[Konnect] 대화 {rid}번 신고 접수", f"신고 번호 {report_id}. 내용은 DB에서 확인해 주세요.")]


@pytest.mark.parametrize("body", [
    {"reason": "other", "detail": ""},
    {"reason": "other", "detail": "   "},  # 공백만은 빈 내용
    {"reason": "other"},
    {"reason": "other", "detail": "가" * 301},
    {"reason": "other", "detail": "가\x00"},  # NUL은 PostgreSQL이 받지 않아 500이 된다
    {"reason": "spam", "detail": "가"},  # 기타가 아니면 내용은 빈 값이어야 한다
    {"reason": "bad"},
    {"reason": ""},
    {"reason": None},
    {"detail": "가"},
    {"reason": "spam", "detail": "", "extra": 1},
])
def test_report_bad_reason_is_422(conn, client, junior, senior, mails, body):
    rid = ask(conn, junior, senior, None, status="accepted")
    got = client.post(f"/api/chat/{rid}/report", params={"me_id": junior}, json={"me_id": junior} | body)
    assert got.status_code == 422
    assert (reasons(conn, junior), mails) == ([], [])


def test_report_without_body_has_no_reason(conn, client, junior, senior, mails):
    # 배포 전에 열어 둔 옛 탭은 본문 없이 쿼리 me_id만 싣는다. 지금처럼 사유 없이 접수한다(11-3절)
    rid = ask(conn, junior, senior, None, status="accepted")
    assert act(client, rid, "report").status_code == 204
    assert (reasons(conn, junior), len(mails)) == ([(None, None)], 1)


def test_report_again_keeps_first_reason(conn, client, junior, senior, mails):
    # 처리 전에 또 신고하면 줄·메일을 더 만들지 않고 처음 사유가 남는다(11-3절)
    rid = ask(conn, junior, senior, None, status="accepted")
    assert report_with(client, rid, "spam").status_code == 204
    assert report_with(client, rid, "other", "다시 신고").status_code == 204
    assert act(client, rid, "report").status_code == 204
    assert (reasons(conn, junior), len(mails)) == ([("spam", None)], 1)


def test_report_body_other_account_is_409(conn, client, junior, senior, mails):
    # 본문의 me_id도 세션의 사용자와 같아야 한다. 다르면 아무것도 넣거나 알리지 않는다
    rid = ask(conn, junior, senior, None, status="accepted")
    error(report_with(client, rid, "spam", me_id=senior), 409, "account_changed")
    assert (reasons(conn, junior), mails) == ([], [])


PURGE = (  # 운영팀이 처리 끝남을 적은 뒤 돌리는 5절 문장
    "DELETE FROM chat_requests r WHERE r.from_state IS NOT NULL AND (r.to_state IS NOT NULL OR "
    "(r.status = 'declined' AND (r.decided_at IS NULL OR r.decided_at <= now() - interval '60 seconds'))) "
    "AND NOT EXISTS (SELECT 1 FROM reports p WHERE p.request_id = r.id AND p.done_at IS NULL);"
)


def test_reported_room_is_kept(conn, client, login, junior, senior, mails):
    rid = ask(conn, junior, senior, None, status="accepted")
    say(conn, rid, "from", QUESTION)
    act(client, rid, "report")
    act(client, rid, "leave")
    login(senior)
    act(client, rid, "leave")
    # 처리 전 신고가 있으면 두었다가(DEC-208), 처리 끝남을 적고 5절 문장을 돌리면 없다(10절 '나가기와 지우기')
    assert (room_row(conn, rid).from_state, room_row(conn, rid).to_state) == ("left", "left")
    conn.execute(reports.update().where(reports.c.request_id == rid).values(done_at=clock.now()))
    conn.execute(text(PURGE))
    assert room_row(conn, rid) is None
    assert conn.scalar(select(reports.c.request_id).where(reports.c.reporter_id == junior)) is None  # 신고 줄은 남는다


def test_purge_keeps_and_drops(conn, junior, senior):
    assert PURGE in (Path(__file__).parents[2] / "docs/planning/spec/community.md").read_text(encoding="utf-8")  # 명세와 같은 문장
    # 5절 문장의 WHERE를 갈래마다 본다. 틀리면 운영 DB에서 남길 방을 지우거나, 거절을 60초 안에 지워 차단이 드러난다
    db_now = conn.scalar(text("SELECT now()"))  # 문장의 now()와 같은 거래 시각. 가짜 시계가 아니다
    room = lambda **values: ask(conn, junior, senior, None, **values)  # noqa: E731
    declined = {"status": "declined", "from_state": "left", "to_state": None}
    rooms = {
        "한쪽만 나감": room(status="accepted", from_state="left", to_state=None),
        "받은 쪽만 나감": room(status="accepted", from_state=None, to_state="left"),
        "처리 전 신고": room(status="accepted", from_state="left", to_state="left"),
        "거절 59초": room(**declined, decided_at=db_now - timedelta(seconds=59)),
        "거절, 보낸 쪽은 아직 미수락으로 봄": room(status="declined", from_state=None, to_state=None, decided_at=db_now - timedelta(days=1)),
        "두 쪽 나감": room(status="accepted", from_state="left", to_state="left"),
        "거절 60초": room(**declined, decided_at=db_now - timedelta(seconds=60)),  # 되돌리기는 60초에 닫힌다(undo_decline)
        "거절 61초": room(**declined, decided_at=db_now - timedelta(seconds=61)),
        "거절 시각 없음": room(**declined, decided_at=None),
    }
    conn.execute(reports.insert().values(kind="chat", request_id=rooms["처리 전 신고"], reporter_id=junior, created_at=clock.now()))
    conn.execute(text(PURGE))
    alive = set(conn.scalars(select(chat_requests.c.id).where(chat_requests.c.id.in_(rooms.values()))))
    assert {name for name, rid in rooms.items() if rid in alive} == {"한쪽만 나감", "받은 쪽만 나감", "처리 전 신고", "거절 59초", "거절, 보낸 쪽은 아직 미수락으로 봄"}


def blocks(conn, user_id):
    c = chat_blocks.c
    return conn.execute(select(c.blocked_id, c.anon_only).where(c.user_id == user_id)).all()


def test_block_person(conn, client, login, junior, senior, make, calls, fake_clock):
    # 실명 방에서 한 차단은 사람 단위다. 두 사람 사이의 실명 방은 차단한 쪽에서 사라지고 상대에게는 나간 것과 같다.
    # 상대가 보낸 실명 대기 중 요청은 지우지 않고 숨긴 요청으로 바꾸고, 미수락과 익명 요청·방은 그대로다
    # (4-4절, 12절 질문 3, S48 '10/22 사용자 정함'). 지우거나 되돌리면 상대 화면에서 차단이 드러난다
    pids = [make(), make()]
    for pid in pids:
        pick(conn, senior, pid)
    rooms = {
        "clicked": ask(conn, junior, senior, None, status="accepted"),
        "other": ask(conn, junior, senior, pids[0], status="accepted"),
        "pending": ask(conn, junior, senior, None),
        "declined": ask(conn, junior, senior, None, status="declined"),
        "anon_pending": ask(conn, junior, senior, None, anon=True),
        "anon_room": ask(conn, junior, senior, None, anon=True, status="accepted"),
    }
    login(senior)
    got = act(client, rooms["clicked"], "block")
    assert (got.status_code, got.content) == (204, b"")
    assert blocks(conn, senior) == [(junior, False)]
    mine = client.get("/api/chat").json()
    assert ([r["id"] for r in mine["rooms"]], [r["id"] for r in mine["received"]]) == ([rooms["anon_room"]], [rooms["anon_pending"]])
    assert [a["request_id"] for a in chat_alert_items(conn, senior, [])["asks"]] == [rooms["anon_pending"]]  # 알림함
    rows = {k: room_row(conn, rid) for k, rid in rooms.items()}
    assert {k: (r.status, r.silent, r.from_state, r.to_state) for k, r in rows.items()} == {
        "clicked": ("accepted", False, None, "blocked"),
        "other": ("accepted", False, None, "blocked"),
        "pending": ("declined", True, None, None),
        "declined": ("declined", False, None, None),  # ① 미수락은 그대로
        "anon_pending": ("pending", False, None, None),
        "anon_room": ("accepted", False, None, None),
    }
    login(junior)
    theirs = client.get("/api/chat").json()
    assert {r["id"]: r["ended"] for r in theirs["rooms"]} == {rooms["clicked"]: "left", rooms["other"]: "left", rooms["anon_room"]: None}
    # 숨긴 요청은 처음 24시간 대기 중으로 보인다(12절 질문 4)
    assert {r["id"]: r["status"] for r in theirs["sent"]} == {rooms["pending"]: "pending", rooms["declined"]: "declined", rooms["anon_pending"]: "pending"}
    # 보낸 지 24시간 뒤에는 미수락으로 보이고, 차단한 쪽 수락률에 그때부터 거절로 센다(4-4·4-5절)
    fake_clock.now += timedelta(hours=24)
    assert {r["id"]: r["status"] for r in client.get("/api/chat").json()["sent"]}[rooms["pending"]] == "declined"
    assert resp(conn, [senior])[senior]["accept_rate"] == 60  # 수락 셋(실명 둘, 익명 하나)과 거절 둘(미수락, 숨긴 요청)
    # 그 뒤 차단당한 사람의 요청은 실명·익명 모두 숨긴 요청이고 알림을 부르지 않는다(10절 '차단')
    assert send(client, senior, pids[0]).json()["status"] == "pending"
    assert send(client, senior, pids[1], anon=True).json()["status"] == "pending"
    c = chat_requests.c
    assert conn.scalars(select(c.silent).where(c.program_id.in_(pids), c.status != "accepted")).all() == [True, True]
    assert calls == []


def test_block_from_my_request(conn, client, login, junior, sent, fake_clock):
    # 내가 보낸 요청의 방(익명이어도)에서 한 차단도 사람 단위다. 내가 보낸 실명 대기 중 요청은 내 쪽만 닫는다. 상대에게는
    # 받은 대기 중 요청으로 남고(나감이 아니다) 수락률에 들지 않으며, 수락해도 나에게 알리지 않는다(S48 ②, 10/22 사용자 정함).
    # 거절된 요청은 두 사람 모두에게 보이지 않게 되어 줄째 지운다. 다만 거절한 지 60초 안이면 상대가 되돌릴 수 있게 두고,
    # 차단 뒤 상대가 거절해도 지우지 않는다. 되돌리기가 실패하면 차단이 드러난다(4-4절 '지우기', S48 재리뷰 10/22 사용자 정함)
    peer = person(conn, 3, name="이후배")
    clicked = ask(conn, junior, peer, None, anon=True, status="accepted")
    pending, later = ask(conn, junior, peer, None), ask(conn, junior, peer, None)
    old = ask(conn, junior, peer, None, status="declined", decided_at=fake_clock.now - timedelta(seconds=60))
    recent = ask(conn, junior, peer, None, status="declined", decided_at=fake_clock.now - timedelta(seconds=59))
    anon = ask(conn, junior, peer, None, anon=True)  # 내가 그 사람에게 보낸 다른 익명 요청은 그대로다(12절 질문 3)
    say(conn, pending, "from", QUESTION)
    push.save(conn, junior, FCM, **KEYS)
    assert act(client, clicked, "block").status_code == 204
    assert blocks(conn, junior) == [(peer, False)]
    mine = client.get("/api/chat").json()
    assert (mine["rooms"], mine["received"], [r["id"] for r in mine["sent"]]) == ([], [], [anon])
    assert [room_row(conn, i).from_state for i in (pending, later, recent)] == ["blocked"] * 3
    assert room_row(conn, old) is None
    login(peer)
    assert act(client, recent, "undo-decline").json() == {"status": "pending"}  # 거절한 지 60초 안이면 평소처럼 되돌린다
    assert {r["id"]: r["ended"] for r in client.get("/api/chat").json()["received"]} == {pending: None, later: None, recent: None, anon: None}
    assert get_room(client, pending).json()["ended"] is None
    fake_clock.now += timedelta(hours=25)
    assert resp(conn, [peer])[peer]["accept_rate"] == 100  # 수락 하나뿐이다. 대기 중 요청은 세지 않는다
    got = act(client, pending, "accept")
    assert (got.status_code, got.json()["ended"]) == (200, "left")  # 상대가 나간 방과 같다
    assert sent.calls == []
    act(client, later, "decline")
    assert act(client, later, "undo-decline").json() == {"status": "pending"}


def test_block_anon_room(conn, client, login, junior, senior, make, calls):
    # 익명으로 온 질문의 방에서 한 차단은 그 방에만 적용한다. 같은 사람의 실명 방은 그대로이고, 그 방이 지워져도
    # 차단은 남아 그 사람의 뒤 익명 요청만 숨긴 요청이다(4-4절, 10절 '차단')
    pid = make()
    pick(conn, senior, pid)
    anon = ask(conn, junior, senior, None, anon=True, status="accepted")
    real = ask(conn, junior, senior, make(), status="accepted")
    login(senior)
    assert act(client, anon, "block").status_code == 204
    assert blocks(conn, senior) == [(junior, True)]
    assert [r["id"] for r in client.get("/api/chat").json()["rooms"]] == [real]
    login(junior)
    assert {r["id"]: r["ended"] for r in client.get("/api/chat").json()["rooms"]} == {anon: "left", real: None}
    act(client, anon, "leave")
    assert room_row(conn, anon) is None
    send(client, senior, None, anon=True)
    send(client, senior, pid)
    c = chat_requests.c
    query = select(c.anon, c.silent).where(c.from_user == junior, c.status != "accepted").order_by(c.id)
    assert conn.execute(query).all() == [(True, True), (False, False)]
    assert [call[0] for call in calls] == ["request_received"]


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"status": "declined"},
        {"status": "declined", "silent": True},
        {"status": "accepted", "to_state": "left"},
        {"status": "accepted", "to_state": "blocked"},
        {"status": "accepted", "to_state": "withdrawn"},
        {"status": "accepted", "to_state": None},  # 탈퇴 표시 없이 상대 번호만 빈 방도 500이 아니다(S48 재리뷰)
    ],
)
def test_block_not_allowed(conn, client, login, junior, senior, values):
    # 대기 중·미수락 방은 차단할 수 없다(6-17절). 끝난 방(상대가 나감·탈퇴·나를 차단)도 메뉴에 차단이 없다(DIFF-046, AI가 정함)
    gone = values.get("to_state", "") in (None, "withdrawn")  # 상대가 탈퇴한 방
    rid = ask(conn, junior, None if gone else senior, None, **values)
    error(act(client, rid, "block"), 409, "not_allowed")
    error(act(client, ask(conn, person(conn, 3), senior, None, status="accepted"), "block"), 404, "room_not_found")  # 남의 방
    if not values:
        login(senior)
        error(act(client, rid, "block"), 409, "not_allowed")  # 받은 대기 중 요청
    assert blocks(conn, junior) + blocks(conn, senior) == []
    assert (room_row(conn, rid).from_state, room_row(conn, rid).to_state) == (None, values.get("to_state"))


@pytest.mark.parametrize("reported", [False, True])
def test_block_deletes_unseen_rooms(conn, client, login, junior, senior, mails, reported):
    # 차단으로 두 사람 모두에게 보이지 않게 된 방은 방과 글을 지운다: 상대가 이미 나간 실명 방, 내가 보낸 거절된 요청(받은 쪽에는
    # 거절한 요청이 어디에도 없다, 3-10절). 처리 전 신고가 있으면 둔다(4-4절 '지우기', S47과 같다, S48 리뷰 10/22 사용자 정함)
    rid = ask(conn, junior, senior, None, status="accepted")
    ended = ask(conn, junior, senior, None, status="accepted", from_state="left")
    refused = ask(conn, senior, junior, None, status="declined", decided_at=clock.now() - timedelta(minutes=2))
    say(conn, ended, "from", QUESTION)
    login(senior)
    if reported:
        for i in (ended, refused):
            act(client, i, "report")
    assert act(client, rid, "block").status_code == 204
    if reported:
        assert [(room_row(conn, i).from_state, room_row(conn, i).to_state) for i in (ended, refused)] == [("left", "blocked"), ("blocked", None)]
    else:
        assert (room_row(conn, ended), room_row(conn, refused)) == (None, None)


def test_no_undo_after_block(conn, client, login, junior, senior):
    # 거절한 뒤 그 사람을 차단했으면 실명 요청의 거절은 되돌릴 수 없다. 되돌리면 차단한 사람과의 실명 방이 다시 열린다(S48 리뷰).
    # 익명 요청은 사람 단위 차단이 건드리지 않으므로 되돌릴 수 있다(12절 질문 3)
    real, anon = ask(conn, junior, senior, None), ask(conn, junior, senior, None, anon=True)
    rid = ask(conn, junior, senior, None, status="accepted")
    login(senior)
    for i in (real, anon):
        act(client, i, "decline")
    assert act(client, rid, "block").status_code == 204
    error(act(client, real, "undo-decline"), 409, "too_late")
    assert act(client, anon, "undo-decline").json() == {"status": "pending"}


def test_block_keeps_rank(conn, client, login, junior, senior, make, fake_clock):
    # 학회별 랭킹에는 서로의 점수가 그대로 든다(4-4절, 10절 '차단', v2-1106 3-2절)
    for uid, society in ((junior, "ITIS"), (senior, "SITA")):
        conn.execute(update(users).where(users.c.id == uid).values(onboarded_at=fake_clock.now, society=society))
        done(conn, uid, make(), at=fake_clock.now - timedelta(days=1))
    rid = ask(conn, junior, senior, None, status="accepted")
    assert act(client, rid, "block").status_code == 204

    def scores():
        return {s["name"]: s["score"] for s in client.get("/api/rank").json()["societies"] if s["score"]}

    assert scores() == {"ITIS": 15, "SITA": 15}
    login(senior)
    assert scores() == {"ITIS": 15, "SITA": 15}


# me_id(6-13·6-16절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 보내기가 새 계정의 이름으로 나가지 않는다.
# 계정 확인이 다른 모든 검사(400 self, 404, 409 room_closed)보다 먼저이고, 아무것도 저장하거나 알리지 않는다.
def test_send_other_account_is_409_and_saves_nothing(conn, client, junior, senior, make, calls):
    pid = make()
    pick(conn, senior, pid)
    for to_user in (senior, junior):  # 자기에게 보내는 요청(400 self)도 409가 먼저다
        body = {"me_id": senior, "to_user": to_user, "program_id": pid, "anon": False, "question": QUESTION}
        error(client.post("/api/chat", json=body), 409, "account_changed")
    assert conn.scalar(select(func.count()).select_from(chat_requests).where(chat_requests.c.from_user == junior)) == 0
    assert calls == []


def test_send_message_other_account_is_409_and_saves_nothing(conn, client, junior, senior, calls):
    accepted = ask(conn, junior, senior, None, status="accepted")
    pending = ask(conn, junior, senior, None)  # 닫힌 방(409 room_closed)
    for rid in (accepted, pending, 2**62):  # 없는 방(404)도 account_changed가 먼저다
        error(client.post(f"/api/chat/{rid}/messages", json={"me_id": senior, "text": "글"}), 409, "account_changed")
    assert conn.scalar(select(func.count()).select_from(chat_messages).where(chat_messages.c.text == "글")) == 0
    assert calls == []


# strict라서 자기 번호와 같은 실수·글자도 422다(strict가 없으면 5.0이 5로 바뀐다).
@pytest.mark.parametrize("kind", ["missing", "null", "text", "true", "float", "same_float"])
def test_send_me_id_must_be_int(conn, client, junior, senior, make, calls, kind):
    pid = make()
    pick(conn, senior, pid)
    rid = ask(conn, junior, senior, None, status="accepted")
    me_ids = {"null": None, "text": str(junior), "true": True, "float": junior + 0.5, "same_float": float(junior)}
    me = {} if kind == "missing" else {"me_id": me_ids[kind]}
    asking = {"to_user": senior, "program_id": pid, "anon": False, "question": QUESTION}
    for url, body in (("/api/chat", asking), (f"/api/chat/{rid}/messages", {"text": "글"})):
        assert client.post(url, json=body | me).status_code == 422
    assert conn.scalar(select(func.count()).select_from(chat_requests).where(chat_requests.c.from_user == junior)) == 1  # 시험이 만든 방뿐
    assert conn.scalar(select(func.count()).select_from(chat_messages).where(chat_messages.c.text == "글")) == 0
    assert calls == []


def test_send_needs_login_even_without_me_id(client, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    asking = {"to_user": 1, "program_id": None, "anon": False, "question": QUESTION}
    for url, body in (("/api/chat", asking), ("/api/chat/1/messages", {"text": "글"})):
        r = client.post(url, json=body)
        assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


# me_id(6-17절). 본문이 없는 대화방 동작은 쿼리로 받는다. 같은 방에 있는 두 계정에서 옛 탭의 요청이 새 계정으로 처리되지 않는다.
# 계정 확인이 방 확인(404, 409 not_allowed 등)보다 먼저이고, 아무것도 바꾸거나 알리지 않는다.
ME_ID_ACTIONS = ["accept", "decline", "undo-decline", "thanks", "leave", "block", "report"]


@pytest.mark.parametrize("action", ME_ID_ACTIONS)
def test_action_other_account_is_409_and_changes_nothing(conn, client, junior, senior, mails, action):
    accepted = ask(conn, junior, senior, None, status="accepted")
    say(conn, accepted, "to", "답")
    pending = ask(conn, junior, senior, None)  # 나가기·차단은 409 not_allowed인 방
    for rid in (accepted, pending, 2**62):  # 막힌 방(409 not_allowed)·없는 방(404)도 account_changed가 먼저다
        error(client.post(f"/api/chat/{rid}/{action}", params={"me_id": senior}), 409, "account_changed")
    assert [(r.from_state, r.to_state) for r in (room_row(conn, accepted), room_row(conn, pending))] == [(None, None)] * 2
    assert blocks(conn, junior) + blocks(conn, senior) == []
    assert conn.scalar(select(func.count()).select_from(reports)) == 0
    assert mails == []


# 새 계정이 그 방의 실제 상대여도(옛 탭의 3초 묻기가 새 계정 시점의 방을 받아 버튼이 나타난다, 10/29 리뷰) 번호가 다르면 통과하지 못한다.
# 같은 요청을 맞는 번호로 보내면 통과하므로 막은 것은 번호 확인이다.
def test_decide_as_real_counterpart_needs_matching_me_id(conn, client, login, junior, senior, fake_clock):
    pending = ask(conn, junior, senior, None)
    declined = ask(conn, junior, senior, None, status="declined", decided_at=fake_clock.now - timedelta(seconds=1))
    accepted = ask(conn, junior, senior, None, status="accepted")
    say(conn, accepted, "from", QUESTION)
    say(conn, accepted, "to", "답", minutes=1)
    wrong = (
        (senior, junior, pending, "accept"),
        (senior, junior, pending, "decline"),
        (senior, junior, declined, "undo-decline"),
        (junior, senior, accepted, "thanks"),
    )
    for who, other, rid, action in wrong:
        login(who)
        error(client.post(f"/api/chat/{rid}/{action}", params={"me_id": other}), 409, "account_changed")
    assert (room_row(conn, pending).status, room_row(conn, declined).status, room_row(conn, accepted).thanked_at) == ("pending", "declined", None)
    for who, rid, action in ((senior, pending, "decline"), (senior, declined, "undo-decline"), (junior, accepted, "thanks")):
        login(who)
        assert act(client, rid, action).status_code == 200


@pytest.mark.parametrize("action", ME_ID_ACTIONS)
@pytest.mark.parametrize("params", [{}, {"me_id": "text"}, {"me_id": ""}])
def test_action_me_id_must_be_int(conn, client, junior, senior, mails, action, params):
    rid = ask(conn, junior, senior, None, status="accepted")
    assert client.post(f"/api/chat/{rid}/{action}", params=params).status_code == 422  # 배포 전에 열어 둔 옛 탭
    assert (room_row(conn, rid).from_state, blocks(conn, junior), mails) == (None, [], [])
    assert conn.scalar(select(func.count()).select_from(reports)) == 0


@pytest.mark.parametrize("action", ME_ID_ACTIONS)
def test_action_needs_login_even_without_me_id(client, monkeypatch, action):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    r = client.post(f"/api/chat/1/{action}")
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


# me_id(6-15절). 방을 받을 때마다 읽은 위치와 '보는 중'을 옮기므로 읽기도 옛 탭의 묻기가 새 계정의 방에 닿지 않게 한다.
# 계정 확인이 방 확인(404)보다 먼저이고, 거절한 요청은 읽은 위치도 '보는 중'도 옮기지 않는다.
def test_room_other_account_is_409_and_reads_nothing(conn, client, login, junior, senior, viewed):
    rid = ask(conn, junior, senior, None, status="accepted")
    q = say(conn, rid, "from", QUESTION)
    a = say(conn, rid, "to", "답", minutes=1)
    for room in (rid, 2**62):  # 없는 방(404)도 account_changed가 먼저다
        error(client.get(f"/api/chat/{room}", params={"me_id": senior}), 409, "account_changed")
        error(client.get(f"/api/chat/{room}", params={"me_id": senior, "after": q}), 409, "account_changed")
    login(senior)  # 새 계정이 그 방의 실제 상대여도 번호가 다르면 통과하지 못한다
    error(client.get(f"/api/chat/{rid}", params={"me_id": junior}), 409, "account_changed")
    assert (read_ids(conn, rid), viewed) == ((None, None), [])
    assert client.get(f"/api/chat/{rid}", params={"me_id": senior}).status_code == 200  # 맞는 번호면 통과하므로 막은 것은 번호 확인이다
    assert (read_ids(conn, rid), viewed) == ((None, a), [(senior, rid)])


@pytest.mark.parametrize("params", [{}, {"me_id": "text"}, {"me_id": ""}])
def test_room_me_id_must_be_int(conn, client, junior, senior, viewed, params):
    rid = ask(conn, junior, senior, None, status="accepted")
    say(conn, rid, "to", "답")
    assert client.get(f"/api/chat/{rid}", params=params).status_code == 422  # 배포 전에 열어 둔 옛 탭
    assert (read_ids(conn, rid), viewed) == ((None, None), [])


def test_room_needs_login_even_without_me_id(client, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    r = client.get("/api/chat/1")
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


# 채용 문의(v2-1106 3-6절, server.md S65 ②): 채용 글을 올린 사람에게 보내는 대화 요청. 첫 글은 화면이 세 칸을 묶은 한 글이다(v2 3811)
JOB_QUESTION = "[해 온 것]\n학회 프로젝트 두 번\n\n[지원하고 싶은 이유]\n서비스 기획을 해 보고 싶어요"


def inquire(client, post_id, to_user, anon=False, program_id=None, question=JOB_QUESTION, me_id=None):
    body = {"me_id": logged_in_id() if me_id is None else me_id, "to_user": to_user, "program_id": program_id,
            "board_post_id": post_id, "anon": anon, "question": question}
    return client.post("/api/chat", json=body)


def post_of(conn, rid):
    return conn.scalar(select(chat_requests.c.board_post_id).where(chat_requests.c.id == rid))


def requests_to(conn, uid):
    return conn.scalar(select(func.count()).select_from(chat_requests).where(chat_requests.c.to_user == uid))


@pytest.mark.parametrize(("sender_role", "target"), [("alumni", "alumni"), ("student", "student"), ("student", "anyone")])
def test_job_inquiry(conn, client, login, calls, sender_role, target):
    # 졸업생은 졸업생 대상, 재학생은 재학생·누구나 대상 채용에 문의한다. 받는 사람은 글을 쓴 사람이다.
    # 글을 볼 수 있으면 되고, 글쓴이가 사람 프로필을 열 수 있는 사람(활동·랭킹·보낸 요청)이 아니어도 된다
    author = person(conn, 5, "alumni", name="최선배")
    sender = person(conn, 6, sender_role, name="정문의")
    job = board_post(conn, author, title="기획 인턴", target=target)
    login(sender)
    got = inquire(client, job, author, question=" " + "가" * 1500 + " ")  # 글 요청은 앞뒤 공백을 빼고 1500자까지
    rid = got.json()["id"]
    assert (got.status_code, got.json()) == (201, {"id": rid, "status": "pending"})
    assert (row(conn, rid), post_of(conn, rid)) == ((sender, author, None, False, "pending", False), job)
    m = chat_messages.c
    assert conn.scalars(select(m.text).where(m.request_id == rid)).all() == ["가" * 1500]  # 묶은 글이 첫 글
    assert calls == [("request_received", author, rid, "정문의", False, "채용 · 기획 인턴", "가" * 1500)]  # 주제는 '채용 · {제목}'


def test_job_inquiry_errors(conn, client, login, calls, fake_clock):
    author, other = person(conn, 5, "alumni", name="최선배"), person(conn, 6, "alumni", name="이선배")
    job = board_post(conn, author)
    login(author)
    error(inquire(client, job, author), 400, "self")  # 내 글
    error(inquire(client, job, other), 400, "self")
    login(person(conn, 7, name="정후배"))
    error(inquire(client, job, author, anon=True), 400, "bad_topic")  # 채용 문의는 익명이 없다
    error(inquire(client, job, author, program_id=1), 400, "bad_topic")  # 공지 주제와 같이 오지 않는다
    error(inquire(client, job, other), 400, "bad_topic")  # 받는 사람은 글쓴이다
    alumni_job = board_post(conn, author, target="alumni")
    for invisible in (
        alumni_job,  # 재학생이 볼 수 없는 채용
        board_post(conn, author, hidden_at=clock.now()),  # 숨긴 글
        board_post(conn, author, "meetup", "취미"),  # 채용이 아니다
        event(conn),  # 행사(쓴 사람 없음)
        2**62,  # 없는 글
    ):
        error(inquire(client, invisible, author), 404, "post_not_found")
    error(inquire(client, alumni_job, other), 404, "post_not_found")  # 볼 수 없는 글의 글쓴이가 받는 사람과 다른지도 드러내지 않는다
    assert inquire(client, job, author, question="가" * 1501).status_code == 422
    assert inquire(client, job, author, question=" ").status_code == 422
    assert send(client, author, None, question="가" * 501).status_code == 422  # 글 요청이 아니면 지금처럼 500자
    assert (calls, requests_to(conn, author)) == ([], 0)


def test_job_inquiry_me_id(conn, client, login, calls):
    author, student = person(conn, 5, "alumni", name="최선배"), person(conn, 7, name="정후배")
    job = board_post(conn, author)
    login(student)
    error(inquire(client, job, author, me_id=author), 409, "account_changed")
    assert (calls, requests_to(conn, author)) == ([], 0)


@pytest.mark.parametrize("values", [{}, {"status": "declined"}, {"status": "accepted"}, {"status": "declined", "silent": True}])
def test_job_inquiry_already_requested(conn, client, login, calls, values):
    author, student = person(conn, 5, "alumni", name="최선배"), person(conn, 7, name="정후배")
    job, other = board_post(conn, author), board_post(conn, author)
    ask(conn, student, author, None, board_post_id=job, **values)
    login(student)
    error(inquire(client, job, author), 409, "already_requested")
    assert inquire(client, other, author).status_code == 201  # 같은 선배의 다른 글이면 된다
    assert send(client, author, None).status_code == 201  # 기타 질문과도 따로다(내가 보낸 요청의 받는 사람이라 열 수 있다)


def test_other_question_does_not_block_job_inquiry(conn, client, login, calls):
    author, student = person(conn, 5, "alumni", name="최선배"), person(conn, 7, name="정후배")
    job = board_post(conn, author)
    ask(conn, student, author, None)  # 기타 질문 대기 중
    login(student)
    assert inquire(client, job, author).status_code == 201


@pytest.mark.parametrize("ended", [{"from_state": "left"}, {"to_state": "left"}, {"to_state": "blocked"}])
def test_job_inquiry_again_after_room_ended(conn, client, login, calls, ended):
    author, student = person(conn, 5, "alumni", name="최선배"), person(conn, 7, name="정후배")
    job = board_post(conn, author)
    old = ask(conn, student, author, None, board_post_id=job, status="accepted", **ended)
    login(student)
    got = inquire(client, job, author)
    assert got.status_code == 201 and got.json()["id"] != old


def test_job_inquiry_blocks(conn, client, login, calls):
    # 차단은 지금 규칙 그대로다: 글쓴이가 나를 차단했으면 똑같이 넣되 숨긴 요청이고, 내가 차단했으면 409다(4-4절)
    author, student = person(conn, 5, "alumni", name="최선배"), person(conn, 7, name="정후배")
    job = board_post(conn, author)
    login(student)
    block(conn, author, student)
    rid = inquire(client, job, author).json()["id"]
    assert (row(conn, rid)[4:], calls) == (("declined", True), [])
    block(conn, student, author)
    error(inquire(client, board_post(conn, author), author), 409, "blocked_by_me")


def test_job_inquiry_in_chat_list_and_room(conn, client, login, viewed):
    author, student = person(conn, 5, "alumni", name="최선배"), person(conn, 7, name="정후배")
    job = board_post(conn, author, title="기획 인턴", target="anyone")
    hidden = board_post(conn, author, title="숨긴 공고", hidden_at=clock.now())
    rid = ask(conn, student, author, None, board_post_id=job)
    say(conn, rid, "from", JOB_QUESTION)
    gone = ask(conn, student, author, None, board_post_id=hidden, status="accepted")
    say(conn, gone, "from", minutes=1)
    other = ask(conn, student, author, None, status="accepted")
    say(conn, other, "from", minutes=2)
    topic = {"id": job, "title": "기획 인턴"}
    login(student)
    got = client.get("/api/chat").json()
    # 숨긴 글은 쓴 사람을 포함해 누구에게도 보이지 않아, 글을 지운 요청처럼 기타 질문으로 보인다(3-4절, 2절 '탈퇴')
    rows = [(r["id"], r["board_post"], r["program"]) for r in got["rooms"] + got["sent"]]
    assert rows == [(other, None, None), (gone, None, None), (rid, topic, None)]
    assert get_room(client, rid).json()["board_post"] == topic
    assert get_room(client, gone).json()["board_post"] is None
    login(author)
    assert [(r["id"], r["board_post"]) for r in client.get("/api/chat").json()["received"]] == [(rid, topic)]
    assert get_room(client, rid).json()["board_post"] == topic


def test_job_inquiry_alerts(conn, client, login, sent):
    author, student = person(conn, 5, "alumni", name="최선배"), person(conn, 7, name="정후배")
    job = board_post(conn, author, title="기획 인턴")
    login(student)
    rid = inquire(client, job, author).json()["id"]
    assert [(a["title"], a["sub"]) for a in alerts.alert_list(conn, author)] == [("정후배 · 채용 · 기획 인턴", JOB_QUESTION)]  # 새 질문
    push.save(conn, student, FCM, **KEYS)
    login(author)
    assert act(client, rid, "accept").status_code == 200
    assert [n["body"] for _, n in sent_to(sent)] == ["채용 · 기획 인턴 · 곧 답변이 올 거예요"]  # 대화 연결 휴대폰 알림
    assert [a["sub"] for a in alerts.alert_list(conn, student)] == ["채용 · 기획 인턴 · 지금 대화를 시작할 수 있어요"]


def test_profile_from_job_inquiry_room(conn, client, login):
    # 내가 보낸 방에서 연 사람 프로필의 버튼은 그 방 주제(채용 글)의 건이다(6-12절). 같은 사람의 기타 질문 건과 섞지 않는다
    author, student = person(conn, 5, "alumni", name="최선배"), person(conn, 7, name="정후배")
    rid = ask(conn, student, author, None, board_post_id=board_post(conn, author), status="accepted")
    login(student)
    got = client.get(f"/api/people/{author}", params={"request_id": rid}).json()
    assert (got["connected"], got["button"]) == (True, {"kind": "chat", "request_id": rid})


# 대화방 링크·사진 보내기(v2-1106 11-2절, server.md S71)
JPEG = bytes([0xFF, 0xD8, 0xFF, 0xE0]) + bytes(100)
PNG = bytes([0x89]) + b"PNG" + bytes(100)
MB1 = 1024 * 1024


def send_link(client, rid, text, me_id=None):
    return client.post(f"/api/chat/{rid}/messages", json={"me_id": me_id or logged_in_id(), "kind": "link", "text": text})


def send_image(client, rid, body=JPEG, params=None):
    params = {"me_id": logged_in_id()} if params is None else params
    return client.post(f"/api/chat/{rid}/image", params=params, content=body, headers={"content-type": "image/jpeg"})


def kinds(conn, rid):
    m = chat_messages.c
    return [tuple(x) for x in conn.execute(select(m.kind, m.text).where(m.request_id == rid).order_by(m.id))]


def images(conn, rid):
    m, i = chat_messages.c, chat_images.c
    return conn.scalars(select(i.data).join_from(chat_images, chat_messages).where(m.request_id == rid).order_by(m.id)).all()


@pytest.mark.parametrize("url", ["https://example.com/a?b=1#c", "http://example.com", pytest.param("https://" + "a" * 492, id="500자")])
def test_send_link(conn, client, junior, senior, fake_clock, calls, url):
    rid = ask(conn, junior, senior, None, status="accepted")
    got = send_link(client, rid, f" {url}\n")  # 앞뒤 공백은 글처럼 뺀다
    assert got.status_code == 201
    mid = got.json()["id"]
    assert got.json() == {
        "id": mid, "mine": True, "kind": "link", "text": url, "image_url": None, "at": "2026-10-26T09:00:00+09:00", "hidden": False,
    }
    assert kinds(conn, rid) == [("link", url)]
    assert calls == [("message_sent", senior, rid, mid, "김후배", False, False, "링크를 보냈어요")]  # 휴대폰 알림 본문


@pytest.mark.parametrize(
    "text",
    [
        "javascript:alert(1)",
        "https://a.com b",
        "https://a.com\nhttps://b.com",
        pytest.param("https://a.com" + chr(0x3000) + "b", id="전각 공백"),
        "ftp://a.com",
        "https://",
        "example.com",
        "HTTPS://a.com",
        pytest.param("https://" + "a" * 493, id="501자"),
    ],
)
def test_send_link_bad(conn, client, junior, senior, calls, text):
    rid = ask(conn, junior, senior, None, status="accepted")
    error(send_link(client, rid, text), 400, "bad_link")
    assert (kinds(conn, rid), calls) == ([], [])


def test_send_text_alone_url_becomes_link(conn, client, junior, senior, calls):
    """글로 보냈어도 주소 한 줄뿐이면 서버가 링크로 저장한다(사진·링크는 답 점수가 없다, rank.py)."""
    rid = ask(conn, junior, senior, None, status="accepted")
    got = client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": " https://example.com/a?b=1 \n"})
    assert (got.status_code, got.json()["kind"], got.json()["text"]) == (201, "link", "https://example.com/a?b=1")
    assert kinds(conn, rid) == [("link", "https://example.com/a?b=1")]
    assert [c[-1] for c in calls] == ["링크를 보냈어요"]


@pytest.mark.parametrize(
    "text",
    ["https://a.com 보세요", "보세요 https://a.com", "https://a.com\nhttps://b.com", "HTTPS://a.com", "https://", "https://" + "a" * 493],
)
def test_send_text_not_alone_url_stays_text(conn, client, junior, senior, calls, text):
    rid = ask(conn, junior, senior, None, status="accepted")
    got = client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": text})
    assert (got.status_code, got.json()["kind"]) == (201, "text")
    assert kinds(conn, rid) == [("text", text)]


def test_send_message_kind(conn, client, junior, senior, calls):
    rid = ask(conn, junior, senior, None, status="accepted")
    body = {"me_id": logged_in_id(), "text": "javascript:alert(1)"}
    assert client.post(f"/api/chat/{rid}/messages", json=body | {"kind": "text"}).json()["kind"] == "text"  # 글은 주소 검사를 하지 않는다
    for kind in ("image", "file", None):
        assert client.post(f"/api/chat/{rid}/messages", json=body | {"kind": kind}).status_code == 422  # 사진은 /image로만
    assert kinds(conn, rid) == [("text", "javascript:alert(1)")]


def test_send_image(conn, client, login, junior, senior, fake_clock, calls, viewed):
    rid = ask(conn, junior, senior, None, status="accepted")
    got = send_image(client, rid)
    assert got.status_code == 201
    mid = got.json()["id"]
    url = f"/api/chat/{rid}/messages/{mid}/image"
    assert got.json() == {
        "id": mid, "mine": True, "kind": "image", "text": "", "image_url": url, "at": "2026-10-26T09:00:00+09:00", "hidden": False,
    }
    assert (kinds(conn, rid), images(conn, rid)) == ([("image", "")], [JPEG])
    assert calls == [("message_sent", senior, rid, mid, "김후배", False, False, "사진을 보냈어요")]
    for uid in (junior, senior):  # 그 방의 두 사람만
        login(uid)
        r = client.get(url)
        assert (r.status_code, r.content, r.headers["content-type"]) == (200, JPEG, "image/jpeg")
        assert (r.headers["cache-control"], r.headers["x-content-type-options"]) == ("private, max-age=86400", "nosniff")
        # 같은 브라우저에서 로그아웃하거나 다른 계정으로 바꾸면 쿠키가 달라 캐시를 쓰지 않고 다시 묻는다(1차 리뷰)
        assert r.headers["vary"] == "Cookie"
        assert get_room(client, rid).json()["messages"][0] == got.json() | {"mine": uid == junior}
    login(person(conn, 3, name="이후배"))
    error(client.get(url), 404, "room_not_found")  # 제3자


def test_image_not_found(conn, client, login, junior, senior, calls, viewed):
    rid = ask(conn, junior, senior, None, status="accepted")
    hidden, shown = send_image(client, rid).json()["id"], send_image(client, rid).json()["id"]
    conn.execute(update(chat_messages).where(chat_messages.c.id == hidden).values(hidden_at=clock.now()))
    error(client.get(f"/api/chat/{rid}/messages/{hidden}/image"), 404, "image_not_found")  # 운영팀이 숨긴 글
    m = get_room(client, rid).json()["messages"][0]
    assert (m["kind"], m["text"], m["image_url"], m["hidden"]) == ("image", "", None, True)
    text_id = say(conn, rid, "to", "글")
    error(client.get(f"/api/chat/{rid}/messages/{text_id}/image"), 404, "image_not_found")  # 사진 글이 아니다
    error(client.get(f"/api/chat/{rid}/messages/{2**62}/image"), 404, "image_not_found")
    other = ask(conn, junior, person(conn, 3, "alumni"), None, status="accepted")
    error(client.get(f"/api/chat/{other}/messages/{shown}/image"), 404, "image_not_found")  # 다른 방의 글 번호로는 받지 못한다
    error(client.get(f"/api/chat/{2**62}/messages/{shown}/image"), 404, "room_not_found")
    assert client.get(f"/api/chat/{rid}/messages/{2**63}/image").status_code == 422  # bigint 밖은 500이 아니라 422
    assert client.get(f"/api/chat/{rid}/messages/{shown}/image").status_code == 200


def test_send_image_bad_body(conn, client, junior, senior, calls):
    rid = ask(conn, junior, senior, None, status="accepted")
    error(send_image(client, rid, PNG), 400, "bad_image")  # 화면이 JPEG로 다시 그려 보낸다
    error(send_image(client, rid, JPEG[:2]), 400, "bad_image")
    error(send_image(client, rid, b""), 400, "bad_image")
    error(send_image(client, rid, JPEG.ljust(MB1 + 1, bytes(1))), 413, "too_large")
    # 길이를 알리지 않는 본문(chunked)도 읽은 바이트로 센다
    params = {"me_id": logged_in_id()}
    chunked = client.post(f"/api/chat/{rid}/image", params=params, content=iter([JPEG, bytes(MB1 - len(JPEG) + 1)]))
    error(chunked, 413, "too_large")
    assert (kinds(conn, rid), calls) == ([], [])
    # 1MB까지 된다. 64KB 상한(S37)에서 빠진다
    assert send_image(client, rid, JPEG.ljust(MB1, bytes(1))).status_code == 201
    assert client.post(f"/api/chat/{rid}/image", params=params, content=iter([JPEG, bytes(MB1 - len(JPEG))])).status_code == 201
    assert [len(x) for x in images(conn, rid)] == [MB1, MB1]


def test_send_image_30_a_day(conn, client, junior, senior, fake_clock, calls):
    # 한 사람이 하루(한국 날짜)에 30장까지다. 상대가 보낸 사진, 링크·글, 어제 보낸 사진은 세지 않는다(11-2절)
    rid = ask(conn, junior, senior, None, status="accepted")
    other = ask(conn, junior, person(conn, 3, "alumni"), None, status="accepted")
    say(conn, rid, "from", "", minutes=-541, kind="image")  # 어제 23:59
    for _ in range(28):
        say(conn, rid, "from", "", minutes=-510, kind="image")  # 오늘 00:30(UTC로는 어제)
    say(conn, other, "from", "", minutes=-1, kind="image")
    for _ in range(3):
        say(conn, rid, "to", "", kind="image")
    say(conn, rid, "from", "https://a.com", kind="link")
    assert send_image(client, rid).status_code == 201  # 30번째
    error(send_image(client, rid), 429, "too_many")
    error(send_image(client, other), 429, "too_many")  # 방을 바꿔도 같다
    assert client.post(f"/api/chat/{rid}/messages", json={"me_id": logged_in_id(), "text": "글"}).status_code == 201
    assert send_link(client, rid, "https://b.com").status_code == 201
    assert (len(images(conn, rid)), len(calls)) == (1, 3)  # 429는 줄·알림이 없다
    fake_clock.now += timedelta(hours=15)  # 다음 날 00:00
    assert send_image(client, rid).status_code == 201


@pytest.mark.parametrize(
    "values",
    [{}, {"status": "declined"}, {"status": "accepted", "to_state": "left"}, {"status": "accepted", "to_state": "blocked"}],
)
def test_send_image_room_closed(conn, client, junior, senior, calls, values):
    rid = ask(conn, junior, senior, None, **values)
    say(conn, rid, "from", QUESTION)
    error(send_image(client, rid), 409, "room_closed")
    error(send_link(client, rid, "https://a.com"), 409, "room_closed")
    assert (kinds(conn, rid), images(conn, rid), calls) == ([("text", QUESTION)], [], [])


def test_send_image_room_not_found(conn, client, junior, senior, calls):
    rooms = [ask(conn, person(conn, 3, name="이후배"), senior, None, status="accepted"), 2**62]  # 남의 방, 없는 방
    for rid in rooms:
        error(send_image(client, rid), 404, "room_not_found")
        error(send_link(client, rid, "https://a.com"), 404, "room_not_found")
    assert (kinds(conn, rooms[0]), calls) == ([], [])
    assert send_image(client, 2**63).status_code == 422


def test_send_image_other_account_is_409_and_saves_nothing(conn, client, junior, senior, calls):
    rid = ask(conn, junior, senior, None, status="accepted")
    for target in (rid, 2**62):  # 방 확인보다 먼저다
        error(send_image(client, target, params={"me_id": senior}), 409, "account_changed")
        error(send_link(client, target, "https://a.com", me_id=senior), 409, "account_changed")
    for params in ({}, {"me_id": "text"}, {"me_id": ""}):
        assert send_image(client, rid, params=params).status_code == 422  # 배포 전에 열어 둔 옛 탭
        assert send_image(client, rid, b"", params=params).status_code == 422  # 본문 검사(400 bad_image)보다 먼저다
    assert (kinds(conn, rid), calls) == ([], [])


def test_send_image_needs_login_before_body(client, monkeypatch):
    # 로그인 확인이 본문 받기보다 먼저다. 로그인 없는 요청이 1MB를 읽히지 못한다
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    for params in ({}, {"me_id": 1}):
        r = client.post("/api/chat/1/image", params=params, content=JPEG.ljust(MB1 + 1, bytes(1)))
        assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})
    r = client.get("/api/chat/1/messages/1/image")
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


def test_media_pushes_and_alerts(conn, client, junior, senior, sent, fake_clock):
    # 사진·링크도 새 글이라 새 메시지 알림이 간다. 알림함 아래 글은 v2 `msgPreview`처럼 '사진'·'링크'다
    rid = ask(conn, junior, senior, None, status="accepted")
    push.save(conn, senior, FCM, **KEYS)
    send_image(client, rid)
    fake_clock.now += timedelta(minutes=1)
    send_link(client, rid, "https://example.com")
    assert [(n["title"], n["body"]) for _, n in sent_to(sent)] == [
        ("김후배 님이 메시지를 보냈어요", "사진을 보냈어요"), ("김후배 님이 메시지를 보냈어요", "링크를 보냈어요"),
    ]
    assert [(a["kind"], a["sub"]) for a in alerts.alert_list(conn, senior)] == [("msg", "링크"), ("msg", "사진")]


def test_chat_list_last_kind(conn, client, junior, senior, fake_clock):
    photo = ask(conn, junior, senior, None, status="accepted")
    say(conn, photo, "from", QUESTION)
    say(conn, photo, "to", "", minutes=1, kind="image")
    link = ask(conn, junior, person(conn, 3, "alumni"), None, status="accepted")
    say(conn, link, "to", "https://a.com", minutes=2, kind="link")
    hidden = ask(conn, junior, person(conn, 4, "alumni"), None, status="accepted")
    say(conn, hidden, "to", "", minutes=3, kind="image", hidden_at=clock.now())
    pending = ask(conn, junior, person(conn, 5, "alumni"), None)
    say(conn, pending, "from", QUESTION, minutes=4)
    empty = ask(conn, junior, person(conn, 6, "alumni"), None)  # 글이 모두 지워진 방
    got = client.get("/api/chat").json()
    rows = [(r["id"], r["last_kind"], r["last"]["text"], r["last"]["hidden"]) for r in got["rooms"] + got["sent"]]
    assert rows == [
        (hidden, "image", "", True), (link, "link", "https://a.com", False), (photo, "image", "", False),
        (pending, "text", QUESTION, False), (empty, "text", "", True),
    ]


def test_media_answer_is_not_scored(conn, junior, senior, fake_clock):
    # 응답·빠른 응답은 글(kind = 'text')만 첫 답으로 센다. 사진·링크만 보내 점수를 받지 못하게 한다(11-2절)
    other = person(conn, 3, name="이후배")
    media = ask(conn, junior, senior, None, status="accepted")
    say(conn, media, "from", QUESTION)
    say(conn, media, "to", "", minutes=1, kind="image")
    say(conn, media, "to", "https://a.com", minutes=2, kind="link")
    late = ask(conn, other, senior, None, status="accepted")
    say(conn, late, "from", QUESTION)
    say(conn, late, "to", "", minutes=1, kind="image")
    say(conn, late, "to", "늦은 답", minutes=25 * 60)  # 글 답은 24시간 뒤
    got = rank.stats(conn, "alumni", fake_clock.now + timedelta(hours=26))[senior]
    assert (got["answers"], got["fast"]) == (1, 0)
    assert resp(conn, [senior]) == {senior: {"days": 2, "accept_rate": 100}}  # 응답 정보도 같은 첫 답이다
    # 경험 나누기의 빠른 응답 남은 시간도 같은 첫 답이다. 사진·링크만 보낸 대화는 아직 답하지 않은 대화다
    say(conn, media, "from", "고마워요", minutes=3)
    waiting = share(conn, senior, "alumni", fake_clock.now + timedelta(minutes=5))["waiting"]
    assert [w["fast_until"] for w in waiting if w["id"] == media] == [fake_clock.now + timedelta(hours=24)]


def test_image_goes_with_room(conn, client, login, junior, senior, calls):
    rid = ask(conn, junior, senior, None, status="accepted")
    mid = send_image(client, rid).json()["id"]
    assert act(client, rid, "leave").status_code == 204
    login(senior)
    assert act(client, rid, "leave").status_code == 204  # 두 쪽이 다 나가 방을 지운다(4-4절 '지우기')
    assert conn.scalar(select(func.count()).select_from(chat_images).where(chat_images.c.message_id == mid)) == 0
