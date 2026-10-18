# board-v2 RSS·목록 L1~L7형 읽기(collect 명세 4-1절) 시험. 기대값은 fixtures를 열어 확인한 값이다.
import gc
import time
from datetime import date, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from konnect.crawler.engines.boardv2 import BODIES, HEADS, parse_detail, parse_list, parse_rss
from konnect.crawler.engines.common import unknown_template
from konnect.crawler.fetch import KST

FIXTURES = Path(__file__).parent / "fixtures" / "board-v2"
RSS_URL = "https://innovation.kookmin.ac.kr/board/notice/rss"
LIST_URL = "https://biz.kookmin.ac.kr/community/notice/"


def test_rss_innovation():
    posts = parse_rss((FIXTURES / "rss-innovation.xml").read_bytes(), RSS_URL)
    assert len(posts) == 18
    assert posts[0] == {
        "no": "18",
        "url": "https://innovation.kookmin.ac.kr/board/notice/18",
        "title": "2022 국민대학교 대학혁신지원사업 성과 페스타 동영상 게재 안내",
        "posted": datetime(2023, 5, 15, 14, 24, 7, tzinfo=KST),
    }
    assert posts[-1]["no"] == "1"
    assert posts[-1]["title"] == "2020 대학혁신지원사업 총괄협의회 서포터즈 모집 공고"
    assert posts[-1]["posted"] == datetime(2020, 6, 30, 17, 31, 37, tzinfo=KST)
    assert "홍길동" not in str(posts)  # <author>는 읽지 않는다(6-2절).


def _item(link="7", pub="Mon, 15 May 2023 05:24:07 +0000", desc=""):
    return (
        f"<item><title>글</title><link>{link}</link><description>{desc}</description>"
        f"<author>홍길동</author><pubDate>{pub}</pubDate></item>"
    )


def _rss(items=None, head='<?xml version="1.0" encoding="UTF-8"?>', doctype="", **item):
    return f'{head}{doctype}<rss version="2.0"><channel>{items or _item(**item)}</channel></rss>'.encode()


def test_rss_pubdate_to_kst():
    posted = parse_rss(_rss(), RSS_URL)[0]["posted"]
    assert posted == datetime(2023, 5, 15, 14, 24, 7, tzinfo=KST)
    assert posted.utcoffset() == KST.utcoffset(None)  # 같은 순간이 아니라 한국 시각으로 바꿨는지 본다.


def test_rss_with_control_char_reads_all_items():
    # 한글 문서에서 붙여 넣은 제어 글자(XML 1.0이 받지 않음)가 글 하나에 있어도 RSS 전체를 읽는다.
    posts = parse_rss(_rss(_item(link="8", desc="붙여 넣은" + chr(0x0B) + "글") + _item(link="7")), RSS_URL)
    assert [p["no"] for p in posts] == ["8", "7"]
    # 지우지 않고 공백으로 바꾼다. 지우면 글번호 '1', '2'가 다른 글 12가 된다.
    with pytest.raises(ValueError, match="글 주소"):
        parse_rss(_rss(link="1" + chr(0x0B) + "2"), RSS_URL)


def test_rss_needs_bytes():
    # 글자로 풀어 넘기면 XML 선언의 인코딩을 못 따른다. 부르는 코드의 실수라서 ValueError가 아니다.
    with pytest.raises(TypeError, match="bytes"):
        parse_rss(_rss().decode(), RSS_URL)


# 엔티티 폭탄(billion laughs): 10단계로 펼치면 10의 10제곱 글자가 된다.
BOMB = "".join(['<!ENTITY e0 "0123456789">', *(f'<!ENTITY e{i} "{f"&e{i - 1};" * 10}">' for i in range(1, 10))])


@pytest.mark.parametrize(
    "xml, reason",
    [
        (b"<rss><channel>", "XML"),
        (_rss(head='<?xml version="1.0" encoding="x-bogus"?>'), "XML"),  # 모르는 인코딩 이름
        (_rss(doctype=f"<!DOCTYPE rss [{BOMB}]>", link="&e9;"), "XML"),
        (_rss(doctype='<!DOCTYPE rss [<!ENTITY x SYSTEM "file:///C:/Windows/win.ini">]>', link="&x;"), "XML"),
        (b'<rss version="2.0"><channel></channel></rss>', "글이 없다"),
        (_rss(link="https://evil.example/board/notice/7"), "글 주소"),
        (_rss(link="https://innovation.kookmin.ac.kr@evil.example/board/notice/7"), "글 주소"),
        (_rss(link="https://innovation.kookmin.ac.kr:443/board/notice/7"), "글 주소"),
        (_rss(link="http://innovation.kookmin.ac.kr/board/notice/7"), "글 주소"),
        (_rss(link="../other/7"), "글 주소"),  # 다른 게시판
        (_rss(link="07"), "글 주소"),  # 같은 글이 폴더 둘이 된다.
        (_rss(link="1000000000"), "글 주소"),  # 10자리. 폴더 이름과 DB 정수 칸이 된다.
        (_rss(link=""), "글 주소"),
        (_rss(pub=""), "pubDate"),
        (_rss(pub="Mon, 15 May 2023 14:24:07 -0000"), "pubDate"),  # 시간대를 모른다.
        (_rss(pub="Mon, 32 May 2023 14:24:07 +0900"), "pubDate"),
        (_rss(pub="Fri, 31 Dec 9999 23:59:59 -1200"), "pubDate"),  # 한국 시간으로 바꾸면 9999년을 넘는다.
    ],
)
def test_rss_raises_when_items_are_wrong(xml, reason):
    # 글을 건너뛰면 그 글이 조용히 빠지므로 오류를 낸다. 엔티티는 펼치거나 파일을 읽지 않고 오류를 낸다.
    with pytest.raises(ValueError, match=reason):
        parse_rss(xml, RSS_URL)


def test_list_l1_biz():
    posts = parse_list((FIXTURES / "list-L1-biz.html").read_text(encoding="utf-8"), LIST_URL)
    assert len(posts) == 39
    assert sum(p["pinned"] for p in posts) == 29
    assert posts[0] == {
        "no": "5792",
        "url": LIST_URL + "5792",
        "title": "2026학년도 2학기 구학적 유지 신청 안내(재무금융전공/회계학전공/경영정…",  # 목록 제목은 잘려 있다.
        "pinned": True,
        "label": None,
        "list_date": date(2026, 10, 6),
    }
    # 첫 일반글. 라벨은 제목에서 빼서 따로 둔다.
    assert posts[29] == {
        "no": "5801",
        "url": LIST_URL + "5801",
        "title": "한국디자인진흥원 직원(기능직, 공무직, 기간제) 공개·제한 채용(10/16)",
        "pinned": False,
        "label": "취업",
        "list_date": date(2026, 10, 7),
    }
    assert "홍길동" not in str(posts)  # 작성자 칸은 읽지 않는다(6-2절).


def _brief(post):
    return post["no"], post["title"], post["pinned"], post["list_date"]


