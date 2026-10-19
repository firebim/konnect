# 개인정보 가리기(collect 명세 5, 6-2절, 작업 목록 collect-process.md P2) 시험.
# 가짜 값(홍길동, 김가명, 02-000-0000, user@example.com)과 fixtures만 쓰고 학교 사이트에 요청하지 않는다.
import json
import os
import re
import time
import unicodedata
from datetime import date, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from konnect.crawler import run
from konnect.crawler.boards import load_boards
from konnect.crawler.collect import ENGINES, _folder
from konnect.crawler.engines.syworks import _lines
from konnect.crawler.fetch import KST, StopCrawl
from konnect.crawler import mask as M
from konnect.crawler.mask import WRITERS, mask_post, mask_text, text_ok, url_ok, write_processed
from konnect.crawler.process import process

FIXTURES = Path(__file__).parent / "fixtures"
BOARDS = {b["key"]: b for b in load_boards()}
START = date(2026, 8, 17)
SY = "https://www.kookmin.ac.kr/user/kmuNews/notice/11/{}/view.do"
CMS = "https://software.kookmin.ac.kr/software/bulletin/notice.do?mode=view&articleNo={}"
LINC = "https://linc.kookmin.ac.kr/main/menu?gc=605XOAS&do=view&bwrite_id={}"
FAKES = ("02-000-0000", "02.000.0000", "user@example.com", "홍길동", "김가명")
DIGITS = re.compile("[0-9０-９]")


@pytest.fixture(autouse=True)
def masked_text_passes_llm_check(monkeypatch):
    """모든 시험에서 가린 칸은 AI로 보내기 직전 검사(text_ok)를 그 칸을 가린 이름 목록으로 다시 봐도 통과한다(P6).
    가린 글이 다시 걸리면 그 글은 AI로 가지 못한다. 시간을 재는 시험이 있어 끝난 뒤에 본다."""
    done, last = [], [set()]  # (가린 칸, 그 칸의 이름 정규식을 만든 이름들)
    name_re, mask = M._name_re, M._mask

    def recorded_name_re(names):
        last[0] = set(names)
        return name_re(names)

    def recorded_mask(text, rx, found=()):
        done.append((mask(text, rx, found), last[0]))
        return done[-1][0]

    monkeypatch.setattr(M, "_name_re", recorded_name_re)
    monkeypatch.setattr(M, "_mask", recorded_mask)
    yield
    assert [out for out, names in done if out and not text_ok(out, names)] == []


def raw(data, key, no, url, html, root="raw", **meta):
    """원본 폴더에 글 하나를 collect가 쓰는 모양으로 만든다. 시험 데이터는 root="test-raw"."""
    folder = data / root / key / _folder(no)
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
    _, posts = process([BOARDS[k] for k in keys], data, START)
    write_processed(data, posts)
    return posts


@pytest.fixture(autouse=True)
def masking_twice_changes_nothing(request, monkeypatch):
    # 이 파일의 mask_text 입력마다 가린 글을 한 번 더 가려도 같은지 본다. 포스터 글자는 가린 .txt를 실행마다 다시
    # 가린다(P8, 10/18 사용자 정함). 길이 시험은 시간을 재므로 두 번 가리지 않는다.
    if request.node.name.startswith("test_huge_contact_lines_take_linear_time"):
        return
    real = mask_text

    def twice(text, names):
        once = real(text, names)
        assert real(once, names) == once, f"두 번 가리면 달라진다: {once!r}"
        return once

    monkeypatch.setitem(globals(), "mask_text", twice)


@pytest.mark.parametrize("text, expected", [
    ("문의 02-000-0000김가명", "문의 [전화][이름]"),
    ("☎02-000-0000김가명조교", "☎[전화][이름]조교"),
    ("apply@example.com김가명", "[이메일][이름]"),
    ("신청마감2026년10월31일까지", "신청마감2026년10월31일까지"),  # 날짜에 붙은 말은 그대로
    ("문의 02-000-0000번으로", "문의 [전화]번으로"),  # 흔한 성씨로 시작하지 않는다
    # 두 글자는 뒤에 직함·에게·께가 붙을 때만 이름이다(P2 (가)와 같다, 10/18 사용자 정함)
    ("문의 02-000-0000김산", "문의 [전화]김산"), ("문의 02-000-0000김산조교", "문의 [전화][이름]조교"),
    ("문의 02-000-0000김산 선생님께", "문의 [전화][이름] 선생님께"), ("전화 02-000-0000이나 메일로", "전화 [전화]이나 메일로"),
    ("문의 02-000-0000정도", "문의 [전화]정도"),
    # '이'+어미는 이름이 아니다. 끝에 붙은 '입니다'·'드림'은 떼고 앞부분을 본다(10/18 리뷰).
    ("연락처는 02-910-0000이며,", "연락처는 [전화]이며,"), ("02-000-0000이므로", "[전화]이므로"),
    ("02-000-0000이라고", "[전화]이라고"), ("02-000-0000이었습니다", "[전화]이었습니다"),
    ("02-000-0000이니까", "[전화]이니까"), ("02-000-0000이에요", "[전화]이에요"),
    ("문의 02-000-0000김가명입니다", "문의 [전화][이름]입니다"), ("02-000-0000김가명드림", "[전화][이름]드림"),
])
def test_names_glued_after_phones_and_mails_are_masked(text, expected):
    # OCR은 빈칸을 자주 뺀다(P8 손 실행: '02-0000-0000김가명'). 전화·메일 바로 뒤에 붙은, 흔한 성씨로 시작하는 2~4자
    # 낱말(붙은 직함·조사는 뗀다)은 이름으로 보고 그 자리만 가린다(10/18 사용자 정함). 숫자에 붙은 다른 낱말은 그대로다.
    assert mask_text(text, set()) == expected


@pytest.mark.parametrize("text", [  # 진짜 OCR 모양(P8 손 실행, 리뷰 재현)
    "가짜 장학금 신청\n신청마감2026년10월31일\n대상:경영정보학부 재학생\n문의 02-0000-0000김가명",
    "문의:교학팀 김가명 02-000-0000", "담당: 김가명 교수", "문의: 김가명 조교 02-000-0000", "문의:교학팀\n김가명\n02-000-0000",
    "TEL.02-000-0000(김가명)", "☎02-000-0000김가명조교", "담당자 김가명 선생님께 user@example.com로 제출",
    "학번: 20260001 / 주민 900101-1234567", "문의: [이름] 조교 [전화]",
])
def test_masking_poster_text_twice_changes_nothing(text):
    once = mask_text(text, set())
    assert mask_text(once, set()) == once


@pytest.mark.filterwarnings("ignore::bs4.XMLParsedAsHTMLWarning")  # RSS도 글자만 본다
@pytest.mark.parametrize("path", sorted(p for p in FIXTURES.rglob("*") if p.suffix in (".html", ".xml")), ids=lambda p: p.name)
def test_no_fake_value_is_left_in_any_fixture_page(path):
    # 메뉴·푸터까지 페이지 글자 전체를 가린다. 태그로 쪼개진 이메일은 엔진의 줄 나누기가 한 덩어리로 잇는다.
    text = _lines(BeautifulSoup(path.read_bytes(), "html.parser"))
    assert any(fake in text for fake in FAKES)

    masked = mask_text(text, {"홍길동"})

    assert [fake for fake in FAKES if fake in masked] == []
    assert re.findall(r".{0,20}(?<![0-9])0000(?![0-9]).{0,20}", masked) == []  # 가짜 내선 번호(fixtures README)


