"""본교(SYWORKS) 하위 게시판의 목록과 상세를 읽는다(collect 명세 4-1, 6-1절).

칸 위치는 docs/recon/detail-structure.md 2-1절을 따른다. 담당자 이름·전화 칸은 읽지 않는다(6-2절).
"""

import re
from datetime import date
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from konnect.crawler.engines.common import _images, _lines, clean, inline_images, links, text_of, unknown_template

HOST = "www.kookmin.ac.kr"
BODY = "div.view_cont div.view_inner"  # 본문 칸
# 글 주소: /user/kmuNews/notice/<게시판코드>/<글번호>/view.do. 글번호는 모든 하위 게시판이 같이 쓴다(ETL-030).
# 글번호는 폴더 이름이 되므로 \d(전각 숫자도 받음)가 아니라 0-9만 받는다.
VIEW_PATH = re.compile(r"/user/kmuNews/notice/[0-9]+/([0-9]+)/view\.do")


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
            "title": text_of(li, "p.title"),
            "pinned": "notice" in li.get("class", []),
            "label": text_of(li, "span.ctg_name"),
            "list_date": _date(text_of(li, "div.board_etc > span")),  # 첫 칸이 날짜, 셋째 칸은 담당자 이름
        })
    return posts


def parse_detail(html, url):
    """상세 한 쪽에서 6-1절의 칸 {no, title, posted, dept, label, body, images, files, links, url}을 돌려준다.

    게시일·작성 부서·분류를 못 찾으면 None(모름)이다. 제목이나 본문을 못 찾으면 처음 보는 템플릿으로 보고
    common.unknown_template의 칸(template_unknown: True)을 돌려준다. 본교 글 주소가 아니면 ValueError.
    """
    no, url = _post_url(url)
    soup = BeautifulSoup(html, "html.parser")
    # 머리는 첫 view_top만 본다. 본문에 붙여 넣은 다른 페이지의 머리가 게시일을 덮어쓰면 글이 옛 글로 보인다.
    head = soup.select_one("div.view_top")
    title = text_of(head, "p.view_tit") if head else None
    body = soup.select_one(BODY)
    if title is None or body is None:  # 처음 보는 템플릿. 머리 칸 div.board_etc에 담당자 이름·전화가 있다.
        return unknown_template(soup, no, url, BODY, "div.board_etc", title)
    posted = dept = None
    for span in head.select("div.board_etc > span"):
        text = clean(span.get_text())
        if text.startswith("작성일"):
            posted = _date(text)
        elif text.startswith("담당부서"):
            dept = text.removeprefix("담당부서").strip() or None
    return {
        "no": no,
        "title": title,
        "posted": posted,
        "dept": dept,
        "label": text_of(head, "span.ctg_name"),  # 표본 15개 모두 비어 있었다.
        "images": _images(body, url),
        "body": _lines(body),
        "files": [],  # 본교 첨부 목록은 portal API에서만 나와 읽지 않는다(4-3절).
        "links": links(body, url),
        "url": url,
        **inline_images(body),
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


def _date(text):
    """'2026.09.28'이나 '작성일 2026.10.02'에서 날짜를 읽는다. 없거나 없는 날짜면 None."""
    m = re.search(r"(\d{4})\.(\d{2})\.(\d{2})", text or "")
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:  # 2026.02.30 같은 날짜
        return None
