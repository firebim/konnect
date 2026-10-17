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
SY = {"key": "www-notice-7", "engine": "syworks", "template": "syworks", "list_url": SY_LIST, "enabled": True}
BV_LIST = "https://biz.kookmin.ac.kr/community/notice/"
BV = {"key": "biz-notice", "engine": "boardv2", "template": "A", "list_url": BV_LIST, "enabled": True}
CMS_LIST = "https://software.kookmin.ac.kr/software/bulletin/notice.do"
CMS = {"key": "software-notice", "engine": "kmucms", "template": "kmucms", "list_url": CMS_LIST, "enabled": True}
RISE_LIST = "https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO"
RISE = {"key": "rise-news", "engine": "lincrise", "template": "lincrise", "list_url": RISE_LIST, "enabled": True}


class Site:
    """가짜 학교 사이트. pages: 주소 → 본문(글자·bytes), 상태 코드, httpx.Response, 낼 예외.
    그 밖의 상세 주소는 200, 나머지는 404다."""

    def __init__(self, pages):
        self.pages, self.sent = pages, []

    def __call__(self, request):
        url = str(request.url)
        self.sent.append(url)
        page = self.pages.get(url, b"<html>detail</html>" if DETAIL.search(url) else 404)
        if isinstance(page, Exception):
            raise page
        if isinstance(page, httpx.Response):
            return page
        return httpx.Response(page, text="") if isinstance(page, int) else httpx.Response(200, content=page)

    def got(self):
        """robots.txt를 뺀 요청 주소"""
        return [u for u in self.sent if not u.endswith("/robots.txt")]


def run(tmp_path, boards, pages, start=START, **options):
    site = Site(pages)
    t = [0.0]  # 가짜 시계. 간격을 기다리는 동안 시각만 앞으로 간다.
    fetcher = Fetcher(
        "team@example.com", tmp_path / "state", transport=httpx.MockTransport(site),
        clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s),
    )
    results, stop = collect(boards, fetcher, tmp_path, start, now=lambda: NOW, **options)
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
    assert not list(tmp_path.rglob("*.tmp"))  # meta.json은 임시 파일에 쓴 뒤 바꿔 넣는다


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
        SY_LIST + "?currentPageNo=2": sy_list(
            (100, None, True), (99, "2026.09.20", False), (98, "2026.09.01", False)
        ),
    }
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, SY_LIST + "?currentPageNo=2", sy(100), sy(102), sy(99)]
    assert results[0]["new"] == 3
    assert json.loads((tmp_path / "raw/www-notice-7/100/meta.json").read_text(encoding="utf-8"))["pinned"] is True


@pytest.mark.parametrize(
    "page2", [404, "<html>빈 쪽</html>", sy_list((100, None, True))], ids=["404", "no-rows", "pinned-only"]
)
def test_empty_or_unreadable_next_page_is_end_of_list(tmp_path, page2):
    pages = {SY_LIST: sy_list((100, None, True), (101, "2026.10.01", False)), SY_LIST + "?currentPageNo=2": page2}
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got()[-2:] == [sy(100), sy(101)]  # 3쪽은 요청하지 않는다
    assert results[0]["error"] is None and results[0]["new"] == 2
    assert results[0]["notes"][0].startswith("2쪽") and "목록 끝" in results[0]["notes"][0]


def test_general_post_without_usable_date_is_fetched_but_stops_paging(tmp_path):
    # 날짜 칸이 비었거나 0001-01-01·내후년 같은 날짜는 모름으로 본다(10/15 정함: 받되 다음 쪽은 보지 않는다).
    pages = {SY_LIST: sy_list((103, None, False), (102, "0001.01.01", False), (101, "2028.01.01", False))}
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, sy(103), sy(102), sy(101)]
    assert results[0]["notes"] == ["1쪽에 날짜를 모르는 일반글이 있어 다음 쪽을 보지 않았다"]
    _, results, _ = run(tmp_path, [SY], pages)
    assert results[0]["notes"] == []  # 이미 받은 글이면 메모를 다시 남기지 않는다


def test_bad_post_number_is_not_saved(tmp_path):
    rows = (1234567890, "2026.10.01", False), ("0101", "2026.10.01", False), (100, "2026.09.01", False)
    pages = {SY_LIST: sy_list(*rows)}
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST]
    assert not (tmp_path / "raw").exists() and results[0]["notes"] == ["글번호 모양이 달라 건너뛴 글이 있다"] * 2


