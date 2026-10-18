# 이메일 정리와 키(account 명세 3-2, 4-1, 6-2, 10절, 작업 목록 server.md S6) 시험. 가짜 키만 쓴다.
import pytest

from konnect.account.email import EmailError, email_hash, email_key, normalize_email, secret

AUTH = "test-auth-secret-0000000000000000"
HASH = "test-email-hash-key-000000000000"


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    # --env-file로 실행해도 .env의 값 대신 가짜 키를 쓴다.
    monkeypatch.setenv("AUTH_SECRET", AUTH)
    monkeypatch.setenv("EMAIL_HASH_KEY", HASH)
    monkeypatch.delenv("COOKIE_SECURE", raising=False)  # 없으면 서버로 본다


def code_of(text):
    with pytest.raises(EmailError) as e:
        normalize_email(text)
    return e.value.code


@pytest.mark.parametrize("text, normalized, sent_to", [
    ("konnect.sample01@gmail.com", "konnectsample01@gmail.com", "konnect.sample01@gmail.com"),
    ("X@GMAIL.COM", "x@gmail.com", "X@gmail.com"),
    (" a ", "a@gmail.com", "a@gmail.com"),
    ("a+b.c_d-e", "a@gmail.com", "a+b.c_d-e@gmail.com"),
    ("a.+b", "a@gmail.com", "a.+b@gmail.com"),
    ("a" * 64, "a" * 64 + "@gmail.com", "a" * 64 + "@gmail.com"),
])
def test_passes(text, normalized, sent_to):
    assert normalize_email(text) == (normalized, sent_to)


@pytest.mark.parametrize("text, code", [
    ("a@kookmin.ac.kr", "email_kookmin"),
    ("a@KOOKMIN.AC.KR", "email_kookmin"),
    ("@kookmin.ac.kr", "email_kookmin"),  # 빈 값보다 먼저
    ("a b@kookmin.ac.kr", "email_kookmin"),  # 빈칸보다 먼저
    ("", "email_empty"),
    ("   ", "email_empty"),
    ("@gmail.com", "email_empty"),
    ("a@b.com", "email_has_at"),
    ("a@googlemail.com", "email_has_at"),
    ("a@gmail.com@gmail.com", "email_has_at"),
    ("a b", "email_has_at"),
    ("a\tb", "email_has_at"),
    ("a\u3000b", "email_has_at"),  # 전각 빈칸
    ("a b!", "email_has_at"),  # 쓸 수 없는 글자보다 먼저
    ("홍길동", "email_invalid"),
    ("\uff41\uff42\uff43", "email_invalid"),  # 전각 abc
    ("a\uff20b", "email_invalid"),  # 전각 @
    ("\u212aonnect", "email_invalid"),  # 켈빈 기호. 소문자로 바꾸면 k가 된다
    ("a_b", "email_invalid"),
    ("a-b", "email_invalid"),
    ("a+b+c", "email_invalid"),
    ("a#b", "email_invalid"),
    ("+abc", "email_invalid"),
    ("+", "email_invalid"),
    (".", "email_invalid"),
    ("...", "email_invalid"),
    (".ab", "email_invalid"),
    ("ab.", "email_invalid"),
    ("a..b", "email_invalid"),
    ("a+b.", "email_invalid"),
    ("a+b..c", "email_invalid"),
    ("a\nb", "email_has_at"),
    ("a" * 65, "email_invalid"),
])
def test_codes(text, code):
    assert code_of(text) == code


def test_same_address():
    # 10절: 'Konnect.Sample01+abc'와 'konnectsample01'이 같은 주소다. 인증번호는 적은 주소로 보낸다(DIFF-031).
    assert normalize_email("Konnect.Sample01+abc") == ("konnectsample01@gmail.com", "Konnect.Sample01+abc@gmail.com")
    assert normalize_email("konnectsample01")[0] == "konnectsample01@gmail.com"
    assert normalize_email("a.b")[0] == normalize_email("ab+x")[0]
    # 정리한 주소를 다시 정리해도 같다.
    assert normalize_email("konnectsample01@gmail.com")[0] == "konnectsample01@gmail.com"


def test_normalize_without_keys(monkeypatch):
    monkeypatch.delenv("AUTH_SECRET")
    monkeypatch.delenv("EMAIL_HASH_KEY")
    assert normalize_email("a.b")[0] == "ab@gmail.com"


