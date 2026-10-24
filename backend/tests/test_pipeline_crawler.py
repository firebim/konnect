# 새 파이프라인 ① 크롤러 시험. 학교 사이트에 요청하지 않고 기존 수집 시험의 가짜 사이트와 임시 폴더를 쓴다.
import json
from datetime import datetime

import httpx
from test_collect import BV, BV_LIST, SY, SY_LIST, Site, rss, sy, sy_list

from konnect.crawler.fetch import KST, Fetcher
from konnect.pipeline import crawler

NOW = datetime(2026, 10, 25, 12, 0, tzinfo=KST)  # 창 30일 → 2026-09-25부터
SYB = {**SY, "files": False}
BVB = {**BV, "files": False}


def crawl(tmp_path, boards, pages, now=NOW):
    site = Site(pages)
    t = [0.0]  # 가짜 시계. 간격을 기다리는 동안 시각만 앞으로 간다.
    fetcher = Fetcher(
        "team@example.com", tmp_path / "state", transport=httpx.MockTransport(site),
        clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s),
    )
    got = crawler.crawl(boards, fetcher, tmp_path, now=lambda: now)
    return site, got


def test_list_page_one_only_and_posts_inside_window(tmp_path):
    # 1쪽 일반글이 모두 새 글이어도 2쪽은 보지 않는다(하루 두 번 돌면 새 글은 1쪽 안에 있다).
    pages = {
        SY_LIST: sy_list((103, None, True), (102, "2026.10.20", False), (101, "2026.09.01", False)),
        SY_LIST + "?currentPageNo=2": sy_list((100, "2026.10.19", False)),
    }
    site, got = crawl(tmp_path, [SYB], pages)
    assert site.got() == [SY_LIST, sy(103), sy(102)]  # 고정글과 창 안 글만. 09-01은 창 밖이다
    assert got["reason"] is None
    assert got["new"] == [("www-notice-7", "103"), ("www-notice-7", "102")]
    assert got["boards"] == [{"key": "www-notice-7", "new": 2, "notes": [], "error": None}]
    meta = json.loads((tmp_path / "raw/www-notice-7/102/meta.json").read_text(encoding="utf-8"))
    assert meta["list_date"] == "2026-10-20"  # 저장 모양은 기존 수집과 같다


def test_saved_posts_are_not_requested_again(tmp_path):
    pages = {SY_LIST: sy_list((102, "2026.10.20", False))}
    crawl(tmp_path, [SYB], pages)
    site, got = crawl(tmp_path, [SYB], pages)
    assert site.got() == [SY_LIST]
    assert got["new"] == []


def test_boardv2_reads_list_only_on_first_run_of_day(tmp_path):
    pages = {
        BV_LIST + "rss": rss((5801, "Fri, 23 Oct 2026 10:00:00 +0900"), (5700, "Tue, 01 Sep 2026 10:00:00 +0900")),
        BV_LIST: b"<html>list</html>",  # 첫 실행의 목록은 읽지 못해도 RSS로 고른다(기존 수집과 같음)
    }
    site, got = crawl(tmp_path, [BVB], pages)
    assert site.got() == [BV_LIST + "rss", BV_LIST, BV_LIST + "5801"]  # 첫 실행: RSS + 목록 1쪽
    assert got["new"] == [("biz-notice", "5801")]
    site, got = crawl(tmp_path, [BVB], pages, now=NOW.replace(hour=17))
    assert site.got() == [BV_LIST + "rss"]  # 같은 날 두 번째 실행: RSS만
    site, _ = crawl(tmp_path, [BVB], pages, now=NOW.replace(day=26))
    assert BV_LIST in site.got()  # 다음 날 첫 실행은 다시 목록도 본다


def test_quiet_board_is_read_only_on_first_run_of_day(tmp_path):
    # 60일 동안 새 글이 없는 게시판(받은 글이 없는 곳 포함)은 그날 첫 실행에만 본다.
    pages = {SY_LIST: sy_list((90, "2026.07.01", False))}
    site, got = crawl(tmp_path, [SYB], pages)
    assert site.got() == [SY_LIST]  # 첫 실행은 본다(창 밖 글이라 받지는 않는다)
    site, got = crawl(tmp_path, [SYB], pages, now=NOW.replace(hour=17))
    assert site.got() == []
    assert got["boards"][0]["notes"] == ["60일 동안 새 글이 없어 오늘 첫 실행에만 본다"]


def test_disabled_board_is_not_requested(tmp_path):
    site, got = crawl(tmp_path, [{**SYB, "enabled": False}], {})
    assert site.sent == [] and got["boards"] == []
