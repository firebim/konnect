# linc/rise 목록·상세 읽기(collect 명세 4-1, 6-1절) 시험. 기대값은 fixtures를 열어 확인한 값이다.
import time
from datetime import date
from pathlib import Path

import pytest

from konnect.crawler.engines.lincrise import parse_detail, parse_list

FIXTURES = Path(__file__).parent / "fixtures" / "linc-rise"
LINC = "https://linc.kookmin.ac.kr/main/menu?gc=605XOAS"
RISE = "https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO"
VIEW = LINC + "&do=view&bwrite_id={}"


def test_list_linc():
    posts = parse_list((FIXTURES / "list-linc.html").read_text(encoding="utf-8"), LINC)
    assert len(posts) == 12
    assert [p["no"] for p in posts if p["pinned"]] == ["340", "339"]
    # 제목 앞의 '공지' 표시는 뗀다.
    assert posts[0] == {
        "no": "340",
        "url": VIEW.format("340"),
        "title": "[가족회사 신청 ] 홈페이지 변경 안내",
        "pinned": True,
        "label": None,
        "list_date": date(2025, 7, 7),
    }
    assert posts[2] == {
        "no": "338",
        "url": VIEW.format("338"),
        "title": "2024 국민대학교 캡스톤디자인 경진대회 개최 안내",
        "pinned": False,
        "label": None,
        "list_date": date(2024, 11, 19),
    }
    assert "관리자" not in str(posts)  # 작성자 칸은 읽지 않는다(6-2절).


def test_list_rise():
    posts = parse_list((FIXTURES / "list-rise.html").read_text(encoding="utf-8"), RISE)
    assert len(posts) == 15
    assert not any(p["pinned"] for p in posts)
    assert posts[0] == {
        "no": "ULDCm36L0Js9",
        "url": RISE + "&do=view&bwrite_id=ULDCm36L0Js9",
        "title": "국민대×트래블레이블, KOREA TOUR GUIDE 양성과정 참가자 모집",
        "pinned": False,
        "label": None,
        "list_date": date(2024, 8, 12),
    }
    assert (posts[-1]["no"], posts[-1]["list_date"]) == ("UDwq7poHAVLo", date(2024, 5, 27))
    assert "관리자" not in str(posts)


def test_detail_linc_340():
    html = (FIXTURES / "detail-linc-340.html").read_text(encoding="utf-8")
    post = parse_detail(html, VIEW.format("340") + "#top")
    assert post["no"] == "340"
    assert post["title"] == "[가족회사 신청 ] 홈페이지 변경 안내"
    assert post["posted"] == date(2025, 7, 7)
    assert post["dept"] is None  # 작성자 칸은 늘 "관리자"라 부서가 아니다.
    assert post["label"] is None
    assert post["body"].splitlines()[0] == "안녕하세요 국민대학교 RISE사업단입니다."
    assert "아랫글" not in post["body"]  # 본문 밖의 이전·다음 글 칸은 뺀다.
    assert post["images"] == []  # 머리·바닥의 로고는 본문 밖이다.
    assert post["files"] == []  # 첨부 칸 모양은 표본에 없다(미확인).
    assert post["url"] == VIEW.format("340")
    assert "관리자" not in str(post)


def _page(body, title="제목", date_text="2026-10-02"):
    return (
        f'<div class="board_view"><div class="tit_wrap"><div class="tit">{title}</div>'
        f'<div class="name"><span>관리자</span><span>{date_text}</span><span>조회 1</span></div></div>'
        f'<div class="content_wrap">{body}</div></div>'
    )


def test_detail_reads_only_head_before_body():
    # 본문에 다른 글의 머리를 붙여 넣어도 게시일·제목은 본문 앞의 진짜 머리에서 읽는다.
    pasted = '<div class="tit_wrap"><div class="tit">다른 글</div><div class="name"><span>2020-01-01</span></div></div>'
    post = parse_detail(_page(pasted), VIEW.format("1"))
    assert (post["title"], post["posted"]) == ("제목", date(2026, 10, 2))
    # 머리에 날짜가 없으면 본문 속 날짜를 쓰지 않고 모름으로 둔다. 없는 날짜도 모름이다.
    assert parse_detail(_page(pasted, date_text=""), VIEW.format("1"))["posted"] is None
    assert parse_detail(_page("본문", date_text="2026-02-30"), VIEW.format("1"))["posted"] is None


