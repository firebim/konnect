# cms 목록·상세 읽기(collect 명세 4-1, 6-1, 6-4절) 시험. 기대값은 fixtures를 열어 확인한 값이다.
import time
from datetime import date
from pathlib import Path

import pytest

from konnect.crawler.engines.kmucms import parse_detail, parse_list

FIXTURES = Path(__file__).parent / "fixtures" / "cms"
LIST_URL = "https://software.kookmin.ac.kr/software/bulletin/notice.do"
VIEW = LIST_URL + "?mode=view&articleNo={}"


def test_list_software():
    posts = parse_list((FIXTURES / "list-software.html").read_text(encoding="utf-8"), LIST_URL)
    assert len(posts) == 11
    assert sum(p["pinned"] for p in posts) == 1
    # 쿼리의 쪽 번호(article.offset 등)는 뗀다.
    assert posts[0] == {
        "no": "5923854",
        "url": VIEW.format("5923854"),
        "title": "SW중심대학지원사업 장학금 지급 내규(2025.03.02 시행)",
        "pinned": True,
        "label": "학생지원",
        "list_date": date(2025, 1, 15),
        "mirror_of": None,
    }
    assert posts[5] == {
        "no": "5940038",
        "url": VIEW.format("5940038"),
        "title": "2026 대학생 프로그래밍 경시대회(ICPC) 참가 신청 안내 (~9/16)",
        "pinned": False,
        "label": "기타",
        "list_date": date(2026, 9, 7),
        "mirror_of": None,
    }
    assert "홍길동" not in str(posts)  # 목록의 작성자 칸은 읽지 않는다(6-2절).


def test_detail_software_5940038():
    html = (FIXTURES / "detail-software-5940038.html").read_text(encoding="utf-8")
    post = parse_detail(html, VIEW.format("5940038") + "&article.offset=0")
    assert post["no"] == "5940038"
    assert post["title"] == "2026 대학생 프로그래밍 경시대회(ICPC) 참가 신청 안내 (~9/16)"
    assert post["posted"] == date(2026, 9, 7)
    assert post["dept"] is None  # cms에는 작성 부서 칸이 없다.
    assert post["label"] == "기타"  # 상세에는 '[기타]'로 나온다.
    assert post["body"].splitlines()[0] == "2026 대학생 프로그래밍 경시대회(ICPC) 참가 신청 안내 드립니다."
    assert post["images"] == [
        "https://software.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/wsJyUiGNsZiYLVytbHbVqwlBBu.jpg"
    ]
    assert post["files"] == [
        {"name": "ICPC 참가 신청서.xls", "url": LIST_URL + "?mode=download&articleNo=5940038&attachNo=50960"},
        {"name": "ICPC 신청 가이드_2026.pptx", "url": LIST_URL + "?mode=download&articleNo=5940038&attachNo=51157"},
    ]
    assert post["url"] == VIEW.format("5940038")
    assert "홍길동" not in str(post)  # 머리의 작성자 칸은 읽지 않는다(6-2절).


def _page(body, title="제목", date_text="2026-10-02"):
    return (
        f'<div class="b-top-box"><p class="b-title-box"><span class="b-title">{title}</span></p></div>'
        f'<div class="b-info-box"><div class="b-etc-box"><ul><li class="b-writer-box"><span>홍길동</span></li>'
        f'<li class="b-date-box"><span>{date_text}</span></li></ul></div></div>'
        f'<div class="b-content-box">{body}</div>'
    )


def test_detail_reads_only_head_before_body():
    # 본문에 다른 글의 머리를 붙여 넣어도 게시일·제목은 본문 앞의 진짜 머리에서 읽는다.
    pasted = '<p class="b-title-box"><span class="b-title">다른 글</span></p><li class="b-date-box"><span>2020-01-01</span></li>'
    post = parse_detail(_page(pasted), VIEW.format("1"))
    assert (post["title"], post["posted"]) == ("제목", date(2026, 10, 2))
    # 머리에 수정일 칸이 뒤에 붙어도 첫 날짜 칸이 게시일이다.
    edited = _page("본문").replace("</ul>", '<li class="b-date-box"><span>2026-10-09</span></li></ul>')
    assert parse_detail(edited, VIEW.format("1"))["posted"] == date(2026, 10, 2)
    # 머리에 날짜가 없으면 본문 속 날짜를 쓰지 않고 모름으로 둔다. 없는 날짜도 모름이다.
    assert parse_detail(_page(pasted).replace("2026-10-02", ""), VIEW.format("1"))["posted"] is None
    assert parse_detail(_page("본문", date_text="2026-02-30"), VIEW.format("1"))["posted"] is None
    assert parse_detail(_page("본문"), VIEW.format("1"))["files"] == []


