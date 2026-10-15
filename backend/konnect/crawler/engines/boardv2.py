"""board-v2의 RSS와 목록 L1형을 읽는다(collect 명세 4-1절).

RSS에는 고정 여부와 분류 라벨이 없어 목록 1쪽에서 읽는다(ETL-034). 칸 위치는 docs/recon/detail-structure.md 2-2절을
따른다. 작성자 칸(목록 li.name, RSS <author>)은 실명이 들어 있어 읽지 않는다(6-2절).
"""

import re
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from konnect.crawler.engines.common import clean, text_of
from konnect.crawler.fetch import KST

# 글번호는 폴더 이름이 되므로 0-9만 받는다. 앞자리 0도 받지 않는다(같은 글이 폴더 둘이 된다).
POST_NO = re.compile(r"[1-9][0-9]*")
LABEL = re.compile(r"\[(.+)\]")  # 목록 제목 앞의 <b>[취업]</b>


def parse_rss(xml, rss_url):
    """RSS에서 글마다 {no, url, title, posted}를 돌려준다. posted는 pubDate를 한국 시간으로 바꾼 datetime이다.

    제목은 RSS에서도 잘려 '...'로 끝나기도 한다. lastBuildDate는 9시간 어긋나서 쓰지 않는다(ETL-035).
    글이 없거나, 글 주소나 pubDate를 못 읽는 글이 있으면 ValueError.
    """
    try:
        # expat 2.4.1부터 엔티티 폭탄을 막고, ElementTree는 외부 엔티티를 불러오지 않는다.
        items = ET.fromstring(xml).findall("channel/item")
    except ET.ParseError as e:  # SyntaxError의 하위라서 ValueError로 바꾼다.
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
    """목록 L1형 한 쪽에서 글마다 {no, url, title, pinned, label, list_date}를 돌려준다.

    제목은 목록에서 잘려 '…'로 끝나기도 한다. 분류 라벨은 제목 앞 '[취업]'의 괄호 안이고, 없으면 None이다.
    날짜 칸이 없거나(교양대는 주석 처리) 비었으면 list_date가 None이다.
    글 행이 없거나, 글 주소가 아닌 행이나 날짜를 못 읽는 행이 있으면 ValueError. 건너뛰면 그 글이 조용히 빠지고,
    날짜를 None으로 두면 RSS 밖 옛 글(경영대 목록 18쪽, 4-4절)의 게시일을 모르게 된다.
    """
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select("div.list-tbody > ul")
    if not rows:
        raise ValueError(f"board-v2 목록에서 글 행(div.list-tbody > ul)을 찾지 못했다: {list_url}")
    posts = []
    for ul in rows:
        a = ul.select_one("li.subject a[href]")
        if a is None:
            raise ValueError(f"board-v2 목록에 링크 없는 행이 있다: {list_url}")
        no, url = _post_url(list_url, a["href"])
        label = None
        b = a.find("b")
        if b is not None and (m := LABEL.fullmatch(clean(b.get_text()))):
            label = m[1].strip() or None
            b.extract()  # 제목에서 뺀다. RSS 제목에도 라벨이 없다.
        posts.append({
            "no": no,
            "url": url,
            "title": clean(a.get_text()) or None,
            # 번호 칸이 고정 행은 li.notice("NOTICE"), 일반 행은 li.number다.
            "pinned": ul.select_one("li.notice") is not None,
            "label": label,
            "list_date": _date(text_of(ul, "li.date"), list_url),
        })
    return posts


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
    raise ValueError(f"board-v2 RSS pubDate를 읽지 못했다: {text!r} ({rss_url})")


def _date(text, list_url):
    """목록 날짜 '2026-10-06'을 읽는다. 칸이 없거나 비었으면(text가 None) None, 다른 모양이거나 없는 날짜면 ValueError."""
    if text is None:
        return None
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:  # 2026-02-30 같은 날짜
            pass
    raise ValueError(f"board-v2 목록 날짜를 읽지 못했다: {text!r} ({list_url})")
