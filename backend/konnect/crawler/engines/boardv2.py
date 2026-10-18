"""board-v2의 RSS, 목록 L1~L7형, 상세 A~G형을 읽는다(collect 명세 4-1, 6-1절).

RSS에는 고정 여부와 분류 라벨이 없어 목록 1쪽에서 읽는다(ETL-034). 칸 위치는 docs/recon/detail-structure.md 2-2절을
따른다. 작성자 칸(목록 li.name, L2 글쓴이 td, 상세 머리, RSS <author>)은 실명이 들어 있어 읽지 않는다(6-2절).
"""

import re
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from typing import NamedTuple
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from konnect.crawler.engines.common import (
    _images, _lines, clean, inline_images, links, text_of, unknown_template, web_url,
)
from konnect.crawler.fetch import KST

# 글번호는 폴더 이름이 되므로 0-9만 받는다. 앞자리 0도 받지 않는다(같은 글이 폴더 둘이 된다).
# 실제 번호는 4자리다. 길이를 막아 두지 않으면 긴 번호가 경로 길이 제한이나 DB 정수 칸을 넘는다.
POST_NO = re.compile(r"[1-9][0-9]{0,8}")
LABEL = re.compile(r"\[(.+)\]")  # 목록 제목 앞의 <b>[취업]</b>
# XML 1.0이 받지 않는 제어 글자(탭·줄바꿈 빼고). 한글 문서에서 붙여 넣은 글에 섞이면 RSS 전체를 못 읽는다.
# 지우지 않고 공백으로 바꾼다. 지우면 '1<제어 글자>2'가 다른 글번호 12가 된다.
XML_BAD_BYTES = bytes([*range(0x00, 0x09), 0x0B, 0x0C, *range(0x0E, 0x20)])
XML_BAD_TO_SPACE = bytes.maketrans(XML_BAD_BYTES, b" " * len(XML_BAD_BYTES))
# 상세 본문 칸(A~D #view-detail-data, E .board-content-inner, F .board-contents, G .view-content, 2-2절). 이 안에 붙여 넣은
# 다른 글의 머리는 진짜 머리로 보지 않는다. 게시일을 덮어쓰면 글이 옛 글로 보인다. G는 '.view-body .view-content'지만 조상을
# 두 겹 거슬러 보지 않으려고 '.view-content'만 본다(10/18 원본 A~C형 머리 655건, D~F형 81건의 머리 81개 중 이 칸들 안에
# 있는 것은 0건).
BODIES = "#view-detail-data, .board-content-inner, .board-contents, .view-content"
# 처음 보는 템플릿의 본문에서 뺄 머리 칸(2-2절). 작성자 칸에 실명이 있다: A형 ul.view-info, C형 .view-info와 라벨 칸
# .view-title > span(이름과 가를 수 없다), D·G형 .view-head, E형 .board-info, B형 머리 표의 칸 이름(th)이 있는 행('구분'·첨부 포함), 다른 표의 '작성자' 행(칸 이름이 th 안 한 겹에 있으면
# 바로 뒤 값 칸). 첨부 칸(A .file-area, D .file-area-all, E .board-file, F .board-file-area, G .view-file)도 뺀다. 칸 이름은
# th 자신이나 그 안 한 겹의 글자만 보고(-own) B형 행은 자식 결합자로 고른다. th 안 글자 전체를 보거나 조상을 거슬러 보면
# 닫히지 않은 칸이 수천 겹인 글에서 시간이 제곱으로 는다. soupsieve는 :has() 안에 결합자 둘(> th > …)을 받지 않아 th 안 한 겹은 값 칸(+ td)으로 고른다.
HEADS = (
    ".view-info, .view-title > span, .view-head, .board-info, .file-area, .file-area-all, .board-file, .board-file-area, "
    ".view-file, "
    "table.article-info-type > :is(thead, tbody) > tr:has(> th), table.article-info-type > tr:has(> th), "
    'tr:has(> th:-soup-contains-own("작성자")), th:has(> :-soup-contains-own("작성자")) + td'
)
# 상세 B형 머리 표의 행(경상대·cieek은 thead 안). 머리 표가 본문을 감싸므로 본문 안 표의 행은 보지 않는다.
B_ROWS = ":is(:scope > thead > tr, :scope > tbody > tr, :scope > tr)"
FILE_SIZE = re.compile(r"\s*\([0-9.,]+\s*[KMG]?B\)$")  # 첨부 링크 글자 끝의 '(262.5 KB)'
FILE_ID = re.compile(r"[0-9a-f]{32}")  # wfile 첨부 주소의 id


