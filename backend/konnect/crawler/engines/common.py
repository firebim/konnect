"""여러 엔진의 읽기 코드가 같이 쓰는 처리."""

import re
import unicodedata
from datetime import date
from urllib.parse import quote, urldefrag, urljoin, urlsplit

from bs4 import CData, NavigableString, Tag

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
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# 학교 도메인 호스트. 포트나 계정 정보가 붙은 주소는 맞지 않는다.
SCHOOL_HOST = re.compile(r"([a-z0-9-]+\.)*kookmin\.ac\.kr")


def unknown_template(soup, no, url, bodies, heads, title=None):
    """처음 보는 템플릿의 글(6-1절). 엔진이 그 템플릿으로 제목이나 본문을 찾지 못하면 오류 대신 이것을 돌려준다.

    본문은 엔진의 공통 본문 칸(bodies)의 첫 칸에서 엔진이 아는 머리 칸(heads)을 뺀 부분이고, 그 칸이 없으면 <body>에서
    head·header·nav·footer와 heads를 뺀 부분이다. 엔진이 아는 머리 칸의 담당자·작성자 이름과 전화만 본문에서 빠진다(6-2절).
    게시일·작성 부서·분류는 모름(None)이고 가공이 RSS·목록에서 채운다(제목도 None이면 그렇다). 첨부는 모른다(files는 늘
    빈 목록). soup을 고친다.
    """
    body, drop = soup.select_one(bodies), heads
    if body is None:
        body = soup.body if soup.body is not None else soup  # <body>가 없는 조각이면 페이지 전체(<head>는 뺀다)
        drop = f"head, header, nav, footer, {heads}"
    # 칸은 남기고 속만 끝에서부터 떼며, 겹친 칸은 안쪽부터 비운다. 칸을 떼어 내면(decompose) 지울 칸과 남길 칸이 번갈아 수만
    # 개인 글에서, 속을 앞에서부터 떼면(clear) 자식이 수만 개인 칸에서, 바깥 칸부터 비우면 수만 겹인 칸에서 시간이 제곱으로 는다.
    for tag in reversed(body.select(drop)):
        while tag.contents:
            # _self_index는 bs4 내부 인자다(4.15.0 docstring에 성능용으로 적혀 있다). bs4를 올리면 이 줄과 속도 시험을 확인한다.
            tag.contents[-1].extract(_self_index=len(tag.contents) - 1)
        tag.attrs.clear()  # 칸이 a·img 자신이면 주소(이름이 든 파일 이름)가 남는다.
    return {
        "no": no,
        "title": title,
        "posted": None,
        "dept": None,
        "label": None,
        "images": _images(body, url),
        "body": _lines(body),
        "files": [],
        "links": links(body, url),
        "url": url,
        "template_unknown": True,
        **inline_images(body),
    }


def text_of(tag, css):
    """css로 찾은 첫 태그의 글자(clean을 거친 것). 없거나 비었으면 None."""
    found = tag.select_one(css)
    return (clean(found.get_text()) or None) if found else None


