# 개인정보 가리기(collect 명세 5, 6-2절, 작업 목록 collect-process.md P2) 시험.
# 가짜 값(홍길동, 김가명, 02-000-0000, user@example.com)과 fixtures만 쓰고 학교 사이트에 요청하지 않는다.
import json
import os
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from konnect.crawler import run
from konnect.crawler.boards import load_boards
from konnect.crawler.collect import _folder
from konnect.crawler.engines.syworks import _lines
from konnect.crawler.fetch import KST, StopCrawl
from konnect.crawler.mask import mask_post, mask_text, url_ok, write_processed
from konnect.crawler.process import process

FIXTURES = Path(__file__).parent / "fixtures"
BOARDS = {b["key"]: b for b in load_boards()}
START = date(2026, 8, 17)
SY = "https://www.kookmin.ac.kr/user/kmuNews/notice/11/{}/view.do"
CMS = "https://software.kookmin.ac.kr/software/bulletin/notice.do?mode=view&articleNo={}"
LINC = "https://linc.kookmin.ac.kr/main/menu?gc=605XOAS&do=view&bwrite_id={}"
FAKES = ("02-000-0000", "02.000.0000", "user@example.com", "홍길동", "김가명")
DIGITS = re.compile("[0-9０-９]")


def raw(data, key, no, url, html, **meta):
    """원본 폴더에 글 하나를 collect가 쓰는 모양으로 만든다."""
    folder = data / "raw" / key / _folder(no)
    folder.mkdir(parents=True)
    (folder / "detail.html").write_text(html, encoding="utf-8")
    meta = {"no": no, "url": url, "fetched_at": "2026-10-15T22:00:00+09:00", "pinned": False, "label": None,
            "list_date": None, **meta}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def sy_page(title="제목", body="본문", dept="교학팀", manager="홍길동"):
    """본교 상세 한 쪽. 머리 칸에 담당자 이름과 전화가 있다(docs/recon/detail-structure.md 2-1절)."""
    return (
        f'<div class="view_top"><p class="view_tit">{title}</p><div class="board_etc">'
        f"<span>작성일 2026.10.02</span><span>담당부서 {dept}</span>"
        f'<span>담당자 {manager}<em lang="en"> ☎ 02-000-0000</em></span><span>조회수 <em class="num">12</em></span>'
        f'</div></div><div class="view_cont"><div class="view_inner">{body}</div></div>'
    )


def cms_page(title="제목", body="본문", writer="홍길동", file="신청서.hwp"):
    """cms 상세 한 쪽. 작성자 칸(li.b-writer-box)에 이름이 있다(2-3절)."""
    return (
        f'<div class="b-title-box"><span class="b-title">{title}</span></div>'
        f'<div class="b-etc-box"><ul><li class="b-writer-box"><span>{writer}</span></li>'
        f'<li class="b-date-box"><span>2026-10-02</span></li></ul></div>'
        f'<div class="b-file-box"><div class="b-popup-file-box"><ul>'
        f'<li><a href="?mode=download&articleNo=1001&attachNo=1">{file}</a></li></ul></div></div>'
        f'<div class="b-content-box">{body}</div>'
    )


def written(data, key, no):
    return json.loads((data / "processed" / key / f"{_folder(no)}.json").read_text(encoding="utf-8"))


def mask_all(data, *keys):
    """원본을 읽어 가린 결과를 processed/에 쓴다."""
    boards = [BOARDS[k] for k in keys]
    _, posts = process(boards, data, START)
    write_processed(boards, data, posts)
    return posts


@pytest.mark.filterwarnings("ignore::bs4.XMLParsedAsHTMLWarning")  # RSS도 글자만 본다
@pytest.mark.parametrize("path", sorted(p for p in FIXTURES.rglob("*") if p.suffix in (".html", ".xml")), ids=lambda p: p.name)
def test_no_fake_value_is_left_in_any_fixture_page(path):
    # 메뉴·푸터까지 페이지 글자 전체를 가린다. 태그로 쪼개진 이메일은 엔진의 줄 나누기가 한 덩어리로 잇는다.
    text = _lines(BeautifulSoup(path.read_bytes(), "html.parser"))
    assert any(fake in text for fake in FAKES)

    masked = mask_text(text, {"홍길동"})

    assert [fake for fake in FAKES if fake in masked] == []