LAB = "https://lab.kookmin.ac.kr/x"


@pytest.mark.parametrize(
    "detail, extra",
    [
        (404, {}),
        (httpx.Response(302, headers={"Location": LAB}), {LAB: 403}),  # 다른 학교 호스트로 이동했는데 403
        (httpx.Response(302, headers={"Location": sy(101)}), {}),  # 자기 자신으로 이동하는 고리
        (503, {}),  # 그 글만 깨짐(한 번)
        (httpx.ConnectError("연결 끊김"), {}),
        (httpx.Response(200, headers={"Content-Length": str(2**40)}), {}),  # 크기 상한을 넘는 응답
    ],
    ids=["404", "other-host-403", "redirect-loop", "5xx-once", "connect-error-once", "too-large"],
)
def test_one_failed_detail_does_not_stop_the_board(tmp_path, detail, extra):
    rows = (101, "2026.10.01", False), (100, "2026.10.01", False), (99, "2026.09.01", False)
    pages = {SY_LIST: sy_list(*rows), sy(101): detail, **extra}
    _, results, stop = run(tmp_path, [SY], pages)
    assert stop is None and results[0]["error"] is None
    assert results[0]["new"] == 1 and results[0]["notes"][0].startswith("101번 상세를 받지 못했다")
    assert not (tmp_path / "raw/www-notice-7/101").exists()  # 저장하지 않아 다음 실행에서 다시 본다
    assert (tmp_path / "raw/www-notice-7/100/meta.json").exists()


@pytest.mark.parametrize(
    "fail",
    [
        {sy(102): 403},  # 게시판 호스트가 멈춤
        {sy(102): 503, sy(101): 503},  # 연달아 두 번
        {sy(102): httpx.ConnectError("끊김"), sy(101): httpx.ConnectError("끊김")},
    ],
    ids=["board-host-403", "5xx-twice", "connect-error-twice"],
)
def test_board_host_trouble_stops_remaining_details(tmp_path, fail):
    # 게시판 호스트가 멈췄거나 힘들면 남은 상세를 요청하지 않는다. 받은 글은 남고 나머지는 다음 실행에서 본다.
    rows = (
        (103, "2026.10.03", False), (102, "2026.10.02", False), (101, "2026.10.01", False),
        (100, "2026.10.01", False), (99, "2026.09.01", False),
    )
    pages = {SY_LIST: sy_list(*rows), **fail}
    site, results, stop = run(tmp_path, [SY], pages)
    assert stop is None and results[0]["error"] is not None and results[0]["new"] == 1
    assert sy(100) not in site.got()
    assert (tmp_path / "raw/www-notice-7/103/meta.json").exists()


@pytest.mark.parametrize("trouble", [503, httpx.ConnectError("연결 끊김")], ids=["5xx", "connect-error"])
def test_next_page_trouble_is_resumed_next_run(tmp_path, trouble):
    # 표시 없이 1쪽 글만 저장하면, 다음 실행은 1쪽 글이 이미 받은 글이라 2쪽 이후를 영영 보지 않는다.
    page2 = SY_LIST + "?currentPageNo=2"
    pages = {SY_LIST: sy_list((102, "2026.10.02", False), (101, "2026.10.01", False)), page2: trouble}
    _, results, _ = run(tmp_path, [SY], pages)
    assert results[0]["new"] == 2 and "이어 본다" in results[0]["error"]
    resume = tmp_path / "state/resume-www-notice-7.txt"
    assert resume.read_text(encoding="utf-8") == "2026-10-15 * 0\n"  # 어디까지 빠졌는지 몰라 시작일까지 넘긴다

    pages[page2] = sy_list((100, "2026.09.30", False), (99, "2026.09.01", False))
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, page2, sy(100)]
    assert results[0]["error"] is None and not resume.exists()


def test_boardv2_list_5xx_still_uses_rss_and_resumes(tmp_path):
    pages = {BV_LIST + "rss": rss((5801, "Wed, 07 Oct 2026 10:00:00 +0900")), BV_LIST: 500}
    site, results, _ = run(tmp_path, [BV], pages)
    assert BV_LIST + "5801" in site.got() and "이어 본다" in results[0]["error"]
    assert (tmp_path / "state/resume-biz-notice.txt").exists()


