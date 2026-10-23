"""계정 지우기(account 명세 4-8절, server.md S17). 탈퇴, 처음부터, 운영 명령(S30·S32)이 같이 쓴다."""

import calendar
import logging
import os
from datetime import timedelta

from sqlalchemy import exists, select

from konnect.account import alumni, mail, profile
from konnect.account.email import email_hash
from konnect.community import forget as community
from konnect.core import clock
from konnect.core.clock import KST
from konnect.core.tables.account import (
    account_warnings,
    alumni_provisions,
    consents,
    destruction_requests,
    objection_holds,
    sessions,
    termination_notices,
    termination_records,
    users,
)
from konnect.notify import alerts as notify
from konnect.programs import query as programs

log = logging.getLogger(__name__)

# 각 모듈의 forget_user(account 8절). users 줄을 지우기 전에 차례로 부른다. 인자가 모듈마다 달라 같은 모양으로 감싼다.
# community는 대화방 줄을 맨 먼저 잠그고, notify는 그 뒤다(server.md S53 'S47에서 바뀜').
FORGET = [
    lambda conn, user_id, delete_reviews, hold_id: programs.forget_user(conn, user_id),
    community.forget_user,
    lambda conn, user_id, delete_reviews, hold_id: notify.forget_user(conn, user_id),
]

TERMINATE = "해지"  # 운영 명령의 해지(S32)가 넘기는 reason
PURGE = "시험 계정 지우기"  # 10/25 시험 계정 지우기(S30). 남김없이 지우므로 해지 판정을 건너뛴다
OBJECTION_DAYS = 7  # 알린 날을 빼고 7일째 한국 날짜가 끝날 때까지(약관 제10조 3항)
DESTRUCTION_DAYS = 5  # 파기 요청 줄을 올린 날부터 5일 안에 학과에 요청한다(5-3절)


class TerminateRefused(Exception):
    """해지할 수 없다. 글은 영문 코드(no_notice, objection_period)뿐이고 이메일을 넣지 않는다."""


def in_objection_period(notified_at):
    """지금이 이의 기간 안인가. 이의 중 탈퇴한 사람의 결과(ops)도 같은 기간을 본다."""
    return clock.now().astimezone(KST).date() <= notified_at.astimezone(KST).date() + timedelta(days=OBJECTION_DAYS)


def delete_user(conn, user_id, reason, delete_reviews):
    """한 거래 안에서 해지 판정, 파기 요청 목록, 다른 모듈의 기록, 동의, 세션, users 줄을 차례로 지운다(4-8절 1~4단계).
    (올린 파기 요청 줄, 지울 참여 인증 사진 파일 이름)을 돌려준다. 부른 쪽이 거래를 확정한 뒤 alert_destruction으로 알리고
    community unlink_proofs로 지운다(S54 ②). 확정 전에 지우면 되돌려진 사진 줄이 없는 파일을 가리킨다.

    첫 문장에서 users 줄을 잠근다. 잠그지 않으면 forget_user와 users 삭제 사이에 같은 사람의 다른 요청(상세 열기·담기)이
    줄을 넣어 외래 키 오류로 되돌려진다(S22 리뷰). 연쇄 삭제가 없어 users 줄은 맨 끝에 지운다.
    """
    row = conn.execute(select(users.c.email, users.c.photo_path).where(users.c.id == user_id).with_for_update()).first()
    email, photo = row or (None, None)
    hold_id = None if reason == PURGE else _judge_termination(conn, user_id, email, reason)
    requested = request_destruction(conn, user_id)
    proofs = []
    for forget in FORGET:
        proofs += forget(conn, user_id, delete_reviews, hold_id) or []  # 사진 파일 이름은 community만 준다
    # 그 사람의 제공 기록은 파기 요청 줄만 남는다(2단계). 그 줄의 사람 번호는 비운다(7절)
    conn.execute(alumni_provisions.delete().where(alumni_provisions.c.user_id == user_id))
    conn.execute(destruction_requests.update().where(destruction_requests.c.user_id == user_id).values(user_id=None))
    # 사진 파일은 지금 사진만이 아니라 그 사람 번호의 파일을 모두 지운다. Windows에서 열려 있어 응답 뒤 지우지 못한 옛 사진이
    # 남을 수 있다(S36 리뷰). users 줄을 잠근 뒤라 같은 사람의 올리기와 겹치지 않는다. 거래가 되돌려지면 줄만 남고 사진 GET은 404다.
    # PHOTO_DIR 값이 있으면 사진이 없는 사람도 폴더를 보므로, 값이 틀리면 탈퇴·해지가 모두 멈춘다(앱은 켤 때 막는다).
    # shortcut: 지금 사진이 없고 PHOTO_DIR도 비운 곳(운영 명령 설정 파일에 빠뜨림)에서는 남은 옛 사진을 지나친다. 사진이 있으면 멈춘다.
    if photo or os.environ.get("PHOTO_DIR"):
        for f in profile.photo_dir().glob(f"{user_id}.*"):
            f.unlink(missing_ok=True)
    for table in (consents, sessions, account_warnings, termination_notices):
        conn.execute(table.delete().where(table.c.user_id == user_id))
    conn.execute(users.delete().where(users.c.id == user_id))
    return requested, proofs


