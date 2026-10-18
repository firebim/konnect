"""포스터 이미지의 글자를 읽는다(collect 명세 6-3절, 작업 목록 collect-process.md P8).

크롤러(backend, Python 3.14)의 `run --step process`가 이 파일을 하위 프로세스로 부른다. paddlepaddle이 3.14를 지원하지
않아 이 폴더에 따로 만든 Python 3.13 환경에서 돈다(docs/decisions/2026-10-16-local-ocr-paddleocr.md).
`python read.py <남은 초>`로 부르고, 표준 입력으로 이미지 경로를 한 줄에 하나씩 받아 모델을 한 번 올린 뒤
{"ready": true} 한 줄과, 장마다 JSON 한 줄({"path", "text"} 또는 {"path", "error"})을 표준 출력에 쓴다. ready 없이 끝나면
크롤러는 환경 문제로 본다. 다음 장을 마칠 여유가 없으면 새 장을 시작하지 않고 끝난다(남은 장은 크롤러가 다음 실행에
넘긴다). 남은 초는 무거운 불러오기 전에 잰 시각부터 센다. 입출력은 UTF-8이다(Windows 기본 cp949가 아니다).
읽은 글자는 가리기 전이라 파일로 쓰지 않는다. 가리기와 저장은 크롤러가 한다. 시험: `uv run python -m doctest read.py`
"""

import json
import os
import sys
import time

STARTED = time.monotonic()  # paddle 불러오기(수 초)보다 먼저 잰다. 남은 초는 여기서부터 센다.
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")  # 실행마다 모델 저장소에 접속해 보지 않는다

import numpy as np  # noqa: E402  위 설정은 불러오기 전에 해야 한다
from paddleocr import PaddleOCR  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

# 다음 장을 마칠 여유. 남은 시간이 이보다 적으면 새 장을 시작하지 않는다(결정 기록: 가장 큰 포스터가 이 PC에서 53초).
IMAGE_SECONDS = 60


def main():
    deadline = STARTED + float(sys.argv[1])
    sys.stdin.reconfigure(encoding="utf-8")
    out = sys.stdout
    out.reconfigure(encoding="utf-8")
    sys.stdout = sys.stderr  # 라이브러리가 print로 쓰는 안내가 JSON 줄에 섞이지 않게 한다
    paths = [line.strip() for line in sys.stdin if line.strip()]
    ocr = PaddleOCR(
        # 가벼운 위치 찾기·읽기 모델(결정 기록). 모델 이름을 하나라도 주면 lang이 무시되므로 읽기 모델도 적는다.
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="korean_PP-OCRv5_mobile_rec",
        # 결정 기록의 시험처럼 두 모델(18MB)만 쓴다. 기본값은 문서 방향·펴기·줄 방향 모델까지 올린다.
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        enable_mkldnn=False,  # Windows CPU에서 필요하다(결정 기록)
    )
    out.write(json.dumps({"ready": True}) + "\n")  # 여기까지 오면 환경은 된다. 뒤에 끝나면 읽던 장 탓이다.
    out.flush()
    for path in paths:
        if time.monotonic() + IMAGE_SECONDS > deadline:
            break
        try:
            line = {"path": path, "text": "\n".join(_lines(page) for page in ocr.predict(_pixels(path)))}
        except Exception as e:  # 한 장이 깨져도 다음 장을 읽는다
            line = {"path": path, "error": f"{type(e).__name__}: {e}"}
        out.write(json.dumps(line, ensure_ascii=False) + "\n")
        out.flush()  # 제한 시간에 걸려 끊겨도 읽은 장은 크롤러가 받는다


def _pixels(path):
    """그림을 풀어 paddle이 받는 BGR 배열로 준다. 경로를 그대로 주면 확장자 없는 이름(크롤러가 쓰는 image-<n>)을 오류 없이
    빈 결과로 넘긴다. EXIF 방향을 바로잡고, 투명한 곳(투명 배경 PNG)은 흰 바탕에 얹는다. 움직이는 GIF는 첫 장만 읽는다."""
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGBA")
        rgb = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img).convert("RGB")
    return np.ascontiguousarray(np.asarray(rgb)[:, :, ::-1])


def _lines(page):
    """한 장의 글 상자를 줄로 잇는다. 세로 가운데가 그 줄 첫 상자의 세로 범위 안이면 같은 줄로 보고 왼쪽부터 빈칸으로 잇는다.
    상자마다 줄을 나누면 '문의: 교학팀 / 김가명 / 02-…'의 이름이 연락처 줄에서 떨어져 가리기가 놓친다.

    >>> _lines({"rec_texts": ["02-000-0000", "문의:", "제목", "김가명"],
    ...         "rec_boxes": [[300, 52, 400, 70], [0, 50, 60, 72], [0, 0, 80, 30], [100, 48, 160, 74]]})
    '제목\\n문의: 김가명 02-000-0000'
    """
    rows = []  # [위, 아래, [(왼쪽, 글자)]]
    for box, text in sorted(zip(page["rec_boxes"], page["rec_texts"]), key=lambda b: b[0][1] + b[0][3]):
        if rows and rows[-1][0] <= (box[1] + box[3]) / 2 <= rows[-1][1]:
            rows[-1][2].append((box[0], text))
        else:
            rows.append([box[1], box[3], [(box[0], text)]])
    return "\n".join(" ".join(text for _, text in sorted(row[2])) for row in rows)


if __name__ == "__main__":
    main()
