"""운영 일(account 명세 5-1절, server.md S30·S32). Supabase 기간에는 개발 담당이 SQL 편집기에서 ops_queue에 한 줄을 넣고,
서비스가 GET /api/me·/api/auth/* 요청 때 운영 명령(S34)과 같은 함수로 처리한다.
이사 뒤에는 교수님 서버에서 `uv run --env-file <자기 운영 파일> python -m konnect.account.ops <명령>`으로 한다(S34).

error 칸과 팀 알림에는 예외 글을 넣지 않고 오류 종류·SQLSTATE·제약 이름만 넣는다. DB 오류의 DETAIL에 이메일·이름이 있다(S5 리뷰).
"""

import argparse
import logging
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, make_url, or_, select, update
from sqlalchemy.exc import ArgumentError, DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session

from konnect.account import alumni, codes, mail, profile
from konnect.account.delete import (
    OBJECTION_DAYS,
    PURGE,
    TERMINATE,
    TerminateRefused,
    alert_destruction,
    delete_user,
    due_line,
    in_objection_period,
    request_destruction,
    six_months_later,
)
from konnect.account.email import EmailError, email_hash, normalize_address
from konnect.account.signup import signup_open_at
from konnect.community import forget
from konnect.community.reviews import proof_dir
from konnect.core import clock, db
from konnect.core.tables.account import (
    account_warnings,
    alumni_provisions,
    destruction_requests,
    feedback,
    login_codes,
    objection_holds,
    ops_queue,
    termination_notices,
    termination_records,
    users,
)
from konnect.core.tables.community import report_holds, reviews
from konnect.core.tables.notify import alerts

log = logging.getLogger(__name__)
q = ops_queue.c

ALERT_SUBJECT = "[Konnect] 운영 일 처리 실패"
ALERT_BODY = ("ops_queue {}번 줄({})을 처리하지 못했어요. 원인을 고친 뒤 error 칸을 NULL로 비우면 다음 GET /api/me·/api/auth/* 요청 때 "
              "다시 처리해요(account 명세 5-1절). 실패 종류: {}")
FIX_SUBJECT = "[Konnect 파기] 동문 정보 파기 요청 ({})"
FIX_BODY = ("안녕하세요, Konnect 운영팀입니다.\nKonnect에서 {}에 드린 동문 정보 가운데 아래 분의 정보를 지워 주세요.\n"
            "학과가 잘못 적혀 있어 바로잡았습니다.\n\n{}\n\n지우신 뒤 이 메일에 답장으로 알려 주시면 감사하겠습니다.")


OPEN_AT = datetime(2026, 10, 27, tzinfo=clock.KST)  # 2-2절의 SIGNUP_OPEN_AT. 가입을 여는 날을 바꾸면 이 값도 바꾼다
# 한국 자정이어야 한다. 시험 계정 지우기가 숨긴 메시지 보관 줄을 만든 날 대신 만료일(만든 날 + 6개월)로 고른다


class OpenAtChanged(Exception):
    """SIGNUP_OPEN_AT이 OPEN_AT과 다르다. error 칸에 이 이름이 적힌다."""


class Refused(Exception):
    """운영 일을 할 수 없다. 글은 영문 코드뿐이고 이메일을 넣지 않아 error 칸에 그대로 적는다."""


