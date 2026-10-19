# 인증번호 메일과 팀 알림(account 명세 4-2절, 작업 목록 server.md S8 ①) 시험.
# 가짜 smtplib.SMTP만 쓰고 메일 서버에 연결하지 않는다. 주소·이름은 가짜다.
import smtplib
import ssl
import traceback

import pytest

from konnect.account.mail import MailError, send_code, send_team

TO = "Konnect.Sample01+abc@gmail.com"  # 적은 주소(DIFF-031)
CODE = "482913"
PASSWORD = "fake-app-password"
BODY = f"Konnect 인증번호는 {CODE}이에요. 10분 안에 입력해 주세요. 요청하지 않았다면 이 메일은 무시해 주세요."


class Fake:
    """가짜 smtplib.SMTP. fail에 단계 이름(connect·starttls·login·send·quit)과 그때 낼 예외를 넣는다."""

    sessions = []
    fail = {}

    def __init__(self, host, port, local_hostname=None, timeout=None):
        self.args, self.local_hostname, self.calls, self.sent = (host, port, timeout), local_hostname, [], []
        Fake.sessions.append(self)
        self._step("connect")

    def _step(self, name):
        self.calls.append(name)
        if name in Fake.fail:
            raise Fake.fail[name]

    def quit(self):
        self._step("quit")

    def close(self):
        self.calls.append("close")

    def starttls(self, *, context):
        self.context = context
        self._step("starttls")

    def login(self, user, password):
        self.login_args = (user, password)
        self._step("login")

    def send_message(self, msg):
        self._step("send")
        self.sent.append(msg)

    def set_debuglevel(self, level):
        raise AssertionError("set_debuglevel은 비밀번호와 인증번호를 찍는다")


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch):
    # --env-file로 실행해도 .env의 값 대신 가짜 값을 쓴다. 기본은 서버(COOKIE_SECURE=1)다.
    Fake.sessions, Fake.fail = [], {}
    monkeypatch.setattr(smtplib, "SMTP", Fake)
    for name, value in {
        "SMTP_HOST": "smtp.example.com", "SMTP_PORT": "587", "SMTP_USER": "team@example.com",
        "SMTP_PASSWORD": PASSWORD, "MAIL_FROM": "Konnect <team@example.com>",
        "TEAM_GMAIL": "team@example.com", "COOKIE_SECURE": "1",
    }.items():
        monkeypatch.setenv(name, value)


def test_send_code():
    send_code(TO, CODE)
    [s] = Fake.sessions
    assert s.args == ("smtp.example.com", 587, 10)
    assert s.calls == ["connect", "starttls", "login", "send", "quit", "close"]
    assert s.local_hostname == "konnect"  # 기본은 이 컴퓨터 이름을 EHLO로 보내 메일 머리에 남는다
    # 인증서를 확인하는 context여야 한다. smtplib 기본(context 없음)은 확인하지 않는다.
    assert s.context.verify_mode == ssl.CERT_REQUIRED and s.context.check_hostname
    assert s.login_args == ("team@example.com", PASSWORD)
    [msg] = s.sent
    assert msg["To"] == TO  # 적은 주소 그대로
    assert msg["From"] == "Konnect <team@example.com>"
    assert msg["Subject"] == f"[Konnect] 인증번호 {CODE}"
    assert msg.get_content() == BODY + "\n"
    assert b"=?utf-8?" in msg.as_bytes().lower()  # 한국어 제목을 메일 머리 규칙대로 바꿔 넣는다


def test_port_default(monkeypatch):
    monkeypatch.delenv("SMTP_PORT")
    send_code(TO, CODE)
    assert Fake.sessions[0].args[1] == 587


def test_send_team():
    send_team("[Konnect] 알림 제목", "알림 본문")
    [msg] = Fake.sessions[0].sent
    assert msg["To"] == "team@example.com" and msg["From"] == "Konnect <team@example.com>"
    assert msg["Subject"] == "[Konnect] 알림 제목" and msg.get_content() == "알림 본문\n"


