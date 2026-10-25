# 가공 진입점과 읽기 결과(collect 명세 2, 6-1절, 작업 목록 collect-process.md P1) 시험.
# 학교 사이트에 요청하지 않고 fixtures로 만든 임시 원본 폴더를 쓴다.
import json
import os
import time
from datetime import date, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from konnect.crawler import run
from konnect.crawler.boards import load_boards
from konnect.crawler.collect import _folder
from konnect.crawler.engines import boardv2, kmucms, syworks
from konnect.crawler.engines.common import links
from konnect.crawler.fetch import KST
from konnect.crawler.process import _info_location, process

FIXTURES = Path(__file__).parent / "fixtures"
BOARDS = {b["key"]: b for b in load_boards()}
START = date(2026, 8, 17)
SY = "https://www.kookmin.ac.kr/user/kmuNews/notice/11/{}/view.do"
CMS = "https://software.kookmin.ac.kr/software/bulletin/notice.do?mode=view&articleNo={}"
LINC = "https://linc.kookmin.ac.kr/main/menu?gc=605XOAS&do=view&bwrite_id={}"
RISE = "https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO&do=view&bwrite_id={}"
BIZ = "https://biz.kookmin.ac.kr/community/notice/"
GOOD = {"no": "1001", "url": SY.format(1001), "fetched_at": "2026-10-15T22:00:00+09:00", "pinned": False, "label": None,
        "list_date": None}  # collect가 쓰는 meta.json 모양


def raw(data, key, no, url, html=None, root="raw", **meta):
    """원본 폴더에 글 하나를 collect가 쓰는 모양으로 만든다. html이 None이면 detail.html이 없다. 시험 데이터는 root="test-raw"."""
    folder = data / root / key / _folder(no)
    folder.mkdir(parents=True)
    if html is not None:
        (folder / "detail.html").write_text(html, encoding="utf-8")
    meta = {"no": no, "url": url, "fetched_at": "2026-10-15T22:00:00+09:00", "pinned": False, "label": None,
            "list_date": None, **meta}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def listing(data, key, name, content, root="lists"):
    """lists/<key>/<name>에 목록·RSS 원본을 둔다. 시험 데이터는 root="test-lists"."""
    path = data / root / key / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def sy_page(title="제목", body="본문", posted="2026.10.02"):
    """본교 상세 한 쪽. posted가 None이면 작성일 칸이 없다."""
    etc = f"<span>작성일 {posted}</span>" if posted else ""
    return (
        f'<div class="view_top"><p class="view_tit">{title}</p><div class="board_etc">{etc}</div></div>'
        f'<div class="view_cont"><div class="view_inner">{body}</div></div>'
    )


def sy_list(*rows):
    """본교 목록 한 쪽. rows: (글번호, 고정 여부, 분류 라벨 또는 None, 목록 제목)"""
    li = "".join(
        f'<li class="{"notice" if pinned else ""}"><a href="/user/kmuNews/notice/11/{no}/view.do">'
        f'<p class="title">{title}</p><span class="ctg_name">{label or ""}</span>'
        f'<div class="board_etc"><span>2026.10.01</span></div></a></li>'
        for no, pinned, label, title in rows
    )
    return f'<div class="board_list"><ul>{li}</ul></div>'


def read(data, *keys, start=START):
    return process([BOARDS[k] for k in keys], data, start)


def test_each_engine_reads_its_raw_post(tmp_path):
    raw(tmp_path, "www-notice-11", "12453", SY.format(12453), fixture("syworks/detail-11-12453.html"), pinned=True)
    raw(tmp_path, "software-notice", "5940038", CMS.format(5940038), fixture("cms/detail-software-5940038.html"))
    # 2025-07-07 글이라 고정글이어야 시작일 전이어도 남는다.
    raw(tmp_path, "linc-notice", "340", LINC.format(340), fixture("linc-rise/detail-linc-340.html"), pinned=True)

    results, (sy, cms, linc) = read(tmp_path, "www-notice-11", "software-notice", "linc-notice")

    assert sy == {
        "key": "www-notice-11",
        "folder": "12453",  # 가공 결과 파일 이름은 raw/의 글 폴더 이름과 같다(5절).
        "no": "12453",
        "title": "[YNC&S] AI 영상·이미지 제작 계약직 채용 안내(~10.12.)",
        "posted": date(2026, 10, 2),
        "dept": "앵커사업단",
        "label": None,
        "pinned": True,  # 목록 1쪽 원본이 없어 meta.json 값이다.
        "body": sy["body"],
        "images": [],
        "files": [],
        "links": [],  # 본문의 mailto: 링크는 뺀다.
        "url": SY.format(12453),
        "template_unknown": False,
        "test_data": False,
        "category": None,  # 교외채용(www-notice-11)은 표가 비어 있어 P6의 AI가 정한다.
        "info_location": "본문",
        "ocr": [],
        "ocr_names": [],
    }
    assert sy["body"].splitlines()[0] == "YNC&S에서 AI 영상·이미지 제작을 함께할 계약직 직원을 모집합니다."
    assert cms["title"] == "2026 대학생 프로그래밍 경시대회(ICPC) 참가 신청 안내 (~9/16)"
    assert cms["posted"] == date(2026, 9, 7) and cms["dept"] is None and cms["pinned"] is False
    assert cms["label"] == "기타"  # 목록 1쪽과 meta.json에 없으면 상세의 분류를 쓴다.
    assert cms["body"].splitlines()[0] == "2026 대학생 프로그래밍 경시대회(ICPC) 참가 신청 안내 드립니다."
    assert len(cms["images"]) == 1 and [f["name"] for f in cms["files"]] == ["ICPC 참가 신청서.xls", "ICPC 신청 가이드_2026.pptx"]
    assert linc["title"] == "[가족회사 신청 ] 홈페이지 변경 안내"
    assert linc["posted"] == date(2025, 7, 7) and linc["dept"] is None and linc["pinned"] is True
    assert linc["body"].splitlines()[0] == "안녕하세요 국민대학교 RISE사업단입니다."
    assert [r["read"] for r in results] == [1, 1, 1]
    assert all(r["template_unknown"] == [] and "목록 1쪽 원본이 없어" in r["notes"][0] for r in results)
    assert "홍길동" not in str(sy) and "02-000-0000" not in str(sy)  # 머리 칸의 담당자 이름·전화는 읽지 않는다.


def test_poster_text_comes_from_meta_files_in_order(tmp_path):
    # 포스터 글자 읽기(P8)가 쓴 files/<파일>.txt를 meta.json files 순서대로 ocr 칸에 넣는다. 글자 파일이 없으면 ""이고,
    # files/ 밖을 가리키는 이름(손으로 고친 meta.json)은 읽지 않는다. files 모양이 다르면 글은 읽고 ocr만 비운다.
    def png(n, **text):
        return {"url": f"https://x.example/{n}.png", "kind": "image", "status": "받음", "file": f"image-{n}", **text}

    files = [png(1, text="image-1.txt"), png(2), png(3, text="image-3.txt"), png(4, text="../meta.json")]
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(), files=files)
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page(), files={"text": "image-1.txt"})
    (tmp_path / "raw/www-notice-11/1001/files").mkdir()
    (tmp_path / "raw/www-notice-11/1001/files/image-1.txt").write_text("포스터 글자", encoding="utf-8")

    [result], (post, odd) = read(tmp_path, "www-notice-11")

    assert post["ocr"] == ["포스터 글자", "", ""] and odd["ocr"] == [] and result["unreadable"] == []


def test_poster_names_come_from_meta(tmp_path):
    # 포스터 글자 읽기(P8)가 그 글의 meta.json에 남긴 이름(ocr_names)을 읽어 가리기(P2)에 넘긴다. 글자가 아닌 값은 버리고,
    # 모양이 다르면(손으로 고침) 빈 목록이다(글은 읽는다).
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(), ocr_names=["김가명", 3, None])
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page(), ocr_names="김가명")

    [result], (post, odd) = read(tmp_path, "www-notice-11")

    assert post["ocr_names"] == ["김가명"] and odd["ocr_names"] == [] and result["unreadable"] == []