def purge_test_accounts(conn, email, args):
    """10/25 시험 계정 지우기(2-2절). 가입을 연 시각(10/27 0시) 전에 만든 계정을 모두 지우고 인증 기록을 비운다.

    가입을 열기 전에는 시험 명단만 가입할 수 있어(S11) 그 전에 만든 계정이 시험 계정이다. SIGNUP_OPEN_AT이 2-2절 값과 다르면
    지우지 않는다. 늦은 값이면 실제 계정이 지워지고, 예시 값(2000년)이면 아무것도 지우지 않고 줄만 사라진다(S30 리뷰).
    지금 시각으로는 막지 않는다. 막으면 0시를 넘겨 처리된 줄을 다시 돌리려고 SIGNUP_OPEN_AT을 미루게 된다(S30 보안 재리뷰).
    인증 기록을 먼저 지워 인증 확인(login_codes → users)과 같은 순서로 잠근다. 거꾸로면 서로 기다리다 교착한다(S30 보안 리뷰).
    """
    if signup_open_at() != OPEN_AT:
        raise OpenAtChanged
    conn.execute(delete(login_codes))
    accounts = conn.execute(select(users.c.id, users.c.email).where(users.c.created_at < OPEN_AT)).all()
    done = [delete_user(conn, x.id, reason=PURGE, delete_reviews=True) for x in accounts]
    # 그 전에 탈퇴해 본 시험 계정의 리뷰('탈퇴한 사용자')도 남기지 않는다. 연 시각 전에 생긴 줄은 모두 시험 것이다(S53 재리뷰).
    # 대화는 두 사람이 모두 시험 계정이라 둘째 사람의 forget_user가 지운다(신고는 대화한 두 사람만 낼 수 있다)
    conn.execute(reviews.delete().where(reviews.c.created_at < OPEN_AT))
    # 탈퇴로 6개월 두는 숨긴 메시지 보관 줄(community 4-10절)도 남기지 않는다. 연 시각 전에 탈퇴했으면 만료가 연 날의 6개월 뒤보다 이르다
    h = report_holds.c
    conn.execute(report_holds.delete().where(or_(
        h.writer_email.in_([x.email for x in accounts]), h.expires_at < six_months_later(OPEN_AT.date()),
    )))
    return [row for requested, _ in done for row in requested], [name for _, proofs in done for name in proofs]


def terminate(conn, email, args):
    """해지 실행(5-1절, 4-9절). 이의 없이 이의 기간이 끝난 다음 날 넣는다. 알림이 없거나 기간 안이면 delete_user가 거절한다.
    이의를 적었으면 결과(objection-result)로만 해지한다. delete_user는 이의가 있으면 둘을 가르지 못한다(S31에서 넘김)."""
    user_id = _locked(conn, email)
    if user_id is None:
        raise Refused("no_user")
    if _objection_at(conn, user_id):
        raise Refused("objection_pending")
    return delete_user(conn, user_id, reason=TERMINATE, delete_reviews=False)


def objection_result(conn, email, args):
    """이의 검토 결과(5-1절 표). args의 result가 terminate면 해지하고 cancel이면 해지를 거둔다.
    이의 중 탈퇴한 사람의 보관 줄을 먼저 본다. 보관 줄이 없으면 해지 알림 줄로 처리한다. 해지는 어느 쪽이든 이의 기간이 끝난 뒤에만 한다.
    탈퇴하면 같은 Gmail로 바로 다시 가입할 수 있다(약관 제4조 4항). 보관 줄이 둘 이상이거나 같은 이메일의 계정이 있으면 거절해
    개발 담당이 정한다. 어느 건의 결과인지 이메일로 가르지 못하고, 해지 기록이 다시 만든 계정의 로그인과 탈퇴를 막는다(S32 리뷰).
    보관 줄을 지울 때는 두 갈래 모두 같은 거래에서 그 줄로 둔 리뷰를 지운다(community 4-10절)."""
    result = args.get("result")
    if result not in ("terminate", "cancel"):
        raise Refused("bad_result")
    h = objection_holds.c
    held = conn.execute(select(objection_holds).where(h.email == email).with_for_update()).all()
    if held:
        if len(held) > 1 or _locked(conn, email) is not None:
            raise Refused("ambiguous")
        hold = held[0]
        if result == "terminate":
            if in_objection_period(hold.notified_at):
                raise TerminateRefused("objection_period")
            conn.execute(termination_records.insert().values(  # 해지된 날은 탈퇴한 날이다(4-9절)
                email_hash=email_hash(email), reason=hold.reason, notified_at=hold.notified_at, terminated_at=hold.withdrawn_at,
                expires_at=six_months_later(hold.withdrawn_at.astimezone(clock.KST).date()),
            ))
        forget.release_hold(conn, hold.id)
        conn.execute(objection_holds.delete().where(h.id == hold.id))
        return None
    user_id = _locked(conn, email)
    if user_id is None:
        raise Refused("no_user")
    if not _objection_at(conn, user_id):
        raise Refused("no_objection")
    if result == "terminate":
        return delete_user(conn, user_id, reason=TERMINATE, delete_reviews=False)
    conn.execute(termination_notices.delete().where(termination_notices.c.user_id == user_id))
    return None