def test_stopped_details_are_resumed_next_run(tmp_path):
    # 2쪽 글의 상세 두 건이 연달아 503이라 남은 상세를 멈췄다. 다음 실행은 1쪽 글이 이미 받은 글이어도 2쪽을 다시 본다.
    page2 = SY_LIST + "?currentPageNo=2"
    pages = {
        SY_LIST: sy_list((105, "2026.10.05", False), (104, "2026.10.04", False)),
        page2: sy_list((103, "2026.10.03", False), (102, "2026.10.02", False), (100, "2026.09.01", False)),
        sy(104): 503,
        sy(103): 503,
    }
    _, results, _ = run(tmp_path, [SY], pages)
    assert results[0]["new"] == 1 and results[0]["error"] is not None
    resume = tmp_path / "state/resume-www-notice-7.txt"
    assert resume.read_text(encoding="utf-8") == "2026-10-15 2 0\n"  # 받을 글이 있던 2쪽까지만 다시 본다

    del pages[sy(104)], pages[sy(103)]
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, page2, sy(104), sy(103), sy(102)]
    assert results[0] == {"key": "www-notice-7", "new": 3, "notes": [], "error": None} and not resume.exists()


def test_resume_mark_written_by_hand_is_only_checked_for_existence(tmp_path):
    # 사람이 메모장으로 만든 표시(BOM, 빈 파일)도 읽지 않고 있는지만 본다.
    (tmp_path / "state").mkdir()
    (tmp_path / "state/resume-www-notice-7.txt").write_bytes(b"\xef\xbb\xbf")
    (tmp_path / "raw/www-notice-7/102").mkdir(parents=True)
    (tmp_path / "raw/www-notice-7/102/meta.json").write_text("{}", encoding="utf-8")
    page2 = SY_LIST + "?currentPageNo=2"
    pages = {
        SY_LIST: sy_list((102, "2026.10.02", False)),
        page2: sy_list((101, "2026.10.01", False), (100, "2026.09.01", False)),
    }
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, page2, sy(101)] and results[0]["new"] == 1


def test_detail_not_to_request_keeps_meta_and_is_not_retried(tmp_path):
    pages = {
        SY_LIST: sy_list((101, "2026.10.01", False), (99, "2026.09.01", False)),
        sy(101): httpx.Response(302, headers={"Location": "https://portal.kookmin.ac.kr/login"}),  # 로그인 호스트
    }
    _, results, _ = run(tmp_path, [SY], pages)
    post = tmp_path / "raw/www-notice-7/101"
    assert not (post / "detail.html").exists()
    assert "skipped" in json.loads((post / "meta.json").read_text(encoding="utf-8"))
    assert "meta.json만 남겼다" in results[0]["notes"][0]
    site, _, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST]


def test_detail_redirect_records_final_url(tmp_path):
    login = "https://www.kookmin.ac.kr/member/login.do"
    pages = {
        SY_LIST: sy_list((101, "2026.10.01", False), (99, "2026.09.01", False)),
        sy(101): httpx.Response(302, headers={"Location": login}),
        login: b"<html>LOGIN</html>",
    }
    _, results, _ = run(tmp_path, [SY], pages)
    meta = json.loads((tmp_path / "raw/www-notice-7/101/meta.json").read_text(encoding="utf-8"))
    assert meta["url"] == sy(101) and meta["final_url"] == login
    assert results[0]["notes"] == ["101번 상세가 다른 주소로 이동했다"]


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
    assert meta["rss_posted"] == "2026-10-07T10:00:00+09:00"
    assert sorted(p.name for p in (tmp_path / "lists/biz-notice").iterdir()) == [
        "20261015-220000-p1.html",
        "20261015-220000-rss.xml",
    ]


def bv_list(*rows):
    """board-v2 목록 L1형 한 쪽. rows: (글번호, 목록 날짜 '2026-10-01')"""
    ul = "".join(
        f'<ul><li class="number">1</li><li class="subject"><a href="./{no}">글</a></li><li class="date">{d}</li></ul>'
        for no, d in rows
    )
    return f'<div class="list-tbody">{ul}</div>'


