# AI 호출 함수(collect 명세 6-6절, 작업 P5) 시험. llm-x를 부르지 않고 가짜 응답과 가짜 시계만 쓴다.
import json
import math
import ssl
import time
import traceback
import unicodedata

import httpx
import pytest

from konnect.crawler.mask import mask_text
from konnect.extract import llm
from konnect.extract.llm import LLM, LLMError, Reply, StopLLM, Unmasked

KEY = "test-key-123"
ASK = [{"role": "user", "content": "질문"}]


@pytest.fixture(autouse=True)
def fake_env(monkeypatch):
    # --env-file로 실행해도 진짜 키·주소 대신 가짜 값을 쓴다.
    monkeypatch.setenv("LLM_BASE_URL", " https://llm.example/api/external/ ")
    monkeypatch.setenv("LLM_API_KEY", KEY)
    monkeypatch.setenv("LLM_THINKING", "0")


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def sse(*events):
    return "".join(f"data: {e if isinstance(e, str) else json.dumps(e, ensure_ascii=False)}\n\n" for e in events)


def ok(*texts):
    return httpx.Response(200, text=sse(*({"type": "token", "text": t} for t in texts), "[DONE]"))


def make(responses, **kw):
    """responses의 응답(또는 낼 예외)을 차례로 돌려주는 LLM과 받은 요청 목록."""
    sent, queue = [], list(responses)

    def handler(request):
        sent.append(request)
        r = queue.pop(0)
        if callable(r):
            r = r()
        if isinstance(r, Exception):
            raise r
        return r

    kw.setdefault("max_seconds", math.inf)
    kw.setdefault("names", ())
    return LLM(transport=httpx.MockTransport(handler), **kw), sent


def test_joins_tokens_and_sends_no_model_name():
    body = ": ping\n\nevent: message\n" + sse(
        {"type": "token", "text": "지원 "}, {"type": "meta"}, {"type": "token", "text": "가능"}, "[DONE]"
    )
    client, sent = make([httpx.Response(200, text=body)])

    assert client.chat(ASK, "facts-v1") == Reply("지원 가능", "llm-x qwen3-27b", "facts-v1")
    [req] = sent
    assert req.method == "POST" and str(req.url) == "https://llm.example/api/external/chat"
    assert req.headers["Authorization"] == f"Bearer {KEY}"
    assert req.headers["Accept-Encoding"] == "identity"
    assert json.loads(req.content) == {
        "messages": ASK, "stream": True, "web_search": False, "thinking_enabled": False
    }


def test_lines_split_only_on_newline_and_last_line_needs_none():
    text = "가" + chr(0x2028) + "나" + chr(0x85) + "다"  # str.splitlines()는 이 글자들에서도 자른다.
    body = sse({"type": "token", "text": text}) + "data: [DONE]"
    client, _ = make([httpx.Response(200, text=body)])
    assert client.chat(ASK, "v1").text == text


@pytest.mark.parametrize("value, on", [("1", True), (" 1 ", True), ("0", False), ("true", False), ("", False)])
def test_thinking_only_when_env_is_1(monkeypatch, value, on):
    monkeypatch.setenv("LLM_THINKING", value)
    client, sent = make([ok("답")])
    client.chat(ASK, "v1")
    assert json.loads(sent[0].content)["thinking_enabled"] is on


def test_model_from_response_when_present():
    body = sse({"type": "token", "text": "답"}, {"type": "done", "model": "qwen3-32b"}, "[DONE]")
    client, _ = make([httpx.Response(200, text=body)])
    assert client.chat(ASK, "v1").model == "llm-x qwen3-32b"  # 고정 이름과 같은 모양으로 맞춘다.


def test_error_null_is_not_an_error():
    body = sse({"type": "token", "text": "답", "error": None}, "[DONE]")
    client, _ = make([httpx.Response(200, text=body)])
    assert client.chat(ASK, "v1").text == "답"


@pytest.mark.parametrize(
    "first", [lambda: httpx.ConnectError("끊김"), lambda: httpx.ReadTimeout("느림"), lambda: httpx.Response(503)]
)
def test_connection_error_and_5xx_are_sent_again_once(first):
    client, sent = make([first, ok("답")])
    assert client.chat(ASK, "v1").text == "답"
    assert len(sent) == 2

    client, sent = make([first, httpx.Response(502)])
    with pytest.raises(LLMError, match="502"):
        client.chat(ASK, "v1")
    assert len(sent) == 2


