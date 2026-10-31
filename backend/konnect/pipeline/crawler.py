"""① 크롤러. 켜진 게시판마다 새 글과 바뀐 글을 받아 원본 폴더에 저장하고, 그 글의 포스터·첨부를 받는다.

    게시판마다: (board-v2는 RSS) + 목록 1쪽 → 원본에 없는 글의 상세 저장 → 받아도 되는 포스터·첨부 받기
    바뀐 글(10/31 사용자: 학교가 원래 글을 고쳐 기간을 연장한다): 목록 제목이 저장한 제목과 다른 글과, 그날 첫 실행에서
    마감이 하루 지났거나 RECHECK_AHEAD일 안으로 남은 글은 상세를 다시 받는다. 제목·본문·포스터·첨부 목록이 달라졌을 때만 바꿔 쓴다.

목록은 1쪽만 본다(평일 하루 두 번 돌면 새 글은 1쪽 안에 있다). 본교·cms는 1쪽의 고정글 아닌 글이 모두 처음 보는 30일 안의
글이면 다음 쪽도 본다(실행이 며칠 비었을 때, 3쪽까지). board-v2는 RSS가 100건이라 넘기지 않고, 목록(고정글 확인용)은
그날 첫 실행에만 본다. 저장: raw/<게시판>/<글>/meta.json·detail.html·files/. meta.json을 마지막에 쓰므로
meta.json이 있으면 다 받은 글이다.
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from konnect.pipeline import sites
from konnect.pipeline.common import KST, check_data_dir, folder, roster, swap_in
from konnect.pipeline.fetch import SkipHost, StopCrawl

WINDOW_DAYS = 30  # 이 날수 안에 게시된 글만 받는다. 고정글도 같다(10/25 사용자). 30일은 발표 시연용 첫 데이터 기준이다
DAY_FILE = "pipeline-crawl-day.txt"  # state/에 마지막으로 끝까지 돈 날. 오늘이 아니면 그날 첫 실행이다
RESERVE = 30  # 남은 요청 수가 이보다 적으면 포스터·첨부는 다음 실행에 넘긴다
FAIL_TRIES = 3
FILE_TYPES = ("pdf", "hwp", "hwpx", "png", "jpg", "jpeg", "gif", "webp")
SEGMENT = r"[A-Za-z0-9._~-]+"
KEP = re.compile(r"https://kep\.kookmin\.ac\.kr/com/cmsv/FileCtr/findUploadImg\.do\?fileNo=[0-9a-f]{32}")  # 본교 포스터
ARCHIVE = re.compile(r"application/(x-)?(zip|7z|rar|gzip|tar|bzip2|xz|zstd|alz)", re.I)
MAX_PAGES = 3  # 목록을 넘기는 쪽 수 상한(10/31 사용자: 1쪽만 보던 것은 속도·최신성 때문, 빈 날이 있으면 더 본다)
PAGE = {"syworks": "?currentPageNo={n}", "kmucms": "?mode=list&articleLimit=10&article.offset={offset}"}  # 2쪽부터
RECHECK_AHEAD = 3  # 마감이 이 날수 안으로 남은 글은 본문만 고친 연장·정정을 잡으려고 하루 한 번 다시 받는다(10/31 사용자)


def crawl(boards, fetcher, data_dir, now=lambda: datetime.now(KST)):
    """{boards: 게시판별 결과, new·changed: [(게시판 key, 글 폴더)], files: {받음·실패 수}, reason: 멈춘 이유}."""
    data_dir, today = Path(data_dir), now().date()
    check_data_dir(data_dir)
    day_file = data_dir / "state" / DAY_FILE
    first = not day_file.exists() or day_file.read_text(encoding="utf-8").strip() != str(today)
    got = {"boards": [], "new": [], "changed": [], "files": {"got": 0, "failed": 0}, "reason": None}
    try:
        for b in boards:
            if not b["enabled"]:
                continue
            result = {"key": b["key"], "new": 0, "changed": 0, "error": None, "missed": False}
            got["boards"].append(result)
            try:
                for kind, name in _board(b, fetcher, data_dir, today, first, now, result):
                    got[kind].append((b["key"], name))
                    result[kind] += 1
            except (ValueError, SkipHost, httpx.HTTPError) as e:  # 그 게시판만 실패
                result["error"] = str(e)
        by_key = {b["key"]: b for b in boards}
        for key, name in got["new"] + got["changed"] + _failed_files(data_dir, by_key):
            _files(by_key[key], fetcher, data_dir / "raw" / key / name, got["files"])
    except StopCrawl as e:
        got["reason"] = str(e)
    if got["reason"] is None:
        swap_in(day_file, f"{today}\n")
    return got


def _board(b, fetcher, data_dir, today, first, now, result):
    raw = data_dir / "raw" / b["key"]
    known = {p.parent.name for p in raw.glob("*/meta.json")}
    since = today - timedelta(days=WINDOW_DAYS)
    rss, rows = {}, {}
    if b["engine"] == "boardv2":
        rss = {p["no"]: p for p in sites.parse_rss(_get(fetcher, b["list_url"] + "rss").content, b["list_url"] + "rss")}
    if b["engine"] != "boardv2" or first:
        try:
            rows, result["missed"] = _rows(b, fetcher, known, since)
        except ValueError:
            if b["engine"] != "boardv2":
                raise  # board-v2는 목록을 못 읽어도 RSS로 고른다
    due = _due(data_dir, b["key"], today) if first else set()
    for no in dict.fromkeys([*rss, *rows]):
        row, item = rows.get(no, {}), rss.get(no)
        day = item["posted"].date() if item else row.get("list_date")
        if day is not None and day < since:  # 목록에 날짜가 없으면 상세를 받아 적재가 거른다
            continue
        title = (item or row).get("title")
        if folder(no) in known:
            if _recheck(b, fetcher, raw / folder(no), title, folder(no) in due, now):
                yield "changed", folder(no)
            due.discard(folder(no))
            continue
        if roster(title):  # 명단 글(합격자·결과 발표)은 학생 실명 목록이라 상세도 받지 않는다(10/25)
            continue
        meta = {"no": no, "url": item["url"] if item else row["url"], "fetched_at": now().isoformat(timespec="seconds"),
                "pinned": row.get("pinned", False), "label": row.get("label"), "list_title": title,
                "list_date": str(row["list_date"]) if row.get("list_date") else None}
        if item:
            meta["rss_posted"] = item["posted"].isoformat()
        try:
            r = _get(fetcher, meta["url"])
        except (ValueError, httpx.HTTPError):
            continue  # 이 글만 실패. 1쪽·RSS에 남아 있으면 다음 실행에서 다시 본다
        if r.url != httpx.URL(meta["url"]):
            meta["final_url"] = str(r.url)  # 로그인·오류 쪽으로 옮겨 갔을 수 있다
        path = raw / folder(no)
        path.mkdir(parents=True, exist_ok=True)
        (path / "detail.html").write_bytes(r.content)
        swap_in(path / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
        yield "new", folder(no)  # 받는 대로 넘긴다. 수집이 도중에 멈춰도 이미 받은 글은 다음 단계로 간다
    for name in sorted(due):  # 목록 밖으로 밀린 마감 가까운 글
        if (raw / name / "meta.json").exists() and _recheck(b, fetcher, raw / name, None, True, now):
            yield "changed", name


def _due(data_dir, key, today):
    """정제한 마감(deadlines·apply_end) 가운데 하나가 어제~RECHECK_AHEAD일 뒤인 글 폴더."""
    low, high = str(today - timedelta(days=1)), str(today + timedelta(days=RECHECK_AHEAD))
    out = set()
    for path in (data_dir / "pipeline" / key).glob("*.json"):
        rec = json.loads(path.read_text(encoding="utf-8-sig"))
        days = [*((rec.get("facts") or {}).get("deadlines") or []), rec.get("apply_end")]
        if any(d and low <= d[:10] <= high for d in days):
            out.add(rec["folder"])
    return out


def _recheck(b, fetcher, path, title, due, now):
    """받은 글을 다시 볼지 정하고, 다시 받은 상세의 제목·본문·포스터·첨부 목록이 달라졌으면 바꿔 쓰고 참.
    목록 제목(title)이 저장한 제목과 다르거나 due(마감이 가까움)일 때만 요청한다. 10/31 전에 받은 글은 저장한 목록 제목이
    없어 상세의 제목과 견주고, 같으면 요청하지 않고 지금 목록 제목을 기준으로 적어 둔다."""
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8-sig"))
    old = _content(b, path / "detail.html", meta["url"])
    titled = title is not None and title != meta.get("list_title")
    if titled and meta.get("list_title") is None and old and _same_title(title, old[0]):
        meta["list_title"], titled = title, False
        swap_in(path / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
    if not (titled or due):
        return False
    try:
        r = _get(fetcher, meta["url"])
    except (ValueError, httpx.HTTPError):
        return False  # 다음 실행에서 다시 본다
    if title is not None:
        meta["list_title"] = title
    meta["checked_at"] = now().isoformat(timespec="seconds")
    new = None if r.url != httpx.URL(meta["url"]) else _content(b, r.content, meta["url"])  # 로그인·오류 쪽이면 두지 않는다
    changed = new is not None and new != old
    if changed:
        (path / "detail.html").write_bytes(r.content)
        meta["changed_at"] = meta["checked_at"]
    swap_in(path / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
    return changed


def _content(b, html, url):
    """견줄 상세 내용 (제목, 본문, 포스터 주소들, 첨부 주소들). 읽지 못하면 None."""
    try:
        post = sites.DETAIL[b["engine"]](html.read_bytes() if isinstance(html, Path) else html, url)
    except (ValueError, OSError):
        return None
    if post["template_unknown"]:
        return None
    return post["title"], post["body"], tuple(post["images"]), tuple(f["url"] for f in post["files"])


def _same_title(listed, detail):
    """목록 제목이 상세 제목과 같은가. board-v2 목록은 긴 제목을 '…'으로 잘라 앞부분만 견준다."""
    listed, detail = re.sub(r"\s", "", listed or ""), re.sub(r"\s", "", detail or "")
    cut = re.sub(r"(…|\.\.\.)$", "", listed)
    return listed == detail or (cut != listed and detail.startswith(cut))


def _rows(b, fetcher, known, since):
    """(목록 글, 놓쳤을 수 있음). 본교·cms는 한 쪽의 고정글 아닌 글이 모두 처음 보는 30일 안의 글이면 다음 쪽을 본다."""
    rows = {}
    for n in range(1, (MAX_PAGES if b["engine"] in PAGE else 1) + 1):
        url = b["list_url"] + ("" if n == 1 else PAGE[b["engine"]].format(n=n, offset=10 * (n - 1)))
        try:
            page = sites.LIST[b["engine"]](_get(fetcher, url).content, url)
        except (ValueError, httpx.HTTPError):
            if n == 1:
                raise
            return rows, True  # 다음 쪽을 못 읽었다
        for p in page:
            rows.setdefault(p["no"], p)
        posts = [p for p in page if not p["pinned"]]
        if not posts or any(folder(p["no"]) in known or (p["list_date"] and p["list_date"] < since) for p in posts):
            return rows, False
    return rows, b["engine"] in PAGE  # 끝 쪽까지 모두 새 글


def _get(fetcher, url):
    """200 응답. 요청하지 않는 주소·4xx면 ValueError, 5xx면 httpx.HTTPStatusError."""
    r = fetcher.get(url)
    if r is None:
        raise ValueError(f"요청하지 않는 주소: {url}")
    if r.status_code >= 500:
        raise httpx.HTTPStatusError(f"응답 {r.status_code}: {url}", request=r.request, response=r)
    if r.status_code != 200:
        raise ValueError(f"응답 {r.status_code}: {url}")
    return r


def _ok(b, kind, url, post_no):
    """출처마다 받기로 한 주소인가: 본교 포스터(kep), cms 본문 이미지·같은 글의 첨부."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.port or parts.username or "%" in parts.path:
        return False
    if kind == "image":
        if b["engine"] == "syworks":
            return KEP.fullmatch(url) is not None
        tail = parts.path.removeprefix("/_attach/kookmin/editor-image/")
        return b["engine"] == "kmucms" and parts.netloc == b["site"] and tail != parts.path and not parts.query \
            and re.fullmatch(rf"({SEGMENT}/)*{SEGMENT}\.(?i:png|jpe?g|gif|webp)", tail) is not None and ".." not in tail
    m = re.fullmatch(r"mode=download&articleNo=([1-9][0-9]{0,8})&attachNo=([1-9][0-9]{0,8})", parts.query)
    return b["engine"] == "kmucms" and parts.netloc == b["site"] and parts.path == urlsplit(b["list_url"]).path \
        and m is not None and m[1] == post_no


