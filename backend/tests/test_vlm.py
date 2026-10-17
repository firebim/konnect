# llm-x 게이트웨이(Qwen3)가 이미지를 읽는지(VLM) 확인한다. 진짜 API를 부르므로 LLM_API_KEY가 없으면 건너뛴다.
# 내 PC에서 실행: backend 폴더에서 `uv run --env-file ../.env pytest tests/test_vlm.py -s`
# 보내는 것은 빨강·파랑 두 칸짜리 가짜 그림뿐이다(학교 포스터·개인정보 아님).
# 게이트웨이는 OpenAI 호환이 아니다: POST {LLM_BASE_URL}/chat, 응답은 `data: {json}` 줄의 SSE.
# 이미지를 어떤 모양으로 받는지 몰라서 두 모양을 모두 보낸다. 통과한 쪽이 되는 모양이다.
# 2026-10-16 결과: 둘 다 안 된다. content 배열은 400(content는 글자만 받음), images 칸은 조용히 버려진다.
# 그래서 xfail이다. 게이트웨이가 이미지를 받게 되면 XPASS로 뜬다(그때 xfail을 지운다).
# 이미지는 OCR로 먼저 읽기로 했다(docs/decisions/2026-10-16-local-ocr-paddleocr.md). 이 시험은 그 폴백(API) 후보를 보는 용도다.
import base64
import json
import os
import struct
import zlib

import httpx
import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("LLM_API_KEY"), reason="LLM_API_KEY 없음(.env에 적고 --env-file로 실행)"
)

QUESTION = "Name the two colors in this image, in English, lowercase."


def two_color_png(size=128):
    """왼쪽 절반 빨강, 오른쪽 절반 파랑인 PNG 바이트."""
    row = b"\x00" + b"\xff\x00\x00" * (size // 2) + b"\x00\x00\xff" * (size // 2)

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8비트 RGB
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(row * size))
        + chunk(b"IEND", b"")
    )


def chat(messages):
    """게이트웨이에 한 번 묻고 답 글자를 돌려준다. 오류 이벤트나 [DONE] 없는 끝은 시험 실패."""
    base = os.environ["LLM_BASE_URL"].strip().rstrip("/")
    body = {
        "messages": messages,
        "stream": True,  # 게이트웨이가 비스트리밍 호출을 약 100초에 끊는다
        "web_search": False,
        "thinking_enabled": os.environ.get("LLM_THINKING", "0").strip() == "1",
    }
    headers = {"Authorization": "Bearer " + os.environ["LLM_API_KEY"].strip()}
    parts, done = [], False
    with httpx.stream("POST", f"{base}/chat", headers=headers, json=body, timeout=60) as resp:
        if resp.status_code >= 400:
            resp.read()
            pytest.fail(f"{resp.status_code} {resp.text[:500]}")
        for line in resp.iter_lines():
            if not line.startswith("data:"):
                continue
            payload = line[len("data:"):].strip()
            if payload == "[DONE]":
                done = True
                break
            event = json.loads(payload)
            if event.get("type") == "error":
                pytest.fail(f"error 이벤트: {event}")
            if event.get("type") == "token":
                parts.append(event["text"])
    assert done, "[DONE] 없이 끝남"
    return "".join(parts)


def content_array(image):  # OpenAI 모양
    url = f"data:image/png;base64,{image}"
    return [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": url}},
        {"type": "text", "text": QUESTION},
    ]}]


def images_field(image):  # Ollama 모양
    return [{"role": "user", "content": QUESTION, "images": [image]}]


@pytest.mark.xfail(reason="2026-10-16 기준 게이트웨이가 이미지를 받지 않는다", strict=False)
@pytest.mark.parametrize("make", [content_array, images_field], ids=lambda f: f.__name__)
def test_gateway_reads_image(make):
    image = base64.b64encode(two_color_png()).decode()
    answer = chat(make(image)).lower()
    print(f"\n[{make.__name__}] {answer}")
    assert any(w in answer for w in ("red", "빨")) and any(w in answer for w in ("blue", "파")), answer
