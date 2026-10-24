"""llm-x 게이트웨이(Qwen3) 부르기. POST {LLM_BASE_URL}/chat에 messages를 보내고, `data: {json}` SSE 줄의 token 조각을
[DONE]까지 잇는다. 웹 검색은 끈다. 보내기 직전에 가린 글인지(mask.text_ok) 한 번 더 본다.

401·403·429, 연달아 MAX_FAILURES번 실패, 실행 시간 상한이면 StopLLM(그 실행에서 더 부르지 않는다). 연결 끊김·5xx는 한 번만
다시 보낸다. 그 밖은 LLMError(그 글만 실패). 오류 문장에 키가 남지 않게 지운다.
"""

import json
import os
import time

import httpx

from konnect.pipeline.mask import clean_names, text_ok

MODEL = "llm-x qwen3-27b"
CALL_SECONDS = 300.0  # 호출 하나의 상한
MAX_FAILURES = 5
RETRY = (httpx.NetworkError, httpx.TimeoutException, httpx.RemoteProtocolError)


class LLMError(Exception):
    """이 호출만 실패했다."""


class StopLLM(Exception):
    """이 실행에서 더 부르면 안 된다."""


class Unmasked(Exception):
    """보낼 글에 개인정보 모양이 남아 보내지 않았다."""


class LLM:
    def __init__(self, max_seconds, names, transport=None, clock=time.monotonic):
        base = os.environ.get("LLM_BASE_URL", "").strip().rstrip("/")
        self.key = os.environ.get("LLM_API_KEY", "").strip()
        if not base.startswith("https://") or not self.key or any(c.isspace() for c in self.key):
            raise ValueError("LLM_BASE_URL(https)·LLM_API_KEY를 확인한다")
        self.url, self.names, self.model = base + "/chat", clean_names(names), MODEL
        self.client = httpx.Client(headers={"Authorization": f"Bearer {self.key}", "Accept-Encoding": "identity"},
                                   transport=transport, timeout=60.0, trust_env=False)
        self.clock, self.deadline, self.failures = clock, clock() + max_seconds, 0

    def chat(self, messages):
        """답 글자와 응답이 알려 준 모델 이름 (text, model)."""
        if any(m["role"] == "user" and not text_ok(m["content"], self.names) for m in messages):
            raise Unmasked("보낼 글에 개인정보 모양이 있다")
        if self.clock() >= self.deadline:
            raise StopLLM("실행 시간 상한에 닿음")
        try:
            try:
                got = self._once(messages)
            except (RETRY, _Retry):
                got = self._once(messages)
        except RETRY as e:
            got = LLMError(f"연결 오류: {type(e).__name__}")
        except _Retry as e:
            got = LLMError(str(e))
        if isinstance(got, LLMError):
            self.failures += 1
            if self.failures >= MAX_FAILURES:
                raise StopLLM(f"AI 호출이 {self.failures}번 연달아 실패함(마지막: {got})")
            raise got
        self.failures = 0
        return got

    def _once(self, messages):
        until = min(self.clock() + CALL_SECONDS, self.deadline)
        body = {"messages": messages, "stream": True, "web_search": False, "thinking_enabled": False}
        parts, model, buf = [], None, b""
        with self.client.stream("POST", self.url, json=body) as r:
            if r.status_code in (401, 403, 429):
                raise StopLLM(f"게이트웨이 응답 {r.status_code}")
            if r.status_code >= 500:
                raise _Retry(f"게이트웨이 응답 {r.status_code}")
            if not r.is_success:
                return LLMError(f"게이트웨이 응답 {r.status_code}")
            for chunk in r.iter_bytes():
                if self.clock() > until:
                    return LLMError("응답이 시간 상한을 넘음")
                *lines, buf = (buf + chunk).split(b"\n")
                for line in (x.decode("utf-8", "replace").strip() for x in lines):
                    if not line.startswith("data:") or not (data := line[5:].strip()):
                        continue
                    if data == "[DONE]":
                        text = "".join(parts).replace(self.key, "[키]")
                        return (text, f"llm-x {model}" if model else self.model) if text.strip() else LLMError("빈 답")
                    try:
                        event = json.loads(data)
                    except ValueError:
                        return LLMError("SSE 줄을 읽지 못함")
                    if event.get("type") == "error" or event.get("error"):
                        return LLMError("게이트웨이 오류 이벤트")
                    if event.get("type") == "token" and isinstance(event.get("text"), str):
                        parts.append(event["text"])
                    model = event.get("model") or model
        return LLMError("[DONE] 없이 끝남")


class _Retry(Exception):
    """한 번 다시 보낼 실패(5xx)."""