def test_post_number_comes_from_meta_and_body_links_are_read(tmp_path):
    body = '<a href="https://forms.gle/abc">신청</a><a href="/main/x?y=1#top">안내</a>'
    page = (
        '<div class="board_view"><div class="tit_wrap"><p class="tit">제목</p>'
        f'<p class="name"><span>관리자</span><span>2026-10-02</span></p></div><div class="content_wrap">{body}</div></div>'
    )
    raw(tmp_path, "rise-news", "ULDCm36L0Js9", RISE.format("ULDCm36L0Js9"), page)  # 폴더는 _u_l_d_cm36_l0_js9

    _, [post] = read(tmp_path, "rise-news")

    assert post["no"] == "ULDCm36L0Js9" and post["folder"] == "_u_l_d_cm36_l0_js9" and post["title"] == "제목"
    assert post["links"] == ["https://forms.gle/abc", "https://rise.kookmin.ac.kr/main/x?y=1#top"]


def body_links(*hrefs):
    """본문에 링크 hrefs를 넣고 links()가 남긴 주소. 글 주소는 rise 글이다."""
    html = "".join(f"<a href='{h}'>링크</a>" for h in hrefs)
    return links(BeautifulSoup(html, "html.parser"), RISE.format("ULDCm36L0Js9"))


def test_links_are_http_only_and_drop_the_post_itself():
    assert body_links(
        "https://forms.gle/abc", "https://forms.gle/abc",  # 같은 곳은 한 번만
        "javascript:alert(1)", "mailto:user@example.com", "https://[::1",
        "#", "#top", RISE.format("ULDCm36L0Js9") + "#top",  # 글 자신
    ) == ["https://forms.gle/abc"]


def test_links_keep_hash_routes():
    # 해시 주소를 쓰는 사이트(학교 도서관 등)는 '#' 뒤가 화면 경로다. 떼면 신청 링크가 첫 화면이 된다.
    hrefs = ["https://lib.kookmin.ac.kr/#/search", "https://apply.example/#/form/1", "https://apply.example/#/form/2"]
    assert body_links(*hrefs) == hrefs


def test_links_drop_hosts_with_escaped_characters():
    # 호스트 자리의 %40(@)·%EF%BC%A0(＠)은 메일을 감춘다. 브라우저도 이런 호스트는 열지 못한다.
    assert body_links("https://user%40example.com/a", "https://user%EF%BC%A0example.com/a") == []
    # 호스트의 폭 없는 글자는 %xx로 바뀌어, 브라우저(글자를 지우고 연다)와 Python이 보는 호스트가 갈린다.
    assert body_links(f"https://www.kookmin.ac.kr{chr(0xAD)}/apply", f"https://{chr(0x200B)}forms.gle/abc") == []
    # 브라우저가 지우거나 바꿔 읽는 글자(결합 글자 U+034F, 전각 영문, 마침표 。)도 같다. 글 자신이 링크로 남기도 한다.
    assert body_links(
        f"https://{chr(0x34F)}forms.gle/abc", "https://ｅｖｉｌ.example/a", "https://evil。example/a",
        RISE.format("ULDCm36L0Js9").replace("rise.kookmin.ac.kr", f"rise.kookmin.ac.kr{chr(0x34F)}"),
    ) == []


def test_images_get_the_same_checks_as_links():
    # 이미지 주소도 포스터 받기와 정보 위치 판정에 쓰이므로, 메일이 든 주소는 빼고 위험한 글자는 %xx로 바꾼다.
    html = "".join(
        f"<img src='{s}'>" for s in [
            "http://user@example.com/a.png", "http:user@example.com", "/img/a.png",
            'https://x.example/a" onerror="x.png', f"https://x.example/{chr(0x202E)}gnp.exe",
            "https:/upload/b.png",  # 브라우저는 같은 사이트 주소로 연다. 메일 모양이 아니면 남긴다.
            "", "#",  # 글 주소 자신이 된다. 이미지 수가 부풀고, 포스터 받기가 같은 글을 다시 요청하게 된다.
        ]
    )
    assert syworks._images(BeautifulSoup(html, "html.parser"), SY.format(1001)) == [
        "https://www.kookmin.ac.kr/img/a.png",
        "https://x.example/a%22%20onerror=%22x.png",
        "https://x.example/%E2%80%AEgnp.exe",
        "https://www.kookmin.ac.kr/upload/b.png",
    ]


def test_links_drop_mail_addresses_written_as_links():
    # 담당자 메일을 http로 잘못 링크한 것(board-v2 E형 fixture에 있는 모양). '//'가 없어도 브라우저는 계정 자리로 읽는다.
    assert body_links(
        "http://user@example.com", "https://user:pw@x.example/",
        "http:user@example.com", "http:/user@example.com", "http:\\user@example.com",
    ) == []
    # 글 주소와 같은 https면 브라우저는 상대 주소로 풀어 메일이 경로에 남는다(…/main/user@example.com).
    assert body_links("https:user@example.com", "HTTPS:user@example.com", "https:/user@example.com") == []


def test_links_keep_names_and_mails_visible_for_masking():
    # 가리기(P2)가 찾을 수 있게 한글·전각 글자·원래 있던 %xx는 바꾸지 않는다.
    assert body_links("https://x.example/공지?to=user＠example.com&name=홍길동", "https://www.youtube.com/@kmu?a=%40b") == [
        "https://x.example/공지?to=user＠example.com&name=홍길동",
        "https://www.youtube.com/@kmu?a=%40b",
    ]


def test_links_neutralize_quotes_spaces_and_hidden_characters():
    # 화면이 따옴표로 속성을 깨거나, 방향 바꿈 글자로 주소를 속이지 못하게 그 글자만 %xx로 바꾼다.
    assert body_links(
        'https://x.example/a" onmouseover="x', "https://x.example/공지 안내", f"https://x.example/{chr(0x202E)}gpj.exe",
    ) == [
        "https://x.example/a%22%20onmouseover=%22x", "https://x.example/공지%20안내", "https://x.example/%E2%80%AEgpj.exe"
    ]


def test_links_return_the_address_that_was_checked():
    # 앞의 제어 글자와 중간의 탭은 브라우저처럼 떼고 본다. 뗀 주소를 돌려준다.
    assert body_links(f"{chr(1)}http://evil.example/a", "ht\ttp://evil.example/b") == [
        "http://evil.example/a", "http://evil.example/b"
    ]


def test_links_of_a_huge_page_take_linear_time():
    soup = BeautifulSoup("".join(f'<a href="https://x.example/{n}">a</a>' for n in range(40000)), "html.parser")
    began = time.perf_counter()  # 같은 주소를 목록에서 찾으면 링크 수의 제곱으로 늘어 수 초가 넘는다.
    assert len(links(soup, RISE.format("ULDCm36L0Js9"))) == 40000
    assert time.perf_counter() - began < 4  # 이 PC에서 1초 남짓이다. 느린 CI에서도 넘지 않게 여유를 둔다.


def test_images_of_a_huge_page_take_linear_time():
    # 가공은 실행마다 모든 원본을 다시 읽으므로, 이미지가 아주 많은 글 하나가 모든 실행을 느리게 하면 안 된다.
    soup = BeautifulSoup("".join(f'<img src="/img/{n}.png">' for n in range(40000)), "html.parser")
    began = time.perf_counter()
    assert len(syworks._images(soup, SY.format(1001))) == 40000
    assert time.perf_counter() - began < 4


