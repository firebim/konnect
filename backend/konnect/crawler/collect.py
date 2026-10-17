"""새 글을 골라 상세를 받고 원본 폴더에 저장한다(collect 명세 4-1, 5절).

수집 단계는 상세를 받은 그대로 저장만 하고 읽지 않는다. 읽기는 가공 단계가 한다.
같은 글을 두 번 요청하지 않는다(DEC-097). 그래서 원본 폴더에 있는 글은 나중에 고쳐져도 다시 받지 않는다.
"""

import json
import math
import re
import shutil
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
# 게시판 하나를 실패로 두는 일: 목록 모양이 바뀜(ValueError), 게시판 호스트의 403·TLS 실패, 연결 오류·5xx
BOARD_ERRORS = (ValueError, SkipHost, httpx.HTTPError)
# 글번호는 폴더 이름이 된다. 엔진마다 읽는 규칙이 달라서(본교는 길이 상한이 없다) 저장 전에 한 번 더 본다.
POST_NO = re.compile(r"[1-9][0-9]{0,8}")
RESUME_TRIES = 12  # 이어 보기를 이만큼 해도 끝나지 않으면 표시를 지우고 알린다(하루 4번 실행이면 3일).
MAX_PAGES = 20  # 평소 실행에서 한 게시판의 목록을 넘기는 쪽 수 상한. 첫 수집(run --first)은 더 크게 부른다.
TEST_DATA = (date(2025, 9, 1), date(2025, 10, 31))  # 추출 시험 데이터 기간(4-4절, DEC-021)
REPO = Path(__file__).resolve().parents[3]


def collect(boards, fetcher, data_dir, start, now=lambda: datetime.now(KST), max_pages=MAX_PAGES, test_data=False):
    """boards의 새 글 상세를 받아 data_dir(KONNECT_DATA_DIR)의 원본 폴더에 저장한다.

    start는 첫 수집 범위의 시작일이다. 원본 폴더에 없는 글 가운데 고정글과 이날 이후에 게시된 일반글이 새 글이다(4-1절).
    test_data면 start는 쓰지 않고 작년 9~10월 시험 데이터를 test-raw에 받는다(_collect_test_board).
    max_pages는 한 게시판의 목록을 넘기는 쪽 수 상한이다. 이어 보기나 계속 실패하는 글 때문에 요청이 늘지 않게 막는다.
    (게시판별 결과 목록, 멈춘 이유 또는 None)을 돌려준다. 결과는 {key, new(meta.json을 남긴 글 수. 상세 없이 남긴
    미러·skipped 글도 센다), notes(실행 기록에 남길 일), error(그 게시판이 실패한 이유 또는 None)}다.
    한 게시판의 실패(목록 모양이 바뀜, 게시판 호스트의 403·TLS 실패, 연결 오류·5xx)는 그 게시판만 실패로 두고 다음
    게시판으로 간다. 그때까지 저장한 글은 남고, 나머지는 다음 실행에서 다시 본다. 전체 멈춤(StopCrawl)이나 원본 폴더
    쓰기 오류면 거기서 끝낸다. 받은 것을 저장하지 못하면 다음 실행에서 같은 글을 또 요청하기 때문이다.
    """
    results = []
    try:
        check_data_dir(data_dir)
        for board in boards:
            if not board["enabled"]:
                continue  # run이 거르지만 다른 곳(Airflow 실습)에서 불러도 끈 게시판에는 요청하지 않는다(3절).
            result = {"key": board["key"], "new": 0, "notes": [], "error": None}
            results.append(result)
            try:
                if test_data:
                    _collect_test_board(board, fetcher, Path(data_dir), now, max_pages, result)
                else:
                    _collect_board(board, fetcher, Path(data_dir), start, now, max_pages, result)
            except BOARD_ERRORS as e:
                result["error"] = str(e)
    except (StopCrawl, OSError) as e:
        reason = str(e) if isinstance(e, StopCrawl) else f"원본 폴더에 쓰지 못했다: {e}"
        if results:
            results[-1]["error"] = reason
        return results, reason
    return results, None