@pytest.mark.parametrize(
    "name, list_url, total, pinned, first, first_normal",
    [
        (  # L2 표. 날짜가 두 자리 연도(26.10.06)다.
            "list-L2-cst.html", "https://cst.kookmin.ac.kr/community/notice/", 19, 9,
            ("602", "2026학년도 2학기 연구윤리 및 생명윤리(IRB) 교육 안내", True, date(2026, 10, 6)),
            ("594", "서울워터 잡페어(물산업 일자리 박람회) 개최 안내", False, date(2026, 9, 11)),
        ),
        (  # L3. 제목 앞 '[평생교육고도화]'는 <b> 라벨이 아니라 제목 글자다.
            "list-L3-gds.html", "https://gds.kookmin.ac.kr/information/notice/", 25, 15,
            ("4335", "2027학년도 전기 일반대학원 신입생 모집 안내", True, date(2026, 10, 1)),
            (
                "4337",
                "[평생교육고도화] 2차년도 서울 앵커 「생성형 AI 기반 직무 기초 콘텐츠 활용 과정」 강의 프로그램 홍보",
                False,
                date(2026, 10, 7),
            ),
        ),
        (  # L4. 원문이 '<SAKU + G-SAKU 2026 Fall Semester Lecture:3>'를 이스케이프하지 않아 태그로 읽힌다(브라우저도 같다).
            "list-L4-archi.html", "https://archi.kookmin.ac.kr/life/notice/", 20, 10,
            ("89", "국민대 홍길동 교수 공동연구진, 美 토목학회(ASCE) 최우수 논문상 수상AI 기반 건설 프로젝트 역할 자동 분류 모델 개발",
             True, date(2026, 10, 7)),
            ("84", "의존학교", False, date(2026, 9, 10)),
        ),
        (  # L5. 고정공지는 옆 상자에만 있다.
            "list-L5-auto.html", "https://auto.kookmin.ac.kr/board/notice/", 20, 10,
            ("3065", "[10.12. ~ 10.16. 17:00] (재) 명문 해외연수 프로그램 참가자 모집 안내", True, date(2026, 9, 29)),
            ("3071", "[LG사이언스파크] 디스커버리투어_저학년 특집 신청자 모집(~10/16 14시)", False, date(2026, 10, 7)),
        ),
        (  # L6. 고정공지는 <aside>에만 있다.
            "list-L6-design.html", "https://design.kookmin.ac.kr/sangsang/notice/", 15, 5,
            ("44", "상상공방 운영 시간표 안내(26.8.18-26.12.18) 및 사용 예약", True, date(2026, 8, 13)),
            ("46", "상상공방 안전교육 일정 안내 및 예약(2026년 10월)", False, date(2026, 9, 28)),
        ),
    ],
)
def test_list_l2_to_l6(name, list_url, total, pinned, first, first_normal):
    posts = parse_list((FIXTURES / name).read_text(encoding="utf-8"), list_url)
    assert len(posts) == total
    assert sum(p["pinned"] for p in posts) == pinned
    assert all(p["pinned"] for p in posts[:pinned])  # 고정글이 앞에 모여 있다.
    assert (_brief(posts[0]), _brief(posts[pinned])) == (first, first_normal)
    assert all(p["url"] == list_url + p["no"] and p["label"] is None for p in posts)


def test_list_l2_startup():
    # L2 표인데 제목 칸 클래스가 title이다(cst는 subject). 일반글 제목 앞에는 <b>[라벨]</b>이 붙고 날짜는 같은 넷째 칸이다.
    url = "https://startup.kookmin.ac.kr/board/notice/"
    posts = parse_list((FIXTURES / "list-L2-startup.html").read_text(encoding="utf-8"), url)
    assert len(posts) == 17
    assert sum(p["pinned"] for p in posts) == 7
    assert all(p["pinned"] for p in posts[:7])
    assert posts[0] == {
        "no": "236",
        "url": url + "236",
        "title": "창업지원단 지암 이노베이터즈 - 공업디자인학과 '이음'프로젝트 2022 봄 …",
        "pinned": True,
        "label": None,
        "list_date": date(2022, 6, 20),
    }
    assert posts[7] == {
        "no": "241",
        "url": url + "241",
        "title": "2022 유니버설 디자인, 혁신 창업아이디어 경…",
        "pinned": False,
        "label": "창업지원단소식",
        "list_date": date(2022, 8, 29),
    }
    assert posts[12]["label"] == "창업정보알림"
    # 칸이 밀리면(조회수 칸이 날짜 자리에 오면) 날짜 오류가 나거나 아래 날짜가 달라진다.
    assert [(p["no"], p["list_date"].isoformat()) for p in posts] == [
        ("236", "2022-06-20"), ("235", "2022-05-31"), ("234", "2022-05-12"), ("233", "2022-05-09"),
        ("231", "2022-04-27"), ("228", "2022-02-24"), ("227", "2022-02-16"), ("241", "2022-08-29"),
        ("240", "2022-08-10"), ("239", "2022-07-12"), ("238", "2022-07-11"), ("237", "2022-06-21"),
        ("232", "2022-04-28"), ("230", "2022-04-19"), ("229", "2022-04-19"), ("226", "2022-02-10"),
        ("225", "2022-01-25"),
    ]


# 고정 상자의 7번 글이 본문 목록에도 있는 L5·L6 페이지
L5_PAGE = (
    '<div class="aside-list-type01 list-r"><ul><li class="aside-list">'
    '<a href="7"><span>2026.10.01</span><strong>고정</strong></a></li></ul></div>'
    '<div class="list-type01 list-l"><ul>'
    '<li><a href="7"><span class="list01-date">2026.10.01</span><strong class="list01-tit">고정</strong></a></li>'
    '<li><a href="8"><span class="list01-date">2026.10.02</span><strong class="list01-tit">일반</strong></a></li>'
    "</ul></div>"
)
L6_PAGE = (
    '<aside><div class="slider-notice"><div class="swiper-slide">'
    '<a href="./7"><p>고정</p><span class="date">2026-10-01</span></a></div></div></aside>'
    '<ul class="article-list">'
    '<li><a href="./7"><strong class="title">고정</strong><div class="info"><span>No. 7</span><span>2026-10-01</span></div></a></li>'
    '<li><a href="./8"><strong class="title">일반</strong><div class="info"><span>No. 8</span><span>2026-10-02</span></div></a></li>'
    "</ul>"
)


def test_list_l7_dormitory_fixture():
    # 실제 생활관 목록 1쪽. 고정 행 2개(696, 695)가 앞에 있고 일반 10개(694~685)가 이어진다. 날짜는 모든 행에 있다.
    url = "https://dormitory.kookmin.ac.kr/notice/notice/"
    posts = parse_list((FIXTURES / "list-L7-dormitory.html").read_text(encoding="utf-8"), url)
    assert [p["no"] for p in posts] == [str(n) for n in range(696, 684, -1)]
    assert [p["pinned"] for p in posts] == [True, True] + [False] * 10
    assert (posts[0]["list_date"], posts[1]["list_date"], posts[-1]["list_date"]) == (
        date(2026, 10, 7), date(2026, 10, 6), date(2026, 8, 13),
    )
    assert (posts[2]["title"], posts[2]["label"]) == ("2026-2학기 생활관 충원모집(3차) 안내", "모집")
    assert "홍길동" not in str(posts)  # 작성자 칸은 읽지 않는다(6-2절).


# 생활관 목록. L1처럼 div.list-tbody 안이지만 행이 ul 하나에 li로 감싸여 있다(고정 행은 li.list-fixed).
DORMITORY_PAGE = (
    '<div class="list-tbody"><ul>'
    '<li class="list-fixed"><ul class="after-type"><li class="number">공지</li>'
    '<li class="subject "><a href="./696"> 고정 안내 </a></li><li class="name">홍길동</li>'
    '<li class="date">2026-10-07</li></ul></li>'
    '<li class=""><ul class="after-type"><li class="number">694</li>'
    '<li class="subject "><a href="./694"><b>[모집]</b>일반 안내</a></li><li class="date">2026-09-16</li></ul></li>'
    '<li class=""><ul class="after-type"><li class="number">693</li>'
    '<li class="subject "><a href="./693">다른 안내</a></li><li class="date">2026-09-14</li></ul></li>'
    "</ul></div>"
)


def test_list_dormitory_reads_every_row():
    posts = parse_list(DORMITORY_PAGE, "https://dormitory.kookmin.ac.kr/notice/notice/")
    assert [(p["no"], p["url"][-4:], p["title"], p["pinned"], p["label"], p["list_date"]) for p in posts] == [
        ("696", "/696", "고정 안내", True, None, date(2026, 10, 7)),
        ("694", "/694", "일반 안내", False, "모집", date(2026, 9, 16)),
        ("693", "/693", "다른 안내", False, None, date(2026, 9, 14)),
    ]
    assert "홍길동" not in str(posts)  # 작성자 칸은 읽지 않는다(6-2절).