def test_pinned_and_label_come_from_latest_list_page1(tmp_path):
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(), pinned=True, label="장학")
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page())
    raw(tmp_path, "www-notice-11", "1003", SY.format(1003), sy_page(), label="학사")
    listing(tmp_path, "www-notice-11", "20261016-070000-p1.html", sy_list((1001, True, None, "글")))
    # 본교 고정 행에는 분류가 없어 같은 글의 일반 행에서 읽는다.
    latest = sy_list((1002, True, None, "글"), (1002, False, "취업", "글"), (1003, False, None, "글"))
    listing(tmp_path, "www-notice-11", "20261016-120000-p1.html", latest)
    listing(tmp_path, "www-notice-11", "20261016-120003-p2.html", sy_list((1001, True, None, "글")))  # 2쪽은 보지 않는다

    results, posts = read(tmp_path, "www-notice-11")

    # 1001은 최근 1쪽의 고정글이 아니라 고정이 아니고, 1쪽에 없어 라벨은 meta.json 값이다.
    assert [(p["no"], p["pinned"], p["label"]) for p in posts] == [
        ("1001", False, "장학"), ("1002", True, "취업"), ("1003", False, "학사")
    ]
    assert results[0]["notes"] == []


@pytest.mark.parametrize(
    "latest, note",
    [
        ("<html>점검 중</html>", "20261016-120000-p1.html을 읽지 못해"),
        (sy_list((1002, False, None, "글")), "20261016-120000-p1.html에 고정글이 없는데 meta.json에는 있어"),
        (None, "20261016-120000-p1.html을 읽지 못해"),  # 열 수 없는 파일(여기서는 폴더)
    ],
    ids=["unreadable", "no-pinned", "cannot-open"],
)
def test_pinned_falls_back_to_meta_when_latest_page1_is_doubtful(tmp_path, latest, note):
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(), pinned=True)
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page())
    listing(tmp_path, "www-notice-11", "20261016-070000-p1.html", sy_list((1002, True, None, "글")))
    if latest is None:
        (tmp_path / "lists/www-notice-11/20261016-120000-p1.html").mkdir()
    else:
        listing(tmp_path, "www-notice-11", "20261016-120000-p1.html", latest)

    results, posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["pinned"]) for p in posts] == [("1001", True), ("1002", False)]
    assert results[0]["notes"][0].startswith(note)


def test_unknown_template_goes_on_with_title_from_the_run_that_fetched_it(tmp_path):
    login = "<html><form>로그인</form></html>"  # 로그인 쪽으로 이동한 글(final_url)
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), login, list_date="2026-10-01", final_url="https://x/login",
        fetched_at="2026-10-16T07:00:05+09:00")
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page(title="상세 제목"))
    raw(tmp_path, "www-notice-11", "1003", SY.format(1003), "<html></html>", fetched_at="2026-10-16T12:00:10+09:00")
    listing(tmp_path, "www-notice-11", "20261016-070000-p1.html", sy_list((1001, False, None, "받을 때 제목")))
    listing(tmp_path, "www-notice-11", "20261016-120000-p1.html",
            sy_list((1001, False, None, "나중 제목"), (1003, False, None, "1003 제목")))
    (tmp_path / "lists/www-notice-11/20261016-120003-p2.html").mkdir()  # 열 수 없는 목록 원본은 넘어간다

    results, (unknown, known, other) = read(tmp_path, "www-notice-11")

    # 목록 원본은 하루 4번씩 쌓이므로, 그 글을 받은 실행의 목록부터 거꾸로 본다. 그 목록에는 그 글이 있다.
    assert unknown["template_unknown"] is True and unknown["title"] == "받을 때 제목" and unknown["body"] == "로그인"
    assert unknown["posted"] == date(2026, 10, 1)  # 상세에서 못 읽어 목록 날짜를 쓴다.
    assert known["title"] == "상세 제목" and known["template_unknown"] is False
    assert other["title"] == "1003 제목"
    assert results[0]["template_unknown"] == ["1001", "1003"] and results[0]["read"] == 3
    # 원본을 다시 받지 않으므로 템플릿을 고쳐도 풀리지 않는다. 사람이 실패를 끝낼 방법을 남긴다.
    assert results[0]["notes"] == [
        "1001번은 다른 주소로 이동해 받은 원본이다. 다시 받으려면 그 글 폴더를 지운다(collect.md 8번). "
        '다시 받아도 같은 화면이면 그 글의 meta.json에 "skipped"를 적어 건너뛴다'
    ]


def test_rss_title_comes_before_list_title(tmp_path, monkeypatch):
    def unknown(html, url):  # 상세에서 제목을 못 읽은 글(처음 보는 템플릿)로 둔다.
        raise ValueError("모르는 템플릿")

    monkeypatch.setattr(boardv2, "parse_detail", unknown, raising=False)
    raw(tmp_path, "biz-notice", "5801", BIZ + "5801", "<html></html>", rss_posted="2026-10-07T01:00:00+09:00")
    rss = (
        f"<rss><channel><item><link>{BIZ}5801</link><title>RSS 제목...</title>"
        "<pubDate>Tue, 06 Oct 2026 16:00:00 +0000</pubDate></item></channel></rss>"
    )
    listing(tmp_path, "biz-notice", "20261016-070000-rss.xml", rss)
    l1 = (
        '<div class="list-tbody"><ul><li class="subject"><a href="./5801">목록 제목</a></li>'
        '<li class="date">2026-10-07</li></ul></div>'
    )
    listing(tmp_path, "biz-notice", "20261016-120000-p1.html", l1)

    _, [post] = read(tmp_path, "biz-notice")

    assert post["title"] == "RSS 제목..." and post["posted"] == date(2026, 10, 7)  # RSS 게시일의 한국 날짜


def test_rule_category_comes_from_label_and_title(tmp_path):
    # 카테고리 규칙(P4, 6-5절): "*" → 분류 라벨 → 제목 말머리 순서로 정하고, 못 정하면 None이다(그 글은 P6의 AI가 정한다).
    raw(tmp_path, "www-notice-7", "1001", SY.format(1001), sy_page(title="[공지] 가짜 안내"))  # "*" 장학
    raw(tmp_path, "www-notice-9", "1002", SY.format(1002), sy_page(), label="공모")  # 분류 라벨
    raw(tmp_path, "www-notice-9", "1003", SY.format(1003), sy_page(title="[행사] 가짜 행사"))  # 제목 말머리
    raw(tmp_path, "www-notice-9", "1004", SY.format(1004), sy_page(title="[공지] 가짜 안내"))  # 표에 없는 말머리
    # 상세에서 제목을 못 읽은 글(처음 보는 템플릿)은 목록에서 찾은 제목으로 정하고, 제목·라벨이 끝내 없으면 None이다.
    raw(tmp_path, "www-notice-9", "1005", SY.format(1005), "<html></html>", list_date="2026-10-01")
    raw(tmp_path, "www-notice-9", "1006", SY.format(1006), "<html></html>", list_date="2026-10-01")
    listing(tmp_path, "www-notice-9", "20261016-120000-p1.html", sy_list((1005, False, None, "[전시] 가짜 전시")))

    _, posts = read(tmp_path, "www-notice-7", "www-notice-9")

    assert [(p["no"], p["title"], p["category"]) for p in posts] == [
        ("1001", "[공지] 가짜 안내", "장학"), ("1002", "제목", "교내활동"), ("1003", "[행사] 가짜 행사", "교내활동"),
        ("1004", "[공지] 가짜 안내", None), ("1005", "[전시] 가짜 전시", "교내활동"), ("1006", None, None),
    ]


IMG, LINK = ["https://x.example/a.png"], ["https://forms.gle/a"]
FILE = [{"name": "a.hwp", "url": "https://x.example/a.hwp"}]
WFILE = ["https://wfile.kookmin.ac.kr/files-v2/a.hwp?id=0a15959e9b687adb1e86a2295a17b5a5"]  # board-v2 첨부 주소


