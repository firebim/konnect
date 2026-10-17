"""board-v2의 RSS와 목록 L1~L7형을 읽는다(collect 명세 4-1절).

RSS에는 고정 여부와 분류 라벨이 없어 목록 1쪽에서 읽는다(ETL-034). 칸 위치는 docs/recon/detail-structure.md 2-2절을
따른다. 작성자 칸(목록 li.name, L2 글쓴이 td, RSS <author>)은 실명이 들어 있어 읽지 않는다(6-2절).
"""

import re
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from typing import NamedTuple
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from konnect.crawler.engines.common import clean, text_of
from konnect.crawler.fetch import KST

# 글번호는 폴더 이름이 되므로 0-9만 받는다. 앞자리 0도 받지 않는다(같은 글이 폴더 둘이 된다).
# 실제 번호는 4자리다. 길이를 막아 두지 않으면 긴 번호가 경로 길이 제한이나 DB 정수 칸을 넘는다.
POST_NO = re.compile(r"[1-9][0-9]{0,8}")
LABEL = re.compile(r"\[(.+)\]")  # 목록 제목 앞의 <b>[취업]</b>
# XML 1.0이 받지 않는 제어 글자(탭·줄바꿈 빼고). 한글 문서에서 붙여 넣은 글에 섞이면 RSS 전체를 못 읽는다.
# 지우지 않고 공백으로 바꾼다. 지우면 '1<제어 글자>2'가 다른 글번호 12가 된다.
XML_BAD_BYTES = bytes([*range(0x00, 0x09), 0x0B, 0x0C, *range(0x0E, 0x20)])
XML_BAD_TO_SPACE = bytes.maketrans(XML_BAD_BYTES, b" " * len(XML_BAD_BYTES))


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
