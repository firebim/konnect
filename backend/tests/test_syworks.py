# 본교(SYWORKS) 목록·상세 읽기(collect 명세 4-1, 6-1절) 시험. 기대값은 fixtures를 열어 확인한 값이다.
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


PAGE = """<div class="view_top"><p class="view_tit">제목</p></div>
<div class="view_cont"><div class="view_inner"><p>첫 줄</p><p><img src="/img/a.png"></p>
<p><img src="https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=1"></p></div></div>"""


def test_detail_images_are_absolute():
    post = parse_detail(PAGE, VIEW.format("4/1"))
    assert post["images"] == [
        "https://www.kookmin.ac.kr/img/a.png",
        "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=1",
    ]
    assert post["posted"] is None and post["dept"] is None  # 칸이 없으면 모름으로 둔다.


def test_detail_without_title_raises():
    # 처음 보는 템플릿 처리(작업 9번) 전까지는 오류를 낸다.
    with pytest.raises(ValueError, match="제목"):
        parse_detail(PAGE.replace("view_tit", "x"), VIEW.format("4/1"))
