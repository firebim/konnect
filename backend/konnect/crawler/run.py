"""작업 스케줄러가 실행하는 수집 진입점(collect 명세 2, 4-2, 9절).

`python -m konnect.crawler.run`은 켜진 게시판 모두를 수집 → 가공 → 적재한다(2절, 작업 스케줄러가 부른다). 가공·적재는
수집이 멈추거나 실패해도 돈다(학교 사이트에 요청하지 않는다). `--boards <키,...>`는 고른 게시판만, `--step`은 한 단계만이다.
`--step collect`는 새 글 상세 다음에 그 게시판들의 저장된 원본에서 이미지(포스터)를 받는다(4-3절). `--first`를 더하면 첫 수집(4-4절),
`--test-data`를 더하면 작년 9~10월 시험 데이터(4-4절)다. `--step process`는 받은 원본을 읽어 개인정보를 가린 결과를
`processed/`에 쓰고, 받은 포스터의 글자를 읽고, 가린 글을 AI로 보내 추출한다(가공 6-1~6-3, 6-6절, 학교 사이트에 요청하지
않는다). `--step process --test-data`는 시험 데이터(`test-raw/`)를 `test-processed/`에 가공한다(작업 목록 P7).
`--step load`는 가공 결과를 `DATABASE_URL`의 공지 테이블에 넣는다(8절, 작업 목록 P9). 시험 데이터는 넣지 않는다.
`--first`·`--test-data`는 `--step` 없이도 수집만 한다.
수집·가공·적재는 같은 잠금 파일로 동시 실행을 막고(ETL-048), 실행마다 `<KONNECT_DATA_DIR>/logs/`에 JSON 기록을 남긴다(9절).
정상이면 0, 멈춤·실패면 1을 돌려주고 이유를 화면에 쓴다. 알림 수단은 아직 없다(13절 열린 질문).
"""

import argparse
import json
import os
import sys
import time
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path

from konnect.core import db
from konnect.crawler import alert
from konnect.crawler.boards import load_boards
from konnect.crawler.collect import MAX_PAGES, check_data_dir, collect
from konnect.crawler.fetch import KST, Fetcher, StopCrawl
from konnect.crawler.files import download_images
from konnect.crawler.load import load
from konnect.crawler.mask import write_processed
from konnect.crawler.process import process
from konnect.extract.facts import extract
from konnect.extract.ocr import read_posters

if os.name == "nt":
    import msvcrt  # 개발 PC와 서버(Windows)
else:
    import fcntl  # CI(Linux)

FIRST_DAYS = 60  # 첫 수집 범위(4-4절)
# 실행 시간 상한. 하루 4번(7·12·17·22시) 중 가장 짧은 간격이 5시간이다. 평소 실행은 요청 500건 상한이라 30분 안팎이다.
MAX_SECONDS = 2 * 3600
# 첫 수집은 요청 약 1,150건(4-4절)이라 상한을 4,000건(4-2절)으로 올린다. 시간은 4,000건 × 3초가 들어가게,
# 쪽 수는 경영대(정찰 18쪽, 시험 19쪽)에 여유를 두게 키운다.
FIRST = (4000, 4 * 3600, 40)  # 요청 수, 실행 시간(초), 쪽 수 상한
# 시험 데이터는 1년 전까지 목록을 넘겨 요청 약 1,650건(목록 약 750쪽, 상세 약 850건)으로 어림한다. 요청 수 상한은
# 첫 수집과 같고(4-2절), 쪽 수는 경영대(60일에 19쪽이라 2025-08-31까지 약 130쪽)에 여유를 둔다.
TEST = (4000, 4 * 3600, 200)
# 가공 한 실행의 시간 상한. 포스터 글자 읽기(P8, 장당 13~36초)와 AI 추출(P6)은 이 안에서 남은 시간만 쓰고 나머지는 다음
# 실행에 넘긴다. 수집(MAX_SECONDS)과 이어 돌아도 정기 실행의 가장 짧은 간격(5시간) 안에 끝나, 잠금 파일로 다음 실행을
# 막지 않게 한다.
PROCESS_SECONDS = 3600
OCR_SECONDS = 1800  # 포스터 글자 읽기가 먼저 쓰는 시간 상한. 남은 시간은 AI 추출이 쓴다(10/18 사용자 정함).
START_FILE = "start-date.txt"  # 첫 수집 범위의 시작일. --first가 처음 돌 때 적는다.
NEEDS = {  # 단계마다 .env에 있어야 하는 것
    "collect": ("KONNECT_DATA_DIR", "CRAWLER_CONTACT"), "process": ("KONNECT_DATA_DIR",), "load": ("KONNECT_DATA_DIR", "DATABASE_URL"),
}