def test_detail_rise_post_id():
    # rise 글번호는 무작위 12글자이고 본문 이미지는 rise.kookmin.ac.kr/r/<id>다(4-3절).
    url = RISE + "&do=view&bwrite_id=ULDCm36L0Js9"
    post = parse_detail(_page('<img src="/r/abc">'), url)
    assert (post["no"], post["url"]) == ("ULDCm36L0Js9", url)
    assert post["images"] == ["https://rise.kookmin.ac.kr/r/abc"]
    # linc 숫자 글번호는 9자리까지 받는다.
    assert parse_detail(_page("본문"), VIEW.format("123456789"))["no"] == "123456789"


def test_detail_counts_pasted_data_images_apart_from_images():
    # 본문에 붙여 넣은 data: 이미지(base64 포스터)는 주소로 남기지 않고 수만 센다(정보 위치 '이미지만', 6-7절).
    post = parse_detail(_page('<img src="data:image/png;base64,iVBORw0KGgo=">'), VIEW.format("1"))
    assert post["images"] == [] and post["inline_images"] == 1


def test_detail_unknown_template_reads_common_body_cell():
    # 처음 보는 템플릿(6-1절, collect.md 9번): 템플릿으로 제목을 못 찾아도 멈추지 않고 공통 본문 칸을 본문으로 둔다.
    post = parse_detail('<div class="x">바깥</div>' + _page("본문 영역").replace('class="tit"', 'class="x"'), VIEW.format("1"))
    assert (post["template_unknown"], post["title"], post["posted"], post["body"]) == (True, None, None, "본문 영역")


def test_detail_unknown_template_without_body_cell_drops_head_name_and_phone():
    # 공통 본문 칸도 없으면 <body>에서 header·nav·footer와 머리 칸(.tit_wrap)을 뺀 부분이 본문이다. 지금 작성자 칸은
    # "관리자"뿐이지만 머리 칸에 이름·전화가 들어와도 버린다(6-2절).
    head = _page("").replace("관리자", "홍길동 02-000-0000").replace('<div class="content_wrap"></div>', "")
    page = f"<html><body><header>학교 머리</header><nav>메뉴</nav>{head}<div>본문 영역</div><footer>바닥</footer></body></html>"
    post = parse_detail(page, VIEW.format("1"))
    assert (post["template_unknown"], post["title"], post["body"]) == (True, None, "본문 영역")
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


@pytest.mark.parametrize(
    "url",
    [
        "http://linc.kookmin.ac.kr/main/menu?gc=605XOAS&do=view&bwrite_id=1",
        LINC + "&do=list&bwrite_id=1",
        LINC + "&do=view",
        LINC + "&do=view&bwrite_id=1&bwrite_id=2",
        LINC + "&do=view&bwrite_id=\N{FULLWIDTH DIGIT ONE}",  # 글번호는 폴더 이름이 된다.
        LINC + "&do=view&bwrite_id=../1",
        LINC + "&do=view&bwrite_id=ULDCm36L0Js9a",  # 13글자
        LINC + "&do=view&bwrite_id=ULDCm36L0Js",  # 11글자
        LINC + "&do=view&bwrite_id=0340",  # 앞자리 0은 같은 글을 두 폴더로 가른다.
        LINC + "&do=view&bwrite_id=NUL",  # Windows 예약 이름
        LINC + "&do=view&bwrite_id=1234567890",  # 10자리
        "https://linc.kookmin.ac.kr/main/menu?do=view&bwrite_id=1",  # gc 없음
        "https://linc.kookmin.ac.kr/main/menu?gc=605XOAS&gc=1167FYHO&do=view&bwrite_id=1",
        "https://evil.example/main/menu?gc=605XOAS&do=view&bwrite_id=1",
        "https://u:p@linc.kookmin.ac.kr/main/menu?gc=605XOAS&do=view&bwrite_id=1",
        "https://linc.kookmin.ac.kr:8080/main/menu?gc=605XOAS&do=view&bwrite_id=1",
    ],
)
def test_detail_rejects_other_urls(url):
    with pytest.raises(ValueError, match="linc/rise 글 주소가 아니다"):
        parse_detail(_page("본문"), url)


