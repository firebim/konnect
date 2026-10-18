"""첫 수집 원본으로 공지가 이미지·첨부에 얼마나 기대는지 센다.

결정 기록 `docs/decisions/2026-10-14-notice-attachment-analysis.md`의 1단계다. 학교 사이트에 요청하지 않고
`<KONNECT_DATA_DIR>/raw/`의 상세 원본만 읽는다. 결과 CSV에는 게시판별 숫자만 쓴다(글 내용은 쓰지 않는다).

backend 폴더에서: uv run --env-file ../.env python -m konnect.extract.notice_info <결과 CSV>
"""

import argparse
import csv
import json
import os
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

from konnect.crawler.boards import load_boards
from konnect.crawler.engines import kmucms, lincrise, syworks
from konnect.crawler.engines.common import _images

SOURCES = {"syworks": "본교", "boardv2": "board-v2", "kmucms": "cms", "lincrise": "linc/rise"}
PARSERS = {"syworks": syworks.parse_detail, "kmucms": kmucms.parse_detail, "lincrise": lincrise.parse_detail}
# board-v2는 상세 읽기(collect 작업 9·10번)가 아직 없어 본문 칸만 찾는다. A~D는 #view-detail-data이고 뒤의 셋이
# E·F·G다(docs/recon/detail-structure.md 2절).
BOARDV2_BODY = ["#view-detail-data", ".board-content .board-content-inner", ".board-contents", ".view-body .view-content"]
WFILE = "wfile.kookmin.ac.kr/files-v2/"
FILES_UNKNOWN = {"syworks", "lincrise"}  # 본교 첨부는 portal API에서만 나오고, linc/rise 첨부 칸은 아직 못 읽는다.
SHORT = 60  # 공백을 뺀 본문이 이보다 짧으면 사실상 본문이 없다(결정 기록).
TEST_PERIOD = ("2025-09-01", "2025-10-31")  # 추출 시험 데이터라 기준을 만들 때 보지 않는다(DEC-021).
# ponytail: 낱말 찾기라 마감이 아닌 "까지"도 센다. '보이는 글' 후보 수로만 쓰고, 정확한 값은 AI 추출(6-6절)이 낸다.
DEADLINE = re.compile(r"마감|기한|까지|(접수|신청|모집)\s*기간")
TARGET = re.compile(r"대상|자격|재학생|졸업생|휴학생|신입생|학년")
KINDS = {"hwp": "hwp", "hwpx": "hwpx", "pdf": "pdf", **dict.fromkeys(["png", "jpg", "jpeg", "gif", "bmp", "webp"], "이미지")}
COUNTS = [
    "글", "본문60자미만", "이미지첨부의존", "사진만", "첨부만", "이미지있음", "첨부있음", "첨부미확인",
    "첨부파일", "hwp", "hwpx", "pdf", "이미지", "기타", "마감낱말", "대상낱말",
]


def count_post(html, engine, url):
    """상세 한 쪽에서 {title, posted, body, images, files}를 돌려준다. files는 첨부 형식 목록이고 모르면 None이다."""
    if engine in PARSERS:
        d = PARSERS[engine](html, url)
        if d.get("template_unknown"):  # 처음 보는 템플릿(collect.md 9번)은 전처럼 읽기 실패로 센다.
            raise ValueError(f"처음 보는 템플릿이다: {url}")
        files = None if engine in FILES_UNKNOWN else [_kind(f["name"]) for f in d["files"]]
        posted = d["posted"].isoformat() if d["posted"] else None
        return {"title": d["title"], "posted": posted, "body": d["body"], "images": len(d["images"]), "files": files}
    soup = BeautifulSoup(html, "html.parser")
    body = next(filter(None, map(soup.select_one, BOARDV2_BODY)), None)
    if body is None:
        raise ValueError(f"board-v2 상세에서 본문 칸을 찾지 못했다: {url}")
    # 이미지로 넣은 파일(type=image)은 첨부가 아니다. 같은 파일이 첨부와 이미지로 함께 들어가기도 한다(gds 4317).
    links = {urljoin(url, a["href"]) for a in soup.select(f'a[href*="{WFILE}"]') if "type=image" not in a["href"]}
    title = soup.select_one('meta[property="og:title"]')
    return {
        "title": title.get("content", "") if title else "",
        "posted": None,
        "body": body.get_text(),
        "images": len(_images(body, url)),
        "files": [_kind(unquote(urlsplit(h).path)) for h in links],
    }