def test_list_l7_renamed_inner_class_raises_instead_of_reading_one_post():
    # 안쪽 클래스가 바뀌어 L7로 알아보지 못해도, L1이 행을 감싼 ul 전체를 글 한 개로 읽지 않고 오류를 낸다.
    page = DORMITORY_PAGE.replace("after-type", "renamed")
    with pytest.raises(ValueError, match="글 행을 찾지 못했다"):
        parse_list(page, "https://dormitory.kookmin.ac.kr/notice/notice/")


def test_list_l7_row_without_date_raises():
    page = DORMITORY_PAGE.replace('<li class="date">2026-09-16</li>', "")
    with pytest.raises(ValueError, match="날짜 칸이 없는 행"):
        parse_list(page, "https://dormitory.kookmin.ac.kr/notice/notice/")


@pytest.mark.parametrize("page", [L5_PAGE, L6_PAGE])
def test_list_pinned_box_and_body_same_post_once(page):
    # L5·L6은 고정 상자와 본문 목록이 따로라 같은 글이 두 번 나올 수 있다. 고정글로 한 번만 센다.
    posts = parse_list(page, LIST_URL)
    assert [(p["no"], p["pinned"], p["list_date"]) for p in posts] == [
        ("7", True, date(2026, 10, 1)),
        ("8", False, date(2026, 10, 2)),
    ]


def test_list_l6_other_aside_is_not_pinned():
    # L6 고정 상자는 'Notice' 슬라이더(.slider-notice)다. 다른 <aside> 슬라이드의 글을 고정글로 보면 시작일 전 글까지 받는다.
    other = '<aside><div class="slider-latest"><div class="swiper-slide"><a href="./8"><p>일반</p></a></div></div></aside>'
    assert [(p["no"], p["pinned"]) for p in parse_list(other + L6_PAGE, LIST_URL)] == [("7", True), ("8", False)]


@pytest.mark.parametrize(
    "page",
    [L5_PAGE.replace("list-type01 list-l", "list-type02 list-l"), L6_PAGE.replace("article-list", "article-list2")],
)
def test_list_pinned_box_without_body_raises(page):
    # 고정 상자만 맞고 본문 목록이 없으면 본문 칸이 바뀐 것이다. 고정글만 돌려주면 일반글이 조용히 빠진다.
    with pytest.raises(ValueError, match="글 행"):
        parse_list(page, LIST_URL)


# L2 표 한 줄. 칸은 번호, 제목, 그 뒤 칸들(cst는 글쓴이, 작성일, 조회수)이다.
L2 = '<table><tbody><tr{}><td>7</td><td class="subject">{}</td>{}</tr></tbody></table>'
TITLE_CLASSES = ["subject", "title"]  # L2 제목 칸 클래스. cst·ee는 subject, startup은 title이다.


def _as(cls, page):
    return page.replace('class="subject"', f'class="{cls}"')


@pytest.mark.parametrize("cls", TITLE_CLASSES)
def test_list_l2_row(cls):
    # ee 등 다른 L2 게시판은 고정 행을 tr.notice로 표시한다. 글쓴이 칸에는 실명이 있어 읽지 않는다(6-2절).
    # 제목은 링크 <a>에서 읽는다. 앞에 다른 <a>가 있어도 섞이지 않는다.
    cells = '<td>홍길동</td><td>26.10.06</td><td>12</td>'
    page = L2.format(' class="notice"', '<a name="top">아이콘</a><a href="./7"><b>[취업]</b> 글</a>', cells)
    page += '<table><tbody><tr><td>달력</td></tr></tbody></table>'  # 제목 칸이 없는 다른 표는 글 행이 아니다.
    assert parse_list(_as(cls, page), LIST_URL) == [
        {"no": "7", "url": LIST_URL + "7", "title": "글", "pinned": True, "label": "취업", "list_date": date(2026, 10, 6)}
    ]


@pytest.mark.parametrize("cls", TITLE_CLASSES)
def test_list_l2_inside_outer_table(cls):
    # 목록 표를 바깥 표가 감싸도 바깥 행을 글 행으로 보지 않는다. 보면 안쪽 고정 행 때문에 7번이 고정글이 된다.
    rows = L2.format("", '<a href="./7">글</a>', "<td>-</td><td>26.10.06</td>").removesuffix("</tbody></table>")
    rows += '<tr class="notice"><td>6</td><td class="subject"><a href="./6">고정</a></td><td>-</td><td>26.10.05</td></tr>'
    page = f"<table><tbody><tr><td>{rows}</tbody></table></td></tr></tbody></table>"
    assert [(p["no"], p["pinned"]) for p in parse_list(_as(cls, page), LIST_URL)] == [("7", False), ("6", True)]


@pytest.mark.parametrize("cls", TITLE_CLASSES)
def test_list_l2_date_ignores_table_inside_title_cell(cls):
    # 날짜는 행 자신의 넷째 칸이다. 제목 칸 안 표의 넷째 칸(26.10.01)을 읽으면 날짜가 조용히 틀린다.
    title = '<a href="./7">글</a><table><tr><td>a</td><td>b</td><td>c</td><td>26.10.01</td></tr></table>'
    page = L2.format("", title, "<td>-</td><td>26.10.06</td>")
    assert parse_list(_as(cls, page), LIST_URL)[0]["list_date"] == date(2026, 10, 6)


@pytest.mark.parametrize(
    "page",
    [
        L2.format("", '<a href="./7">글</a>', "<td>26.10.06</td>"),  # 번호·제목·작성일 3칸뿐인 표
        _as("title", L2.format("", '<a href="./7">글</a>', "<td>26.10.06</td>")),
        L5_PAGE.replace("<span>2026.10.01</span>", ""),  # 고정 상자 행에 날짜가 없다.
        L6_PAGE.replace("<span>No. 8</span>", ""),  # 날짜 자리(둘째 span)가 없다.
    ],
)
def test_list_without_date_cell_raises_except_l1(page):
    # 날짜를 비워도 되는 것은 날짜 칸이 주석 처리된 교양대(L1)뿐이다. 칸 위치가 바뀐 것을 조용히 넘기지 않는다.
    with pytest.raises(ValueError, match="날짜"):
        parse_list(page, LIST_URL)


def test_list_l2_empty_page_has_no_rows():
    # 끝 쪽 다음 쪽의 '게시물이 없습니다' 행은 글 행이 아니다(7번의 '글 행 없는 쪽은 목록 끝').
    page = '<table><tbody><tr><td colspan="5">등록된 게시물이 없습니다</td></tr></tbody></table>'
    with pytest.raises(ValueError, match="글 행을 찾지 못했다"):
        parse_list(page, LIST_URL)


def _l1(rows):
    return f'<div class="list-tbody">{rows}</div>'


ROW = '<ul><li class="number"><strong>7</strong></li><li class="subject"><a href="./7">{}</a></li>{}</ul>'


@pytest.mark.parametrize(
    "date_cell",
    [
        '<!-- <li class="date">2026-10-06</li> -->',  # 교양대는 날짜 칸이 주석 처리돼 있다. 게시일은 RSS로 본다.
        '<li class="date"> </li>',
    ],
)
def test_list_without_date(date_cell):
    page = _l1(ROW.format("<b>[학사]</b>글", date_cell))
    post = parse_list(page, LIST_URL)[0]
    assert post == {"no": "7", "url": LIST_URL + "7", "title": "글", "pinned": False, "label": "학사", "list_date": None}