def fix_department(conn, email, args):
    """졸업생 학과 고치기(5-1절, 4-10절). 동문 정보 제공 동의를 끄고 연차·이전 경력을 지우고 다음 접속 때 새 학과로 다시 묻는다.
    학과에 준 제공 기록은 파기 요청 목록에 올리지 않고 그 자리에서 받는 주소로 파기를 요청한 뒤 지운다(DEC-236).
    예전 학과 밖의 기록도 동의가 꺼지므로 함께 요청한다(처리방침 제5조).
    메일은 DB를 고친 뒤 맨 끝에 보낸다. 보내지 못하면 예외로 거래째 되돌려 학과도 고치지 않는다.
    users 줄을 먼저 잠근다. 같이 온 동의 API의 동의 줄이 거둠 줄 뒤에 쌓여 예전 학과로 켜진 채 남지 않게 한다(S16에서 넘김)."""
    new = args.get("department")
    if new not in profile.DEPARTMENT_NAMES:
        raise Refused("bad_department")
    user_id = _locked(conn, email)
    if user_id is None:
        raise Refused("no_user")
    me = profile.read_me(conn, user_id)
    if me["role"] != "alumni":
        raise Refused("not_alumni")
    old = me["department"]
    if new == old:
        raise Refused("same_department")  # 맞는 학과에 파기를 요청하지 않게
    if me["consents"]["alumni_share"]:  # 동의한 적 없이 거두기 줄을 쌓지 않는다(S16과 같다)
        profile.record_consent(conn, user_id, "alumni_share", False, old)
    career = conn.scalar(select(users.c.career).where(users.c.id == user_id))
    if career:  # 지금 상태가 없으면 남는 것이 없어 null이다(S16과 같다)
        career = (career | {"years": None, "prev": None}) if career["status"] else None
    conn.execute(users.update().where(users.c.id == user_id).values(department=new, career=career, alumni_share_reask=True))
    p = alumni_provisions.c
    given = conn.execute(select(p.department, p.sent_to, p.name, p.student_no).where(p.user_id == user_id)).all()
    conn.execute(alumni_provisions.delete().where(p.user_id == user_id))
    # 동의를 거둬 올린 처리 전 줄도 메일을 보내는 학과 것은 아래 메일이 대신한다. 남기면 같은 요청이 한 번 더 간다
    d = destruction_requests.c
    conn.execute(destruction_requests.delete().where(d.user_id == user_id, d.department.in_({g.department for g in given})))
    # 파기 메일을 보낸 학과가 받기 전 파일을 나중에 받지 않게 한다(5-2절, S35). 다시 내보내기는 운영자가 한다
    for dept in sorted(alumni.drop_pending(conn, {g.department for g in given})):
        log.warning("%s의 받기 전 동문 파일을 지웠다. 다시 내보낸다", dept)
    for dept, to in sorted({(g.department, g.sent_to) for g in given}):
        people = "\n".join(sorted({f"- {g.name} ({g.student_no}학번)" for g in given if (g.department, g.sent_to) == (dept, to)}))
        mail.send_department(to, FIX_SUBJECT.format(dept), FIX_BODY.format(dept, people))
    return None


def _locked(conn, email):
    """그 이메일의 users 줄을 잠그고 사람 번호를 돌려준다(없으면 None). 잠금 순서는 users → termination_notices다(delete.py)."""
    return conn.scalar(select(users.c.id).where(users.c.email == email).with_for_update())