@pytest.mark.parametrize(
    "engine, body, found, unknown, place",
    [
        # 공백을 뺀 본문이 60자(notice_info.SHORT) 이상이면 이미지·첨부가 있어도 본문이다.
        (kmucms, "가" * 60, {"images": IMG, "files": FILE, "links": LINK}, False, "본문"),
        (kmucms, " 가\n" * 59, {"images": IMG}, False, "이미지만"),
        (kmucms, "", {"inline_images": 2}, False, "이미지만"),  # 본문에 붙여 넣은 data: 이미지(base64 포스터)
        (kmucms, "포스터 참고", {"files": FILE}, False, "첨부만"),
        (kmucms, "포스터 참고", {"images": IMG, "files": FILE, "links": LINK}, False, "이미지만"),
        (kmucms, "아래 링크 참고", {"links": LINK}, False, "링크만"),
        (kmucms, "아래 링크 참고", {"links": LINK + WFILE}, False, "첨부만"),  # 본문 링크의 wfile 첨부도 첨부다.
        (kmucms, "짧은 안내", {}, False, "본문"),  # 다른 곳이 없으면 짧아도 본문에 있다.
        # 가리기(P2)가 개인정보 든 주소를 지운 자리(None)도 이미지·첨부·링크로 센다. None은 wfile 첨부가 아니다.
        (kmucms, "짧은 안내", {"links": [None]}, False, "링크만"),
        (kmucms, "짧은 안내", {"images": [None], "links": [None]}, False, "이미지만"),
        (kmucms, "짧은 안내", {"files": [{"name": "a.hwp", "url": None}], "links": [None]}, False, "첨부만"),
        # 본교·linc/rise는 첨부를 읽지 못한다(notice_info.FILES_UNKNOWN). 이미지·링크 없는 짧은 글은 첨부에 기댈 수 있다.
        (syworks, "아래 링크 참고", {"links": LINK}, False, "링크만"),
        (syworks, "포스터 참고", {}, False, "첨부만"),
        (syworks, "포스터 참고", {"images": IMG}, False, "이미지만"),
        # 템플릿 모름이면 첨부를 못 읽어 본교처럼 다룬다(10/18 사용자 정함).
        (kmucms, "본문 영역", {}, True, "첨부만"),
        (kmucms, "본문 영역", {"links": LINK}, True, "링크만"),
        (kmucms, "본문 영역", {"images": IMG, "links": LINK}, True, "이미지만"),
        (kmucms, "가" * 60, {}, True, "본문"),
        (kmucms, None, {}, True, "원문 확인 필요"),  # 본문을 아예 못 읽은 글만 원문 확인 필요다.
    ],
    ids=["long", "short-image", "short-inline-image", "short-file", "short-both", "short-link", "short-wfile-link",
         "short-only", "masked-link", "masked-image", "masked-file", "sy-link", "sy-nothing", "sy-image", "unknown-short", "unknown-short-link",
         "unknown-short-image", "unknown-long", "unknown-no-body"],
)
def test_info_location_comes_from_body_length_and_what_else_is_there(tmp_path, monkeypatch, engine, body, found,
                                                                      unknown, place):
    # 정보 위치(P3, 6-7절). programs는 '이미지만'·'첨부만'인 글에 "원문 확인 필요"를 단다(DEC-053).
    def parse(html, url):
        return {"no": "1001", "title": "제목", "posted": date(2026, 10, 2), "dept": None, "label": None, "body": body,
                "images": [], "files": [], "links": [], "url": url, "template_unknown": unknown, **found}

    monkeypatch.setattr(engine, "parse_detail", parse)
    key, url = {kmucms: ("software-notice", CMS), syworks: ("www-notice-11", SY)}[engine]
    raw(tmp_path, key, "1001", url.format(1001), "<html></html>")

    _, [post] = read(tmp_path, key)

    assert post["info_location"] == place and "inline_images" not in post  # data: 이미지 수는 가공 결과에 남기지 않는다.


DATA_IMG = "data:image/png;base64,iVBORw0KGgo="


def test_info_location_of_pages_with_files_not_fetched_or_unknown_template(tmp_path):
    # board-v2 wfile 이미지·첨부는 받지 못하지만(robots.txt, 4-3절) 거기에만 기대는 글도 이미지만·첨부만이다.
    file_id = "0a15959e9b687adb1e86a2295a17b5a5"

    def bv2(body, files=""):
        return (
            '<div class="view-thead"><p>제목</p><ul class="view-info"><li><strong>작성일</strong><span>26.10.06</span>'
            f'</li></ul></div><div id="view-detail-data">{body}</div><div class="file-area">{files}</div>'
        )

    raw(tmp_path, "biz-notice", "5801", BIZ + "5801",
        bv2("포스터 참고", f'<a href="//wfile.kookmin.ac.kr/files-v2/a.hwp?id={file_id}">a.hwp</a>'))
    raw(tmp_path, "biz-notice", "5802", BIZ + "5802",
        bv2(f'<img src="https://wfile.kookmin.ac.kr/files-v2/a.jpg?type=image&id={file_id}">'))
    raw(tmp_path, "biz-notice", "5803", BIZ + "5803", bv2(f'<p><img src="{DATA_IMG}"></p>'))  # 붙여 넣은 포스터
    # 템플릿 모름: 엔진이 본문 영역을 읽은 글(이미지가 있음)과 엔진이 읽지 못한 원본(글 주소가 아니라 본문이 None)
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), '<html><body><img src="/a.png">포스터</body></html>')
    raw(tmp_path, "www-notice-11", "1002", "https://www.kookmin.ac.kr/x", "<html></html>")
    raw(tmp_path, "www-notice-11", "1003", SY.format(1003), f'<html><body><img src="{DATA_IMG}"></body></html>')

    _, posts = read(tmp_path, "biz-notice", "www-notice-11")

    assert [(p["no"], p["template_unknown"], p["info_location"]) for p in posts] == [
        ("5801", False, "첨부만"), ("5802", False, "이미지만"), ("5803", False, "이미지만"),
        ("1001", True, "이미지만"), ("1002", True, "원문 확인 필요"), ("1003", True, "이미지만"),
    ]
    assert all("base64" not in str(p) for p in posts)  # data: 주소는 이미지 목록에도 가공 결과에도 넣지 않는다.


def test_skipped_and_mirror_posts_are_not_read(tmp_path):
    raw(tmp_path, "software-notice", "5", None, mirror_of="12482")
    raw(tmp_path, "software-notice", "6", CMS.format(6), skipped="요청하지 않는 주소")

    [result], posts = read(tmp_path, "software-notice")

    assert posts == [{"key": "software-notice", "folder": "5", "no": "5", "mirror_of": "12482"}]
    assert (result["read"], result["mirrors"], result["skipped"]) == (0, 1, 1)


@pytest.mark.parametrize("pinned", [False, True])
def test_mirror_post_of_test_period_is_kept_only_while_pinned(tmp_path, pinned):
    # 고정이 풀린 본교 글은 시험 기간이라 빠진다. 그 미러를 넘기면 적재가 본교 글을 못 찾았다는 메모에 시험 기간
    # 글번호가 나온다(DEC-021). 지금도 고정이면 본교 글도 남으므로 넘긴다.
    raw(tmp_path, "software-notice", "5", None, mirror_of="12482", list_date="2025-09-20", pinned=pinned)

    [result], posts = read(tmp_path, "software-notice")

    assert len(posts) == pinned and (result["mirrors"], result["test_period"]) == (int(pinned), int(not pinned))


def test_old_general_mirror_post_is_dropped(tmp_path):
    # 본교 글은 시작일 전이라 빠지거나 받지 않았다. 넘기면 적재가 실행마다 본교 글을 못 찾았다고 남긴다.
    raw(tmp_path, "software-notice", "5", None, mirror_of="12482", list_date="2026-08-01")

    [result], posts = read(tmp_path, "software-notice")

    assert posts == [] and (result["mirrors"], result["before_start"]) == (0, 1)