def test_cut_off_stream_is_sent_again_without_old_tokens():
    def cut():
        yield sse({"type": "token", "text": "하나"}).encode()
        raise httpx.RemoteProtocolError("끊김")

    client, sent = make([httpx.Response(200, content=cut()), ok("둘")])
    assert client.chat(ASK, "v1").text == "둘"
    assert len(sent) == 2


def test_tls_failure_stops_the_run_without_retry():
    def tls():
        try:
            raise ssl.SSLCertVerificationError("certificate verify failed")
        except ssl.SSLCertVerificationError:
            raise httpx.ConnectError("tls")  # httpx처럼 ssl 오류가 __context__에 남는다.

    client, sent = make([tls])
    with pytest.raises(StopLLM, match="TLS"):
        client.chat(ASK, "v1")
    assert len(sent) == 1


@pytest.mark.parametrize("status", [401, 403, 429])
def test_401_403_429_stop_the_run_without_retry(status):
    client, sent = make([httpx.Response(status, text=f"bad key {KEY}")])
    with pytest.raises(StopLLM) as e:
        client.chat(ASK, "v1")
    assert str(status) in str(e.value) and KEY not in str(e.value)  # 응답이 키를 되돌려 보내도 남기지 않는다.
    if status in (401, 403):
        assert "bad key" not in str(e.value)  # 인증 실패 본문은 키 조각이 돌아오기 쉬워 읽지 않는다.
    with pytest.raises(StopLLM):
        client.chat(ASK, "v1")  # 다음 호출은 요청하지 않는다.
    assert len(sent) == 1


def test_after_stop_unsendable_text_also_stops():
    client, sent = make([httpx.Response(429)])
    with pytest.raises(StopLLM):
        client.chat(ASK, "v1")
    for messages in ([{"role": "user", "content": "문의 02-000-0000"}], "글"):
        with pytest.raises(StopLLM):  # 멈춘 뒤에는 보내기 전 검사보다 멈춤이 먼저다.
            client.chat(messages, "v1")
    assert len(sent) == 1


def test_stop_status_stops_even_if_body_read_fails():
    def body():
        raise httpx.ReadTimeout("느림")
        yield

    client, sent = make([httpx.Response(429, content=body())])
    with pytest.raises(StopLLM, match="429"):
        client.chat(ASK, "v1")
    assert len(sent) == 1


def test_key_split_across_chunks_is_removed():
    chunks = [b'{"error": "bad key ' + KEY[:8].encode(), KEY[8:].encode() + b' end"}']
    client, _ = make([httpx.Response(429, content=iter(chunks))])
    with pytest.raises(StopLLM) as e:
        client.chat(ASK, "v1")
    assert KEY[:8] not in str(e.value) and "[키] end" in str(e.value)


@pytest.mark.parametrize(
    "body, kept",
    [
        ('{"error": "rate limit"}', "rate limit"),  # 오류 칸(글자)은 남긴다.
        ('{"detail": [{"input": "담당 김가명"}]}', None),  # 보낸 글을 되돌려 담은 칸은 버린다.
        ("담당 김가명 안내", None),  # JSON이 아니면 상태 코드만 남긴다.
    ],
)
def test_error_body_keeps_only_text_error_fields(body, kept):
    client, _ = make([httpx.Response(400, text=body)])
    with pytest.raises(LLMError, match="400") as e:
        client.chat(ASK, "v1")
    assert "김가명" not in str(e.value) and (kept is None or kept in str(e.value))


def test_consecutive_failures_stop_the_run(monkeypatch):
    monkeypatch.setattr(llm, "MAX_FAILURES", 3)

    def bad():
        return httpx.Response(400)

    client, sent = make([bad, bad, ok("답"), bad, bad, bad])
    for _ in range(2):
        with pytest.raises(LLMError):
            client.chat(ASK, "v1")
    assert client.chat(ASK, "v1").text == "답"  # 성공하면 다시 0부터 센다.
    for _ in range(2):
        with pytest.raises(LLMError):
            client.chat(ASK, "v1")
    with pytest.raises(StopLLM, match="3번 연달아"):
        client.chat(ASK, "v1")  # 세 번째 실패한 그 글에서 멈춘다.
    with pytest.raises(StopLLM):
        client.chat(ASK, "v1")
    assert len(sent) == 6


@pytest.mark.parametrize(
    "first", [httpx.Response(400, text='{"error":"bad"}'), httpx.Response(302, headers={"location": "/login"})]
)
def test_other_status_fails_only_that_call(first):
    client, sent = make([first, ok("답")])
    with pytest.raises(LLMError, match=str(first.status_code)):
        client.chat(ASK, "v1")
    assert client.chat(ASK, "v1").text == "답"
    assert len(sent) == 2


