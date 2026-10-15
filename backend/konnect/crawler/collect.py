"""새 글을 골라 상세를 받고 원본 폴더에 저장한다(collect 명세 4-1, 5절).

수집 단계는 상세를 받은 그대로 저장만 하고 읽지 않는다. 읽기는 가공 단계가 한다.
같은 글을 두 번 요청하지 않는다(DEC-097). 그래서 원본 폴더에 있는 글은 나중에 고쳐져도 다시 받지 않는다.
"""

import json
import re
from datetime import date, datetime
from pathlib import Path

import httpx

from konnect.crawler.engines import boardv2, kmucms, lincrise, syworks
from konnect.crawler.fetch import KST, SkipHost, StopCrawl

ENGINES = {"syworks": syworks, "boardv2": boardv2, "kmucms": kmucms, "lincrise": lincrise}
# 2쪽부터의 목록 주소는 list_url 뒤에 이것을 붙인다(docs/recon/REPORT.md 96~100줄). 1쪽은 list_url 그대로 받는다.
PAGE = {
    "syworks": "?currentPageNo={n}",
    "boardv2": "?pn={n0}",  # 0부터 센다
    "kmucms": "?mode=list&articleLimit=10&article.offset={offset}",  # 한 쪽 10건
    "lincrise": "&do=list&page={n}",  # list_url에 이미 ?gc=가 있다
}
# 글번호는 폴더 이름이 된다. 엔진마다 읽는 규칙이 달라서(본교는 길이 상한이 없다) 저장 전에 한 번 더 본다.
POST_NO = re.compile(r"[1-9][0-9]{0,8}")
REPO = Path(__file__).resolve().parents[3]


def collect(boards, fetcher, data_dir, start, now=lambda: datetime.now(KST)):
    """boards의 새 글 상세를 받아 data_dir(KONNECT_DATA_DIR)의 원본 폴더에 저장한다.

    start는 첫 수집 범위의 시작일이다. 원본 폴더에 없는 글 가운데 고정글과 이날 이후에 게시된 일반글이 새 글이다(4-1절).
    (게시판별 결과 목록, 멈춘 이유 또는 None)을 돌려준다. 결과는 {key, new(저장한 글 수), notes(실행 기록에 남길 일),
    error(그 게시판이 실패한 이유 또는 None)}다. 한 게시판의 실패(목록 모양이 바뀜, 403·TLS로 호스트를 건너뜀,
    연결 오류)는 그 게시판만 실패로 두고 다음 게시판으로 간다. 전체 멈춤(StopCrawl)이면 거기서 끝낸다.
    """
    results = []
    try:
        _check_data_dir(data_dir)
        for board in boards:
            result = {"key": board["key"], "new": 0, "notes": [], "error": None}
            results.append(result)
            try:
                _collect_board(board, fetcher, Path(data_dir), start, now, result)
            except (ValueError, SkipHost, httpx.HTTPError) as e:
                result["error"] = str(e)
    except StopCrawl as e:
        return results, str(e)
    return results, None


def _check_data_dir(data_dir):
    """원본(담당자 실명이 든 HTML)이 git이나 클라우드로 나가지 않게, 저장소 안이나 OneDrive 폴더면 멈춘다(5절)."""
    path = Path(data_dir).resolve()
    in_repo = path.is_relative_to(REPO) or any((p / ".git").exists() for p in (path, *path.parents))
    if in_repo or "onedrive" in str(path).lower():
        raise StopCrawl(f"KONNECT_DATA_DIR가 저장소 안이거나 OneDrive 폴더다: {path}")


