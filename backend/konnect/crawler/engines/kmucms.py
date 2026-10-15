"""cms 게시판의 목록과 상세를 읽는다(collect 명세 4-1, 6-1, 6-4절).

칸 위치는 docs/recon/detail-structure.md 2-3절을 따른다. 작성자 칸은 실명이 섞여 있어 읽지 않는다(6-2절).
"""

import re
from datetime import date
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

# 본교 코드의 글자 처리를 같이 쓴다. 엔진 공통 파일로 옮기는 일은 작업 9번에서 한다.
from konnect.crawler.engines.syworks import _clean, _images, _lines, _text_of

# 글번호는 폴더 이름이 되므로 \d(전각 숫자도 받음)가 아니라 0-9만 받는다.
NUMBER = re.compile(r"[0-9]+")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_list(html, list_url):
    """목록 한 쪽에서 글마다 {no, url, title, pinned, label, list_date, mirror_of}를 돌려준다.

    mirror_of는 링크에 pid가 있는 미러 글의 본교 글번호다. 미러 글은 상세를 받지 않으므로 url이 None이다(6-4절).
    글 행이 없거나 글 주소가 아닌 행이 있으면 ValueError. 건너뛰면 그 글이 조용히 빠진다.
    """
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select("table.board-table tbody tr")
    if not rows:
        raise ValueError(f"cms 목록에서 글 행(table.board-table tbody tr)을 찾지 못했다: {list_url}")
    posts = []
    for tr in rows:
        a = tr.select_one(".b-title-box a[href]")
        if a is None:
            raise ValueError(f"cms 목록에 링크 없는 행이 있다: {list_url}")
        no, url, pid = _post_url(urljoin(list_url, a["href"]), list_url)
        # 칸 순서가 게시판마다 달라서(분류 칸이 없는 곳이 있다) 날짜 모양인 칸을 찾는다. 작성자 칸은 읽지 않는다.
        cells = (_clean(td.get_text()) for td in tr.find_all("td", recursive=False))
        posts.append({
            "no": no,
            "url": None if pid else url,
            "title": _clean(a.get_text()) or None,
            "pinned": "b-top-box" in tr.get("class", []),
            "label": _text_of(tr, "span.b-cate"),
            "list_date": next((_date(c) for c in cells if DATE.fullmatch(c)), None),
            "mirror_of": pid,
        })
    return posts


def parse_detail(html, url):
    """상세 한 쪽에서 6-1절의 칸 {no, title, posted, dept, label, body, images, files, url}을 돌려준다.

    cms에는 작성 부서 칸이 없어 dept는 늘 None이다(작성자 칸에는 실명·"관리자"·부서명이 섞여 있다).
    게시일·분류를 못 찾으면 None(모름)이다. 제목이나 본문을 못 찾으면 ValueError.
    """
    no, url, _ = _post_url(url, url)
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one("div.b-content-box")
    # 머리 칸은 본문 앞에서만 찾는다. 본문에 붙여 넣은 다른 글의 머리가 게시일을 덮어쓰면 글이 옛 글로 보인다.
    title_box = body.find_previous(class_="b-title-box") if body else None
    title = _text_of(title_box, "span.b-title") if title_box else None
    # 처음 보는 템플릿 처리(6-1절)는 작업 9번에서 붙인다.
    if title is None:
        raise ValueError(f"cms 상세에서 제목이나 본문을 찾지 못했다: {url}")
    date_box = body.find_previous("li", class_="b-date-box")
    file_box = body.find_previous(class_="b-file-box")
    label = _text_of(title_box, "span.b-cate")  # '[기타]'처럼 괄호가 붙어 있다. 목록 라벨과 맞춰 뗀다.
    return {
        "no": no,
        "title": title,
        "posted": _date(date_box.get_text()) if date_box else None,
        "dept": None,
        "label": (label.removeprefix("[").removesuffix("]").strip() or None) if label else None,
        "images": _images(body, url),
        "body": _lines(body),
        "files": _files(file_box, url) if file_box else [],
        "url": url,
    }


def _post_url(url, base):
    """cms 글 주소에서 (글번호, 쿼리를 줄인 원문 주소, 미러 글이면 본교 글번호 아니면 None)을 돌려준다.

    https가 아니거나, base와 호스트·경로가 다르거나, 글 주소가 아니면 ValueError.
    목록과 다른 곳의 주소를 돌려주면 수집 대상이 정하지 않은 곳으로 넓어진다.
    """
    parts, home = urlsplit(url), urlsplit(base)
    query = parse_qs(parts.query)
    nos, pids = query.get("articleNo", []), query.get("pid", [])
    if (
        parts.scheme != "https"
        or (parts.netloc, parts.path) != (home.netloc, home.path)
        or query.get("mode") != ["view"]
        or len(nos) != 1 or not NUMBER.fullmatch(nos[0])
        or len(pids) > 1 or (pids and not NUMBER.fullmatch(pids[0]))
    ):
        raise ValueError(f"cms 글 주소가 아니다: {url!r}")
    return nos[0], f"https://{parts.netloc}{parts.path}?mode=view&articleNo={nos[0]}", next(iter(pids), None)


def _files(box, url):
    """첨부 목록 [{name, url}]. 링크 글자가 파일명이다. http(s)가 아니거나 깨진 주소는 뺀다.

    받을지는 첨부 받기에서 거른다(4-3절).
    """
    files = []
    for a in box.select(".b-popup-file-box ul li a[href]"):
        try:
            href = urljoin(url, a["href"].strip())
            ok = urlsplit(href).scheme in ("http", "https")
        except ValueError:  # 깨진 주소 하나 때문에 글을 못 읽으면 안 된다.
            continue
        if ok:
            files.append({"name": _clean(a.get_text()), "url": href})
    return files


def _date(text):
    """'2026-09-07'에서 날짜를 읽는다. 없거나 없는 날짜면 None."""
    m = DATE.search(text)
    try:
        return date.fromisoformat(m[0]) if m else None
    except ValueError:  # 2026-02-30 같은 날짜
        return None