def _objection_at(conn, user_id):
    """해지 알림 줄을 잠그고 이의를 받은 일시를 돌려준다(줄이 없거나 이의가 없으면 None)."""
    n = termination_notices.c
    return conn.scalar(select(n.objection_at).where(n.user_id == user_id).with_for_update())


# action마다 (conn, 정리한 이메일, args) → delete_user가 돌려준 (파기 요청 줄, 사진 파일 이름). 계정을 지우지 않으면 None.
# 운영 명령(S34)도 같은 함수를 부른다.
ACTIONS = {
    "purge-test-accounts": purge_test_accounts,
    "terminate": terminate,
    "objection-result": objection_result,
    "fix-department": fix_department,
}


def run_queue():
    """GET /api/me와 /api/auth/*의 의존성. error가 빈 줄을 처리하고 지운다. 예외를 내지 않는다.

    요청 거래의 첫 문장 전에 따로 확정해, 요청이 되돌려져도 처리와 error가 남는다(S1). 다른 요청이 잠근 줄은 기다리지 않고
    건너뛰어 두 번 처리하지 않는다. 줄마다 SAVEPOINT에서 처리하고, 실패하면 처리만 되돌린 뒤 줄을 잠근 채 error를 적는다.
    error가 있는 줄은 개발 담당이 원인을 고치고 비울 때까지 다시 처리하지 않아 알림도 한 번이다(팀 Gmail 하루 발송 한도, 11절).
    """
    failed, requested, proofs = [], [], []
    try:
        with db.open_session() as s, s.begin():
            todo = s.execute(select(ops_queue).where(q.error.is_(None)).order_by(q.id).with_for_update(skip_locked=True))
            for row in todo.all():
                try:
                    with s.begin_nested():
                        if row.action not in ACTIONS:
                            raise NotImplementedError
                        # 사람이 SQL 편집기로 적은 주소라 다시 정리한다(S6 보안 리뷰)
                        email = normalize_address(row.email) if row.email is not None else None
                        done = ACTIONS[row.action](s, email, row.args)
                        s.execute(delete(ops_queue).where(q.id == row.id))
                    if done:  # 되돌린 줄의 파기 요청은 알리지 않고, 사진 줄도 되돌려져 파일을 둔다
                        requested += done[0]
                        proofs += done[1]
                except Exception as e:
                    failed.append((row.id, row.action, _kind(e)))
                    s.execute(update(ops_queue).where(q.id == row.id).values(error=failed[-1][2]))
    except SQLAlchemyError as e:
        log.error("DB 오류 ops_queue: %s", _kind(e))
        return
    forget.unlink_proofs(proofs)  # 확정한 뒤에 지운다
    alert_destruction(requested)  # 확정한 뒤에 보낸다
    for row_id, action, kind in failed:
        log.error("운영 일 처리 실패: %s번 %s %s", row_id, action, kind)
        try:
            mail.send_team(ALERT_SUBJECT, ALERT_BODY.format(row_id, action, kind))
        except mail.MailError as e:
            log.error("운영 일 실패 알림을 보내지 못했다: %s", e)  # 줄의 error는 남아 있다


def _kind(e):
    """오류 종류. DB 오류는 log_db_error와 같게 SQLSTATE·제약 이름을 붙인다."""
    if isinstance(e, (Refused, TerminateRefused)):
        return f"{type(e).__name__}: {e}"  # 글은 영문 코드뿐이다
    if isinstance(e, DBAPIError):
        orig = e.orig
        constraint = getattr(getattr(orig, "diag", None), "constraint_name", None)
        return f"{type(orig).__name__} sqlstate={getattr(orig, 'sqlstate', None)} 제약={constraint}"
    return type(e).__name__


