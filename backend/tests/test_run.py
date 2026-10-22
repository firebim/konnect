# 실행 진입점(collect 명세 2, 4-2, 9절) 시험. 학교 사이트에 요청하지 않고 가짜 응답과 임시 폴더를 쓴다.
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from konnect.crawler import run
from konnect.crawler.boards import load_boards
from konnect.crawler.fetch import KST
from test_collect import FIXTURES, Site, sy_list
from test_files import sy_detail, www_post

NOW = datetime(2026, 11, 9, 22, 0, tzinfo=KST)  # 시작일(60일 전)이 2026-09-10이다(test_collect의 START).
SY_LIST = "https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CRAWLER_CONTACT", "team@example.com")
    return tmp_path


def start(boards, pages=None, flags=(), now=NOW):
    """run --step collect --boards를 가짜 사이트로 돌린다. (돌려준 값, 가짜 사이트, 실행 기록)"""
    site = Site({SY_LIST: (FIXTURES / "syworks/list-notice7.html").read_bytes(), **(pages or {})})
    t = [0.0]
    code = run.main(
        ["--step", "collect", "--boards", boards, *flags], now=lambda: now, transport=httpx.MockTransport(site),
        clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s),
    )
    logs = list((Path(os.environ["KONNECT_DATA_DIR"]) / "logs").glob("*.json"))
    return code, site, json.loads(logs[0].read_text(encoding="utf-8")) if logs else None


def test_run_saves_raw_and_log(data):
    (data / "state").mkdir()
    (data / "state/stop-429-2026-11-08.txt").write_text("429")  # 지난날의 429는 막지 않는다

    code, site, log = start("www-notice-7")

    assert code == 0
    assert (data / "raw/www-notice-7/12427/detail.html").exists()
    assert log["status"] == "ok" and log["reason"] is None
    assert log["started_at"] == log["finished_at"] == "2026-11-09T22:00:00+09:00"
    assert log["boards"] == [{"key": "www-notice-7", "new": 15, "notes": [], "error": None}]
    assert log["requests"] == len(site.sent) == 17  # robots.txt + 1쪽 + 상세 15
    assert log["skipped_hosts"] == {} and log["refused"] == [] and log["stop_403"] == []
    lock, _ = run._lock(data / "state/run.lock")  # 끝나면 잠금이 풀린다
    assert lock
    lock.close()


def test_first_fixes_start_date_and_raises_limits(data, monkeypatch):
    seen, real = [], run.collect

    def spy(boards, fetcher, data_dir, start, **kwargs):
        seen.append((start, fetcher.limit, fetcher.deadline, kwargs["max_pages"]))  # 가짜 시계가 0초에서 시작한다
        return real(boards, fetcher, data_dir, start, **kwargs)

    monkeypatch.setattr(run, "collect", spy)
    day = timedelta(days=1)
    start("www-notice-7")  # 시작일이 없으면 이번만 60일 전이고 적지 않는다
    assert not (data / "state/start-date.txt").exists()
    start("www-notice-7", flags=["--first"], now=NOW + day)
    start("www-notice-7", now=NOW + 10 * day)  # 뒤 실행은 적힌 날을 읽는다
    start("www-notice-7", flags=["--first"], now=NOW + 20 * day)  # 첫 수집을 다시 돌려도 시작일은 그대로다

    first = date(2026, 9, 11)
    normal, first_run = (500, 2 * 3600, 20), (4000, 4 * 3600, 40)
    assert seen == [(date(2026, 9, 10), *normal), (first, *first_run), (first, *normal), (first, *first_run)]
    assert (data / "state/start-date.txt").read_text(encoding="utf-8") == "2026-09-11\n"


def test_test_data_uses_its_limits_and_ignores_start_date(data, monkeypatch):
    (data / "state").mkdir()
    (data / "state/start-date.txt").write_text("깨진 날짜", encoding="utf-8")  # 시험 데이터는 시작일을 읽지 않는다
    seen, real = [], run.collect

    def spy(boards, fetcher, data_dir, start, **kwargs):
        seen.append((start, fetcher.limit, fetcher.deadline, kwargs["max_pages"], kwargs["test_data"]))
        return real(boards, fetcher, data_dir, start, **kwargs)

    monkeypatch.setattr(run, "collect", spy)
    code, _, log = start("www-notice-7", {SY_LIST + "?currentPageNo=2": sy_list((1, "2025.08.01", False))}, ["--test-data"])

    assert code == 0 and seen == [(None, 4000, 4 * 3600, 200, True)]
    assert log["test_data"] is True and "start_date" not in log
    assert (data / "state/start-date.txt").read_text(encoding="utf-8") == "깨진 날짜"


