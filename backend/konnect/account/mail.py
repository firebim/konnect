# 인증번호 메일과 팀 알림 메일(account 명세 4-2절, 작업 목록 server.md S8 ①). 팀 Gmail SMTP(STARTTLS, 587)로 보낸다.
# 보낸편지함에 남는 인증번호 메일 사본은 IMAP으로 지운다(S8 ②, DEC-979·DEC-991).
# 받는 주소·인증번호·SMTP 비밀번호가 서버 기록이나 오류 문장에 남지 않게 한다. set_debuglevel은 쓰지 않는다
# (켜면 로그인 비밀번호와 본문의 인증번호를 찍는다).
import contextlib
import imaplib
import logging
import os
import re
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from email.parser import BytesHeaderParser
from email.policy import default

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from konnect.api.deps import log_db_error
from konnect.core import clock, db
from konnect.core.tables.account import mail_cleanup

log = logging.getLogger(__name__)

TIMEOUT = 10  # 초. 연결·읽기 같은 소켓 동작마다
# 제목 전체가 이 모양인 메일만 지운다. 앞부분만 보면 아래 실패 알림도 걸린다(S8 ① 리뷰).
CODE_SUBJECT = re.compile(r"\[Konnect\] 인증번호 [0-9]{6}")
ALERT_SUBJECT = "[Konnect] 인증번호 메일 사본 지우기 실패"
ALERT_BODY = ("팀 Gmail 보낸편지함에 인증번호 메일 사본이 남아 있을 수 있어요. 오늘 안에 '[Konnect] 인증번호' 메일을 휴지통으로 "
              "옮긴 뒤 휴지통에서 지우고 mail_cleanup 줄을 지워 주세요(account 명세 4-2절). 서비스는 10분에 한 번까지 다시 "
              "지워 봅니다. 실패 종류: {}")
RETRY = timedelta(minutes=10)
GIVE_UP = timedelta(days=1)
LOCK = 80202  # pg_advisory_xact_lock 번호. mail_cleanup을 고치는 거래만 쓴다


class MailError(Exception):
    """메일을 보내지 못했다. 문장에는 실패 종류만 담는다(주소·번호·비밀번호 없음). S11이 502 mail_failed로 바꾼다."""


def send_code(to, code):
    """인증번호 메일을 적은 주소(S6 normalize_email의 두 번째 값, DIFF-031)로 보낸다. 문구는 4-2절 그대로다."""
    _send(to, f"[Konnect] 인증번호 {code}",
          f"Konnect 인증번호는 {code}이에요. 10분 안에 입력해 주세요. 요청하지 않았다면 이 메일은 무시해 주세요.")


def send_team(subject, body):
    """팀 Gmail(TEAM_GMAIL)로 한 통 보낸다. 보내지 못하면 MailError. 사본 지우기 실패, 운영 일 실패, 파기 알림,
    community 신고 메일이 쓴다."""
    _send(os.environ.get("TEAM_GMAIL", "").strip(), subject, body)


def send_department(to, subject, body):
    """학과 공식 주소(제공 기록의 받는 주소)로 한 통 보낸다. 보내지 못하면 MailError. 학과 고치기(S32)의 파기 요청이 쓴다."""
    _send(to, subject, body)


def send_user(to, subject, body):
    """이용자 한 사람에게 한 통 보낸다. 보내지 못하면 MailError. 운영 명령 notice-mail(S34)이 쓴다."""
    _send(to, subject, body)


def _send(to, subject, body):
    # 설정은 부를 때 읽는다. SMTP_HOST가 비었을 때 개발 PC는 COOKIE_SECURE가 정확히 "0"인 곳뿐이다(S6과 같다).
    host = os.environ.get("SMTP_HOST", "").strip()
    if not host:
        if os.environ.get("COOKIE_SECURE") != "0":
            raise MailError("SMTP_HOST가 비었다")  # 서버(Vercel·교수님 서버): 번호를 기록에 남기지 않는다
        # 개발 PC: 메일 대신 제목만 찍는다(인증번호는 제목에 있다). 주소와 본문(팀 알림의 이름·학번)은 찍지 않는다.
        print(f"[메일 대신 찍음] {subject}", flush=True)
        return
    user, password, sender = (os.environ.get(n, "").strip() for n in ("SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM"))
    if not (to and user and password and sender):
        raise MailError("받는 주소(TEAM_GMAIL)나 SMTP_USER·SMTP_PASSWORD·MAIL_FROM이 비었다")
    try:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subject, sender, to
        msg.set_content(body)
        # local_hostname: 기본은 이 컴퓨터 이름을 EHLO로 보내 받는 사람 메일 머리에 남는다.
        smtp = smtplib.SMTP(host, int(os.environ.get("SMTP_PORT") or 587), local_hostname="konnect", timeout=TIMEOUT)
        # with를 쓰지 않는다. with는 나갈 때 QUIT을 보내 그 실패(답 421, 시간 지남)를 보낸 뒤에도 예외로 낸다.
        try:
            # context를 넘겨야 서버 인증서를 확인한다. 넘기지 않으면 smtplib은 확인하지 않는 context를 써
            # 중간에서 가로챈 서버에 비밀번호가 갈 수 있다. STARTTLS가 안 되면 예외라 암호화 없이 로그인하지 않는다.
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(user, password)
            smtp.send_message(msg)
            with contextlib.suppress(OSError):  # 보낸 뒤라 QUIT이 실패해도 메일은 갔다
                smtp.quit()
        finally:
            smtp.close()
    except (OSError, ValueError) as e:  # SMTPException·SSLError·TimeoutError는 OSError다
        # 원래 예외는 받는 주소나 서버 답 글을 담을 수 있어 traceback에 싣지 않는다(from None).
        raise MailError(f"{type(e).__name__} {getattr(e, 'smtp_code', '')}".strip()) from None