def test_detail_counts_pasted_data_images_apart_from_images():
    # 본문에 붙여 넣은 data: 이미지(base64 포스터)는 주소로 남기지 않고 수만 센다(정보 위치 '이미지만', 6-7절).
    post = parse_detail(_page('<img src="data:image/png;base64,iVBORw0KGgo=">'), VIEW.format("1"))
    assert post["images"] == [] and post["inline_images"] == 1


def test_detail_files_keep_only_download_links():
    links = [
        "?mode=download&amp;articleNo=1&amp;attachNo=7",
        " ?mode=download&amp;articleNo=1&amp;attachNo=7 ",  # 같은 첨부
        "#a",
        "javascript:down(7)",
        "https://[::1",  # 깨진 주소
        "//evil.example/software/bulletin/notice.do?mode=download&amp;articleNo=1&amp;attachNo=8",
        "/software/other.do?mode=download&amp;articleNo=1&amp;attachNo=9",  # 다른 게시판
        "?mode=download&amp;articleNo=1&amp;attachNo=010",
    ]
    items = "".join(f'<li><a href="{href}">a{i}.pdf</a></li>' for i, href in enumerate(links))
    box = f'<div class="b-file-box"><div class="b-popup-file-box"><ul>{items}</ul></div></div>'
    post = parse_detail(_page("본문").replace('<div class="b-content-box">', box + '<div class="b-content-box">'), VIEW.format("1"))
    assert post["files"] == [{"name": "a0.pdf", "url": LIST_URL + "?mode=download&articleNo=1&attachNo=7"}]


def test_detail_unknown_template_reads_common_body_cell():
    # 처음 보는 템플릿(6-1절, collect.md 9번): 템플릿으로 제목을 못 찾아도 멈추지 않고 공통 본문 칸을 본문으로 둔다.
    # 작성자 칸(li.b-writer-box)의 실명은 본문 칸 밖이라 들어가지 않는다.
    post = parse_detail('<div class="x">바깥</div>' + _page("본문 영역").replace("b-title", "x"), VIEW.format("1"))
    assert (post["template_unknown"], post["title"], post["posted"], post["body"]) == (True, None, None, "본문 영역")
    assert "홍길동" not in str(post)


def test_detail_unknown_template_without_body_cell_drops_writer_name_and_phone():
    # 공통 본문 칸도 없으면 <body>에서 header·nav·footer와 머리 칸(.b-title-box·.b-etc-box)을 뺀 부분이 본문이다.
    # 작성자 칸(li.b-writer-box)의 이름과 머리 칸의 전화는 버린다(6-2절).
    head = _page("").replace('<div class="b-content-box"></div>', "").replace("2026-10-02", "2026-10-02 02-000-0000")
    page = f"<html><body><header>학교 머리</header><nav>메뉴</nav>{head}<div>본문 영역</div><footer>바닥</footer></body></html>"
    post = parse_detail(page, VIEW.format("1"))
    assert (post["template_unknown"], post["title"], post["body"]) == (True, None, "본문 영역")
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


def test_detail_unknown_template_drops_writer_inside_body_cell():
    # 본문 칸(div.b-content-box)이 머리 칸(.b-etc-box)을 감싼 처음 보는 모양이어도 작성자 칸의 이름은 뺀다.
    page = '<div class="b-content-box"><div class="b-etc-box"><ul><li class="b-writer-box"><span>홍길동</span></li></ul></div><p>본문</p></div>'
    post = parse_detail(page, VIEW.format("1"))
    assert (post["template_unknown"], post["body"]) == (True, "본문")
    assert "홍길동" not in str(post)


