"""공지 한 건의 본문 글자 수·이미지·첨부를 센다(이미지·첨부 의존도 분석 1단계).

결정 기록: docs/decisions/2026-10-14-notice-attachment-analysis.md. 저장된 원본 HTML만 읽고 요청하지 않는다.
board-v2 읽기는 엔진 파서(작업 9번)가 나오기 전의 임시 읽기다. 9번이 들어오면 거기서 본문·첨부를 받아 쓴다.
"""

import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

from konnect.crawler.engines import kmucms, lincrise, syworks
from konnect.crawler.engines.common import clean

PHOTO_ONLY_CHARS = 60  # 결정 기록: 본문 60자 미만, 본문 이미지 1장 이상, 첨부 0이면 사진만 있는 글
# board-v2 템플릿 A~G의 본문 칸(docs/recon/detail-structure.md 2-2절). 첫 수집 원본 23개 게시판은 모두 맞았다.
BOARDV2_BODY = ("#view-detail-data", ".board-content-inner", ".board-contents", ".view-content")
# shortcut: 낱말만 본다. 틀린 글은 2단계에서 사람이 30건 확인할 때 걸러진다.
DEADLINE = re.compile(r"마감|까지|기한|접수")
TARGET = re.compile(r"대상|자격|지원 ?가능")
PARSERS = {"syworks": syworks, "kmucms": kmucms, "lincrise": lincrise}


def measure(engine, html, url):
    """{chars, images, files, deadline, target, photo_only}를 돌려준다. 본문을 못 읽으면 ValueError.

    files는 첨부 확장자 목록이다. 첨부를 읽지 못하는 엔진(본교는 portal API, linc/rise는 모양 모름)은 None(미확인)이고,
    그 글의 photo_only는 첨부가 없다고 보고 센 값이라 실제보다 많을 수 있다.
    """
    if engine == "boardv2":
        text, images, files = _boardv2(html)
    else:
        post = PARSERS[engine].parse_detail(html, url)
        text, images = " ".join(post["body"]), len(post["images"])
        files = [_ext(f["name"]) for f in post["files"]] if engine == "kmucms" else None
    chars = len("".join(text.split()))
    return {
        "chars": chars,
        "images": images,
        "files": files,
        "deadline": bool(DEADLINE.search(text)),
        "target": bool(TARGET.search(text)),
        "photo_only": chars < PHOTO_ONLY_CHARS and images >= 1 and not files,
    }


def _boardv2(html):
    soup = BeautifulSoup(html, "html.parser")
    body = next((b for css in BOARDV2_BODY if (b := soup.select_one(css))), None)
    if body is None:
        raise ValueError("board-v2 상세에서 본문을 찾지 못했다")
    images = {i["src"] for i in body.select("img[src]")}
    # 첨부는 본문 밖의 wfile 링크다. 본문 안에 건 링크는 글쓴이가 넣은 링크라 첨부가 아니다.
    hrefs = {a["href"] for a in soup.select('a[href*="/files-v2/"]') if not any(p is body for p in a.parents)}
    return clean(body.get_text(" ")), len(images), sorted(_ext(unquote(urlsplit(h).path)) for h in hrefs)


def _ext(name):
    """파일 이름의 확장자(소문자, 점 포함). 없으면 빈 글자."""
    return PurePosixPath(name).suffix.lower()