@pytest.mark.parametrize("phone", [
    "02-000-0000", "010-0000-0000", "031-000-0000", "02.000.0000", "02. 000. 0000", "02 000 0000",
    "020000000", "0200000000", "01000000000", "(02)000-0000", "+82-2-000-0000", "+82 10 0000 0000", "910-0000",
    "02-000-0000~3, 0000", "02-000-0000~3", "02-000-0000, 0000", "내선 0000", "☎ 0000",
    "０２－０００－００００",  # 전각 숫자와 전각 하이픈
    "02\u2011000\u20110000",  # 비분리 하이픈(NFKC가 U+2010으로 바꾼다)
    "02\u2010000\u20100000", "02\u2013000\u20130000", "02\u2212000\u22120000",
    "02-000\u200b-0000", "02-0\u00ad00-0000", "02-000-\u31640000", "02-000-0000\ufe0f",
])
def test_phone_shapes_are_masked(phone):
    masked = mask_text(f"문의사항: {phone} 로 연락", set())

    assert "[전화]" in masked and not DIGITS.search(masked), masked


def test_extensions_keep_their_labels():
    assert mask_text("TEL 02-000-0000, 0000 (입학)", set()) == "TEL [전화] (입학)"
    assert mask_text("TEL. 02-000-0000~7,9", set()) == "TEL. [전화],9"  # 마지막 한 자리는 개인정보가 아니라 둔다


@pytest.mark.parametrize("mail", [
    "user@example.com", "user＠example.com", "ｕｓｅｒ＠ｅｘａｍｐｌｅ．ｃｏｍ", "user﹫example.com",
    "user @ example.com", "us\u200ber@example.com", "user\u00ad@example.com", "user@exam\u2060ple.com",
    "user@example\u3164.com", "first.last+tag@sub.example.co.kr",
])
def test_mail_shapes_are_masked(mail):
    masked = mask_text(f"접수: {mail} 로 제출", set())

    assert masked == "접수: [이메일] 로 제출", masked


def test_original_text_is_kept_outside_masked_spots():
    # NFKC는 가리기용 사본에만 한다. 원문에 하면 ㈜가 (주)로, 전각 괄호가 반각으로 바뀐다.
    assert mask_text("㈜국민（본사） ０２－０００－００００", set()) == "㈜국민（본사） [전화]"
    assert mask_text("2026학년도 2학기 10월 5일 09:30 접수", set()) == "2026학년도 2학기 10월 5일 09:30 접수"
    assert mask_text(None, {"홍길동"}) is None


@pytest.mark.parametrize("name", [
    "홍길동", "홍\u200b길동", "홍\u00ad길동", "홍\u3164길동", "홍\uffa0길동", "홍\u034f길동", "홍\u2800길동",
    "홍\ufe0f길동", "홍\U000e0100길동", unicodedata.normalize("NFD", "홍길동"),
])
def test_listed_names_are_masked_through_hidden_characters(name):
    # 빈칸 모양 글자는 빈칸으로 바꾸지 않고 지운다. 빈칸으로 바꾸면 '홍 길동'이 되어 이름 목록과 맞지 않는다.
    assert mask_text(f"강연: {name}님 특강", {"홍길동"}) == "강연: [이름]님 특강"


@pytest.mark.parametrize("line, expected", [
    ("담당: 김가명 (02-000-0000)", "담당: [이름] ([전화])"),
    ("문의: 학생지원팀 김가명 선생님(user@example.com)", "문의: 학생지원팀 [이름] 선생님([이메일])"),
    ("담당자 김가명, 이가명 (내선 0000)", "담당자 [이름], [이름] ([전화])"),
    ("담당자 김가명 연락처 02-000-0000", "담당자 [이름] 연락처 [전화]"),
    ("문의처 : 교학팀 김가명 주무관 / 02-000-0000", "문의처 : 교학팀 [이름] 주무관 / [전화]"),
    ("문의 김\u200b가명(☎ 0000)", "문의 [이름]([전화])"),
    ("담당 교수: 김가명", "담당 교수: [이름]"),
])
def test_names_on_contact_lines_are_masked_without_the_name_list(line, expected):
    # 머리 칸의 이름이 모두 홍길동인 fixtures만으로 시험하면 이름 목록만으로 통과한다. 목록에 없는 이름으로 본다.
    assert mask_text(f"신청 안내\n{line}\n끝", {"홍길동"}) == f"신청 안내\n{expected}\n끝"


@pytest.mark.parametrize("line", [
    "자세한 사항은 교학팀으로 문의 바랍니다.", "문의사항은 학과 사무실로 연락 주세요", "문의 바랍니다",
    "담당부서 앵커사업단", "문의: 교학팀 (TEL 없음)",
    "담당자 변경 안내", "장학금 신청 문의 안내", "2026 담당 교수 면담 안내", "담당: 장학금 신청 접수",  # 제목·줄 끝 낱말
])
def test_contact_lines_without_names_stay(line):
    assert mask_text(line, set()) == line