def test_call_limit_counts_retries():
    client, sent = make([httpx.Response(500), ok("하나")], limit=2)
    assert client.chat(ASK, "v1").text == "하나"
    with pytest.raises(StopLLM, match="상한"):
        client.chat(ASK, "v1")
    assert len(sent) == 2


def test_run_time_cap():
    clock = FakeClock()
    client, sent = make([ok("하나")], max_seconds=600, clock=clock)
    assert client.chat(ASK, "v1").text == "하나"
    clock.t += 600
    with pytest.raises(StopLLM, match="실행 시간"):
        client.chat(ASK, "v1")
    assert len(sent) == 1


def test_call_time_cap_counts_bytes_without_newline():
    clock = FakeClock()

    def trickle():  # 줄바꿈 없이 59초마다 한 글자씩 온다.
        for _ in range(10):
            clock.t += 59
            yield b"x"

    client, _ = make([httpx.Response(200, content=trickle())], clock=clock)
    with pytest.raises(LLMError, match="300초"):
        client.chat(ASK, "v1")
    assert clock.t < 1000 + 300 + 59


def test_call_time_cap_includes_the_retry():
    clock = FakeClock()

    def slow_cut():
        clock.t += 301
        return httpx.ReadTimeout("느림")

    client, sent = make([slow_cut, ok("답")], clock=clock)
    with pytest.raises(LLMError, match="300초"):
        client.chat(ASK, "v1")
    assert len(sent) == 1  # 이미 넘었으면 다시 보내지 않는다.


def test_size_cap(monkeypatch):
    monkeypatch.setattr(llm, "MAX_BYTES", 100)
    client, _ = make([ok("가" * 100)])
    with pytest.raises(LLMError, match="바이트"):
        client.chat(ASK, "v1")


@pytest.mark.parametrize(
    "response, why",
    [
        (httpx.Response(200, text=sse({"type": "token", "text": "반쯤"})), "DONE"),
        (httpx.Response(200, text=sse({"type": "error", "message": "overloaded"}, "[DONE]")), "오류 이벤트"),
        (httpx.Response(200, text=sse({"error": "quota"}, "[DONE]")), "오류 이벤트"),
        (httpx.Response(200, text=sse("{not json", "[DONE]")), "읽지 못함"),
        (httpx.Response(200, text=sse("[1, 2]", "[DONE]")), "읽지 못함"),
        (httpx.Response(200, text=sse("[" * 100_000, "[DONE]")), "읽지 못함"),
        (httpx.Response(200, text=sse({"type": "token"}, "[DONE]")), "text"),
        (httpx.Response(200, text=sse({"type": "token", "text": " \n"}, "[DONE]")), "빈 답"),
        (httpx.Response(200, headers={"content-encoding": "gzip"}, content=iter([b"not gzip"])), "압축"),
    ],
)
def test_bad_stream_fails_that_call_without_retry(response, why):
    client, sent = make([response])
    with pytest.raises(LLMError, match=why):
        client.chat(ASK, "v1")
    assert len(sent) == 1


@pytest.mark.parametrize(
    "name, value",
    [
        ("LLM_API_KEY", " "),
        ("LLM_API_KEY", "a\nb"),
        ("LLM_API_KEY", "a b"),
        ("LLM_BASE_URL", "http://llm.example/api"),
        ("LLM_BASE_URL", "https://"),
        ("LLM_BASE_URL", "https://host:abc/api"),
        ("LLM_BASE_URL", "https://[::1/api"),
        ("LLM_BASE_URL", "https://xn--a.com/api"),
    ],
)
def test_bad_settings_fail_before_any_request(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError) as e:
        make([])
    assert value.strip() == "" or value not in str(e.value)  # 오류 문장에 키를 넣지 않는다.


def test_error_body_read_stops_at_call_time_cap():
    clock = FakeClock()

    def trickle():  # 오류 본문이 59초마다 한 글자씩 온다.
        for _ in range(10):
            clock.t += 59
            yield b"x"

    client, _ = make([httpx.Response(429, content=trickle())], clock=clock)
    with pytest.raises(StopLLM, match="429"):
        client.chat(ASK, "v1")
    assert clock.t < 1000 + 300 + 59


def test_model_name_is_known_before_calling_and_marks_thinking(monkeypatch):
    monkeypatch.setenv("LLM_THINKING", "1")
    client, _ = make([ok("답")])
    assert client.model == "llm-x qwen3-27b+thinking"  # P6이 부르기 전에 저장된 값과 비교한다.
    assert client.chat(ASK, "v1").model == client.model


