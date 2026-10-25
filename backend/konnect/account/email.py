# 이메일 정리와 키(account 명세 3-2, 4-1, 6-2절). 가입, 이미 가입한 이메일 판정, 인증번호 잠금, 해지 기록이 모두
# 이 함수로 정리하고 비교한다. 정리 규칙이나 키 다루기(strip, UTF-8, hex)를 바꾸면 이미 쌓인 users.email·해지 기록과
# 맞지 않는다(EMAIL_HASH_KEY를 바꾼 것과 같다). 10/26 실제 가입 뒤에는 바꾸지 않는다.
import hashlib
import hmac
import os
import re

GMAIL = "@gmail.com"
KOOKMIN = "@kookmin.ac.kr"
# 3-2절 5단계: '+' 앞은 영문·숫자·점, '+' 뒤는 영문·숫자·`.`·`_`·`-`. ASCII만 받는다(전각·한글·켈빈 기호는 거절).
ID = re.compile(r"[A-Za-z0-9.]+(\+[A-Za-z0-9._-]*)?")


class EmailError(Exception):
    """아이디 검사 실패. code는 6-2절의 email_empty·email_kookmin·email_has_at·email_invalid다.
    오류 문장에 주소를 담지 않는다(str(e) == code). ValueError가 아니어서 Pydantic 검사 안에서 불려도
    입력값을 되돌려 주는 422로 바뀌지 않는다."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def normalize_email(text):
    """3-2절 순서로 검사하고 (정리한 주소, 적은 주소)를 돌려준다. 키 없이 돈다(운영 명령, 5-1절).
    text는 아이디, 주소 전체, 정리한 주소 무엇이든 된다. 정리한 주소를 다시 넣어도 같은 값이 나온다.
    정리한 주소: 소문자로 바꾸고 '+'부터 끝까지 지운 뒤 점을 지운다(4-1절). 적은 주소: 인증번호를 보낼 주소(DIFF-031)."""
    s = text.strip()  # 앞뒤 빈칸은 뗀다(시안의 trim과 같다).
    if s[-len(GMAIL):].lower() == GMAIL:
        s = s[: -len(GMAIL)]
    if s[-len(KOOKMIN):].lower() == KOOKMIN:
        raise EmailError("email_kookmin")
    if not s:
        raise EmailError("email_empty")
    if "@" in s or any(c.isspace() for c in s):  # 빈칸은 탭·줄바꿈·전각 빈칸도 친다.
        raise EmailError("email_has_at")
    # 점이 맨 앞·맨 끝이거나 이어지면 메일 주소 규칙(RFC 5321)에 맞지 않아 Gmail SMTP가 거절할 수 있다.
    # 64자는 그 규칙의 아이디 상한이다.
    if not ID.fullmatch(s) or s.startswith(".") or s.endswith(".") or ".." in s or len(s) > 64:
        raise EmailError("email_invalid")
    # ASCII만 남은 뒤에 소문자로 바꾼다. 먼저 바꾸면 켈빈 기호 같은 글자가 k가 되어 남의 주소와 겹친다.
    return s.lower().split("+")[0].replace(".", "") + GMAIL, s + GMAIL


GMAIL_DOMAINS = ("gmail.com", "googlemail.com")  # googlemail.com은 Gmail의 다른 이름이라 같은 메일함이다
# 그 밖의 도메인: 출력 가능한 ASCII만(전각·한글·켈빈 기호는 거절). 빈칸·@는 아이디에 없고, 도메인에는 점이 하나 이상 있다.
OTHER = re.compile(r"[!-?A-~]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")


def normalize_address(text):
    """모든 구글 계정의 주소를 정리한다(결정 2026-10-25-google-oauth-login). 아이디만 적었거나 Gmail이면 normalize_email과
    같은 규칙(이미 쌓인 users.email·해지 기록과 맞는다)이고, 그 밖의 도메인은 소문자로만 맞춘다. 점과 '+'는 도메인마다
    뜻이 달라 지우지 않는다. 정리한 주소를 다시 넣어도 같은 값이 나온다. 키 없이 돈다."""
    s = text.strip()
    local, at, domain = s.rpartition("@")
    if not at:
        return normalize_email(s)[0]
    if domain.lower() in GMAIL_DOMAINS:
        return normalize_email(local + GMAIL)[0]
    if len(s) > 254 or not OTHER.fullmatch(s):  # 254자는 메일 주소 규칙(RFC 5321)의 상한이다
        raise EmailError("email_invalid")
    return s.lower()


def secret(name):
    """키를 부를 때 환경변수에서 읽는다(불러올 때 읽지 않는다). 앞뒤 빈칸은 뗀다(서버를 옮길 때 섞여도 같은 값이 되게).
    비었거나 32자보다 짧거나, 서버(COOKIE_SECURE가 정확히 "0"이 아님)에서 .env.example의 예시 값(dev-only-)이면
    RuntimeError다. AUTH_SECRET이 EMAIL_HASH_KEY와 같아도 RuntimeError다(운영자가 받는 키로 AUTH_SECRET을 알게 된다).
    오류 문장에는 변수 이름만 적는다. S7·S9도 AUTH_SECRET을 이것으로 읽는다."""
    key = os.environ.get(name, "").strip()
    if len(key) < 32 or (key.startswith("dev-only-") and os.environ.get("COOKIE_SECURE") != "0"):
        raise RuntimeError(f"{name} 값이 비었거나 32자보다 짧거나, 서버에서 예시 값이다. .env나 Vercel 환경변수를 확인한다.")
    if name == "AUTH_SECRET" and key == os.environ.get("EMAIL_HASH_KEY", "").strip():
        raise RuntimeError("AUTH_SECRET 값이 EMAIL_HASH_KEY와 같다. 따로 만든다.")
    return key.encode()


# 두 함수는 주소를 다시 정리한다. 정리하지 않은 주소를 넘겨도 잠금·다시 가입 거절을 비켜 가지 못한다.
def email_key(address):
    """계정이 생기기 전 기록(login_codes)의 키. HMAC-SHA256(AUTH_SECRET, 정리한 주소)의 hex 64자(4-1절)."""
    return hmac.new(secret("AUTH_SECRET"), normalize_email(address)[0].encode(), hashlib.sha256).hexdigest()


def email_hash(address):
    """해지 기록의 이메일 값. HMAC-SHA256(EMAIL_HASH_KEY, 정리한 주소)의 hex 64자(4-1, 4-9절). AUTH_SECRET 없이 돈다.
    모든 구글 계정의 주소를 받는다(normalize_address). Gmail은 전과 같은 값이다."""
    return hmac.new(secret("EMAIL_HASH_KEY"), normalize_address(address).encode(), hashlib.sha256).hexdigest()