def test_post_fields_are_masked_and_addresses_with_personal_data_are_dropped():
    post = {
        "key": "software-notice", "folder": "1001", "no": "1001", "posted": date(2026, 10, 2),
        "title": "김가명 교수 특강 (02-000-0000)", "dept": "교학팀 김가명", "label": "김가명",
        "body": "강연: 김가명\n문의: user@example.com", "url": CMS.format(1001),
        "files": [
            {"name": "신청서_김가명.hwp", "url": "https://x.example/a.hwp"},
            {"name": "안내.pdf", "url": "https://x.example/%EA%B9%80%EA%B0%80%EB%AA%85.pdf"},
        ],
        "images": ["https://x.example/a.png", "https://x.example/김가명.png"],
        "links": ["https://forms.gle/abc", "https://x.example/?to=user%40example.com"],
    }

    masked = mask_post(post, {"김가명"})

    assert masked["title"] == "[이름] 교수 특강 ([전화])"
    assert masked["dept"] == "교학팀 [이름]" and masked["label"] == "[이름]"
    assert masked["body"] == "강연: [이름]\n문의: [이메일]"
    # 첨부는 이름을 가려 남긴다. 주소에 개인정보가 있으면 주소만 뺀다(첨부가 있다는 사실은 정보 위치에 쓴다).
    assert masked["files"] == [
        {"name": "신청서_[이름].hwp", "url": "https://x.example/a.hwp"}, {"name": "안내.pdf", "url": None},
    ]
    assert masked["images"] == ["https://x.example/a.png"] and masked["links"] == ["https://forms.gle/abc"]
    assert post["title"] == "김가명 교수 특강 (02-000-0000)"  # 읽기 결과는 고치지 않는다
    mirror = {"key": "software-notice", "folder": "1002", "no": "1002", "mirror_of": "12453"}
    assert mask_post(mirror, {"김가명"}) == mirror


@pytest.mark.parametrize("url", [
    "https://x.example/a?to=user@example.com", "https://x.example/a?to=user%40example.com",
    "https://x.example/a?to=user%2540example.com", "https://x.example/a?to=user%252540example.com",
    "https://x.example/a?to=user＠example.com", "https://x.example/a?to=user%EF%BC%A0example.com",
    "https://x.example/a?to=us%E2%80%8Ber@example.com", "https://x.example/a?to=us\u200ber%40example.com",
    "https://x.example/a?to=us%C2%ADer@example.com", "https://x.example/a/user@example.com",
    # href="user@example.com"은 글 주소 기준 상대 주소로 풀려 학교 주소가 된다. 학교 주소도 검사한다.
    "https://www.kookmin.ac.kr/user/kmuNews/notice/11/user@example.com",
    "https://user%40example.com/", "http://user@example.com", "https://x.example/a?tel=02-000-0000",
    "https://x.example/%EC%95%88%EB%82%B4_%ED%99%8D%EA%B8%B8%EB%8F%99.png", "https://x.example/홍길동.png",
    "https://x.example/%25ED%2599%258D%25EA%25B8%25B8%25EB%258F%2599.png", "https://x.example/홍%E2%80%8B길동.png",
    "https://x.example/홍%E3%85%A4길동.png", "https://x.example/%C8%AB%B1%E6%B5%BF.png",  # U+3164, EUC-KR
])
def test_addresses_with_personal_data_are_refused(url):
    assert not url_ok(url, {"홍길동"})


@pytest.mark.parametrize("url", [
    "https://forms.gle/abc", "https://www.youtube.com/@kmu?a=%40b",
    "https://software.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/wsJyUiGNsZiYLVytbHbVqwlBBu.jpg",
    "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=123456",
    "https://wfile.kookmin.ac.kr/files-v2/a.png?type=image&id=6d856be0212345678abcdef0123456789",
    "https://x.example/2026-10-02/notice?page=2",
])
def test_ordinary_addresses_pass(url):
    assert url_ok(url, {"홍길동"})


