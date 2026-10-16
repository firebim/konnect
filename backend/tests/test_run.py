# 실행 진입점(collect 명세 2, 4-2, 9절) 시험. 학교 사이트에 요청하지 않고 가짜 응답과 임시 폴더를 쓴다.
import json
import os
import time
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from konnect.crawler import run
from konnect.crawler.fetch import KST
from test_collect import FIXTURES, Site

NOW = datetime(2026, 11, 9, 22, 0, tzinfo=KST)  # 시작일(60일 전)이 2026-09-10이다(test_collect의 START).
SY_LIST = "https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CRAWLER_CONTACT", "team@example.com")
    return tmp_path


def start(boards, pages=None):
    """run --boards를 가짜 사이트로 돌린다. (돌려준 값, 가짜 사이트, 실행 기록)"""
    site = Site({SY_LIST: (FIXTURES / "syworks/list-notice7.html").read_bytes(), **(pages or {})})
    t = [0.0]
    code = run.main(
        ["--boards", boards], now=lambda: NOW, transport=httpx.MockTransport(site),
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
    assert log["started_at"] == log["ended_at"] == "2026-11-09T22:00:00+09:00"
    assert log["boards"] == [{"key": "www-notice-7", "new": 15, "notes": [], "error": None}]
    assert log["requests"] == len(site.sent) == 17  # robots.txt + 1쪽 + 상세 15
    assert log["skipped_hosts"] == {} and log["refused"] == []
    assert not (data / "state/run.lock").exists()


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


def test_locked_run_makes_no_requests_and_keeps_the_lock(data):
    (data / "state").mkdir()
    (data / "state/run.lock").touch()

    code, site, log = start("www-notice-7")

    assert code == 1 and site.sent == []
    assert log["status"] == "locked"
    assert (data / "state/run.lock").exists()  # 앞 실행의 잠금은 지우지 않는다


def test_stale_lock_is_taken_over(data):
    (data / "state").mkdir()
    lock = data / "state/run.lock"
    lock.touch()
    old = time.time() - run.STALE_LOCK - 60
    os.utime(lock, (old, old))

    code, site, log = start("www-notice-7")

    assert code == 0 and log["notes"] == ["끝나지 못한 앞 실행의 잠금 파일을 지웠다"]
    assert not lock.exists()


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


def test_data_dir_in_repo_stops_before_writing_anything(monkeypatch):
    inside = Path(run.__file__).parent / "_tmp_data"
    monkeypatch.setenv("KONNECT_DATA_DIR", str(inside))
    monkeypatch.setenv("CRAWLER_CONTACT", "team@example.com")

    code, site, log = start("www-notice-7")

    assert code == 1 and site.sent == [] and not inside.exists()
