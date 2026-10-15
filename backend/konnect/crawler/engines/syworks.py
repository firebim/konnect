"""본교(SYWORKS) 하위 게시판의 목록과 상세를 읽는다(collect 명세 4-1, 6-1절).

칸 위치는 docs/recon/detail-structure.md 2-1절을 따른다. 담당자 이름·전화 칸은 읽지 않는다(6-2절).
"""

import re
import unicodedata
from datetime import date
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, CData, NavigableString, Tag

HOST = "www.kookmin.ac.kr"
# 글 주소: /user/kmuNews/notice/<게시판코드>/<글번호>/view.do. 글번호는 모든 하위 게시판이 같이 쓴다(ETL-030).
# 글번호는 폴더 이름이 되므로 \d(전각 숫자도 받음)가 아니라 0-9만 받는다.
VIEW_PATH = re.compile(r"/user/kmuNews/notice/[0-9]+/([0-9]+)/view\.do")
# 줄을 나누는 태그. 나머지(span, strong, a 등)는 글자를 이어 붙인다(태그로 쪼개진 이메일도 한 덩어리가 된다).
BLOCK_TAGS = [
    "p", "div", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd",
    "table", "caption", "tr", "section", "article", "blockquote", "pre", "center", "figure", "figcaption",
    "address",
]
CELL_TAGS = ["td", "th"]  # 표 칸은 공백으로 나눈다.
# 블록 태그 자리 표시. HTML 소스의 줄바꿈은 줄 나눔이 아니라 공백이라서 다른 글자를 쓴다.
LINE_MARK = "\x00"
# 본문으로 읽는 글자 종류. get_text()와 같아서 주석, script·style·template 안의 글자는 뺀다.
TEXT_TYPES = (NavigableString, CData)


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
    # 머리는 첫 view_top만 본다. 본문에 붙여 넣은 다른 페이지의 머리가 게시일을 덮어쓰면 글이 옛 글로 보인다.
    head = soup.select_one("div.view_top")
    title = _text_of(head, "p.view_tit") if head else None
    body = soup.select_one("div.view_cont div.view_inner")
    # 처음 보는 템플릿 처리(6-1절)는 작업 9번에서 붙인다.
    if title is None or body is None:
        raise ValueError(f"본교 상세에서 제목이나 본문을 찾지 못했다: {url}")
    posted = dept = None
    for span in head.select("div.board_etc > span"):
        text = _clean(span.get_text())
        if text.startswith("작성일"):
            posted = _date(text)
        elif text.startswith("담당부서"):
            dept = text.removeprefix("담당부서").strip() or None
    return {
        "no": no,
        "title": title,
        "posted": posted,
        "dept": dept,
        "label": _text_of(head, "span.ctg_name"),  # 표본 15개 모두 비어 있었다.
        "images": _images(body, url),
        "body": _lines(body),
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


def _images(body, url):
    """본문 이미지의 절대 주소. data: 같은 주소와 깨진 주소는 빼고, 같은 주소는 한 번만 둔다.

    학교 밖 주소도 남긴다(이미지만 있는 글 판단, 6-7절). 받을 주소는 포스터 받기에서 거른다(4-3절).
    """
    images = []
    for img in body.select("img[src]"):
        try:
            src = urljoin(url, img["src"].strip())
            ok = urlsplit(src).scheme in ("http", "https")
        except ValueError:  # 'https://[::1' 같은 주소. 이미지 하나 때문에 글을 못 읽으면 안 된다.
            continue
        if ok and src not in images:
            images.append(src)
    return images


def _text_of(tag, css):
    """css로 찾은 첫 태그의 글자(_clean을 거친 것). 없거나 비었으면 None."""
    found = tag.select_one(css)
    return (_clean(found.get_text()) or None) if found else None


def _clean(text):
    """서식·제어 글자(폭 없는 글자, 방향 표시, 소프트 하이픈, NUL 등)를 빼고 공백을 하나로 접는다.

    이런 글자는 개인정보 가리기 정규식을 비껴가고, NUL은 PostgreSQL이 받지 않는다.
    """
    kept = (c for c in text if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf"))
    return " ".join("".join(kept).split())


def _date(text):
    """'2026.09.28'이나 '작성일 2026.10.02'에서 날짜를 읽는다. 없거나 없는 날짜면 None."""
    m = re.search(r"(\d{4})\.(\d{2})\.(\d{2})", text or "")
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:  # 2026.02.30 같은 날짜
        return None


def _lines(tag):
    """태그 안 글자를 줄 단위로 돌려준다. 블록 태그 앞뒤에서 줄을 나누고, 줄 안 공백은 하나로 접고, 빈 줄은 뺀다.

    트리를 고치지 않고 한 번만 훑는다. 트리에 표시를 넣으면 넣을 때마다 형제나 조상을 다시 훑어서
    문단이 수천 개이거나 닫히지 않은 태그가 수천 겹인 글에서 수 초~수십 초가 걸린다.
    """
    parts, in_pre = [], 0
    stack = [(iter(tag.contents), "", False)]  # (자식들, 태그를 나올 때 붙일 글자, pre인가)
    while stack:
        children, end, is_pre = stack[-1]
        child = next(children, None)
        if child is None:
            stack.pop()
            parts.append(end)
            in_pre -= is_pre
        elif isinstance(child, Tag):
            block = child.name in BLOCK_TAGS
            end = LINE_MARK if block else " " if child.name in CELL_TAGS else ""
            parts.append(LINE_MARK if block else "")
            stack.append((iter(child.contents), end, child.name == "pre"))
            in_pre += child.name == "pre"
        elif type(child) in TEXT_TYPES:
            parts.append(child.replace("\n", LINE_MARK) if in_pre else child)  # pre 안의 줄바꿈은 진짜 줄 나눔이다.
    return "\n".join(line for line in map(_clean, "".join(parts).split(LINE_MARK)) if line)