def _collect_board(board, fetcher, data_dir, start, now, result):
    key, engine, notes = board["key"], board["engine"], result["notes"]
    if board["template"] == "specbbs":
        # 목요특강·교내행사는 목록 모양이 달라 읽지 못한다. 목록 칸만 저장하는 일(다음 묶음)까지 요청하지 않는다.
        notes.append("건너뜀: 목요특강·교내행사 목록은 아직 읽지 못한다")
        return
    raw, lists = data_dir / "raw" / key, data_dir / "lists" / key
    known = {p.parent.name for p in raw.glob("*/meta.json")}  # meta.json을 마지막에 쓰므로 이것이 있으면 다 받은 글이다.
    rss = {}  # board-v2 RSS의 글. 게시일은 RSS pubDate로 본다(ETL-035).
    if engine == "boardv2":
        url = board["list_url"] + "rss"  # docs/recon/REPORT.md 11줄
        rss = {p["no"]: p for p in boardv2.parse_rss(_save_list(fetcher, url, lists, now, "rss.xml"), url)}
    rows = {}  # 목록의 글. 고정·일반 목록이나 여러 쪽에 나온 같은 글은 처음 것 하나로 묶는다.

    def day(no):
        """새 글 판단에 쓰는 게시일. 없거나 2000년~내년 밖이면(0001-01-01 같은 값) None(모름)."""
        d = rss[no]["posted"].date() if no in rss else rows[no]["list_date"]
        return d if d and date(2000, 1, 1) <= d <= date(now().year + 1, 12, 31) else None

    def is_new(no, pinned):
        # 날짜를 모르는 일반글도 받는다. 대신 쪽 넘기기는 멈춘다(아래, 10/15 정함).
        return _folder(no) not in known and (pinned or day(no) is None or day(no) >= start)

    n = 1
    while True:
        url = board["list_url"] + ("" if n == 1 else PAGE[engine].format(n=n, n0=n - 1, offset=10 * (n - 1)))
        try:
            found = ENGINES[engine].parse_list(_save_list(fetcher, url, lists, now, f"p{n}.html"), url)
        except ValueError as e:
            if n == 1 and engine != "boardv2":
                raise
            # 2쪽부터는 목록 끝일 수 있다(글 행이 없는 쪽, 404). board-v2는 목록을 못 읽어도 RSS로 새 글을 고른다.
            notes.append(f"{n}쪽 목록을 읽지 못해 " + ("RSS로만 새 글을 골랐다" if n == 1 else "목록 끝으로 봤다") + f": {e}")
            break
        fresh = [p["no"] for p in found if not p["pinned"] and p["no"] not in rows]  # 이 쪽에 처음 나온 일반글
        for p in found:
            old = rows.setdefault(p["no"], p)
            old["pinned"] |= p["pinned"]
            # 본교 고정 행에는 날짜·분류가 없어 같은 글의 일반 행에서 채운다.
            old["list_date"] = old["list_date"] or p["list_date"]
            old["label"] = old["label"] or p["label"]
        if not fresh:  # 고정글만 남은 끝 쪽, 쪽 번호를 무시하고 1쪽을 다시 주는 서버
            if n > 1:
                notes.append(f"{n}쪽에 처음 나온 일반글이 없어 목록 끝으로 봤다")
            break
        # 일반글이 모두 날짜를 아는 새 글일 때만 다음 쪽을 본다(4-1절).
        if not all(is_new(no, False) and day(no) is not None for no in fresh):
            break
        n += 1

    rule = lincrise.POST_ID if engine == "lincrise" else POST_NO
    for no in dict.fromkeys([*rss, *rows]):  # RSS 글을 먼저, 같은 글은 한 번만
        row = rows.get(no, {})
        if not is_new(no, row.get("pinned", False)):
            continue
        if not rule.fullmatch(no):
            notes.append("글번호 모양이 달라 건너뛴 글이 있다")
            continue
        url = rss[no]["url"] if no in rss else row["url"]  # 원문 주소는 목록이 준 것을 쓴다(리다이렉트 끝 주소가 아니라).
        content = None
        if url is not None:  # cms 미러 글은 상세를 받지 않고 본교 글번호만 남긴다(6-4절).
            try:
                content = _get(fetcher, url)
            except ValueError as e:
                notes.append(f"{no}번 상세를 받지 못했다: {e}")
                continue
        folder = raw / _folder(no)
        folder.mkdir(parents=True, exist_ok=True)
        if content is not None:
            (folder / "detail.html").write_bytes(content)
        meta = {
            "no": no,
            "url": url,
            "fetched_at": now().isoformat(timespec="seconds"),
            "pinned": row.get("pinned", False),
            "label": row.get("label"),
            "list_date": row["list_date"].isoformat() if row.get("list_date") else None,
        }
        if row.get("mirror_of"):
            meta["mirror_of"] = row["mirror_of"]
        (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        result["new"] += 1


def _folder(no):
    """글번호의 폴더 이름. Windows는 대소문자를 구분하지 않으므로 rise 글번호의 대문자는 '_'+소문자로 바꾼다.

    그래야 대소문자만 다른 두 글이 한 폴더가 되어 뒤의 글이 "이미 받은 글"로 빠지지 않는다.
    """
    return re.sub("[A-Z]", lambda m: "_" + m[0].lower(), no)


def _save_list(fetcher, url, folder, now, suffix):
    """목록·RSS를 받아 lists/<key>/<받은 시각>-<suffix>로 저장하고 본문을 돌려준다.

    읽기 전에 저장한다. 그래야 모양이 바뀌어 못 읽었을 때 원본을 보고 고칠 수 있다.
    한 실행에서 여러 쪽을 받으므로 이름 끝에 쪽 번호(p1, p2)나 rss를 붙인다.
    """
    content = _get(fetcher, url)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{now():%Y%m%d-%H%M%S}-{suffix}").write_bytes(content)
    return content


def _get(fetcher, url):
    """url의 응답 본문(bytes). 요청하지 않았거나(robots.txt, 학교 밖·로그인 호스트로 이동 등) 200이 아니면 ValueError."""
    r = fetcher.get(url)
    if r is None:
        raise ValueError(f"요청하지 않은 주소(robots.txt나 학교 밖·로그인 호스트): {url}")
    if r.status_code != 200:
        raise ValueError(f"응답 {r.status_code}: {url}")
    return r.content