def _files(b, fetcher, path, count):
    """글 하나의 포스터·첨부를 받아 meta.json의 files에 {url, kind, status, file, ...}로 남긴다."""
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8-sig"))
    if not b["files"] or not (path / "detail.html").exists():
        return
    try:
        post = sites.DETAIL[b["engine"]]((path / "detail.html").read_bytes(), meta["url"])
    except ValueError:
        return
    if post["template_unknown"]:
        return  # 본문 칸이 페이지 전체일 수 있어 받지 않는다
    entries = meta.setdefault("files", [])
    items = [("image", u, None) for u in post["images"]] + [("file", f["url"], f["name"]) for f in post["files"]]
    for kind, url, name in items:
        old = next((e for e in entries if e["url"] == url), None)
        if old and (old["status"] != "실패" or old.get("tries", 0) >= FAIL_TRIES):
            continue
        ext = (name or "").rsplit(".", 1)[-1].lower() if name and "." in name else None
        if urlsplit(url).hostname == "wfile.kookmin.ac.kr":
            entry = {"status": "허가 필요"}  # board-v2 파일 서버는 robots.txt가 막아 허가 전까지 받지 않는다
        elif not _ok(b, kind, url, meta["no"]):
            entry = {"status": "받지 않는 위치"}
        elif roster(post["title"]) or (kind == "file" and roster(name)):
            entry = {"status": "건너뜀", "reason": "명단 글"}
        elif kind == "file" and ext not in FILE_TYPES:
            entry = {"status": "건너뜀", "reason": "받지 않는 형식"}
        elif fetcher.limit - fetcher.count < RESERVE:
            return
        else:
            disk = f"image-{sum(e.get('kind') == 'image' for e in entries) + 1}" if kind == "image" \
                else f"file-{url.rsplit('=', 1)[-1]}.{ext}"
            entry = _download(fetcher, url, path / "files", disk, old)
            count["got" if entry["status"] == "받음" else "failed"] += entry["status"] != "건너뜀"
        entry = {"url": url, "kind": kind, **({"name": name} if name else {}), **entry}
        if old:
            entries[entries.index(old)] = entry
        else:
            entries.append(entry)
        swap_in(path / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2))