def clean(text):
    """서식·제어 글자(폭 없는 글자, 방향 표시, 소프트 하이픈, NUL 등)를 빼고 공백을 하나로 접는다.

    이런 글자는 개인정보 가리기 정규식을 비껴가고, NUL은 PostgreSQL이 받지 않는다.
    """
    kept = (c for c in text if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf"))
    return " ".join("".join(kept).split())


def links(body, url):
    """본문 링크의 절대 주소(web_url). 글 자신을 가리키는 링크('#', '#top')는 빼고, 같은 주소는 한 번만 둔다.

    다른 곳의 '#' 뒤는 남긴다. 해시 주소를 쓰는 사이트(학교 도서관 등)는 '#' 뒤가 화면 경로라서, 떼면 신청 링크가 첫
    화면이 된다. 정보 위치 "링크만"(6-7절) 판정과 신청 링크에 쓴다.
    """
    found = {}  # 넣은 차례를 지키는 집합. 링크가 수만 개인 글에서도 시간이 링크 수에 비례한다.
    for a in body.select("a[href]"):
        if (href := web_url(a["href"], url)) and urldefrag(href).url != url:
            found[href] = None
    return list(found)


def web_url(href, base):
    """본문의 링크·이미지 주소를 base 기준 절대 주소로 바꾼다. 화면에 내거나 받을 수 없는 주소면 None.

    http·https만 남긴다(javascript:·mailto: 금지). 호스트가 없거나, 호스트에 %xx나 보이지 않는 글자가 있거나, 계정
    자리가 있는 주소(`http://user@example.com`, `http:user@example.com`, `https:user@example.com`,
    `https://user%40example.com/`)는 담당자 메일을 잘못 쓴 것이라 뺀다(board-v2 E형 fixture). 앞의 제어 글자와 중간의 탭·줄바꿈은 브라우저처럼 떼고 본
    주소를 돌려준다. 'https://[::1' 같은 깨진 주소도 None이다. 링크·이미지 하나 때문에 글을 못 읽으면 안 된다.
    """
    try:
        href = href.strip()
        # 'https:user@example.com'은 글 주소와 같은 https라 상대 주소로 풀려 메일이 경로에 남으므로 합치기 전에 본다.
        written = urlsplit(href)
        parts = urlsplit(urljoin(base, href))
    except ValueError:
        return None
    if written.scheme in ("http", "https") and not written.netloc and "@" in written.path:
        return None  # 'https:/upload/a.png'처럼 메일 모양이 아니면 브라우저처럼 같은 사이트 주소로 둔다.
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        return None
    # 호스트에 %xx, 바꿀 글자(폭 없는 글자 등), 브라우저가 지우거나 바꿔 읽는 글자(결합 글자, 전각 영문, 。)가 있으면
    # 브라우저와 Python이 보는 호스트가 갈린다.
    host = parts.hostname
    if any(c == "%" or _escape(c) != c for c in parts.netloc) or unicodedata.normalize("NFKC", host) != host:
        return None
    if not all(c.isalnum() or c in "-.:" for c in host):
        return None
    return "".join(map(_escape, parts.geturl()))


def _escape(c):
    """화면이 주소로 속성을 깨거나(따옴표·꺾쇠·공백) 주소를 속이는(제어·방향 바꿈·폭 없는 글자) 글자만 %xx로 바꾼다.

    한글·전각 글자·원래 있던 %xx는 그대로 둔다. 개인정보 가리기(P2)가 이 글자로 메일·이름을 찾는다.
    """
    return quote(c) if c.isspace() or c in "\"'<>\\`" or unicodedata.category(c) in ("Cc", "Cf") else c


def _images(body, url):
    """본문 이미지의 절대 주소. data: 같은 주소와 깨진 주소는 빼고, 같은 주소는 한 번만 둔다.

    학교 밖 주소도 남긴다(이미지만 있는 글 판단, 6-7절). 받을 주소는 포스터 받기에서 거른다(4-3절).
    """
    images = {}  # 넣은 차례를 지키는 집합. 가공은 실행마다 모든 원본을 다시 읽으므로 이미지 수에 비례하게 한다.
    for img in body.select("img[src]"):
        # 링크와 같은 검사를 거친다. 메일이 든 주소는 빼고, 따옴표·방향 바꿈 글자는 %xx로 바꾼다(common.web_url).
        # 빈 src나 '#'은 글 주소 자신이 된다. 이미지 수가 부풀고 포스터 받기가 같은 글을 다시 요청하게 되므로 뺀다.
        if (src := web_url(img["src"], url)) and urldefrag(src).url != url:
            images[src] = None
    return list(images)


def inline_images(body):
    """본문에 붙여 넣은 data: 이미지(base64 포스터 등) 수를 {"inline_images": 수}로, 없으면 빈 dict로 돌려준다.

    data: 주소는 images에 넣지 않는다(_images). 받을 주소가 아니고, 넣으면 가리기의 주소 검사와 가공 결과에 base64가
    들어간다. 수는 정보 위치 '이미지만'(6-7절)에만 쓴다. 없을 때 칸을 두지 않아 읽기 결과의 칸 이름은 그대로다.
    ponytail: 빈 자리 채우기용 1px data: 이미지도 센다. 짧은 글이 '이미지만'이 되어 원문 안내가 붙는 쪽으로 틀린다.
    """
    count = sum(img["src"].strip().lower().startswith("data:") for img in body.select("img[src]"))
    return {"inline_images": count} if count else {}


def _date(text):
    """'2026-09-07'에서 날짜를 읽는다. 없거나 없는 날짜면 None."""
    m = DATE.search(text)
    try:
        return date.fromisoformat(m[0]) if m else None
    except ValueError:  # 2026-02-30 같은 날짜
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
    return "\n".join(line for line in map(clean, "".join(parts).split(LINE_MARK)) if line)