def clean_copies():
    """인증번호를 보낸 직후 표시(mail_cleanup)를 적어 따로 확정한 뒤 사본을 지운다.

    예외를 내지 않는다. IMAP이 실패해도 보내기는 성공이다(DEC-991). 표시는 메일 한 통에 한 줄이다.
    S11은 표시를 요청 거래에 적는 mark_copies와 응답 뒤에 지우는 clean_marked로 나눠 부른다.
    """
    if not os.environ.get("SMTP_HOST", "").strip():
        return  # 개발 PC: 메일 대신 찍어 지울 사본이 없다(서버면 send_code가 이미 오류를 냈다)
    now = clock.now()
    try:
        with _locked() as s:
            _mark(s, now)
    except SQLAlchemyError as e:
        _db_failed(e)  # 표시를 적지 못해도 지우기는 해 본다
    clean_marked(now)


def mark_copies(conn):
    """인증번호를 보낸 직후 S11이 요청 거래(conn)에 표시를 적고, clean_marked에 넘길 시각을 돌려준다.

    응답과 함께 확정되므로 응답 뒤 지우기가 돌지 못해도(Vercel에서 응답 뒤 함수가 멈춤) 다음 요청이 다시 지운다.
    새 줄 하나만 넣어 _locked 없이 써도 다른 거래와 엇갈려 잠그지 않는다. 개발 PC는 지울 사본이 없어 적지 않고 None이다.
    """
    if not os.environ.get("SMTP_HOST", "").strip():
        return None
    now = clock.now()
    _mark(conn, now)
    return now


def clean_marked(start):
    """mark_copies가 돌려준 시각으로 사본을 지운다. 예외를 내지 않는다."""
    if start is None:
        return
    try:
        _clean(start)
    except SQLAlchemyError as e:
        _db_failed(e)


def _mark(s, now):
    s.execute(insert(mail_cleanup).values(since=now, last_try_at=now, alerted=False).on_conflict_do_nothing())


def retry_cleanup():
    """앱 전체 의존성(api/main.py). 표시가 남아 있으면 10분에 한 번까지 다시 지운다.

    요청 거래의 첫 문장 전에 따로 확정해, 요청이 되돌려져도 시도 시각과 결과가 남는다.
    모든 API 요청이 이 길을 지나므로 잠금을 기다리지 않는다. 표시가 없으면 잠그지 않고, 다른 거래가 표시를 고치는 중이면
    (잠금을 얻지 못해) 건너뛴다. 잠금을 얻은 요청만 줄을 고쳐 교착 막기(_locked)는 그대로다.
    """
    now = clock.now()
    t = mail_cleanup.c
    try:
        with db.open_session() as s, s.begin():
            due = s.execute(update(mail_cleanup)
                            .where(t.last_try_at <= now - RETRY, func.pg_try_advisory_xact_lock(LOCK))
                            .values(last_try_at=now).returning(t.since)).first()
        if due:
            _clean(now)
    except SQLAlchemyError as e:
        _db_failed(e)


@contextlib.contextmanager
def _locked():
    """mail_cleanup을 고치는 거래. 거래마다 줄을 다른 순서로 잠가 교착하지 않게 하나씩 돈다(확정하면 풀린다).

    잠금을 쥔 거래가 멈춰도 5초 뒤 DB 오류로 끝난다(부르는 곳이 잡아 기록한다).
    """
    with db.open_session() as s, s.begin():
        s.execute(select(func.set_config("lock_timeout", "5s", True)))
        s.execute(select(func.pg_advisory_xact_lock(LOCK)))
        yield s


def _db_failed(e):
    # 연결 묶음 대기 초과(sqlalchemy TimeoutError) 같은 오류에는 orig가 없어 종류만 기록한다.
    if isinstance(e, DBAPIError):
        log_db_error("mail_cleanup", e)
    else:
        log.error("DB 오류 mail_cleanup: %s", type(e).__name__)


