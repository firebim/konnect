# 인증번호 메일과 팀 알림 메일(account 명세 4-2절, 작업 목록 server.md S8 ①). 팀 Gmail SMTP(STARTTLS, 587)로 보낸다.
# 받는 주소·인증번호·SMTP 비밀번호가 서버 기록이나 오류 문장에 남지 않게 한다. set_debuglevel은 쓰지 않는다
# (켜면 로그인 비밀번호와 본문의 인증번호를 찍는다).
import contextlib
import os
import smtplib
import ssl
from email.message import EmailMessage

TIMEOUT = 10  # 초. 연결·읽기 같은 소켓 동작마다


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