class Box(NamedTuple):
    """목록 한 상자의 칸 위치(docs/recon/detail-structure.md 2-2절). rows는 페이지에서, 나머지는 행 안에서 찾는다."""

    rows: str  # 글 행
    link: str | None  # None이면 행이 곧 링크다.
    title: str  # 링크가 곧 제목이면 link와 같은 선택자를 써서 같은 <a>를 읽는다.
    date: str
    pinned: bool | str  # 참·거짓이면 상자의 글 전부가 그렇고, 선택자면 행 자신이나 행 안에서 찾는다.
    date_optional: bool = False  # 날짜 칸이 없거나 비어도 되는지. 교양대(L1)는 날짜 칸이 주석 처리돼 있다.


# 목록 모양별 상자. L5·L6은 고정글을 본문 목록 밖 상자에 따로 두므로 고정 상자를 먼저, 본문 목록을 마지막에 둔다.
LAYOUTS = [
    # L7(생활관). L1과 같은 div.list-tbody 안이지만 행마다 ul이 아니라 ul 하나 안의 li가 행이다.
    # L1은 li.subject가 있는 ul만 글 행으로 보므로 이 ul 전체를 글 한 개로 읽지 않는다. 순서와 선택자가 이중으로 막는다.
    [Box("div.list-tbody > ul > li:has(> ul.after-type)", "li.subject a[href]", "li.subject a[href]", "li.date", "li.list-fixed")],
    [  # L1
        Box(
            "div.list-tbody > ul:has(> li.subject)",  # 글 행이 아닌 ul(L7처럼 행을 감싼 ul)을 글로 읽지 않는다.
            "li.subject a[href]",
            "li.subject a[href]",
            "li.date",
            "li.notice",
            date_optional=True,
        )
    ],
    [Box("ul.board-list-type1 > li", "a[href]", "strong.subject", "ul.ect > li", "li.notice")],  # L3
    [Box("ul.board-list-type01 > li", "a[href]", "p.borad-list-tit", "p.board-list-date", "li.notice")],  # L4
    [  # L5
        Box(".aside-list-type01 li.aside-list", "a[href]", "strong", "span", True),
        Box(".list-type01.list-l > ul > li", "a[href]", "strong.list01-tit", "span.list01-date", False),
    ],
    [  # L6
        Box("aside .slider-notice .swiper-slide > a[href]", None, "p", "span.date", True),  # 다른 <aside> 슬라이드는 고정글이 아니다.
        Box("ul.article-list > li", "a[href]", "strong.title", "div.info > span:nth-of-type(2)", False),
    ],
    [  # L2. 제목 칸 클래스는 cst가 subject, startup이 title이다. 날짜는 둘 다 넷째 칸(작성일)이고, 칸이 밀리거나 모자라면 날짜 오류가 난다.
        Box(
            # 제목 칸이 바로 아래 있는 행만 본다. 달력 같은 다른 표, '게시물이 없습니다' 행,
            # 목록 표를 감싼 바깥 표의 행은 글 행이 아니다.
            "table tbody tr:has(> :is(td.subject, td.title))",
            ":is(td.subject, td.title) a[href]",
            ":is(td.subject, td.title) a[href]",
            ":scope > td:nth-of-type(4)",  # 제목 칸 안에 표가 있어도 행 자신의 칸만 본다.
            "tr.notice, td.notice-line",
        )
    ],
]