# 운영 명령(S34, 5-1절 표). 이사 뒤 교수님 서버에서 자기 운영 파일(OPS_DATABASE_URL과 명령마다 필요한 값)로 돌린다.
# 서비스의 .env·DATABASE_URL·AUTH_SECRET은 쓰지 않아 팀원 접속기록이 사람마다 남는다(INT-064).
def warn(conn, email, args):
    """경고 한 줄을 넣고 그 사람의 앞 경고 수를 보여 준다. 경고 메일은 운영팀이 팀 Gmail로 보낸다."""
    user_id = _found(conn, email)
    before = conn.scalar(select(func.count()).where(account_warnings.c.user_id == user_id))
    conn.execute(account_warnings.insert().values(user_id=user_id, reason=args["reason"], warned_at=clock.now()))
    print(f"앞 경고 {before}번")  # 확정은 main이 한다


def notify_termination(conn, email, args):
    """해지 알림 줄에 알린 일시(지금)와 사유를 넣는다. 이의 기간(4-9절)은 이 일시부터 센다."""
    user_id = _found(conn, email)
    n = termination_notices.c
    if conn.scalar(select(n.user_id).where(n.user_id == user_id)) is not None:
        raise Refused("already_notified")  # 덮어쓰면 이의 기간이 다시 시작된다
    conn.execute(termination_notices.insert().values(user_id=user_id, reason=args["reason"], notified_at=clock.now()))


def record_objection(conn, email, args):
    """이의를 받은 일시(--at, 없으면 지금)를 적는다. 해지 알림이 없거나 이미 적었으면 거절한다(처음 받은 일시를 남긴다).
    이의 기간(4-9절)이 지난 이의도 거절한다. 적으면 그 뒤 탈퇴가 해지 판정에서 보관 줄로 남는다(S34 리뷰).
    기간은 받은 일시로 본다. 마지막 날 밤에 받은 메일을 다음 날 적어도 기간 안이다."""
    user_id = _found(conn, email)
    n = termination_notices.c
    notice = conn.execute(select(n.notified_at, n.objection_at).where(n.user_id == user_id).with_for_update()).first()
    if notice is None:
        raise Refused("no_notice")
    if notice.objection_at:
        raise Refused("already_objected")
    at = args.get("at") or clock.now()
    if not notice.notified_at <= at <= clock.now():
        raise Refused("bad_at")
    last = notice.notified_at.astimezone(clock.KST).date() + timedelta(days=OBJECTION_DAYS)
    if at.astimezone(clock.KST).date() > last:
        raise Refused("objection_period_over")
    conn.execute(termination_notices.update().where(n.user_id == user_id).values(objection_at=at))


def _found(conn, email):
    if (user_id := _locked(conn, email)) is None:
        raise Refused("no_user")
    return user_id


def destruction_list(conn, email, args):
    """파기 요청 목록을 줄마다 기한과 함께 보인다(5-3절). 개인정보 보호책임자가 매일 돌린다.
    목록을 먼저 보인다. 뒤의 지우기가 실패하거나 잠금을 기다려도 기한은 본다(S34 ② 리뷰).
    그 뒤 보관 기한이 지난 것을 지운다: 6개월 지난 해지 기록, 지난 인증 기록, community의 기한 지난 줄(community 4-10절),
    7일 지난 동문 파일(지우지 못한 파일은 기록이 화면에 나온다). 파일은 확정 전에 지워지므로 맨 끝에 둔다."""
    d = destruction_requests.c
    rows = conn.execute(select(destruction_requests).order_by(d.added_at, d.id)).all()
    print(f"파기 요청 {len(rows)}건", flush=True)
    for r in rows:
        due, line = due_line(r._mapping)
        print(f"{r.id}번 {line}" + (" ← 기한 지남" if due < clock.today() else ""), flush=True)
    conn.execute(termination_records.delete().where(termination_records.c.expires_at <= clock.today()))
    codes.drop_expired_codes(conn)
    forget.purge_expired(conn)
    alumni.drop_expired(conn)


