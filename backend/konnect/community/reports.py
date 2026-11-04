"""신고(community 명세 4-9절, 6-7절, server.md S44). 리뷰 신고와 대화 신고(S47)가 같이 쓴다.

부르는 쪽이 대상을 확인한 뒤 `add`로 요청 거래에 줄을 넣고, 번호가 오면 응답 뒤 작업으로 `alert`를 부른다.
메일은 확정한 뒤에 보내야 되돌려진 신고를 알리지 않고, SMTP를 기다리는 동안 줄 잠금을 쥐지 않는다(auth의 사본 지우기와 같다).
"""

import logging
from datetime import timedelta

from sqlalchemy import func, select

from konnect.account import mail
from konnect.api.deps import api_error
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_requests, reports, reviews

log = logging.getLogger(__name__)

TARGETS = {"review": (reviews, "review_id", "리뷰"), "chat": (chat_requests, "request_id", "대화")}
DAILY = 5  # 한 사람이 24시간에 메일로 알리는 신고 수. 신고로 팀 Gmail 하루 한도를 다 써 인증번호가 막히지 않게(2026-10-21 개발자 정함)


def add(conn, reporter_id, kind, target_id, reason=None, detail=None):
    """신고 줄을 넣고, 메일로 알릴 신고면 그 번호를 준다(4-9절). 아니면 None이다.
    같은 사람이 같은 대상을 처리 전에 이미 신고했거나 대상이 그새 지워졌으면 줄을 넣지 않는다(처음 신고의 사유가 남는다).
    `reason`·`detail`은 대화 신고의 사유다(v2-1106 11-3절). 리뷰 신고와 본문 없는 옛 요청은 빈 값이다.
    24시간 안에 DAILY건을 넘게 신고했으면 줄만 넣는다(운영팀은 5절대로 DB에서 처리 전 신고를 본다)."""
    # users 줄 → 대상 줄 순서로 잠근다(탈퇴 delete_user도 users 줄이 먼저다). users 줄은 같은 사람의 신고 둘(연달아 누름)이
    # 겹쳐 줄이 둘 되지 않게 하고, 탈퇴 뒤에 줄이 들어가 users 삭제가 막히지 않게 한다(reviews.write와 같다)
    if conn.scalar(select(users.c.id).where(users.c.id == reporter_id).with_for_update()) is None:
        raise api_error(401, "not_logged_in")
    table, column, _ = TARGETS[kind]
    # 대상 줄은 지우기만 막는다(FOR KEY SHARE). 지우는 쪽이 줄을 잠근 뒤 처리 전 신고를 보고 지우기를 미룬다
    if conn.scalar(select(table.c.id).where(table.c.id == target_id).with_for_update(read=True, key_share=True)) is None:
        return None
    r = reports.c
    mine = r.reporter_id == reporter_id
    if conn.scalar(select(select(r.id).where(mine, r[column] == target_id, r.done_at.is_(None)).exists())):
        return None
    now = clock.now()
    recent = conn.scalar(select(func.count()).where(mine, r.created_at > now - timedelta(days=1)))
    row = {"kind": kind, column: target_id, "reporter_id": reporter_id, "created_at": now, "reason": reason, "detail": detail}
    report_id = conn.scalar(reports.insert().values(row).returning(r.id))
    return report_id if recent < DAILY else None


def alert(kind, target_id, report_id):
    """팀 Gmail로 한 통 알린다. 번호만 넣고 이름·내용은 넣지 않는다(4-9절).
    보내지 못해도 신고는 접수돼 있고, 운영팀이 DB에서 처리 전 신고를 본다(5절)."""
    subject = f"[Konnect] {TARGETS[kind][2]} {target_id}번 신고 접수"
    try:
        mail.send_team(subject, f"신고 번호 {report_id}. 내용은 DB에서 확인해 주세요.")
    except mail.MailError as e:
        log.error("신고 메일을 보내지 못했다: %s", e)  # 글에는 실패 종류만 있다