def parse_rss(xml, rss_url):
    """RSS(받은 그대로의 bytes)에서 글마다 {no, url, title, posted}를 돌려준다.

    posted는 pubDate를 한국 시간으로 바꾼 datetime이다. 제목은 RSS에서도 잘려 '...'로 끝나기도 한다.
    lastBuildDate는 9시간 어긋나서 쓰지 않는다(ETL-035). 글이 없거나, 글 주소나 pubDate를 못 읽는 글이 있으면 ValueError.
    """
    if not isinstance(xml, bytes):  # 글자로 풀면 XML 선언의 인코딩을 못 따른다.
        raise TypeError("RSS는 받은 그대로의 bytes(응답의 content)로 넘긴다")
    try:
        # expat 2.4.1부터 엔티티 폭탄을 막고, ElementTree는 외부 엔티티를 불러오지 않는다.
        # UTF-8에서 제어 글자 바이트는 다른 글자 안에 나오지 않아 바이트로 바꿔도 된다.
        items = ET.fromstring(xml.translate(XML_BAD_TO_SPACE)).findall("channel/item")
    except (ET.ParseError, LookupError) as e:  # SyntaxError의 하위, 모르는 인코딩 이름이라서 ValueError로 바꾼다.
        raise ValueError(f"board-v2 RSS를 XML로 읽지 못했다: {rss_url}") from e
    if not items:
        raise ValueError(f"board-v2 RSS에 글이 없다: {rss_url}")
    posts = []
    for item in items:
        no, url = _post_url(rss_url, item.findtext("link") or "")
        posts.append({
            "no": no,
            "url": url,
            "title": clean(item.findtext("title") or "") or None,
            "posted": _posted(item.findtext("pubDate"), rss_url),
        })
    return posts


def parse_list(html, list_url):
    """목록(L1~L7형) 한 쪽에서 글마다 {no, url, title, pinned, label, list_date}를 돌려준다.

    제목은 목록에서 잘려 '…'로 끝나기도 한다. 분류 라벨은 제목 앞 '<b>[취업]</b>'의 괄호 안이고, 없으면 None이다.
    날짜 칸이 없거나 비었으면 L1(교양대는 날짜 칸이 주석 처리)에서는 list_date가 None이고, 다른 모양에서는 ValueError다.
    같은 글번호가 두 번 나오면(L5·L6의 고정 상자와 본문 목록 등) 앞의 것 하나만 돌려준다.
    글 행이 없거나, 글 주소가 아닌 행이나 날짜를 못 읽는 행이 있으면 ValueError. 건너뛰면 그 글이 조용히 빠지고,
    날짜를 None으로 두면 RSS 밖 옛 글(경영대 목록 18쪽, 4-4절)의 게시일을 모르게 된다.
    """
    # 글 주소는 목록 주소의 폴더 바로 밑이다. '/'로 끝나지 않으면 한 단계 위 폴더의 숫자 주소까지 글로 받는다.
    if not urlsplit(list_url).path.endswith("/"):
        raise ValueError(f"board-v2 목록 주소는 '/'로 끝나야 한다: {list_url}")
    soup = BeautifulSoup(html, "html.parser")
    for layout in LAYOUTS:
        # 본문 목록(마지막 상자)으로 모양을 알아본다. 고정 상자만 보고 넘어가면 본문 칸이 바뀐 것을 놓친다.
        if soup.select_one(layout[-1].rows) is not None:
            break
    else:
        raise ValueError(f"board-v2 목록에서 글 행을 찾지 못했다: {list_url}")
    posts = {}
    for box in layout:
        for row in soup.select(box.rows):
            a = row if box.link is None else row.select_one(box.link)
            if a is None:
                raise ValueError(f"board-v2 목록에 링크 없는 행이 있다: {list_url}")
            no, url = _post_url(list_url, a["href"])
            label = None
            b = row.select_one(f"{box.title} b")
            if b is not None and (m := LABEL.fullmatch(clean(b.get_text()))):
                label = m[1].strip() or None
                b.extract()  # 제목에서 뺀다. RSS 제목에도 라벨이 없다.
            date_text = text_of(row, box.date)
            if date_text is None and not box.date_optional:
                raise ValueError(f"board-v2 목록에 날짜 칸이 없는 행이 있다: {list_url}")
            posts.setdefault(no, {
                "no": no,
                "url": url,
                "title": text_of(row, box.title),
                "pinned": box.pinned if isinstance(box.pinned, bool) else (
                    row.css.match(box.pinned) or row.select_one(box.pinned) is not None
                ),
                "label": label,
                "list_date": _date(date_text, list_url),
            })
    return list(posts.values())