def check_data_dir(data_dir):
    """원본(담당자 실명이 든 HTML)이 git이나 클라우드로 나가지 않게, 저장소 안이나 OneDrive 폴더면 멈춘다(5절)."""
    path = Path(data_dir).resolve()
    in_repo = path.is_relative_to(REPO) or any((p / ".git").exists() for p in (path, *path.parents))
    if in_repo or "onedrive" in str(path).lower():
        raise StopCrawl(f"KONNECT_DATA_DIR가 저장소 안이거나 OneDrive 폴더다: {path}")


def _collect_board(board, fetcher, data_dir, start, now, max_pages, result):
    key, engine, notes = board["key"], board["engine"], result["notes"]
    if board["template"] == "specbbs":
        # 목요특강·교내행사는 목록 모양이 달라 읽지 못한다. 목록 칸만 저장하는 일(다음 묶음)까지 요청하지 않는다.
        notes.append("건너뜀: 목요특강·교내행사 목록은 아직 읽지 못한다")
        return
    raw, lists = data_dir / "raw" / key, data_dir / "lists" / key
    known = {p.parent.name for p in raw.glob("*/meta.json")}  # meta.json을 마지막에 쓰므로 이것이 있으면 다 받은 글이다.
    # 시험 데이터에 받은 글도 다시 요청하지 않는다(DEC-097). 지금도 고정된 그 기간 글은 가공이 raw/의 글로 화면에 남긴다
    # (2026-10-17-pinned-test-period-notices-shown.md).
    known |= {p.parent.name for p in (data_dir / "test-raw" / key).glob("*/meta.json")}
    rss = {}  # board-v2 RSS의 글. 게시일은 RSS pubDate로 본다(ETL-035).
    if engine == "boardv2":
        url = board["list_url"] + "rss"  # docs/recon/REPORT.md 11줄
        rss = {p["no"]: p for p in boardv2.parse_rss(_save_list(fetcher, url, lists, now, "rss.xml"), url)}
    rows = {}  # 목록의 글. 고정·일반 목록이나 여러 쪽에 나온 같은 글은 처음 것 하나로 묶는다.
    # 이어 보기 표시. 앞 실행이 다 받지 못했으면 이번에는 cap쪽까지 이미 받은 글이 나와도 넘긴다. 안 그러면 앞쪽 글이
    # 이미 받은 글이라 멈춰서, 앞 실행이 못 받은 뒤 쪽의 글을 영영 받지 못한다.
    resume_file = data_dir / "state" / f"resume-{key}.txt"
    since, cap, tries = _read_resume(resume_file, now().date())
    if cap:
        tries += 1  # 실행이 없던 날은 세지 않는다. 그래야 첫 수집과 첫 정기 실행 사이가 길어도 한 번은 이어 본다.
        if tries > RESUME_TRIES:
            # 같은 글이나 쪽이 계속 실패하면 표시가 남아 실행마다 쪽을 넘긴다. 요청이 늘지 않게 지우고 알린다.
            resume_file.unlink()
            cap = tries = 0
            result["error"] = (
                f"이어 보기를 {RESUME_TRIES}번 해도 끝나지 않아 지웠다. 계속 실패하는 글이나 쪽이 있는지 보고, "
                f"다시 보려면 빈 {resume_file}을 만들고 돌린다"
            )
            notes.append(result["error"])  # 같은 실행의 뒤 오류가 error를 덮어도 남게
    stuck = early = False  # 이번 실행에서 목록 한 쪽을 못 받았나, 날짜를 모르는 새 글 때문에 쪽 넘기기를 일찍 멈췄나

    def day(no):
        return _day(no, rss, rows, now)

    def is_new(no):
        """원본 폴더에 없고, 고정글이거나 시작일 이후 글이다. 날짜를 모르는 일반글도 받는다(10/15 정함)."""
        return _folder(no) not in known and (rows.get(no, {}).get("pinned") or day(no) is None or day(no) >= start)

    n = 1
    while True:
        url = _page_url(board, n)
        try:
            found = ENGINES[engine].parse_list(_save_list(fetcher, url, lists, now, f"p{n}.html"), url)
        except ValueError as e:
            if n == 1 and engine != "boardv2":
                raise
            # 2쪽부터는 목록 끝일 수 있다(글 행이 없는 쪽, 404). board-v2는 목록을 못 읽어도 RSS로 새 글을 고른다.
            then = "RSS로만 새 글을 골랐다" if n == 1 else "목록 끝으로 봤다"
            notes.append(f"{n}쪽 목록을 읽지 못해 {then}: {e}")
            break
        except (SkipHost, httpx.HTTPError) as e:
            if n == 1 and engine != "boardv2":
                raise
            # 연결 오류·5xx: 앞 쪽까지의 글은 받고, 다음 실행이 이어 보게 표시한다.
            stuck = True
            result["error"] = f"{n}쪽 목록을 받지 못해 다음 실행에서 이어 본다: {e}"
            break
        fresh = [p["no"] for p in found if not p["pinned"] and p["no"] not in rows]  # 이 쪽에 처음 나온 일반글
        for p in found:
            old = rows.setdefault(p["no"], {**p, "page": n})  # page: 처음 나온 쪽
            old["pinned"] |= p["pinned"]
            # 본교 고정 행에는 날짜·분류가 없어 같은 글의 일반 행에서 채운다.
            old["list_date"] = old["list_date"] or p["list_date"]
            old["label"] = old["label"] or p["label"]
        if not fresh:  # 고정글만 남은 끝 쪽, 쪽 번호를 무시하고 1쪽을 다시 주는 서버
            if n > 1:
                notes.append(f"{n}쪽에 처음 나온 일반글이 없어 목록 끝으로 봤다")
            break
        # 일반글이 모두 날짜를 아는 새 글일 때만 다음 쪽을 본다(4-1절). 날짜를 모르는 글은 받되 쪽은 넘기지 않는다(10/15 정함).
        if any(_folder(no) not in known and day(no) is None for no in fresh):
            notes.append(f"{n}쪽에 날짜를 모르는 일반글이 있어 다음 쪽을 보지 않았다")
            early = True
            break
        # 이어 보는 실행은 cap쪽까지 이미 받은 글이어도 넘긴다(날짜를 모르는 이미 받은 글도).
        if not all(
            (day(no) is None or day(no) >= start) if n <= cap and _folder(no) in known
            else day(no) is not None and day(no) >= start and _folder(no) not in known
            for no in fresh
        ):
            break
        if n >= max_pages:
            # 표시를 남겨도 다음 실행 역시 1쪽부터 이 상한까지만 보므로, 이어 보기를 남기지 않고 알리기만 한다.
            result["error"] = f"한 실행에 넘기는 쪽 수 상한 {max_pages}쪽에 닿아 멈췄다"
            break
        n += 1

    todo = [no for no in dict.fromkeys([*rss, *rows]) if is_new(no)]  # RSS 글을 먼저, 같은 글은 한 번만
    # 상세를 받기 전에 표시를 남긴다. 상세 단계가 끊겨도(연달아 실패, 429, 요청 수 상한, 쓰기 오류) 다음 실행이 받을 글이
    # 있던 가장 깊은 쪽까지 이어 본다. RSS에만 있는 글은 다음 실행의 RSS에 그대로 있다. 목록 한 쪽을 못 받았으면 어디까지
    # 빠졌는지 모르므로 시작일까지 넘긴다(쪽 수 상한 안에서).
    mark = math.inf if stuck else max(cap, *(rows[no]["page"] for no in todo if no in rows), 0)
    if mark:
        _write_resume(resume_file, since, mark, tries)
    skipped = _save_posts(todo, engine, fetcher, raw, rows, rss, now, result)
    # 연결 오류·5xx로 건너뛴 2쪽 이상 글의 가장 깊은 쪽. 다음 실행이 거기까지 한 번 더 본다(1쪽은 늘 본다).
    # RSS에만 있는 글(page 0)은 다음 실행의 RSS에서 다시 본다.
    retry = max((p for no in skipped if (p := rows.get(no, {}).get("page", 0)) > 1), default=0)
    # 끝까지 왔다. 못 받은 쪽이 있거나, 건너뛴 글이 있거나, 이어 보는 실행이 날짜를 모르는 새 글 때문에 cap쪽 전에
    # 멈췄으면 표시를 남기고, 아니면 지운다(시작일 전 글, 목록 끝, 쪽 수 상한). 계속 남으면 RESUME_TRIES 뒤에 위에서 지운다.
    keep = math.inf if stuck else max(retry, cap if early and n < cap else 0)
    if keep:
        _write_resume(resume_file, since, keep, tries)
    else:
        resume_file.unlink(missing_ok=True)