def test_list_page_2_link_and_label_spaces():
    # 2쪽 이상 링크에 쿼리가 붙어도 같은 글 주소가 된다. 라벨 괄호 안 공백은 뗀다.
    page = _l1(ROW.format("<b>[ 학사 ]</b> 글", "").replace("./7", "./7?&pn=1#top"))
    post = parse_list(page, LIST_URL + "?&pn=1")[0]
    assert (post["url"], post["title"], post["label"]) == (LIST_URL + "7", "글", "학사")


@pytest.mark.parametrize(
    "rows, reason",
    [
        ("", "글 행"),
        ('<ul><li class="subject">게시물이 없습니다</li></ul>', "링크 없는 행"),
        (ROW.format("글", "").replace("./7", "https://evil.example/community/notice/7"), "글 주소"),
        (ROW.format("글", "").replace("./7", "javascript:go(7)"), "글 주소"),
        (ROW.format("글", "").replace("./7", "./?pn=7"), "글 주소"),
        (ROW.format("글", '<li class="date">10.06</li>'), "날짜"),  # 날짜 모양이 바뀌면 조용히 비우지 않는다.
        (ROW.format("글", '<li class="date">2026-10.06</li>'), "날짜"),  # 구분 글자가 섞임
        (ROW.format("글", '<li class="date">2026-02-30</li>'), "날짜"),
        (ROW.format("글", "").replace("./7", "./\N{FULLWIDTH DIGIT SEVEN}"), "글 주소"),  # 글번호는 폴더 이름이 된다.
    ],
)
def test_list_raises_when_rows_are_wrong(rows, reason):
    with pytest.raises(ValueError, match=reason):
        parse_list(_l1(rows), LIST_URL)


def test_list_url_must_end_with_slash():
    # '/'가 없으면 기준 폴더가 한 단계 위로 올라가 다른 게시판의 숫자 주소까지 글로 받는다.
    with pytest.raises(ValueError, match="'/'로 끝나야"):
        parse_list(_l1(ROW.format("글", "")), LIST_URL.rstrip("/"))


@pytest.mark.parametrize(
    "page",
    [
        _l1(ROW.format("글", '<li class="date">홍길동</li>')),
        L2.format("", '<a href="./7">글</a>', "<td>26.10.06</td><td>홍길동</td>"),  # 글쓴이 칸이 넷째로 밀림
        _as("title", L2.format("", '<a href="./7">글</a>', "<td>26.10.06</td><td>홍길동</td>")),
    ],
)
def test_list_date_error_hides_cell_text(page):
    # 칸이 밀려 날짜 자리에 담당자 이름이 와도 오류 메시지(실행 기록에 남는다)에는 넣지 않는다(6-2절).
    with pytest.raises(ValueError, match="날짜") as e:
        parse_list(page, LIST_URL)
    assert "홍길동" not in str(e.value)


# 상세 A~C형 읽기(collect 명세 6-1절, 작업 목록 collect.md 9번). 기대값은 fixtures를 열어 확인한 값이다.
DETAIL_URL = LIST_URL + "7"
WRITER = "홍길동 ☎ 02-000-0000"  # 머리 칸 작성자 자리의 가짜 이름·전화
HEX = "0a15959e9b687adb1e86a2295a17b5a5"  # wfile 첨부 주소의 id


def _a(title="A 제목", posted="26.10.06", body="본문", files=""):
    return (
        f'<div class="view-thead"><p>{title}</p><ul class="view-info">'
        f'<li><strong>작성자 </strong><span>{WRITER}</span></li>'
        f'<li class="last"><strong>작성일 </strong><span>{posted}</span></li></ul></div>'
        f'<div id="view-detail-data">{body}</div>'
        f'<div class="file-area"><div class="inner-file-area"><strong>첨부파일</strong>'
        f"<ul><li>{files}</li></ul></div></div>"
    )


def _b(title="B 제목", posted="26.10.06", body="본문", rows="", files=""):
    return (
        f'<table class="view article-info-type"><tbody><tr><td class="view-title" colspan="6">{title}</td></tr>'
        f'<tr><th>작성일</th><td>{posted}</td><th>작성자</th><td class="txt-cen">{WRITER}</td></tr>{rows}'
        f'<tr><th>첨부파일</th><td class="file-list" colspan="5">{files}</td></tr>'
        f'<tr><td colspan="6" class="board-view-content"><div id="view-detail-data">{body}</div></td></tr>'
        "</tbody></table>"
    )


def _c(title="C 제목", posted="26.10.06", body="본문"):
    return (
        f'<div class="view-header"><ul><li class="view-head"><div class="view-title"><span>공지</span>'
        f'<strong>{title}</strong></div><div class="view-info"><span>{WRITER}</span><span>{posted}</span>'
        f'<span>12</span></div></li></ul></div>'
        f'<div class="board-view-content"><div id="view-detail-data">{body}</div></div>'
    )


def test_detail_a_biz():
    url = "https://biz.kookmin.ac.kr/community/notice/5725"
    post = parse_detail((FIXTURES / "detail-A-biz-5725.html").read_bytes(), url)
    title = "[한국능률협회] 미디어 일경험 프로그램 <D-Bridge 미디어 커리어 빌드업>(9/27)"
    assert set(post) == {"no", "title", "posted", "dept", "label", "body", "images", "files", "links", "url"}
    assert (post["no"], post["url"], post["title"], post["posted"]) == ("5725", url, title, date(2026, 9, 10))
    assert post["dept"] is None and post["label"] is None  # 작성자 칸에는 실명이 있어 읽지 않는다(6-2절).
    assert post["body"].splitlines()[0] == title
    [file] = post["files"]
    # 크기 '(1,089.9 KB)'는 뗀다. 주소는 프로토콜을 생략한 '//wfile…'을 https로 푼 것이다.
    assert file["name"] == "[한국능률협회-동아일보] D-Bridge 미디어 커리어 빌드업 프로그램 카드뉴스(5기) (1).pdf"
    assert file["url"].startswith("https://wfile.kookmin.ac.kr/files-v2/%5B%ED%95%9C")
    assert file["url"].endswith("+%281%29.pdf?id=0a15959e9b687adb1e86a2295a17b5a5")
    assert "홍길동" not in str(post)


def test_detail_b_teaching():
    url = "https://teaching.kookmin.ac.kr/introduce/notice/334"
    post = parse_detail((FIXTURES / "detail-B-teaching-334.html").read_bytes(), url)
    assert (post["no"], post["title"]) == ("334", "[홍보_긴급] 성북구 관학협력 대학생 멘토링 교육 봉사 학생 모집")
    assert post["posted"] == date(2026, 9, 1) and post["dept"] is None
    assert post["body"].splitlines()[0] == "2026 하반기 성북구 관학협력 대학생 멘토링 사업 운영에 따라"
    # 주석 처리된 옛 머리 행의 첨부는 읽지 않는다.
    assert [f["name"] for f in post["files"]] == ["붙임. 2026 하반기 관학협력 멘토링 사업 안내문.pdf"]
    # '구분' 칸은 가명 처리로 값이 홍길동이 됐다(README). 상세의 '구분' 칸은 읽지 않는다.
    assert post["label"] is None and "홍길동" not in str(post)


def test_detail_c_dormitory():
    url = "https://dormitory.kookmin.ac.kr/notice/notice/690"
    post = parse_detail((FIXTURES / "detail-C-dormitory-690.html").read_bytes(), url)
    assert (post["no"], post["title"], post["posted"]) == ("690", "2026-2학기 입실 택배 안내", date(2026, 8, 24))
    # 라벨 칸(.view-title > span)은 한글 2자 한 가지 값이라(10/18 원본 9건) B형 '구분'처럼 이름과 가를 수 없어 읽지 않는다.
    assert post["dept"] is None and post["label"] is None
    assert post["body"] == ""  # 본문이 포스터 한 장이다.
    assert post["images"] == [
        "https://wfile.kookmin.ac.kr/files-v2/입실%20택배001.jpg?type=image&id=ad5453b54138805a2d1b979e7c9c4bdd"
    ]
    assert post["files"] == [] and "홍길동" not in str(post)