def test_model_from_response_keeps_thinking_mark_and_is_cleaned(monkeypatch):
    monkeypatch.setenv("LLM_THINKING", "1")
    client, _ = make([httpx.Response(200, text=sse({"type": "token", "text": "답", "model": "qwen3-32b"}, "[DONE]"))])
    assert client.chat(ASK, "v1").model == "llm-x qwen3-32b+thinking"

    long = "m" * 500 + KEY
    client, _ = make([httpx.Response(200, text=sse({"type": "token", "text": "답", "model": long}, "[DONE]"))])
    model = client.chat(ASK, "v1").model
    assert KEY not in model and len(model) <= len("llm-x ") + 100 + len("+thinking")


@pytest.mark.parametrize(
    "messages",
    [
        [{"role": "user", "content": ["글", "이미지"]}],
        [{"role": "user"}],
        ["글"],
        "글",
        [],
        [{"role": "user", "content": "q", "images": ["포스터"]}],  # 게이트웨이가 버려도 서버에는 닿는다.
        [{"role": "user", "content": "q", "name": "홍길동"}],
        [{"role": "tool", "content": "q"}],
        [{"role": ["user"], "content": "q"}],
        [{"role": "user", "content": "마감 " + chr(0xD800)}],  # 짝 없는 대리 글자는 UTF-8로 못 바꾼다.
    ],
)
def test_only_role_and_text_content_are_sent(messages):
    client, sent = make([])
    with pytest.raises(LLMError, match="글자"):
        client.chat(messages, "v1")
    assert sent == []


@pytest.mark.parametrize(
    "text, value",
    [
        ("문의 02-000-0000", "02-000-0000"),
        ("문의 010.0000.0000", "010.0000.0000"),
        ("문의 02 000 0000", "02 000 0000"),
        ("문의 0200000000 내선 00", "0200000000"),
        ("문의 910-0000", "910-0000"),
        ("문의 910.0000", "910.0000"),
        ("문의 910 0000", "910 0000"),
        ("문의 +82 10 0000 0000", "0000 0000"),  # 국제 번호(국제교류 공지)
        ("문의 +82(0)2-000-0000", "000-0000"),
        ("문의 ０２－０００－００００", "０２"),  # 전각 숫자·하이픈
        ("문의 02" + chr(0x2011) + "000" + chr(0x2011) + "0000", "000"),  # 비분리 하이픈
        # 보이지 않는 글자(폭 없는 공백, 소프트 하이픈, 단어 결합자, BOM, 한글 채움 문자)가 번호 사이에 낀 것
        *((f"문의 02{c}000{c}0000", "0000") for c in map(chr, [0x200B, 0xAD, 0x2060, 0xFEFF, 0x3164])),
        ("메일 user@example.com", "user@example.com"),
        ("메일 user ＠ example.com", "example.com"),  # 전각 @
        ("메일 user" + chr(0x200B) + "@example.com", "example.com"),
        # @ 앞에 띄어쓰기 없는 글자가 길게 붙은 것(밑줄 칸, 점선, 줄 사이 구분 없이 이어진 본문)
        *((f"메일 {pad}user@example.com", "example.com") for pad in ("_" * 70, "." * 70, "가" * 65)),
    ],
)
def test_phone_or_email_is_not_sent(text, value):
    client, sent = make([])
    with pytest.raises(Unmasked, match="가린 글만") as e:  # 가리기가 놓친 것이라 AI 실패와 따로 잡는다.
        client.chat([{"role": "user", "content": text}], "v1")
    assert sent == [] and value not in str(e.value)  # 찾은 값은 오류 문장에 넣지 않는다.


def test_dates_and_counts_are_not_mistaken_for_phones():
    text = "모집 2026-10-17~2026-10-31 09:00, 1,040건, 3학년 이상, 학점 3.5, 2025.09.01, ㈜국민"
    client, sent = make([ok("답")])
    assert client.chat([{"role": "user", "content": text}], "v1").text == "답"
    assert len(sent) == 1


@pytest.mark.parametrize(
    "text",
    ["가" * 50_000, "-" * 50_000, "a." * 25_000, "+82" + " " * 50_000],
    ids=["hangul", "dash", "dots", "plus82-spaces"],
)
def test_long_text_is_checked_quickly(text):
    client, _ = make([ok("답")])
    start = time.perf_counter()
    client.chat([{"role": "user", "content": text}], "v1")
    assert time.perf_counter() - start < 1  # 정규식이 글자 수의 제곱으로 느려지지 않는다.


def test_rejected_before_sending_is_not_a_gateway_failure(monkeypatch):
    monkeypatch.setattr(llm, "MAX_FAILURES", 2)
    client, _ = make([ok("답")])
    for _ in range(3):
        with pytest.raises(LLMError):
            client.chat("글", "v1")
    assert client.chat(ASK, "v1").text == "답"  # 보내지 않은 글은 연달아 실패로 세지 않는다.


