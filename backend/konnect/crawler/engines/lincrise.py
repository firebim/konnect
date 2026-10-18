"""linc/rise 게시판의 목록과 상세를 읽는다(collect 명세 4-1, 6-1절, 12절 질문 1).

칸 위치는 docs/recon/detail-structure.md 2-4절을 따른다. 작성자 칸("관리자")은 읽지 않는다(6-2절).
"""

import re
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from konnect.crawler.engines.common import (
    DATE, SCHOOL_HOST, _date, _images, _lines, clean, inline_images, links, text_of, unknown_template,
)

BODY = ".board_view > .content_wrap"  # 본문 칸
# 글번호는 폴더 이름이 되므로 linc 숫자(앞자리 0 없이 9자리까지)와 rise 무작위 영숫자 12글자만 받는다.
# 그 밖의 모양(NUL·CON 같은 Windows 예약 이름, 같은 글을 두 폴더로 가르는 앞자리 0)은 받지 않는다.
POST_ID = re.compile(r"[1-9][0-9]{0,8}|[0-9A-Za-z]{12}")
# 게시판 코드(gc). 원문 주소에 다시 들어간다.
BOARD_CODE = re.compile(r"[0-9A-Za-z]+")


def parse_list(html, list_url):
    """목록 한 쪽에서 글마다 {no, url, title, pinned, label, list_date}를 돌려준다.

    linc는 `ul.content_wrap > li`, rise는 `table.board_list > tbody > tr`이 글 행이다. 분류 칸이 없어 label은 늘 None이다.
    고정글은 번호 칸 대신 '공지' 표시(`.icon_notice`)가 있다. rise 표본에는 고정글이 없어 같은 표시인지는 확인하지 못했다.
    글 행이 없거나, 닫히지 않은 행이 있거나, 글 주소가 아니거나, 번호도 '공지' 표시도 없는 행이 있으면 ValueError.
    건너뛰거나 일반글로 보면 그 글이 조용히 빠진다.
    """
    soup = BeautifulSoup(html, "html.parser")
    # 자식 결합자(>)로 고른다. 자손 결합자는 닫히지 않은 행이 수백 개인 깨진 응답에서 시간이 행 수의 제곱으로 는다.
    rows = soup.select("ul.content_wrap > li, table.board_list > tbody > tr")
    if not rows:
        raise ValueError(f"linc/rise 목록에서 글 행을 찾지 못했다: {list_url}")
    posts = []
    for row in rows:
        # 닫히지 않은 행은 앞 행 안에 들어가 위 선택에서 빠진다.
        if row.find(row.name) is not None:
            raise ValueError(f"linc/rise 목록에 닫히지 않은 행이 있다: {list_url}")
        a = row.select_one("a[href]")
        title = row.select_one("p.tit0, td.article_title")
        if a is None or title is None:
            raise ValueError(f"linc/rise 목록에 링크나 제목 없는 행이 있다: {list_url}")
        no, url = _post_url(urljoin(list_url, a["href"].strip()), list_url)
        pinned = row.select_one(".icon_notice") is not None
        if not pinned and not (text_of(row, "p.no, td") or "").isdigit():  # linc는 p.no, rise는 첫 td가 번호 칸
            raise ValueError(f"linc/rise 목록에 번호도 '공지' 표시도 없는 행이 있다: {list_url}")
        for icon in title.select(".icon_notice"):  # 제목 앞의 '공지' 표시
            icon.decompose()
        title_text = clean(title.get_text())
        title.decompose()  # 날짜 모양인 제목을 목록 날짜로 읽지 않게 뺀다.
        # 두 목록의 칸 순서가 달라서 날짜 모양인 칸을 찾는다. 작성자 칸은 읽지 않는다.
        cells = map(clean, row.stripped_strings)
        posts.append({
            "no": no,
            "url": url,
            "title": title_text or None,
            "pinned": pinned,
            "label": None,
            "list_date": next((_date(c) for c in cells if DATE.fullmatch(c)), None),
        })
    return posts


def parse_detail(html, url):
    """상세 한 쪽에서 6-1절의 칸 {no, title, posted, dept, label, body, images, files, links, url}을 돌려준다.

    작성 부서·분류 칸이 없어 dept·label은 늘 None이다(작성자 칸은 늘 "관리자"라 부서가 아니다).
    첨부 칸 모양은 표본에 없어 모르므로(미확인) files는 늘 빈 목록이다.
    게시일을 못 찾으면 None(모름)이다. 제목이나 본문을 못 찾으면 처음 보는 템플릿으로 보고
    common.unknown_template의 칸(template_unknown: True)을 돌려준다. linc/rise 글 주소가 아니면 ValueError.
    url이 base도 되므로 학교 도메인인지와 글 주소 모양만 본다. 목록이 돌려준 url을 넘긴다.
    """
    no, url = _post_url(url, url)
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one(BODY)
    # 머리 칸은 본문 앞 형제에서만 찾는다. 본문에 붙여 넣은 다른 글의 머리가 게시일을 덮어쓰면 글이 옛 글로 보인다.
    head = body.find_previous_sibling(class_="tit_wrap") if body else None
    title = text_of(head, ".tit") if head else None
    if title is None:  # 처음 보는 템플릿. 머리 칸 .tit_wrap에 작성자 칸이 있다.
        return unknown_template(soup, no, url, BODY, ".tit_wrap")
    spans = (clean(s.get_text()) for s in head.select(".name > span"))  # 작성자, 게시일, 조회 순서
    return {
        "no": no,
        "title": title,
        "posted": next((_date(s) for s in spans if DATE.fullmatch(s)), None),
        "dept": None,
        "label": None,
        "images": _images(body, url),
        "body": _lines(body),
        "files": [],
        "links": links(body, url),
        "url": url,
        **inline_images(body),
    }


def _post_url(url, base):
    """linc/rise 글 주소에서 (글번호, 쿼리를 줄인 원문 주소)를 돌려준다.

    https가 아니거나, 학교 도메인이 아니거나, base와 호스트·경로·게시판 코드(gc)가 다르거나, 글 주소가 아니면 ValueError.
    목록과 다른 곳의 주소를 돌려주면 수집 대상이 정하지 않은 곳으로 넓어진다.
    """
    parts, home = urlsplit(url), urlsplit(base)
    host = parts.netloc.lower()
    query = parse_qs(parts.query)
    gcs, ids = query.get("gc", []), query.get("bwrite_id", [])
    if (
        parts.scheme != "https"
        or not SCHOOL_HOST.fullmatch(host)
        or (host, parts.path) != (home.netloc.lower(), home.path)
        or len(gcs) != 1 or not BOARD_CODE.fullmatch(gcs[0]) or parse_qs(home.query).get("gc") != gcs
        or query.get("do") != ["view"]
        or len(ids) != 1 or not POST_ID.fullmatch(ids[0])
    ):
        raise ValueError(f"linc/rise 글 주소가 아니다: {url!r}")
    return ids[0], f"https://{host}{parts.path}?gc={gcs[0]}&do=view&bwrite_id={ids[0]}"