@pytest.mark.parametrize("page, title", [(_a(), "A 제목"), (_b(), "B 제목"), (_c(), "C 제목")])
def test_detail_head_writer_name_and_phone_are_not_returned(page, title):
    # 작성자 칸에는 실명과 부서명이 섞여 있어(detail-structure.md 2-2절) 읽지 않는다(6-2절).
    post = parse_detail(page, DETAIL_URL)
    assert (post["title"], post["posted"], post["dept"], post["body"]) == (title, date(2026, 10, 6), None, "본문")
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


def test_detail_b_is_told_before_a():
    # B형(cs·경상대) 페이지에는 B형 표 앞에 A형 머리(.view-thead)와 본문 칸의 사본이 숨어 있다(detail-structure.md 1절,
    # ETL-066). 사본 머리에는 작성일이 없으니 A형으로 읽으면 게시일을 모른다(10/18 원본에서 수만 셈).
    copy = (
        '<div class="table-wrap view-wrap"><div class="view-thead"><p>B 제목</p></div>'
        '<div id="view-detail-data">본문</div></div>'
    )
    post = parse_detail(copy + _b(), DETAIL_URL)
    assert (post["title"], post["posted"], post["body"]) == ("B 제목", date(2026, 10, 6), "본문")


def test_detail_b_head_rows_in_thead():
    # 경상대·cieek의 B형은 머리 행을 <thead>에 두고, 제목 칸 앞에 '제목' 칸 이름이 있다.
    page = (
        '<table class="view article-info-type"><thead><tr><th>제목</th><td class="view-title">B 제목</td>'
        f'<th>작성자</th><td>{WRITER}</td></tr><tr><th>작성일</th><td>26.10.06</td></tr>'
        '<tr><th>첨부파일</th><td class="file-list">'
        f'<a href="//wfile.kookmin.ac.kr/files-v2/a.pdf?id={HEX}">a.pdf (1 KB)</a></td>'
        '<th>구분</th><td>취업</td></tr></thead>'
        '<tbody><tr><td class="board-view-content"><div id="view-detail-data">본문</div></td></tr></tbody></table>'
    )
    post = parse_detail(page, DETAIL_URL)
    assert (post["title"], post["posted"], post["body"]) == ("B 제목", date(2026, 10, 6), "본문")
    assert post["files"] == [{"name": "a.pdf", "url": f"https://wfile.kookmin.ac.kr/files-v2/a.pdf?id={HEX}"}]
    assert "홍길동" not in str(post)


def test_detail_b_table_pasted_in_both_copy_and_body():
    # B형(cs·경상대) 페이지의 A형 사본 본문에도 진짜 본문과 같은 글이 들어 있다. 본문에 B형 표를 붙여 넣으면 사본 본문 안의
    # 표가 진짜 B형 표보다 먼저 나온다. 그 표만 보고 B형이 아니라고 하면 A형 사본으로 읽어 게시일을 모른다.
    pasted = _b(title="붙인 제목", posted="20.01.01", body="붙인 본문")
    copy = (
        '<div class="table-wrap view-wrap"><div class="view-thead"><p>B 제목</p></div>'
        f'<div id="view-detail-data">{pasted}</div></div>'
    )
    post = parse_detail(copy + _b(body=pasted), DETAIL_URL)
    assert (post["title"], post["posted"]) == ("B 제목", date(2026, 10, 6))


@pytest.mark.parametrize("make, title", [(_a, "A 제목"), (_c, "C 제목")])
def test_detail_head_pasted_in_body_is_not_read(make, title):
    # 본문에 붙여 넣은 다른 글의 머리가 제목·게시일을 덮어쓰면 글이 옛 글로 보인다.
    pasted = _b(title="붙인 제목", posted="20.01.01", body="붙인 본문") + _a(title="붙인 제목", posted="20.01.01")
    post = parse_detail(make(body=pasted), DETAIL_URL)
    assert (post["title"], post["posted"]) == (title, date(2026, 10, 6))


def test_detail_b_label_cell_is_not_read():
    # 상세 '구분' 칸 값은 한글 2~4자라 이름 모양과 가를 수 없어 읽지 않는다(10/18 원본에서 모양을 셈). 분류 라벨은 목록 1쪽 →
    # meta.json으로 채운다(가공 P1).
    post = parse_detail(_b(rows="<tr><th>구분</th><td>홍길동</td></tr>"), DETAIL_URL)
    assert post["label"] is None and "홍길동" not in str(post)


def test_detail_b_cell_reads_only_the_cell_right_after_its_name():
    # 칸 이름 바로 뒤가 값 칸(td)이 아니면 비어 있는 것이다. 뒤의 다른 칸(수정일, 담당자 이름)을 그 칸 값으로 읽지 않는다.
    page = (
        '<table class="article-info-type"><tr><td class="view-title">B 제목</td></tr>'
        f"<tr><th>작성일</th><th>수정일</th><td>20.01.01</td><th>구분</th><th>작성자</th><td>{WRITER}</td></tr>"
        '<tr><td class="board-view-content"><div id="view-detail-data">본문</div></td></tr></table>'
    )
    post = parse_detail(page, DETAIL_URL)
    assert post["posted"] is None and post["label"] is None and "홍길동" not in str(post)


@pytest.mark.parametrize("make", [_a, _b])
def test_detail_files_are_only_wfile_attachments(make):
    # 첨부는 wfile 주소(files-v2, ?id=32자리 hex)만 받고 주소를 다시 만든다(detail-structure.md 2-2절). 조건 칸에 덧붙은 메일,
    # 글 자신('#'), 다른 곳 주소, id 없는 주소는 첨부로 두지 않는다. 본문의 '#' 링크·이미지도 뺀다.
    files = (
        f'<a href="//wfile.kookmin.ac.kr/files-v2/a.pdf?id={HEX}&to=user@example.com">a.pdf (1 KB)</a>'
        '<a href="#">b.pdf</a><a href="https://example.com/files-v2/c.pdf">c.pdf</a>'
        '<a href="//wfile.kookmin.ac.kr/files-v2/d.pdf">d.pdf</a>'
    )
    post = parse_detail(make(files=files, body='<a href="#">위로</a><img src="#">'), DETAIL_URL)
    assert post["files"] == [{"name": "a.pdf", "url": f"https://wfile.kookmin.ac.kr/files-v2/a.pdf?id={HEX}"}]
    assert post["links"] == [] and post["images"] == [] and "user@example.com" not in str(post)


def test_detail_deep_unclosed_tags_are_fast():
    # 닫히지 않은 태그가 수천 겹인 글도 빨리 읽는다(test_syworks.py와 같은 방식). 링크마다 조상을 거슬러 첨부 칸을 찾거나,
    # 머리 후보마다 본문 칸 안인지 거슬러 보던 방식은 각각 5~10초쯤 걸렸다.
    deep = '<a href="https://example.com/p">가' * 3000
    nested = '<table class="article-info-type"><tr><td>' * 2000  # 본문에 붙여 넣은 B형 표가 수천 겹
    start = time.perf_counter()
    for make in (_a, _b, _c):
        assert parse_detail(make(body=deep), DETAIL_URL)["links"] == ["https://example.com/p"]
    assert parse_detail(_a(files=deep), DETAIL_URL)["files"] == []
    assert parse_detail(_b(files=deep), DETAIL_URL)["files"] == []
    assert parse_detail(_a(body=nested), DETAIL_URL)["title"] == "A 제목"
    assert time.perf_counter() - start < 2


def _read_or_unknown(page):
    """처음 보는 템플릿은 template_unknown 표시로 돌려준다(collect.md 9번). ValueError가 나도 같은 표시로 본다."""
    try:
        return parse_detail(page, DETAIL_URL)
    except ValueError:
        return {"template_unknown": True}