def _collect_test_board(board, fetcher, data_dir, now, max_pages, result):
    """작년 9~10월 시험 데이터(4-4절)를 test-raw/<key>/에, 목록·RSS 원본은 test-lists/<key>/에 저장한다.

    목록을 1쪽부터 넘기다 게시일이 기간 앞인 일반글이 나오면 멈추고, 게시일이 기간 안인 글의 상세만 받는다. board-v2는
    RSS가 그 기간까지 가지 않아 목록을 넘기고, 목록에 날짜가 없는 교양대는 RSS 날짜로 고른다. 고정글도 날짜로 고른다.
    날짜를 모르는 글은 받지 않는다. 평소 원본(raw)에 있는 글은 다시 요청하지 않고(DEC-097) 복사한다. 이어 보기 표시는
    쓰지 않는다. 한 번만 돌리는 실행이라 기간 글이 빠졌을 수 있으면(목록이 기간 앞까지 가지 않음, 상세 실패) error로 알린다.
    다시 돌리면 나아지는 게시판(목록·상세를 받지 못함)만 --boards로 다시 돌린다. 목록은 1쪽부터 다시 넘기고 받은 상세는
    요청하지 않는다. 쪽 수 상한·날짜 모름·목록 끝은 다시 돌려도 같으니 목록 원본을 먼저 본다.
    """
    key, engine, notes = board["key"], board["engine"], result["notes"]
    if board["template"] == "specbbs":
        notes.append("건너뜀: 목요특강·교내행사 목록은 아직 읽지 못한다")
        return
    raw, lists = data_dir / "test-raw" / key, data_dir / "test-lists" / key
    known = {p.parent.name for p in raw.glob("*/meta.json")}
    in_raw = {p.parent.name for p in (data_dir / "raw" / key).glob("*/meta.json")}
    first, last = TEST_DATA
    rss = {}
    if engine == "boardv2":
        url = board["list_url"] + "rss"
        try:
            rss = {p["no"]: p for p in boardv2.parse_rss(_save_list(fetcher, url, lists, now, "rss.xml"), url)}
        except ValueError as e:  # RSS 날짜는 목록에 날짜가 없는 교양대만 쓴다. 다른 곳은 목록 날짜로 고른다.
            notes.append(f"RSS를 읽지 못해 목록 날짜로만 고른다: {e}")
    rows = {}
    crossed = False  # 기간 앞 일반글을 봤나. 못 보고 멈췄으면 기간 글이 빠졌을 수 있다.
    n = 1
    while True:
        url = _page_url(board, n)
        try:
            found = ENGINES[engine].parse_list(_save_list(fetcher, url, lists, now, f"p{n}.html"), url)
        except ValueError as e:
            if n == 1:  # RSS는 기간까지 가지 않으므로 board-v2도 1쪽을 못 읽으면 실패다.
                raise
            notes.append(f"{n}쪽 목록을 읽지 못해 목록 끝으로 봤다: {e}")
            break
        except (SkipHost, httpx.HTTPError) as e:
            if n == 1:
                raise
            result["error"] = f"{n}쪽 목록을 받지 못했다. 다시 돌리면 1쪽부터 다시 넘긴다: {e}"
            break
        fresh = [p["no"] for p in found if not p["pinned"] and p["no"] not in rows]
        for p in found:
            old = rows.setdefault(p["no"], dict(p))
            old["pinned"] |= p["pinned"]
            old["list_date"] = old["list_date"] or p["list_date"]
            old["label"] = old["label"] or p["label"]
        if not fresh:
            if n > 1:
                notes.append(f"{n}쪽에 처음 나온 일반글이 없어 목록 끝으로 봤다")
            break
        days = [_day(no, rss, rows, now) for no in fresh]
        if all(d is None for d in days):
            # 더 넘겨도 받을 글을 고르지 못하고 요청만 쓴다(2026-10-15-collect-unknown-date-and-names.md 버린 안).
            result["error"] = f"{n}쪽 일반글의 날짜를 하나도 몰라 다음 쪽을 보지 않았다"
            break
        # 날짜를 모르는 글이 섞여 있는 것은 멈출 근거가 아니다. 날짜를 아는 글로 판단한다.
        if any(d is not None and d < first for d in days):
            crossed = True
            notes.append(f"{n}쪽에서 기간 앞 글이 나와 멈췄다")
            break
        if n >= max_pages:
            result["error"] = f"한 실행에 넘기는 쪽 수 상한 {max_pages}쪽에 닿아 멈췄다"
            break
        n += 1
    if not crossed and n > 1 and not result["error"]:
        # 깊은 쪽이 잠깐 404·점검 중이었을 수 있다. 게시판 글이 기간보다 짧으면 거짓 경보이니 목록 원본을 본다.
        result["error"] = f"{first} 이전 글을 보기 전에 {n}쪽에서 목록이 끝났다. 기간 글이 빠졌을 수 있다"

    period = [
        no for no in dict.fromkeys([*rss, *rows])
        if (d := _day(no, rss, rows, now)) is not None and first <= d <= last and _folder(no) not in known
    ]
    copied = [no for no in period if _folder(no) in in_raw]
    for no in copied:  # 오래 고정된 글. 상세에서 읽은 게시일로 거르는 일은 가공 단계가 한다.
        _copy_post(data_dir / "raw" / key / _folder(no), raw / _folder(no))
        result["new"] += 1
    if copied:
        notes.append(f"평소 원본(raw)에서 요청 없이 복사한 글: {', '.join(copied)}")
    todo = [no for no in period if _folder(no) not in in_raw]
    if skipped := _save_posts(todo, engine, fetcher, raw, rows, rss, now, result):
        result["error"] = result["error"] or f"상세 {len(skipped)}건을 받지 못했다(notes). 이 게시판을 다시 돌린다"


