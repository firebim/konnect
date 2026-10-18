"""AI(llm-x 게이트웨이, Qwen3)를 부르는 곳(collect 명세 6-6절). AI를 부르는 코드는 모두 LLM.chat만 쓴다.
모델을 바꾸면 이 파일만 고친다(결정 기록 `docs/decisions/2026-10-17-extraction-llm-and-test-data.md`).

OpenAI 호환이 아니다. POST {LLM_BASE_URL}/chat에 messages를 보내고, 응답은 `data: {json}` 줄의 SSE다.
`type: token` 조각을 이어 붙이고 `[DONE]`에서 끝난다. 모델 이름은 보내지 않는다(운영자가 올린 모델을 쓴다).
개인정보를 가린 글만 보낸다(6-2절). 가리기는 부르는 쪽(P2)이 한다. 보내기 직전에 이 파일이 P2의 규칙(mask.py)으로
전화·이메일 모양과 이름 목록의 이름을 한 번 더 본다(`docs/planning/tasks/collect-process.md` P6).
"""

import json
import os
import re
import ssl
import time
import unicodedata
from typing import NamedTuple

import httpx

from konnect.crawler.mask import clean_names, mask_text, text_ok

# 부르기 전에 아는 모델 이름(생각 모드면 뒤에 +thinking). 응답에 모델 정보가 없으면 이것을 돌려준다. 이때는 운영자가
# 모델을 바꿔도 알 수 없다.
MODEL = "llm-x qwen3-27b"
TIMEOUT = 60.0  # 연결, 조각 하나 읽기의 대기(초)
# 호출 하나의 전체 상한(초). 다시 보낸 것까지 처음 시각부터 잰다. 조각이 조금씩 계속 오면 TIMEOUT만으로는 끝나지 않는다.
CALL_SECONDS = 300.0
MAX_BYTES = 1_000_000  # 응답 하나의 크기 상한(SSE 틀 글자 포함). 추출 답은 몇 KB다. 생각 모드는 10건 측정에서 본다.
MAX_FAILURES = 5  # 이만큼 연달아 실패하면 멈춘다. 게이트웨이가 응답 안에서 호출 제한을 알리면 빠르게 실패하며 계속 두드린다.
RETRY_ERRORS = (httpx.NetworkError, httpx.TimeoutException, httpx.RemoteProtocolError)  # 연결 끊김(fetch.py와 같다)
KEY = re.compile(r"[!-~]+")  # 공백 없는 보이는 ASCII. 줄바꿈이 섞이면 httpx 오류 문장에 키가 통째로 들어간다.
ROLES = {"system", "user", "assistant"}


class LLMError(Exception):
    """이 호출만 실패했다. 부르는 쪽은 그 글의 결과를 비워 두고 다음 글로 간다."""


class StopLLM(Exception):
    """이 실행에서 더 부르면 안 된다(401·403·429, TLS 인증서 검증 실패, 연달아 실패, 호출 수·실행 시간 상한).
    LLMError와 따로 잡는다. 부르는 쪽은 남은 글을 부르지 않고 이유를 실행 기록에 남긴다.
    한 번 나면 다음 호출도 요청 없이 같은 오류를 낸다."""


class Unmasked(Exception):
    """보낼 글에 전화·이메일·주민등록번호·학번 모양이나 이름 목록의 이름이 남았다. 가리기(P2)가 놓친 것이라 다시 불러도
    같다. 부르는 쪽은 따로 잡는다(P6). LLMError가 아니라서 잡는 줄을 빠뜨리면 실행이 멈춘다. 그 글이 AI 실패처럼 결과 없이 적재되지 않는다."""


class _Again(LLMError):
    """연결 끊김, 5xx. chat이 한 번 다시 보내고, 또 나면 그대로 밖으로 나간다."""


class Reply(NamedTuple):
    text: str
    model: str
    prompt: str  # 지시문 버전(ETL-086)


