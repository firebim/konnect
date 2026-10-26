"""학교 게시판 읽기. 엔진 넷(본교 syworks, board-v2, cms, linc/rise)의 목록·RSS·상세에서 칸을 꺼낸다.

칸 위치는 docs/recon/detail-structure.md를 따른다. 작성자·담당자 칸은 실명이 있어 읽지 않는다.
켜진 게시판이 쓰는 모양만 둔다(10/25): board-v2 목록 L1·L2·L5·L7, 상세 A·B·C·E. 모르는 모양은 처음 보는 템플릿으로 읽는다.

parse_list(html, list_url) → [{no, url, title, pinned, label, list_date}]
parse_detail(html, url) → {no, title, posted, dept, label, body, images, files, links, url, template_unknown, inline_images}
"""

import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, quote, urldefrag, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup, CData, NavigableString, Tag

from konnect.pipeline.common import KST

BLOCK = {"p", "div", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd", "table",
         "caption", "tr", "section", "article", "blockquote", "pre", "center", "figure", "figcaption", "address"}
NO = re.compile(r"[1-9][0-9]{0,8}")  # 글번호(폴더 이름이 되므로 0-9만, 앞자리 0 없이)
SCHOOL = re.compile(r"([a-z0-9-]+\.)*kookmin\.ac\.kr")


# ── 공통 ──────────────────────────────────────────────────────────────

