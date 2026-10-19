# 인증번호 규칙(account 명세 4-2, 6-2, 6-3, 10절, 작업 목록 server.md S7) 시험. 가짜 키와 가짜 시계를 쓴다.
import hashlib
import hmac
from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from konnect.account.codes import check_code, drop_expired_codes, new_code
from konnect.account.email import email_key
from konnect.core.tables.account import login_codes

MIN = timedelta(minutes=1)
EMAIL = "s7.codetest01"


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    # --env-file로 실행해도 .env의 값 대신 가짜 키를 쓴다.
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    monkeypatch.setenv("EMAIL_HASH_KEY", "test-email-hash-key-000000000000")


def fails(fn, *args):
    """api_error의 (상태, detail)."""
    with pytest.raises(HTTPException) as e:
        fn(*args)
    return e.value.status_code, e.value.detail


def other(code):
    return f"{(int(code) + 1) % 10**6:06d}"


def row(conn):
    return conn.execute(select(login_codes).where(login_codes.c.email_key == email_key(EMAIL))).one_or_none()


def test_new_code_keeps_only_hash(conn, fake_clock):
    code, expires_at, resend_at = new_code(conn, EMAIL)
    assert len(code) == 6 and code.isdigit()
    assert (expires_at, resend_at) == (fake_clock.now + 10 * MIN, fake_clock.now + MIN)
    r = row(conn)
    key = email_key(EMAIL)
    assert r.email_key == key
    assert r.code_hash == hmac.new(b"test-auth-secret-0000000000000000", (key + code).encode(), hashlib.sha256).hexdigest()
    assert not any(code in str(v) or "codetest" in str(v) for v in r)  # 번호와 이메일은 DB에 없다
    assert (r.wrong_count, r.last_wrong_at, r.locked_until) == (0, None, None)


def test_right_code_deletes_row(conn, fake_clock):
    code, _, _ = new_code(conn, EMAIL)
    fake_clock.now += 9 * MIN
    check_code(conn, "s7codetest01+x", code)  # 정리한 주소가 같으면 같은 이메일이다
    assert row(conn) is None


def test_expired(conn, fake_clock):
    assert fails(check_code, conn, EMAIL, "123456") == (400, {"code": "code_expired"})  # 받은 번호가 없다
    code, _, _ = new_code(conn, EMAIL)
    fake_clock.now += 10 * MIN
    assert fails(check_code, conn, EMAIL, code) == (400, {"code": "code_expired"})
    assert row(conn).wrong_count == 0  # 지난 번호는 틀린 횟수로 세지 않는다


def test_new_code_replaces_old(conn, fake_clock):
    old, _, _ = new_code(conn, EMAIL)
    fake_clock.now += MIN
    new, _, _ = new_code(conn, EMAIL)
    if old != new:
        assert fails(check_code, conn, EMAIL, old) == (400, {"code": "code_mismatch", "wrong_count": 1})
    check_code(conn, EMAIL, new)


def test_too_soon(conn, fake_clock):
    fake_clock.now += timedelta(milliseconds=500)  # 시각은 초까지 낸다(6-1절)
    new_code(conn, EMAIL)
    fake_clock.now += 59 * timedelta(seconds=1)
    resend_at = "2026-10-26T09:01:00+09:00"
    assert fails(new_code, conn, "s7codetest01") == (429, {"code": "too_soon", "resend_at": resend_at})
    fake_clock.now += timedelta(seconds=1)
    new_code(conn, EMAIL)


def test_lock(conn, fake_clock):
    code, _, _ = new_code(conn, EMAIL)
    for n in range(1, 5):
        assert fails(check_code, conn, EMAIL, other(code)) == (400, {"code": "code_mismatch", "wrong_count": n})
    fake_clock.now += MIN
    code, _, _ = new_code(conn, "s7codetest01+again")  # 다시 받아도 이어서 센다
    until = (fake_clock.now + 10 * MIN).isoformat()
    locked = (429, {"code": "locked", "until": until})
    assert fails(check_code, conn, "S7.CodeTest01", other(code)) == locked
    fake_clock.now += 9 * MIN
    assert fails(check_code, conn, EMAIL, code) == locked  # 잠긴 동안은 맞는 번호도 막는다
    assert fails(new_code, conn, EMAIL) == locked
    fake_clock.now += MIN
    code, _, _ = new_code(conn, EMAIL)  # 10분 뒤에는 0부터 센다
    assert fails(check_code, conn, EMAIL, other(code)) == (400, {"code": "code_mismatch", "wrong_count": 1})


def test_old_wrong_resets_without_drop(conn, fake_clock):
    code, _, _ = new_code(conn, EMAIL)
    fails(check_code, conn, EMAIL, other(code))
    fake_clock.now += 30 * MIN
    code, _, _ = new_code(conn, EMAIL)  # 지우기가 잠긴 줄을 건너뛰었어도 틀린 지 30분이면 0부터 센다
    assert fails(check_code, conn, EMAIL, other(code)) == (400, {"code": "code_mismatch", "wrong_count": 1})


def test_drop_without_wrong(conn, fake_clock):
    new_code(conn, EMAIL)
    fake_clock.now += 10 * MIN - timedelta(seconds=1)
    drop_expired_codes(conn)
    assert row(conn) is not None
    fake_clock.now += timedelta(seconds=1)
    drop_expired_codes(conn)
    assert row(conn) is None


def test_drop_with_wrong(conn, fake_clock):
    code, _, _ = new_code(conn, EMAIL)
    fails(check_code, conn, EMAIL, other(code))
    fake_clock.now += 10 * MIN
    drop_expired_codes(conn)
    assert (row(conn).code_hash, row(conn).wrong_count) == (None, 1)  # 번호만 비우고 틀린 횟수는 남는다
    fake_clock.now += 20 * MIN
    drop_expired_codes(conn)
    assert row(conn) is None


def test_drop_keeps_new_code(conn, fake_clock):
    code, _, _ = new_code(conn, EMAIL)
    fails(check_code, conn, EMAIL, other(code))
    fake_clock.now += 25 * MIN
    code, _, _ = new_code(conn, EMAIL)
    fake_clock.now += 5 * MIN
    drop_expired_codes(conn)  # 틀린 지 30분이라 틀린 기록은 지우고, 그사이 받은 번호는 둔다
    assert (row(conn).wrong_count, row(conn).last_wrong_at) == (0, None)
    check_code(conn, EMAIL, code)