@pytest.mark.parametrize(
    "box",
    [
        '<strong class="board-tit">E 제목</strong>'
        '<div class="board-content"><div class="board-content-inner">{}</div></div>',
        '<div class="board-tit board-other"><p>F 제목</p></div><div class="board-contents">{}</div>',
        '<div class="view-head"><strong class="subject">G 제목</strong></div>'
        '<div class="view-body"><div class="view-content">{}</div></div>',
    ],
    ids=["E", "F", "G"],
)
@pytest.mark.parametrize("pasted", [_a(title="붙인 제목"), _b(title="붙인 제목"), _c(title="붙인 제목")], ids=["A", "B", "C"])
def test_detail_head_pasted_in_e_f_g_body_is_not_read(box, pasted):
    # E·F·G형(작업 10번) 본문 칸에 붙여 넣은 A~C형 머리를 진짜 머리로 읽으면 다른 글의 제목·게시일이 된다. 지금은 템플릿
    # 모름이고, 10번 뒤에는 E·F·G형 머리를 읽는다. 어느 쪽이든 붙인 글의 제목은 나오지 않는다.
    assert _read_or_unknown(box.format(pasted)).get("title") != "붙인 제목"


@pytest.mark.parametrize("make", [_a, _b, _c])
def test_detail_unreadable_date_is_unknown(make):
    # 게시일을 못 읽어도 글은 읽는다. 가공이 RSS·목록 날짜를 쓴다.
    assert parse_detail(make(posted="어제"), DETAIL_URL)["posted"] is None


@pytest.mark.parametrize(
    "cell",
    [
        '<div id="view-detail-data">{}</div>',
        '<div class="board-content-inner">{}</div>',
        '<div class="board-contents">{}</div>',
        '<div class="view-content">{}</div>',
    ],
    ids=["A~D", "E", "F", "G"],
)
def test_detail_unknown_template_reads_common_body_cell(cell):
    # 처음 보는 템플릿(6-1절, collect.md 9번): A~C형 머리를 못 찾아도 멈추지 않고 공통 본문 칸(A~G형의 본문 칸)을 본문으로 둔다.
    post = parse_detail('<div class="x">바깥</div>' + cell.format("본문 영역"), DETAIL_URL)
    assert set(post) == {"no", "title", "posted", "dept", "label", "body", "images", "files", "links", "url", "template_unknown"}
    assert (post["template_unknown"], post["title"], post["posted"], post["body"]) == (True, None, None, "본문 영역")


def test_detail_counts_pasted_data_images_apart_from_images():
    # 본문에 붙여 넣은 data: 이미지(base64 포스터)는 주소로 남기지 않고 수만 센다(정보 위치 '이미지만', 6-7절).
    # 처음 보는 템플릿의 본문 영역(common.unknown_template)도 같다.
    img = '<img src="data:image/png;base64,iVBORw0KGgo=">'
    for page in (_a(body=img), f'<div id="view-detail-data">{img}</div>'):
        post = parse_detail(page, DETAIL_URL)
        assert post["images"] == [] and post["inline_images"] == 1


@pytest.mark.parametrize("make, title", [(_a, "A 제목"), (_b, "B 제목"), (_c, "C 제목")])
def test_detail_unknown_template_without_body_cell_drops_writer_name_and_phone(make, title):
    # 공통 본문 칸도 없으면 <body>에서 header·nav·footer와 머리 칸(A형 ul.view-info, B형 작성자 행, C형 .view-info)을 뺀
    # 부분이 본문이다. 작성자 칸의 이름·전화는 버린다(6-2절).
    page = f'<html><body><header>학교 머리</header><nav>메뉴</nav>{make().replace('id="view-detail-data"', "")}<footer>바닥</footer></body></html>'
    post = parse_detail(page, DETAIL_URL)
    lines = post["body"].splitlines()
    assert (post["template_unknown"], post["title"]) == (True, title)
    assert "본문" in lines and not {"학교 머리", "메뉴", "바닥"} & set(lines)
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


@pytest.mark.parametrize(
    "head",
    [
        '<div class="view-head"><ul><li class="view-title">제목</li><li><ul><li><strong>작성자</strong>'
        f"<span>{WRITER}</span></li></ul></li></ul></div>",  # D형 머리
        f'<ul class="board-info"><li><p class="board-info-name">작성자</p><p class="board-info-txt">{WRITER}</p></li></ul>',  # E형
        f'<table class="article-info-type"><tr><td class="view-title">B 제목</td></tr><tr><th>구분</th><td>{WRITER}</td></tr></table>',
        f"<table><tr><th><span>작성자</span></th><td>{WRITER}</td></tr></table>",  # th 안 한 겹
        f'<div class="view-file"><a href="https://example.com/a.pdf">{WRITER}.pdf</a></div>',  # G형 첨부 칸
        f'<div class="board-file"><a href="https://example.com/a.pdf">{WRITER}.pdf</a></div>',  # E형 첨부 칸
        f'<div class="file-area"><a href="https://example.com/a.pdf">{WRITER}.pdf</a></div>',  # A형 첨부 칸
    ],
    ids=["D", "E", "B-th-rows", "th-inner", "view-file", "board-file", "file-area"],
)
def test_detail_unknown_template_drops_other_heads(head):
    # 작업 10번 전 D·E형 머리, B형 머리 표의 칸 이름(th)이 있는 행('구분'·첨부 포함), 칸 이름이 th 안 한 겹에 있는 행, 첨부 칸도
    # 처음 보는 템플릿의 <body>에서 뺀다. 작성자 칸에 실명이 있다(detail-structure.md 2-2절, 6-2절).
    post = parse_detail(f"<html><body>{head}<div>본문</div></body></html>", DETAIL_URL)
    assert post["template_unknown"] is True and post["body"].splitlines()[-1] == "본문"
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


def test_detail_d_fixture_without_body_cell_drops_writer_name():
    # D형 fixture에서 본문 칸 표시를 지우면 <body>가 본문이 된다. 머리(.view-head)의 작성자 이름은 들어가지 않는다.
    # 사이트 바닥의 대표번호(가짜 02-000-0000)는 머리 칸이 아니라 남으므로 이름으로만 본다.
    page = (FIXTURES / "detail-D-art-55.html").read_text(encoding="utf-8").replace('id="view-detail-data"', "")
    post = parse_detail(page, "https://art.kookmin.ac.kr/community/notice/55")
    assert post["template_unknown"] is True and "홍길동" not in str(post)
    assert "<미술관 현장학습> 안내" in post["body"].splitlines()  # 본문 칸에 있던 줄은 남는다.


def test_detail_unknown_template_drops_heads_inside_body_cell():
    # 공통 본문 칸 안에 들어 있는 머리 칸(F형 본문 칸 안의 A형 머리)도 뺀다.
    page = (
        '<div class="board-contents"><div class="view-thead"><ul class="view-info"><li><strong>작성자</strong>'
        f'<span>{WRITER}</span></li></ul></div><div id="view-detail-data"><p>본문</p></div></div>'
    )
    post = parse_detail(page, DETAIL_URL)
    assert (post["template_unknown"], post["body"]) == (True, "본문")
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


def test_detail_unknown_template_drops_c_label_cell():
    # C형 라벨 칸(.view-title > span)은 이름과 가를 수 없어 읽지 않는다(9번 첫 PR). 처음 보는 템플릿의 본문에서도 뺀다.
    page = (
        '<div class="view-header"><div class="view-title"><span>홍길동</span><strong>제목</strong></div>'
        '<div class="view-info"><span>홍길동</span></div></div><div>본문</div>'
    )
    post = parse_detail(page, DETAIL_URL)
    assert (post["template_unknown"], post["title"]) == (True, "제목") and "홍길동" not in str(post)