class LLM:
    def __init__(self, max_seconds, names, limit=1500, transport=None, clock=time.monotonic):
        """`.env`의 LLM_BASE_URL, LLM_API_KEY, LLM_THINKING을 읽는다. 키나 주소가 틀리면 요청 전에 ValueError를 낸다.
        names: P2가 쓰는 이름 목록(꼭 넘긴다). 보내기 직전 검사와 오류 문장의 응답 조각 가리기에 쓴다. P2와 같게
        정리하고(mask.clean_names) 한 글자는 버린다. 정리한 뒤 빈칸·줄바꿈이 든 이름이 있으면 ValueError다.
        limit: 이 실행의 호출 수 상한(다시 보낸 것도 센다). 기본값은 첫 수집 약 1,040건이 한 번에 들어가는 크기다.
        max_seconds: 이 실행의 시간 상한(꼭 넘긴다). 가공이 잠금 파일을 쥔 채 다음 정기 실행을 막지 않게 한다. 진행 중인
        호출도 다음 조각을 받을 때 끊는다. 넘을 수 있는 것은 첫 조각 전 단계(연결·TLS·요청 보내기·응답 머리는 단계마다
        TIMEOUT까지, 주소 찾기(DNS)는 상한 없음)와 읽기 대기 한 번(TIMEOUT)이다. 그래서 정기 실행에도 시간 상한을 둔다(P9)."""
        if isinstance(names, str):  # 파일 글을 통째로 넘기면 한 글자씩 나뉘어 이름 검사가 꺼진다.
            raise TypeError("names는 이름들의 모음이다(글 하나가 아니다)")
        self.names = frozenset(clean_names(names))
        if any(re.search(r"\s", n) for n in self.names):  # 찾은 이름은 오류 문장에 넣지 않는다.
            raise ValueError("state/names.txt에 빈칸이 든 이름 줄이 있다")
        base = os.environ.get("LLM_BASE_URL", "").strip().rstrip("/")
        # 키는 secrets와 client 헤더에만 있다. LLM 객체나 예외 객체는 기록하지 않고 오류 문장만 기록한다.
        key = os.environ.get("LLM_API_KEY", "").strip()
        if not KEY.fullmatch(key):
            raise ValueError("LLM_API_KEY가 비었거나 공백·줄바꿈 같은 쓸 수 없는 글자가 있다. .env를 확인한다.")
        # 응답이 키를 되돌려 보낼 때의 모양들. JSON은 역슬래시와 "를, 어떤 서버(PHP 등)는 /도 이스케이프한다.
        # 긴 것부터 지운다.
        escaped = json.dumps(key)[1:-1]
        self.secrets = sorted({key, escaped, escaped.replace("/", "\\/")}, key=len, reverse=True)
        self.url = base + "/chat"
        try:
            host = httpx.URL(self.url).host
        except (httpx.InvalidURL, UnicodeError):  # 잘못된 포트·괄호(InvalidURL), 잘못된 국제 도메인(idna)
            host = ""
        if not base.startswith("https://") or not host:
            raise ValueError("LLM_BASE_URL이 https 주소가 아니거나 주소로 읽히지 않는다. 키가 암호화 없이 나갈 수 있다.")
        self.thinking = os.environ.get("LLM_THINKING", "0").strip() == "1"
        self.model = MODEL + ("+thinking" if self.thinking else "")
        self.client = httpx.Client(
            # SSE는 압축할 이유가 없다. 압축된 조각은 크기 상한을 보기 전에 다 풀려 메모리를 크게 쓴다.
            headers={"Authorization": f"Bearer {key}", "Accept-Encoding": "identity"},
            transport=transport,
            timeout=TIMEOUT,
            # 환경 변수(HTTPS_PROXY, SSL_CERT_FILE 등)를 따르지 않는다. 따르면 키와 글이 다른 프록시에서 풀릴 수 있다.
            trust_env=False,
        )
        self.limit = limit
        self.count = 0
        self.failures = 0  # 연달아 실패한 호출 수
        self.clock = clock
        self.deadline = clock() + max_seconds
        self.stopped = None  # 이 실행을 멈춘 이유

    def chat(self, messages, prompt):
        """messages를 보내고 답 글자를 Reply로 돌려준다. prompt: 지시문 버전. 결과에 그대로 같이 남긴다.
        연결 끊김·5xx는 한 번만 다시 보낸다(9절). 401·403·429·TLS 인증서 검증 실패·상한이면 StopLLM,
        그 밖의 실패는 LLMError다. 보낼 글에 전화·이메일·주민등록번호·학번 모양이나 이름 목록의 이름이 있으면
        Unmasked다(LLMError가 아니다).
        LLMError가 MAX_FAILURES번째 연달아 나면 그 호출에서 StopLLM을 낸다.
        보내기 전에 거른 글(_check)은 게이트웨이 탓이 아니므로 연달아 실패로 세지 않는다."""
        if self.stopped:
            raise StopLLM(self.stopped)
        _check(messages, self.names)
        try:
            reply = self._chat_twice(messages, prompt)
        except LLMError as e:
            self.failures += 1
            if self.failures < MAX_FAILURES:
                raise
            stop = self._stop(f"AI 호출이 {self.failures}번 연달아 실패함(마지막: {e})")
        else:
            self.failures = 0
            return reply
        raise stop  # 실패한 그 글에서 멈춘다. except 밖에서 내야 원인 예외가 붙지 않는다.

    def _chat_twice(self, messages, prompt):
        deadline = min(self.clock() + CALL_SECONDS, self.deadline)  # 실행 시간 상한이 먼저 오면 호출 중에도 끊는다.
        try:
            return self._chat_once(messages, prompt, deadline)
        except _Again:
            pass  # except 밖에서 다시 보내야 두 번째 오류에 첫 오류가 __context__로 붙지 않는다(TLS 판정).
        return self._chat_once(messages, prompt, deadline)

    def _chat_once(self, messages, prompt, deadline):
        if self.stopped:
            raise StopLLM(self.stopped)
        if self.count >= self.limit:
            raise self._stop(f"호출 수 상한 {self.limit}건에 닿음")
        if self.clock() >= self.deadline:
            raise self._stop("실행 시간 상한에 닿음")
        if self.clock() > deadline:
            raise LLMError(f"응답이 호출 상한 {CALL_SECONDS:g}초를 넘음")  # 다시 보내기 전에 이미 넘었으면 보내지 않는다.
        self.count += 1
        body = {
            "messages": messages,
            "stream": True,  # 게이트웨이가 스트리밍이 아닌 호출을 약 100초에 끊는다(tests/test_vlm.py)
            "web_search": False,  # 가린 글이라도 검색으로 밖에 보내지 않는다.
            "thinking_enabled": self.thinking,
        }
        parts, model, seen, other, failure = [], self.model, None, None, None
        try:
            with self.client.stream("POST", self.url, json=body) as r:
                if not r.is_success:
                    raise self._failed(r, deadline)
                if _packed(r):
                    raise LLMError(f"압축된 응답({self._clean(r.headers['content-encoding'])})은 받지 않는다")
                for line in self._lines(r, deadline):
                    if not line.startswith("data:"):
                        if not line.startswith((":", "event:", "id:", "retry:")):  # SSE의 주석·머리 줄은 뺀다.
                            other = other or line.strip()  # SSE가 아닌 답(JSON 오류 등)이면 이유를 찾는다.
                        continue
                    data = line[len("data:"):].strip()
                    if not data:
                        continue  # 연결 유지용 빈 줄
                    if data == "[DONE]":
                        text = self._hide("".join(parts))  # 게이트웨이가 인증 오류를 답 글자로 보내도 키가 남지 않게
                        if not text.strip():
                            raise LLMError("빈 답")
                        return Reply(text, model, prompt)
                    event = _json(data)
                    # 읽지 못한 줄과 오류 이벤트의 나머지 칸은 모델 답(공지 글)일 수 있어 오류 문장에 넣지 않는다.
                    if not isinstance(event, dict):
                        raise LLMError("SSE 줄을 읽지 못함")
                    if event.get("type") == "error" or event.get("error"):  # `"error": null`은 오류가 아니다.
                        raise LLMError(f"오류 이벤트{self._detail(event)}")
                    if event.get("type") == "token":
                        if not isinstance(event.get("text"), str):
                            raise LLMError("token에 text가 없음")
                        parts.append(event["text"])
                    # 응답의 칸 이름은 모른다(10/16 공식 예시에 응답 모양이 없다). model 칸이 오면 그것을 쓰되,
                    # 고정 이름과 모양을 맞추고 생각 모드 표시를 붙이며, 키를 지워 자른다(결과와 실행 기록에 남는다).
                    # 이벤트마다 같은 값이 오면 다시 다듬지 않는다(가리기가 이벤트 수만큼 돈다).
                    if isinstance(event.get("model"), str) and event["model"] and event["model"] != seen:
                        seen = event["model"]
                        model = f"llm-x {self._clean(seen)}" + ("+thinking" if self.thinking else "")
        except RETRY_ERRORS as e:
            # 검증을 끄지 않고 이 실행을 멈춘다.
            failure = self._stop("TLS 인증서 검증 실패") if _tls_failed(e) else _Again(f"연결 오류: {self._clean(_why(e))}")
        except httpx.HTTPError as e:  # 프록시 거절, 잘못된 응답 같은 그 밖의 httpx 오류
            failure = LLMError(f"요청 오류: {self._clean(_why(e))}")
        # except 밖에서 낸다. 안에서 내면 원인 예외가 __context__로 붙고, 그 요청에는 키 헤더가 있다.
        raise failure or LLMError("[DONE] 없이 끝남" + (self._reason(other) if other else ""))

    def _failed(self, r, deadline):
        """2xx가 아닌 응답의 오류. 종류는 상태 코드로 정하고, 본문을 읽다 끊겨도 401·403·429는 멈춘다(9절).
        본문은 호출 시간 상한 안에서 앞부분만 읽는다. 401·403 본문은 키 조각이 돌아오기 쉽고 쓸모가 적어 읽지 않고,
        압축된 본문도 읽지 않는다."""
        head, cut = b"", False
        skip = r.status_code in (401, 403) or _packed(r)
        try:
            for chunk in [] if skip else r.iter_bytes():
                head += chunk
                # 오류 칸을 읽으려면 JSON이 끝까지 있어야 해서 조각을 이어 받는다. 4096바이트쯤에서 그만 읽고,
                # 거기서 끊긴 본문은 JSON으로 읽히지 않아 오류 칸이 빠진다.
                if len(head) >= 4096:
                    break
                if self.clock() > deadline:
                    cut = True
                    break
        except httpx.HTTPError:
            cut = True
        # 중간에 끊긴 본문은 키 앞부분만 들고 있을 수 있어 버린다.
        why = f"{r.status_code}{'' if cut else self._detail(_json(head.decode('utf-8', 'replace')))}"
        if r.status_code in (401, 403, 429):
            return self._stop(why)
        return (_Again if r.status_code >= 500 else LLMError)(why)

    def _lines(self, r, deadline):
        """SSE 줄을 하나씩 낸다. 조각마다 호출 시간과 크기 상한을 본다. iter_lines()는 줄이 끝나야 내주고,
        splitlines()처럼 U+2028 같은 글자에서도 잘라 JSON 줄이 깨진다. 그래서 \\n으로만 나눈다."""
        buf, size, first = b"", 0, True
        for chunk in r.iter_bytes():
            if first:
                chunk, first = chunk.removeprefix(b"\xef\xbb\xbf"), False  # SSE는 맨 앞 BOM을 뗀다.
            size += len(chunk)
            if self.clock() >= self.deadline:
                raise self._stop("실행 시간 상한에 닿음")  # 끊긴 그 글에서 멈춘다.
            if self.clock() > deadline:
                raise LLMError(f"응답이 호출 상한 {CALL_SECONDS:g}초를 넘음")
            if size > MAX_BYTES:
                raise LLMError(f"응답이 {MAX_BYTES:,}바이트를 넘음")
            *lines, buf = (buf + chunk).split(b"\n")
            for line in lines:
                yield line.rstrip(b"\r").decode("utf-8", "replace")
        if buf:
            yield buf.rstrip(b"\r").decode("utf-8", "replace")  # 마지막 줄에 줄바꿈이 없어도 읽는다.

    def _clean(self, text):
        """오류 문장에 넣을 응답 조각. 응답이 키를 되돌려 보내도 실행 기록에 남지 않게 지운다.
        게이트웨이가 보낸 글을 오류에 되돌려 담을 수 있어 P2로 가리고(이름 목록 포함) 짧게 자른다."""
        # 줄을 잇기 전에 한 번 가린다. P2의 줄 규칙(담당·문의 줄)은 줄마다 본다.
        text = mask_text(self._hide(text), self.names)
        # 제어 문자(터미널 조작), 보이지 않는 서식 글자(글자 방향 바꾸기 등), 줄 나누기 글자, 짝 없는 대리 글자(UTF-8로 쓸 수
        # 없다)는 기록과 화면을 어지럽혀 지우고, 지운 뒤 한 번 더 가린다(줄로 나뉜 번호·이름). 빈칸으로 바꾸면 '김 가명'이
        # 이름 목록과 맞지 않는다(mask._plain과 같은 이유). 먼저 자르면 잘린 키 조각과 번호 조각이 남는다.
        text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf", "Zl", "Zp", "Cs"))
        # 줄을 이으면 나뉘어 있던 번호가 긴 숫자(9001011234567)로 붙어 가리기에 걸리지 않는다. 7자리 넘는 숫자는 감춘다.
        return re.sub(r"\d{7,}", "[숫자]", mask_text(text, self.names))[:100]

    def _hide(self, text):
        for secret in self.secrets:
            text = text.replace(secret, "[키]")
        return text

    def _detail(self, event):
        """오류 칸(error, message, detail) 가운데 처음 나오는 글자 값을 ': 값'으로, 없으면 빈 글자를 돌려준다.
        나머지 칸과 객체·목록인 칸은 보낸 글이나 모델 답(공지 글)을 되돌려 담을 수 있어 오류 문장에 쓰지 않는다."""
        if isinstance(event, dict):
            for name in ("error", "message", "detail"):
                if isinstance(event.get(name), str) and event[name]:
                    return f": {self._clean(event[name])}"
        return ""

    def _reason(self, line):
        """SSE가 아닌 답 줄에서 남길 이유. JSON의 글자 오류 칸만 남긴다."""
        return f"(SSE가 아닌 응답{self._detail(_json(line))})"

    def _stop(self, reason):
        self.stopped = reason
        return StopLLM(reason)