def test_key_head_is_dropped_when_error_body_is_cut():
    def body():
        yield b"invalid key " + KEY[:6].encode()
        raise httpx.ReadError("끊김")

    client, _ = make([httpx.Response(429, content=body())])
    with pytest.raises(StopLLM, match="429") as e:
        client.chat(ASK, "v1")
    assert KEY[:6] not in str(e.value)


def test_client_ignores_env_proxy():
    client, _ = make([])
    assert client.client.trust_env is False  # 환경 변수의 프록시·인증서 목록을 따르지 않는다.


def test_run_time_cap_also_cuts_a_running_call():
    clock = FakeClock()

    def trickle():
        for _ in range(10):
            clock.t += 59
            yield b"x"

    client, _ = make([httpx.Response(200, content=trickle())], max_seconds=100, clock=clock)
    with pytest.raises(StopLLM, match="실행 시간"):
        client.chat(ASK, "v1")  # 끊긴 그 글에서 멈춘다.
    assert clock.t < 1000 + 100 + 59


def test_wrapped_errors_carry_no_cause():
    def tls():
        try:
            raise ssl.SSLCertVerificationError("certificate verify failed")
        except ssl.SSLCertVerificationError:
            raise httpx.ConnectError("tls")

    client, _ = make([tls])
    with pytest.raises(StopLLM) as stop:
        client.chat(ASK, "v1")
    client, _ = make([httpx.ProxyError("거절")])
    with pytest.raises(LLMError) as fail:
        client.chat(ASK, "v1")
    for e in (stop.value, fail.value):  # 원인 예외의 요청에는 키 헤더가 있어 떼어 낸다.
        assert e.__cause__ is None and e.__context__ is None


def test_gateway_text_is_kept_out_of_error_messages():
    leak = {"type": "token", "text": "담당 김가명", "error": "overloaded"}
    client, _ = make([httpx.Response(200, text=sse(leak, "[DONE]"))])
    with pytest.raises(LLMError, match="overloaded") as e:
        client.chat(ASK, "v1")
    assert "김가명" not in str(e.value)  # 오류 이벤트는 오류 칸만 남긴다.

    client, _ = make([httpx.Response(200, text=sse('{"text": "담당 김가명"', "[DONE]"))])
    with pytest.raises(LLMError, match="읽지 못함") as e:
        client.chat(ASK, "v1")
    assert "김가명" not in str(e.value)  # 읽지 못한 줄은 조각을 남기지 않는다.


@pytest.mark.parametrize(
    "body",
    [
        sse({"type": "error", "error": {"message": "담당 김가명"}}, "[DONE]"),  # 오류 칸이 객체
        '{"detail": [{"input": "담당 김가명"}]}',  # SSE가 아닌 답의 오류 칸이 목록(보낸 글을 되돌려 담음)
    ],
)
def test_non_text_error_fields_are_not_written(body):
    client, _ = make([httpx.Response(200, text=body)])
    with pytest.raises(LLMError) as e:
        client.chat(ASK, "v1")
    assert "김가명" not in str(e.value)  # 오류 칸은 글자일 때만 남긴다.


def test_phone_in_system_message_is_not_sent():
    client, sent = make([])
    with pytest.raises(Unmasked, match="가린 글만"):
        client.chat([{"role": "system", "content": "문의 02-000-0000"}, {"role": "user", "content": "q"}], "v1")
    assert sent == []


def test_unmasked_is_not_caught_as_ai_failure():
    client, _ = make([])
    with pytest.raises(Unmasked):  # AI 실패만 잡는 쪽은 이 오류를 놓치고 실행이 멈춘다(그 글을 적재하지 않는다).
        try:
            client.chat([{"role": "user", "content": "문의 02-000-0000"}], "v1")
        except LLMError:
            pass


def test_key_in_reply_text_is_removed():
    client, _ = make([ok("인증 실패 ", KEY[:6], KEY[6:], " 다시")])  # 키가 조각 둘에 나뉘어 와도 지운다.
    assert client.chat(ASK, "v1").text == "인증 실패 [키] 다시"


def test_retry_after_run_time_cap_stops_the_run():
    clock = FakeClock()

    def slow_cut():
        clock.t += 101
        return httpx.ConnectError("끊김")

    client, sent = make([slow_cut, ok("답")], max_seconds=100, clock=clock)
    with pytest.raises(StopLLM, match="실행 시간"):
        client.chat(ASK, "v1")  # 다시 보내기 전에 실행 시간 상한이 지났으면 그 글에서 멈춘다.
    assert len(sent) == 1