@pytest.mark.filterwarnings("ignore::bs4.XMLParsedAsHTMLWarning")
@pytest.mark.parametrize("path", sorted(p for p in FIXTURES.rglob("*") if p.suffix in (".html", ".xml")), ids=lambda p: p.name)
def test_fixture_pages_have_no_names_but_the_fake_one(path):
    # fixtures의 이름은 모두 홍길동이다. 지우고 가렸을 때 [이름]이 나오면 학교 주소 줄(정릉로)·RSS 설명·게시판 메뉴 낱말 같은
    # 이름 아닌 낱말을 잘못 잡은 것이다(5차 리뷰).
    text = _lines(BeautifulSoup(path.read_bytes(), "html.parser")).replace("홍길동", "")

    assert [line for line in mask_text(text, set()).split("\n") if "[이름]" in line] == []


@pytest.mark.parametrize("phone", [
    "02-000-0000(교내), 0000(국가), 0000(근로)", "내선: 1234", "(내선:1234)", "내선번호 1234", "☎:1234",
    "02)3456-7890", "031)000-0000", "02·000·0000", "02\u318d000\u318d0000",
    "02-000-0000", "010-0000-0000", "031-000-0000", "02.000.0000", "02. 000. 0000", "02 000 0000",
    "020000000", "0200000000", "01000000000", "(02)000-0000", "+82-2-000-0000", "+82 10 0000 0000", "910-0000",
    "02-000-0000~3, 0000", "02-000-0000~3", "02-000-0000, 0000", "내선 0000", "☎ 0000",
    "０２－０００－００００",  # 전각 숫자와 전각 하이픈
    "02\u2011000\u20110000",  # 비분리 하이픈(NFKC가 U+2010으로 바꾼다)
    "02\u2010000\u20100000", "02\u2013000\u20130000", "02\u2212000\u22120000",
    "02-000\u200b-0000", "02-0\u00ad00-0000", "02-000-\u31640000", "02-000-0000\ufe0f",
    # 4차 리뷰: 숫자 묶음 사이의 여러 글자, 지역번호 모양, 국제 번호, 내선이 붙은 끝 묶음, 결합 문자
    "02/000/0000", "02~000~0000", "02─000─0000", "02ㅡ000ㅡ0000", "02_000_0000", "010•0000•0000", "010∙0000∙0000",
    "02 - 000 - 0000", "[02] 000-0000", "(+82) 31-000-0000", "+82 (2) 000 0000", "+82-(0)2-000-0000", "82-10-0000-0000",
    "+1-212-000-0000", "0507-0000-0000", "02-000-00001", "910 - 0000", "9100000", "0" + chr(0x300) + "2-000-0000",
    # 6차: 연락처 낱말(문의사항)이 있는 줄에서는 빈칸·괄호로 나눈 국제 번호도 받는다
    "+1 212 000 0000", "+86 10 1234 5678", "+44 20 0000 0000", "+1 (212) 000-0000",
])
def test_phone_shapes_are_masked(phone):
    masked = mask_text(f"문의사항: {phone} 로 연락", set())

    assert "[전화]" in masked and not DIGITS.search(masked), masked


def test_extensions_keep_their_labels():
    assert mask_text("TEL 02-000-0000, 0000 (입학)", set()) == "TEL [전화] (입학)"
    assert mask_text("TEL. 02-000-0000~7,9", set()) == "TEL. [전화],9"  # 마지막 한 자리는 개인정보가 아니라 둔다
    assert mask_text("☎ 02-000-0000(교내), 0000(국가), 0000(근로)", set()) == "☎ [전화](교내), [전화](국가), [전화](근로)"
    # gds 상세(detail-G-gds-4317.html)처럼 전화 없이 이어지는 줄의 내선
    assert mask_text("0000 (논문) / 0000 (수업)", set()) == "[전화] (논문) / [전화] (수업)"
    assert mask_text("TEL 02-000-0000, 0000 (입학)\n0000 (장학)", set()) == "TEL [전화] (입학)\n[전화] (장학)"
    assert mask_text("문의 ☎ 0000(학부), 0000(대학원)", set()) == "문의 [전화](학부), [전화](대학원)"  # '원' 끝이어도 내선


@pytest.mark.parametrize("text, expected", [
    ("입금계좌: 국민 012-3456-7890", "입금계좌: 국민 012-3456-7890"),  # 지역·휴대폰 번호가 아닌 앞자리(012)
    ("참가비 1인 @1.5만원", "참가비 1인 @1.5만원"),
    ("TEL 02-000-0000, 1500명 모집", "TEL [전화], 1500명 모집"), ("TEL 02-000-0000, 3000원", "TEL [전화], 3000원"),
    ("20261018 마감", "20261018 마감"), ("2026학년도 2026-1학기", "2026학년도 2026-1학기"),
    # 5차 리뷰: 날짜 뒤 시각 범위, 0으로 시작하지 않고 빈칸·'/'로만 나뉜 숫자
    ("일시: 10.02 1400~1700", "일시: 10.02 1400~1700"), ("일정: 2026.10.02 1400 ~ 1700", "일정: 2026.10.02 1400 ~ 1700"),
    ("2026. 10. 02 / 1400 ~ 1700", "2026. 10. 02 / 1400 ~ 1700"),
    ("2026학년도 82 / 2 / 1000 / 2000", "2026학년도 82 / 2 / 1000 / 2000"), ("합계 82 31 120 1500", "합계 82 31 120 1500"),
    ("82 / 41 / 125 / 2500", "82 / 41 / 125 / 2500"), ("+5 10 100 1000", "+5 10 100 1000"),
    ("가산점 +3 (100) 2000 30000", "가산점 +3 (100) 2000 30000"),
])
def test_accounts_amounts_and_dates_are_not_phones(text, expected):
    assert mask_text(text, set()) == expected


@pytest.mark.parametrize("text, expected", [  # 10/18 사용자 정함 (라)
    ("주민등록번호 000101-3000000", "주민등록번호 [주민번호]"), ("000101 – 4000000 제출", "[주민번호] 제출"),
    ("학번 20260001 김가명", "학번 [학번] 김가명"), ("학번: 20260001", "학번: [학번]"),
    ("000101-5000000", "000101-5000000"), ("2026년 20261018까지", "2026년 20261018까지"),  # 뒤 첫 자리 5, 학번 낱말 없음
    ("학번(20260001)", "학번([학번])"), ("학번은 20260001", "학번은 [학번]"),  # (라) 보충: 괄호·조사·칸 이름을 넘는다
    ("학번/성명: 20260001/김가명", "학번/성명: [학번]/김가명"), ("학번 확인 20261018까지", "학번 확인 20261018까지"),
])
def test_resident_and_student_numbers_are_masked(text, expected):
    assert mask_text(text, set()) == expected