def add(c, post):
    """글 하나의 숫자를 게시판 집계 c(Counter)에 더한다."""
    short = len(re.sub(r"\s", "", post["body"])) < SHORT
    img, files = post["images"] > 0, post["files"]
    c["글"] += 1
    c["본문60자미만"] += short
    c["이미지첨부의존"] += short and (img or bool(files))
    c["사진만"] += short and img and files == []  # 첨부를 모르면(None) 사진만인지 알 수 없다.
    c["첨부만"] += short and not img and bool(files)
    c["이미지있음"] += img
    if files is None:
        c["첨부미확인"] += 1
    else:
        c["첨부있음"] += bool(files)
        c["첨부파일"] += len(files)
        c.update(files)
    text = f"{post['title']}\n{post['body']}"
    c["마감낱말"] += bool(DEADLINE.search(text))
    c["대상낱말"] += bool(TARGET.search(text))


def tally(raw, engines):
    """원본 폴더의 글을 (게시판 key, 일반·고정)별로 센다. (집계, 뺀 글 수)를 돌려준다."""
    table, dropped = {}, Counter()
    for folder in sorted(raw.glob("*/*/")):
        key = folder.parent.name
        # 받지 않은 글(skipped)과 cms 미러 글(mirror_of, 6-4절)은 상세 원본이 없다.
        if not (folder / "detail.html").exists():
            dropped["상세 없음"] += 1
            continue
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        try:
            post = count_post((folder / "detail.html").read_text(encoding="utf-8"), engines[key], meta["url"])
        except ValueError:
            dropped["읽기 실패"] += 1
            continue
        posted = post["posted"] or (meta.get("rss_posted") or "")[:10] or meta.get("list_date")
        # 게시일을 모르면 추출 시험 기간 글일 수 있어 뺀다(DEC-021).
        if not posted:
            dropped["날짜 모름"] += 1
            continue
        if TEST_PERIOD[0] <= posted <= TEST_PERIOD[1]:
            dropped["시험 기간 글"] += 1
            continue
        add(table.setdefault((key, "고정" if meta["pinned"] else "일반"), Counter()), post)
    return table, dropped


def report(table, dropped, engines):
    """출처별 비율과 이미지·첨부 의존 비율이 높은 게시판을 화면에 쓴다."""
    groups = {}
    for (key, kind), c in table.items():
        groups.setdefault((SOURCES[engines[key]], kind), Counter()).update(c)
    print(f"뺀 글: {dict(dropped) or '없음'}")
    for (source, kind), c in sorted(groups.items()):
        known = c["글"] - c["첨부미확인"]  # 첨부를 아는 글. 본교·linc/rise는 0이라 첨부 비율은 "모름"이다.
        rates = [f"{k} {c[k] / c['글']:.0%}" for k in ("본문60자미만", "이미지첨부의존", "이미지있음", "마감낱말", "대상낱말")]
        rates += [f"{k} {c[k] / known:.0%}" if known else f"{k} 모름" for k in ("사진만", "첨부만", "첨부있음")]
        print(f"{source} {kind} {c['글']}건: {', '.join(rates)}")
    files = sum(groups.values(), Counter())
    print("첨부 형식(첨부를 아는 board-v2·cms만):", {k: files[k] for k in COUNTS[9:14]})
    top = sorted(((c["이미지첨부의존"] / c["글"], key, c["글"]) for (key, kind), c in table.items()
                  if kind == "일반" and c["글"] >= 20), reverse=True)[:5]
    print("이미지·첨부 의존이 높은 게시판(일반글 20건 이상):", ", ".join(f"{k} {r:.0%}({n}건)" for r, k, n in top))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m konnect.extract.notice_info", description="이미지·첨부 의존도를 센다.")
    parser.add_argument("out", help="게시판별 숫자 표를 쓸 CSV 파일")
    args = parser.parse_args(argv)
    data_dir = os.environ.get("KONNECT_DATA_DIR")
    if not data_dir:
        print("KONNECT_DATA_DIR가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.")
        return 1
    engines = {b["key"]: b["engine"] for b in load_boards()}
    table, dropped = tally(Path(data_dir) / "raw", engines)
    # Excel에서 한글이 깨지지 않게 BOM을 붙인다(docs/recon/board-volume.csv와 같다).
    with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["게시판", "출처", "구분", *COUNTS])
        for (key, kind), c in sorted(table.items()):
            w.writerow([key, SOURCES[engines[key]], kind, *(c[k] for k in COUNTS)])
    report(table, dropped, engines)
    return 0


def _kind(name):
    """파일명의 확장자로 형식을 정한다. 'a.hwp (12KB)'처럼 뒤에 크기가 붙어도 읽는다."""
    exts = re.findall(r"\.([a-z0-9]{2,5})\b", name.lower())
    return KINDS.get(exts[-1], "기타") if exts else "기타"


if __name__ == "__main__":
    raise SystemExit(main())
