"""경험 나누기 집계(community 명세 4-6절, server.md S49 ②~)."""

from sqlalchemy import func, select

from konnect.core.tables.community import chat_messages, chat_requests


def waiting(conn, user_id):
    """답을 기다리는 후배 수(4-6절). 받은 요청 가운데 (대기 중이고 숨기지 않음) 또는
    (수락됐고, 두 사람 모두 방에 있고, 마지막 글이 상대 글이고, 도움이 됐어요가 없음)인 것이다.
    S51의 목록도 같은 조건이다."""
    c, m = chat_requests.c, chat_messages.c
    last = select(m.side).where(m.request_id == c.id).order_by(m.id.desc()).limit(1).scalar_subquery()
    pending = (c.status == "pending") & ~c.silent
    open_ = (c.status == "accepted") & c.from_state.is_(None) & c.to_state.is_(None) & (last == "from") & c.thanked_at.is_(None)
    return conn.scalar(select(func.count()).where(c.to_user == user_id, pending | open_))