def parse_detail(html, url):
    """상세 A~G형 한 쪽에서 6-1절의 칸 {no, title, posted, dept, label, body, images, files, links, url}을 돌려준다.

    작성자 칸(A~E형, F·G형은 없다)에는 실명과 부서명이 섞여 있어(2-2절) 읽지 않고, dept는 cms처럼 늘 None이다(적재가
    게시판 이름으로 채운다, collect-process.md P9). 분류 라벨 칸(B형 '구분', C형 .view-title > span)도 값이 한글 2~4자라
    이름과 가를 수 없어 읽지 않고 label은 늘 None이다(10/18 원본에서 모양을 셈, fixture B형에서는 가명 처리로 이름이 됐다).
    분류 라벨은 가공이 목록 1쪽 → meta.json에서 채운다. 게시일을 못 찾으면 None(모름)이다. A~G형 머리나 제목·본문을 못
    찾으면 처음 보는 템플릿으로 보고 common.unknown_template의 칸(template_unknown: True)을 돌려준다. 글 주소가 아니면
    ValueError다.
    """
    no, url = _post_url(url, url)
    soup = BeautifulSoup(html, "html.parser")
    title, posted, files, body = _head(soup)
    if title is None or body is None:
        return unknown_template(soup, no, url, BODIES, HEADS, title)
    try:
        posted = _date(posted, url)
    except ValueError:  # 다른 모양이면 모름이다. 가공이 RSS·목록 날짜를 쓴다.
        posted = None
    return {
        "no": no,
        "title": title,
        "posted": posted,
        "dept": None,
        "label": None,
        "images": _images(body, url),
        "body": _lines(body),
        "files": _files(files, url),
        "links": links(body, url),
        "url": url,
        **inline_images(body),
    }


