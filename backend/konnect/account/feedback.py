"""피드백·문의(v2-1106 명세 3-8절, server.md S67). 부르는 쪽이 `add`로 요청 거래에 줄을 넣고, 응답 뒤 작업으로 `alert`를 부른다.
메일은 확정한 뒤에 보내 SMTP를 기다리는 동안 줄 잠금을 쥐지 않는다(community 신고 메일과 같다).
답은 운영 명령 feedback-reply(account/ops.py)가 적고, 알림함은 notify/alerts.py가 이 표를 읽어 만든다."""

import logging
from datetime import datetime, time

from sqlalchemy import func, select

from konnect.account import mail
from konnect.api.deps import api_error
from konnect.core import clock
from konnect.core.tables.account import feedback, users

log = logging.getLogger(__name__)

NAMES = {"feedback": "피드백", "inquiry": "문의"}  # 팀 메일 제목의 종류 이름
DAILY = 20  # 한 사람이 하루(한국 날짜)에 보내는 수(3-8절)


def add(conn, user_id, kind, body):
    """줄을 넣고 번호를 준다. 오늘(한국 날짜) 이미 DAILY번 보냈으면 429 too_many다."""
    # users 줄을 잠근다. 같은 사람이 겹쳐 보낸 둘이 함께 20번째로 세어지지 않게 하고, 탈퇴 뒤에 줄이 들어가지 않게 한다(신고와 같다)
    if conn.scalar(select(users.c.id).where(users.c.id == user_id).with_for_update()) is None:
        raise api_error(401, "not_logged_in")
    now = clock.now()
    today = datetime.combine(now.astimezone(clock.KST).date(), time(), clock.KST)
    c = feedback.c
    if conn.scalar(select(func.count()).where(c.user_id == user_id, c.created_at >= today)) >= DAILY:
        raise api_error(429, "too_many")
    return conn.scalar(feedback.insert().values(user_id=user_id, kind=kind, body=body, created_at=now).returning(c.id))


def alert(kind, feedback_id):
    """팀 Gmail로 한 통 알린다. 번호만 넣고 이름·내용은 넣지 않는다(3-8절). 보내지 못해도 저장은 돼 있다."""
    try:
        mail.send_team(f"[Konnect] {NAMES[kind]} {feedback_id}번 접수", "내용은 DB에서 확인해 주세요.")
    except mail.MailError as e:
        log.error("피드백 메일을 보내지 못했다: %s", e)  # 글에는 실패 종류만 있다