def test_boardv2_next_page(tmp_path):
    pages = {
        BV_LIST + "rss": rss((5801, "Wed, 07 Oct 2026 10:00:00 +0900")),
        BV_LIST: bv_list((5801, "2026-10-07"), (5800, "2026-10-06")),
        BV_LIST + "?pn=1": bv_list((5799, "2026-10-05"), (5700, "2026-09-01")),  # 0부터 세므로 2쪽은 pn=1
    }
    site, _, _ = run(tmp_path, [BV], pages)
    assert site.got() == [
        BV_LIST + "rss", BV_LIST, BV_LIST + "?pn=1", BV_LIST + "5801", BV_LIST + "5800", BV_LIST + "5799"
    ]


# 목록 모양을 모르는 쪽(글 행 없음). L2 fixture로 시험했는데 11번이 L2를 읽게 돼서 바꿨다.
@pytest.mark.parametrize("page1", [404, bv_list().replace("list-tbody", "list-body")], ids=["404", "unknown"])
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


def test_too_large_list_fails_only_that_board(tmp_path):
    pages = {
        SY_LIST: httpx.Response(200, headers={"Content-Length": str(2**40)}),  # 크기 상한을 넘는 목록
        BV_LIST + "rss": rss((5801, "Wed, 07 Oct 2026 10:00:00 +0900")),
    }
    _, results, stop = run(tmp_path, [SY, BV], pages)
    assert stop is None and "상한" in results[0]["error"]
    assert results[1]["error"] is None and results[1]["new"] == 1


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
    page2 = CMS_LIST + "?mode=list&articleLimit=10&article.offset=10"
    assert site.got() == [CMS_LIST, page2, view + "10", view + "13"]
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
    assert "429" in results[0]["error"]  # 실행 기록에서 어느 게시판에서 멈췄는지 보인다
    assert not any(u.startswith(CMS_LIST) for u in site.got())


def test_disabled_board_is_not_requested(tmp_path):
    site, results, _ = run(tmp_path, [{**SY, "enabled": False}], {SY_LIST: sy_list((101, "2026.10.01", False))})
    assert site.sent == [] and results == []


def test_write_error_stops_and_keeps_earlier_results(tmp_path):
    (tmp_path / "lists").mkdir()
    (tmp_path / "lists/software-notice").write_text("폴더 자리에 파일", encoding="utf-8")  # 목록을 저장할 수 없다
    pages = {
        SY_LIST: sy_list((101, "2026.10.01", False), (99, "2026.09.01", False)),
        CMS_LIST: cms_list(("mode=view&amp;articleNo=13", "2026-10-03", False)),
    }
    site, results, stop = run(tmp_path, [SY, CMS, RISE], pages)
    assert stop is not None and stop.startswith("원본 폴더에 쓰지 못했다")
    assert results[0]["new"] == 1 and results[1]["error"] == stop and len(results) == 2
    assert not any(u.startswith(RISE_LIST) for u in site.got())


def test_stopped_details_on_page1_are_resumed_after_new_posts_push_them(tmp_path):
    # 1쪽만 본 실행이 끊겼고, 다음 실행 전에 새 글이 올라와 못 받은 글이 2쪽으로 밀렸다.
    page2 = SY_LIST + "?currentPageNo=2"
    first = {
        SY_LIST: sy_list((105, "2026.10.05", False), (104, "2026.10.04", False), (103, "2026.10.03", False),
                         (99, "2026.09.01", False)),
        sy(104): 503,
        sy(103): 503,
    }
    run(tmp_path, [SY], first)
    assert (tmp_path / "state/resume-www-notice-7.txt").read_text(encoding="utf-8") == "2026-10-15 1 0\n"
    later = {
        SY_LIST: sy_list((108, "2026.10.08", False), (107, "2026.10.07", False), (106, "2026.10.06", False),
                         (105, "2026.10.05", False)),
        page2: sy_list((104, "2026.10.04", False), (103, "2026.10.03", False), (99, "2026.09.01", False)),
    }
    site, results, _ = run(tmp_path, [SY], later)
    assert site.got() == [SY_LIST, page2, sy(108), sy(107), sy(106), sy(104), sy(103)]
    assert results[0]["error"] is None


def test_one_skipped_deep_post_is_tried_once_more(tmp_path):
    page2 = SY_LIST + "?currentPageNo=2"
    pages = {
        SY_LIST: sy_list((105, "2026.10.05", False), (104, "2026.10.04", False)),
        page2: sy_list((103, "2026.10.03", False), (102, "2026.10.02", False), (99, "2026.09.01", False)),
        sy(103): 503,  # 그 순간만 실패
    }
    _, results, _ = run(tmp_path, [SY], pages)
    resume = tmp_path / "state/resume-www-notice-7.txt"
    assert results[0]["new"] == 3 and resume.read_text(encoding="utf-8") == "2026-10-15 2 0\n"
    del pages[sy(103)]
    site, _, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, page2, sy(103)] and not resume.exists()