def destruction_done(conn, email, args):
    """학과에 파기를 요청한 뒤 그 줄과 그 요청에 해당하는 제공 기록(줄을 올리기 전에 준 그 학과 기록)을 지운다(5-3절, DIFF-162).
    줄에 사람 번호가 있으면 users 줄을 먼저 잠근다. delete_user가 users → 제공 기록 → 파기 요청 줄 순서라 거꾸로면 교착한다(S33 리뷰).
    잠그는 사이에 탈퇴하면 사람 번호가 비고 제공 기록은 탈퇴가 지웠다."""
    d, p = destruction_requests.c, alumni_provisions.c
    if (user_id := conn.scalar(select(d.user_id).where(d.id == args["id"]))) is not None:
        conn.execute(select(users.c.id).where(users.c.id == user_id).with_for_update())
    row = conn.execute(select(destruction_requests).where(d.id == args["id"]).with_for_update()).first()
    if row is None:
        raise Refused("no_request")
    given = conn.execute(alumni_provisions.delete().where(
        p.user_id == row.user_id, p.department == row.department, p.provided_at < row.added_at,
    )).rowcount if row.user_id is not None else 0
    conn.execute(destruction_requests.delete().where(d.id == row.id))
    print(f"지웠다: {row.id}번 {due_line(row._mapping)[1]}, 제공 기록 {given}건")  # 번호를 잘못 넣었으면 보고 알아챈다


def service_end(conn, email, args):
    """서비스를 끝낼 때 제공 기록이 있는 모든 사람을 파기 요청 목록에 올린다(5-1절 표, DIFF-143).
    탈퇴처럼 users 줄을 먼저 잠근다(S33 리뷰). 알림은 main이 확정한 뒤 한 통으로 보낸다."""
    given = select(users.c.id).where(users.c.id.in_(select(alumni_provisions.c.user_id))).order_by(users.c.id)
    people = conn.scalars(given.with_for_update()).all()
    return [row for user_id in people for row in request_destruction(conn, user_id)], []


def notice_mail(conn, email, args):
    """약관·처리방침 변경이나 서비스 종료 안내를 모든 이용자에게 한 사람씩 따로 보낸다(5-1절 표). 받는 사람끼리 주소를 보지 못한다.
    주소만 읽고 확정한 뒤 보낸다(보내는 동안 거래를 쥐지 않는다). 사람 번호 순서로 보내고, 한 통이라도 보내지 못하면
    거기서 멈추고 이어 보낼 --after-id를 보인다(Ctrl+C로 멈춰도 같다). 처음부터 다시 돌리면 받은 사람이 같은 메일을 또 받는다."""
    after = args["after_id"]
    to = conn.execute(select(users.c.id, users.c.email).where(users.c.id > after).order_by(users.c.id)).all()

    def send():
        for i, (user_id, address) in enumerate(to):
            try:
                mail.send_user(address, args["subject"], args["body"])
            except (mail.MailError, KeyboardInterrupt) as e:
                why = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
                sys.exit(f"{i}명에게 보내고 {user_id}번에서 멈췄다({why}). "
                         f"이어서 보내려면 --after-id {to[i - 1].id if i else after}")
        print(f"{len(to)}명에게 보냈다.")

    return send


def feedback_reply(conn, email, args):
    """피드백·문의에 답을 적는다(v2-1106 5절). 보낸 사람의 알림함에 답 알림이 생긴다(3-8절).
    다시 적으면 답과 시각을 바꾸고 읽음 줄을 지워 새 알림이 된다. 옛 시각의 줄을 두면 반복 작업이 그 시각으로 지운 뒤 안 읽음으로 돌아간다."""
    f = feedback.c
    stmt = feedback.update().where(f.id == args["id"]).values(answer=args["answer"], answered_at=clock.now())
    if (user_id := conn.scalar(stmt.returning(f.user_id))) is None:
        raise Refused("no_feedback")
    conn.execute(alerts.delete().where(alerts.c.user_id == user_id, alerts.c.key == f"feedback:{args['id']}"))