@pytest.mark.parametrize("pinned", [False, True])
def test_post_also_in_test_data_is_kept_only_while_pinned(tmp_path, pinned):
    # 수집이 목록 날짜로 시험 데이터에 넣은 글. 상세에는 날짜가 없고 평소 meta.json에는 목록 날짜가 없다(고정 행).
    raw(tmp_path, "www-notice-11", "2001", SY.format(2001), sy_page(posted=None), pinned=pinned)
    folder = tmp_path / "test-raw/www-notice-11/2001"
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text(json.dumps({**GOOD, "no": "2001", "list_date": "2025-10-20"}), encoding="utf-8")

    [result], posts = read(tmp_path, "www-notice-11")

    # 지금도 고정이면 필요한 공지일 수 있어 화면에 남기고, 지시문 다듬기에서 빼도록 표시한다
    # (2026-10-17-pinned-test-period-notices-shown.md).
    assert [(p["no"], p["test_data"]) for p in posts] == ([("2001", True)] if pinned else [])
    assert (result["test_period"], result["test_data"]) == ((0, 1) if pinned else (1, 0))


def test_broken_test_data_post_fails_without_its_number(tmp_path):
    # 날짜 칸이 깨진 시험 데이터 글번호가 '읽지 못한 원본'으로 화면에 나오지 않게 한다(DEC-021). 목록 날짜가 깨지면
    # 끌어올린 글(지금 목록에 걸린 공지)인지 알 수 없어 조용히 빼지 않는다.
    raw(tmp_path, "www-notice-11", "2001", SY.format(2001), sy_page(posted=None), list_date="2025.09.20")
    raw(tmp_path, "www-notice-11", "2002", SY.format(2002), sy_page())
    (tmp_path / "raw/www-notice-11/2002/meta.json").write_text('{"no": "2002", ', encoding="utf-8")  # 쓰다 만 파일
    for no in ("2001", "2002"):
        folder = tmp_path / f"test-raw/www-notice-11/{no}"
        folder.mkdir(parents=True)
        (folder / "meta.json").write_text(json.dumps({**GOOD, "no": no, "list_date": "2025-09-20"}), encoding="utf-8")

    [result], posts = read(tmp_path, "www-notice-11")

    # meta.json이 깨진 글은 고정인지 알 수 없다. 화면에 남겨야 할 글일 수 있어 실패로 알리되, 글번호는 내지 않는다.
    assert posts == [] and result["unreadable"] == []
    assert (result["test_period"], result["test_data_failed"]) == (0, 2)


def test_test_data_post_that_cannot_be_read_is_counted_without_its_number(tmp_path):
    # 남길 시험 데이터 글이 처음 보는 템플릿이거나 상세가 없어도, 글번호를 "템플릿을 고친다"와 함께 내면 사람이 시험
    # 글을 열게 된다(DEC-021). 수만 세어 실패로 알린다. 이동해 받은 글이어도 폴더를 지우라고 하지 않는다. 시험 데이터에
    # 있는 글은 수집이 다시 받지 않아 공지가 사라진다.
    raw(tmp_path, "www-notice-11", "2001", SY.format(2001), "<html></html>", pinned=True, list_date="2025-09-15",
        final_url="https://x/login")
    raw(tmp_path, "www-notice-11", "2002", SY.format(2002), pinned=True, list_date="2025-09-16")  # detail.html이 없다

    [result], posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["test_data"]) for p in posts] == [("2001", True)]
    assert (result["template_unknown"], result["unreadable"], result["test_data_failed"]) == ([], [], 2)
    assert result["notes"][1:] == []  # 목록 1쪽 원본이 없다는 메모만 남는다.


def test_test_period_post_with_broken_list_date_fails_without_its_number(tmp_path):
    # 상세 작성일이 시험 기간인 일반글. 손으로 잘못 고친 목록 날짜 때문에 끌어올린 글(지금 목록에 걸린 공지)인지 알 수
    # 없다. 조용히 빼지 않고 실패로 알리되, 글번호는 화면에 내지 않는다(DEC-021).
    raw(tmp_path, "www-notice-11", "2001", SY.format(2001), sy_page(posted="2025.09.15"), list_date="2026.10.01")

    [result], posts = read(tmp_path, "www-notice-11")

    assert posts == [] and result["unreadable"] == []
    assert (result["test_period"], result["test_data_failed"]) == (0, 1)


def test_bumped_general_post_with_broken_list_date_is_unreadable(tmp_path):
    # 시험과 관계없는 글은 글번호를 내도 된다. 조용히 '시작일 전'으로 빼지 않고 읽지 못한 원본으로 알린다.
    raw(tmp_path, "www-notice-11", "5001", SY.format(5001), sy_page(posted="2026.08.01"), list_date="2026.09.01")

    [result], posts = read(tmp_path, "www-notice-11")

    assert posts == [] and result["before_start"] == 0 and result["unreadable"] == ["5001(ValueError)"]


@pytest.mark.parametrize(
    "detail, meta",
    [
        (sy_page(posted=None), {}),  # 상세에 날짜 칸이 없다
        (sy_page(posted="2026.10.01"), {}),  # 상세 날짜가 시작일 뒤다
        (sy_page(posted=None), {"rss_posted": "2026-10-01T09:00:00+09:00"}),  # board-v2 모양
    ],
    ids=["no-detail-date", "detail-after-start", "rss-date"],
)
def test_bumped_post_also_in_test_data_is_kept_whatever_its_detail_date(tmp_path, detail, meta):
    raw(tmp_path, "www-notice-11", "5002", SY.format(5002), detail, list_date="2026-10-01", **meta)
    folder = tmp_path / "test-raw/www-notice-11/5002"
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text(json.dumps({**GOOD, "no": "5002", "list_date": "2025-09-15"}), encoding="utf-8")

    [result], posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["test_data"]) for p in posts] == [("5002", True)] and result["test_period"] == 0


def test_bumped_post_also_in_test_data_with_unknown_template_fails_without_its_number(tmp_path):
    raw(tmp_path, "www-notice-11", "5003", SY.format(5003), "<html></html>", list_date="2026-10-01")
    folder = tmp_path / "test-raw/www-notice-11/5003"
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text(json.dumps({**GOOD, "no": "5003", "list_date": "2025-09-15"}), encoding="utf-8")

    [result], posts = read(tmp_path, "www-notice-11")

    assert [p["test_data"] for p in posts] == [True] and result["template_unknown"] == []
    assert (result["test_period"], result["test_data_failed"]) == (0, 1)


@pytest.mark.parametrize(
    "pinned, meta",
    [
        (False, {"fetched_at": None}),  # 받은 시각 칸을 지웠다
        (True, {"list_date": "2025.09.15"}),  # 상세에 날짜가 없고 목록 날짜를 점으로 고쳤다
        (True, {"fetched_at": "2026-10-15T25:00:00+09:00"}),  # 앞 10자는 날짜라 맞아 보인다
    ],
    ids=["no-fetched-at", "dotted-list-date", "bad-hour"],
)
def test_test_data_post_with_broken_meta_fields_fails_without_its_number(tmp_path, pinned, meta):
    raw(tmp_path, "www-notice-11", "2001", SY.format(2001), sy_page(posted=None), pinned=pinned, **meta)
    folder = tmp_path / "test-raw/www-notice-11/2001"
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text(json.dumps({**GOOD, "no": "2001", "list_date": "2025-09-15"}), encoding="utf-8")

    [result], posts = read(tmp_path, "www-notice-11")

    assert posts == [] and result["unreadable"] == [] and result["test_data_failed"] == 1


def test_bumped_post_also_in_test_data_is_kept_with_mark(tmp_path):
    # 시험 데이터를 받을 때는 목록 날짜가 2025-09였지만, 그 뒤 끌어올려져 평소 수집이 받은 글.
    raw(tmp_path, "www-notice-11", "5002", SY.format(5002), sy_page(posted="2025.09.15"), list_date="2026-10-01")
    folder = tmp_path / "test-raw/www-notice-11/5002"
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text(json.dumps({**GOOD, "no": "5002", "list_date": "2025-09-15"}), encoding="utf-8")

    [result], posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["test_data"]) for p in posts] == [("5002", True)] and result["test_period"] == 0


