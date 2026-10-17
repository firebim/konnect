# AI 호출 함수(collect 명세 6-6절, 작업 P5) 시험. llm-x를 부르지 않고 가짜 응답만 쓴다.
import json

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
    assert json.loads(req.content) == {
        "messages": ASK, "stream": True, "web_search": False, "thinking_enabled": False
    }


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


@pytest.mark.parametrize(
    "first", [lambda: httpx.ConnectError("끊김"), lambda: httpx.ReadTimeout("느림"), lambda: httpx.Response(503)]
)
def test_connection_error_and_5xx_are_sent_again_once(first):
    client, sent = make([first(), ok("답")])
    assert client.chat(ASK, "v1").text == "답"
    assert len(sent) == 2

    client, sent = make([first(), httpx.Response(502)])
    with pytest.raises(LLMError, match="502"):
        client.chat(ASK, "v1")
    assert len(sent) == 2


@pytest.mark.parametrize("status", [401, 429])
def test_401_and_429_stop_the_run_without_retry(status):
    client, sent = make([httpx.Response(status, text=f"bad key {KEY}")])
    with pytest.raises(StopLLM) as e:
        client.chat(ASK, "v1")
    assert str(status) in str(e.value) and KEY not in str(e.value)  # 응답이 키를 되돌려 보내도 남기지 않는다.
    with pytest.raises(StopLLM):
        client.chat(ASK, "v1")  # 다음 호출은 요청하지 않는다.
    assert len(sent) == 1


def test_other_4xx_fails_only_that_call():
    client, sent = make([httpx.Response(400, text='{"error":"bad"}'), ok("답")])
    with pytest.raises(LLMError) as e:
        client.chat(ASK, "v1")
    assert not isinstance(e.value, StopLLM)
    assert client.chat(ASK, "v1").text == "답"
    assert len(sent) == 2


def test_call_limit_counts_retries():
    client, sent = make([httpx.Response(500), ok("하나")], limit=2)
    assert client.chat(ASK, "v1").text == "하나"
    with pytest.raises(StopLLM, match="상한"):
        client.chat(ASK, "v1")
    assert len(sent) == 2


@pytest.mark.parametrize(
    "body, why",
    [
        (sse({"type": "token", "text": "반쯤"}), "DONE"),
        (sse({"type": "error", "message": "overloaded"}, "[DONE]"), "error"),
        (sse("{not json", "[DONE]"), "읽지 못함"),
        (sse("[1, 2]", "[DONE]"), "읽지 못함"),
        (sse({"type": "token"}, "[DONE]"), "text"),
    ],
)
def test_bad_stream_fails_that_call_without_retry(body, why):
    client, sent = make([httpx.Response(200, text=body)])
    with pytest.raises(LLMError, match=why):
        client.chat(ASK, "v1")
    assert len(sent) == 1


def test_call_time_cap(monkeypatch):
    monkeypatch.setattr(llm, "CALL_SECONDS", -1)
    client, _ = make([ok("답")])
    with pytest.raises(LLMError, match="초를 넘음"):
        client.chat(ASK, "v1")


@pytest.mark.parametrize("name, value", [("LLM_API_KEY", " "), ("LLM_BASE_URL", "http://llm.example/api")])
def test_bad_settings_fail_before_any_request(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        make([])
