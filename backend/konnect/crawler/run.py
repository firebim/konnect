"""작업 스케줄러가 실행하는 수집 진입점(collect 명세 2, 4-2, 9절).

`python -m konnect.crawler.run --boards <키,...>`로 고른 게시판만 수집한다. 가공·적재와 다른 옵션은 아직 없다.
잠금 파일로 동시 실행을 막고(ETL-048), 실행마다 `<KONNECT_DATA_DIR>/logs/`에 JSON 기록을 남긴다(9절).
정상이면 0, 멈춤·실패면 1을 돌려주고 이유를 화면에 쓴다. 알림 수단은 아직 없다(13절 열린 질문).
"""

import argparse
import json
import os
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path

from konnect.crawler.boards import load_boards
from konnect.crawler.collect import check_data_dir, collect
from konnect.crawler.fetch import KST, Fetcher, StopCrawl

if os.name == "nt":
    import msvcrt  # 개발 PC와 서버(Windows)
else:
    import fcntl  # CI(Linux)

FIRST_DAYS = 60  # 첫 수집 범위(4-4절)
# 실행 시간 상한. 하루 4번(7·12·17·22시) 중 가장 짧은 간격이 5시간이다. 평소 실행은 요청 500건 상한이라 30분 안팎이다.
MAX_SECONDS = 2 * 3600


def main(argv=None, now=lambda: datetime.now(KST), **fetch_options):
    """fetch_options: 시험에서 Fetcher에 넘기는 가짜 transport·clock·sleep."""
    parser = argparse.ArgumentParser(prog="python -m konnect.crawler.run", description="학교 공지 원본을 수집한다.")
    parser.add_argument("--boards", required=True, help="수집할 게시판 key를 쉼표로 나눠 쓴다(boards.yaml)")
    args = parser.parse_args(argv)
    data_dir, contact = os.environ.get("KONNECT_DATA_DIR"), os.environ.get("CRAWLER_CONTACT")
    if not data_dir or not contact:
        print("KONNECT_DATA_DIR와 CRAWLER_CONTACT가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.")
        return 1
    boards = {b["key"]: b for b in load_boards()}
    keys = list(dict.fromkeys(k.strip() for k in args.boards.split(",")))
    if bad := [k for k in keys if not boards.get(k, {}).get("enabled")]:
        print(f"boards.yaml에 없거나 끈(enabled: false) 게시판: {', '.join(bad)}")
        return 1
    data_dir = Path(data_dir)
    try:
        check_data_dir(data_dir)  # 기록도 원본 폴더에 쓰므로 잠금·기록보다 먼저 본다.
    except StopCrawl as e:
        print(e)
        return 1

    started = now()
    # 칸 이름은 적재 때 넣을 crawl_runs 표(8절)를 따른다. status는 ok(정상)·stopped(멈춤)·failed(실패)다.
    log = {"started_at": started.isoformat(timespec="seconds"), "status": "stopped", "reason": None}
    lock, log["reason"] = _lock(data_dir / "state" / "run.lock")
    if lock:
        with lock:  # 닫으면 잠금이 풀린다.
            try:
                _collect(log, [boards[k] for k in keys], data_dir, contact, now, fetch_options)
            except Exception:  # 작업 스케줄러는 화면 출력을 남기지 않으므로 코드 실수도 기록에 남긴다.
                log.update(status="failed", reason="뜻밖의 오류\n" + traceback.format_exc())
    log["finished_at"] = now().isoformat(timespec="seconds")

    path = data_dir / "logs" / f"{started:%Y%m%d-%H%M%S}.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        path = None
        print(f"실행 기록을 쓰지 못했다: {e}")
    results = log.get("boards")
    new = "모름" if results is None else f"{sum(b['new'] for b in results)}건"
    print(
        f"수집 {log['status']}: 새 글 {new}, 요청 {log.get('requests', 0)}건, "
        f"요청하지 않은 주소 {len(log.get('refused', []))}건, 기록 {path}"
    )
    errors = [f"{b['key']}: {b['error']}" for b in results or [] if b["error"]]
    stops = [f"멈춘 호스트: {name}" for name in log.get("stop_403", [])]
    for why in [log["reason"], *errors, *log.get("skipped_hosts", {}).values(), *stops]:
        if why:
            print(why)
    return 0 if log["status"] == "ok" and path else 1


def _lock(path):
    """(잠근 파일, None) 또는 (None, 이유). 파일을 닫으면 잠금이 풀린다.

    운영체제의 파일 잠금이라 강제 종료나 전원 꺼짐으로 실행이 끝나도 남지 않는다. 그래서 파일은 지우지 않는다.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        f = path.open("a")
    except OSError as e:
        return None, f"state 폴더에 쓰지 못한다: {e}"
    try:
        if os.name == "nt":
            f.seek(0)  # 모든 실행이 같은 첫 바이트를 잠그게 한다(파일 끝을 넘어도 잠글 수 있다).
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None, f"앞 실행이 아직 돌고 있다(잠금 파일 {path})"
    try:
        # state에 새 파일을 만들 수 있는지 본다. 못 만들면 429 같은 멈춤이 다음 실행에 남지 않는다. 잠금 파일은 이미
        # 있을 수 있어서 그것을 연 것만으로는 모른다. 잠근 뒤에 해서 두 실행이 같은 시험 파일을 다투지 않게 한다.
        probe = path.with_name("write-test.tmp")
        probe.touch()
        probe.unlink()
    except OSError as e:
        f.close()
        return None, f"state 폴더에 쓰지 못한다: {e}"
    return f, None


def _collect(log, boards, data_dir, contact, now, fetch_options):
    # 한 실행에 Fetcher는 하나다. 간격·요청 수·403 호스트 수가 Fetcher 안에 있다.
    fetcher = Fetcher(contact, data_dir / "state", today=lambda: now().date(), max_seconds=MAX_SECONDS, **fetch_options)
    try:
        with fetcher.client:
            # ponytail: 시작일을 실행마다 '오늘에서 60일 전'으로 둔다. `--first`가 state에 시작일을 적으면 그것을 읽는다.
            results, reason = collect(boards, fetcher, data_dir, (now() - timedelta(days=FIRST_DAYS)).date(), now=now)
    finally:  # 뜻밖의 오류로 끝나도 요청 수와 건너뛴 호스트는 남긴다.
        log.update(requests=fetcher.count, skipped_hosts=fetcher.skipped, refused=fetcher.refused)
    # 이동한 다른 호스트의 403은 게시판 error가 아니라 notes에만 남는다. 이번 실행의 것은 fetcher.skipped로, 앞 실행이
    # 남긴 것은 상태 파일로 실패를 알린다. 사람이 원인을 보고 파일을 지울 때까지 실행마다 알린다(4-2절).
    stops = sorted(p.name for p in (data_dir / "state").glob("stop-403-*.txt"))
    failed = fetcher.skipped or stops or any(r["error"] for r in results)
    log.update(status="stopped" if reason else "failed" if failed else "ok", reason=reason, boards=results, stop_403=stops)


if __name__ == "__main__":
    sys.exit(main())