def test_first_and_test_data_together_are_refused(data):
    with pytest.raises(SystemExit):
        run.main(["--boards", "www-notice-7", "--first", "--test-data"])
    assert not (data / "logs").exists()


@pytest.mark.parametrize("flags, steps", [
    ([], ["collect", "process", "load"]),  # 작업 스케줄러가 부르는 실행(2절)
    (["--first"], ["collect"]),  # 첫 수집·시험 데이터는 수집만이다
    (["--test-data"], ["collect"]),
    (["--step", "load"], ["load"]),
])
def test_run_without_step_chains_collect_process_and_load(data, monkeypatch, flags, steps):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x@127.0.0.1/x")  # 단계를 가짜로 바꿔 DB에 붙지 않는다
    called, t = [], [0.0]

    def fake(step):
        def run_step(log, *args):
            called.append(step)
            log["status"] = "failed" if step == "process" else "ok"
        return run_step

    for step in ("collect", "process", "load"):
        monkeypatch.setattr(run, f"_{step}", fake(step))
    monkeypatch.setattr(run.time, "sleep", lambda s: t.__setitem__(0, t[0] + s))  # 기다린 만큼만 시각이 간다

    code = run.main(["--boards", "www-notice-7", *flags], now=lambda: NOW + timedelta(seconds=t[0]))

    logs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((data / "logs").glob("*.json"))]
    assert called == steps == [log["step"] for log in logs]
    assert len({log["started_at"] for log in logs}) == len(steps)  # 시작 초가 기록 파일 이름이고 crawl_runs 기본 키다
    assert code == (1 if "process" in steps else 0)  # 가공이 실패해도 적재까지 돌고 1을 돌려준다