def test_fixture_posts_leave_no_fake_value_in_processed_files(tmp_path):
    # 머리 칸의 이름(본교 담당자, cms 작성자)을 모아 본문의 같은 이름도 가린다.
    raw(tmp_path, "www-notice-11", "12453", SY.format(12453), (FIXTURES / "syworks/detail-11-12453.html").read_text(
        encoding="utf-8"), pinned=True)
    raw(tmp_path, "software-notice", "5940038", CMS.format(5940038), (FIXTURES / "cms/detail-software-5940038.html")
        .read_text(encoding="utf-8"))
    raw(tmp_path, "linc-notice", "340", LINC.format(340), (FIXTURES / "linc-rise/detail-linc-340.html").read_text(
        encoding="utf-8"), pinned=True)

    posts = mask_all(tmp_path, "www-notice-11", "software-notice", "linc-notice")

    assert len(posts) == 3
    for post in posts:
        text = (tmp_path / "processed" / post["key"] / f"{post['folder']}.json").read_text(encoding="utf-8")
        assert [fake for fake in FAKES if fake in text] == []
    sy = written(tmp_path, "www-notice-11", "12453")
    assert sy["dept"] == "앵커사업단" and sy["posted"] == "2026-10-02" and "[이메일]" in sy["body"]


def test_header_names_are_collected_into_state_only_and_mask_other_posts(tmp_path):
    # 머리 칸의 이름·전화는 버리고 작성 부서만 남긴다. 모은 이름은 다른 게시판 글의 본문도 가린다.
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(body="<p>특강: 김가명 교수</p>", manager="홍길동"))
    raw(tmp_path, "software-notice", "1001", CMS.format(1001), cms_page(
        title="홍길동 선생님 안내", body="<p>발표: 홍길동</p>", writer="김가명", file="신청서_홍길동.hwp"))
    raw(tmp_path, "software-notice", "1002", CMS.format(1002), cms_page(writer="관리자", body="<p>관리자에게 문의</p>"))

    mask_all(tmp_path, "www-notice-11", "software-notice")

    sy, cms = written(tmp_path, "www-notice-11", "1001"), written(tmp_path, "software-notice", "1001")
    assert sy["dept"] == "교학팀" and sy["body"] == "특강: [이름] 교수"
    assert cms["title"] == "[이름] 선생님 안내" and cms["body"] == "발표: [이름]"
    assert [f["name"] for f in cms["files"]] == ["신청서_[이름].hwp"]
    # 이름이 아닌 칸 값("관리자")은 이름 목록에 넣지 않는다.
    assert written(tmp_path, "software-notice", "1002")["body"] == "관리자에게 문의"
    names = (tmp_path / "state/names.txt").read_text(encoding="utf-8").split()
    assert sorted(names) == ["김가명", "홍길동"]
    assert [p.name for p in tmp_path.rglob("names.txt")] == ["names.txt"]


def test_tag_split_mail_in_a_body_is_masked(tmp_path):
    body = "<p>접수: <strong>user</strong><strong>@example.co</strong><strong>m</strong></p>"
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(body=body))

    mask_all(tmp_path, "www-notice-11")

    assert written(tmp_path, "www-notice-11", "1001")["body"] == "접수: [이메일]"


def test_names_already_in_state_are_kept_and_used(tmp_path):
    (tmp_path / "state").mkdir()
    (tmp_path / "state/names.txt").write_text("\ufeff이가명\n\n김\n", encoding="utf-8")  # 메모장 BOM, 빈 줄, 한 글자
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(body="<p>이가명 김 교수</p>"))

    mask_all(tmp_path, "www-notice-11")

    assert written(tmp_path, "www-notice-11", "1001")["body"] == "[이름] 김 교수"  # 한 글자는 이름으로 쓰지 않는다
    assert sorted((tmp_path / "state/names.txt").read_text(encoding="utf-8").split()) == ["김", "이가명", "홍길동"]


@pytest.mark.parametrize("inside", [["OneDrive", "data"], ["repo", "data"]])
def test_processed_is_not_written_in_a_repository_or_onedrive(tmp_path, inside):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    data = tmp_path.joinpath(*inside)
    raw(data, "www-notice-11", "1001", SY.format(1001), sy_page())
    boards = [BOARDS["www-notice-11"]]
    _, posts = process(boards, data, START)

    with pytest.raises(StopCrawl):
        write_processed(boards, data, posts)

    assert not (data / "processed").exists() and not (data / "state" / "names.txt").exists()


def test_run_process_writes_masked_posts_and_logs_no_names(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path))
    (tmp_path / "state").mkdir()
    (tmp_path / "state/start-date.txt").write_text("2026-08-17\n", encoding="utf-8")
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(body="<p>담당: 김가명 (02-000-0000)</p>"))

    code = run.main(["--step", "process", "--boards", "www-notice-11"],
                    now=lambda: datetime(2026, 10, 17, 22, 0, tzinfo=KST))

    assert code == 0
    assert written(tmp_path, "www-notice-11", "1001")["body"] == "담당: [이름] ([전화])"
    log = next((tmp_path / "logs").glob("*.json")).read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert all(fake not in log and fake not in out for fake in FAKES)
    assert os.path.exists(tmp_path / "state/names.txt")