@pytest.mark.parametrize("text", [
    "장소: 경영관 1101(대강당)", "미래관 4106(세미나실)", "참가비 5000(만원)", "정원 1500(학부생) 모집",
    "강의실 3001(본관) 이동", "문의: 1101호(공학관)",
])
def test_numbers_with_place_or_unit_labels_stay(text):
    # 괄호 라벨 내선은 연락처가 있는 줄이거나 둘 이상 이어질 때만 본다. 방·건물·금액·인원 라벨은 내선이 아니다.
    assert mask_text(text, set()) == text


@pytest.mark.parametrize("text, expected", [
    ("문의: 02-000-0000, 2026년 10월 5일까지", "문의: [전화], 2026년 10월 5일까지"),
    ("문의: 02-000-0000, 2026.10.05.까지 제출", "문의: [전화], 2026.10.05.까지 제출"),
    ("담당: 김가명 (02-000-0000) 2026년 10월 5일까지", "담당: [이름] ([전화]) 2026년 10월 5일까지"),
    ("문의: 본관 3층", "문의: 본관 3층"),
    ("문의: 교학팀 (평일 09:00~18:00)", "문의: 교학팀 (평일 09:00~18:00)"),
    ("2026(예정) 접수", "2026(예정) 접수"),
    ("5. 문의: 학생지원팀 장학담당 (02-000-0000, user@example.com)", "5. 문의: 학생지원팀 장학담당 ([전화], [이메일])"),
    ("문의: 02-000-0000, 2026. 10. 5.(일)까지", "문의: [전화], 2026. 10. 5.(일)까지"),
    ("02-000-0000, 2026학년도 2학기", "[전화], 2026학년도 2학기"),
    ("TEL 02-000-0000, 2026 하반기", "TEL [전화], 2026 하반기"),
    ("10. 02-000-0000 (교학팀)", "10. [전화] (교학팀)"), ("12. 010-0000-0000", "12. [전화]"),  # 번호 목록 뒤 전화
])
def test_dates_and_places_near_contacts_stay(text, expected):
    # 내선 규칙이 연도를 먹거나, 숫자에 붙은 낱말(일까지)·장소(본관)·시간(평일)을 이름으로 보면 마감 날짜가 깨진다.
    assert mask_text(text, set()) == expected