def test_control_characters_are_removed():
    esc, rlo, line_sep = chr(0x1B), chr(0x202E), chr(0x2028)  # 터미널 조작, 글자 방향 바꾸기, 줄 나누기
    client, _ = make([httpx.Response(400, text=json.dumps({"error": f"bad{esc}[2J\nli{rlo}ne{line_sep}x"}))])
    with pytest.raises(LLMError) as e:
        client.chat(ASK, "v1")
    assert all(c not in str(e.value) for c in (esc, "\n", rlo, line_sep))

    body = sse({"type": "token", "text": "답", "model": f"m{esc}[31mX\nY"}, "[DONE]")
    client, _ = make([httpx.Response(200, text=body)])
    model = client.chat(ASK, "v1").model
    assert esc not in model and "\n" not in model


@pytest.mark.parametrize("key", ["Zq9/Xw+Kp==", 'Zq9\\Xw"Kp'])
def test_escaped_key_is_removed_from_message_and_traceback(monkeypatch, key):
    monkeypatch.setenv("LLM_API_KEY", key)
    # 오류 칸 글 안에 JSON 글이 한 겹 더 들어 있으면, 칸을 풀어도 키는 이스케이프된 모양으로 남는다.
    inner = json.dumps({"auth": key}).replace("/", "\\/")  # /도 \/로 쓰는 서버(PHP 등)
    body = json.dumps({"detail": f"bad request {inner}"})
    client, _ = make([httpx.Response(429, text=body)])
    with pytest.raises(StopLLM) as stop:
        client.chat(ASK, "v1")
    client, _ = make([httpx.ProxyError(f"proxy said {key}")])
    with pytest.raises(LLMError) as fail:
        client.chat(ASK, "v1")
    for e in (stop.value, fail.value):
        text = "".join(traceback.format_exception(e))  # 원인 예외까지 실행 기록에 들어가는 모양
        assert "Zq9" not in text and "Kp" not in text, text


def test_bom_at_start_is_removed():
    body = chr(0xFEFF) + sse({"type": "token", "text": "앞"}, {"type": "token", "text": "뒤"}, "[DONE]")
    client, _ = make([httpx.Response(200, text=body)])
    assert client.chat(ASK, "v1").text == "앞뒤"


def test_empty_data_line_is_skipped():
    body = sse({"type": "token", "text": "답"}) + "data:\n\n" + sse("[DONE]")
    client, _ = make([httpx.Response(200, text=body)])
    assert client.chat(ASK, "v1").text == "답"


def test_non_sse_answer_shows_why():
    body = ': ping\n\nevent: message\n{"error":"quota exceeded"}'  # SSE 주석·이벤트 줄은 이유로 잡지 않는다.
    client, _ = make([httpx.Response(200, text=body)])
    with pytest.raises(LLMError, match="quota"):
        client.chat(ASK, "v1")


@pytest.mark.parametrize("body", ['{"answer": "담당 김가명"}', "담당 김가명 안내"])
def test_non_sse_answer_keeps_only_error_fields(body):
    client, _ = make([httpx.Response(200, text=body)])
    with pytest.raises(LLMError, match="SSE가 아닌") as e:
        client.chat(ASK, "v1")
    assert "김가명" not in str(e.value)  # SSE가 아닌 답은 모델 답(공지 글)일 수 있어 남기지 않는다.


def test_names_must_be_given():
    with pytest.raises(TypeError, match="names"):
        LLM(max_seconds=math.inf)  # 이름 목록을 빠뜨리면 이름 검사 없이 보내지 않게 바로 막는다.
    with pytest.raises(TypeError):
        LLM(max_seconds=math.inf, names="김가명\n이가명")  # 파일 글을 통째로 넘기면 한 글자씩 나뉜다.


@pytest.mark.parametrize(
    "text",
    [
        "문의 내선 0000",
        "☎ 0000",
        "문의 0000(교학팀)",  # 괄호 라벨 내선
        "문의 02-000-00001",  # 끝 묶음 5자리
        "문의 02/000/0000",
        "Tel. +1-212-000-0000",
        "전화 +1 212 000 0000",
        "메일 user(at)example.com",
        "메일 user@example . com",
    ],
)
def test_what_p2_masks_is_not_sent(text):
    masked = mask_text(text, set())
    assert "[전화]" in masked or "[이메일]" in masked  # P2가 가리는 모양이다
    client, sent = make([])
    with pytest.raises(Unmasked, match="가린 글만"):
        client.chat([{"role": "user", "content": text}], "v1")
    assert sent == []


