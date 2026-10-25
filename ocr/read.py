"""포스터 이미지의 글자를 읽는다(collect 명세 6-3절, 작업 목록 collect-process.md P8).

크롤러(backend, Python 3.14)의 `run --step process`가 이 파일을 하위 프로세스로 부른다. paddlepaddle이 3.14를 지원하지
않아 이 폴더에 따로 만든 Python 3.13 환경에서 돈다(docs/decisions/2026-10-16-local-ocr-paddleocr.md).
`python read.py <남은 초>`로 부르고, 표준 입력으로 이미지 경로를 한 줄에 하나씩 받아 모델을 한 번 올린 뒤
{"ready": true} 한 줄과, 장마다 JSON 한 줄({"path", "text"} 또는 {"path", "error"})을 표준 출력에 쓴다. ready 없이 끝나면
크롤러는 환경 문제로 본다. 다음 장을 마칠 여유가 없으면 새 장을 시작하지 않고 끝난다(남은 장은 크롤러가 다음 실행에
넘긴다). 남은 초는 무거운 불러오기 전에 잰 시각부터 센다. 입출력은 UTF-8이다(Windows 기본 cp949가 아니다).
읽은 글자는 가리기 전이라 파일로 쓰지 않는다. 가리기와 저장은 크롤러가 한다. 시험: `uv run python -m doctest read.py`
"""

import io
import json
import os
import re
import struct
import sys
import time
import zipfile
import zlib
from xml.etree import ElementTree

STARTED = time.monotonic()  # paddle 불러오기(수 초)보다 먼저 잰다. 남은 초는 여기서부터 센다.
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")  # 실행마다 모델 저장소에 접속해 보지 않는다

import numpy as np  # noqa: E402  위 설정은 불러오기 전에 해야 한다
import olefile  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
from paddleocr import PaddleOCR  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

# 다음 장을 마칠 여유. 남은 시간이 이보다 적으면 새 장을 시작하지 않는다(결정 기록: 가장 큰 포스터가 이 PC에서 53초).
IMAGE_SECONDS = 60
# 첨부(2026-10-25-attachment-text-libraries.md). PDF는 앞 PDF_PAGES쪽의 글자를 보고, 글자 없는 쪽은 PDF_OCR_PAGES쪽까지만
# 그림으로 바꿔 읽는다(한 쪽에 포스터 한 장만큼 걸린다). HWP 문단의 조종 글자 가운데 8글자 자리를 차지하는 것.
PDF_PAGES = 30
PDF_OCR_PAGES = 3
HWP_WIDE = {*range(1, 10), 11, 12, *range(14, 24)}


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
            line = {"path": path, "text": _read(path, ocr)}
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
    return _bgr(rgb)


def _bgr(img):
    """PIL 그림을 paddle이 받는 BGR 배열로 준다."""
    return np.ascontiguousarray(np.asarray(img.convert("RGB"))[:, :, ::-1])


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


def _hwp_records(data):
    """HWP 5.0 본문 구역(압축을 푼 것)의 레코드에서 문단 글자(PARA_TEXT, 태그 67)만 줄로 잇는다.
    레코드 머리 4바이트는 태그 10비트·수준 10비트·크기 12비트이고, 크기가 0xFFF면 다음 4바이트가 크기다. 글자는 UTF-16LE이고
    32보다 작은 글자는 조종 글자다. 표·그림 같은 조종 글자(1~9, 11, 12, 14~23)는 8글자 자리를 차지해 건너뛴다.

    >>> import struct
    >>> def rec(tag, body): return struct.pack("<I", tag | (len(body) << 20)) + body
    >>> text = "가명 장학금".encode("utf-16-le") + struct.pack("<H", 11) + b"\\0" * 14 + "모집".encode("utf-16-le")
    >>> _hwp_records(rec(66, b"\\0" * 4) + rec(67, text) + rec(67, "둘째 줄".encode("utf-16-le")))
    '가명 장학금모집\\n둘째 줄'
    """
    lines, i = [], 0
    while i + 4 <= len(data):
        (head,) = struct.unpack_from("<I", data, i)
        i += 4
        tag, size = head & 0x3FF, head >> 20
        if size == 0xFFF:
            (size,) = struct.unpack_from("<I", data, i)
            i += 4
        if tag == 67:
            lines.append(_hwp_para(data[i:i + size]))
        i += size
    return "\n".join(line for line in lines if line.strip())