def _check(messages, names):
    """보낼 수 있는 messages인지 본다. 게이트웨이는 role과 글자 content만 받는다. 다른 칸(images, name 등)은
    게이트웨이가 버려도 서버에는 닿으므로 막는다. 짝 없는 대리 글자는 httpx가 UTF-8로 바꾸다 다른 오류를 낸다.
    글마다 P2가 가리는 전화·이메일·주민등록번호·학번 모양, P2가 놓치는 좁은 모양(줄·빈칸 여러 개로 나뉜 번호·메일, 한글·
    유니코드 하이픈이 든 메일), 이름 목록의 이름이 있으면 Unmasked다(mask.text_ok)."""
    if not (
        isinstance(messages, list)
        and messages
        and all(
            isinstance(m, dict)
            and m.keys() == {"role", "content"}
            and isinstance(m["role"], str)
            and m["role"] in ROLES
            and isinstance(m["content"], str)
            for m in messages
        )
    ):
        raise LLMError("messages는 role(system·user·assistant)과 글자 content만 담는다")
    for m in messages:
        try:
            m["content"].encode("utf-8")
        except UnicodeEncodeError:
            raise LLMError("content에 UTF-8로 바꿀 수 없는 글자(짝 없는 대리 글자)가 있다") from None
        # P2와 같은 가리기용 사본에서 본다(원문은 그대로 보낸다). 찾은 값은 오류 문장에 넣지 않는다.
        if not text_ok(m["content"], names):
            raise Unmasked("보낼 글에 개인정보 모양이나 이름 목록의 이름이 있어 보내지 않는다(가린 글만 보낸다, 6-2절)")


def _json(text):
    """JSON으로 읽은 값. 읽지 못하면 None이다. 아주 깊게 중첩된 JSON은 RecursionError다."""
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _packed(r):
    """압축된 응답인지. 압축하지 말라고 보내도(Accept-Encoding) 무시하는 서버가 있다."""
    return r.headers.get("content-encoding", "identity").strip().lower() != "identity"


def _why(e):
    """오류 문장에 넣을 httpx 오류. repr은 역슬래시를 두 번 써서 _clean이 키를 못 찾는다."""
    return f"{type(e).__name__}: {e}"


def _tls_failed(e):
    """fetch.py와 같은 판정. httpcore가 `raise ... from None`을 해서 ssl 오류는 __cause__가 아니라 __context__에 남는다.
    처음 만나는 OSError가 진짜 원인이다."""
    while e is not None and not isinstance(e, OSError):
        e = e.__cause__ or e.__context__
    return isinstance(e, ssl.SSLCertVerificationError)