def test_chain_needs_database_url_before_collecting(data, monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(run, "_collect", lambda *args: pytest.fail("수집하면 안 된다"))  # 학교 사이트에 요청하지 않게

    assert run.main(["--boards", "www-notice-7"]) == 1
    assert capsys.readouterr().out.startswith("DATABASE_URL가 없다.")  # 빠진 것만 쓴다
    assert not (data / "logs").exists()


def test_frozen_clock_waits_once_between_steps(data, monkeypatch):
    # 시계가 멈춰 있어도 끝난다(--step 없이 now=lambda: NOW로 부르는 시험이 멈추지 않게).
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x@127.0.0.1/x")
    called, waits = [], []
    for step in ("collect", "process", "load"):
        monkeypatch.setattr(run, f"_{step}", lambda log, *args, step=step: called.append(step))

    def sleep(s):
        waits.append(s)
        if len(waits) > 2:
            pytest.fail("기다림이 끝나지 않는다")

    monkeypatch.setattr(run.time, "sleep", sleep)

    run.main(["--boards", "www-notice-7"], now=lambda: NOW)

    assert called == ["collect", "process", "load"] and waits == [1, 1]


@pytest.mark.parametrize("flag", ["--first", "--test-data"])
def test_first_and_test_data_need_boards(data, monkeypatch, flag):
    # 요청 4,000건 상한으로 켜진 게시판 모두를 받지 않게 한다(collect.md 다음 묶음: 다시 돌릴 게시판만 적는다).
    monkeypatch.setattr(run, "_collect", lambda *args: pytest.fail("수집하면 안 된다"))  # 학교 사이트에 요청하지 않게

    with pytest.raises(SystemExit):
        run.main([flag])
    assert not (data / "logs").exists()


def test_without_boards_runs_every_enabled_board(data, monkeypatch):
    seen = []
    monkeypatch.setattr(run, "_process", lambda log, boards, *args: seen.extend(b["key"] for b in boards))

    run.main(["--step", "process"], now=lambda: NOW)

    assert seen == [b["key"] for b in load_boards() if b["enabled"]]


# 오늘(2026-11-09)에서 60일 전은 2026-09-10이다. 그보다 늦거나 2025-11-01보다 이르면 멈춘다.
@pytest.mark.parametrize("text", ["2026-13-01", "", "2026-09-11", "2025-10-31"])
def test_unreadable_start_date_returns_1_without_requests(data, text):
    (data / "state").mkdir()
    (data / "state/start-date.txt").write_text(text, encoding="utf-8")

    code, site, log = start("www-notice-7")

    assert code == 1 and site.sent == []
    assert log["status"] == "stopped" and "start-date.txt" in log["reason"]


def test_start_date_with_bom_is_read(data):
    (data / "state").mkdir()
    (data / "state/start-date.txt").write_text("2026-09-01\r\n", encoding="utf-8-sig")  # 메모장으로 고친 파일

    code, _, log = start("www-notice-7")

    assert code == 0 and log["boards"][0]["new"] == 20  # 09-01부터 받는다(60일 전인 09-10부터면 15건)
    assert log["start_date"] == "2026-09-01" and log["first"] is False


def test_global_stop_returns_1_without_requests(data):
    (data / "state").mkdir()
    (data / "state/stop-warning.txt").write_text("차단 안내")

    code, site, log = start("www-notice-7")

    assert code == 1 and site.sent == []
    assert log["status"] == "stopped" and "stop-warning.txt" in log["reason"]


def test_403_host_skips_only_its_boards(data):
    (data / "state").mkdir()
    (data / "state/stop-403-biz.kookmin.ac.kr.txt").write_text("403")

    code, site, log = start("biz-notice,www-notice-7")

    assert code == 1 and log["status"] == "failed"
    assert not any("biz.kookmin.ac.kr" in u for u in site.sent)
    biz, www = log["boards"]
    assert "stop-403-biz.kookmin.ac.kr.txt" in biz["error"] and biz["new"] == 0
    assert www["error"] is None and www["new"] == 15


def test_redirected_403_fails_the_run(data):
    # 상세가 다른 호스트로 이동해 403이면 게시판 error가 아니라 notes에만 남는다. 그래도 실패로 알린다.
    detail = "https://www.kookmin.ac.kr/user/kmuNews/notice/7/12427/view.do"
    moved = httpx.Response(302, headers={"Location": "https://other.kookmin.ac.kr/x"})
    code, site, log = start("www-notice-7", {detail: moved, "https://other.kookmin.ac.kr/robots.txt": 403})

    assert code == 1 and log["status"] == "failed"
    assert list(log["skipped_hosts"]) == ["other.kookmin.ac.kr"]
    assert log["boards"][0]["error"] is None
    assert log["stop_403"] == ["stop-403-other.kookmin.ac.kr.txt"]

    # 다음 실행에서는 그 호스트에 요청하지 않아 fetcher.skipped가 비지만, 상태 파일이 남아 있는 동안 실패로 알린다.
    code, site, log = start("www-notice-7", {detail: moved})  # 같은 시각이라 같은 기록 파일을 덮어쓴다
    assert code == 1 and log["status"] == "failed" and log["skipped_hosts"] == {}
    assert log["stop_403"] == ["stop-403-other.kookmin.ac.kr.txt"]


def test_redirect_to_hostless_url_skips_only_that_post(data):
    # 학교 서버가 상세를 mailto:로 보내도 실행 전체가 끝나지 않고 뒤 게시판도 수집한다.
    detail = "https://www.kookmin.ac.kr/user/kmuNews/notice/7/12427/view.do"
    moved = httpx.Response(302, headers={"Location": "mailto:someone@kookmin.ac.kr"})
    code, site, log = start("www-notice-7,biz-notice", {detail: moved})

    www, biz = log["boards"]
    assert www["new"] == 15 and www["error"] is None  # 12427은 meta.json만 남긴다
    assert len(log["refused"]) == 1 and log["refused"][0].startswith("풀 수 없는 주소로 이동")
    assert "https://biz.kookmin.ac.kr/community/notice/rss" in site.sent


def test_unexpected_error_still_logs_requests_and_releases_lock(data, monkeypatch):
    def broken(boards, fetcher, *args, **kwargs):
        fetcher.get(SY_LIST)
        raise RuntimeError("코드 실수")

    monkeypatch.setattr(run, "collect", broken)

    code, site, log = start("www-notice-7")

    assert code == 1 and log["status"] == "failed" and "RuntimeError: 코드 실수" in log["reason"]
    assert log["requests"] == 2 and "boards" not in log  # robots.txt + 1쪽
    lock, _ = run._lock(data / "state/run.lock")
    assert lock
    lock.close()


def test_locked_run_makes_no_requests(data):
    held, _ = run._lock(data / "state/run.lock")  # 앞 실행이 잡고 있다
    try:
        code, site, log = start("www-notice-7")
    finally:
        held.close()

    assert code == 1 and site.sent == []
    assert log["status"] == "stopped" and "앞 실행이 아직 돌고 있다" in log["reason"]


def test_lock_file_left_by_dead_run_does_not_block(data):
    # 강제 종료·전원 꺼짐으로 끝난 실행의 파일이 남아 있어도 운영체제 잠금은 풀려 있다.
    (data / "state").mkdir()
    (data / "state/run.lock").touch()

    code, site, log = start("www-notice-7")

    assert code == 0 and log["status"] == "ok"


@pytest.mark.parametrize("boards", ["no-such-board", "www-notice-7,www-notice-4"])
def test_unknown_or_disabled_board_is_refused_without_requests(data, monkeypatch, boards):
    real = run.load_boards()
    monkeypatch.setattr(run, "load_boards", lambda: [{**b, "enabled": b["key"] != "www-notice-4"} for b in real])

    code, site, log = start(boards)

    assert code == 1 and site.sent == [] and log is None


def test_unwritable_state_returns_1_without_requests(data):
    (data / "state").write_text("폴더 자리에 파일")

    code, site, log = start("www-notice-7")

    assert code == 1 and site.sent == []
    assert log["status"] == "stopped" and "state 폴더에 쓰지 못한다" in log["reason"]


def test_state_where_new_files_cannot_be_made_returns_1_without_requests(data):
    # 잠금 파일은 열려도 새 파일(멈춤 상태 파일)을 못 만드는 경우. 시험 파일 자리에 지울 수 없는 폴더를 둔다.
    (data / "state/write-test.tmp").mkdir(parents=True)
    (data / "state/write-test.tmp/x").touch()

    code, site, log = start("www-notice-7")

    assert code == 1 and site.sent == []
    assert log["status"] == "stopped" and "state 폴더에 쓰지 못한다" in log["reason"]


POSTER = "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=" + "0" * 32
DETAIL_12427 = "https://www.kookmin.ac.kr/user/kmuNews/notice/7/12427/view.do"


def test_run_fetches_images_after_new_details(data):
    # 수집 순서는 목록 → 새 글 상세 → 포스터·첨부다(ETL-019).
    code, site, log = start("www-notice-7", {DETAIL_12427: sy_detail(POSTER).encode(), POSTER: b"img"})

    assert code == 0 and log["status"] == "ok"
    assert site.sent[-2:] == ["https://kep.kookmin.ac.kr/robots.txt", POSTER]
    assert log["images"]["got"] == 1 and log["images"]["left"] == 0
    assert log["requests"] == len(site.sent) == 19
    assert (data / "raw/www-notice-7/12427/files/image-1").exists()


def test_images_left_for_next_run_are_not_a_failure(data, monkeypatch):
    # 10/18 사용자 정함: 이미지는 그 실행에 남은 요청 수 안에서만 받는다. 못 받은 것은 실패도 상한 멈춤도 아니다.
    monkeypatch.setattr("konnect.crawler.files.RESERVE", 500)

    code, site, log = start("www-notice-7", {DETAIL_12427: sy_detail(POSTER).encode(), POSTER: b"img"})

    assert code == 0 and log["status"] == "ok" and log["reason"] is None
    assert POSTER not in site.sent and log["images"]["left"] == 1


def test_board_results_are_logged_even_if_image_step_breaks(data, monkeypatch):
    def broken(boards, fetcher, data_dir):
        raise RuntimeError("코드 실수")

    monkeypatch.setattr(run, "download_images", broken)

    code, site, log = start("www-notice-7")

    assert code == 1 and log["status"] == "failed" and "RuntimeError: 코드 실수" in log["reason"]
    assert log["boards"][0]["new"] == 15  # 받은 글 수는 남는다


def test_test_data_run_does_not_fetch_images(data):
    pages = {SY_LIST + "?currentPageNo=2": sy_list((1, "2025.08.01", False))}
    www_post(data, 100, POSTER)  # 평소 원본에 받을 포스터가 있어도 시험 데이터 실행은 받지 않는다

    code, site, log = start("www-notice-7", pages, ["--test-data"])

    assert POSTER not in site.sent and "images" not in log


def test_data_dir_in_repo_stops_before_writing_anything(monkeypatch):
    inside = Path(run.__file__).parent / "_tmp_data"
    monkeypatch.setenv("KONNECT_DATA_DIR", str(inside))
    monkeypatch.setenv("CRAWLER_CONTACT", "team@example.com")

    code, site, log = start("www-notice-7")

    assert code == 1 and site.sent == [] and not inside.exists()