def request_destruction(conn, user_id):
    """그 사람의 동문 정보를 준 학과마다 파기 요청 목록에 한 줄을 올리고 올린 줄을 돌려준다(5-3절).
    이름·학번은 그 학과에 준 때의 값이고, 준 사이에 바꿔 값이 여럿이면 모두 적는다(학과가 받은 명단에서 찾게).
    탈퇴·해지와 alumni_share 거두기(S16)가 users 줄을 잠근 뒤 부른다. 같은 사람·같은 학과로 처리 전 줄이 있으면 올리지 않는다.
    올린 학과의 받기 전 동문 파일은 지우고 줄의 file_dropped로 알린다(5-2절, S35). 처리 전 줄이 있는 학과로는 내보내지 않았다.
    """
    p, d = alumni_provisions.c, destruction_requests.c
    pending = exists().where(d.user_id == user_id, d.department == p.department)
    given = {}
    for dep, name, no in conn.execute(select(p.department, p.name, p.student_no).where(p.user_id == user_id, ~pending)):
        names, nos = given.setdefault(dep, (set(), set()))
        names.add(name)
        nos.add(no)
    now = clock.now()
    rows = [
        {"user_id": user_id, "department": dep, "name": ", ".join(sorted(names)), "student_no": ", ".join(sorted(nos)),
         "added_at": now}
        for dep, (names, nos) in sorted(given.items())
    ]
    if rows:
        conn.execute(destruction_requests.insert(), rows)
        dropped = alumni.drop_pending(conn, sorted(given))
        for r in rows:
            r["file_dropped"] = r["department"] in dropped
    return rows


def alert_destruction(rows):
    """올린 파기 요청 줄을 팀 Gmail로 한 통 알린다(5-3절). 거래를 확정한 뒤에 부른다(되돌려진 줄을 알리지 않게).
    보내지 못해도 줄은 남고 책임자가 매일 destruction-list로 목록을 본다(5-3절)."""
    if not rows:
        return
    dues, lines = zip(*map(due_line, rows))  # run_queue가 모은 줄은 0시를 넘겨 올렸을 수 있어 줄마다 센다
    first = min(dues)
    subject = f"[Konnect 파기] 동문 정보 파기 요청 {len(rows)}건(기한 {first.month}월 {first.day}일)"
    body = "\n".join(lines)
    try:
        mail.send_team(subject, body)
    except mail.MailError as e:
        log.error("파기 요청 알림을 보내지 못했다: %s", e)  # 글에는 실패 종류만 있다


def due_line(r):
    """파기 요청 줄 하나의 (기한, 글). 알림 메일과 운영 명령 destruction-list가 같은 모양으로 보인다."""
    added = r["added_at"].astimezone(KST).date()
    due = added + timedelta(days=DESTRUCTION_DAYS)
    return due, (f"{r['department']} {r['name']} {r['student_no']}학번, "
                 f"올린 날 {added.month}월 {added.day}일, 기한 {due.month}월 {due.day}일"
                 + (" (받기 전 동문 파일을 지웠다. 다시 내보낸다)" if r.get("file_dropped") else ""))


def _judge_termination(conn, user_id, email, reason):
    """해지 알림이 있으면 해지 기록이나 이의 검토 보관 줄을 만든다(4-9절). 보관 줄을 만들면 그 id를 돌려준다.

    알림 줄을 잠근다. SQL 편집기의 이의 UPDATE가 먼저 시작했으면 그 확정을 기다려 이의를 보고 판정한다.
    잠금 순서는 users → termination_notices다. 같은 사람의 두 줄을 잠그는 다른 함수(S32)도 이 순서를 따른다(거꾸로면 교착).
    해지(TERMINATE)할 수 없는 때는 예외로 거래째 되돌린다. 기록 없이 지워지면 바로 다시 가입된다.
    """
    notice = conn.execute(
        select(termination_notices).where(termination_notices.c.user_id == user_id).with_for_update()
    ).first()
    if not notice:
        if reason == TERMINATE:
            raise TerminateRefused("no_notice")
        return None
    now = clock.now()
    in_period = in_objection_period(notice.notified_at)
    if reason == TERMINATE:
        if in_period:  # 이의를 냈어도 기간이 끝나야 해지한다(약관 제10조 3항, S32 개발자 정함)
            raise TerminateRefused("objection_period")
    elif notice.objection_at:
        return conn.scalar(
            objection_holds.insert()
            .values(
                email=email,
                reason=notice.reason,
                notified_at=notice.notified_at,
                objection_at=notice.objection_at,
                withdrawn_at=now,
            )
            .returning(objection_holds.c.id)
        )
    elif not in_period:
        return None  # 기간이 지난 뒤의 탈퇴는 해지로 보지 않는다(12절 질문 2)
    # 해지된 날은 탈퇴한 날이나 해지를 실행한 날이다
    conn.execute(
        termination_records.insert().values(
            email_hash=email_hash(email),
            reason=notice.reason,
            notified_at=notice.notified_at,
            terminated_at=now,
            expires_at=six_months_later(now.astimezone(KST).date()),
        )
    )
    return None


def six_months_later(day):
    """해지된 날 + 6개월. 그 달에 같은 날이 없으면 말일이다(8/31 → 2/28)."""
    year, month = divmod(day.month + 5, 12)
    year, month = day.year + year, month + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))