def test_detail_unknown_template_nested_heads():
    # 겹친 머리 칸(header > nav > .view-info)을 바깥부터 비워도 오류가 없고 이름이 남지 않는다.
    page = f'<html><body><header><nav>메뉴<div class="view-info">{WRITER}</div></nav></header><p>본문</p></body></html>'
    post = parse_detail(page, DETAIL_URL)
    assert (post["template_unknown"], post["body"]) == (True, "본문") and "홍길동" not in str(post)


def test_detail_unknown_template_drops_head_tag_attributes():
    # 머리 칸이 a·img 자신이면 속을 비워도 주소(이름이 든 파일 이름)가 links·images에 남는다. 속성도 지운다.
    page = (
        "<html><body><a class='view-file' href='https://example.com/files/홍길동.pdf'>첨부</a>"
        "<img class='view-info' src='https://example.com/img/홍길동.png'><p>본문</p></body></html>"
    )
    post = parse_detail(page, DETAIL_URL)
    assert (post["body"], post["links"], post["images"]) == ("본문", [], []) and "홍길동" not in str(post)


@pytest.mark.parametrize(
    "make",
    [
        lambda n: "<html><body><table><tr>" + f"<th><span>작성자</span></th><td>{WRITER}</td>" * n + "</tr></table></body></html>",
        lambda n: "<html><body><div id='view-detail-data'>" + f"<div class='view-info'>{WRITER}</div><p>본문</p>" * n + "</div></body></html>",
        lambda n: "<html><body>" + "<nav>메뉴</nav><p>본문</p>" * n + "</body></html>",
        lambda n: "<html><body>" + f"<div class='view-info'>{WRITER}" * n + "</body></html>",  # 닫지 않아 겹친 칸
        lambda n: "<html><body>" + f"<header>{WRITER}" * n + "</body></html>",
        lambda n: "<html><body>" + f"<nav><a href='/x'>{WRITER}</a>" * n + "</body></html>",
    ],
    ids=["th-td-pairs", "body-cell-alternating", "nav-alternating", "view-info-nested", "header-nested", "nav-a-nested"],
)
def test_unknown_template_empties_heads_in_linear_time(make):
    # 지울 칸과 남길 칸이 번갈아 수만 개이거나 머리 칸이 수만 겹이어도 비우는 시간이 칸 수에 비례한다. 칸을 떼어 내거나
    # (decompose) 바깥 칸부터 비우면 칸 수의 제곱으로 늘었다(4만에 수십 초). 기계 속도와 관계없게, 미리 읽어 둔 soup으로
    # unknown_template만 재고 n과 8n의 시간 비율을 본다(선형이면 8쯤, 제곱이면 20 넘게). n마다 세 번 재서 가장 짧은 시간을
    # 쓰고, 잴 때는 쓰레기 수거를 멈춘다(큰 soup을 훑는 수거나 다른 일이 짧은 잼에 끼면 비율이 흔들린다).
    def took(n):
        best = None
        for _ in range(3):
            soup = BeautifulSoup(make(n), "html.parser")
            gc.collect()
            gc.disable()
            try:
                start = time.perf_counter()
                post = unknown_template(soup, "7", DETAIL_URL, BODIES, HEADS)
                spent = time.perf_counter() - start
            finally:
                gc.enable()
            assert "홍길동" not in post["body"] and "메뉴" not in post["body"] and post["links"] == []
            best = spent if best is None else min(best, spent)
        return best

    took(100)  # 선택자 준비 시간을 빼고 잰다.
    assert took(20000) < 18 * took(2500)


def test_detail_url_must_be_a_post():
    with pytest.raises(ValueError, match="글 주소"):
        parse_detail(_a(), LIST_URL)


# 상세 D~G형 읽기(collect 명세 6-1절, 작업 목록 collect.md 10번). 기대값은 fixtures를 열어 확인한 값이다.
def _d(title="D 제목", posted="26.10.06", body="본문", files=""):
    return (
        f'<div class="view-head"><ul><li class="view-title">{title}</li><li><ul>'
        f"<li><strong>작성자</strong><span>{WRITER}</span></li><li><strong>작성일</strong><span>{posted}</span></li>"
        "</ul></li></ul></div>"
        f'<div class="board-view-content"><div id="view-detail-data">{body}</div>'
        f'<div class="file-area-all"><strong>첨부파일</strong><ul><li>{files}</li></ul></div></div>'
    )


def _e(title="E 제목", posted="2026-10-06", body="본문", files=""):
    return (
        f'<strong class="board-tit">{title}</strong><div class="board-info"><ul>'
        f'<li><p class="board-info-name">작성자</p><p class="board-info-txt">{WRITER}</p></li>'
        f'<li><p class="board-info-name">작성일</p><p class="board-info-txt">{posted}</p></li></ul>'
        f'<div class="board-file"><ul><li>{files}</li></ul></div></div>'
        f'<div class="board-content"><div class="board-content-inner">{body}</div></div>'
    )


def _f(title="F 제목", posted="2026-10-06", body="본문", files=""):
    return (
        f'<div class="board-tit board-other"><p>{title}</p></div>'
        f'<ul class="board-element"><li>{posted}</li><li>조회수<span class="check-views">8</span></li></ul>'
        f'<div class="board-file-area"><span class="download-tit">첨부파일</span><ul><li>{files}</li></ul></div>'
        f'<div class="board-contents">{body}</div>'
    )


def _g(title="G 제목", posted="2026.10.06", body="본문", files=""):
    return (
        f'<div class="board-view-area"><div class="view-head"><strong class="subject">{title}</strong>'
        f'<ul class="ect"><li>{posted}</li><li>조회수 8</li></ul></div>'
        f'<div class="view-file"><ul><li>{files}</li></ul></div>'
        f'<div class="view-body"><div class="view-content">{body}</div></div></div>'
    )


D_TO_G = [(_d, "D 제목"), (_e, "E 제목"), (_f, "F 제목"), (_g, "G 제목")]


@pytest.mark.parametrize(
    "name, url, title, posted, first",
    [
        (
            "detail-D-art-55.html",
            "https://art.kookmin.ac.kr/community/notice/55",
            "[홍보] 서울시립 사진미술관 대학(원)·기관 대상 프로그램 <미술관 현장학습> 홍보",
            date(2026, 8, 21),
            "- 개 요 -",
        ),
        (
            "detail-E-auto-3053.html",
            "https://auto.kookmin.ac.kr/board/notice/3053",
            "[공지] 2027학년도 1학기 신설 '자기설계연계·융합전공' 신청 안내",
            date(2026, 9, 7),
            "2027학년도 1학기 신설 '자기설계연계·융합전공' 신청 안내",
        ),
        (
            "detail-F-archi-85.html",
            "https://archi.kookmin.ac.kr/life/notice/85",
            "제2회 KACSA(한국건축학교육협의회) 포럼 - 건축설계교육의 재구성",
            date(2026, 9, 30),
            "한국건축학교육협의회(KACSA)에서 지난 5월에 이어 두 번째 포럼을 개최합니다. 학년통합 스튜디오와 새로운 인증기준의"
            " 공통가치 운영사례를 공유하고, 건축설계 교육의 새로운 방향과 가능성을 함께 이야기합니다. 건축교육의 주체인 학생들의"
            " 많은 관심과 참여를 바랍니다.",
        ),
        (
            "detail-G-gds-4317.html",
            "https://gds.kookmin.ac.kr/information/notice/4317",
            "[세명대학교 저널리즘대학원] 저널리즘 특강 안내",
            date(2026, 9, 2),
            None,  # 본문이 포스터 두 장이다.
        ),
    ],
    ids=["D", "E", "F", "G"],
)
def test_detail_d_to_g_fixtures(name, url, title, posted, first):
    post = parse_detail((FIXTURES / name).read_bytes(), url)
    assert set(post) == {"no", "title", "posted", "dept", "label", "body", "images", "files", "links", "url"}
    assert (post["no"], post["url"], post["title"], post["posted"]) == (url.rsplit("/", 1)[1], url, title, posted)
    # 작성자 칸(D·E형)에는 실명과 부서명이 섞여 있어 읽지 않는다(9번과 같다). F·G형에는 작성자 칸이 없다.
    assert post["dept"] is None and post["label"] is None
    assert (post["body"].splitlines() or [None])[0] == first


