"""신고(community 명세 4-9절, 6-7절, server.md S44). 리뷰 신고와 대화 신고(S47)가 같이 쓴다.

부르는 쪽이 대상을 확인한 뒤 `add`로 요청 거래에 줄을 넣고, 새 번호가 오면 응답 뒤 작업으로 `alert`를 부른다.
메일은 확정한 뒤에 보내야 되돌려진 신고를 알리지 않고, SMTP를 기다리는 동안 줄 잠금을 쥐지 않는다(auth의 사본 지우기와 같다).
"""

import logging

from sqlalchemy import select

from konnect.account import mail
from konnect.api.deps import api_error
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import reports

log = logging.getLogger(__name__)

TARGETS = {"review": ("review_id", "리뷰"), "chat": ("request_id", "대화")}


def add(conn, reporter_id, kind, target_id):
    """신고 줄을 넣고 번호를 준다. 같은 사람이 같은 대상을 처리 전에 이미 신고했으면 넣지 않고 None이다(4-9절)."""
    # users 줄을 잠가 같은 사람의 신고 둘(연달아 누름)이 겹쳐 줄이 둘 되지 않게 하고,
    # 탈퇴 뒤에 줄이 들어가 users 삭제가 막히지 않게 한다(reviews.write와 같다)
    if conn.scalar(select(users.c.id).where(users.c.id == reporter_id).with_for_update()) is None:
        raise api_error(401, "not_logged_in")
    column = TARGETS[kind][0]
    r = reports.c
    pending = select(r.id).where(r.reporter_id == reporter_id, r[column] == target_id, r.done_at.is_(None)).exists()
    if conn.scalar(select(pending)):
        return None
    row = {"kind": kind, column: target_id, "reporter_id": reporter_id, "created_at": clock.now()}
    return conn.scalar(reports.insert().values(row).returning(r.id))


def alert(kind, target_id, report_id):
    """팀 Gmail로 한 통 알린다. 번호만 넣고 이름·내용은 넣지 않는다(4-9절).
    보내지 못해도 신고는 접수돼 있고, 운영팀이 DB에서 처리 전 신고를 본다(5절)."""
    subject = f"[Konnect] {TARGETS[kind][1]} {target_id}번 신고 접수"
    try:
        mail.send_team(subject, f"신고 번호 {report_id}. 내용은 DB에서 확인해 주세요.")
    except mail.MailError as e:
        log.error("신고 메일을 보내지 못했다: %s", e)  # 글에는 실패 종류만 있다
