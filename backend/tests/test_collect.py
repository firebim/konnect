# 새 글 판단과 원본 저장(collect 명세 4-1, 5절) 시험. 학교 사이트에 요청하지 않고 가짜 응답과 임시 폴더를 쓴다.
import json
import re
from datetime import date, datetime
from pathlib import Path

import httpx
import pytest

from konnect.crawler.collect import REPO, collect
from konnect.crawler.fetch import KST, Fetcher

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 10, 15, 22, 0, tzinfo=KST)
START = date(2026, 9, 10)
# 엔진별 상세 주소 모양. 이 모양의 주소는 따로 정하지 않으면 200을 돌려준다.
DETAIL = re.compile(r"/[0-9]+/view\.do$|/notice/[0-9]+$|mode=view&articleNo=[0-9]+$|do=view&bwrite_id=\w+$")

SY_LIST = "https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do"
SY = {"key": "www-notice-7", "engine": "syworks", "template": "syworks", "list_url": SY_LIST}
BV_LIST = "https://biz.kookmin.ac.kr/community/notice/"
BV = {"key": "biz-notice", "engine": "boardv2", "template": "A", "list_url": BV_LIST}
CMS_LIST = "https://software.kookmin.ac.kr/software/bulletin/notice.do"
CMS = {"key": "software-notice", "engine": "kmucms", "template": "kmucms", "list_url": CMS_LIST}
RISE_LIST = "https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO"
RISE = {"key": "rise-news", "engine": "lincrise", "template": "lincrise", "list_url": RISE_LIST}


class Site:
    """가짜 학교 사이트. pages: 주소 → 본문(글자·bytes) 또는 상태 코드. 그 밖의 상세 주소는 200, 나머지는 404다."""

    def __init__(self, pages):
        self.pages, self.sent = pages, []

    def __call__(self, request):
        url = str(request.url)
        self.sent.append(url)
        page = self.pages.get(url, b"<html>detail</html>" if DETAIL.search(url) else 404)
        return httpx.Response(page, text="") if isinstance(page, int) else httpx.Response(200, content=page)

    def got(self):
        """robots.txt를 뺀 요청 주소"""
        return [u for u in self.sent if not u.endswith("/robots.txt")]


def run(tmp_path, boards, pages, start=START):
    site = Site(pages)
    t = [0.0]  # 가짜 시계. 간격을 기다리는 동안 시각만 앞으로 간다.
    fetcher = Fetcher(
        "team@example.com", tmp_path / "state", transport=httpx.MockTransport(site),
        clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s),
    )
    results, stop = collect(boards, fetcher, tmp_path, start, now=lambda: NOW)
    return site, results, stop


def sy_list(*rows):
    """본교 목록 한 쪽. rows: (글번호, 목록 날짜 '2026.10.01'·None, 고정 여부)"""
    li = "".join(
        f'<li class="{"notice" if pinned else ""}"><a href="/user/kmuNews/notice/7/{no}/view.do">'
        f'<p class="title">글</p><div class="board_etc"><span>{d or ""}</span></div></a></li>'
        for no, d, pinned in rows
    )
    return f'<div class="board_list"><ul>{li}</ul></div>'


def sy(no):
    return f"https://www.kookmin.ac.kr/user/kmuNews/notice/7/{no}/view.do"


def test_syworks_saves_pinned_and_posts_since_start(tmp_path):
    fixture = (FIXTURES / "syworks/list-notice7.html").read_bytes()
    site, results, stop = run(tmp_path, [SY], {SY_LIST: fixture})

    assert stop is None and results == [{"key": "www-notice-7", "new": 15, "notes": [], "error": None}]
    got = site.got()
    assert got[0] == SY_LIST and len(got) == 16  # 1쪽 + 고정글 11 + 09-10 이후 일반글 4
    assert sy(12473) in got  # 고정글은 목록에 날짜가 없어도 받는다
    assert sy(12385) in got and sy(12349) not in got  # 09-15는 받고 09-08(시작일 전)은 받지 않는다
    # 일반글에 시작일 전 글이 있으므로 2쪽은 요청하지 않는다.
    post = tmp_path / "raw/www-notice-7/12427"
    assert (post / "detail.html").read_bytes() == b"<html>detail</html>"
    assert json.loads((post / "meta.json").read_text(encoding="utf-8")) == {
        "no": "12427",
        "url": sy(12427),
        "fetched_at": "2026-10-15T22:00:00+09:00",
        "pinned": False,
        "label": "등록금외지원",
        "list_date": "2026-09-28",
    }
    assert (tmp_path / "lists/www-notice-7/20261015-220000-p1.html").read_bytes() == fixture


def test_saved_posts_are_not_requested_again(tmp_path):
    pages = {SY_LIST: sy_list((101, "2026.10.01", False), (100, "2026.09.01", False))}
    run(tmp_path, [SY], pages)
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST]
    assert results[0]["new"] == 0


