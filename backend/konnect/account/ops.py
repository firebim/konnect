"""운영 일(account 명세 5-1절, server.md S30). Supabase 기간에는 개발 담당이 SQL 편집기에서 ops_queue에 한 줄을 넣고,
서비스가 GET /api/me·/api/auth/* 요청 때 운영 명령(S34)과 같은 함수로 처리한다.

error 칸과 팀 알림에는 예외 글을 넣지 않고 오류 종류·SQLSTATE·제약 이름만 넣는다. DB 오류의 DETAIL에 이메일·이름이 있다(S5 리뷰).
"""

import logging
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from konnect.account import mail
from konnect.account.delete import PURGE, alert_destruction, delete_user
from konnect.account.email import normalize_email
from konnect.account.signup import signup_open_at
from konnect.core import clock, db
from konnect.core.tables.account import login_codes, ops_queue, users

log = logging.getLogger(__name__)
q = ops_queue.c

ALERT_SUBJECT = "[Konnect] 운영 일 처리 실패"
ALERT_BODY = ("ops_queue {}번 줄({})을 처리하지 못했어요. 원인을 고친 뒤 error 칸을 NULL로 비우면 다음 GET /api/me·/api/auth/* 요청 때 "
              "다시 처리해요(account 명세 5-1절). 실패 종류: {}")


OPEN_AT = datetime(2026, 10, 26, tzinfo=clock.KST)  # 2-2절의 SIGNUP_OPEN_AT. 가입을 여는 날을 바꾸면 이 값도 바꾼다


class OpenAtChanged(Exception):
    """SIGNUP_OPEN_AT이 OPEN_AT과 다르다. error 칸에 이 이름이 적힌다."""


def purge_test_accounts(conn, email, args):
    """10/25 시험 계정 지우기(2-2절). 가입을 연 시각(10/26 0시) 전에 만든 계정을 모두 지우고 인증 기록을 비운다.

    가입을 열기 전에는 시험 명단만 가입할 수 있어(S11) 그 전에 만든 계정이 시험 계정이다. SIGNUP_OPEN_AT이 2-2절 값과 다르면
    지우지 않는다. 늦은 값이면 실제 계정이 지워지고, 예시 값(2000년)이면 아무것도 지우지 않고 줄만 사라진다(S30 리뷰).
    지금 시각으로는 막지 않는다. 막으면 0시를 넘겨 처리된 줄을 다시 돌리려고 SIGNUP_OPEN_AT을 미루게 된다(S30 보안 재리뷰).
    인증 기록을 먼저 지워 인증 확인(login_codes → users)과 같은 순서로 잠근다. 거꾸로면 서로 기다리다 교착한다(S30 보안 리뷰).
    """
    if signup_open_at() != OPEN_AT:
        raise OpenAtChanged
    conn.execute(delete(login_codes))
    ids = conn.scalars(select(users.c.id).where(users.c.created_at < OPEN_AT)).all()
    return [row for user_id in ids for row in delete_user(conn, user_id, reason=PURGE, delete_reviews=True)]


# action마다 (conn, 정리한 이메일, args) → 올린 파기 요청 줄(delete_user, 계정을 지우지 않으면 None). terminate·objection-result·fix-department는 S32가 더한다.
ACTIONS = {"purge-test-accounts": purge_test_accounts}


def run_queue():
    """GET /api/me와 /api/auth/*의 의존성. error가 빈 줄을 처리하고 지운다. 예외를 내지 않는다.

    요청 거래의 첫 문장 전에 따로 확정해, 요청이 되돌려져도 처리와 error가 남는다(S1). 다른 요청이 잠근 줄은 기다리지 않고
    건너뛰어 두 번 처리하지 않는다. 줄마다 SAVEPOINT에서 처리하고, 실패하면 처리만 되돌린 뒤 줄을 잠근 채 error를 적는다.
    error가 있는 줄은 개발 담당이 원인을 고치고 비울 때까지 다시 처리하지 않아 알림도 한 번이다(팀 Gmail 하루 발송 한도, 11절).
    """
    failed, requested = [], []
    try:
        with db.open_session() as s, s.begin():
            todo = s.execute(select(ops_queue).where(q.error.is_(None)).order_by(q.id).with_for_update(skip_locked=True))
            for row in todo.all():
                try:
                    with s.begin_nested():
                        if row.action not in ACTIONS:
                            raise NotImplementedError
                        # 사람이 SQL 편집기로 적은 주소라 다시 정리한다(S6 보안 리뷰)
                        email = normalize_email(row.email)[0] if row.email is not None else None
                        done = ACTIONS[row.action](s, email, row.args)
                        s.execute(delete(ops_queue).where(q.id == row.id))
                    requested += done or []  # 되돌린 줄의 파기 요청은 알리지 않는다
                except Exception as e:
                    failed.append((row.id, row.action, _kind(e)))
                    s.execute(update(ops_queue).where(q.id == row.id).values(error=failed[-1][2]))
    except SQLAlchemyError as e:
        log.error("DB 오류 ops_queue: %s", _kind(e))
        return
    alert_destruction(requested)  # 확정한 뒤에 보낸다
    for row_id, action, kind in failed:
        log.error("운영 일 처리 실패: %s번 %s %s", row_id, action, kind)
        try:
            mail.send_team(ALERT_SUBJECT, ALERT_BODY.format(row_id, action, kind))
        except mail.MailError as e:
            log.error("운영 일 실패 알림을 보내지 못했다: %s", e)  # 줄의 error는 남아 있다


def _kind(e):
    """오류 종류. DB 오류는 log_db_error와 같게 SQLSTATE·제약 이름을 붙인다."""
    if isinstance(e, DBAPIError):
        orig = e.orig
        constraint = getattr(getattr(orig, "diag", None), "constraint_name", None)
        return f"{type(orig).__name__} sqlstate={getattr(orig, 'sqlstate', None)} 제약={constraint}"
    return type(e).__name__
