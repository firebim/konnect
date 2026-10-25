# 인증번호 받기·확인 API(account 명세 6-2, 6-3, 2-2, 4-9, 10절, 작업 목록 server.md S11) 시험.
# 메일은 가짜로 바꿔 보낸 번호를 받는다. 가짜 키와 가짜 시계를 쓴다.
import base64
import json
from datetime import date, datetime, timedelta
from http.cookies import SimpleCookie
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks
from sqlalchemy import select, update
from test_tables_account import add_user

from konnect.account import mail
from konnect.account.email import email_hash, email_key
from konnect.account.mail import MailError
from konnect.account.session import SESSION
from konnect.account.signup import SIGNUP
from konnect.api.main import app
from konnect.core import clock
from konnect.core.tables.account import login_codes, mail_cleanup, sessions, termination_records, users

MIN = timedelta(minutes=1)


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    # --env-file로 실행해도 .env의 값 대신 가짜 값을 쓴다.
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    monkeypatch.setenv("EMAIL_HASH_KEY", "test-email-hash-key-000000000000")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)  # 없으면 서버로 본다
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2000-01-01T00:00:00+09:00")
    monkeypatch.delenv("SIGNUP_TEST_EMAILS", raising=False)


@pytest.fixture
def outbox(monkeypatch):
    """보낸 메일 mails=[(받는 주소, 번호)]와 응답 뒤 사본 지우기에 넘긴 시각 cleaned."""
    box = SimpleNamespace(mails=[], cleaned=[])
    monkeypatch.setattr(mail, "send_code", lambda to, code: box.mails.append((to, code)))
    monkeypatch.setattr(mail, "clean_marked", box.cleaned.append)
    return box


def ask(client, email_id):
    return client.post("/api/auth/code", json={"email_id": email_id})


def verify(client, email_id, code):
    return client.post("/api/auth/verify", json={"email_id": email_id, "code": code})


def error(response):
    return response.status_code, response.json()["detail"]


def last_code(outbox):
    return outbox.mails[-1][1]


def other(code):
    return f"{(int(code) + 1) % 10**6:06d}"


def cookie(response, name):
    return SimpleCookie(response.headers["set-cookie"])[name]


def cookie_data(response, name):
    body = cookie(response, name).value.partition(".")[0]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def code_row(conn, address):
    return conn.execute(select(login_codes).where(login_codes.c.email_key == email_key(address))).one_or_none()


def test_code_sends_to_written_address(client, outbox, fake_clock):
    r = ask(client, " Konnect.Sample01+abc@Gmail.com ")
    assert r.status_code == 200
    assert r.json() == {
        "sent_to": "Konnect.Sample01+abc@gmail.com",
        "expires_at": "2026-10-26T09:10:00+09:00",
        "resend_at": "2026-10-26T09:01:00+09:00",
    }
    assert [to for to, _ in outbox.mails] == ["Konnect.Sample01+abc@gmail.com"]
    assert outbox.cleaned == [None]  # 개발 PC(SMTP_HOST 없음)는 지울 사본이 없다
    assert cookie(r, SIGNUP)["max-age"] == "0"  # 가입 중 쿠키를 지운다


