"""인증번호 규칙(account 명세 4-2절, server.md S7): 번호 만들기, 확인, 다시 받기 간격, 잠금, 지난 기록 지우기.

메일은 mail.py(S8), API는 S11이다. login_codes에는 이메일 대신 email_key, 번호 대신
HMAC-SHA256(AUTH_SECRET, email_key + 번호)만 둔다(10절 'DB에는 해시만').
요청이 나란히 돌아도 5번 잠금과 60초 다시 받기를 비켜 가지 못하게, 받기와 확인 모두 줄을 잠그고 읽는다(S5 리뷰).
4xx로 끝나도 get_conn이 확정하므로 틀린 횟수는 남는다.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from konnect.account.email import email_key, secret
from konnect.api.deps import api_error
from konnect.core import clock
from konnect.core.tables.account import login_codes

VALID = timedelta(minutes=10)  # 번호를 쓸 수 있는 시간(DIFF-212)
RESEND = timedelta(seconds=60)  # 다시 받기 간격(DIFF-214)
LIMIT = 5  # 이만큼 틀리면 잠근다(DEC-221)
LOCK = timedelta(minutes=10)
KEEP_WRONG = timedelta(minutes=30)  # 마지막으로 틀린 때부터 이만큼 지나면 틀린 기록을 지운다(INT-042)

c = login_codes.c


def _now():
    # 시각은 초까지 낸다(6-1절). 처음부터 초로 자르면 DB와 응답의 시각이 같다.
    return clock.now().replace(microsecond=0)


def _hash(key, code):
    return hmac.new(secret("AUTH_SECRET"), (key + code).encode(), hashlib.sha256).hexdigest()


def _kst(t):
    # DB에서 읽은 시각은 UTC로 온다. 응답은 한국 시간으로 낸다(6-1절).
    return t.astimezone(clock.KST)


def _locked_row(conn, key, now):
    """줄을 잠그고 읽는다. 잠긴 동안이면 429 locked. 잠금이 풀렸거나 틀린 지 30분이 지난 줄은 틀린 기록을 비워
    0부터 센다(DIFF-196, INT-042). 지우기가 다른 요청이 잠근 줄을 건너뛰어 남은 기록도 여기서 비운다."""
    row = conn.execute(select(login_codes).where(c.email_key == key).with_for_update()).first()
    if row and row.locked_until and row.locked_until > now:
        raise api_error(429, "locked", until=_kst(row.locked_until))
    if row and (row.locked_until or row.last_wrong_at and row.last_wrong_at <= now - KEEP_WRONG):
        row = conn.execute(
            update(login_codes)
            .where(c.email_key == key)
            .values(wrong_count=0, last_wrong_at=None, locked_until=None)
            .returning(login_codes)
        ).one()
    return row


def new_code(conn, address):
    """새 번호를 만들어 앞 번호를 바꾼다(DIFF-213). (번호, 유효 끝, 다시 받을 수 있는 때)를 돌려준다.
    잠긴 동안 429 locked, 앞 번호를 받은 지 60초 안이면 429 too_soon. 틀린 횟수는 그대로 둔다(DEC-222).
    메일을 보내지 못해 5xx로 끝나면 get_conn이 되돌려 앞 번호와 다시 받기 간격이 그대로 남는다."""
    key, now = email_key(address), _now()
    code = f"{secrets.randbelow(10**6):06d}"
    new = {"code_hash": _hash(key, code), "code_expires_at": now + VALID, "sent_at": now}
    # 줄이 없으면 만든다. 다른 요청이 같은 줄을 만드는 중이면 그 거래가 끝날 때까지 기다린다.
    made = conn.execute(
        insert(login_codes).values(email_key=key, wrong_count=0, **new).on_conflict_do_nothing().returning(c.email_key)
    ).first()
    if not made:
        # ponytail: 위 INSERT와 아래 잠금 사이에 다른 요청(지우기, 같은 이메일의 확인 성공)이 줄을 지우면
        # row가 None이라 500이 난다. 드물고 다시 받으면 된다.
        row = _locked_row(conn, key, now)
        if row.sent_at + RESEND > now:
            raise api_error(429, "too_soon", resend_at=_kst(row.sent_at + RESEND))
        conn.execute(update(login_codes).where(c.email_key == key).values(**new))
    return code, now + VALID, now + RESEND


def check_code(conn, address, code):
    """맞으면 줄을 지운다(10절). 잠긴 동안 429 locked, 번호가 없거나 10분이 지났으면 400 code_expired,
    틀리면 400 code_mismatch와 wrong_count(1~4), 5번째로 틀리면 429 locked와 until(10분 뒤).
    code가 숫자 6자리인지는 S11이 검사한다(짝 없는 서로게이트 글자는 encode에서 500이 난다)."""
    key, now = email_key(address), _now()
    row = _locked_row(conn, key, now)
    if not row or not row.code_hash or row.code_expires_at <= now:
        raise api_error(400, "code_expired")
    # 번호가 아니라 해시끼리 견준다. 번호를 그대로 견주면 ASCII가 아닌 글자에 compare_digest가 TypeError를 낸다.
    if hmac.compare_digest(_hash(key, code), row.code_hash):
        conn.execute(delete(login_codes).where(c.email_key == key))
        return
    wrong = row.wrong_count + 1
    until = now + LOCK if wrong >= LIMIT else None
    conn.execute(
        update(login_codes).where(c.email_key == key).values(wrong_count=wrong, last_wrong_at=now, locked_until=until)
    )
    if until:
        raise api_error(429, "locked", until=until)
    raise api_error(400, "code_mismatch", wrong_count=wrong)


def _free(*where):
    # 다른 요청이 잠근 줄은 기다리지 않고 건너뛴다(다음 요청이 지운다). 기다리면 메일을 보내는 동안 줄을 잡고 있는
    # 요청 뒤에 모든 인증 요청이 줄을 선다(S7 리뷰).
    return c.email_key.in_(select(c.email_key).where(*where).with_for_update(skip_locked=True))


def drop_expired_codes(conn):
    """지난 인증 기록을 지운다(4-2절 '지우는 때', INT-041, INT-042). 정해진 때 도는 작업이 없어
    /api/auth/*와 GET /api/me가 처리 전에 부른다(12절 질문 3)."""
    now = _now()
    expired = c.code_expires_at <= now
    stale = c.last_wrong_at <= now - KEEP_WRONG
    # 틀린 지 30분이 지났어도 그사이 다시 받은 번호가 아직 유효하면 줄은 두고 틀린 기록만 지운다.
    conn.execute(
        update(login_codes).where(_free(stale, ~expired)).values(wrong_count=0, last_wrong_at=None, locked_until=None)
    )
    # 번호가 지났고 틀린 기록이 없거나 30분 지났으면 줄째 지운다.
    conn.execute(delete(login_codes).where(_free(expired, c.last_wrong_at.is_(None) | stale)))
    # 번호가 지났어도 틀린 기록이 30분 안이면 번호만 비운다.
    conn.execute(update(login_codes).where(_free(expired, c.code_hash.is_not(None))).values(code_hash=None))