@pytest.mark.parametrize("mail", [
    "user@example.com", "user＠example.com", "ｕｓｅｒ＠ｅｘａｍｐｌｅ．ｃｏｍ", "user﹫example.com",
    "user @ example.com", "us\u200ber@example.com", "user\u00ad@example.com", "user@exam\u2060ple.com",
    "user@example\u3164.com", "first.last+tag@sub.example.co.kr",
    "user@example . com", "user@example\u3002com", "user(at)example.com", "user [at] example.com",
    "user@example.c" + chr(0x300) + "om",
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
    "홍" + chr(0x300) + "길동", "홍길" + chr(0x301) + "동",  # 결합 문자(Mn)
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
    ("기타 문의사항은 학생지원팀 김가명 선생님(02-000-0000)께", "기타 문의사항은 학생지원팀 [이름] 선생님([전화])께"),
    ("담당자는 김가명", "담당자는 [이름]"),
    ("문의하실 곳: 김가명", "문의하실 곳: [이름]"),
    ("담당직원: 김가명", "담당직원: [이름]"),
    ("문의: 김가명조교(02-000-0000)", "문의: [이름]조교([전화])"),
    ("문의: 김가명선생님", "문의: [이름]선생님"),
    ("담당 김가명 선생님께 문의", "담당 [이름] 선생님께 문의"),
    ("담당: 김가명, 이가명", "담당: [이름], [이름]"),
    ("문의: 김가명 선생님 / 이가명 선생님", "문의: [이름] 선생님 / [이름] 선생님"),
    ("담당자 김가명", "담당자 [이름]"),
    ("문의 김가명", "문의 [이름]"),
    ("※ 학생지원팀 김가명 ☎ 02-000-0000", "※ 학생지원팀 [이름] ☎ [전화]"),
    ("글쓴이: 김가명", "글쓴이: [이름]"),
    ("등록자 김가명", "등록자 [이름]"),
    ("게시자: 김가명", "게시자: [이름]"),
    ("문의\n김가명 선생님", "문의\n[이름] 선생님"),  # <p>문의</p><p>김가명 선생님</p>
    ("담당: 김은실 (02-000-0000)", "담당: [이름] ([전화])"),  # '실'로 끝나도 이름이다
    ("담당: 김가명 문의: 이가명", "담당: [이름] 문의: [이름]"),  # 다음 칸(문의:) 앞은 줄 끝처럼 본다
    ("담당자: 김가명(교학팀, 02-000-0000)", "담당자: [이름](교학팀, [전화])"),  # 이름 뒤 괄호의 부서
    ("문의: 김가명 (학생지원팀)", "문의: [이름] (학생지원팀)"),
    ("담당: 김가명 주임 (02-000-0000)", "담당: [이름] 주임 ([전화])"),  # 직급
    ("문의: 김가명 강사 (user@example.com)", "문의: [이름] 강사 ([이메일])"),
    ("담당: 김가명 대리", "담당: [이름] 대리"),
    ("문의: 김가명 차장(☎ 4114)", "문의: [이름] 차장([전화])"),
    ("담당: 김가명과 이가명", "담당: [이름]과 [이름]"),
    ("담당: 김가명 또는 이가명 (02-000-0000)", "담당: [이름] 또는 [이름] ([전화])"),
    ("담당: 김가명부장 (02-000-0000)", "담당: [이름]부장 ([전화])"),  # 붙여 쓴 직함을 '장' 거르기보다 먼저 뗀다
    # 10/18 사용자 정함 (다): 키워드+쌍점 칸과 전화·메일 줄에서는 흔한 성씨로 시작하는 낱말을 모양과 관계없이 이름으로 본다
    ("김가명 경영정보 02-000-0000", "[이름] 경영정보 [전화]"),
    ("담당: 김가명, 02-000-0000", "담당: [이름], [전화]"), ("담당자 : 김가명, user@example.com", "담당자 : [이름], [이메일]"),
    ("문의: 김가명/02-000-0000", "문의: [이름]/[전화]"), ("문의: 김가명 - 02-000-0000", "문의: [이름] - [전화]"),
    ("문의: 김가명 | 02-000-0000", "문의: [이름] | [전화]"), ("교학팀 김가명, 02-000-0000", "교학팀 [이름], [전화]"),
    ("문의: 김가명 ☏ 02-000-0000", "문의: [이름] ☏ [전화]"), ("문의: 김가명 휴대폰 010-0000-0000", "문의: [이름] 휴대폰 [전화]"),
    ("문의: 김가명 H.P 010-0000-0000", "문의: [이름] H.P [전화]"), ("문의: 김가명 T. 02-000-0000", "문의: [이름] T. [전화]"),
    ("문의: 학생지원팀(김가명)", "문의: 학생지원팀([이름])"),
    ("○ 문의처: 교학팀(김가명, 02-000-0000)", "○ 문의처: 교학팀([이름], [전화])"),
    ("문의 : 교학팀 / 김가명 / 02-000-0000", "문의 : 교학팀 / [이름] / [전화]"),
    ("문의: 학생지원팀 (담당자: 김가명, 02-000-0000)", "문의: 학생지원팀 (담당자: [이름], [전화])"),
    ("담당: 김가명(조교) 02-000-0000", "담당: [이름](조교) [전화]"),
    ("문의: user@example.com(김가명)", "문의: [이메일]([이름])"), ("☎ 02-000-0000 (담당 김가명)", "☎ [전화] (담당 [이름])"),
    ("02-000-0000(김가명)", "[전화]([이름])"), ("TEL 02-000-0000 (담당 김가명)", "TEL [전화] (담당 [이름])"),
    ("문의: 김가명 학과장", "문의: [이름] 학과장"), ("담당: 김가명 센터장", "담당: [이름] 센터장"),
    ("문의: 김가명 학장님", "문의: [이름] 학장님"), ("담당: 김가명 위원", "담당: [이름] 위원"),
    ("담당: 김가명 외 1명", "담당: [이름] 외 1명"), ("담당: 김가명.", "담당: [이름]."),
    ("문의: 김가명 사무관 (02-000-0000)", "문의: [이름] 사무관 ([전화])"),  # 직함 낱말은 이름이 아니다
    ("문의: 김가명 코디네이터 02-000-0000", "문의: [이름] 코디네이터 [전화]"),
    ("문의: 김가명 책임연구원 02-000-0000", "문의: [이름] 책임연구원 [전화]"),
    # 5차 리뷰: 조사처럼 끝나는 이름(뗀 앞이 이름 아닌 낱말), 직함으로 시작하는 이름
    ("담당: 이하은 (02-000-0000)", "담당: [이름] ([전화])"), ("문의: 이상은 선생님", "문의: [이름] 선생님"),
    ("문의: 공지은 선생님", "문의: [이름] 선생님"), ("담당: 이하은", "담당: [이름]"),
    ("담당자: 이전도 (02-000-0000)", "담당자: [이름] ([전화])"), ("담당자: 최부은 (02-000-0000)", "담당자: [이름] ([전화])"),
    ("작성자 이하은", "작성자 [이름]"), ("이하은 02-000-0000", "[이름] [전화]"),
    ("담당: 박사라 (02-000-0000)", "담당: [이름] ([전화])"), ("문의: 강사랑 (02-000-0000)", "문의: [이름] ([전화])"),
    ("담당: 차장미 (02-000-0000)", "담당: [이름] ([전화])"),
    # 6차: '직함+님'과 그 뒤 조사(흔하지 않은 성씨라 직함 신호로만 찾는다)
    ("문의: 진가명 팀장님", "문의: [이름] 팀장님"), ("담당: 진가명 과장님 (02-000-0000)", "담당: [이름] 과장님 ([전화])"),
    ("문의: 진가명 박사님", "문의: [이름] 박사님"), ("담당: 진가명 조교님", "담당: [이름] 조교님"),
    ("문의: 진가명 주무관님 02-000-0000", "문의: [이름] 주무관님 [전화]"), ("담당자: 진가명 실장님", "담당자: [이름] 실장님"),
    ("진가명 팀장님 02-000-0000", "[이름] 팀장님 [전화]"),
    ("서류는 진가명 팀장님께 제출 (02-000-0000)", "서류는 [이름] 팀장님께 제출 ([전화])"),
    ("문의는 편가명 과장님께", "문의는 [이름] 과장님께"), ("문의: 편가명 선생님께서는 부재", "문의: [이름] 선생님께서는 부재"),
    # (다) 보충 2: 문장 끝 부호 없는 짧은 줄은 줄 전체가 연락처 가까이다. 낱말을 셀 때 부서·업무·직함 낱말은 건너뛴다.
    ("김가명 교학팀 장학 업무 02-000-0000", "[이름] 교학팀 장학 업무 [전화]"),
    ("이가명 경영정보학부 학사 행정 02-000-0000", "[이름] 경영정보학부 학사 행정 [전화]"),
    ("김가명 학생지원팀 장학금 user@example.com", "[이름] 학생지원팀 장학금 [이메일]"),
    ("김가명(학생지원팀 장학 담당, 내선 1234)", "[이름](학생지원팀 장학 담당, [전화])"),
    ("김가명 (교학팀) / 장학 담당 / 내선 1234", "[이름] (교학팀) / 장학 담당 / [전화]"),
    ("user@example.com 으로 제출 (담당 조교 김가명)", "[이메일] 으로 제출 (담당 조교 [이름])"),
    ("담당 직원 김가명 이가명 박가명 (02-000-0000)", "담당 직원 [이름] [이름] [이름] ([전화])"),
    ("김가명 진가명 이가명 02-000-0000", "[이름] 진가명 [이름] [전화]"),  # 진: 흔한 성씨 밖
    ("문의: 교학팀 이하은, 02-000-0000", "문의: 교학팀 [이름], [전화]"), ("문의: 이하은 / 02-000-0000", "문의: [이름] / [전화]"),
    ("문의: 김" + chr(0x300) + "가명 (02-000-0000)", "문의: [이름] ([전화])"),  # 결합 문자는 가리기용 사본에서 지운다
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


WEAK_LINES = [  # (본문 줄, 가린 뒤). 이름 목록은 비어 있다.
    ("대표 02-000-0000", "대표 [전화]"), ("국민대 (02-000-0000)", "국민대 ([전화])"),
    ("생활관 02-000-0000", "생활관 [전화]"), ("상담실 02-000-0000", "상담실 [전화]"),
    ("보건실 ☎ 02-000-0000", "보건실 ☎ [전화]"), ("교내 02-000-0000, 교외 02-000-0001", "교내 [전화], 교외 [전화]"),
    ("행정지원 user@example.com", "행정지원 [이메일]"), ("성명 담당 과목 연락처", "성명 담당 과목 연락처"),
    ("자세한 사항은 교학팀으로 문의\n붙임", "자세한 사항은 교학팀으로 문의\n붙임"),
    ("담당자 미정", "담당자 미정"), ("연락처 기재", "연락처 기재"),
    ("문의: 이메일로", "문의: 이메일로"), ("문의: 방문접수", "문의: 방문접수"),  # 이름 아닌 낱말+조사, 이름 아닌 낱말 둘
    # (다) 보충: 넓게 가리기는 연락처 앞뒤 두 낱말까지(문장 끝은 넘지 않는다)와 키워드+쌍점 칸 안에서만
    ("이번 학기 정보보안 강좌는 조기 마감될 수 있으니 서둘러 신청 바랍니다. 자세한 사항은 교학팀(02-000-0000)으로 문의",
     "이번 학기 정보보안 강좌는 조기 마감될 수 있으니 서둘러 신청 바랍니다. 자세한 사항은 교학팀([전화])으로 문의"),
    ("02707 서울특별시 성북구 정릉로 77 국민대학교 TEL. 02-000-0000", "02707 서울특별시 성북구 정릉로 77 국민대학교 TEL. [전화]"),
    ("전화로 문의 02-000-0000", "전화로 문의 [전화]"),  # 이름 아닌 낱말+조사는 넓게 잡지 않는다
]


@pytest.mark.parametrize("line, expected", WEAK_LINES)
def test_words_before_numbers_need_a_name_shape(line, expected):
    # 연락처 줄에서도 흔한 성씨로 시작하는 낱말만 이름으로 본다(10/18 사용자 정함 (나)·(다)). 이름 아닌 낱말은 그대로 둔다.
    assert mask_text(line, set()) == expected


@pytest.mark.parametrize("line", [
    "담당: 김가명", "문의: 김가명 (02-000-0000)",  # 키워드+쌍점
    "김가명 선생님 02-000-0000", "제출: 김가명에게 user@example.com",  # 직함·에게
    "작성자 김가명 2026-10-02",  # 작성자 바로 뒤 낱말
    "김가명, 이가명 선생님 (02-000-0000)", "김가명과 이가명 선생님 (02-000-0000)",  # 강한 이름과 이어진 이름
])
def test_strong_evidence_masks_the_name_in_every_field(line):
    masked = mask_post(post_of(title="김가명 특강", body=line, files=["김가명 추천서.hwp"]), set())

    assert masked["title"] == "[이름] 특강" and masked["files"][0]["name"] == "[이름] 추천서.hwp"


def test_title_with_honorific_spreads_to_every_field():
    # '직함+님'(팀장님)도 직함이다. 강한 근거로 제목·첨부명·링크의 같은 이름도 가린다.
    post = post_of(title="김가명 팀장 특강 안내", body="담당: 김가명 팀장님 (02-000-0000)", files=["김가명 팀장 특강 안내.hwp"])
    post["links"] = ["https://x.example/김가명/apply"]

    masked = mask_post(post, set())

    assert masked["title"] == "[이름] 팀장 특강 안내" and masked["files"][0]["name"] == "[이름] 팀장 특강 안내.hwp"
    assert masked["links"] == [None]


@pytest.mark.parametrize("title, body", [
    ("선거관리 위원회 공고", "문의: 선거관리 위원회 (02-000-0000)"), ("경영대 학장 표창 안내", "문의: 경영대 학장실 (02-000-0000)"),
    ("창업 센터장 간담회", "문의: 창업 센터장실 02-000-0000"),
    # 6차: 직함으로 시작하는 낱말(박사후, 강사진, 조교수)은 이름이 아니고 직함 신호로 퍼지지 않는다
    ("박사후 연구원 모집", "박사후 연구원 모집 문의: 02-000-0000"), ("강사진 소개", "강사진 소개, 02-000-0000"),
    ("조교수 채용 공고", "조교수 채용 공고 문의: 교학팀 02-000-0000"),
])
def test_title_words_followed_by_more_letters_are_not_titles(title, body):
    # 직함 뒤에 조사 말고 한글이 이어지면(위원회, 학장실, 센터장실) 직함이 아니다. 앞 낱말을 강한 근거로 퍼뜨리지 않는다.
    post = post_of(title=title, body=body, files=[f"{title}.hwp"])
    post["links"] = [f"https://x.example/{title.split()[0]}/apply"]

    masked = mask_post(post, set())

    assert masked["title"] == title and masked["files"][0]["name"] == f"{title}.hwp" and masked["links"] == post["links"]
    assert "[이름]" not in masked["body"]


def test_weak_evidence_masks_only_its_spot():
    # 약한 근거(키워드 없는 전화 줄, 쌍점 없는 줄 끝, 키워드 다음 줄)로 찾은 이름은 그 글 전체에 쓰지 않는다.
    title = "2026 생활관 입사 안내 (국민대 대표 행사)"
    # 연락처 줄에서 넓게 잡은 이름(10/18 사용자 정함 (다))도 약한 근거다.
    body = "\n".join([line for line, _ in WEAK_LINES] + ["문의: 학생지원팀(이가명)", "담당자 미래", "이가명 02-000-0000"])
    post = post_of(title=title, body=body, files=["생활관 입사 신청서.hwp"], images=["https://x.example/생활관.png"])
    post["title"] = "미래 인재 이가명 " + title

    masked = mask_post(post, set())

    assert masked["title"] == "미래 인재 이가명 " + title
    assert masked["body"].endswith("담당자 [이름]\n[이름] [전화]")  # 찾은 자리는 가린다
    assert [f["name"] for f in masked["files"]] == ["생활관 입사 신청서.hwp"]
    assert masked["images"] == ["https://x.example/생활관.png"]


def test_too_many_found_names_mask_only_their_spots(tmp_path):
    # 한 글에서 찾은 이름이 200개를 넘으면 그 글 전체에 쓰지 않는다(정규식이 커져 느려진다). 실행 기록에는 수만 남긴다.
    many = [f"김{chr(0xAC00 + i)}명" for i in range(300)]  # 김가명, 김각명, …(끝 글자가 부서 끝 '과'가 되지 않게)
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(title=f"{many[0]} 특강",
                                                                     body=f"<p>문의: {', '.join(many)}</p>"))
    _, posts = process([BOARDS["www-notice-11"]], tmp_path, START)

    stats = write_processed(tmp_path, posts)

    post = written(tmp_path, "www-notice-11", "1001")
    assert post["body"] == "문의: " + ", ".join(["[이름]"] * 300) and post["title"] == f"{many[0]} 특강"
    assert stats == {"names_added": 1, "posts_with_many_names": 1}


@pytest.mark.parametrize("text, expected", [  # fixtures 페이지 글에서 이름으로 잘못 찾던 낱말
    ("※ 작성한 한글파일은 Email(user@example.com)로 별도 전송바람.", "※ 작성한 한글파일은 Email([이메일])로 별도 전송바람."),
    ("신청서(첨부 엑셀파일)을 작성하여 user@example.com 로 제출", "신청서(첨부 엑셀파일)을 작성하여 [이메일] 로 제출"),
    ("담당자 내선번호 02-000-0000", "담당자 내선번호 [전화]"),
    ("번호 제목 글쓴이\n작성일 조회", "번호 제목 글쓴이\n작성일 조회"),
    ("글쓴이\n날짜", "글쓴이\n날짜"),
])
def test_words_next_to_contacts_in_fixture_pages_stay(text, expected):
    assert mask_text(text, set()) == expected


@pytest.mark.parametrize("line", [
    "담당 김 " * 20000, "담당: 가나, " * 20000, "문의\n" * 20000, "가나 02-000-0000 " * 10000,
    "담당: 가" + "님" * 20000, "가나다 02-000-0000\n" * 40000,
    "문의: " + ", ".join(f"김{chr(0xAC00 + i // 100)}{chr(0xAC00 + i % 100)}" for i in range(5000)),
    "0000(가나) 가 " * 20000,  # 이어지지 않은 라벨 내선이 수만 개인 줄
    "신청 기간은 10월 5일까지이며 문의: 교학팀 김가명 (02-000-0000) 장소: 본관 101호\n" * 20000,  # 112만 글자 본문
    "a" + (chr(0x300) + chr(0x316)) * 100000, chr(0x1100) + (chr(0x1161) + chr(0x11A8)) * 8000,  # 긴 결합 글자 묶음
    "김가명 " * 50000 + "02-000-0000", "문의: " + "김가명 / " * 50000,  # 넓게 가리기 범위
    "가 " + "user@example.com " * 10000, "user@example.com " * 10000 + "가", "가 " + "a(at)b.cc " * 10000 + "나",
    "담당 " * 20000 + "02-000-0000 " * 2000,  # 연락처가 많은 줄, 건너뛰는 낱말이 많은 줄
], ids=["keywords", "linked", "keyword-lines", "phones", "long-run", "phone-lines", "many-names", "extensions",
        "long-body", "combining", "jamo", "phone-line-wide", "colon-wide", "mails-after-word", "mails-before-word",
        "at-mails", "skipped-words"])
def test_huge_contact_lines_take_linear_time(line):
    # 가공은 실행마다 모든 원본을 다시 읽는다. 키워드가 수만 개인 줄 하나가 실행을 멈추면 안 된다.
    began = time.perf_counter()
    mask_text(line, set())
    assert time.perf_counter() - began < 4  # 이 PC에서 1초 안팎이다. 느린 CI에서도 넘지 않게 여유를 둔다.


@pytest.mark.parametrize("key, html", [
    ("biz-notice", '<div class="view-header">' + '<div class="view-info"><span>x</span>' * 6000),
    ("biz-notice", '<ul class="view-info">' + "<li><strong>작성자</strong><span>x</span><ul>" * 6000),
    ("biz-notice", "<table class='article-info-type'>" + "<th>작성자<td>x" * 3000),
    ("biz-notice", "<table class='article-info-type'>" + "<th>x" * 6000),  # 칸 이름을 찾을 때 자손 글자까지 읽지 않는다
    ("software-notice", "<span>x" * 6000), ("software-notice", "<li class='b-writer-box'><span>x" * 3000),
    ("software-notice", cms_page(writer="가" + " (a)" * 8000 + " x")),
    ("software-notice", cms_page(writer="가" + " 교수" * 8000 + " x")),
    # 머리 칸이 본문을 삼킨 쪽(닫지 않은 span): 칸 글이 길면 이름을 찾지 않는다(본문 낱말이 이름 목록에 들어가지 않게)
    ("software-notice", ("<li class='b-writer-box'>" + "<span>" * 5) * 5 + "공지 본문 내용입니다 ① ㈜ " * 60000),
    ("www-notice-11", ('<div class="view_top"><div class="board_etc">' + "<span>담당자 " * 5) * 5
     + "공지 본문 내용입니다 ① ㈜ " * 60000),
    ("biz-notice", '<table class="article-info-type"><tr><th>작성자<td>x' * 6000),
    ("www-notice-11", '<div class="view_top"><div class="board_etc"><span>담당자 x' * 6000),
], ids=["nested-view-info", "nested-li", "th-td", "nested-th", "unclosed-span", "nested-writer-box", "cell-parens",
        "cell-titles", "cms-cell-swallows-body", "sy-cell-swallows-body", "unclosed-table", "nested-view-top"])
def test_header_cells_of_huge_pages_take_linear_time(tmp_path, key, html):
    # 이름 목록은 실행마다 모든 원본의 머리 칸에서 모은다. 학교 HTML 한 쪽이 실행을 멈추면 안 된다.
    raw(tmp_path, key, "1001", BOARDS[key]["list_url"] + "1001", html)
    began = time.perf_counter()
    stats = write_processed(tmp_path, [])
    assert time.perf_counter() - began < 4 and stats["names_added"] == 0


def test_a_long_name_list_takes_linear_time():
    names = {f"김{chr(0xAC00 + i)}{chr(0xB000 + i)}" for i in range(3000)}
    post = post_of(body="본문 안내 문장입니다 신청 기간과 장소를 확인하세요. " * 400 + "\n담당: 이가명 (02-000-0000)")
    post["links"] = [f"https://x.example/{i}" for i in range(50)]
    began = time.perf_counter()
    mask_post(post, names)
    assert time.perf_counter() - began < 4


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
        "ocr": [],
    }

    masked = mask_post(post, {"김가명"})

    assert masked["title"] == "[이름] 교수 특강 ([전화])"
    assert masked["dept"] == "교학팀 [이름]" and masked["label"] == "[이름]"
    assert masked["body"] == "강연: [이름]\n문의: [이메일]"
    # 첨부는 이름을 가려 남긴다. 주소에 개인정보가 있으면 주소만 뺀다(첨부가 있다는 사실은 정보 위치에 쓴다).
    assert masked["files"] == [
        {"name": "신청서_[이름].hwp", "url": "https://x.example/a.hwp"}, {"name": "안내.pdf", "url": None},
    ]
    # 이미지·링크도 자리를 남긴다. 통째로 빼면 정보 위치(P3)가 "이미지만"·"링크만"을 잘못 정한다.
    assert masked["images"] == ["https://x.example/a.png", None] and masked["links"] == ["https://forms.gle/abc", None]
    assert post["title"] == "김가명 교수 특강 (02-000-0000)"  # 읽기 결과는 고치지 않는다
    mirror = {"key": "software-notice", "folder": "1002", "no": "1002", "mirror_of": "12453"}
    assert mask_post(mirror, {"김가명"}) == mirror


