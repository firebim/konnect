"""본교(SYWORKS) 하위 게시판의 목록과 상세를 읽는다(collect 명세 4-1, 6-1절).

칸 위치는 docs/recon/detail-structure.md 2-1절을 따른다. 담당자 이름·전화 칸은 읽지 않는다(6-2절).
"""

import re
from datetime import date
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

HOST = "www.kookmin.ac.kr"
# 글 주소: /user/kmuNews/notice/<게시판코드>/<글번호>/view.do. 글번호는 모든 하위 게시판이 같이 쓴다(ETL-030).
VIEW_PATH = re.compile(r"/user/kmuNews/notice/\d+/(\d+)/view\.do")
# 줄을 나누는 태그. 나머지(span, strong, a 등)는 글자를 이어 붙인다(태그로 쪼개진 이메일도 한 덩어리가 된다).
BLOCK_TAGS = [
    "p", "div", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd",
    "table", "caption", "tr", "section", "article", "blockquote", "pre", "center", "figure", "figcaption",
    "address",
]
CELL_TAGS = ["td", "th"]  # 표 칸은 공백으로 나눈다.
# 블록 태그 자리 표시. HTML 소스의 줄바꿈은 줄 나눔이 아니라 공백이라서 다른 글자를 쓴다.
LINE_MARK = "\x00"
INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))  # 폭 없는 글자


def parse_list(html, list_url):
    """목록 한 쪽에서 글마다 {no, url, title, pinned, label, list_date}를 돌려준다.

    고정글(li.notice)은 목록에 날짜·분류가 없어 None이다. 글 행이 없거나 글 주소가 아닌 행이 있으면
    ValueError. 건너뛰면 그 글이 조용히 빠지므로 목록 모양이 바뀐 것으로 보고 멈춘다.
    """
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select("div.board_list > ul > li")
    if not rows:  # 수집하는 하위 게시판은 모두 글이 있다.
        raise ValueError(f"본교 목록에서 글 행(div.board_list > ul > li)을 찾지 못했다: {list_url}")
    posts = []
    for li in rows:
        a = li.select_one("a[href]")
        if a is None:
            raise ValueError(f"본교 목록에 링크 없는 행이 있다: {list_url}")
        no, url = _post_url(urljoin(list_url, a["href"]))
        posts.append({
            "no": no,
            "url": url,
            "title": _text_of(li, "p.title"),
            "pinned": "notice" in li.get("class", []),
            "label": _text_of(li, "span.ctg_name"),
            "list_date": _date(_text_of(li, "div.board_etc > span")),  # 첫 칸이 날짜, 셋째 칸은 담당자 이름
        })
    return posts


def parse_detail(html, url):
    """상세 한 쪽에서 6-1절의 칸 {no, title, posted, dept, label, body, images, files, url}을 돌려준다.

    게시일·작성 부서·분류를 못 찾으면 None(모름)이다. 제목이나 본문을 못 찾으면 ValueError.
    """
    no, url = _post_url(url)
    soup = BeautifulSoup(html, "html.parser")
    title = _text_of(soup, "div.view_top p.view_tit")
    body = soup.select_one("div.view_cont div.view_inner")
    # 처음 보는 템플릿 처리(6-1절)는 작업 9번에서 붙인다.
    if title is None or body is None:
        raise ValueError(f"본교 상세에서 제목이나 본문을 찾지 못했다: {url}")
    posted = dept = None
    for span in soup.select("div.view_top div.board_etc > span"):
        text = " ".join(span.get_text().split())
        if text.startswith("작성일"):
            posted = _date(text)
        elif text.startswith("담당부서"):
            dept = text.removeprefix("담당부서").strip() or None
    srcs = (urljoin(url, img["src"].strip()) for img in body.select("img[src]"))
    return {
        "no": no,
        "title": title,
        "posted": posted,
        "dept": dept,
        "label": _text_of(soup, "div.view_top span.ctg_name"),  # 표본 15개 모두 비어 있었다.
        "body": _lines(body),
        # data: 주소는 받을 수 없어 빼고, 같은 이미지는 한 번만 둔다.
        "images": list(dict.fromkeys(s for s in srcs if urlsplit(s).scheme in ("http", "https"))),
        "files": [],  # 본교 첨부 목록은 portal API에서만 나와 읽지 않는다(4-3절).
        "url": url,
    }


def _post_url(url):
    """본교 글 주소에서 (글번호, 쿼리를 뺀 원문 주소)를 돌려준다. 본교 글 주소가 아니면 ValueError.

    다른 호스트 주소를 돌려주면 수집 대상이 정하지 않은 곳으로 넓어진다.
    """
    parts = urlsplit(url)
    m = VIEW_PATH.fullmatch(parts.path)
    if parts.scheme != "https" or parts.netloc != HOST or m is None:
        raise ValueError(f"본교 글 주소가 아니다: {url!r}")
    return m[1], f"https://{HOST}{parts.path}"


def _text_of(tag, css):
    """css로 찾은 첫 태그의 글자(공백은 하나로 접는다). 없거나 비었으면 None."""
    found = tag.select_one(css)
    return (" ".join(found.get_text().split()) or None) if found else None


def _date(text):
    """'2026.09.28'이나 '작성일 2026.10.02'에서 날짜를 읽는다. 없거나 없는 날짜면 None."""
    m = re.search(r"(\d{4})\.(\d{2})\.(\d{2})", text or "")
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:  # 2026.02.30 같은 날짜
        return None


def _lines(tag):
    """태그 안 글자를 줄 단위로 돌려준다. 블록 태그 앞뒤에서 줄을 나누고, 줄 안 공백은 하나로 접고, 빈 줄은 뺀다."""
    for block in tag.find_all(BLOCK_TAGS):
        block.insert_before(LINE_MARK)
        block.insert_after(LINE_MARK)
    for cell in tag.find_all(CELL_TAGS):
        cell.insert_after(" ")
    for pre in tag.find_all("pre"):  # pre 안의 줄바꿈은 진짜 줄 나눔이다.
        for s in list(pre.strings):  # .strings는 주석을 빼고 준다.
            s.replace_with(s.replace("\n", LINE_MARK))
    lines = (" ".join(line.split()) for line in tag.get_text().translate(INVISIBLE).split(LINE_MARK))
    return "\n".join(line for line in lines if line)