def test_next_page_when_all_general_posts_are_new(tmp_path):
    pages = {
        # 같은 글이 고정 목록과 일반 목록에 함께 나온다(자동차대·조형대 목록).
        SY_LIST: sy_list((100, None, True), (100, "2026.10.03", False), (102, "2026.10.02", False)),
        SY_LIST + "?currentPageNo=2": sy_list((100, None, True), (99, "2026.09.20", False), (98, "2026.09.01", False)),
    }
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, SY_LIST + "?currentPageNo=2", sy(100), sy(102), sy(99)]
    assert results[0]["new"] == 3
    assert json.loads((tmp_path / "raw/www-notice-7/100/meta.json").read_text(encoding="utf-8"))["pinned"] is True


@pytest.mark.parametrize("page2", [404, "<html>빈 쪽</html>", sy_list((100, None, True))], ids=["404", "no-rows", "pinned-only"])
def test_empty_or_unreadable_next_page_is_end_of_list(tmp_path, page2):
    pages = {SY_LIST: sy_list((100, None, True), (101, "2026.10.01", False)), SY_LIST + "?currentPageNo=2": page2}
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got()[-2:] == [sy(100), sy(101)]  # 3쪽은 요청하지 않는다
    assert results[0]["error"] is None and results[0]["new"] == 2
    assert results[0]["notes"][0].startswith("2쪽") and "목록 끝" in results[0]["notes"][0]


def test_general_post_without_usable_date_is_fetched_but_stops_paging(tmp_path):
    # 날짜 칸이 비었거나 0001-01-01·내후년 같은 날짜는 모름으로 본다(10/15 정함: 받되 다음 쪽은 보지 않는다).
    pages = {SY_LIST: sy_list((103, None, False), (102, "0001.01.01", False), (101, "2028.01.01", False))}
    site, _, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, sy(103), sy(102), sy(101)]


def test_bad_post_number_is_not_saved(tmp_path):
    rows = (1234567890, "2026.10.01", False), ("0101", "2026.10.01", False), (100, "2026.09.01", False)
    pages = {SY_LIST: sy_list(*rows)}
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST]
    assert not (tmp_path / "raw").exists() and results[0]["notes"] == ["글번호 모양이 달라 건너뛴 글이 있다"] * 2


def test_detail_error_is_noted_and_not_saved(tmp_path):
    rows = (101, "2026.10.01", False), (100, "2026.10.01", False), (99, "2026.09.01", False)
    pages = {SY_LIST: sy_list(*rows), sy(101): 404}
    _, results, _ = run(tmp_path, [SY], pages)
    assert results[0]["new"] == 1 and "101번 상세를 받지 못했다" in results[0]["notes"][0]
    assert not (tmp_path / "raw/www-notice-7/101").exists()


def rss(*items):
    """board-v2 RSS. items: (글번호, 'Wed, 07 Oct 2026 10:00:00 +0900')"""
    xml = "".join(f"<item><link>{BV_LIST}{no}</link><title>글</title><pubDate>{d}</pubDate></item>" for no, d in items)
    return f"<rss><channel>{xml}</channel></rss>".encode()


def test_boardv2_uses_rss_and_list_page(tmp_path):
    pages = {
        BV_LIST + "rss": rss(
            (5801, "Wed, 07 Oct 2026 10:00:00 +0900"),
            (5802, "Thu, 08 Oct 2026 10:00:00 +0900"),  # 목록 1쪽에 없는 글
            (5700, "Tue, 01 Sep 2026 10:00:00 +0900"),  # 시작일 전
        ),
        BV_LIST: (FIXTURES / "board-v2/list-L1-biz.html").read_bytes(),
    }
    site, _, _ = run(tmp_path, [BV], pages, start=date(2026, 10, 3))
    got = site.got()
    assert got[:4] == [BV_LIST + "rss", BV_LIST, BV_LIST + "5801", BV_LIST + "5802"]
    # 고정 29건(2020년 글도)과 10-03 이후 일반글 8건(5801은 RSS에서 이미). 10-02 일반글이 있어 2쪽은 보지 않는다.
    assert len(got) == 2 + 2 + 29 + 8 and BV_LIST + "1601" in got
    assert BV_LIST + "5790" not in got and BV_LIST + "5700" not in got
    meta = json.loads((tmp_path / "raw/biz-notice/5801/meta.json").read_text(encoding="utf-8"))
    assert meta["list_date"] == "2026-10-07" and meta["pinned"] is False  # RSS 글도 목록에서 읽은 칸을 남긴다
    assert sorted(p.name for p in (tmp_path / "lists/biz-notice").iterdir()) == [
        "20261015-220000-p1.html",
        "20261015-220000-rss.xml",
    ]


@pytest.mark.parametrize("page1", [404, (FIXTURES / "board-v2/list-L2-cst.html").read_bytes()], ids=["404", "L2"])
def test_boardv2_list_error_still_uses_rss(tmp_path, page1):
    pages = {BV_LIST + "rss": rss((5801, "Wed, 07 Oct 2026 10:00:00 +0900")), BV_LIST: page1}
    site, results, _ = run(tmp_path, [BV], pages)
    assert site.got() == [BV_LIST + "rss", BV_LIST, BV_LIST + "5801"]
    assert results[0]["error"] is None and "RSS로만" in results[0]["notes"][0]