def test_keys():
    for f in (email_key, email_hash):
        assert f("Konnect.Sample01+abc") == f("konnectsample01") == f("konnectsample01@gmail.com")
        assert len(f("a")) == 64 and int(f("a"), 16) >= 0
    assert email_key("a") != email_hash("a")
    # 이 값이 바뀌면 이미 쌓인 해지 기록과 맞춰 볼 수 없다(4-1절). 정리 규칙이나 키 다루기를 바꾸지 않는다.
    assert email_hash("Konnect.Sample01+abc") == "111a70ce01d4b3c67084b28add4421f0f62d81ce9553bdb8d76c07fd74ba6335"


def test_key_padding_is_stripped(monkeypatch):
    before = email_hash("a")
    monkeypatch.setenv("EMAIL_HASH_KEY", f" {HASH}\n")
    assert email_hash("a") == before


def test_email_hash_without_auth_secret(monkeypatch):
    # 운영 명령은 AUTH_SECRET 없이 돈다(5-1절).
    monkeypatch.delenv("AUTH_SECRET")
    assert email_hash("a")
    with pytest.raises(RuntimeError):
        email_key("a")


def test_key_read_when_called(monkeypatch):
    before = email_key("a")
    monkeypatch.setenv("AUTH_SECRET", AUTH.replace("0", "1"))
    assert email_key("a") != before


@pytest.mark.parametrize("value", [None, "", "   ", "x" * 31, " " + "x" * 31 + " "])
@pytest.mark.parametrize("name, f", [("AUTH_SECRET", email_key), ("EMAIL_HASH_KEY", email_hash)])
def test_bad_key(monkeypatch, name, f, value):
    if value is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError) as e:
        f("konnect.sample01")
    assert name in str(e.value)
    assert "konnect" not in str(e.value) and "konnect" not in repr(e.value)
    if value and value.strip():
        assert value.strip() not in str(e.value)


def test_secret():
    assert secret("AUTH_SECRET") == AUTH.encode()
    assert secret("EMAIL_HASH_KEY") == HASH.encode()


DEV_AUTH = "dev-only-auth-secret-0000000000000000"  # 예전 .env.example의 예시 값(옛 .env를 쓰는 곳을 막는지 본다)
DEV_HASH = "dev-only-email-hash-key-000000000000"


@pytest.mark.parametrize("cookie_secure", [None, "", "1", "true", " 0"])
def test_dev_key_refused_on_server(monkeypatch, cookie_secure):
    # COOKIE_SECURE가 정확히 "0"이 아니면 서버로 보고 예시 키를 거절한다(S6 리뷰).
    monkeypatch.setenv("AUTH_SECRET", DEV_AUTH)
    monkeypatch.setenv("EMAIL_HASH_KEY", DEV_HASH)
    if cookie_secure is not None:
        monkeypatch.setenv("COOKIE_SECURE", cookie_secure)
    for name, f in (("AUTH_SECRET", email_key), ("EMAIL_HASH_KEY", email_hash)):
        with pytest.raises(RuntimeError) as e:
            f("a")
        assert name in str(e.value) and "dev-only" not in str(e.value)


def test_dev_key_on_dev_pc(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", DEV_AUTH)
    monkeypatch.setenv("EMAIL_HASH_KEY", DEV_HASH)
    monkeypatch.setenv("COOKIE_SECURE", "0")
    assert email_key("a") and email_hash("a")


def test_same_keys_refused(monkeypatch):
    # 두 키가 같으면 운영자에게 주는 EMAIL_HASH_KEY로 AUTH_SECRET을 알게 된다(4-1절).
    monkeypatch.setenv("EMAIL_HASH_KEY", f" {AUTH} ")
    with pytest.raises(RuntimeError) as e:
        email_key("a")
    assert "AUTH_SECRET" in str(e.value) and AUTH not in str(e.value)
    assert email_hash("a")  # email_hash는 AUTH_SECRET을 보지 않는다


def test_email_error_is_not_value_error():
    # Pydantic 검사 안에서 불려도 422(입력값을 되돌려 주는 응답)로 바뀌지 않게 한다(S6 리뷰).
    assert not issubclass(EmailError, ValueError)


@pytest.mark.parametrize("text", ["konnect.sample01@b.com", "konnect.sample01#", "konnect.sample01@kookmin.ac.kr"])
def test_error_has_no_address(text):
    with pytest.raises(EmailError) as e:
        normalize_email(text)
    assert "konnect" not in str(e.value) and "konnect" not in repr(e.value)
    assert str(e.value) == e.value.code