def test_resume_stopped_by_unknown_date_keeps_the_mark(tmp_path):
    (tmp_path / "state").mkdir()
    resume = tmp_path / "state/resume-www-notice-7.txt"
    resume.write_text("2026-10-15 3 0\n", encoding="utf-8")
    pages = {SY_LIST: sy_list((105, None, False), (104, "2026.10.04", False))}  # 1쪽에 날짜를 모르는 새 글
    site, _, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, sy(105), sy(104)]
    assert resume.read_text(encoding="utf-8") == "2026-10-15 3 1\n"  # 3쪽까지 못 갔으니 다음에 또 본다


def test_resume_mark_tried_too_often_is_dropped_and_reported(tmp_path):
    # 계속 실패하는 글이 있으면 표시가 남아 실행마다 쪽을 넘긴다. 12번 이어 봐도 안 끝나면 지우고 알린다.
    (tmp_path / "state").mkdir()
    resume = tmp_path / "state/resume-www-notice-7.txt"
    resume.write_text("2026-10-11 * 12\n", encoding="utf-8")
    (tmp_path / "raw/www-notice-7/102").mkdir(parents=True)
    (tmp_path / "raw/www-notice-7/102/meta.json").write_text("{}", encoding="utf-8")
    page2 = SY_LIST + "?currentPageNo=2"
    pages = {SY_LIST: sy_list((102, "2026.10.02", False)), page2: sy_list((101, "2026.10.01", False))}
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST] and not resume.exists()  # 이어 보지 않으므로 이미 받은 102번에서 멈춘다
    assert "12번" in results[0]["error"] and "12번" in results[0]["notes"][0]  # 뒤 오류에 덮여도 메모에 남는다


def test_resume_mark_counts_runs_not_days(tmp_path):
    # 첫 수집 뒤 며칠 동안 실행이 없었어도 표시는 남아 있다가 다음 실행이 이어 본다.
    (tmp_path / "state").mkdir()
    resume = tmp_path / "state/resume-www-notice-7.txt"
    resume.write_text("2026-10-01 2 0\n", encoding="utf-8")
    (tmp_path / "raw/www-notice-7/102").mkdir(parents=True)
    (tmp_path / "raw/www-notice-7/102/meta.json").write_text("{}", encoding="utf-8")
    page2 = SY_LIST + "?currentPageNo=2"
    pages = {
        SY_LIST: sy_list((102, "2026.10.02", False)),
        page2: sy_list((101, "2026.10.01", False), (99, "2026.09.01", False)),
    }
    site, results, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, page2, sy(101)] and results[0]["error"] is None and not resume.exists()


def test_resume_passes_saved_posts_without_dates(tmp_path):
    # 이어 보는 범위에서는 날짜를 모르는 이미 받은 글이 있어도 멈추지 않는다.
    (tmp_path / "state").mkdir()
    resume = tmp_path / "state/resume-www-notice-7.txt"
    resume.write_text("2026-10-15 2 0\n", encoding="utf-8")
    (tmp_path / "raw/www-notice-7/105").mkdir(parents=True)
    (tmp_path / "raw/www-notice-7/105/meta.json").write_text("{}", encoding="utf-8")
    page2 = SY_LIST + "?currentPageNo=2"
    pages = {
        SY_LIST: sy_list((105, None, False)),
        page2: sy_list((103, "2026.10.03", False), (99, "2026.09.01", False)),
    }
    site, _, _ = run(tmp_path, [SY], pages)
    assert site.got() == [SY_LIST, page2, sy(103)] and not resume.exists()