@pytest.mark.parametrize(
    "text",
    [
        "인스타그램 @kmu.sw 팔로우", "로고 logo@2x.png", "icon@1.5x.png", "계좌 012-3456-7890", "2026. 10. 18.", "2026-10-18",
        # 새 메일 검사는 끝이 메일 최상위 도메인일 때만 막는다(10/18 사용자 정함).
        "Follow us on Instagram\n@kookmin.univ", "인스타@kmu.sw 팔로우", "파일 보고서@최종.hwp 제출", "홍보물@2026.pdf",
    ],
)
def test_what_p2_leaves_is_sent(text):
    assert mask_text(text, set()) == text  # P2가 이메일로 보지 않는다.
    client, sent = make([ok("답")])
    assert client.chat([{"role": "user", "content": text}], "v1").text == "답"
    assert len(sent) == 1


@pytest.mark.parametrize(
    "text",
    [
        "안내 김가명 확인",
        "안내 김" + chr(0x200B) + "가명 확인",  # 폭 없는 공백
        "안내 김" + chr(0x3164) + "가명 확인",  # 빈칸 모양 글자(한글 채움 문자)
        unicodedata.normalize("NFD", "안내 김가명 확인"),  # 자모를 풀어 쓴 것
    ],
)
def test_listed_name_is_not_sent(text):
    client, sent = make([], names={"김가명"})
    with pytest.raises(Unmasked, match="가린 글만") as e:
        client.chat([{"role": "system", "content": "q"}, {"role": "user", "content": text}], "v1")
    assert sent == [] and "가명" not in str(e.value)  # 찾은 이름은 오류 문장에 넣지 않는다.


def test_name_rejected_is_not_a_gateway_failure(monkeypatch):
    monkeypatch.setattr(llm, "MAX_FAILURES", 2)
    client, _ = make([ok("답")], names={"김가명"})
    for _ in range(3):
        with pytest.raises(Unmasked):
            client.chat([{"role": "user", "content": "안내 김가명"}], "v1")
    assert client.chat(ASK, "v1").text == "답"  # 보내지 않은 글은 연달아 실패로 세지 않는다.


@pytest.mark.parametrize(
    "error, value, label",
    [("busy 02-000-0000 retry", "02-000-0000", "[전화]"), ("busy 김가명 retry", "김가명", "[이름]")],
)
def test_gateway_error_text_is_masked(error, value, label):
    client, _ = make([httpx.Response(400, text=json.dumps({"error": error}))], names={"김가명"})
    with pytest.raises(LLMError, match="400") as e:
        client.chat(ASK, "v1")
    assert value not in str(e.value) and label in str(e.value)  # 응답 조각도 P2 가리기(이름 목록 포함)를 거친다.


@pytest.mark.parametrize(
    "text",
    [
        "문의 02\n000\n0000",  # 줄로 나뉜 번호
        "문의 02-\n000-0000",
        "문의 02    000    0000",  # 빈칸 여러 개
        "문의 02 -  000 - 0000",
        "메일 user\n@example.com",  # @ 앞뒤에 줄바꿈·빈칸 여러 개
        "메일 user@\nexample.com",
        "메일 user  @  example.com",
        "메일 김가명@example.com",  # 한글이 든 메일
        "메일 user@국민대.kr",
        "메일 user@my" + chr(0x2010) + "site.com",  # 유니코드 하이픈 도메인
    ],
)
def test_what_p2_misses_is_not_sent(text):
    # 10/18 사용자 정함: P2는 고치지 않고 보내기 직전 검사가 이 모양만 겨눈 정규식으로 막는다.
    client, sent = make([])
    with pytest.raises(Unmasked, match="가린 글만"):
        client.chat([{"role": "user", "content": text}], "v1")
    assert sent == []


@pytest.mark.parametrize(
    "text",
    [
        "장학생 000000-1000000 확인", "학번: 20260001", "학번 [학번] 20260002",  # 셋째는 P2가 덜 가린 두 번째 학번
        # 줄·빈칸 여러 개로 나뉜 것(10/18 사용자 정함. '학번\n20261018까지'도 막히는 것은 받아들인다)
        "주민등록번호\n000000-\n1000000", "주민 000000  -  1000000", "학번 | 성명\n20260001 | 홍가명\n20260002 | 홍나명",
    ],
)
def test_resident_and_student_numbers_are_not_sent(text):
    client, sent = make([])
    with pytest.raises(Unmasked, match="가린 글만"):
        client.chat([{"role": "user", "content": text}], "v1")
    assert sent == []