def test_test_period_posts_stay_only_while_pinned_and_old_general_posts_are_dropped(tmp_path):
    for no, posted, pinned in [
        (2001, "2025.09.15", True),  # 지금도 고정된 시험 기간 글은 표시를 붙여 남긴다.
        (2002, "2025.10.31", False),
        (2003, "2026.08.16", False),  # 시작일 전 일반글
        (2004, "2026.08.16", True),  # 시작일 전이어도 고정글은 남는다.
        (2005, "2026.08.17", False),  # 시작일 당일
        (2006, "2025.08.31", False),
    ]:
        raw(tmp_path, "www-notice-11", str(no), SY.format(no), sy_page(posted=posted), pinned=pinned)
    # 상세에 게시일이 없으면 목록 날짜로 거른다.
    raw(tmp_path, "www-notice-11", "2007", SY.format(2007), sy_page(posted=None), list_date="2025-09-20")
    # 뺀 글은 처음 보는 템플릿이어도 알리지 않는다(시험 기간 글번호를 화면에 내지 않는다).
    raw(tmp_path, "www-notice-11", "2008", SY.format(2008), "<html></html>", list_date="2025-09-21")

    [result], posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["test_data"]) for p in posts] == [("2001", True), ("2004", False), ("2005", False)]
    assert (result["read"], result["test_data"], result["test_period"], result["before_start"]) == (3, 1, 3, 2)
    assert result["template_unknown"] == []


def test_general_post_collected_by_its_list_date_is_kept(tmp_path):
    # 목록에는 끌어올린 날짜(시작일 뒤), 상세에는 처음 작성일(시작일 전)이 보이는 글. 수집이 범위 안 글로 받았다.
    raw(tmp_path, "www-notice-11", "5001", SY.format(5001), sy_page(posted="2026.08.01"), list_date="2026-09-01")

    [result], posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["posted"]) for p in posts] == [("5001", date(2026, 8, 1))] and result["before_start"] == 0


def test_bumped_post_first_written_in_test_period_is_kept_with_mark(tmp_path):
    # 상세의 처음 작성일이 2025-09~10이라도 지금 목록에 걸린 글이다. test-raw에도 없어 빼도 시험을 지키지 못하고
    # 공지만 숨는다. 고정글처럼 남기고 지시문 다듬기에서 빼도록 표시한다.
    raw(tmp_path, "www-notice-11", "5002", SY.format(5002), sy_page(posted="2025.09.15"), list_date="2026-09-01")

    [result], posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["test_data"]) for p in posts] == [("5002", True)] and result["test_period"] == 0


def test_detail_date_with_time_is_compared_as_a_date(tmp_path, monkeypatch):
    # 엔진이 게시일을 날짜+시각으로 돌려줘도 모든 글이 읽지 못한 원본이 되지 않는다(collect.md 9번).
    real = syworks.parse_detail

    def with_time(html, url):
        return {**real(html, url), "posted": datetime(2026, 10, 2, 9, 30, tzinfo=KST)}

    monkeypatch.setattr(syworks, "parse_detail", with_time)
    raw(tmp_path, "www-notice-11", "5003", SY.format(5003), sy_page())

    [result], posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["posted"]) for p in posts] == [("5003", date(2026, 10, 2))] and result["unreadable"] == []


def test_wrong_dates_are_unknown(tmp_path):
    # 2000년 전이나 받은 날(2026-10-15) 뒤의 날짜는 잘못 쓴 것이라 다음 값으로 넘어간다.
    raw(tmp_path, "www-notice-11", "3001", SY.format(3001), sy_page(posted="9999.12.31"), list_date="2026-10-01")
    raw(tmp_path, "www-notice-11", "3002", SY.format(3002), sy_page(posted="0001.01.01"))  # 시작일 전으로 빠지지 않는다
    raw(tmp_path, "www-notice-11", "3003", SY.format(3003), sy_page(posted="2026.10.16"), list_date="0001-01-01")

    _, posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["posted"]) for p in posts] == [("3001", date(2026, 10, 1)), ("3002", None), ("3003", None)]


def test_unreadable_raw_files_skip_only_that_post(tmp_path):
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page())
    (tmp_path / "raw/www-notice-11/1001/meta.json").write_text('{"no": "1001", ', encoding="utf-8")  # 쓰다 만 파일
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page())
    meta = tmp_path / "raw/www-notice-11/1002/meta.json"
    meta.write_text(meta.read_text(encoding="utf-8"), encoding="utf-8-sig")  # 메모장으로 고친 파일
    raw(tmp_path, "www-notice-11", "1003", SY.format(1003))  # detail.html이 없다
    raw(tmp_path, "www-notice-11", "1004", SY.format(1004), sy_page())
    (tmp_path / "raw/www-notice-11/1004/meta.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")  # 깊은 중첩
    raw(tmp_path, "software-notice", "5940038", CMS.format(5940038), fixture("cms/detail-software-5940038.html"))

    (www, cms), posts = read(tmp_path, "www-notice-11", "software-notice")

    # meta.json을 읽을 때 난 오류가 먼저 쌓인다. 깊은 중첩은 Windows에서 RecursionError, CI(Linux)에서는 읽힌 뒤 모양이
    # 달라 ValueError다. 어느 쪽이든 그 글만 빠진다.
    assert www["unreadable"][::2] == ["1001(JSONDecodeError)", "1003(FileNotFoundError)"]
    assert www["unreadable"][1] in ("1004(RecursionError)", "1004(ValueError)")
    assert [(p["key"], p["no"]) for p in posts] == [("www-notice-11", "1002"), ("software-notice", "5940038")]
    assert cms["unreadable"] == []


@pytest.mark.parametrize(
    "meta, error",
    [
        ([1, 2], "ValueError"),
        ({**GOOD, "no": 1001}, "ValueError"),  # 글번호가 글자가 아니면 기록·화면에 쓰다 멈춘다.
        ({**GOOD, "url": 5}, "ValueError"),  # 주소가 글자가 아니면 엔진이 잡지 않는 오류로 실행 전체가 멈춘다.
        ({k: v for k, v in GOOD.items() if k != "pinned"}, "ValueError"),
        ({**GOOD, "pinned": "false"}, "ValueError"),  # 글자 "false"는 참으로 읽혀 옛 일반글이 남는다.
        ({**GOOD, "fetched_at": "어제"}, "ValueError"),
        ({**GOOD, "url": None}, "ValueError"),  # 미러 글이 아닌데 주소가 없다
        # 원문 주소는 화면에 나간다. 템플릿 모름 글이면 엔진의 주소 검사를 거치지 않고 그대로 쓴다.
        ({**GOOD, "url": "javascript:alert(1)"}, "ValueError"),
        ({**GOOD, "url": "https://evil.example/user/kmuNews/notice/11/1001/view.do"}, "ValueError"),
        # 글번호가 폴더와 다르면 같은 공지가 두 번 나오고, '../'가 든 글번호로 가공 결과 경로를 만들면 폴더 밖에 쓴다.
        ({**GOOD, "no": "1003"}, "ValueError"),
        ({**GOOD, "no": "../../x"}, "ValueError"),
        ({**GOOD, "url": None, "mirror_of": {"x": "<script>"}}, "ValueError"),
        ({**GOOD, "url": None, "mirror_of": "../1"}, "ValueError"),
        # 같은 사이트여도 엔진의 주소 검사에서 떨어지면 템플릿 모름이 되어 검사 없이 원문 주소로 나간다.
        ({**GOOD, "url": 'https://www.kookmin.ac.kr/x" onmouseover="alert(1)'}, "ValueError"),
        ({**GOOD, "url": "https://user@www.kookmin.ac.kr/user/kmuNews/notice/11/1001/view.do"}, "ValueError"),
        ({**GOOD, "url": "https://www.kookmin.ac.kr:8443/user/kmuNews/notice/11/1001/view.do"}, "ValueError"),
        ({**GOOD, "url": f"https://www.kookmin.ac.kr/{chr(0x202E)}gpj.exe"}, "ValueError"),
        ({**GOOD, "label": {"x": "<b>"}}, "ValueError"),
    ],
    ids=[
        "not-dict", "number-no", "number-url", "no-pinned", "text-pinned", "bad-fetched-at", "no-url",
        "script-url", "other-host", "other-folder", "path-no", "dict-mirror", "path-mirror",
        "quote-url", "account-url", "port-url", "hidden-char-url", "dict-label",
    ],
)
def test_meta_with_wrong_fields_skips_only_that_post(tmp_path, meta, error):
    # 문법은 맞지만 사람이 고치다 칸을 틀린 meta.json(10/16 생활관처럼 손으로 고치는 일이 있다)
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page())
    (tmp_path / "raw/www-notice-11/1001/meta.json").write_text(json.dumps(meta), encoding="utf-8")
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page())
    raw(tmp_path, "software-notice", "5940038", CMS.format(5940038), fixture("cms/detail-software-5940038.html"))

    (www, _), posts = read(tmp_path, "www-notice-11", "software-notice")

    assert www["unreadable"] == [f"1001({error})"]
    assert [(p["key"], p["no"]) for p in posts] == [("www-notice-11", "1002"), ("software-notice", "5940038")]


