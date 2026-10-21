"""경험 나누기 집계(community 명세 4-6절, server.md S49 ②~). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import timedelta

from sqlalchemy import update
from test_community_groups import ask
from test_community_rank import IN, chat, person

from konnect.community.share import waiting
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
