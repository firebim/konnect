# AI 호출 함수(collect 명세 6-6절, 작업 P5) 시험. llm-x를 부르지 않고 가짜 응답과 가짜 시계만 쓴다.
import json
import ssl

import httpx
import pytest

from konnect.extract import llm
from konnect.extract.llm import LLM, LLMError, Reply, StopLLM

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
    assert client.chat(ASK, "v1").model == "qwen3-32b"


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
    with pytest.raises(StopLLM):
        client.chat(ASK, "v1")  # 다음 호출은 요청하지 않는다.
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
    client, _ = make([httpx.Response(401, content=iter([b"bad key " + KEY[:8].encode(), KEY[8:].encode() + b" end"]))])
    with pytest.raises(StopLLM) as e:
        client.chat(ASK, "v1")
    assert KEY[:8] not in str(e.value) and "[키] end" in str(e.value)


def test_consecutive_failures_stop_the_run(monkeypatch):
    monkeypatch.setattr(llm, "MAX_FAILURES", 3)
    bad = lambda: httpx.Response(400)  # noqa: E731
    client, sent = make([bad, bad, ok("답"), bad, bad, bad])
    for _ in range(2):
        with pytest.raises(LLMError):
            client.chat(ASK, "v1")
    assert client.chat(ASK, "v1").text == "답"  # 성공하면 다시 0부터 센다.
    for _ in range(3):
        with pytest.raises(LLMError):
            client.chat(ASK, "v1")
    with pytest.raises(StopLLM, match="3번 연달아"):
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
        # bytes로 주면 만들 때 바로 풀어 버려서, 받을 때 풀리게 조각으로 준다.
        (httpx.Response(200, headers={"content-encoding": "gzip"}, content=iter([b"not gzip"])), "요청 오류"),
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
