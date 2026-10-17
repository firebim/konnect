"""cms 게시판의 목록과 상세를 읽는다(collect 명세 4-1, 6-1, 6-4절).

칸 위치는 docs/recon/detail-structure.md 2-3절을 따른다. 작성자 칸은 실명이 섞여 있어 읽지 않는다(6-2절).
"""

import re
from datetime import date
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from konnect.crawler.engines.common import clean, links, text_of

# 본교 코드의 처리를 같이 쓴다. 공통 파일로 옮기는 일은 작업 9번에서 한다.
from konnect.crawler.engines.syworks import _images, _lines

# 글번호는 폴더 이름이 되므로 \d(전각 숫자도 받음)가 아니라 0-9만 받는다.
# 앞자리 0은 같은 글을 두 폴더로 가른다. 길이는 board-v2와 같은 9자리까지다(지금 cms는 7자리).
NUMBER = re.compile(r"[1-9][0-9]{0,8}")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# 학교 도메인 호스트. 포트나 계정 정보가 붙은 주소는 맞지 않는다.
SCHOOL_HOST = re.compile(r"([a-z0-9-]+\.)*kookmin\.ac\.kr")


def parse_list(html, list_url):
    """목록 한 쪽에서 글마다 {no, url, title, pinned, label, list_date, mirror_of}를 돌려준다.

    mirror_of는 링크에 pid가 있는 미러 글의 본교 글번호다. 미러 글은 상세를 받지 않으므로 url이 None이다(6-4절).
    글 행이 없거나, 닫히지 않은 행이 있거나, 글 주소가 아닌 행이 있으면 ValueError. 건너뛰면 그 글이 조용히 빠진다.
    """
    soup = BeautifulSoup(html, "html.parser")
    # 자식 결합자(>)로 고른다. 자손 결합자는 닫히지 않은 행이 수백 개인 깨진 응답에서 시간이 행 수의 제곱으로 는다.
    rows = soup.select("table.board-table > tbody > tr")
    if not rows:
        raise ValueError(f"cms 목록에서 글 행(table.board-table > tbody > tr)을 찾지 못했다: {list_url}")
    posts = []
    for tr in rows:
        # 닫히지 않은 행은 앞 행 안에 들어가 위 선택에서 빠진다.
        if tr.find("tr") is not None:
            raise ValueError(f"cms 목록에 닫히지 않은 행이 있다: {list_url}")
        a = tr.select_one(".b-title-box a[href]")
        if a is None:
            raise ValueError(f"cms 목록에 링크 없는 행이 있다: {list_url}")
        no, url, pid = _post_url(urljoin(list_url, a["href"].strip()), list_url)
        # 칸 순서가 게시판마다 달라서(분류 칸이 없는 곳이 있다) 날짜 모양인 칸을 찾는다. 작성자 칸은 읽지 않는다.
        cells = (clean(td.get_text()) for td in tr.find_all("td", recursive=False))
        posts.append({
            "no": no,
            "url": None if pid else url,
            "title": clean(a.get_text()) or None,
            "pinned": "b-top-box" in tr.get("class", []),
            "label": text_of(tr, "span.b-cate"),
            "list_date": next((_date(c) for c in cells if DATE.fullmatch(c)), None),
            "mirror_of": pid,
        })
    return posts