def _head(soup):
    """머리와 본문 칸에서 (제목, 게시일 글자, 첨부 칸 목록, 본문 칸)을 읽는다. 못 찾은 칸은 None(첨부 칸은 [])이다.

    B형을 A형보다 먼저 판별한다. B형(cs·경상대) 페이지에는 B형 표 앞에 A형 머리와 본문 칸의 사본이 있고, 사본 머리에는
    작성일이 없다(ETL-066). 본문 칸은 B형은 머리 표 안, 나머지는 머리 뒤의 첫 칸이다. 첨부 칸은 A·D형은 본문 칸 뒤의 형제,
    E형은 머리 .board-info 안, F·G형은 머리 뒤의 형제다(10/18 원본 A형 27건, D형 8건, E형 28건, F형 1건 모두. G형은 fixture).
    D·G형은 머리가 같은 .view-head라 그 안의 제목 칸으로 가린다(C형 머리 안의 li.view-head는 C형을 먼저 판별해 보지 않는다).
    """
    if (head := _first_head(soup, "table.article-info-type")) is not None:  # B
        boxes = head.select(f"{B_ROWS} > :is(td.attach-file, td.file-list)")
        title = text_of(head, f"{B_ROWS} > td.view-title")
        return title, _cell(head, "작성일"), boxes, head.select_one("#view-detail-data")
    if (head := _first_head(soup, ".view-thead")) is not None:  # A
        posted = _posted_in(head.select(":scope > ul.view-info > li"), ":scope > strong", ":scope > span")
        body = head.find_next(id="view-detail-data")
        boxes = [box] if body and (box := body.find_next_sibling(class_="file-area")) else []
        return text_of(head, ":scope > p"), posted, boxes, body
    if (head := _first_head(soup, ".view-header")) is not None:  # C
        spans = head.select(".view-info > span")  # 작성자, 게시일, 조회수 순서
        posted = clean(spans[1].get_text()) if len(spans) > 1 else None
        # 10/18 원본 C형 9건에 첨부 칸이 없어 위치를 모른다.
        return text_of(head, ".view-title > strong"), posted, [], head.find_next(id="view-detail-data")
    if (head := _first_head(soup, ".view-head")) is not None:
        if (title := text_of(head, "li.view-title")) is not None:  # D
            posted = _posted_in(head.select(":scope > ul > li > ul > li"), ":scope > strong", ":scope > span")
            body = head.find_next(id="view-detail-data")
            boxes = [box] if body and (box := body.find_next_sibling(class_="file-area-all")) else []
            return title, posted, boxes, body
        if (title := text_of(head, "strong.subject")) is not None:  # G. 게시일은 ul.ect의 첫 칸, 둘째 칸은 조회수다.
            boxes = [box] if (box := head.find_next_sibling(class_="view-file")) else []
            return title, text_of(head, "ul.ect > li"), boxes, head.find_next(class_="view-content")
    if (head := _first_head(soup, "strong.board-tit")) is not None:  # E. 머리 .board-info는 제목 뒤의 형제다.
        info = head.find_next_sibling(class_="board-info")
        cells = info.select(":scope > ul > li") if info else []
        posted = _posted_in(cells, ":scope > p.board-info-name", ":scope > p.board-info-txt")
        boxes = info.select(":scope > .board-file") if info else []  # 자손으로 고르면 겹친 칸의 링크를 칸마다 다시 훑는다.
        return clean(head.get_text()) or None, posted, boxes, head.find_next(class_="board-content-inner")
    if (head := _first_head(soup, ".board-tit.board-other")) is not None:  # F. 게시일은 ul.board-element의 첫 칸이다.
        dates = head.find_next_sibling("ul", class_="board-element")
        boxes = [box] if (box := head.find_next_sibling(class_="board-file-area")) else []
        posted = text_of(dates, ":scope > li") if dates else None
        return text_of(head, ":scope > p"), posted, boxes, head.find_next(class_="board-contents")
    return None, None, [], None


def _posted_in(items, name, value):
    """머리 칸들(items) 중 칸 이름(name)이 '작성일'인 칸의 값(value) 글자. 없으면 None.

    칸·칸 이름·값은 정해진 깊이의 자식(:scope >)으로 고른다. 자손으로 고르면 본문을 빠져나온 붙여 넣은 머리의 칸이 수천 겹인
    글에서 칸마다 자손을 훑어 시간이 제곱으로 는다.
    """
    return next((text_of(li, value) for li in items if text_of(li, name) == "작성일"), None)


def _first_head(soup, css):
    """css로 찾은 앞 5개 후보 중 본문 칸(BODIES) 밖에 있는 첫 태그. 없으면 None이다.

    진짜 머리는 진짜 본문 칸 앞(B형 말고 모두)이나 본문을 감싼 곳(B)에 있어, 그 본문에 붙여 넣은 머리보다 먼저 나온다. 다만 B형(cs·
    경상대)은 B형 표 앞의 A형 사본 본문에도 같은 글이 들어 있어, 본문에 붙여 넣은 B형 표가 사본 안에서 진짜 표보다 먼저 나온다.
    그래서 첫 후보 하나가 아니라 앞 5개를 본다(붙여 넣은 표 4개까지). 모든 후보마다 조상을 거슬러 보면 붙여 넣은 머리가 수천
    겹인 글에서 수 초가 걸린다. ponytail: 붙여 넣은 표가 5개 넘는 글이 나오면 A형 사본으로 읽혀 게시일을 모르므로 그때 늘린다.
    """
    return next((t for t in soup.select(css, limit=5) if not any(p.css.match(BODIES) for p in t.parents)), None)


def _cell(table, name):
    """B형 머리 표에서 칸 이름(th)이 name인 칸 바로 다음 td의 글자. 바로 다음이 td가 아니거나 비었으면 None."""
    th = next((th for th in table.select(f"{B_ROWS} > th") if clean(th.get_text()) == name), None)
    td = th.find_next_sibling() if th else None
    return (clean(td.get_text()) or None) if td is not None and td.name == "td" else None