def _hwp_para(body):
    out, j = bytearray(), 0
    while j + 2 <= len(body):
        (c,) = struct.unpack_from("<H", body, j)
        if c in HWP_WIDE:
            out += b" \0" if c == 9 else b""  # 탭은 빈칸으로
            j += 16
            continue
        if c >= 32:
            out += body[j:j + 2]
        elif c == 10:
            out += b"\n\0"
        j += 2
    return out.decode("utf-16-le", "replace")


def _hwp_text(path):
    """HWP 5.0 파일의 본문 구역(BodyText/Section<n>)에서 글자를 꺼낸다. 암호가 걸렸거나 배포용이면 ValueError."""
    with olefile.OleFileIO(path) as ole:
        (flags,) = struct.unpack_from("<I", ole.openstream("FileHeader").read(), 36)
        if flags & 0b110:
            raise ValueError("암호가 걸렸거나 배포용 HWP라 글자를 읽지 못한다")
        sections = sorted(
            (e for e in ole.listdir() if len(e) == 2 and e[0] == "BodyText" and re.fullmatch(r"Section\d+", e[1])),
            key=lambda e: int(e[1][7:]),
        )
        parts = []
        for entry in sections:
            data = ole.openstream(entry).read()
            parts.append(_hwp_records(zlib.decompress(data, -15) if flags & 1 else data))
    return "\n".join(p for p in parts if p)


def _hwpx_text(file):
    """HWPX(zip 안 Contents/section<n>.xml)에서 문단(p)마다 글자(t)를 이어 줄로 준다.

    >>> import io, zipfile
    >>> buf = io.BytesIO()
    >>> ns = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"'
    >>> with zipfile.ZipFile(buf, "w") as z:
    ...     z.writestr("Contents/section1.xml", f'<s {ns}><hp:p><hp:run><hp:t>둘째</hp:t></hp:run></hp:p></s>')
    ...     z.writestr("Contents/section0.xml", f'<s {ns}><hp:p><hp:run><hp:t>첫</hp:t><hp:t> 줄</hp:t></hp:run></hp:p></s>')
    >>> _hwpx_text(buf)
    '첫 줄\\n둘째'
    """
    lines = []
    with zipfile.ZipFile(file) as z:
        names = [n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)]
        for name in sorted(names, key=lambda n: int(re.search(r"\d+", n)[0])):
            # 문단이 시작하면 새 줄, 글자 요소가 끝나면 그 줄에 잇는다. 표 칸 속 문단도 제 줄이 된다.
            for event, el in ElementTree.iterparse(io.BytesIO(z.read(name)), events=("start", "end")):
                tag = el.tag.rsplit("}", 1)[-1]
                if event == "start" and tag == "p":
                    lines.append("")
                elif event == "end" and tag == "t" and lines:
                    lines[-1] += el.text or ""
    return "\n".join(line for line in lines if line.strip())


def _pdf_text(source, ocr=None):
    """PDF 쪽마다 글자를 꺼낸다. 글자가 없는 쪽(스캔)은 ocr이 있으면 쪽을 그림으로 바꿔 읽는다. 앞 PDF_PAGES쪽만 본다.

    >>> pdf = b"%PDF-1.4\\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\\n"
    >>> pdf += b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 100]/Contents 4 0 R"
    >>> pdf += b"/Resources<</Font<</F1 5 0 R>>>>>>endobj\\n4 0 obj<</Length 36>>stream\\nBT /F1 12 Tf 10 50 Td (Apply by 10/30) Tj ET\\nendstream endobj\\n"
    >>> pdf += b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\\ntrailer<</Root 1 0 R>>\\n%%EOF"
    >>> _pdf_text(pdf)
    'Apply by 10/30'
    """
    pdf, out, scanned = pdfium.PdfDocument(source), [], 0
    try:
        for k in range(min(len(pdf), PDF_PAGES)):
            page = pdf[k]
            text = page.get_textpage().get_text_range().replace("\r\n", "\n").strip()
            if not text and ocr is not None and scanned < PDF_OCR_PAGES:
                scanned += 1
                text = "\n".join(_lines(p) for p in ocr.predict(_bgr(page.render(scale=2).to_pil())))
            if text:
                out.append(text)
    finally:
        pdf.close()
    return "\n".join(out)


def _read(path, ocr):
    """경로 하나의 글자. 확장자로 PDF·HWP·HWPX를 가르고, 나머지(image-<n>, 그림 첨부)는 그림으로 읽는다."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return _pdf_text(path, ocr)
    if ext == ".hwp":
        return _hwp_text(path)
    if ext == ".hwpx":
        return _hwpx_text(path)
    return "\n".join(_lines(page) for page in ocr.predict(_pixels(path)))


if __name__ == "__main__":
    main()
