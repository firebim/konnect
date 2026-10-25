# 모든 구글 계정의 주소 정리(결정 2026-10-25-google-oauth-login, account 명세 4-1절) 시험. 가짜 키만 쓴다.
# Gmail은 normalize_email과 같은 규칙이고, 그 밖의 도메인은 소문자로만 맞춘다. 점과 '+'는 도메인마다 뜻이 달라 지우지 않는다.
import pytest

from konnect.account.email import EmailError, email_hash, normalize_address, normalize_email


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    monkeypatch.setenv("EMAIL_HASH_KEY", "test-email-hash-key-000000000000")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)


@pytest.mark.parametrize("text, normalized", [
    ("konnect.sample01@gmail.com", "konnectsample01@gmail.com"),
    (" Konnect.Sample01+abc@GMAIL.com ", "konnectsample01@gmail.com"),
    ("konnect.sample01@googlemail.com", "konnectsample01@gmail.com"),  # googlemail.com은 Gmail의 다른 이름이다
    ("John.Doe+x@Kookmin.AC.KR", "john.doe+x@kookmin.ac.kr"),  # 다른 도메인은 점과 '+'를 그대로 둔다
    ("a.b@corp.example.com", "a.b@corp.example.com"),
    ("konnect.sample01", "konnectsample01@gmail.com"),  # 아이디만 적으면 Gmail이다(SIGNUP_TEST_EMAILS의 옛 모양)
])
def test_passes(text, normalized):
    assert normalize_address(text) == normalized


@pytest.mark.parametrize("text", ["konnect.sample01@gmail.com", "John.Doe+x@kookmin.ac.kr", "a.b"])
def test_idempotent(text):
    once = normalize_address(text)
    assert normalize_address(once) == once


@pytest.mark.parametrize("text", [
    "konnect.sample01", "Konnect.Sample01+abc", "a" * 64, "a.b+c", "x@gmail.com",
])
def test_gmail_same_as_normalize_email(text):
    # 이미 쌓인 users.email·해지 기록과 맞아야 한다. Gmail 규칙을 바꾸지 않는다.
    assert normalize_address(text) == normalize_email(text)[0]


@pytest.mark.parametrize("text", [
    "", "   ", "@", "@corp.com", "a@", "a@corp", "a@.com", "a@corp..com", "a b@corp.com", "a@c orp.com",
    "a@b@corp.com", "홍길동@corp.com", "a@회사.com", "\u212aonnect@corp.com",  # 켈빈 기호
    "a" * 250 + "@corp.com", "a\nb@corp.com",
])
def test_invalid(text):
    with pytest.raises(EmailError) as e:
        normalize_address(text)
    assert str(e.value) == e.value.code
    assert text.strip() == "" or text.strip() not in str(e.value)  # 오류 문장에 주소를 담지 않는다


def test_email_hash_any_domain():
    # 해지 기록의 이메일 값. 모든 도메인에 쓸 수 있고, 같은 주소는 같은 값이다.
    h = email_hash("John.Doe@Kookmin.AC.KR")
    assert h == email_hash("john.doe@kookmin.ac.kr")
    assert len(h) == 64 and int(h, 16) >= 0
    assert h != email_hash("johndoe@kookmin.ac.kr")  # 점이 다르면 다른 주소다
    assert h != email_hash("john.doe@gmail.com")
