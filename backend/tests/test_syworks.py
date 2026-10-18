# 본교(SYWORKS) 목록·상세 읽기(collect 명세 4-1, 6-1절) 시험. 기대값은 fixtures를 열어 확인한 값이다.
import time
from datetime import date
from pathlib import Path

import pytest

from konnect.crawler.engines.syworks import parse_detail, parse_list

FIXTURES = Path(__file__).parent / "fixtures" / "syworks"
VIEW = "https://www.kookmin.ac.kr/user/kmuNews/notice/{}/view.do"


def test_list_notice7():
    html = (FIXTURES / "list-notice7.html").read_text(encoding="utf-8")
    posts = parse_list(html, "https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do")
    assert len(posts) == 20
    assert sum(p["pinned"] for p in posts) == 11
    # 고정글은 목록에 날짜·분류가 없다(상세에서 날짜를 읽는다).
    assert posts[0] == {
        "no": "12473",
        "url": VIEW.format("7/12473"),
        "title": "2027년 아산사회복지재단 의생명과학분야 대학 장학생 선발 안내",
        "pinned": True,
        "label": None,
        "list_date": None,
    }
    assert posts[11] == {
        "no": "12427",
        "url": VIEW.format("7/12427"),
        "title": "2026년 대전청년내일재단 성취(대) 장학생 선발계획 연장 공고",
        "pinned": False,
        "label": "등록금외지원",
        "list_date": date(2026, 9, 28),
    }
    assert "홍길동" not in str(posts)  # 목록의 담당자 칸은 읽지 않는다(6-2절).


def test_detail_11_12453():
    html = (FIXTURES / "detail-11-12453.html").read_text(encoding="utf-8")
    post = parse_detail(html, VIEW.format("11/12453"))
    assert post["no"] == "12453"
    assert post["title"] == "[YNC&S] AI 영상·이미지 제작 계약직 채용 안내(~10.12.)"
    assert post["posted"] == date(2026, 10, 2)
    assert post["dept"] == "앵커사업단"
    assert post["label"] is None  # 본교 상세의 분류 칸은 늘 비어 있다.
    assert post["body"].splitlines()[0] == "YNC&S에서 AI 영상·이미지 제작을 함께할 계약직 직원을 모집합니다."
    assert post["body"].splitlines()[-1] == "- 지원서 제출처: user@example.com"  # 태그로 나뉜 줄도 한 줄이다.
    assert post["images"] == [] and post["files"] == []
    assert post["url"] == VIEW.format("11/12453")
    # 머리 칸의 담당자 이름·전화는 버린다(6-2절).
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


def _page(body, title="제목", etc=""):
    return (
        f'<div class="view_top"><p class="view_tit">{title}</p><div class="board_etc">{etc}</div></div>'
        f'<div class="view_cont"><div class="view_inner">{body}</div></div>'
    )


def test_detail_small_page():
    imgs = (
        '<img src=" /img/a.png "><img src="/img/a.png"><img src="data:image/png;base64,AAAA">'
        '<img src="https://[::1"><img src="//kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=1">'
    )
    title = "2026 <b>A</b>\n B\x00\N{LEFT-TO-RIGHT MARK}"
    post = parse_detail(_page(imgs, title=title, etc="<span>작성일 2026.02.30</span>"), VIEW.format("4/1"))
    # 태그 옆 공백을 지키고, 소스 줄바꿈은 공백으로 접고, NUL·방향 표시 같은 글자는 뺀다.
    assert post["title"] == "2026 A B"
    # 앞뒤 공백을 떼고 절대 주소로 바꾼다. 같은 이미지는 한 번, data: 주소와 깨진 주소는 뺀다.
    assert post["images"] == [
        "https://www.kookmin.ac.kr/img/a.png",
        "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=1",
    ]
    assert post["posted"] is None and post["dept"] is None  # 없는 날짜, 빠진 칸은 모름으로 둔다.


def test_detail_counts_pasted_data_images_apart_from_images():
    # 본문에 붙여 넣은 data: 이미지(base64 포스터)는 주소로 남기지 않고 수만 센다(정보 위치 '이미지만', 6-7절).
    imgs = '<img src="data:image/png;base64,iVBORw0KGgo="><img src=" DATA:image/gif;base64,R0lG">'
    post = parse_detail(_page(imgs), VIEW.format("4/1"))
    assert post["images"] == [] and post["inline_images"] == 2
    assert "inline_images" not in parse_detail(_page("본문"), VIEW.format("4/1"))  # 없으면 칸도 없다.


def test_detail_reads_only_first_head():
    # 본문에 다른 페이지의 머리를 붙여 넣어도 게시일·부서는 진짜 머리에서 읽는다.
    pasted = '<div class="view_top"><div class="board_etc"><span>작성일 2020.01.01</span><span>담당부서 다른곳</span></div></div>'
    post = parse_detail(_page(pasted, etc="<span>작성일 2026.10.02</span><span>담당부서 학생지원팀</span>"), VIEW.format("4/1"))
    assert (post["posted"], post["dept"]) == (date(2026, 10, 2), "학생지원팀")