def _download(fetcher, url, files, disk, old):
    try:
        r = fetcher.get(url, same_origin=True)
    except (SkipHost, httpx.HTTPError, ValueError) as e:
        return {"status": "실패", "tries": (old or {}).get("tries", 0) + 1, "reason": str(e)}
    if r is None or r.status_code != 200:
        return {"status": "건너뜀", "reason": "요청하지 않는 주소" if r is None else f"응답 {r.status_code}"}
    ctype = (r.headers.get("content-type") or "").partition(";")[0].strip().lower()
    if ARCHIVE.fullmatch(ctype) and not (disk.endswith(".hwpx") and ctype == "application/zip"):
        return {"status": "건너뜀", "reason": f"압축 파일({ctype})"}
    if not r.content or ctype.startswith("text/") or r.content.lstrip(b"\xef\xbb\xbf \r\n\t")[:1] == b"<":
        return {"status": "실패", "tries": (old or {}).get("tries", 0) + 1, "reason": "파일이 아닌 응답(HTML 등)"}
    files.mkdir(exist_ok=True)
    (files / disk).write_bytes(r.content)
    return {"status": "받음", "file": disk, "size": len(r.content), "type": ctype or None}


def _failed_files(data_dir, by_key):
    """앞 실행에서 받다가 실패한 포스터·첨부가 남은 글."""
    out = []
    for key, b in by_key.items():
        if not b["enabled"]:
            continue
        for p in (data_dir / "raw" / key).glob("*/meta.json"):
            m = json.loads(p.read_text(encoding="utf-8-sig"))
            if any(e.get("status") == "실패" and e.get("tries", 0) < FAIL_TRIES for e in m.get("files") or []):
                out.append((key, p.parent.name))
    return out