@pytest.mark.parametrize(
    "text",
    [
        "장학생 000000-1000000 확인",
        "학번: 20260001, 학번(20260002)",
        "선착순 1500(재학생), 신청 apply@example.com",  # 자리 표시의 '메일'을 연락처 낱말로 보지 않는다.
        "경영정보 | 3학년 | 1500(학부생) | apply@example.com",
        "담당: 김가명 선생님",
    ],
)
def test_masked_text_is_sent(text):
    names = {"김가명", "이름"}  # 이름 목록에 '이름'이 잘못 들어도 [이름] 자리는 걸리지 않는다.
    client, sent = make([ok("답")], names=names)
    assert client.chat([{"role": "user", "content": mask_text(text, names)}], "v1").text == "답"
    assert len(sent) == 1


@pytest.mark.parametrize(
    "name",
    ["김가명\n", " 김가명 ", unicodedata.normalize("NFD", "김가명"), "김" + chr(0x200B) + "가명", chr(0xFEFF) + "김가명"],
)
def test_names_are_cleaned_like_p2(name):
    client, sent = make([], names=[name, "김"])  # 한 글자는 버린다(모든 글을 막는다).
    with pytest.raises(Unmasked):
        client.chat([{"role": "user", "content": "안내 김가명 확인"}], "v1")
    assert sent == []
    assert make([ok("답")], names=["김"])[0].chat(ASK, "v1").text == "답"


@pytest.mark.parametrize("name", ["김가명\n이가명", "김 가명"])
def test_name_with_blank_inside_is_rejected(name):
    with pytest.raises(ValueError, match="state/names.txt") as e:
        make([], names=[name])  # 파일 글을 줄로 나누지 않고 넘긴 것 같은 목록
    assert "가명" not in str(e.value)


def test_same_model_value_is_cleaned_once(monkeypatch):
    calls = []
    clean = LLM._clean
    monkeypatch.setattr(LLM, "_clean", lambda self, text: calls.append(text) or clean(self, text))
    events = [{"type": "token", "text": "가", "model": "qwen3-27b"}] * 50
    client, _ = make([httpx.Response(200, text=sse(*events, "[DONE]"))])
    assert client.chat(ASK, "v1").model == "llm-x qwen3-27b"
    assert calls == ["qwen3-27b"]  # 이벤트마다 같은 값이면 다시 다듬지 않는다.


@pytest.mark.parametrize(
    "error, gone, label",
    [
        ("busy 02\n000\n0000 retry", "000", "[전화]"),
        ("busy 김\n가명 retry", "가명", "[이름]"),
        ("busy 김" + chr(0x2028) + "가명 retry", "가명", "[이름]"),
    ],
)
def test_gateway_error_split_by_controls_is_masked(error, gone, label):
    client, _ = make([httpx.Response(400, text=json.dumps({"error": error}))], names={"김가명"})
    with pytest.raises(LLMError, match="400") as e:
        client.chat(ASK, "v1")
    assert gone not in str(e.value) and label in str(e.value)  # 제어 글자를 지운 뒤 한 번 더 가린다.


def test_lone_surrogate_is_removed_from_error():
    client, _ = make([httpx.Response(400, text=r'{"error": "bad \ud800 end"}')])  # JSON이 풀면 짝 없는 대리 글자가 된다.
    with pytest.raises(LLMError) as e:
        client.chat(ASK, "v1")
    str(e.value).encode("utf-8")  # 실행 기록에 UTF-8로 쓸 수 있다.


def test_long_digit_run_is_hidden_in_error():
    # 줄바꿈을 지우면 나뉘어 있던 주민등록번호가 숫자 13자리로 이어진다. 자르기 전에 7자리 넘는 숫자를 가린다.
    client, _ = make([httpx.Response(400, text=json.dumps({"error": "a 000000\n1000000 b"}))])
    with pytest.raises(LLMError) as e:
        client.chat(ASK, "v1")
    assert "[숫자]" in str(e.value) and "1000000" not in str(e.value)


def test_alternating_model_values_are_cleaned_once_at_done(monkeypatch):
    calls = []
    clean = LLM._clean
    monkeypatch.setattr(LLM, "_clean", lambda self, text: calls.append(text) or clean(self, text))
    events = [{"type": "token", "text": "가", "model": m} for m in ("qwen3-27b", "qwen3-32b") * 1000]
    client, _ = make([httpx.Response(200, text=sse(*events, "[DONE]"))])
    assert client.chat(ASK, "v1").model == "llm-x qwen3-32b"  # 마지막 값
    assert calls == ["qwen3-32b"]  # 번갈아 와도 [DONE]에서 한 번만 다듬는다(가리기가 이벤트 수만큼 돌지 않게).