def test_wrong_list_date_matters_only_when_it_is_needed(tmp_path):
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(), list_date="2026.10.02")  # 상세 날짜가 있다
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page(posted=None), list_date="2026.10.02")

    [result], posts = read(tmp_path, "www-notice-11")

    assert [p["no"] for p in posts] == ["1001"] and result["unreadable"] == ["1002(ValueError)"]


def test_posts_without_any_date_are_kept_and_counted(tmp_path):
    # 시험 기간 글인지 알 수 없다. 공지는 숨기지 않고(ETL-084), 수를 남겨 지시문 다듬기에서 빼게 한다(P7, DEC-021).
    raw(tmp_path, "www-notice-11", "4001", SY.format(4001), sy_page(posted=None), pinned=True)
    raw(tmp_path, "www-notice-11", "4002", SY.format(4002), sy_page())

    [result], posts = read(tmp_path, "www-notice-11")

    assert [(p["no"], p["posted"]) for p in posts] == [("4001", None), ("4002", date(2026, 10, 2))]
    assert result["date_unknown"] == 1


def test_missing_detail_of_test_period_post_is_only_counted(tmp_path):
    # 읽지 못한 원본으로 알리면 시험 기간 글번호가 화면에 나온다(DEC-021).
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), list_date="2025-09-20")  # detail.html이 없다

    [result], posts = read(tmp_path, "www-notice-11")

    assert posts == [] and result["test_period"] == 1 and result["unreadable"] == []


def test_test_data_is_read_from_test_raw_and_kept_whatever_its_dates(tmp_path):
    # 시험 데이터 가공(P7)은 test-raw/·test-lists/만 읽고 평소 가공의 시험 기간·시작일 거르기를 하지 않는다. 모두 시험 글이다.
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(posted="2025.09.15"), root="test-raw")
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page(posted="2025.08.01"), root="test-raw")
    raw(tmp_path, "www-notice-11", "1003", SY.format(1003), sy_page())  # 평소 원본은 읽지 않는다
    page1 = sy_list((1001, True, "장학", "목록 제목"))
    listing(tmp_path, "www-notice-11", "20251017-120000-p1.html", page1, root="test-lists")

    [result], posts = process([BOARDS["www-notice-11"]], tmp_path, None, test_data=True)

    assert [p["no"] for p in posts] == ["1001", "1002"] and all(p["test_data"] for p in posts)
    assert result["test_period"] == result["before_start"] == 0 and result["test_data"] == 2
    assert posts[0]["pinned"] and posts[0]["label"] == "장학"  # test-lists/의 1쪽에서 읽는다


NOW = datetime(2026, 10, 17, 22, 0, tzinfo=KST)  # 오늘에서 60일 전은 2026-08-18이다.


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CRAWLER_CONTACT", "team@example.com")

    def no_requests(*args, **kwargs):  # 가공이 학교 사이트에 요청하는 도구를 만들면 시험이 실패한다.
        pytest.fail("가공이 Fetcher를 만들었다")

    monkeypatch.setattr(run, "Fetcher", no_requests)
    (tmp_path / "state").mkdir()
    (tmp_path / "state/start-date.txt").write_text("2026-08-17\n", encoding="utf-8")
    return tmp_path


def start(*flags):
    """run --step process를 돌린다. (돌려준 값, 실행 기록)"""
    code = run.main(["--step", "process", "--boards", "www-notice-11", *flags], now=lambda: NOW)
    logs = list((Path(os.environ["KONNECT_DATA_DIR"]) / "logs").glob("*.json"))
    return code, json.loads(logs[0].read_text(encoding="utf-8")) if logs else None


def test_run_process_reads_without_requests(data, capsys):
    raw(data, "www-notice-11", "1001", SY.format(1001), sy_page())
    raw(data, "www-notice-11", "1002", SY.format(1002), sy_page(posted=None))

    code, log = start()

    assert code == 0
    assert log["step"] == "process" and log["status"] == "ok" and log["start_date"] == "2026-08-17"
    assert log["boards"][0]["read"] == 2
    assert "가공 ok: 읽은 글 2건(처음 보는 템플릿 0건, 날짜 모름 1건, 시험 데이터 표시 0건 포함)" in capsys.readouterr().out
    lock, _ = run._lock(data / "state/run.lock")  # 수집과 같은 잠금을 쓰고, 끝나면 풀린다.
    assert lock
    lock.close()


def test_run_process_keeps_info_location_from_the_body_before_masking(data):
    # 정보 위치는 processed/까지 남고, 가리기 전 본문으로 정한다(1단계 분석과 같은 기준). 가리면 전화 11자가 [전화] 4자가
    # 되어 공백을 뺀 본문이 63자에서 56자로 SHORT 아래가 된다.
    raw(data, "www-notice-11", "1001", SY.format(1001), sy_page(body="가" * 50 + " 문의 02-000-0000<img src='/a.png'>"))

    code, _ = start()

    saved = json.loads((data / "processed/www-notice-11/1001.json").read_text(encoding="utf-8"))
    assert code == 0 and "[전화]" in saved["body"] and saved["info_location"] == "본문"
    assert _info_location(saved, "syworks") == "이미지만"  # 가린 본문으로 정했다면 달라진다.


def test_run_process_needs_no_contact(data, monkeypatch):
    # 요청하지 않으므로 User-Agent에 넣는 연락 메일이 없어도 된다.
    monkeypatch.delenv("CRAWLER_CONTACT")
    raw(data, "www-notice-11", "1001", SY.format(1001), sy_page())

    code, log = start()

    assert code == 0 and log["status"] == "ok"


def test_run_process_names_only_the_missing_data_dir(monkeypatch, capsys):
    monkeypatch.delenv("KONNECT_DATA_DIR", raising=False)
    monkeypatch.delenv("CRAWLER_CONTACT", raising=False)

    assert run.main(["--step", "process", "--boards", "www-notice-11"]) == 1
    assert capsys.readouterr().out.startswith("KONNECT_DATA_DIR가 없다.")


def test_run_process_stops_without_start_date(data):
    (data / "state/start-date.txt").unlink()

    code, log = start()

    assert code == 1 and log["status"] == "stopped" and "start-date.txt" in log["reason"] and "boards" not in log


def test_run_process_blocked_by_lock_is_logged_as_process(data):
    # 적재가 실행 기록을 crawl_runs에 넣을 때 수집 기록과 섞이지 않게 한다.
    held, _ = run._lock(data / "state/run.lock")
    try:
        code, log = start()
    finally:
        held.close()

    assert code == 1 and log["status"] == "stopped" and log["step"] == "process"