def test_detail_many_blocks_is_fast():
    # 블록 태그가 수천 개이거나 닫히지 않은 태그가 수천 겹이어도 빨리 읽는다. 트리에 표시를 넣던 방식은 각각 4초쯤 걸렸다.
    start = time.perf_counter()
    assert parse_detail(_page("가<br>" * 5000), VIEW.format("4/1"))["body"].count("\n") == 4999
    assert parse_detail(_page("<div>가" * 5000), VIEW.format("4/1"))["body"].count("\n") == 4999
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize(
    "body, lines",
    [
        ("<table><tr><th>접수</th><td>10월 1일</td></tr><tr><td>발표</td><td>10월 9일</td></tr></table>",
         "접수 10월 1일\n발표 10월 9일"),
        ("신청기간<ul><li>10월 1일</li></ul>", "신청기간\n10월 1일"),
        ("<dl><dt>기간</dt><dd>10월</dd></dl>", "기간\n10월"),
        ("<section>가<article>나</article></section>", "가\n나"),
        ("<p>첫 문장이\n  이어진다</p>", "첫 문장이 이어진다"),  # HTML 소스 줄바꿈은 공백이다.
        ("<pre>일시 10월 1일\n장소 본관<!-- 주석 --></pre>", "일시 10월 1일\n장소 본관"),  # pre 안은 줄을 지킨다.
        ("<center>가</center>나<figure>그림<figcaption>설명</figcaption></figure>끝", "가\n나\n그림\n설명\n끝"),
        ("문의: user\N{SOFT HYPHEN}@example.com\N{LEFT-TO-RIGHT MARK}", "문의: user@example.com"),  # 가리기를 비껴가는 글자
        ("<p>문의: <strong>user</strong><strong>@example.co</strong><strong>m</strong></p>", "문의: user@example.com"),
        ("가<br>나&nbsp;&nbsp;다\u200b\ufeff<!-- 주석 --><script>x=1</script>", "가\n나 다"),
    ],
)
def test_detail_body_lines(body, lines):
    assert parse_detail(_page(body), VIEW.format("4/1"))["body"] == lines


def test_detail_unknown_template_reads_common_body_cell():
    # 처음 보는 템플릿(6-1절, collect.md 9번): 템플릿으로 제목을 못 찾아도 멈추지 않고 공통 본문 칸을 본문으로 둔다.
    post = parse_detail('<div class="x">바깥</div>' + _page("본문 영역").replace("view_tit", "x"), VIEW.format("4/1"))
    assert (post["template_unknown"], post["title"], post["posted"], post["body"]) == (True, None, None, "본문 영역")


def test_detail_unknown_template_without_body_cell_drops_head_name_and_phone():
    # 공통 본문 칸도 없으면 <body>에서 header·nav·footer와 머리 칸(div.board_etc)을 뺀 부분이 본문이다. 머리 칸의 담당자
    # 이름·전화는 버린다(6-2절).
    etc = '<span>작성일 2026.10.02</span><span>담당자 홍길동<em lang="en"> ☎ 02-000-0000</em></span>'
    head = f'<div class="view_top"><p class="view_tit">제목</p><div class="board_etc">{etc}</div></div>'
    page = f"<html><body><header>학교 머리</header><nav>메뉴</nav>{head}<div>본문 영역</div><footer>바닥</footer></body></html>"
    post = parse_detail(page, VIEW.format("4/1"))
    assert (post["template_unknown"], post["title"], post["body"]) == (True, "제목", "제목\n본문 영역")
    assert "홍길동" not in str(post) and "02-000-0000" not in str(post)


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/user/kmuNews/notice/7/1/view.do",  # 다른 호스트
        "http://www.kookmin.ac.kr/user/kmuNews/notice/7/1/view.do",
        "https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do",
        "https://www.kookmin.ac.kr/user/kmuNews/notice/7/\N{FULLWIDTH DIGIT ONE}/view.do",  # 글번호는 폴더 이름이 된다.
    ],
)
def test_detail_rejects_other_urls(url):
    with pytest.raises(ValueError, match="본교 글 주소가 아니다"):
        parse_detail(_page("본문"), url)


LIST_URL = "https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do"
ROW = '<li><a href="/user/kmuNews/notice/7/1/view.do"><p class="title">글</p></a></li>'


@pytest.mark.parametrize(
    "rows, reason",
    [
        ("<ul></ul>", "글 행"),
        (f"<ol>{ROW}</ol>", "글 행"),  # 목록 모양이 바뀜
        (f"<ul>{ROW}<li>게시물이 없습니다</li></ul>", "링크 없는 행"),
        (f"<ul>{ROW.replace('/user', 'https://evil.example/user')}</ul>", "글 주소"),
        (f"<ul>{ROW.replace('/user/kmuNews/notice/7/1/view.do', 'javascript:go(1)')}</ul>", "글 주소"),
    ],
)
def test_list_raises_when_rows_are_wrong(rows, reason):
    # 행을 건너뛰면 그 글이 조용히 빠지므로 오류를 낸다.
    with pytest.raises(ValueError, match=reason):
        parse_list(f'<div class="board_list">{rows}</div>', LIST_URL)