@pytest.mark.parametrize("step, exc", [
    ("connect", ConnectionRefusedError()),
    ("connect", TimeoutError()),
    ("starttls", smtplib.SMTPNotSupportedError("STARTTLS extension not supported by server.")),
    ("starttls", ssl.SSLCertVerificationError("certificate verify failed")),
    ("login", smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")),
    ("send", smtplib.SMTPRecipientsRefused({TO: (550, f"5.1.1 <{TO}> does not exist".encode())})),
    ("send", smtplib.SMTPDataError(554, f"rejected {CODE} {PASSWORD}".encode())),
])
def test_failure_hides_values(step, exc):
    Fake.fail[step] = exc
    with pytest.raises(MailError) as e:
        send_code(TO, CODE)
    assert type(exc).__name__ in str(e.value)
    # 원래 예외(받는 주소·서버 답 글)가 traceback에 실리지 않는다.
    text = "".join(traceback.format_exception(e.value)) + repr(e.value)
    for value in (TO, "Sample01", CODE, PASSWORD):
        assert value not in text
    # 실패한 단계에서 멈추고(STARTTLS가 안 되면 로그인하지 않는다) QUIT 없이 연결을 닫는다.
    calls = Fake.sessions[0].calls
    assert (calls == ["connect"]) if step == "connect" else (calls[-2:] == [step, "close"] and "quit" not in calls)


@pytest.mark.parametrize("exc", [
    smtplib.SMTPResponseException(421, b"4.7.0 Try again later"), TimeoutError(), smtplib.SMTPServerDisconnected(),
])
def test_quit_failure_is_sent(exc):
    # 보내기(DATA에 250)가 끝난 뒤 QUIT이 실패해도 메일은 갔다. 오류로 내면 S11이 502를 내 받은 번호를 버리게 한다.
    Fake.fail["quit"] = exc
    send_code(TO, CODE)
    assert Fake.sessions[0].calls[-3:] == ["send", "quit", "close"]


@pytest.mark.parametrize("send", [send_code, send_team])
def test_dev_pc_prints_subject(monkeypatch, capsys, send):
    # 개발 PC(SMTP_HOST 비고 COOKIE_SECURE=0): 메일 대신 제목만 찍는다(인증번호는 제목에 있다).
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("COOKIE_SECURE", "0")
    if send is send_code:
        send_code(TO, CODE)
        expect, hidden = CODE, (TO, "Sample01")
    else:
        send_team("[Konnect 파기] 동문 정보 파기 요청 1건", "김가명 25학번")
        expect, hidden = "[Konnect 파기] 동문 정보 파기 요청 1건", ("김가명", "team@example.com")
    out = capsys.readouterr()
    assert expect in out.out
    assert not any(v in out.out + out.err for v in hidden)
    assert not Fake.sessions


@pytest.mark.parametrize("cookie_secure", [None, "", "1", " 0"])
@pytest.mark.parametrize("send", [lambda: send_code(TO, CODE), lambda: send_team("제목", "본문")])
def test_server_without_host(monkeypatch, capsys, cookie_secure, send):
    # 서버에서 SMTP_HOST가 비면 번호를 찍지 않고 오류다(서버 기록에 번호가 남지 않게).
    monkeypatch.delenv("SMTP_HOST")
    if cookie_secure is None:
        monkeypatch.delenv("COOKIE_SECURE")
    else:
        monkeypatch.setenv("COOKIE_SECURE", cookie_secure)
    with pytest.raises(MailError):
        send()
    out = capsys.readouterr()
    assert out.out == out.err == ""
    assert not Fake.sessions


@pytest.mark.parametrize("name, value", [
    ("SMTP_USER", ""), ("SMTP_PASSWORD", ""), ("MAIL_FROM", ""), ("TEAM_GMAIL", ""), ("SMTP_PORT", "abc"),
])
def test_bad_setting(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(MailError) as e:
        send_team("제목", "본문")
    assert PASSWORD not in str(e.value)
    assert not any(s.calls[1:] for s in Fake.sessions)  # 로그인·보내기까지 가지 않는다