SMTP = ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM")
TERMINATING = ("EMAIL_HASH_KEY", *SMTP, "TEAM_GMAIL", "PHOTO_DIR", "PROOF_DIR")  # 해지 기록의 이메일 값, 파기 요청 알림, 사진 지우기
# 명령 → (함수, OPS_DATABASE_URL 밖에 필요한 값). 함수 모양은 ACTIONS와 같다. 해지·이의 결과·학과 고치기는 S32 함수를 그대로 쓴다.
# 함수는 delete_user처럼 (파기 요청 줄, 사진 파일 이름)이나 확정한 뒤 부를 함수를 돌려줄 수 있다.
COMMANDS = {
    "warn": (warn, ()),
    "notify-termination": (notify_termination, ()),
    "record-objection": (record_objection, ()),
    "terminate": (terminate, TERMINATING),
    "objection-result": (objection_result, TERMINATING),  # --cancel은 줄만 지워 필요 없다(main, 10/22 사용자 정함)
    "fix-department": (fix_department, SMTP),  # 학과 공식 주소로 보낸다
    "destruction-list": (destruction_list, ("ALUMNI_FILE_DIR",)),
    "destruction-done": (destruction_done, ()),
    "service-end": (service_end, (*SMTP, "TEAM_GMAIL")),  # 파기 요청 알림
    "notice-mail": (notice_mail, SMTP),
    "feedback-reply": (feedback_reply, ()),  # Supabase 기간에는 ops_queue로 하지 않는다(v2-1106 5절)
}
BY_EMAIL = ("warn", "notify-termination", "record-objection", "terminate", "objection-result", "fix-department")
SERVICE_USERS = ("konnect_app", "konnect_owner", "postgres")  # base 6절의 서비스·소유 계정. Supabase 연결 묶음은 postgres.<번호>다


def ops_session():
    """운영 명령의 DB 거래. 서비스 DATABASE_URL이 아니라 자기 DB 계정(OPS_DATABASE_URL)으로 연다. 시험이 바꿔 끼운다."""
    return Session(db.make_engine(os.environ["OPS_DATABASE_URL"]))


def _reason(text):
    if not text.strip():
        raise argparse.ArgumentTypeError("비어 있다")
    return text.strip()


def _body(path):
    try:
        text = Path(path).read_text(encoding="utf-8-sig")  # 서버의 PowerShell 5.1은 UTF-8에 BOM을 붙여 저장한다
    except (OSError, UnicodeDecodeError) as e:
        raise argparse.ArgumentTypeError(f"UTF-8 글 파일을 읽지 못했다: {type(e).__name__}") from None
    _reason(text)  # 빈 본문을 막고 파일은 그대로 보낸다
    return text


def _answer(text):
    text = _reason(text)
    if len(text) > 500:  # feedback.answer 제약(v2-1106 2절)
        raise argparse.ArgumentTypeError("500자를 넘는다")
    return text


def _at(text):
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        at = None
    if at is None or at.tzinfo is None:  # 시간대가 없으면 기간이 하루 어긋날 수 있다
        raise argparse.ArgumentTypeError("2026-11-02T23:50+09:00처럼 시간대까지 적는다")
    return at


def _parser():
    p = argparse.ArgumentParser(prog="python -m konnect.account.ops", description="운영 명령(account 명세 5-1절)")
    sub = p.add_subparsers(dest="command", required=True)
    for name in COMMANDS:
        sub.add_parser(name)
    for name in BY_EMAIL:
        sub.choices[name].add_argument("--email", required=True, help="Gmail 주소나 아이디. 4-1절대로 정리해 찾는다")
    for name in ("warn", "notify-termination"):
        sub.choices[name].add_argument("--reason", required=True, type=_reason,
                                       help="해지 기록과 보관 줄에 그대로 옮겨진다. 실명 같은 개인정보를 쓰지 않는다")
    sub.choices["record-objection"].add_argument("--at", type=_at, help="이의를 받은 일시(예: 2026-11-02T23:50+09:00). 없으면 지금")
    result = sub.choices["objection-result"].add_mutually_exclusive_group(required=True)
    result.add_argument("--terminate", dest="result", action="store_const", const="terminate", help="해지 사유가 인정됨")
    result.add_argument("--cancel", dest="result", action="store_const", const="cancel", help="해지를 거둠")
    sub.choices["fix-department"].add_argument("--department", required=True, help="core/departments.py의 학과 이름 그대로")
    sub.choices["destruction-done"].add_argument("--id", required=True, type=int, help="destruction-list의 줄 번호")
    notice = sub.choices["notice-mail"]
    notice.add_argument("--subject", required=True, type=_reason)
    notice.add_argument("--body-file", dest="body", required=True, type=_body, help="본문을 담은 UTF-8 글 파일")
    notice.add_argument("--after-id", type=int, default=0, help="멈췄을 때 보인 번호. 그 뒤 사람부터 보낸다")
    reply = sub.choices["feedback-reply"]
    reply.add_argument("id", type=int, help="feedback 줄 번호(팀 메일 제목의 번호)")
    reply.add_argument("answer", type=_answer, help="답 글(500자까지). 보낸 사람의 알림함에 그대로 보인다")
    return p