def _copy_post(src, dst):
    """평소 원본의 글 폴더(detail.html, files/, meta.json)를 복사한다. meta.json은 _save_post처럼 다 쓴 뒤 바꿔 넣는다."""
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("meta.json", "meta.json.tmp"), dirs_exist_ok=True)
    shutil.copyfile(src / "meta.json", dst / "meta.json.tmp")
    (dst / "meta.json.tmp").replace(dst / "meta.json")


def _save_posts(todo, engine, fetcher, raw, rows, rss, now, result):
    """todo의 상세를 차례로 받아 raw/<글 폴더>에 저장하고, 연결 오류·5xx로 건너뛴 글번호 목록을 돌려준다.

    한 번은 그 글만 깨졌을 수 있어 건너뛴다. 연달아 두 번이면 서버가 힘든 것으로 보고 남은 상세를 멈춘다(그대로 낸다).
    """
    rule = lincrise.POST_ID if engine == "lincrise" else POST_NO
    failed = False  # 바로 앞 상세가 연결 오류·5xx였나
    skipped = []
    for no in todo:
        if not rule.fullmatch(no):
            result["notes"].append("글번호 모양이 달라 건너뛴 글이 있다")
            continue
        try:
            _save_post(fetcher, raw / _folder(no), no, rows.get(no, {}), rss.get(no), now, result)
            failed = False
        except httpx.HTTPError as e:
            if failed:
                raise
            failed = True
            skipped.append(no)
            result["notes"].append(f"{no}번 상세를 받지 못했다: {e}")
    return skipped