def test_page_limit_stops_paging(tmp_path):
    site = Site({
        SY_LIST: sy_list((102, "2026.10.02", False)),
        SY_LIST + "?currentPageNo=2": sy_list((101, "2026.10.01", False)),
    })
    t = [0.0]
    fetcher = Fetcher(
        "team@example.com", tmp_path / "state", transport=httpx.MockTransport(site),
        clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s),
    )
    resume = tmp_path / "state/resume-www-notice-7.txt"
    resume.parent.mkdir()
    resume.write_text("2026-10-15 * 0\n", encoding="utf-8")  # 시작일까지 이어 보는 중
    results, _ = collect([SY], fetcher, tmp_path, START, now=lambda: NOW, max_pages=2)
    assert site.got() == [SY_LIST, SY_LIST + "?currentPageNo=2", sy(102), sy(101)]  # 3쪽은 요청하지 않는다
    assert "상한 2쪽" in results[0]["error"]
    # 다음 실행도 상한까지만 보므로 표시를 남기지 않는다. 남기면 같은 쪽을 12번 헛되이 다시 넘긴다.
    assert not resume.exists()


def test_failed_post_on_page1_leaves_no_mark(tmp_path):
    # 1쪽은 실행마다 보므로, 1쪽 글 하나가 실패해도 이어 보기 표시는 필요 없다.
    pages = {SY_LIST: sy_list((102, "2026.10.02", False), (101, "2026.10.01", False), (99, "2026.09.01", False)),
             sy(102): 503}
    _, results, _ = run(tmp_path, [SY], pages)
    assert results[0]["new"] == 1 and not (tmp_path / "state/resume-www-notice-7.txt").exists()


# 작년 9~10월 시험 데이터(4-4절). 기간은 2025-09-01~2025-10-31이다.
def test_test_data_pages_back_and_saves_only_posts_in_period(tmp_path):
    sy_p = SY_LIST + "?currentPageNo={}"
    pages = {
        SY_LIST: sy_list((300, None, True), (299, "2026.10.01", False), (298, "2025.11.01", False)),
        sy_p.format(2): sy_list((300, None, True), (297, "2025.10.31", False), (296, None, False), (295, "2025.09.01", False)),
        sy_p.format(3): sy_list((294, "2025.08.31", False), (293, "2025.08.01", False)),
    }
    site, results, stop = run(tmp_path, [SY], pages, start=None, test_data=True)
    assert stop is None
    assert results == [{"key": "www-notice-7", "new": 2, "notes": ["3쪽에서 기간 앞 글이 나와 멈췄다"], "error": None}]
    # 고정글·기간 밖·날짜 모르는 글은 받지 않는다. 3쪽에 기간 앞 일반글이 있어 4쪽은 보지 않는다.
    assert site.got() == [SY_LIST, sy_p.format(2), sy_p.format(3), sy(297), sy(295)]
    assert sorted(p.name for p in (tmp_path / "test-raw/www-notice-7").iterdir()) == ["295", "297"]
    assert len(list((tmp_path / "test-lists/www-notice-7").iterdir())) == 3
    # 평소 원본과 이어 보기 표시는 건드리지 않는다.
    assert not (tmp_path / "raw").exists() and not (tmp_path / "lists").exists()
    assert not list((tmp_path / "state").glob("resume-*"))


def test_test_data_copies_raw_posts_and_does_not_request_saved_posts_again(tmp_path):
    pages = {SY_LIST: sy_list((101, "2025.10.01", False), (100, "2025.09.30", False), (99, "2025.08.01", False))}
    saved = tmp_path / "raw/www-notice-7/101"  # 평소 원본에 있는 글(오래 고정된 글)
    saved.mkdir(parents=True)
    (saved / "detail.html").write_bytes(b"<html>raw</html>")
    (saved / "files").mkdir()
    (saved / "files/poster.txt").write_text("뽑은 글자")
    (saved / "meta.json").write_text('{"no": "101"}')
    site, results, _ = run(tmp_path, [SY], pages, start=None, test_data=True)
    assert site.got() == [SY_LIST, sy(100)]  # 101은 요청하지 않고 복사한다
    copy = tmp_path / "test-raw/www-notice-7/101"
    assert (copy / "detail.html").read_bytes() == b"<html>raw</html>" and (copy / "meta.json").read_text() == '{"no": "101"}'
    assert (copy / "files/poster.txt").read_text() == "뽑은 글자" and not (copy / "meta.json.tmp").exists()
    assert results[0]["new"] == 2 and "평소 원본(raw)에서 요청 없이 복사한 글: 101" in results[0]["notes"]
    site, results, _ = run(tmp_path, [SY], pages, start=None, test_data=True)  # 다시 돌리면 목록만 다시 본다
    assert site.got() == [SY_LIST] and results[0]["new"] == 0