def post_of(title="제목", body="본문", files=(), images=()):
    return {"key": "software-notice", "folder": "1001", "no": "1001", "posted": date(2026, 10, 2), "dept": None,
            "label": None, "title": title, "body": body, "url": CMS.format(1001),
            "files": [{"name": n, "url": "https://x.example/a.hwp"} for n in files], "images": list(images), "links": [],
            "ocr": []}


def test_poster_texts_are_masked_like_the_other_fields():
    # 포스터 글자 읽기(P8)는 한 글의 새 포스터 글자(가리기 전)를 이미 읽어 가린 글자(.txt)와 그 글의 다른 칸과 함께
    # mask_post 한 번으로 가린다. 이름 목록과 그 글에서 찾은 이름으로 가리고, 새 포스터에서 강한 근거로 찾은 이름(담당:
    # 이가명 교수)은 앞 실행에서 읽은 글자와 제목에서도 가린다. 이미 가린 자리는 그대로다.
    post = {**post_of(title="이가명 특강 안내", body="담당: 김가명 (02-000-0000)"),
            "ocr": ["강연 이가명\n문의: [이름] 조교 [전화]", "문의 user@example.com 김가명",
                    "담당: 이가명 교수\n홍길동 조교 02-000-0000"]}

    masked = mask_post(post, {"홍길동"})

    assert masked["ocr"] == [
        "강연 [이름]\n문의: [이름] 조교 [전화]", "문의 [이메일] [이름]", "담당: [이름] 교수\n[이름] 조교 [전화]",
    ]
    assert masked["title"] == "[이름] 특강 안내" and post["ocr"][1] == "문의 user@example.com 김가명"