def clean(text):
    """폭 없는 글자·제어 글자를 빼고(가리기 정규식을 비껴가고 DB가 NUL을 받지 않는다) 공백을 하나로 접는다."""
    return " ".join("".join(c for c in text if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf")).split())


def text_of(tag, css):
    found = tag.select_one(css) if tag is not None else None
    return (clean(found.get_text()) or None) if found else None


def lines(tag):
    """태그 안 글자를 줄로. 블록 태그에서 줄을 나누고 표 칸은 공백으로 잇는다. pre 안 줄바꿈은 지킨다."""
    parts, stack = [], [(iter(tag.contents), "", False)]
    while stack:
        children, end, pre = stack[-1]
        child = next(children, None)
        if child is None:
            stack.pop()
            parts.append(end)
        elif isinstance(child, Tag):
            block = child.name in BLOCK
            parts.append("\0" if block else "")
            stack.append((iter(child.contents), "\0" if block else " " if child.name in ("td", "th") else "",
                          pre or child.name == "pre"))
        elif type(child) in (NavigableString, CData):
            parts.append(child.replace("\n", "\0") if pre else child)
    return "\n".join(x for x in map(clean, "".join(parts).split("\0")) if x)


def web_url(href, base):
    """본문 링크·이미지의 절대 주소. http(s)가 아니거나 호스트가 이상하거나 계정 자리(담당자 메일을 잘못 쓴 것)가 있으면 None."""
    try:
        written, parts = urlsplit(href.strip()), urlsplit(urljoin(base, href.strip()))
    except ValueError:
        return None
    if written.scheme in ("http", "https") and not written.netloc and "@" in written.path:
        return None
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host or parts.username is not None or "%" in parts.netloc \
            or unicodedata.normalize("NFKC", host) != host or not all(c.isalnum() or c in "-.:" for c in host):
        return None
    return "".join(quote(c) if c.isspace() or c in "\"'<>\\`" or unicodedata.category(c) in ("Cc", "Cf") else c
                   for c in parts.geturl())


def _urls(body, css, attr, url):
    found = {}
    for tag in body.select(css):
        if (u := web_url(tag[attr], url)) and urldefrag(u).url != url:
            found[u] = None
    return list(found)


def _detail(no, url, title, posted, body, dept=None, label=None, files=()):
    inline = sum(img["src"].strip().lower().startswith("data:") for img in body.select("img[src]"))
    return {"no": no, "title": title, "posted": posted, "dept": dept, "label": label,
            "images": _urls(body, "img[src]", "src", url), "body": lines(body), "files": list(files),
            "links": _urls(body, "a[href]", "href", url), "url": url, "template_unknown": False,
            **({"inline_images": inline} if inline else {})}


def _unknown(soup, no, url, bodies, heads, title=None):
    """처음 보는 템플릿: 본문 칸(없으면 <body>)에서 아는 머리 칸(작성자 실명)을 비우고 읽는다. 게시일·부서·분류는 모름."""
    body, drop = soup.select_one(bodies), heads
    if body is None:
        body, drop = soup.body or soup, f"head, header, nav, footer, {heads}"
    for tag in reversed(body.select(drop)):
        tag.clear()
        tag.attrs.clear()
    return _detail(no, url, title, None, body) | {"template_unknown": True}


def _ymd(text, pattern=r"([0-9]{4})[-.]([0-9]{2})[-.]([0-9]{2})"):
    m = re.search(pattern, text or "")
    try:
        return date(int(m[1]) + (2000 if len(m[1]) == 2 else 0), int(m[2]), int(m[3])) if m else None
    except ValueError:
        return None


# ── 본교(syworks) ─────────────────────────────────────────────────────

SY_VIEW = re.compile(r"/user/kmuNews/notice/[0-9]+/([0-9]+)/view\.do")
SY_BODY = "div.view_cont div.view_inner"


def _sy_url(url):
    parts = urlsplit(url)
    m = SY_VIEW.fullmatch(parts.path)
    if parts.scheme != "https" or parts.netloc != "www.kookmin.ac.kr" or not m:
        raise ValueError(f"본교 글 주소가 아니다: {url!r}")
    return m[1], f"https://www.kookmin.ac.kr{parts.path}"


def sy_list(html, list_url):
    rows = BeautifulSoup(html, "html.parser").select("div.board_list > ul > li")
    if not rows:
        raise ValueError(f"본교 목록에서 글 행을 찾지 못했다: {list_url}")
    out = []
    for li in rows:
        no, url = _sy_url(urljoin(list_url, li.select_one("a[href]")["href"]))
        out.append({"no": no, "url": url, "title": text_of(li, "p.title"), "pinned": "notice" in li.get("class", []),
                    "label": text_of(li, "span.ctg_name"),
                    "list_date": _ymd(text_of(li, "div.board_etc > span"), r"(\d{4})\.(\d{2})\.(\d{2})")})
    return out


def sy_detail(html, url):
    no, url = _sy_url(url)
    soup = BeautifulSoup(html, "html.parser")
    head, body = soup.select_one("div.view_top"), soup.select_one(SY_BODY)
    title = text_of(head, "p.view_tit")
    if title is None or body is None:
        return _unknown(soup, no, url, SY_BODY, "div.board_etc", title)
    posted = dept = None
    for span in head.select("div.board_etc > span"):  # 작성일·담당부서만 읽는다(담당자 이름 칸은 읽지 않는다)
        t = clean(span.get_text())
        if t.startswith("작성일"):
            posted = _ymd(t, r"(\d{4})\.(\d{2})\.(\d{2})")
        elif t.startswith("담당부서"):
            dept = t.removeprefix("담당부서").strip() or None
    # 담당자 칸의 ☎ 전화만 연락처로 넘긴다(이름은 읽지 않는다. 10/26 사용자: 본교 글은 연락처가 머리에만 있다)
    phones = [clean(em.get_text()) for em in head.select("div.board_etc > span em") if "☎" in em.get_text()]
    return {**_detail(no, url, title, posted, body, dept, text_of(head, "span.ctg_name")), "head_contacts": phones}


# ── board-v2 ─────────────────────────────────────────────────────────

BV_BODIES = "#view-detail-data, .board-content-inner"
BV_HEADS = (".view-info, .view-title > span, .view-head, .board-info, .file-area, .board-file, "
            "table.article-info-type > :is(thead, tbody) > tr:has(> th), table.article-info-type > tr:has(> th), "
            'tr:has(> th:-soup-contains-own("작성자"))')
B_ROWS = ":is(:scope > thead > tr, :scope > tbody > tr, :scope > tr)"
# 목록 모양: (글 행, 링크, 제목, 날짜, 고정 표시(참·거짓 또는 선택자)). 고정 상자를 먼저, 본문 목록을 마지막에 둔다.
BV_LAYOUTS = [
    [("div.list-tbody > ul > li:has(> ul.after-type)", "li.subject a[href]", "li.subject a[href]", "li.date", "li.list-fixed")],  # L7
    [("div.list-tbody > ul:has(> li.subject)", "li.subject a[href]", "li.subject a[href]", "li.date", "li.notice")],  # L1
    [(".aside-list-type01 li.aside-list", "a[href]", "strong", "span", True),  # L5
     (".list-type01.list-l > ul > li", "a[href]", "strong.list01-tit", "span.list01-date", False)],
    [("table tbody tr:has(> :is(td.subject, td.title))", ":is(td.subject, td.title) a[href]",  # L2
      ":is(td.subject, td.title) a[href]", ":scope > td:nth-of-type(4)", "tr.notice, td.notice-line")],
]
XML_BAD = bytes.maketrans(bytes([*range(9), 11, 12, *range(14, 32)]), b" " * 29)  # XML이 받지 않는 제어 글자


def _bv_url(page_url, href):
    base = urljoin(page_url, ".")
    url = urlunsplit(urlsplit(urljoin(page_url, href.strip()))._replace(query="", fragment=""))
    no = url.removeprefix(base)
    if not base.startswith("https://") or not url.startswith(base) or not NO.fullmatch(no):
        raise ValueError(f"board-v2 글 주소가 아니다: {href!r}")
    return no, url


def parse_rss(xml, rss_url):
    """board-v2 RSS의 [{no, url, title, posted(한국 시간)}]."""
    try:
        items = ET.fromstring(xml.translate(XML_BAD)).findall("channel/item")
    except (ET.ParseError, LookupError) as e:
        raise ValueError(f"board-v2 RSS를 읽지 못했다: {rss_url}") from e
    out = []
    for item in items:
        no, url = _bv_url(rss_url, item.findtext("link") or "")
        posted = parsedate_to_datetime(item.findtext("pubDate"))
        out.append({"no": no, "url": url, "title": clean(item.findtext("title") or "") or None,
                    "posted": posted.astimezone(KST)})
    return out


def bv_list(html, list_url):
    soup = BeautifulSoup(html, "html.parser")
    layout = next((lay for lay in BV_LAYOUTS if soup.select_one(lay[-1][0]) is not None), None)
    if layout is None:
        raise ValueError(f"board-v2 목록에서 글 행을 찾지 못했다: {list_url}")
    out = {}
    for rows, link, title, day, pinned in layout:
        for row in soup.select(rows):
            no, url = _bv_url(list_url, row.select_one(link)["href"])
            label = None
            if (b := row.select_one(f"{title} b")) and (m := re.fullmatch(r"\[(.+)\]", clean(b.get_text()))):
                label = m[1].strip()
                b.extract()
            out.setdefault(no, {"no": no, "url": url, "title": text_of(row, title),
                                "pinned": pinned if isinstance(pinned, bool) else bool(
                                    row.css.match(pinned) or row.select_one(pinned)),
                                "label": label, "list_date": _ymd(text_of(row, day), r"([0-9]{2,4})[-.]([0-9]{2})[-.]([0-9]{2})")})
    return list(out.values())


def _first(soup, css):
    """본문 칸 밖의 첫 머리(본문에 붙여 넣은 다른 글의 머리가 게시일을 덮지 않게 앞 5개 후보만 본다)."""
    return next((t for t in soup.select(css, limit=5) if not any(p.css.match(BV_BODIES) for p in t.parents)), None)


def _bv_head(soup):
    """(제목, 게시일 글자, 첨부 칸들, 본문 칸). B형 페이지에는 A형 사본이 있어 B를 먼저 본다."""
    if (h := _first(soup, "table.article-info-type")) is not None:  # B
        th = next((th for th in h.select(f"{B_ROWS} > th") if clean(th.get_text()) == "작성일"), None)
        td = th.find_next_sibling() if th else None
        return (text_of(h, f"{B_ROWS} > td.view-title"), clean(td.get_text()) if td is not None else None,
                h.select(f"{B_ROWS} > :is(td.attach-file, td.file-list)"), h.select_one("#view-detail-data"))
    if (h := _first(soup, ".view-thead")) is not None:  # A
        posted = next((text_of(li, ":scope > span") for li in h.select(":scope > ul.view-info > li")
                       if text_of(li, ":scope > strong") == "작성일"), None)
        body = h.find_next(id="view-detail-data")
        box = body.find_next_sibling(class_="file-area") if body else None
        return text_of(h, ":scope > p"), posted, [box] if box else [], body
    if (h := _first(soup, ".view-header")) is not None:  # C
        spans = h.select(".view-info > span")  # 작성자, 게시일, 조회수
        return (text_of(h, ".view-title > strong"), clean(spans[1].get_text()) if len(spans) > 1 else None, [],
                h.find_next(id="view-detail-data"))
    if (h := _first(soup, "strong.board-tit")) is not None:  # E
        info = h.find_next_sibling(class_="board-info")
        cells = info.select(":scope > ul > li") if info else []
        posted = next((text_of(li, ":scope > p.board-info-txt") for li in cells
                       if text_of(li, ":scope > p.board-info-name") == "작성일"), None)
        return (clean(h.get_text()) or None, posted, info.select(":scope > .board-file") if info else [],
                h.find_next(class_="board-content-inner"))
    return None, None, [], None


def bv_detail(html, url):
    """작성자·분류 칸은 실명과 가를 수 없어 읽지 않는다(dept·label은 None, 라벨은 목록에서 채운다)."""
    no, url = _bv_url(url, url)
    soup = BeautifulSoup(html, "html.parser")
    title, posted, boxes, body = _bv_head(soup)
    if title is None or body is None:
        return _unknown(soup, no, url, BV_BODIES, BV_HEADS, title)
    files = {}  # wfile 첨부 주소(받지 않지만 '첨부만' 판정에 쓴다) → 이름
    for a in (a for box in boxes for a in box.find_all("a", href=True)):
        parts = urlsplit(web_url(a["href"], url) or "")
        ids = parse_qs(parts.query).get("id", [])
        if parts.netloc == "wfile.kookmin.ac.kr" and len(ids) == 1 and re.fullmatch(r"[0-9a-f]{32}", ids[0]):
            name = re.sub(r"\s*\([0-9.,]+\s*[KMG]?B\)$", "", clean(a.get_text()))
            files.setdefault(f"https://wfile.kookmin.ac.kr{parts.path}?id={ids[0]}", name)
    files = [{"name": n, "url": u} for u, n in files.items()]
    return _detail(no, url, title, _ymd(posted, r"([0-9]{2,4})[-.]([0-9]{2})[-.]([0-9]{2})"), body, files=files)


# ── cms(kmucms) ──────────────────────────────────────────────────────

CMS_BODY = "div.b-content-box"


def _cms_url(url, base):
    parts, home = urlsplit(url), urlsplit(base)
    q = parse_qs(parts.query, keep_blank_values=True)
    nos = q.get("articleNo", [])
    if parts.scheme != "https" or not SCHOOL.fullmatch(parts.netloc.lower()) or (parts.netloc, parts.path) != (
            home.netloc, home.path) or q.get("mode") != ["view"] or len(nos) != 1 or not NO.fullmatch(nos[0]):
        raise ValueError(f"cms 글 주소가 아니다: {url!r}")
    return nos[0], f"https://{parts.netloc}{parts.path}?mode=view&articleNo={nos[0]}", "pid" in q


def cms_list(html, list_url):
    """링크에 pid가 있는 미러 글(본교 글을 옮겨 보인 것)은 본교 게시판에서 받으므로 뺀다."""
    rows = BeautifulSoup(html, "html.parser").select("table.board-table > tbody > tr")
    if not rows:
        raise ValueError(f"cms 목록에서 글 행을 찾지 못했다: {list_url}")
    out = []
    for tr in rows:
        a = tr.select_one(".b-title-box a[href]")
        no, url, mirror = _cms_url(urljoin(list_url, a["href"].strip()), list_url)
        if mirror:
            continue
        cells = [clean(td.get_text()) for td in tr.find_all("td", recursive=False)]
        out.append({"no": no, "url": url, "title": clean(a.get_text()) or None, "pinned": "b-top-box" in tr.get("class", []),
                    "label": text_of(tr, "span.b-cate"),
                    "list_date": next((_ymd(c) for c in cells if re.fullmatch(r"\d{4}-\d{2}-\d{2}", c)), None)})
    return out


def cms_detail(html, url):
    no, url, _ = _cms_url(url, url)
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one(CMS_BODY)
    box = body.find_previous(class_="b-title-box") if body else None
    title = text_of(box, "span.b-title")
    if title is None:
        return _unknown(soup, no, url, CMS_BODY, ".b-title-box, .b-etc-box")
    etc, file_box = body.find_previous(class_="b-etc-box"), body.find_previous(class_="b-file-box")
    label = text_of(box, "span.b-cate")
    files, page = [], urlsplit(url)
    for a in file_box.select(".b-popup-file-box ul li a[href]") if file_box else []:  # 같은 게시판의 내려받기 주소만
        q = parse_qs(urlsplit(urljoin(url, a["href"].strip())).query)
        art, att = q.get("articleNo", []), q.get("attachNo", [])
        if q.get("mode") == ["download"] and len(art) == len(att) == 1 and NO.fullmatch(art[0]) and NO.fullmatch(att[0]):
            href = f"https://{page.netloc}{page.path}?mode=download&articleNo={art[0]}&attachNo={att[0]}"
            if all(f["url"] != href for f in files):
                files.append({"name": clean(a.get_text()), "url": href})
    return _detail(no, url, title, _ymd(text_of(etc, "li.b-date-box")), body, None,
                   label.strip("[] ") or None if label else None, files)


# ── linc/rise ────────────────────────────────────────────────────────

LR_BODY = ".board_view > .content_wrap"


def _lr_url(url, base):
    parts, home = urlsplit(url), urlsplit(base)
    q = parse_qs(parts.query)
    gcs, ids = q.get("gc", []), q.get("bwrite_id", [])
    if parts.scheme != "https" or not SCHOOL.fullmatch(parts.netloc.lower()) or (parts.netloc, parts.path) != (
            home.netloc, home.path) or len(gcs) != 1 or parse_qs(home.query).get("gc") != gcs \
            or q.get("do") != ["view"] or len(ids) != 1 or not re.fullmatch(r"[1-9][0-9]{0,8}|[0-9A-Za-z]{12}", ids[0]):
        raise ValueError(f"linc/rise 글 주소가 아니다: {url!r}")
    return ids[0], f"https://{parts.netloc}{parts.path}?gc={gcs[0]}&do=view&bwrite_id={ids[0]}"


def lr_list(html, list_url):
    rows = BeautifulSoup(html, "html.parser").select("ul.content_wrap > li, table.board_list > tbody > tr")
    if not rows:
        raise ValueError(f"linc/rise 목록에서 글 행을 찾지 못했다: {list_url}")
    out = []
    for row in rows:
        no, url = _lr_url(urljoin(list_url, row.select_one("a[href]")["href"].strip()), list_url)
        title = row.select_one("p.tit0, td.article_title")
        for icon in title.select(".icon_notice"):
            icon.decompose()
        text = clean(title.get_text())
        title.decompose()  # 날짜 모양 제목을 목록 날짜로 읽지 않게
        out.append({"no": no, "url": url, "title": text or None, "pinned": row.select_one(".icon_notice") is not None,
                    "label": None, "list_date": next((_ymd(c) for c in map(clean, row.stripped_strings)
                                                      if re.fullmatch(r"\d{4}-\d{2}-\d{2}", c)), None)})
    return out


def lr_detail(html, url):
    no, url = _lr_url(url, url)
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one(LR_BODY)
    head = body.find_previous_sibling(class_="tit_wrap") if body else None
    title = text_of(head, ".tit")
    if title is None:
        return _unknown(soup, no, url, LR_BODY, ".tit_wrap")
    posted = next((_ymd(s) for s in (clean(x.get_text()) for x in head.select(".name > span"))
                   if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s)), None)
    return _detail(no, url, title, posted, body)


LIST = {"syworks": sy_list, "boardv2": bv_list, "kmucms": cms_list, "lincrise": lr_list}
DETAIL = {"syworks": sy_detail, "boardv2": bv_detail, "kmucms": cms_detail, "lincrise": lr_detail}