LI = '<li><a href="{}"><p class="no">1</p><p class="tit0">글</p><p class="named">관리자</p><p class="date">2026-10-01</p></a></li>'


def _list(rows):
    return f'<div class="board_list"><ul class="content_wrap">{rows}</ul></div>'


def test_list_unclosed_rows_raises_fast():
    # 닫히지 않은 행은 앞 행 안에 들어가므로 첫 행만 읽고 나머지를 조용히 빠뜨리지 않게 오류를 낸다.
    row = LI.format(VIEW.format("1")).replace("</li>", "")
    with pytest.raises(ValueError, match="닫히지 않은 행"):
        parse_list(_list(row * 3), LINC)
    tr = '<tr><td>1</td><td class="article_title"><a href="{}"><p>글</p></a></td><td>2026-10-01</td>'
    table = f'<table class="board_list"><tbody>{tr.format(RISE + "&amp;do=view&amp;bwrite_id=A") * 3}</tbody></table>'
    with pytest.raises(ValueError, match="닫히지 않은 행"):
        parse_list(table, RISE)
    # 1000개여도 빨리 끝난다.
    start = time.perf_counter()
    with pytest.raises(ValueError, match="닫히지 않은 행"):
        parse_list(_list(row * 1000), LINC)
    assert time.perf_counter() - start < 2


TR = '<tr><td>{}</td><td class="article_title"><a href="{}"><p>글</p></a></td><td>관리자</td><td>2026-10-01</td></tr>'


def _rise(number):
    return f'<table class="board_list"><tbody>{TR.format(number, RISE + "&amp;do=view&amp;bwrite_id=ULDCm36L0Js9")}</tbody></table>'


def test_list_date_is_not_read_from_title():
    row = LI.format(VIEW.format("1")).replace(">글<", ">2020-01-01<")
    assert parse_list(_list(row), LINC)[0]["list_date"] == date(2026, 10, 1)
    rise = _rise("1").replace("<p>글</p>", "<p>2020-01-01</p>")
    assert parse_list(rise, RISE)[0]["list_date"] == date(2026, 10, 1)


def test_list_rise_pinned_marker():
    # rise 표본에는 고정글이 없다. linc와 같은 '공지' 표시면 고정글로 읽는다.
    assert parse_list(_rise('<span class="icon_notice">공지</span>'), RISE)[0]["pinned"] is True
    # 처음 보는 표시면 일반글로 보지 않고 오류를 낸다. 일반글로 보면 오래된 고정글이 새 글 판단에서 빠진다.
    for number in ["공지", '<img alt="공지">']:
        with pytest.raises(ValueError, match="번호도"):
            parse_list(_rise(number), RISE)


@pytest.mark.parametrize(
    "rows, reason",
    [
        ("", "글 행"),
        (LI.format(VIEW.format("1")) + "<li>게시물이 없습니다</li>", "링크나 제목 없는 행"),
        (LI.format("https://evil.example/main/menu?gc=605XOAS&amp;do=view&amp;bwrite_id=1"), "글 주소"),
        (LI.format(RISE + "&amp;do=view&amp;bwrite_id=1"), "글 주소"),  # 다른 호스트의 게시판
        (LI.format(LINC.replace("605XOAS", "OTHER") + "&amp;do=view&amp;bwrite_id=1"), "글 주소"),  # 같은 호스트의 다른 게시판
        (LI.format("javascript:go(1)"), "글 주소"),
    ],
)
def test_list_raises_when_rows_are_wrong(rows, reason):
    # 행을 건너뛰면 그 글이 조용히 빠지므로 오류를 낸다.
    with pytest.raises(ValueError, match=reason):
        parse_list(_list(rows), LINC)