def test_poster_names_kept_for_a_post_mask_only_that_post():
    # 앞 실행의 포스터에서 강한 근거로 찾은 이름(ocr_names, raw meta.json에 글별로 둔다)은 그 글에만 더해 가린다.
    # 가린 결과(processed/)에는 이름 칸을 남기지 않는다(10/18 사용자 정함).
    post = {**post_of(title="김가명 특강 안내", body="연사 김가명"), "ocr_names": ["김가명"]}

    masked = mask_post(post, set())

    assert (masked["title"], masked["body"]) == ("[이름] 특강 안내", "연사 [이름]") and "ocr_names" not in masked
    assert mask_post(post_of(title="김가명 특강 안내"), set())["title"] == "김가명 특강 안내"  # 다른 글에는 쓰지 않는다


def test_names_found_on_contact_lines_are_masked_in_every_field():
    # 이름 목록이 비어 있어도 "담당·문의" 줄에서 찾은 이름은 그 글의 제목·본문·첨부명·주소에서 모두 가린다.
    post = post_of(title="김가명 교수 특강 안내", body="담당: 김가명 (02-000-0000)\n서류는 김가명 선생님께 제출",
                   files=["신청서_김가명.hwp"], images=["https://x.example/%EA%B9%80%EA%B0%80%EB%AA%85.png"])

    masked = mask_post(post, set())

    assert masked["title"] == "[이름] 교수 특강 안내"
    assert masked["body"] == "담당: [이름] ([전화])\n서류는 [이름] 선생님께 제출"
    assert [f["name"] for f in masked["files"]] == ["신청서_[이름].hwp"] and masked["images"] == [None]