def _save_post(fetcher, folder, no, row, rss_post, now, result):
    """글 하나의 상세를 받아 folder에 detail.html과 meta.json을 쓴다.

    그 글만의 실패(4xx, 리다이렉트 고리, 이동한 다른 호스트의 403·TLS 실패)는 메모만 남긴다. 그 글이 1쪽이나 RSS에
    남아 있으면 다음 실행에서 다시 본다(깊은 쪽의 글은 이어 보는 실행이 아니면 다시 보지 않는다).
    게시판 호스트가 멈췄으면(SkipHost) 연결 오류·5xx(httpx.HTTPError)와 함께 그대로 낸다. 부르는 쪽이 정한다.
    """
    url = rss_post["url"] if rss_post else row["url"]  # 원문 주소는 목록이 준 것을 쓴다(리다이렉트 끝 주소가 아니라).
    meta = {
        "no": no,
        "url": url,
        "fetched_at": now().isoformat(timespec="seconds"),
        "pinned": row.get("pinned", False),
        "label": row.get("label"),
        "list_date": row["list_date"].isoformat() if row.get("list_date") else None,
    }
    if rss_post:
        meta["rss_posted"] = rss_post["posted"].isoformat()  # board-v2 게시일(ETL-035)
    if row.get("mirror_of"):
        meta["mirror_of"] = row["mirror_of"]
    content = None
    if url is not None:  # cms 미러 글은 상세를 받지 않고 본교 글번호만 남긴다(6-4절).
        try:
            r = _get(fetcher, url)
        except ValueError as e:
            result["notes"].append(f"{no}번 상세를 받지 못했다: {e}")
            return
        if r is None:
            # robots.txt 금지, 학교 밖·로그인 호스트나 풀 수 없는 주소로 이동. 다시 해도 같으므로 받은 글로 두고 다시
            # 요청하지 않는다. 자세한 이유는 실행 기록의 refused에 있다.
            meta["skipped"] = "요청하지 않거나 풀 수 없는 주소(robots.txt, 학교 밖·로그인 호스트, mailto: 같은 이동)"
            result["notes"].append(f"{no}번 상세는 요청하지 않는 주소라 meta.json만 남겼다")
        else:
            content = r.content
            if r.url != httpx.URL(url):
                # 로그인·오류 쪽으로 이동했을 수 있다. 다시 받지 않으므로 가공 단계가 보도록 끝 주소를 남긴다.
                meta["final_url"] = str(r.url)
                result["notes"].append(f"{no}번 상세가 다른 주소로 이동했다")
    folder.mkdir(parents=True, exist_ok=True)
    if content is not None:
        (folder / "detail.html").write_bytes(content)
    # 다 쓴 뒤 바꿔 넣는다. 쓰다 끊긴 meta.json이 "받은 글"로 남으면 그 글을 다시 받지 못한다.
    tmp = folder / "meta.json.tmp"
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(folder / "meta.json")
    result["new"] += 1