def test_normal_run_does_not_request_test_data_posts_again(tmp_path):
    pages = {CMS_LIST: cms_list(("mode=view&amp;articleNo=10", "2025-10-01", True))}  # 기간 안의 고정글
    run(tmp_path, [CMS], pages, start=None, test_data=True)
    site, results, _ = run(tmp_path, [CMS], pages)
    assert site.got() == [CMS_LIST] and results[0]["new"] == 0 and not (tmp_path / "raw").exists()


def test_test_data_boardv2_pages_list_and_uses_rss_date_when_list_has_none(tmp_path):
    pages = {
        BV_LIST + "rss": rss((5801, "Wed, 07 Oct 2026 10:00:00 +0900"), (5500, "Wed, 01 Oct 2025 10:00:00 +0900")),
        BV_LIST: bv_list((5801, "2026-10-07"), (5600, "2025-11-03")),
        BV_LIST + "?pn=1": bv_list((5500, ""), (5400, "2025-09-02"), (5300, "2025-08-29")),  # 교양대처럼 날짜 칸이 빈 글
    }
    site, results, _ = run(tmp_path, [BV], pages, start=None, test_data=True)
    assert site.got() == [BV_LIST + "rss", BV_LIST, BV_LIST + "?pn=1", BV_LIST + "5500", BV_LIST + "5400"]
    assert results[0]["new"] == 2 and results[0]["error"] is None


def test_test_data_boardv2_rss_failure_still_uses_list(tmp_path):
    pages = {BV_LIST + "rss": 404, BV_LIST: bv_list((5400, "2025-09-02"), (5300, "2025-08-29"))}
    site, results, _ = run(tmp_path, [BV], pages, start=None, test_data=True)
    assert site.got()[-1] == BV_LIST + "5400" and results[0]["error"] is None
    assert results[0]["notes"][0].startswith("RSS를 읽지 못해")


@pytest.mark.parametrize("page1", [503, bv_list().replace("list-tbody", "list-body")], ids=["5xx", "unknown"])
def test_test_data_boardv2_page1_failure_fails_the_board(tmp_path, page1):
    # 평소에는 RSS로만 새 글을 고르지만, RSS는 작년 9~10월까지 가지 않으므로 그 게시판의 실패로 알린다.
    pages = {BV_LIST + "rss": rss((5500, "Wed, 01 Oct 2025 10:00:00 +0900")), BV_LIST: page1}
    site, results, _ = run(tmp_path, [BV], pages, start=None, test_data=True)
    assert results[0]["error"] and site.got()[-1] == BV_LIST and not (tmp_path / "test-raw").exists()


@pytest.mark.parametrize(
    "page2, error, saved",
    [
        (503, "2쪽 목록을 받지 못했다", [101]),
        (sy_list((100, "2025.10.01", False)), "상한 2쪽", [101, 100]),
        (404, "2쪽에서 목록이 끝났다", [101]),  # 깊은 쪽이 잠깐 404면 기간 글이 빠졌을 수 있다
        (sy_list((100, None, False)), "2쪽 일반글의 날짜를 하나도 몰라", [101]),
    ],
    ids=["5xx", "page-limit", "ended-early", "no-dates"],
)
def test_test_data_possible_gaps_are_errors_and_keep_earlier_posts(tmp_path, page2, error, saved):
    # 시험 데이터는 한 번만 돌리므로, 기간 글이 빠졌을 수 있으면 실행이 1을 돌려주게 error로 알린다.
    pages = {SY_LIST: sy_list((101, "2025.10.02", False)), SY_LIST + "?currentPageNo=2": page2}
    site, results, _ = run(tmp_path, [SY], pages, start=None, test_data=True, max_pages=2)
    assert error in results[0]["error"] and [u for u in site.got() if "view.do" in u] == [sy(no) for no in saved]
    assert SY_LIST + "?currentPageNo=3" not in site.got()
    assert not list((tmp_path / "state").glob("resume-*"))  # 다시 돌리면 1쪽부터 넘긴다


def test_test_data_failed_detail_is_an_error(tmp_path):
    pages = {SY_LIST: sy_list((101, "2025.10.02", False), (100, "2025.10.01", False), (99, "2025.08.01", False)),
             sy(101): 503}
    _, results, _ = run(tmp_path, [SY], pages, start=None, test_data=True)
    assert results[0]["new"] == 1 and "상세 1건을 받지 못했다" in results[0]["error"]