def test_attachment_addresses_with_names_in_file_names_keep_only_the_masked_name():
    # board-v2 첨부 주소는 경로에 %xx로 바꾼 파일명이 있다(wfile). 파일명 속 실명·메일·전화도 링크처럼 검사한다.
    wfile = "https://wfile.kookmin.ac.kr/files-v2/{}?id=6d856be0212345678abcdef012345678"
    post = post_of()
    post["files"] = [
        {"name": "홍길동_추천서.hwp", "url": wfile.format("%ED%99%8D%EA%B8%B8%EB%8F%99_%EC%B6%94%EC%B2%9C%EC%84%9C.hwp")},
        {"name": "제출처.pdf", "url": wfile.format("user@example.com_02-000-0000.pdf")},
        {"name": "안내.pdf", "url": wfile.format("%EC%95%88%EB%82%B4.pdf")},
    ]

    masked = mask_post(post, {"홍길동"})

    assert masked["files"] == [
        {"name": "[이름]_추천서.hwp", "url": None}, {"name": "제출처.pdf", "url": None},
        {"name": "안내.pdf", "url": wfile.format("%EC%95%88%EB%82%B4.pdf")},
    ]


@pytest.mark.parametrize("title", ["담당자 변경 안내", "장학 문의 안내", "문의 신청 마감", "담당자 교육 일정"])
def test_titles_keep_words_after_keywords_without_a_colon(title):
    # 쌍점 없이 키워드 뒤 줄 끝 낱말을 이름으로 보는 것은 본문(표 줄)에서만 한다.
    assert mask_post(post_of(title=title), set())["title"] == title


@pytest.mark.parametrize("text, expected", [
    ("이수증 발급 안내", "이수증 발급 안내"),
    ("모집 정원을 넘으면 추첨", "모집 정원을 넘으면 추첨"),
    ("이수 선생님께 제출", "[이름] 선생님께 제출"),
    ("정원님 확인", "[이름]님 확인"),
    # 10/18 사용자 정함 (가): 뒤에 직함·사람에게 붙는 조사(에게·께·께서)가 올 때만. 일반 조사(은·는·이·의) 뒤는 그대로.
    ("모집 정원 30명, 정원은 20명, 이수 학점 3학점", "모집 정원 30명, 정원은 20명, 이수 학점 3학점"),
    ("정원 선생님께 제출", "[이름] 선생님께 제출"),
    ("이수에게 전달", "[이름]에게 전달"),
    ("학점이수 선생님", "학점이수 선생님"),  # 앞에 한글이 붙으면 낱말의 일부다
    ("이수(02-000-0000)", "[이름]([전화])"),  # 목록 규칙이 아니라 전화 줄 규칙(성씨 이)으로 가린다
    ("이수 팀장님께 제출", "[이름] 팀장님께 제출"), ("정원 팀장님께 제출", "[이름] 팀장님께 제출"),  # 6차: 직함+님+조사
    ("이수 과장님 확인", "[이름] 과장님 확인"),
])
def test_two_letter_names_mask_only_before_particles_or_titles(text, expected):
    assert mask_text(text, {"이수", "정원"}) == expected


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
    "https://x.example/a%25252525252541",  # 5번 풀어도 아직 바뀐다
    "https://x.example/a?tel=01012345678", "https://x.example/a?tel=0200000000",  # 조건 칸 값의 구분 글자 없는 번호
    "https://x.example/a?phone_no=0200000000",  # 칸 이름에 phone이 든 값
])
def test_addresses_with_personal_data_are_refused(url):
    assert not url_ok(url, {"홍길동"})


@pytest.mark.parametrize("url", [
    "https://forms.gle/abc", "https://www.youtube.com/@kmu?a=%40b",
    "https://software.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/wsJyUiGNsZiYLVytbHbVqwlBBu.jpg",
    "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=123456",
    "https://wfile.kookmin.ac.kr/files-v2/a.png?type=image&id=6d856be0212345678abcdef0123456789",
    "https://x.example/2026-10-02/notice?page=2",
    # 4차 리뷰: 레티나 이미지 이름, 구분 글자 없는 숫자 id는 메일·전화가 아니다
    "https://x.example/img/logo@2x.png", "https://x.example/view?fileNo=0212345678", "https://x.example/0101234567.jpg",
    "https://x.example/view?articleNo=9101234", "https://x.example/img/icon@1.5x.png",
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


def test_writer_cells_that_are_not_one_name_are_not_collected(tmp_path):
    # cms 작성자 칸에는 부서명·기관명이 섞여 있다. 칸 글 전체가 이름 같은 한 낱말일 때만 받는다.
    (tmp_path / "state").mkdir()
    (tmp_path / "state/names.txt").write_text("학생\n", encoding="utf-8")  # 예전에 들어간 이름 아닌 낱말도 쓰지 않는다
    for no, writer in enumerate(["대학원", "학생", "교학팀", "관리자", "학생회", "소프트웨어학부 행정실", "홍길동 교수"], 1001):
        raw(tmp_path, "software-notice", str(no), CMS.format(no), cms_page(writer=writer))
    raw(tmp_path, "software-notice", "1010", CMS.format(1010), cms_page(body="<p>대학원 입학 설명회 (재학생 대상)</p>"))

    mask_all(tmp_path, "software-notice")

    assert written(tmp_path, "software-notice", "1010")["body"] == "대학원 입학 설명회 (재학생 대상)"
    names = (tmp_path / "state/names.txt").read_text(encoding="utf-8").split()
    assert sorted(names) == ["학생", "홍길동"]  # 홍길동은 1010 글의 작성자 칸(한 낱말)


def test_writer_cells_with_a_title_or_department_give_the_name(tmp_path):
    # 작성자 칸이 "김가명 교수", "이가명(학생지원팀)"이면 끝의 직함·괄호를 뗀 이름을 받는다. 본교 담당자 칸도 부서 낱말은 뺀다.
    raw(tmp_path, "software-notice", "1001", CMS.format(1001), cms_page(writer="김가명 교수"))
    raw(tmp_path, "software-notice", "1002", CMS.format(1002), cms_page(writer="이가명(학생지원팀)"))
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(manager="교학팀"))

    mask_all(tmp_path, "software-notice")

    assert sorted((tmp_path / "state/names.txt").read_text(encoding="utf-8").split()) == ["김가명", "이가명"]


@pytest.mark.parametrize("key, fixture, names", [
    ("biz-notice", "detail-A-biz-5725.html", ["홍길동"]),  # A형 ul.view-info의 작성자
    ("teaching-notice", "detail-B-teaching-334.html", ["홍길동"]),  # B형 작성자 행
    ("dormitory-notice", "detail-C-dormitory-690.html", ["홍길동"]),  # C형 .view-info 첫 칸
    ("art-notice", "detail-D-art-55.html", ["홍길동"]),  # D형 작성자 옆 칸
    ("auto-notice", "detail-E-auto-3053.html", []),  # E형 작성자 칸은 부서명(교학팀)이다
])
def test_boardv2_writer_cells_are_collected(tmp_path, key, fixture, names):
    site = BOARDS[key]["list_url"]
    raw(tmp_path, key, "55", f"{site}55", (FIXTURES / "board-v2" / fixture).read_text(encoding="utf-8"))
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(manager="김가명", body="<p>발표: 홍길동</p>"))

    mask_all(tmp_path, "www-notice-11")

    assert sorted((tmp_path / "state/names.txt").read_text(encoding="utf-8").split()) == sorted(["김가명", *names])
    assert written(tmp_path, "www-notice-11", "1001")["body"] == ("발표: [이름]" if names else "발표: 홍길동")