@pytest.mark.parametrize(
    "url",
    [
        "http://software.kookmin.ac.kr/software/bulletin/notice.do?mode=view&articleNo=1",
        LIST_URL + "?mode=list&articleNo=1",
        LIST_URL + "?mode=view",
        LIST_URL + "?mode=view&articleNo=1&articleNo=2",
        LIST_URL + "?mode=view&articleNo=\N{FULLWIDTH DIGIT ONE}",  # 글번호는 폴더 이름이 된다.
        LIST_URL + "?mode=view&articleNo=01",  # 앞자리 0은 같은 글을 두 폴더로 가른다.
        LIST_URL + "?mode=view&articleNo=1234567890",  # 10자리
        "https://evil.example/software/bulletin/notice.do?mode=view&articleNo=1",
        "https://u:p@software.kookmin.ac.kr/software/bulletin/notice.do?mode=view&articleNo=1",
        "https://software.kookmin.ac.kr:8080/software/bulletin/notice.do?mode=view&articleNo=1",
    ],
)
def test_detail_rejects_other_urls(url):
    with pytest.raises(ValueError, match="cms 글 주소가 아니다"):
        parse_detail(_page("본문"), url)


def test_detail_rejects_mirror_post():
    with pytest.raises(ValueError, match="미러"):
        parse_detail(_page("본문"), VIEW.format("5") + "&pid=12482")


ROW = '<tr><td>1</td><td class="b-td-left"><div class="b-title-box"><a href="{}">글</a></div></td><td>2026-10-01</td></tr>'


def _list(rows):
    return f'<table class="board-table"><tbody>{rows}</tbody></table>'


def test_list_unclosed_rows_raises_fast():
    # 닫히지 않은 행은 앞 행 안에 들어가므로 첫 행만 읽고 나머지를 조용히 빠뜨리지 않게 오류를 낸다.
    row = ROW.format("?mode=view&amp;articleNo=1").replace("</td></tr>", "")
    with pytest.raises(ValueError, match="닫히지 않은 행"):
        parse_list(_list(row * 3), LIST_URL)
    # 1000개여도 빨리 끝난다. 자손 결합자로 고르면 8초쯤 걸렸다.
    start = time.perf_counter()
    with pytest.raises(ValueError, match="닫히지 않은 행"):
        parse_list(_list(row * 1000), LIST_URL)
    assert time.perf_counter() - start < 2


def test_list_mirror_post_keeps_only_main_number():
    # 링크에 pid가 있는 미러 글은 상세를 받지 않으므로 주소를 비우고 본교 글번호만 남긴다(6-4절).
    posts = parse_list(_list(ROW.format(" ?mode=view&amp;articleNo=5&amp;pid=12482 ")), LIST_URL)
    assert posts == [{
        "no": "5", "url": None, "title": "글", "pinned": False, "label": None,
        "list_date": date(2026, 10, 1), "mirror_of": "12482",
    }]


@pytest.mark.parametrize(
    "rows, reason",
    [
        ("", "글 행"),
        (ROW.format("?mode=view&amp;articleNo=1") + "<tr><td>게시물이 없습니다</td></tr>", "링크 없는 행"),
        (ROW.format("https://evil.example/software/bulletin/notice.do?mode=view&amp;articleNo=1"), "글 주소"),
        (ROW.format("/software/bulletin/other.do?mode=view&amp;articleNo=1"), "글 주소"),  # 다른 게시판
        (ROW.format("javascript:go(1)"), "글 주소"),
        (ROW.format("?mode=view&amp;articleNo=1&amp;pid=1x"), "글 주소"),
        (ROW.format("?mode=view&amp;articleNo=1&amp;pid="), "글 주소"),  # 빈 pid를 일반 글로 보면 미러 상세를 받는다.
    ],
)
def test_list_raises_when_rows_are_wrong(rows, reason):
    # 행을 건너뛰면 그 글이 조용히 빠지므로 오류를 낸다.
    with pytest.raises(ValueError, match=reason):
        parse_list(_list(rows), LIST_URL)