def _read_resume(path, today):
    """이어 보기 표시 (처음 남긴 날, 이미 받은 글이 나와도 넘길 마지막 쪽, 이어 본 횟수). 표시가 없으면 (today, 0, 0).

    내용은 '2026-10-15 3 0' 모양이고, 쪽 자리의 '*'는 시작일까지다. 날짜는 사람이 보라고 남긴다. 사람이 만든 빈 파일,
    BOM이 붙은 파일, 열 수 없는 파일처럼 읽지 못하면 (today, 시작일까지, 0)으로 본다. 게시판이 계속 실패하지 않게 한다.
    """
    if not path.exists():
        return today, 0, 0
    try:
        since, cap, tries = path.read_text(encoding="utf-8-sig").split()
        return date.fromisoformat(since), math.inf if cap == "*" else int(cap), int(tries)
    except (ValueError, OSError):  # 줄 모양이 다름, 날짜·숫자가 아님, UTF-8이 아님, 폴더이거나 잠김
        return today, math.inf, 0


def _write_resume(path, since, cap, tries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{since} {'*' if cap == math.inf else cap} {tries}\n", encoding="utf-8")


def _day(no, rss, rows, now):
    """새 글 판단에 쓰는 게시일. 없거나 2000년~내년 밖이면(0001-01-01 같은 값) None(모름)."""
    d = rss[no]["posted"].date() if no in rss else rows[no]["list_date"]
    return d if d and date(2000, 1, 1) <= d <= date(now().year + 1, 12, 31) else None


def _page_url(board, n):
    """목록 n쪽의 주소. 1쪽은 list_url 그대로다."""
    return board["list_url"] + ("" if n == 1 else PAGE[board["engine"]].format(n=n, n0=n - 1, offset=10 * (n - 1)))


def _folder(no):
    """글번호의 폴더 이름. Windows는 대소문자를 구분하지 않으므로 rise 글번호의 대문자는 '_'+소문자로 바꾼다.

    그래야 대소문자만 다른 두 글이 한 폴더가 되어 뒤의 글이 "이미 받은 글"로 빠지지 않는다.
    """
    return re.sub("[A-Z]", lambda m: "_" + m[0].lower(), no)


def _save_list(fetcher, url, folder, now, suffix):
    """목록·RSS를 받아 lists/<key>/<받은 시각>-<suffix>로 저장하고 본문을 돌려준다.

    읽기 전에 저장한다. 그래야 모양이 바뀌어 못 읽었을 때 원본을 보고 고칠 수 있다.
    한 실행에서 여러 쪽을 받으므로 이름 끝에 쪽 번호(p1, p2)나 rss를 붙인다.
    그 쪽만의 일(요청하지 않는 주소, _get의 ValueError)이면 ValueError.
    """
    r = _get(fetcher, url)
    if r is None:
        raise ValueError(f"요청하지 않거나 풀 수 없는 주소(robots.txt, 학교 밖·로그인 호스트, mailto: 같은 이동): {url}")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{now():%Y%m%d-%H%M%S}-{suffix}").write_bytes(r.content)
    return r.content


def _get(fetcher, url):
    """url의 200 응답, 요청하지 않거나 풀 수 없는 주소면(robots.txt, 학교 밖·로그인 호스트나 mailto: 같은 곳으로 이동) None.

    그 주소만의 일(4xx, 리다이렉트 고리, 이동한 다른 호스트의 403·TLS 실패, 크기 상한을 넘는 응답)이면 ValueError다.
    게시판 호스트 자신의 403·TLS 실패(SkipHost), 연결 오류, 다시 보내도 5xx(httpx.HTTPError)는 그대로 낸다.
    """
    try:
        r = fetcher.get(url)
    except httpx.TooManyRedirects as e:
        raise ValueError(str(e)) from e
    except SkipHost as e:
        # 게시판 호스트가 앞 실행에서 멈췄으면 목록 1쪽에서 이미 실패했다. 그래서 여기서는 이번 실행에 멈춘 호스트만 본다.
        if httpx.URL(url).host in fetcher.skipped:
            raise
        raise ValueError(str(e)) from e
    if r is None:
        return None
    if r.status_code >= 500:
        raise httpx.HTTPStatusError(f"응답 {r.status_code}: {url}", request=r.request, response=r)
    if r.status_code != 200:
        raise ValueError(f"응답 {r.status_code}: {url}")
    return r