def test_writer_cells_need_a_common_surname_and_long_names_need_edges(tmp_path):
    # 칸 이름 없는 작성자 칸의 부서명(창업지원, 국제교류)이 이름 목록에 들어가면 모든 글에서 지나치게 가린다.
    raw(tmp_path, "software-notice", "1001", CMS.format(1001), cms_page(writer="창업지원"))
    raw(tmp_path, "software-notice", "1002", CMS.format(1002), cms_page(writer="국제교류"))
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(
        manager="김가명주무관", title="창업지원단 국제교류 프로그램 안내", body="<p>창업지원단과 국제교류팀 행사, 김가명 발표</p>"))

    mask_all(tmp_path, "www-notice-11")

    assert sorted((tmp_path / "state/names.txt").read_text(encoding="utf-8").split()) == ["김가명"]  # 직함을 떼고 받는다
    post = written(tmp_path, "www-notice-11", "1001")
    assert post["title"] == "창업지원단 국제교류 프로그램 안내" and post["body"] == "창업지원단과 국제교류팀 행사, [이름] 발표"
    # 네 글자 이상 이름도 앞에 한글이 붙지 않고 뒤에는 조사·직함만 올 때 맞는다
    assert mask_text("창업지원단 안내, 남궁가명님 특강", {"창업지원", "남궁가명"}) == "창업지원단 안내, [이름]님 특강"


def test_manager_cells_with_several_names_are_collected(tmp_path):
    # 칸 이름이 있는 본교 담당자 칸은 사람 이름만 들어가므로 길이 제한을 넉넉히(80자) 둔다.
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(
        manager="편가명 주무관, 편나명 주무관 (교학팀 장학담당 행정실)", body="<p>발표: 편가명, 편나명</p>"))

    mask_all(tmp_path, "www-notice-11")

    assert written(tmp_path, "www-notice-11", "1001")["body"] == "발표: [이름], [이름]"


def test_manager_cells_keep_names_ending_like_departments(tmp_path):
    # 본교 담당자 칸에는 사람 이름만 들어간다. 부서 끝 글자(실 등)로 거르지 않는다.
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(manager="김은실", body="<p>발표: 김은실</p>"))

    mask_all(tmp_path, "www-notice-11")

    assert written(tmp_path, "www-notice-11", "1001")["body"] == "발표: [이름]"


def test_every_engine_with_a_detail_reader_has_writer_cells():
    # board-v2 상세 읽기가 들어오면 이 시험이 깨져 작성자 칸을 더하게 한다.
    assert {n for n, m in ENGINES.items() if hasattr(m, "parse_detail")} <= set(WRITERS)


def test_names_are_collected_from_every_board_in_raw(tmp_path):
    # 이번 실행의 --boards 밖 게시판(cms) 작성자 칸의 이름도 본교 글을 가린다.
    raw(tmp_path, "software-notice", "1001", CMS.format(1001), cms_page(writer="김가명"))
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(body="<p>발표: 김가명</p>"))

    mask_all(tmp_path, "www-notice-11")

    assert written(tmp_path, "www-notice-11", "1001")["body"] == "발표: [이름]"


def test_test_data_names_are_collected_from_test_raw_heads(tmp_path):
    # 시험 데이터를 가공할 때는 test-raw/ 머리 칸의 이름도 이름 목록에 더한다(작업 목록 P2·P7).
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page(manager="김가명"), root="test-raw")
    raw(tmp_path, "www-notice-11", "1002", SY.format(1002), sy_page(body="<p>발표: 김가명</p>"), root="test-raw")

    _, posts = process([BOARDS["www-notice-11"]], tmp_path, None, test_data=True)
    write_processed(tmp_path, posts, test_data=True)

    saved = json.loads((tmp_path / "test-processed/www-notice-11/1002.json").read_text(encoding="utf-8"))
    assert saved["body"] == "발표: [이름]" and "김가명" in (tmp_path / "state/names.txt").read_text(encoding="utf-8")


def test_processed_files_are_swapped_in_from_a_temporary_file(tmp_path, monkeypatch):
    # 쓰다 끊겨도 반쯤 쓴 가공 결과가 남지 않게 임시 파일에 쓴 뒤 바꿔 끼운다.
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page())
    swapped, replace = [], Path.replace
    monkeypatch.setattr(Path, "replace", lambda self, target: swapped.append(Path(target).name) or replace(self, target))

    mask_all(tmp_path, "www-notice-11")

    assert "1001.json" in swapped and list((tmp_path / "processed").rglob("*.tmp")) == []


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
        write_processed(data, posts)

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
    assert json.loads(log)["names_added"] == 1  # 머리 칸의 홍길동. 이름은 쓰지 않고 수만 남긴다.


def test_run_process_stops_when_the_name_list_is_not_utf8(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path))
    (tmp_path / "state").mkdir()
    (tmp_path / "state/start-date.txt").write_text("2026-08-17\n", encoding="utf-8")
    (tmp_path / "state/names.txt").write_text("김가명\n", encoding="cp949")  # 메모장의 ANSI 저장
    raw(tmp_path, "www-notice-11", "1001", SY.format(1001), sy_page())

    code = run.main(["--step", "process", "--boards", "www-notice-11"],
                    now=lambda: datetime(2026, 10, 17, 22, 0, tzinfo=KST))

    log = json.loads(next((tmp_path / "logs").glob("*.json")).read_text(encoding="utf-8"))
    assert code == 1 and log["status"] == "stopped" and "UTF-8로 다시 저장" in log["reason"]
    assert not (tmp_path / "processed").exists()


@pytest.mark.parametrize(
    "text, expected",
    [
        ("회의 +44 20 0000 0000 / 02-000-0000", "회의 [전화] / [전화]"),
        ("행사 +1 212 000 0000 참가, 담당 user@example.com", "행사 [전화] 참가, 담당 [이메일]"),
    ],
)
def test_spaced_intl_on_a_phone_or_mail_line(text, expected):
    # 빈칸 국제 번호는 같은 줄에 전화·메일이 있어도 연락처 줄로 본다(10/18 사용자 정함). 가린 뒤에는 자리 표시만 남는다.
    assert mask_text(text, set()) == expected
