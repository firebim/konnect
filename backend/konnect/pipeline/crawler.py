"""새 파이프라인 ① 크롤러. 켜진 게시판마다 새 글만 받아 원본 폴더에 저장한다.

    켜진 게시판마다: (board-v2는 RSS) + 목록 1쪽 → 원본에 없는 글만 상세 저장 → 포스터·첨부 받기

기존 수집(konnect.crawler.collect)과 다른 점: 목록은 1쪽만 본다(하루 두 번 돌면 새 글은 1쪽 안에 있다). 그래서
쪽 넘기기와 이어 보기가 없다. board-v2 목록 1쪽(고정글 확인용)과 60일 동안 새 글이 없는 게시판은 그날 첫 실행에만 본다.
재료는 기존 것을 그대로 쓴다: 게시판 목록(boards.yaml), 사이트 읽기(engines), 학교 사이트 예절(fetch.Fetcher),
저장 모양(collect의 _save_post·_save_list, 원본 위치 검사), 포스터·첨부 받기(files.download_images).
저장 모양이 같아 기존 가공도 이 원본을 읽는다.

backend 폴더에서 `uv run --env-file ../.env python -m konnect.pipeline.crawler`
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from konnect.crawler.boards import load_boards
from konnect.crawler.collect import (
    BOARD_ERRORS, ENGINES, _day, _folder, _save_list, _save_posts, check_data_dir,
)
from konnect.crawler.engines import boardv2
from konnect.crawler.fetch import KST, Fetcher, StopCrawl
from konnect.crawler.files import download_images
from konnect.crawler.run import MAX_SECONDS, _lock

# 이 날수 안에 게시된 일반글만 새 글로 받는다. 고정글은 날짜와 관계없이 받는다. 평일 하루 두 번 돌면 새 글은 늘 이 안에
# 있고, 30일은 발표 시연 때 화면이 비지 않도록 처음 채울 데이터의 기준이다(10/25 사용자 정함).
WINDOW_DAYS = 30
QUIET_DAYS = 60  # 받은 글 가운데 가장 늦은 게시일이 이보다 오래된 게시판은 그날 첫 실행에만 본다.
DAY_FILE = "pipeline-crawl-day.txt"  # state/에 마지막으로 끝까지 돈 날을 적는다. 오늘이 아니면 그날 첫 실행이다.


def crawl(boards, fetcher, data_dir, now=lambda: datetime.now(KST)):
    """켜진 boards의 새 글을 받는다. {boards: 게시판별 결과, new: [(게시판 key, 글 폴더)], images, reason}을 돌려준다.

    new는 이번에 meta.json을 남긴 글이다. 다음 단계(중복 제거·정제)는 이 글만 다룬다. 한 게시판의 실패는 그 게시판만
    실패로 두고 다음으로 간다. 전체 멈춤(429, 차단 안내, 403 호스트 3곳 등)이나 원본 폴더 쓰기 오류면 거기서 끝낸다.
    """
    data_dir = Path(data_dir)
    today = now().date()
    day_file = data_dir / "state" / DAY_FILE
    first = not day_file.exists() or day_file.read_text(encoding="utf-8").strip() != str(today)
    got = {"boards": [], "new": [], "images": None, "reason": None}
    try:
        check_data_dir(data_dir)
        for board in boards:
            if not board["enabled"] or board["template"] == "specbbs":  # 목요특강·교내행사는 목록을 아직 읽지 못한다
                continue
            result = {"key": board["key"], "new": 0, "notes": [], "error": None}
            got["boards"].append(result)
            try:
                got["new"] += [(board["key"], f) for f in _board(board, fetcher, data_dir, today, first, now, result)]
            except BOARD_ERRORS as e:
                result["error"] = str(e)
        got["images"], got["reason"] = download_images(boards, fetcher, data_dir)
    except (StopCrawl, OSError) as e:
        got["reason"] = str(e) if isinstance(e, StopCrawl) else f"원본 폴더에 쓰지 못했다: {e}"
    if got["reason"] is None:
        day_file.parent.mkdir(parents=True, exist_ok=True)
        day_file.write_text(f"{today}\n", encoding="utf-8")
    return got


def _board(board, fetcher, data_dir, today, first, now, result):
    """게시판 하나의 새 글을 받고, 이번에 새로 남긴 글 폴더 목록을 돌려준다."""
    key, engine = board["key"], board["engine"]
    raw, lists = data_dir / "raw" / key, data_dir / "lists" / key
    known = {p.parent.name for p in raw.glob("*/meta.json")}  # meta.json을 마지막에 쓰므로 이것이 있으면 다 받은 글이다
    if not first and _quiet(raw, today):
        result["notes"].append(f"{QUIET_DAYS}일 동안 새 글이 없어 오늘 첫 실행에만 본다")
        return []
    rss, rows = {}, {}
    if engine == "boardv2":
        url = board["list_url"] + "rss"
        rss = {p["no"]: p for p in boardv2.parse_rss(_save_list(fetcher, url, lists, now, "rss.xml"), url)}
    if engine != "boardv2" or first:
        url = board["list_url"]
        try:
            rows = {p["no"]: p for p in ENGINES[engine].parse_list(_save_list(fetcher, url, lists, now, "p1.html"), url)}
        except ValueError as e:
            if engine != "boardv2":
                raise
            result["notes"].append(f"목록을 읽지 못해 RSS로만 새 글을 골랐다: {e}")
    since = today - timedelta(days=WINDOW_DAYS)

    def new(no):
        day = _day(no, rss, rows, now)
        return _folder(no) not in known and (rows.get(no, {}).get("pinned") or day is None or day >= since)

    todo = [no for no in dict.fromkeys([*rss, *rows]) if new(no)]  # RSS 글을 먼저, 같은 글은 한 번만
    _save_posts(todo, engine, fetcher, raw, rows, rss, now, result)
    return [f for f in map(_folder, todo) if f not in known and (raw / f / "meta.json").exists()]


def _quiet(raw, today):
    """받은 글 가운데 가장 늦은 게시일(RSS 시각·목록 날짜)이 QUIET_DAYS보다 오래됐거나 날짜를 아는 글이 없는가."""
    days = []
    for path in raw.glob("*/meta.json"):
        try:
            meta = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if day := (meta.get("rss_posted") or "")[:10] or meta.get("list_date"):
            days.append(day)
    return not days or max(days) < str(today - timedelta(days=QUIET_DAYS))


def main():
    data_dir, contact = os.environ.get("KONNECT_DATA_DIR"), os.environ.get("CRAWLER_CONTACT")
    if not (data_dir and contact):
        print("KONNECT_DATA_DIR·CRAWLER_CONTACT가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.")
        return 1
    data_dir = Path(data_dir)
    lock, reason = _lock(data_dir / "state" / "run.lock")  # 기존 실행과 같은 잠금. 둘이 함께 돌지 않는다
    if not lock:
        print(f"멈춤: {reason}")
        return 1
    started = datetime.now(KST)
    with lock:
        fetcher = Fetcher(contact, data_dir / "state", limit=500, max_seconds=MAX_SECONDS)
        with fetcher.client:
            got = crawl([b for b in load_boards() if b["enabled"]], fetcher, data_dir)
        log = {"started_at": started.isoformat(timespec="seconds"), "requests": fetcher.count, **got,
               "skipped_hosts": fetcher.skipped, "refused": fetcher.refused}
    logs = data_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / f"pipeline-crawl-{started:%Y%m%d-%H%M%S}.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    failed = [b["key"] for b in got["boards"] if b["error"]]
    print(f"새 글 {len(got['new'])}건, 요청 {fetcher.count}건, 실패 게시판 {failed or '없음'}, 멈춤 {got['reason'] or '없음'}")
    return 1 if got["reason"] or failed else 0


if __name__ == "__main__":
    sys.exit(main())
