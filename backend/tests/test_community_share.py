"""경험 나누기 집계와 응답 정보(community 명세 4-5·4-6절, server.md S49 ②~·S50). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import timedelta

from sqlalchemy import update
from test_community_chat import ask as send
from test_community_groups import ask
from test_community_rank import IN, chat, person

from konnect.community.share import resp, waiting
from konnect.core.tables.community import chat_requests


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
