"""AI(llm-x 게이트웨이, Qwen3)를 부르는 곳(collect 명세 6-6절). AI를 부르는 코드는 모두 LLM.chat만 쓴다.
모델을 바꾸면 이 파일만 고친다(결정 기록 `docs/decisions/2026-10-17-extraction-llm-and-test-data.md`).

OpenAI 호환이 아니다. POST {LLM_BASE_URL}/chat에 messages를 보내고, 응답은 `data: {json}` 줄의 SSE다.
`type: token` 조각을 이어 붙이고 `[DONE]`에서 끝난다. 모델 이름은 보내지 않는다(운영자가 올린 모델을 쓴다).
개인정보를 가린 글만 보낸다(6-2절). 가리기는 부르는 쪽이 한다.
"""

import json
import os
import time
from typing import NamedTuple

import httpx

MODEL = "llm-x qwen3-27b"  # 응답에 모델 정보가 없을 때 쓰는 이름. 이때는 운영자가 모델을 바꿔도 알 수 없다.
TIMEOUT = 60.0  # 연결, 조각 하나 읽기의 대기(초)
CALL_SECONDS = 300.0  # 호출 하나의 전체 상한(초). 조각이 조금씩 계속 오면 TIMEOUT만으로는 끝나지 않는다.
RETRY_ERRORS = (httpx.NetworkError, httpx.TimeoutException, httpx.RemoteProtocolError)  # 연결 끊김(fetch.py와 같다)


class LLMError(Exception):
    """이 호출만 실패했다. 부르는 쪽은 그 글의 결과를 비워 두고 다음 글로 간다."""


class StopLLM(LLMError):
    """이 실행에서 더 부르면 안 된다(401, 429, 호출 수 상한). 한 번 나면 다음 호출도 요청 없이 같은 오류를 낸다."""


class _Again(LLMError):
    """연결 끊김, 5xx. chat이 한 번 다시 보내고, 또 나면 그대로 밖으로 나간다."""


class Reply(NamedTuple):
    text: str
    model: str
    prompt: str  # 지시문 버전(ETL-086)


class LLM:
    def __init__(self, limit=1500, transport=None):
        """`.env`의 LLM_BASE_URL, LLM_API_KEY, LLM_THINKING을 읽는다. 키가 없으면 요청 전에 ValueError를 낸다.
        limit: 이 실행의 호출 수 상한(다시 보낸 것도 센다). 기본값은 첫 수집 약 1,040건이 한 번에 들어가는 크기다."""
        base = os.environ.get("LLM_BASE_URL", "").strip().rstrip("/")
        self.key = os.environ.get("LLM_API_KEY", "").strip()
        if not self.key:
            raise ValueError("LLM_API_KEY가 비어 있다. .env에 적는다.")
        if not base.startswith("https://"):
            raise ValueError("LLM_BASE_URL이 https 주소가 아니다. 키가 암호화 없이 나간다.")
        self.url = base + "/chat"
        self.thinking = os.environ.get("LLM_THINKING", "0").strip() == "1"
        self.client = httpx.Client(
            headers={"Authorization": f"Bearer {self.key}"}, transport=transport, timeout=TIMEOUT
        )
        self.limit = limit
        self.count = 0
        self.stopped = None  # 이 실행을 멈춘 이유

    def chat(self, messages, prompt):
        """messages를 보내고 답 글자를 Reply로 돌려준다. prompt: 지시문 버전. 결과에 그대로 같이 남긴다.
        연결 끊김·5xx는 한 번만 다시 보낸다(9절). 401·429·호출 수 상한이면 StopLLM, 그 밖의 실패는 LLMError다."""
        try:
            return self._chat_once(messages, prompt)
        except _Again:
            return self._chat_once(messages, prompt)

    def _chat_once(self, messages, prompt):
        if self.stopped:
            raise StopLLM(self.stopped)
        if self.count >= self.limit:
            raise self._stop(f"호출 수 상한 {self.limit}건에 닿음")
        self.count += 1
        body = {
            "messages": messages,
            "stream": True,  # 게이트웨이가 스트리밍이 아닌 호출을 약 100초에 끊는다(tests/test_vlm.py)
            "web_search": False,  # 가린 글이라도 검색으로 밖에 보내지 않는다.
            "thinking_enabled": self.thinking,
        }
        deadline = time.monotonic() + CALL_SECONDS
        parts, model = [], MODEL
        try:
            with self.client.stream("POST", self.url, json=body) as r:
                if r.status_code >= 400:
                    r.read()
                    why = f"{r.status_code} {self._clean(r.text)}"
                    if r.status_code in (401, 429):
                        raise self._stop(why)
                    raise (_Again if r.status_code >= 500 else LLMError)(why)
                for line in r.iter_lines():
                    if time.monotonic() > deadline:
                        raise LLMError(f"응답이 {CALL_SECONDS:g}초를 넘음")
                    if not line.startswith("data:"):
                        continue
                    data = line[len("data:"):].strip()
                    if data == "[DONE]":
                        return Reply("".join(parts), model, prompt)
                    try:
                        event = json.loads(data)
                    except ValueError:
                        event = None
                    if not isinstance(event, dict):
                        raise LLMError(f"SSE 줄을 읽지 못함: {self._clean(data)}")
                    if event.get("type") == "error":
                        raise LLMError(f"error 이벤트: {self._clean(data)}")
                    if event.get("type") == "token":
                        if not isinstance(event.get("text"), str):
                            raise LLMError(f"token에 text가 없음: {self._clean(data)}")
                        parts.append(event["text"])
                    # 응답의 칸 이름은 모른다(10/16 공식 예시에 응답 모양이 없다). model 칸이 오면 그것을 쓴다.
                    if isinstance(event.get("model"), str) and event["model"]:
                        model = event["model"]
        except RETRY_ERRORS as e:
            raise _Again(f"연결 오류: {e!r}") from e
        raise LLMError("[DONE] 없이 끝남")

    def _clean(self, text):
        """오류 문장에 넣을 응답 조각. 응답이 키를 되돌려 보내도 실행 기록에 남지 않게 지운다."""
        return text.replace(self.key, "[키]")[:300]  # 먼저 자르면 잘린 키 조각이 남는다.

    def _stop(self, reason):
        self.stopped = reason
        return StopLLM(reason)