def test_detail_d_fixture_drops_writer_name():
    post = parse_detail((FIXTURES / "detail-D-art-55.html").read_bytes(), "https://art.kookmin.ac.kr/community/notice/55")
    assert post["files"] == [] and "홍길동" not in str(post)


def test_detail_e_fixture_files():
    post = parse_detail((FIXTURES / "detail-E-auto-3053.html").read_bytes(), "https://auto.kookmin.ac.kr/board/notice/3053")
    assert [f["name"] for f in post["files"]] == [
        "붙임1. 2027-1학기 신설 '자기설계연계융합전공' 신청 안내문.pdf",
        "붙임2. 2027-1학기 신설 '자기설계연계융합전공' 신청서식.hwpx",
    ]
    assert post["files"][0]["url"].startswith("https://wfile.kookmin.ac.kr/files-v2/%EB%B6%99%EC%9E%841.")
    assert post["files"][0]["url"].endswith(".pdf?id=21988e54357e69422434191618025f70")


def test_detail_g_fixture_files_and_images():
    post = parse_detail((FIXTURES / "detail-G-gds-4317.html").read_bytes(), "https://gds.kookmin.ac.kr/information/notice/4317")
    # 크기 '(353.4 KB)'는 뗀다. 첨부와 같은 파일이 본문 이미지로도 들어 있다(detail-structure.md 2-2절).
    assert [f["name"] for f in post["files"]] == ["저널리즘 특강 1 홍길동.png", "저널리즘 특강 전체 강사진.png"]
    assert [f["url"].rsplit("?", 1)[1] for f in post["files"]] == [
        "id=6d856be2fb03d5d9cd60b320b29751b2",
        "id=762894f249ffa3e5372c28e2b9fc93e5",
    ]
    assert len(post["images"]) == 2 and all(i.startswith("https://wfile.kookmin.ac.kr/files-v2/") for i in post["images"])


@pytest.mark.parametrize("make, title", D_TO_G)
def test_detail_d_to_g_head_writer_name_and_phone_are_not_returned(make, title):
    post = parse_detail(make(), DETAIL_URL)
    assert "template_unknown" not in post
    assert (post["title"], post["posted"], post["dept"], post["label"], post["body"]) == (
        title, date(2026, 10, 6), None, None, "본문"
    )
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


@pytest.mark.parametrize("make", [_d, _e, _f, _g])
def test_detail_d_to_g_files_are_only_wfile_attachments(make):
    # A·B형과 같다. D형 첨부 칸은 본문 칸 뒤 .file-area-all, E형은 머리 .board-info 안 .board-file, F형은 본문 칸 앞
    # .board-file-area(10/18 원본에서 위치를 봄), G형은 머리 뒤 .view-file이다.
    files = (
        f'<a href="//wfile.kookmin.ac.kr/files-v2/a.pdf?id={HEX}&to=user@example.com">a.pdf (1 KB)</a>'
        '<a href="#">b.pdf</a><a href="https://example.com/files-v2/c.pdf">c.pdf</a>'
        '<a href="//wfile.kookmin.ac.kr/files-v2/d.pdf">d.pdf</a>'
    )
    post = parse_detail(make(files=files, body='<a href="#">위로</a><img src="#">'), DETAIL_URL)
    assert post["files"] == [{"name": "a.pdf", "url": f"https://wfile.kookmin.ac.kr/files-v2/a.pdf?id={HEX}"}]
    assert post["links"] == [] and post["images"] == [] and "user@example.com" not in str(post)


@pytest.mark.parametrize("make", [_d, _e, _f, _g])
def test_detail_d_to_g_unreadable_date_is_unknown(make):
    assert parse_detail(make(posted="어제"), DETAIL_URL)["posted"] is None


@pytest.mark.parametrize("make, title", D_TO_G)
def test_detail_d_to_g_head_pasted_in_body_is_not_read(make, title):
    # 본문에 붙여 넣은 다른 글의 머리(A~G형)가 제목·게시일을 덮어쓰면 글이 옛 글로 보인다.
    pasted = "".join(m(title="붙인 제목", posted="20.01.01", body="붙인 본문") for m in (_b, _a, _c, _d, _e, _f, _g))
    post = parse_detail(make(body=pasted), DETAIL_URL)
    assert (post["title"], post["posted"]) == (title, date(2026, 10, 6))
    assert "template_unknown" not in post


@pytest.mark.parametrize("make, title", D_TO_G)
def test_detail_d_to_g_deep_unclosed_tags_are_fast(make, title):
    # test_detail_deep_unclosed_tags_are_fast와 같은 방식. 본문에 붙여 넣은 D·G형 머리(.view-head)가 수천 겹이어도 빨리 읽는다.
    deep = '<a href="https://example.com/p">가' * 3000
    nested = '<div class="view-head"><ul><li class="view-title">' * 2000
    start = time.perf_counter()
    assert parse_detail(make(body=deep), DETAIL_URL)["links"] == ["https://example.com/p"]
    assert parse_detail(make(files=deep), DETAIL_URL)["files"] == []
    assert parse_detail(make(body=nested), DETAIL_URL)["title"] == title
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize(
    "page",
    [
        _e(body='</div><div class="view-head"><ul><li class="view-title">가짜</li>' + "<li><ul>" * 4000),  # D형 머리
        _f(body='</div><strong class="board-tit">가짜</strong><div class="board-info"><ul>' + "<li>" * 2000),  # E형 머리
        _d(body='</div><div class="view-thead"><p>가짜</p>' + '<ul class="view-info"><li>' * 2000),  # A형 머리
        _f(  # E형 머리의 첨부 칸이 겹침
            body='</div><strong class="board-tit">x</strong><div class="board-info">'
            + f'<div class="board-file"><a href="//wfile.kookmin.ac.kr/files-v2/a.pdf?id={HEX}">a</a>' * 1000
            + '<div class="board-content-inner">b</div>'
        ),
    ],
    ids=["E-page-D-head", "F-page-E-head", "D-page-A-head", "F-page-E-nested-files"],
)
def test_detail_head_escaped_from_body_with_deep_cells_is_fast(page):
    # 본문 칸을 '</div>'로 빠져나온 붙여 넣은 머리의 칸이 수천 겹이어도 게시일·첨부 칸을 빨리 찾는다. 칸마다 자손을 훑어 칸
    # 이름이나 첨부 링크를 찾으면 칸 수의 제곱으로 늘었다(E형 페이지에서 십수 초). 칸은 머리에서 정해진 깊이의 자식으로만 고른다.
    start = time.perf_counter()
    parse_detail(page, DETAIL_URL)
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize(
    "box",
    [
        f'<div class="file-area-all"><a href="https://example.com/a.pdf">{WRITER}.pdf</a></div>',  # D형 첨부 칸
        f'<div class="board-file-area"><a href="https://example.com/a.pdf">{WRITER}.pdf</a></div>',  # F형 첨부 칸
    ],
    ids=["file-area-all", "board-file-area"],
)
def test_detail_unknown_template_drops_d_f_file_boxes(box):
    # 처음 보는 템플릿의 <body>에서 D·F형 첨부 칸도 뺀다. 첨부 파일 이름에 실명이 있을 수 있다(9번 A·E·G형 첨부 칸과 같다).
    post = parse_detail(f"<html><body>{box}<div>본문</div></body></html>", DETAIL_URL)
    assert (post["template_unknown"], post["body"]) == (True, "본문")
    assert "홍길동" not in str(post) and post["links"] == []