def _files(boxes, url):
    """첨부 칸들의 첨부 목록 [{name, url}]. wfile 첨부 주소(files-v2, ?id=32자리 hex)만 남기고 주소를 다시 만든다(2-2절).

    조건 칸에 덧붙은 다른 값(메일 등)은 버린다. 글 자신('#')이나 다른 곳 주소는 첨부가 아니다. 링크 글자 끝의 크기는 떼고,
    같은 첨부는 한 번만 둔다. 첨부는 받지 않지만(robots.txt 금지, 4-3절) 정보 위치 "첨부만"(6-7절) 판정에 쓴다.
    """
    files = {}  # 주소 → 이름. 넣은 차례를 지킨다.
    for a in (a for box in boxes for a in box.find_all("a", href=True)):
        parts = urlsplit(web_url(a["href"], url) or "")
        ids = parse_qs(parts.query).get("id", [])
        wfile = parts.netloc == "wfile.kookmin.ac.kr" and parts.path.startswith("/files-v2/")
        if wfile and len(ids) == 1 and FILE_ID.fullmatch(ids[0]):
            href = f"https://wfile.kookmin.ac.kr{parts.path}?id={ids[0]}"
            files.setdefault(href, FILE_SIZE.sub("", clean(a.get_text())))
    return [{"name": name, "url": href} for href, name in files.items()]


def _post_url(page_url, href):
    """목록·RSS 주소와 글 링크에서 (글번호, 원문 주소)를 돌려준다. 게시판 주소 바로 밑 글번호가 아니면 ValueError.

    목록 링크는 './5725', RSS <link>는 '5725'다. 다른 주소를 돌려주면 수집 대상이 정하지 않은 곳으로 넓어진다.
    2쪽 이상의 링크에는 쪽 번호 같은 쿼리가 붙을 수 있어(1쪽만 확인함) 쿼리와 '#' 뒤는 떼고 본다.
    """
    base = urljoin(page_url, ".")  # 'https://biz.kookmin.ac.kr/community/notice/'
    url = urlunsplit(urlsplit(urljoin(page_url, href.strip()))._replace(query="", fragment=""))
    no = url.removeprefix(base)
    if not base.startswith("https://") or not url.startswith(base) or not POST_NO.fullmatch(no):
        raise ValueError(f"board-v2 글 주소가 아니다: {href!r} ({page_url})")
    return no, url


def _posted(text, rss_url):
    """'Mon, 15 May 2023 14:24:07 +0900'을 한국 시간 datetime으로 바꾼다. 못 읽거나 시간대가 없으면 ValueError."""
    try:
        posted = parsedate_to_datetime(text)
        if posted.tzinfo is not None:  # '-0000'이나 시간대 없는 값은 시간대를 모른다.
            return posted.astimezone(KST)
    except (ValueError, OverflowError):  # 9999년 끝 같은 값은 바꾸다 OverflowError가 난다.
        pass
    raise ValueError(f"board-v2 RSS pubDate를 읽지 못했다: {rss_url}")


def _date(text, list_url):
    """목록 날짜 '2026-10-06', '2026.10.06', '26.10.06'(L2)을 읽는다. 두 자리 연도는 2000년대로 본다.

    칸이 없거나 비었으면(text가 None) None, 다른 모양이거나 없는 날짜면 ValueError.
    """
    if text is None:
        return None
    if m := re.fullmatch(r"([0-9]{2}|[0-9]{4})([-.])([0-9]{2})\2([0-9]{2})", text):
        try:
            return date(int(m[1]) + (2000 if len(m[1]) == 2 else 0), int(m[3]), int(m[4]))
        except ValueError:  # 2026-02-30 같은 날짜
            pass
    # 칸 글자는 메시지에 넣지 않는다. 칸이 밀리면 담당자 실명이 실행 기록에 남는다(6-2절).
    raise ValueError(f"board-v2 목록 날짜를 읽지 못했다: {list_url}")