def _clean(start):
    """사본을 지우고 결과를 표시에 적는다. 지운 통수만큼 오래된 표시부터 지운다(이번 시도가 못 본 메일의 표시는 남는다)."""
    t = mail_cleanup.c
    try:
        n, failed = _delete_copies(), None
    except Exception as e:  # IMAP·TLS·소켓 오류 모두. 보내기는 이미 성공했다
        n, failed = 0, type(e).__qualname__
        log.error("인증번호 메일 사본 지우기 실패: %s", failed)  # 예외 문장에는 주소·서버 답이 있을 수 있다
    with _locked() as s:
        if n:
            s.execute(delete(mail_cleanup).where(t.since.in_(select(t.since).order_by(t.since).limit(n))))
            return
        s.execute(update(mail_cleanup).where(t.last_try_at < start).values(last_try_at=start))
        if failed is None:  # 0통은 성공이 아니다(사본이 늦게 생길 수 있다). 1일이 지나면 Gmail이 남기지 않는 것으로 본다
            gone = s.execute(delete(mail_cleanup).where(t.since <= start - GIVE_UP).returning(t.since)).all()
            if gone:
                log.warning("인증번호 메일 사본을 보낸 지 1일 동안 0통 찾아 표시 %d줄을 지운다", len(gone))
            return
        # 실패가 이어지는 동안 알림은 한 번(표시를 적지 못해 줄이 없어도 보낸다). 보내기 전에 확정한다.
        if any(s.execute(select(t.alerted)).scalars()):
            return
        s.execute(update(mail_cleanup).values(alerted=True))
    try:
        send_team(ALERT_SUBJECT, ALERT_BODY.format(failed))
    except MailError as e:
        log.error("사본 지우기 실패 알림을 보내지 못했다: %s", e)
        with _locked() as s:
            s.execute(update(mail_cleanup).values(alerted=False))  # 다음 실패 때 다시 보낸다


def _delete_copies():
    """보낸편지함의 인증번호 메일을 휴지통으로 옮기고 휴지통에서 지운다. 휴지통에서 지운 통수를 돌려준다.

    Gmail은 다른 폴더에서 지운 메일을 기본 설정에서 전체보관함에 남겨 휴지통을 거친다(DEC-991).
    폴더 이름은 언어 설정에 따라 바뀌어 특수 용도 표시(\Sent, \Trash)로 찾는다.
    """
    host, user, password = (os.environ.get(n, "").strip() for n in ("IMAP_HOST", "SMTP_USER", "SMTP_PASSWORD"))
    if not (host and user and password):
        raise ValueError("IMAP_HOST나 SMTP_USER·SMTP_PASSWORD가 비었다")
    # context를 넘겨야 서버 인증서를 확인한다(S8 ①의 STARTTLS와 같다).
    imap = imaplib.IMAP4_SSL(host, ssl_context=ssl.create_default_context(), timeout=TIMEOUT)
    try:
        imap.login(user, password)
        folders = _ok(imap.list())
        sent, trash = _folder(folders, rb"\sent"), _folder(folders, rb"\trash")
        if uids := _codes(imap, sent):
            _ok(imap.uid("MOVE", uids, trash))
        if uids := _codes(imap, trash):
            _ok(imap.uid("STORE", uids, "+FLAGS.SILENT", r"(\Deleted)"))
            _ok(imap.uid("EXPUNGE", uids))  # 휴지통 전체가 아니라 표시한 우리 메일만 지운다(UIDPLUS)
        return len(uids.split(",")) if uids else 0
    finally:
        with contextlib.suppress(Exception):
            imap.logout()


def _ok(result):
    typ, data = result
    if typ != "OK":  # NO 답은 imaplib이 예외로 내지 않는다
        raise imaplib.IMAP4.error(typ)
    return data


def _folder(lines, use):
    """LIST 응답에서 특수 용도 표시가 붙은 폴더 이름. 받은 모양(따옴표째) 그대로 다음 명령에 넘긴다."""
    for line in lines:
        m = re.fullmatch(rb'\(([^)]*)\) (?:"[^"]*"|NIL) (.+)', line) if isinstance(line, bytes) else None
        if m and use in m[1].lower().split():
            return m[2].decode()
    raise imaplib.IMAP4.error("특수 용도 폴더가 없다")


def _codes(imap, folder):
    """폴더를 열고 제목 전체가 인증번호 메일인 메일의 UID들("1,5"). SEARCH SUBJECT는 부분 일치라 제목을 받아 거른다."""
    _ok(imap.select(folder))
    found = _ok(imap.uid("SEARCH", "SUBJECT", "Konnect"))[0].split()
    if not found:
        return ""
    data = _ok(imap.uid("FETCH", b",".join(found).decode(), "(UID BODY.PEEK[HEADER.FIELDS (SUBJECT)])"))
    uids = []
    for i, item in enumerate(data):
        if isinstance(item, tuple):  # (머리, 제목 줄). UID는 머리나 그 뒤 조각에 온다
            rest = data[i + 1] if i + 1 < len(data) and isinstance(data[i + 1], bytes) else b""
            uid = re.search(rb"UID (\d+)", item[0] + rest)
            subject = BytesHeaderParser(policy=default).parsebytes(item[1])["Subject"]
            if uid and subject and CODE_SUBJECT.fullmatch(subject):
                uids.append(uid[1].decode())
    return ",".join(uids)