def test_failed_board_does_not_stop_others(tmp_path):
    sy_page = sy_list((101, "2026.10.01", False), (100, "2026.09.01", False))
    pages = {BV_LIST + "rss": b"<rss><channel></channel></rss>", SY_LIST: sy_page}
    _, results, stop = run(tmp_path, [BV, SY], pages)
    assert stop is None and "RSS에 글이 없다" in results[0]["error"]
    assert results[1] == {"key": "www-notice-7", "new": 1, "notes": [], "error": None}


def cms_list(*rows):
    """cms 목록 한 쪽. rows: (href 쿼리, 목록 날짜, 고정 여부)"""
    tr = "".join(
        f'<tr class="{"b-top-box" if pinned else ""}"><td>1</td><td><div class="b-title-box">'
        f'<a href="?{q}">글</a></div></td><td>{d}</td></tr>'
        for q, d, pinned in rows
    )
    return f'<table class="board-table"><tbody>{tr}</tbody></table>'


def test_cms_mirror_post_and_pinned_repeated_on_page2(tmp_path):
    pinned = ("mode=view&amp;articleNo=10", "2025-01-15", True)
    pages = {
        CMS_LIST: cms_list(
            pinned,
            ("mode=view&amp;articleNo=13", "2026-10-03", False),
            ("mode=view&amp;articleNo=12&amp;pid=12450", "2026-10-02", False),  # 본교 글의 미러
        ),
        CMS_LIST + "?mode=list&articleLimit=10&article.offset=10": cms_list(
            pinned, ("mode=view&amp;articleNo=11", "2026-08-01", False)
        ),
    }
    site, results, _ = run(tmp_path, [CMS], pages)
    view = CMS_LIST + "?mode=view&articleNo="
    assert site.got() == [CMS_LIST, CMS_LIST + "?mode=list&articleLimit=10&article.offset=10", view + "10", view + "13"]
    mirror = tmp_path / "raw/software-notice/12"
    assert not (mirror / "detail.html").exists()
    meta = json.loads((mirror / "meta.json").read_text(encoding="utf-8"))
    assert meta["url"] is None and meta["mirror_of"] == "12450" and results[0]["new"] == 3


def test_rise_ids_differing_only_in_case_get_their_own_folders(tmp_path):
    tr = '<tr><td>1</td><td class="article_title"><a href="{}"><p>글</p></a></td><td>2026-10-01</td></tr>'
    rows = "".join(tr.format(f"{RISE_LIST}&amp;do=view&amp;bwrite_id={i}") for i in ("ULDCm36L0Js9", "uldcm36l0js9"))
    pages = {RISE_LIST: f'<table class="board_list"><tbody>{rows}</tbody></table>'}
    site, results, _ = run(tmp_path, [RISE], pages)
    assert RISE_LIST + "&do=list&page=2" in site.got()  # 모두 새 글이라 2쪽(404, 목록 끝)도 본다
    folders = sorted(p.name for p in (tmp_path / "raw/rise-news").iterdir())
    assert folders == ["_u_l_d_cm36_l0_js9", "uldcm36l0js9"] and results[0]["new"] == 2
    meta = json.loads((tmp_path / "raw/rise-news/_u_l_d_cm36_l0_js9/meta.json").read_text(encoding="utf-8"))
    assert meta["no"] == "ULDCm36L0Js9"


def test_specbbs_board_is_skipped_without_requests(tmp_path):
    board = {**SY, "key": "www-thursday-lecture", "template": "specbbs"}
    site, results, _ = run(tmp_path, [board], {})
    assert site.sent == [] and results[0]["notes"][0].startswith("건너뜀")


@pytest.mark.parametrize("where", ["repo", "onedrive"])
def test_data_dir_in_repo_or_onedrive_stops_before_requests(tmp_path, where):
    data_dir = REPO / "data" if where == "repo" else tmp_path / "OneDrive - 국민대학교" / "data"
    site = Site({})
    fetcher = Fetcher("team@example.com", tmp_path / "state", transport=httpx.MockTransport(site))
    results, stop = collect([SY], fetcher, data_dir, START, now=lambda: NOW)
    assert site.sent == [] and results == [] and stop is not None and "KONNECT_DATA_DIR" in stop
    assert not data_dir.exists()


def test_403_skips_only_that_board_and_429_stops_all(tmp_path):
    pages = {SY_LIST: 403, CMS_LIST: cms_list(("mode=view&amp;articleNo=13", "2026-10-03", False))}
    _, results, stop = run(tmp_path, [SY, CMS], pages)
    assert stop is None and "403" in results[0]["error"] and results[1]["new"] == 1

    pages = {SY_LIST: 429, CMS_LIST: pages[CMS_LIST]}
    site, results, stop = run(tmp_path / "next", [SY, CMS], pages)
    assert stop is not None and "429" in stop and len(results) == 1
    assert not any(u.startswith(CMS_LIST) for u in site.got())
