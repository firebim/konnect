"""경험 나누기 집계와 응답 정보(community 명세 4-5·4-6절, server.md S49 ②~·S50). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import timedelta

from sqlalchemy import update
from test_community_chat import ask as send
from test_community_chat import read_to, say
from test_community_groups import ask, pick, review
from test_community_rank import IN, chat, done, helpful, person
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.chat import listing
from konnect.community.share import resp, share, summary, waiting
from konnect.core.tables.community import chat_requests
from konnect.core.tables.programs import saved_programs

H = timedelta(hours=1)


def test_waiting(conn):
    me, junior = person(conn, 1), person(conn, 2, "student")
    ask(conn, junior, me, None)  # 대기 중
    ask(conn, junior, me, None, silent=True)  # 차단으로 숨긴 요청
    ask(conn, me, junior, None)  # 내가 보낸 요청
    chat(conn, junior, me)  # 수락했고 마지막 글이 후배 글
    chat(conn, junior, me, answers=[(timedelta(hours=1), False)])  # 마지막 글이 내 글
    chat(conn, junior, me, thanked_at=IN)  # 도움이 됐어요를 받음
    left = chat(conn, junior, me)
    conn.execute(update(chat_requests).where(chat_requests.c.id == left).values(from_state="left"))  # 후배가 나감
    assert waiting(conn, me) == 2


def test_resp(conn, fake_clock):
    s, even, rate, nothing = (person(conn, n) for n in (1, 3, 4, 5))
    j = person(conn, 2, "student")
    for hours in (1, 25, 48, 49):  # 1·2·2·3일(24시간마다 1일, 올림). 둘째 답은 보지 않는다
        chat(conn, j, s, answers=[(timedelta(hours=hours), False), (timedelta(hours=50), False)])
    chat(conn, j, s, answers=[(timedelta(minutes=1), True)])  # 숨긴 답은 답이 아니다(10절)
    send(conn, j, s, None, status="declined")
    # 차단으로 숨긴 요청은 보낸 쪽에 미수락으로 보이는 24시간 뒤부터 거절로 센다(10/22 사용자 결정)
    day = timedelta(hours=24)
    send(conn, j, s, None, status="declined", silent=True, created_at=fake_clock.now - day)
    send(conn, j, s, None, status="declined", silent=True, created_at=fake_clock.now - day + timedelta(seconds=1))
    send(conn, j, s, None)  # 대기 중은 세지 않는다
    chat(conn, s, j, answers=[(timedelta(hours=1), False)])  # 내가 보낸 대화는 내 응답이 아니다
    for hours in (1, 25):  # 짝수 개면 가운데 두 값의 평균을 올린다(1.5일 → 2일, AI가 정함)
        chat(conn, j, even, answers=[(timedelta(hours=hours), False)])
    chat(conn, j, rate)  # 답한 대화가 없다
    for _ in range(7):
        send(conn, j, rate, None, status="declined")
    assert resp(conn, [s, even, rate, nothing]) == {
        s: {"days": 2, "accept_rate": 71},  # 수락 5 ÷ (5 + 거절 1 + 24시간 지난 숨긴 요청 1)
        even: {"days": 2, "accept_rate": 100},
        rate: {"days": None, "accept_rate": 13},  # 1 ÷ 8 = 12.5%를 반올림
        nothing: None,
    }


def test_share_waiting(conn, make, fake_clock):
    now, day = fake_clock.now, timedelta(hours=24)
    me, junior, student = person(conn, 1), person(conn, 2, "student"), person(conn, 3, "student")
    pid = make()
    done(conn, me, pid)  # 이 묶음에 내 리뷰가 있다
    first = send(conn, junior, me, None, created_at=now - 25 * H)  # 대기 중, 24시간이 지났다
    say(conn, first, "from", "첫 질문", created_at=now - 25 * H)
    answered = send(conn, junior, me, None, status="accepted", created_at=now - 10 * H)  # 답했고 후배가 다시 물었다
    say(conn, answered, "from", created_at=now - 10 * H)
    say(conn, answered, "to", created_at=now - 9 * H)
    say(conn, answered, "from", "다시 질문", created_at=now - 5 * H)
    hidden = send(conn, junior, me, None, status="accepted", created_at=now - 4 * H)
    say(conn, hidden, "from", created_at=now - 4 * H)
    say(conn, hidden, "to", created_at=now - 3 * H, hidden_at=now)  # 숨긴 답은 답이 아니다(랭킹의 응답과 같다)
    say(conn, hidden, "from", "숨긴 질문", created_at=now - 2 * H, hidden_at=now)
    anon = send(conn, junior, me, pid, status="accepted", anon=True, created_at=now - 3 * H)
    say(conn, anon, "from", created_at=now - 3 * H)
    say(conn, anon, "from", "익명 질문", created_at=now - H)
    send(conn, junior, me, pid, silent=True)  # 차단으로 숨긴 요청은 없다(10절 '차단')

    got = share(conn, me, "alumni", now)
    rows = [(w["id"], w["status"], w["question"], w["asked_at"], w["fast_until"], w["from_review"]) for w in got["waiting"]]
    assert rows == [  # 후배의 가장 최근 글이 이른 순
        (first, "pending", "첫 질문", now - 25 * H, None, False),
        (answered, "accepted", "다시 질문", now - 5 * H, None, False),
        (hidden, "accepted", "", now - 2 * H, now - 4 * H + day, False),
        (anon, "accepted", "익명 질문", now - H, now - 3 * H + day, True),
    ]
    assert got["waiting"][0]["peer"]["id"] == junior
    assert got["waiting"][3]["peer"] == {"anon": True}
    assert got["waiting"][3]["program"]["id"] == pid
    assert got["my_rank"]["waiting"] == waiting(conn, me) == 4  # 랭킹 me.waiting과 같은 조건이다(server.md S49에서 넘김)

    edge, inside = (send(conn, junior, me, None, created_at=now - day + s) for s in (timedelta(0), timedelta(seconds=1)))
    fast = {w["id"]: w["fast_until"] for w in share(conn, me, "alumni", now)["waiting"]}
    assert (fast[edge], fast[inside]) == (None, now + timedelta(seconds=1))  # 정확히 24시간이면 끝났다(랭킹의 빠른 응답과 같은 경계)

    send(conn, junior, student, None)
    assert [w["fast_until"] for w in share(conn, student, "student", now)["waiting"]] == [None]  # 졸업생에게만


def test_share_reviews(conn, make, fake_clock):
    me, other, junior, nobody = person(conn, 1), person(conn, 3), person(conn, 2, "student"), person(conn, 4)
    todo, mine, hidden_mine = make(), make(), make()
    for pid in (todo, mine, hidden_mine):
        pick(conn, me, pid)
    for uid in (other, junior):
        conn.execute(saved_programs.insert().values(user_id=uid, program_id=todo, notify=True, saved_at=AT))
    review(conn, other, todo)
    review(conn, junior, todo, hidden_at=AT)  # 숨긴 리뷰는 리뷰 수에 없다
    rid = done(conn, me, mine, view_count=41)
    helpful(conn, rid, other)
    helpful(conn, rid, junior)
    hid = done(conn, me, hidden_mine, hidden_at=AT)  # 숨긴 내 리뷰가 있는 묶음도 새로 쓸 수 없다(409)
    send(conn, junior, me, mine)
    send(conn, junior, me, mine, status="declined")
    send(conn, junior, me, mine, silent=True)  # 차단으로 숨긴 요청은 받은 질문에 없다(4-6절)
    send(conn, junior, me, todo)  # 다른 묶음

    got = share(conn, me, "alumni", fake_clock.now)
    assert [(t["program"]["id"], t["saved_count"], t["review_count"]) for t in got["todo"]] == [(todo, 2, 1)]
    # 내 리뷰(6-8절)와 같은 줄이다
    assert [(d["review_id"], d["program"]["id"], d["views"], d["helpful"], d["asked"]) for d in got["done"]] == [
        (hid, hidden_mine, 0, 0, 0),
        (rid, mine, 41, 2, 2),
    ]
    assert got["has_activities"] is True
    assert got["career_check"] is False
    empty = share(conn, nobody, "alumni", fake_clock.now)
    assert (empty["todo"], empty["done"], empty["has_activities"]) == ([], [], False)


def test_summary(conn, make):
    me, peer, junior, other = person(conn, 1, "student"), person(conn, 2), person(conn, 3, "student"), person(conn, 4, "student")
    send(conn, junior, me, None)  # 받은 대기 중
    send(conn, junior, me, None, status="declined", silent=True)  # 차단으로 숨긴 요청은 없다(10절 '차단')
    send(conn, me, peer, None)  # 보낸 대기 중
    send(conn, me, peer, None, status="declined")  # 보낸 미수락
    review(conn, me, make())
    got = summary(conn, me)
    assert got == {"chat_dot": True, "request_count": 3, "new_request": True, "waiting": 1, "my_reviews": 1, "activities": 1}
    chats = listing(conn, me)
    assert got["request_count"] == len(chats["received"]) + len(chats["sent"])  # 채팅 요청 탭 줄 수

    room = send(conn, other, peer, None, status="accepted")
    msg = say(conn, room, "to")
    assert summary(conn, other)["chat_dot"] is True  # 받은 요청 없이 안 읽은 상대 글만 있어도 점이다
    read_to(conn, room, from_read_id=msg)
    assert summary(conn, other) == {"chat_dot": False, "request_count": 0, "new_request": False, "waiting": 0, "my_reviews": 0, "activities": 0}