def parse_detail(html, url):
    """상세 한 쪽에서 6-1절의 칸 {no, title, posted, dept, label, body, images, files, links, url}을 돌려준다.

    cms에는 작성 부서 칸이 없어 dept는 늘 None이다(작성자 칸에는 실명·"관리자"·부서명이 섞여 있다).
    게시일·분류를 못 찾으면 None(모름)이다. 제목이나 본문을 못 찾거나 미러 글 주소면 ValueError.
    """
    no, url, pid = _post_url(url, url)
    if pid:  # 미러 글은 상세를 받지 않는다(6-4절).
        raise ValueError(f"cms 미러 글은 상세를 읽지 않는다: {url}")
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one("div.b-content-box")
    # 머리 칸은 본문 앞에서만 찾는다. 본문에 붙여 넣은 다른 글의 머리가 게시일을 덮어쓰면 글이 옛 글로 보인다.
    title_box = body.find_previous(class_="b-title-box") if body else None
    title = text_of(title_box, "span.b-title") if title_box else None
    # 처음 보는 템플릿 처리(6-1절)는 작업 9번에서 붙인다.
    if title is None:
        raise ValueError(f"cms 상세에서 제목이나 본문을 찾지 못했다: {url}")
    etc = body.find_previous(class_="b-etc-box")
    date_box = etc.select_one("li.b-date-box") if etc else None  # 첫 날짜 칸. 뒤에 수정일 칸이 붙어도 게시일을 읽는다.
    file_box = body.find_previous(class_="b-file-box")
    label = text_of(title_box, "span.b-cate")  # '[기타]'처럼 괄호가 붙어 있다. 목록 라벨과 맞춰 뗀다.
    return {
        "no": no,
        "title": title,
        "posted": _date(date_box.get_text()) if date_box else None,
        "dept": None,
        "label": (label.removeprefix("[").removesuffix("]").strip() or None) if label else None,
        "images": _images(body, url),
        "body": _lines(body),
        "files": _files(file_box, url) if file_box else [],
        "links": links(body, url),
        "url": url,
    }


def _post_url(url, base):
    """cms 글 주소에서 (글번호, 쿼리를 줄인 원문 주소, 미러 글이면 본교 글번호 아니면 None)을 돌려준다.

    https가 아니거나, 학교 도메인이 아니거나, base와 호스트·경로가 다르거나, 글 주소가 아니면 ValueError.
    목록과 다른 곳의 주소를 돌려주면 수집 대상이 정하지 않은 곳으로 넓어진다. 상세는 base에 자기 주소를 넘긴다.
    """
    parts, home = urlsplit(url), urlsplit(base)
    host = parts.netloc.lower()
    query = parse_qs(parts.query, keep_blank_values=True)  # 값이 빈 'pid='도 미러 표시로 보고 오류를 낸다.
    nos, pids = query.get("articleNo", []), query.get("pid", [])
    if (
        parts.scheme != "https"
        or not SCHOOL_HOST.fullmatch(host)
        or (host, parts.path) != (home.netloc.lower(), home.path)
        or query.get("mode") != ["view"]
        or len(nos) != 1 or not NUMBER.fullmatch(nos[0])
        or len(pids) > 1 or (pids and not NUMBER.fullmatch(pids[0]))
    ):
        raise ValueError(f"cms 글 주소가 아니다: {url!r}")
    return nos[0], f"https://{host}{parts.path}?mode=view&articleNo={nos[0]}", next(iter(pids), None)


def _files(box, url):
    """첨부 목록 [{name, url}]. 링크 글자가 파일명이고 표시에만 쓴다.

    같은 게시판의 내려받기 주소(?mode=download&articleNo=…&attachNo=…, 4-3절)만 남기고 주소를 다시 만든다.
    같은 첨부는 한 번만 둔다.
    """
    page = urlsplit(url)
    files = []
    for a in box.select(".b-popup-file-box ul li a[href]"):
        try:
            parts = urlsplit(urljoin(url, a["href"].strip()))
        except ValueError:  # 깨진 주소 하나 때문에 글을 못 읽으면 안 된다.
            continue
        query = parse_qs(parts.query)
        art, att = query.get("articleNo", []), query.get("attachNo", [])
        if (
            (parts.netloc.lower(), parts.path) != (page.netloc, page.path)
            or query.get("mode") != ["download"]
            or len(art) != 1 or not NUMBER.fullmatch(art[0])
            or len(att) != 1 or not NUMBER.fullmatch(att[0])
        ):
            continue
        href = f"https://{page.netloc}{page.path}?mode=download&articleNo={art[0]}&attachNo={att[0]}"
        if all(f["url"] != href for f in files):
            files.append({"name": clean(a.get_text()), "url": href})
    return files


def _date(text):
    """'2026-09-07'에서 날짜를 읽는다. 없거나 없는 날짜면 None."""
    m = DATE.search(text)
    try:
        return date.fromisoformat(m[0]) if m else None
    except ValueError:  # 2026-02-30 같은 날짜
        return None