def main(argv=None, now=lambda: datetime.now(KST), **fetch_options):
    """fetch_options: 시험에서 Fetcher에 넘기는 가짜 transport·clock·sleep."""
    parser = argparse.ArgumentParser(prog="python -m konnect.crawler.run", description="학교 공지 원본을 수집하고 읽는다.")
    parser.add_argument("--boards", help="게시판 key를 쉼표로 나눠 쓴다(boards.yaml). 없으면 켜진 게시판 모두다")
    parser.add_argument(
        "--step", choices=["collect", "process", "load"],
        help="한 단계만 돌린다. 없으면 수집 → 가공 → 적재를 잇는다(--first·--test-data는 수집만). process는 받은 원본을 "
        "읽어 가린 결과를 쓰고 학교 사이트에 요청하지 않는다. load는 가린 결과를 DB에 넣는다",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--first", action="store_true", help="첫 수집: 최근 60일과 고정공지, 시작일을 state에 적는다")
    mode.add_argument(
        "--test-data", action="store_true",
        help="작년 9~10월 시험 데이터를 test-raw에 받는다. --step process와 쓰면 test-processed에 가공한다",
    )
    args = parser.parse_args(argv)
    steps = [args.step] if args.step else ["collect"] if args.first or args.test_data else ["collect", "process", "load"]
    if args.first and steps != ["collect"]:
        parser.error("--first는 수집(--step collect)에만 쓴다")
    if args.test_data and "load" in steps:
        parser.error("시험 데이터는 적재하지 않는다(8-3절)")
    if (args.first or args.test_data) and "collect" in steps and args.boards is None:
        # 요청 4,000건 상한이라 빠뜨리면 끝난 게시판까지 다시 받는다(collect.md 다음 묶음).
        parser.error("--first·--test-data 수집은 --boards로 게시판을 고른다")
    # 가공·적재는 요청하지 않아 연락 메일이 없어도 된다. 이을 때는 수집 전에 모두 본다.
    if missing := [name for name in dict.fromkeys(n for step in steps for n in NEEDS[step]) if not os.environ.get(name)]:
        print(f"{'와 '.join(missing)}가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.")
        return 1
    boards = {b["key"]: b for b in load_boards()}
    if args.boards is None:
        keys = [k for k, b in boards.items() if b["enabled"]]
    else:
        keys = list(dict.fromkeys(k.strip() for k in args.boards.split(",")))
        if bad := [k for k in keys if not boards.get(k, {}).get("enabled")]:
            print(f"boards.yaml에 없거나 끈(enabled: false) 게시판: {', '.join(bad)}")
            return 1
    data_dir = Path(os.environ["KONNECT_DATA_DIR"])
    try:
        check_data_dir(data_dir)  # 기록도 원본 폴더에 쓰므로 잠금·기록보다 먼저 본다.
    except StopCrawl as e:
        print(e)
        return 1

    code, last, logs = 0, None, []
    for step in steps:
        if (started := now().replace(microsecond=0)) == last:  # 시작 초가 기록 파일 이름이고 crawl_runs 기본 키다
            time.sleep(1)
            started = now().replace(microsecond=0)
        last = started
        code = max(code, _step(step, started, args, boards, [boards[k] for k in keys], data_dir, now, fetch_options, logs))
    # 작업 스케줄러가 부르는 옵션 없는 실행만 팀 메일로 알린다. 손으로 돌리는 단계·게시판 실행은 보내지 않는다.
    if not (args.step or args.boards or args.first or args.test_data):
        alert.report(logs, data_dir / "state", now().date())
    return code


def _step(step, started, args, boards, chosen, data_dir, now, fetch_options, logs=None):
    """한 단계를 잠금 안에서 돌리고 실행 기록을 남긴다. 0 또는 1."""
    # 칸 이름은 적재 때 넣을 crawl_runs 표(8절)를 따른다. status는 ok(정상)·stopped(멈춤)·failed(실패)다.
    # step은 잠금에 막혀 단계를 시작하지 못한 실행도 어느 단계였는지 남긴다.
    log = {"started_at": started.isoformat(timespec="seconds"), "step": step, "status": "stopped", "reason": None}
    lock, log["reason"] = _lock(data_dir / "state" / "run.lock")
    if lock:
        with lock:  # 닫으면 잠금이 풀린다.
            try:
                if step == "process":
                    _process(log, chosen, data_dir, now, args.test_data)
                elif step == "load":
                    _load(log, boards, chosen, data_dir, now)
                else:
                    _collect(log, chosen, data_dir, os.environ["CRAWLER_CONTACT"], now, args, fetch_options)
            except Exception:  # 작업 스케줄러는 화면 출력을 남기지 않으므로 코드 실수도 기록에 남긴다.
                log.update(status="failed", reason="뜻밖의 오류\n" + traceback.format_exc())
    log["finished_at"] = now().isoformat(timespec="seconds")
    if logs is not None:  # 알림(alert.report)이 단계마다 본다
        logs.append(log)

    path = data_dir / "logs" / f"{started:%Y%m%d-%H%M%S}.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        path = None
        print(f"실행 기록을 쓰지 못했다: {e}")
    results = log.get("boards")
    if step == "process":
        counts = ("read", "date_unknown", "test_data", "test_period", "before_start", "skipped", "mirrors")
        n = {k: sum(b[k] for b in results or []) for k in counts}
        unknown = sum(len(b["template_unknown"]) for b in results or [])
        print(
            f"가공 {log['status']}: 읽은 글 {n['read']}건(처음 보는 템플릿 {unknown}건, 날짜 모름 {n['date_unknown']}건, "
            f"시험 데이터 표시 {n['test_data']}건 포함), 뺀 글(시험 기간 {n['test_period']}건, 시작일 전 "
            f"{n['before_start']}건), 읽지 않은 글(상세 없음 {n['skipped']}건, cms 미러 {n['mirrors']}건), 기록 {path}"
        )
        # 원본을 다시 받지 않으므로(DEC-097) 사람이 손대기 전까지 실행마다 실패한다. 할 일을 함께 쓴다. 처음 보는 템플릿이어도
        # 글은 남겨야 하므로(6-1절) 글을 통째로 빼는 "skipped"는 로그인 화면으로 이동한 글(notes)에만 안내한다.
        whys = [
            f"{b['key']}: 처음 보는 템플릿 {', '.join(b['template_unknown'])}. 템플릿을 고친다(collect.md 9번)"
            for b in results or [] if b["template_unknown"]
        ]
        whys += [f"{b['key']}: 읽지 못한 원본 {', '.join(b['unreadable'])}" for b in results or [] if b["unreadable"]]
        whys += [
            f"{b['key']}: 시험 데이터 글 {b['test_data_failed']}건을 읽지 못했다(처음 보는 템플릿이거나 원본이 깨짐). "
            "시험 글이라 글번호는 내지 않는다(DEC-021). 템플릿은 다른 글로 고친다"
            for b in results or [] if b["test_data_failed"]
        ]
        whys += [f"{b['key']}: {note}" for b in results or [] for note in b["notes"]]
        if ocr := log.get("ocr"):  # 글자는 쓰지 않고 수와 메모(게시판 key·글 폴더·파일 이름과 이유)만 쓴다
            print(
                f"포스터 글자 읽음 {ocr['read']}장, 글자 없음 {ocr['empty']}장, 실패 {ocr['failed']}장(이번에 포기 "
                f"{ocr['given_up']}장), 다음 실행에 남김 {ocr['left']}장"
            )
            whys += [ocr["error"], *ocr["notes"]]
        if facts := log.get("facts"):  # 글은 게시판 key·글번호와 오류 문장만 쓴다(본문·이름은 쓰지 않는다)
            print(
                f"AI 추출 부름 {facts['called']}건(응답 모델이 바뀌어 다시 부름 {facts['model_changed']}건 포함), 그대로 둠 "
                f"{facts['reused']}건, 보내지 않음 {facts['skipped']}건, 다음 실행에 남김 {facts['left']}건"
            )
            whys += [f"AI 추출 실패 {entry}" for entry in facts["failed"]]
            whys += [f"{where}: 가리기가 놓친 개인정보 모양이 있어 보내지 않았다. 가리기(P2)를 고친다" for where in facts["unmasked"]]
            if facts["test_data_failed"]:
                whys.append(f"시험 데이터 글 {facts['test_data_failed']}건을 AI로 추출하지 못했다(글번호는 내지 않는다, DEC-021)")
            if facts["test_data_unmasked"]:
                whys.append(
                    f"시험 데이터 글 {facts['test_data_unmasked']}건에 가리기가 놓친 개인정보 모양이 있어 보내지 않았다"
                    "(글번호는 내지 않는다, DEC-021). 가리기(P2)를 고친다"
                )
            whys.append(facts["note"])
    elif step == "load":
        whys = []
        if done := log.get("load"):  # 글은 게시판 key·글번호만 쓴다
            print(
                f"적재 {log['status']}: 공지 {done['notices']}건, 파일 {done['files']}줄, 추출 결과 {done['facts']}건, 넣지 "
                f"않은 글(가리기가 놓친 표시 {done['unmasked']}건, 로그인·오류 화면 {done['screens']}건, 가공 결과 없음 "
                f"{done['unprocessed']}건), 이미 넣었다가 숨긴 공지 {done['hidden']}건, 기록 {path}"
            )
            whys += [f"{where}: 제목이나 원문 주소를 몰라 넣지 않았다. 템플릿을 고친다(collect.md 9번)" for where in done["untitled"]]
            whys += [
                f"{where}: 넣을 칸에 가리기가 놓친 개인정보 모양이 있어 넣지 않았다. 이름 목록이 가공 뒤에 늘었을 수 있으니 가공을 "
                "다시 돌리고, 그래도 나오면 가리기(P2)를 고친다" for where in done["leaked"]
            ]
            whys += [f"{where}: 넣지 못했다. 그 글의 processed/·meta.json을 본다" for where in done["failed"]]
            if done["test_data_failed"]:
                whys.append(f"시험 데이터 글 {done['test_data_failed']}건을 넣지 못했다(글번호는 내지 않는다, DEC-021)")
            whys += done["notes"]
    else:
        new = "모름" if results is None else f"{sum(b['new'] for b in results)}건"
        print(
            f"수집 {log['status']}: 새 글 {new}, 요청 {log.get('requests', 0)}건, "
            f"요청하지 않은 주소 {len(log.get('refused', []))}건, 기록 {path}"
        )
        errors = [f"{b['key']}: {b['error']}" for b in results or [] if b["error"]]
        stops = [f"멈춘 호스트: {name}" for name in log.get("stop_403", [])]
        whys = [*errors, *log.get("skipped_hosts", {}).values(), *stops]
        if images := log.get("images"):
            print(
                f"이미지·첨부 받음 {images['got']}개, 다음 실행에 남김 {images['left']}개, 건너뜀 {images['skipped']}개, "
                f"받지 않는 위치 {images['rejected']}개, 허가 필요 {images['permission']}개, 실패 {images['failed']}개, "
                f"robots.txt 금지 {images['robots']}개, 학교 밖 {images['outside']}개"
            )
            whys.append(images["error"])
    for why in [log["reason"], *whys]:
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


def _start_date(state, today, first):
    """첫 수집 범위의 시작일(4-1절, 첫 수집 날에서 60일 전). 이미 적혀 있으면 --first여도 그 날을 쓴다.
    첫 수집이 멈춰 다시 돌려도 범위가 움직이지 않게 한다. 아직 없으면 그 실행에서만 오늘에서 60일 전을 쓰고,
    --first일 때만 적는다(10/14 시험 실행 같은 --boards 실행이 시작일을 정하지 않게).
    읽지 못하거나 날짜가 범위 밖이면 OSError나 ValueError를 낸다."""
    path = state / START_FILE
    if path.exists():
        start = date.fromisoformat(path.read_text(encoding="utf-8-sig").strip())  # 메모장이 붙이는 BOM도 읽는다
        # 사람이 고치는 파일이다. 첫 수집 날에서 60일 전이므로 오늘에서 60일 전보다 늦을 수 없다. 늦으면 그 사이의 못 받은
        # 일반글을 놓치고, 2025-10 이전이면 시험 데이터 기간(DEC-021)까지 받는다.
        if not date(2025, 11, 1) <= start <= today - timedelta(days=FIRST_DAYS):
            raise ValueError(f"{start}는 2025-11-01부터 오늘에서 {FIRST_DAYS}일 전 사이가 아니다")
        return start
    start = today - timedelta(days=FIRST_DAYS)
    if first:
        path.write_text(f"{start}\n", encoding="utf-8")
    return start


def _collect(log, boards, data_dir, contact, now, args, fetch_options):
    if args.test_data:  # 기간이 정해져 있어 시작일 파일을 읽지 않는다.
        start, (limit, seconds, pages) = None, TEST
        log.update(test_data=True)
    else:
        try:
            start = _start_date(data_dir / "state", now().date(), args.first)
        except (OSError, ValueError) as e:  # 날짜를 짐작하면 범위 밖 옛 글을 받거나 새 글을 놓친다. 사람이 고치게 멈춘다.
            log["reason"] = (
                f"state/{START_FILE}을 읽거나 적지 못했거나 날짜가 범위 밖이다. "
                f"2025-11-01부터 오늘에서 {FIRST_DAYS}일 전 사이 날짜(예: 2026-08-17) 한 줄로 고치거나 지운다: {e}"
            )
            return
        # 첫 수집 뒤 '목록 끝으로 봤다' 메모가 범위 안 날짜에서 나왔는지 사람이 볼 때 쓴다(작업 목록 다음 묶음).
        log.update(start_date=str(start), first=args.first)
        limit, seconds, pages = FIRST if args.first else (500, MAX_SECONDS, MAX_PAGES)
    # 한 실행에 Fetcher는 하나다. 간격·요청 수·403 호스트 수가 Fetcher 안에 있다.
    fetcher = Fetcher(
        contact, data_dir / "state", limit=limit, today=lambda: now().date(), max_seconds=seconds, **fetch_options
    )
    images = None
    try:
        with fetcher.client:
            results, reason = collect(
                boards, fetcher, data_dir, start, now=now, max_pages=pages, test_data=args.test_data
            )
            log["boards"] = results  # 이미지 받기에서 뜻밖의 오류가 나도 받은 글은 기록에 남긴다.
            # 수집 순서는 목록 → 새 글 상세 → 포스터·첨부다(ETL-019). 이미지는 그 실행에 남은 요청 수·시간 안에서만 받고,
            # 못 받은 것은 다음 실행이 이어 받는다(10/18 사용자 정함). 시험 데이터(test-raw)의 이미지는 아직 받지 않는다.
            if not reason and not args.test_data:
                images, reason = download_images(boards, fetcher, data_dir)
                log["images"] = images
    finally:  # 뜻밖의 오류로 끝나도 요청 수와 건너뛴 호스트는 남긴다.
        log.update(requests=fetcher.count, skipped_hosts=fetcher.skipped, refused=fetcher.refused)
    # 이동한 다른 호스트의 403은 게시판 error가 아니라 notes에만 남는다. 이번 실행의 것은 fetcher.skipped로, 앞 실행이
    # 남긴 것은 상태 파일로 실패를 알린다. 사람이 원인을 보고 파일을 지울 때까지 실행마다 알린다(4-2절).
    stops = sorted(p.name for p in (data_dir / "state").glob("stop-403-*.txt"))
    failed = fetcher.skipped or stops or any(r["error"] for r in results) or (images and images["error"])
    log.update(status="stopped" if reason else "failed" if failed else "ok", reason=reason, boards=results, stop_403=stops)


def _process(log, boards, data_dir, now, test_data):
    deadline = time.monotonic() + PROCESS_SECONDS
    start = None
    if test_data:  # 기간이 정해져 있어 시작일 파일을 읽지 않고 시험 기간·시작일로 거르지도 않는다(작업 목록 P7).
        log.update(test_data=True)
    elif not (start := _saved_start(log, data_dir, now, "가공을")):
        return
    results, posts = process(boards, data_dir, start, test_data)
    log["boards"] = results
    try:  # 가린 결과만 쓴다(6-2절). 실행 기록에는 이름을 쓰지 않고 수(names_added, posts_with_many_names)만 남긴다.
        log.update(write_processed(data_dir, posts, test_data))
        posts = [p for p in posts if "excluded" not in p]  # 뺀 글 표시는 쓰기만 하고 읽거나 보내지 않는다(8-3절)
        # 포스터 글자는 write_processed가 이 실행의 머리 칸 이름까지 이름 목록에 더한 뒤에 읽어 가린다(P8). 글자를 새로 넣은
        # 글만 그 글자와 함께 다시 가려 쓴다(포스터에서 찾은 이름이 제목에도 쓰인다). ponytail: 이름 목록을 모으려고 원본
        # 머리 칸을 두 번 더 읽는다. 느려지면 목록을 넘겨받게 고친다.
        log["ocr"], again = read_posters(data_dir, posts, min(deadline, time.monotonic() + OCR_SECONDS))
        if again:
            write_processed(data_dir, again, test_data)
        log["facts"] = facts = extract(data_dir, boards, posts, deadline, now, test_data)  # 포스터 글자까지 넣은 글을 보낸다
    except StopCrawl as e:  # 이름 목록을 읽지 못하면 덜 가린 채 쓰지 않는다.
        log["reason"] = str(e)
        return
    # 처음 보는 템플릿과 읽지 못한 원본(시험 데이터 글 포함)은 가공을 이어 가되 실패로 알린다(6-1, 9절). 포스터를 읽지
    # 못한 것과 OCR 하위 프로세스가 한 장도 돌려주지 못한 것(error)도 실패로 알린다. AI 추출이 실패한 글과 가리기가 놓친
    # 글도 실패다. 시간이 모자라 남긴 것, OCR 환경이 없는 것, LLM 설정이 없는 것은 실패가 아니다(10/18 사용자 정함).
    failed = log["ocr"]["failed"] or log["ocr"]["error"] or facts["failed"] or facts["unmasked"] or (
        facts["test_data_failed"] or facts["test_data_unmasked"]
    ) or any(r["template_unknown"] or r["unreadable"] or r["test_data_failed"] for r in results)
    if facts["stopped"]:  # 학교 사이트 멈춤(state/stop-*)과 달리 이 실행의 추출만 멈춘다(9절).
        log.update(status="stopped", reason=f"AI 추출을 멈췄다: {facts['stopped']}")
    else:
        log["status"] = "failed" if failed else "ok"


def _saved_start(log, data_dir, now, what):
    """가공·적재가 쓰는 첫 수집 범위의 시작일. 없거나 틀리면 이유를 log에 남기고 None이다."""
    state = data_dir / "state"
    try:
        if not (state / START_FILE).exists():  # 가공은 시작일을 정하지 않는다. 오늘에서 60일 전으로 짐작하면 옛 글이 섞인다.
            raise ValueError("파일이 없다")
        start = _start_date(state, now().date(), False)
    except (OSError, ValueError) as e:
        log["reason"] = (
            f"{what} 멈췄다. state/{START_FILE}은 첫 수집(--first)이 적은 날짜로, 2025-11-01부터 오늘에서 "
            f"{FIRST_DAYS}일 전 사이 날짜 한 줄이어야 한다: {e}"
        )
        return None
    log["start_date"] = str(start)
    return start


def _load(log, boards, chosen, data_dir, now):
    """chosen 게시판의 이번 글 목록을 가공처럼 원본에서 다시 읽어(쓰지 않는다) 그 글의 가공 결과를 넣는다(8-3절, 10/20
    사용자 정함). boards(key → 줄, 끈 게시판 포함)는 boards 테이블과 부서 이름에 쓴다."""
    if not (start := _saved_start(log, data_dir, now, "적재를")):
        return
    _, posts = process(chosen, data_dir, start)
    try:
        with db.open_session() as s:
            done = load(s.connection(), boards, data_dir, posts)
            s.commit()
    except StopCrawl as e:  # 이름 목록을 읽지 못하면 넣지 않는다
        log["reason"] = str(e)
        return
    log["load"] = done  # 확정한 뒤에 남긴다. 확정이 실패하면 넣은 수를 적지 않는다.
    log["status"] = "failed" if done["untitled"] or done["leaked"] or done["failed"] or done["test_data_failed"] else "ok"


if __name__ == "__main__":
    sys.exit(main())