def check_env(needs):
    """운영 파일에 OPS_DATABASE_URL과 `needs`가 있고 그 DB 계정이 자기 사람 계정인지 DB에 붙기 전에 본다.
    아니면 까닭을 말하고 1로 끝난다. community 운영 명령(S54)도 쓴다."""
    missing = [name for name in ("OPS_DATABASE_URL", *needs) if not os.environ.get(name, "").strip()]
    if missing:
        sys.exit(f"운영 파일에 {', '.join(missing)} 값이 없어 멈춘다(account 명세 5-1절).")
    try:
        url = make_url(os.environ["OPS_DATABASE_URL"])
    except (ArgumentError, ValueError):
        sys.exit("OPS_DATABASE_URL의 모양이 맞지 않다.")  # 값에는 비밀번호가 있어 글에 넣지 않는다
    # 이름을 비우면 PGUSER·OS 계정 이름으로, 쿼리에 user가 있으면 그 이름으로 붙어 아래 검사를 비켜 간다(S34 재리뷰)
    if not url.username or url.query or url.username.split(".")[0] in SERVICE_USERS:
        sys.exit("OPS_DATABASE_URL에는 자기 사람 계정(ops_N)을 쓴다. 서비스·소유 계정이나 Supabase로는 돌지 않는다(5-1절).")


def main(argv=None):
    """명령 하나를 한 거래로 돌린다. 필요한 값이 없거나 거절되면 까닭을 말하고 1로 끝난다(바꾼 것은 되돌린다)."""
    args = vars(_parser().parse_args(argv))
    run, needs = COMMANDS[args.pop("command")]
    if args.get("result") == "cancel":
        needs = ()
    check_env(needs)
    try:
        if "PHOTO_DIR" in needs:
            profile.photo_dir()  # 틀린 폴더면 사진이 없는 사람의 해지까지 멈추므로 DB에 붙기 전에 본다(S36에서 넘김)
            proof_dir()  # 틀린 폴더면 참여 인증 사진 파일이 남는다(S54 ②)
        if "ALUMNI_FILE_DIR" in needs:
            alumni.file_dir()  # 틀린 폴더면 7일 지난 동문 파일이 남는다(S35에서 넘김)
    except RuntimeError as e:
        sys.exit(str(e))
    if (email := args.pop("email", None)) is not None:
        try:
            email = normalize_address(email)
        except EmailError as e:
            sys.exit(f"--email이 맞지 않다: {e}")
    try:
        with ops_session() as s, s.begin():
            done = run(s, email, args)
    except (Refused, TerminateRefused, mail.MailError) as e:
        sys.exit(f"하지 않았다: {type(e).__name__}: {e}")  # 글은 영문 코드나 실패 종류뿐이다
    except SQLAlchemyError as e:
        sys.exit(f"DB 오류로 되돌렸다: {_kind(e)}")
    if callable(done):  # notice-mail: 확정한 뒤 보낸다
        return done()
    requested, proofs = done or ([], [])
    forget.unlink_proofs(proofs)  # 확정한 뒤에 지운다. 지우지 못하면 기록이 화면에 나온다
    alert_destruction(requested)  # 확정한 뒤에 보낸다
    print("끝났다.")


if __name__ == "__main__":
    main()