def test_run_process_returns_1_for_unknown_template(data, capsys):
    raw(data, "www-notice-11", "1001", SY.format(1001), "<html></html>", list_date="2026-10-01")
    raw(data, "www-notice-11", "1002", SY.format(1002), sy_page())

    code, log = start()

    assert code == 1 and log["status"] == "failed" and log["boards"][0]["read"] == 2
    out = capsys.readouterr().out
    assert "읽은 글 2건(처음 보는 템플릿 1건, 날짜 모름 0건, 시험 데이터 표시 0건 포함)" in out
    # 원본을 다시 받지 않으므로 실행마다 실패한다. 사람이 할 일을 함께 쓴다. 처음 보는 템플릿이어도 글은 남겨야
    # 하므로(6-1절) 글을 통째로 빼는 "skipped"는 안내하지 않는다(로그인 화면으로 이동한 글만 메모로 안내한다).
    assert "www-notice-11: 처음 보는 템플릿 1001. 템플릿을 고친다(collect.md 9번)" in out and "skipped" not in out


def test_run_process_returns_1_for_test_data_post_without_its_number(data, capsys):
    raw(data, "www-notice-11", "2001", SY.format(2001), "<html></html>", pinned=True, list_date="2025-09-15")

    code, log = start()

    out = capsys.readouterr().out
    assert code == 1 and log["status"] == "failed" and log["boards"][0]["test_data_failed"] == 1
    assert "www-notice-11: 시험 데이터 글 1건을 읽지 못했다" in out and "2001" not in out
    assert "2001" not in json.dumps(log, ensure_ascii=False)  # 실행 기록(나중에 crawl_runs)에도 남지 않는다.


def test_run_process_returns_1_for_unreadable_raw(data, capsys):
    raw(data, "www-notice-11", "1001", SY.format(1001))  # detail.html이 없다
    raw(data, "www-notice-11", "1002", SY.format(1002), sy_page())

    code, log = start()

    assert code == 1 and log["status"] == "failed" and log["boards"][0]["read"] == 1  # 다른 글은 읽는다
    assert "www-notice-11: 읽지 못한 원본 1001(FileNotFoundError)" in capsys.readouterr().out


def test_run_process_test_data_writes_test_processed_without_start_date(data):
    # 시험 데이터 가공은 시작일을 쓰지 않고, 평소 결과(processed/)와 섞이지 않게 test-processed/에 쓴다.
    (data / "state/start-date.txt").unlink()
    raw(data, "www-notice-11", "1001", SY.format(1001), sy_page(posted="2025.09.15"), root="test-raw")
    raw(data, "www-notice-11", "1002", SY.format(1002), sy_page())

    code, log = start("--test-data")

    assert code == 0 and log["status"] == "ok" and log["test_data"] is True and log["boards"][0]["read"] == 1
    assert json.loads((data / "test-processed/www-notice-11/1001.json").read_text(encoding="utf-8"))["test_data"]
    assert not (data / "processed").exists()


@pytest.mark.parametrize("flag", ["--first"])
def test_run_process_refuses_collect_options(data, flag):
    with pytest.raises(SystemExit):
        start(flag)
    assert not (data / "logs").exists()


def test_boardv2_posts_are_read(tmp_path):
    # board-v2 상세 A~C형(collect.md 9번)도 다른 엔진처럼 6-1절의 칸을 돌려준다. 게시일은 날짜(date)다.
    raw(tmp_path, "biz-notice", "5725", BIZ + "5725", fixture("board-v2/detail-A-biz-5725.html"))
    raw(tmp_path, "biz-notice", "5801", BIZ + "5801", "<html></html>", list_date="2026-10-07")  # A~C형 머리가 없다
    teaching = "https://teaching.kookmin.ac.kr/introduce/notice/"
    dormitory = "https://dormitory.kookmin.ac.kr/notice/notice/"
    raw(tmp_path, "teaching-notice", "334", teaching + "334", fixture("board-v2/detail-B-teaching-334.html"))
    raw(tmp_path, "dormitory-notice", "690", dormitory + "690", fixture("board-v2/detail-C-dormitory-690.html"))

    results, (a, unknown, b, c) = read(tmp_path, "biz-notice", "teaching-notice", "dormitory-notice")

    assert a["title"] == "[한국능률협회] 미디어 일경험 프로그램 <D-Bridge 미디어 커리어 빌드업>(9/27)"
    assert (a["no"], a["posted"], a["dept"], a["template_unknown"]) == ("5725", date(2026, 9, 10), None, False)
    assert a["body"].splitlines()[0] == a["title"] and len(a["files"]) == 1 and isinstance(a["links"], list)
    assert unknown["template_unknown"] is True and unknown["posted"] == date(2026, 10, 7)
    assert (b["no"], b["posted"], b["dept"], b["template_unknown"]) == ("334", date(2026, 9, 1), None, False)
    assert (c["title"], c["posted"], c["body"], len(c["images"])) == ("2026-2학기 입실 택배 안내", date(2026, 8, 24), "", 1)
    assert [r["read"] for r in results] == [2, 1, 1] and [r["template_unknown"] for r in results] == [["5801"], [], []]
    assert all("홍길동" not in str(p) for p in (a, b, c))  # 머리 칸의 작성자 이름과 B형 '구분' 칸은 읽지 않는다(6-2절).


def test_reader_marked_template_unknown_is_counted(tmp_path, monkeypatch):
    # 처음 보는 템플릿이면 엔진은 오류 대신 본문 영역을 통째로 읽고 template_unknown을 붙여 돌려준다(collect.md 9번).
    def whole_body(html, url):
        return {"no": "1001", "title": None, "posted": None, "dept": None, "label": None, "body": "본문 영역",
                "images": [], "files": [], "links": [], "url": url, "template_unknown": True}

    monkeypatch.setattr(syworks, "parse_detail", whole_body)
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), "<html></html>", list_date="2026-10-01")

    [result], [post] = read(tmp_path, "www-notice-11")

    assert result["template_unknown"] == ["1001"] and post["template_unknown"] is True and post["body"] == "본문 영역"


def test_run_process_reads_and_masks_boardv2_d_to_g(data, monkeypatch):
    # board-v2 상세 D~G형(collect.md 10번)도 run --step process로 읽어 가린 결과를 processed/에 쓴다(collect-process.md P1·P2).
    # G형 게시판(gds)은 boards.yaml에 없어 같은 엔진의 다른 게시판 폴더에 둔다. 형은 페이지 모양으로 가린다(collect.md 10번).
    pages = {
        "art-notice": ("55", "https://art.kookmin.ac.kr/community/notice/55", "detail-D-art-55.html", "2026-08-21"),
        "auto-notice": ("3053", "https://auto.kookmin.ac.kr/board/notice/3053", "detail-E-auto-3053.html", "2026-09-07"),
        "archi-notice": ("85", "https://archi.kookmin.ac.kr/life/notice/85", "detail-F-archi-85.html", "2026-09-30"),
        "design-news": ("4317", "https://design.kookmin.ac.kr/community/news/4317", "detail-G-gds-4317.html", "2026-09-02"),
    }
    for key, (no, url, name, _) in pages.items():
        raw(data, key, no, url, fixture(f"board-v2/{name}"))
    # 10/25 수집 범위를 줄이며 이 게시판들을 껐다(결정 2026-10-25-scope-mis-students). 페이지 읽기를 보려고 시험 안에서만 켠다.
    on = [b | {"enabled": True} if b["key"] in pages else b for b in load_boards()]
    monkeypatch.setattr(run, "load_boards", lambda: on)

    code = run.main(["--step", "process", "--boards", ",".join(pages)], now=lambda: NOW)

    assert code == 0
    for key, (no, _, _, posted) in pages.items():
        text = (data / "processed" / key / f"{no}.json").read_text(encoding="utf-8")
        post = json.loads(text)
        assert (post["posted"], post["template_unknown"], post["dept"]) == (posted, False, None)
        # fixtures의 가짜 이름·전화·이메일(fixtures README)이 가린 결과에 남지 않는다.
        assert [fake for fake in ("홍길동", "김가명", "02-000-0000", "user@example.com") if fake in text] == []