def test_copies_marked_before_response(client, outbox, conn, fake_clock, monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.invalid")  # 보내기는 가짜다. 서버처럼 표시를 적게 한다
    # 개발 DB에 남은 다른 표시를 다시 지우려 IMAP·알림 메일로 나가지 않게 앱 전체의 다시 지우기를 끈다.
    monkeypatch.setitem(app.dependency_overrides, mail.retry_cleanup, lambda: None)
    mark = select(mail_cleanup.c.since).where(mail_cleanup.c.since == fake_clock.now)
    # 응답 뒤 작업이 돌지 못해도(Vercel에서 함수가 멈춤) 표시는 요청 거래에서 응답과 함께 확정된다(4-2절 '늦어도 1일').
    with monkeypatch.context() as m:
        m.setattr(BackgroundTasks, "__call__", skip_background)
        ask(client, "s11mark01")
    assert conn.execute(mark).all() == [(fake_clock.now,)]
    assert outbox.cleaned == []
    # 응답 뒤에는 그 시각으로 지우기만 돈다.
    fake_clock.now += MIN
    ask(client, "s11mark02")
    assert outbox.cleaned == [fake_clock.now]


async def skip_background(self):
    pass


@pytest.mark.parametrize(
    "email_id, code",
    [("", "email_empty"), ("s11@kookmin.ac.kr", "email_kookmin"), ("s11 x", "email_has_at"), ("s11_x", "email_invalid")],
)
def test_code_email_errors(client, outbox, email_id, code):
    assert error(ask(client, email_id)) == (400, {"code": code})
    assert outbox.mails == []


def test_signup_closed_except_test_emails(client, outbox, fake_clock, monkeypatch):
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2026-10-25T15:00:00+00:00")
    monkeypatch.setenv("SIGNUP_TEST_EMAILS", "S11.Tester01@gmail.com, s11tester02")
    fake_clock.now = datetime(2026, 10, 23, 9, 0, tzinfo=clock.KST)
    closed = (403, {"code": "signup_closed", "open_at": "2026-10-26T00:00:00+09:00"})
    assert error(ask(client, "s11outsider01")) == closed
    assert error(verify(client, "s11outsider01", "123456")) == closed
    assert outbox.mails == []
    # 명단은 정리한 주소로 견준다.
    assert ask(client, "s11tester01+x").status_code == 200
    assert ask(client, "S11.Tester02").status_code == 200
    assert verify(client, "s11tester02", last_code(outbox)).json() == {"result": "new"}
    # 번호를 받은 뒤 명단에서 빠지면 맞는 번호도 403이다.
    monkeypatch.setenv("SIGNUP_TEST_EMAILS", "s11tester02")
    assert error(verify(client, "s11tester01", outbox.mails[0][1])) == closed
    fake_clock.now = datetime(2026, 10, 26, 0, 0, tzinfo=clock.KST)
    assert ask(client, "s11outsider01").status_code == 200


def test_bad_signup_settings_stop(client, outbox, fake_clock, monkeypatch):
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2026-10-26T00:00:00+09:00")
    monkeypatch.setenv("SIGNUP_TEST_EMAILS", "s11tester01, s11.secret@kookmin")  # 도메인에 점이 없는 항목
    fake_clock.now = datetime(2026, 10, 23, 9, 0, tzinfo=clock.KST)
    with pytest.raises(RuntimeError) as e:
        ask(client, "s11tester01")
    assert "s11" not in str(e.value)  # 문장에 주소를 담지 않는다
    for value in ("", "2026-10-26T00:00:00"):  # 없거나 시간대가 없으면 막기를 풀지 않고 멈춘다
        monkeypatch.setenv("SIGNUP_OPEN_AT", value)
        with pytest.raises(RuntimeError):
            ask(client, "s11tester01")
    assert outbox.mails == []
    # 연 뒤에는 명단을 읽지 않는다.
    monkeypatch.setenv("SIGNUP_OPEN_AT", "2026-10-26T00:00:00+09:00")
    fake_clock.now = datetime(2026, 10, 26, 0, 0, tzinfo=clock.KST)
    assert ask(client, "s11tester01").status_code == 200


def test_too_soon(client, outbox, fake_clock):
    ask(client, "s11soon01")
    fake_clock.now += timedelta(seconds=59)
    assert error(ask(client, "s11.soon01+x")) == (429, {"code": "too_soon", "resend_at": "2026-10-26T09:01:00+09:00"})
    fake_clock.now += timedelta(seconds=1)
    assert ask(client, "s11soon01").status_code == 200
    assert len(outbox.mails) == 2


def test_mail_failed_keeps_old_code(client, outbox, fake_clock, monkeypatch):
    ask(client, "s11mail01")
    code = last_code(outbox)
    fake_clock.now += MIN

    def fail(to, code):
        raise MailError("SMTPException")

    monkeypatch.setattr(mail, "send_code", fail)
    assert error(ask(client, "s11mail01")) == (502, {"code": "mail_failed"})
    assert outbox.cleaned == [None]  # 보내지 못하면 사본 지우기를 부르지 않는다
    # 5xx라 새 번호는 되돌려지고 앞 번호가 그대로 맞는다.
    assert verify(client, "s11mail01", code).json() == {"result": "new"}


def test_verify_new_user(client, outbox, conn):
    ask(client, "S11.New01")
    r = verify(client, "s11new01+x", last_code(outbox))
    assert r.json() == {"result": "new"}
    data = cookie_data(r, SIGNUP)
    assert (data["email"], data["sent_to"], data["role"]) == ("s11new01@gmail.com", "s11new01+x@gmail.com", None)
    assert conn.execute(select(users).where(users.c.email == "s11new01@gmail.com")).first() is None  # 계정은 아직 없다
    assert code_row(conn, "s11new01") is None  # 맞은 번호의 줄은 지운다


def test_verify_member(client, outbox, conn, fake_clock):
    uid = add_user(conn, email="s11member01@gmail.com", role="alumni")
    ask(client, "S11.Member01")
    r = verify(client, "S11.Member01", last_code(outbox))
    assert r.json() == {"result": "member", "role": "alumni", "onboarded": False}
    assert cookie(r, SESSION).value
    assert conn.execute(select(sessions.c.user_id).where(sessions.c.user_id == uid)).all() == [(uid,)]
    conn.execute(update(users).where(users.c.id == uid).values(onboarded_at=fake_clock.now))
    fake_clock.now += MIN
    ask(client, "s11member01")
    assert verify(client, "s11member01", last_code(outbox)).json() == {"result": "member", "role": "alumni", "onboarded": True}


@pytest.mark.parametrize("code", ["٤٨٢٩١٣", "12345", "1234567", "123456\n", 123456])
def test_verify_code_format(client, code):
    # 아라비아 숫자 '٤٨٢٩١٣'처럼 ASCII가 아닌 숫자도 422다(S7 보안 리뷰).
    assert verify(client, "s11format01", code).status_code == 422


def test_verify_bad_email_is_expired(client):
    # 형식이 틀린 주소로 보낸 번호는 없다(6-3절 '받은 번호가 없다').
    assert error(verify(client, "s11@x", "123456")) == (400, {"code": "code_expired"})


def test_terminated_until_six_months(client, outbox, conn, fake_clock):
    conn.execute(termination_records.insert().values(
        email_hash=email_hash("s11ended01"), reason="시험", notified_at=fake_clock.now - 7 * timedelta(days=1),
        terminated_at=fake_clock.now, expires_at=date(2027, 4, 26),
    ))
    ask(client, "s11.ended01+x")
    code = last_code(outbox)
    assert error(verify(client, "s11.ended01+x", code)) == (403, {"code": "terminated", "until": "2027-04-25"})
    assert code_row(conn, "s11ended01") is None  # 번호는 맞아서 쓰였다
    fake_clock.now = datetime(2027, 4, 26, 0, 0, tzinfo=clock.KST)
    ask(client, "s11ended01")
    assert verify(client, "s11ended01", last_code(outbox)).json() == {"result": "new"}
    assert conn.execute(select(termination_records).where(
        termination_records.c.email_hash == email_hash("s11ended01"))).first() is None


def test_lock_after_five_wrong_with_resend(client, outbox, fake_clock):
    # 'a.b'와 'ab+x'를 같은 이메일로 센다. 다시 받아도 틀린 횟수는 이어진다.
    ask(client, "s11.lock01")
    for n in (1, 2):
        assert error(verify(client, "s11lock01+x", other(last_code(outbox)))) == (400, {"code": "code_mismatch", "wrong_count": n})
    fake_clock.now += MIN
    ask(client, "s11lock01")
    for n in (3, 4):
        assert error(verify(client, "s11.lock01", other(last_code(outbox)))) == (400, {"code": "code_mismatch", "wrong_count": n})
    locked = (429, {"code": "locked", "until": "2026-10-26T09:11:00+09:00"})
    assert error(verify(client, "s11lock01", other(last_code(outbox)))) == locked
    # 4xx 응답에서도 틀린 횟수가 확정돼 받기·확인이 모두 막힌다(S1).
    assert error(ask(client, "s11lock01")) == locked
    assert error(verify(client, "s11lock01", last_code(outbox))) == locked


def test_auth_requests_drop_expired(client, outbox, conn, fake_clock):
    ask(client, "s11old01")
    uid = add_user(conn, email="s11old02@gmail.com")
    conn.execute(sessions.insert().values(token_hash="a" * 64, user_id=uid, max_expires_at=fake_clock.now))
    fake_clock.now += 11 * MIN
    ask(client, "s11other01")  # 다른 이메일의 요청이 지난 기록을 먼저 지운다
    assert code_row(conn, "s11old01") is None
    assert conn.execute(select(sessions).where(sessions.c.user_id == uid)).first() is None


def test_verify_refuses_google_account(client, conn, outbox, fake_clock):
    # 구글 계정으로 가입한 사람은 구글로만 들어온다. 메일함만 읽을 수 있는 사람이 인증번호로 들어오지 못하게 한다.
    add_user(conn, email="s11google01@gmail.com", google_sub="110000000000000000009")
    assert ask(client, "s11google01").status_code == 200
    r = verify(client, "s11google01", last_code(outbox))
    assert error(r) == (403, {"code": "use_google"})
    assert conn.scalar(select(sessions.c.user_id)) is None
