# 게시판 목록 boards.yaml(collect 명세 3절) 시험.
from collections import Counter

import pytest

from konnect.crawler.boards import load_boards, rule_category

# 학생 대상이 아닌 게시판 10개(DEC-058). boards.yaml에 없어야 한다.
SKIPPED = {
    "https://www.kookmin.ac.kr/user/kmuNews/notice/10/index.do",  # 본교 교내채용
    "https://www.kookmin.ac.kr/user/kmuNews/notice/17/index.do",  # 본교 교원채용
    "https://www.kookmin.ac.kr/user/kmuNews/notice/3/index.do",  # 본교 대학원입학
    "https://iat.kookmin.ac.kr/admission/community/notice/",  # 외국인입학 공지
    "https://research.kookmin.ac.kr/information/notice/",  # 산학협력단 공지
    "https://research.kookmin.ac.kr/information/application/",  # 산학협력단 신규사업
    "https://gds.kookmin.ac.kr/information/notice/",  # 일반대학원 공지
    "https://gds.kookmin.ac.kr/information/epartmentnotice/",  # 일반대학원 학과게시판
    "https://mba.kookmin.ac.kr/mba/main/notice.do",  # 경영대학원
    "https://swgs.kookmin.ac.kr/swgs/notice/notice.do",  # 소프트웨어융합대학원
}


def test_48_boards_by_engine():
    # 게시판을 더하거나 빼면 결정 기록을 쓰고(DEC-060) 이 숫자도 같이 고친다.
    boards = load_boards()
    assert len(boards) == 48
    assert Counter(b["engine"] for b in boards) == {"syworks": 10, "boardv2": 24, "kmucms": 12, "lincrise": 2}


def test_keys_unique_and_skipped_boards_absent():
    boards = load_boards()
    assert len({b["key"] for b in boards}) == 48
    assert not SKIPPED & {b["list_url"] for b in boards}


GOOD = (
    "{key: a-1, name: 가, site: a.kookmin.ac.kr, engine: boardv2, template: A,"
    " list_url: 'https://a.kookmin.ac.kr/', enabled: true, files: true, category_codes: {}}"
)


@pytest.mark.parametrize(
    "line, reason",
    [
        (GOOD.replace("template: A, ", ""), "빠진 칸 \\['template'\\]"),
        (GOOD.replace("enabled: true", "enabled: true, enable: false"), "모르는 칸 \\['enable'\\]"),  # 오타
        (GOOD.replace("boardv2", "wordpress"), "모르는 엔진"),
        (GOOD.replace("template: A", "template: b"), "템플릿"),  # 그 엔진에 없는 템플릿
        (GOOD.replace("template: A", "template: off"), "빈 칸"),  # YAML이 false로 읽음
        (GOOD.replace("name: 가", "name: ' 가'"), "앞뒤 공백"),
        (GOOD.replace("enabled: true", "enabled: 끔"), "true나 false"),
        (GOOD.replace("key: a-1", "key: A 1"), "key는"),  # 폴더 이름으로 못 씀
        (GOOD.replace("key: a-1", "key: '-'"), "key는"),
        (GOOD.replace("https://a.kookmin", "http://a.kookmin"), "https"),
        (GOOD.replace("site: a.kookmin", "site: b.kookmin"), "https"),  # site와 주소 호스트가 다름
        (GOOD.replace("a.kookmin.ac.kr", "a.example"), "https"),  # 학교 밖 호스트
        (GOOD + "\n  - " + GOOD.replace("https://a.kookmin.ac.kr/", "https://a.kookmin.ac.kr/2"), "겹친다"),  # key
        (GOOD + "\n  - " + GOOD.replace("key: a-1", "key: a-2"), "겹친다"),  # 주소
        (GOOD.replace("category_codes: {}", "category_codes: {기타: 화면에서 뺌}"), "category_codes"),  # ETL-084
        (GOOD.replace("category_codes: {}", "category_codes: {취업: 취업}"), "category_codes"),  # 카테고리가 아닌 이름
        # 한국어·문화는 유학생에게만 보여(PLAN-111) 규칙으로 주면 대부분의 사용자에게서 숨는다. AI만 준다.
        (GOOD.replace("category_codes: {}", 'category_codes: {"*": 한국어·문화}'), "category_codes"),
        (GOOD.replace("category_codes: {}", "category_codes: 장학"), "category_codes"),  # 표가 아님
        (GOOD.replace("category_codes: {}", "category_codes: {2: 장학}"), "category_codes"),  # YAML이 숫자로 읽음
        # "*"가 있으면 다른 키는 쓰이지 않는다. 고친 줄이 조용히 무시되지 않게 막는다.
        (GOOD.replace("category_codes: {}", 'category_codes: {"*": 장학, 취업: 취업·인턴}'), "게시판 전체"),
        # 같은 키가 두 번이면 YAML은 뒤 값만 남겨 앞 값을 고쳐도 효과가 없다. 고칠 줄을 찾게 줄 번호를 낸다(게시판 줄은 2줄).
        (GOOD.replace("category_codes: {}", "category_codes: {학사: 학사·전공, 학사: 장학}"), "2줄: 같은 키"),
        (GOOD.replace("enabled: true", "enabled: true, enabled: false"), "2줄: 같은 키"),
    ],
)
def test_bad_board_raises(tmp_path, line, reason):
    path = tmp_path / "boards.yaml"
    path.write_text(f"boards:\n  - {line}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        load_boards(path)


def test_good_board_loads(tmp_path):
    path = tmp_path / "boards.yaml"
    path.write_text(f"boards:\n  - {GOOD}\n", encoding="utf-8")
    assert load_boards(path)[0]["key"] == "a-1"


def test_rule_category_by_board_code():
    # 6-5절의 예: 본교 notice/7은 게시판 전체가 장학, 경영대 sc=297은 목록 라벨 '취업'으로 온다.
    boards = {b["key"]: b for b in load_boards()}
    assert rule_category(boards["www-notice-7"], "대출", "가짜 공지") == "장학"
    assert rule_category(boards["biz-notice"], "취업", "[가짜회사] 신입 채용") == "취업·인턴"
    assert rule_category(boards["www-notice-5"], None, "가짜 행정 공지") is None  # 행정은 규칙으로 빼지 않고 AI가 정한다


def test_rule_category_mixed_board_left_to_ai():
    # 본교 학사공지에는 다른 부서 글([국제교류팀] 등)이 섞여 카테고리가 갈리므로 게시판 전체 값을 두지 않는다(10/17 사용자 결정).
    boards = {b["key"]: b for b in load_boards()}
    assert rule_category(boards["www-notice-4"], None, "[국제교류팀] 가짜 교환학생 모집") is None


def test_rule_category_paap_label():
    # 행정학과 목록 라벨(첫 수집에서 확인, categories.md 3절에는 없음)을 10/17 사용자 결정으로 더했다.
    boards = {b["key"]: b for b in load_boards()}
    assert rule_category(boards["paap-notice"], "행사", "가짜 행사 안내") == "교내활동"


def test_rule_category_vague_head_left_to_ai():
    # [공지]·[홍보]·[학부중요공지]는 내용을 알려 주지 않아 장학·취업 글도 섞이므로 표에 두지 않는다(10/17 사용자 결정).
    boards = {b["key"]: b for b in load_boards()}
    assert rule_category(boards["auto-notice"], None, "[공지] 가짜 안내") is None
    assert rule_category(boards["ee-notice"], None, "[학부중요공지] 가짜 안내") is None


BOARD = {"category_codes": {"취업": "취업·인턴", "학사": "학사·전공"}}


@pytest.mark.parametrize(
    "board, label, title, expected",
    [
        ({"category_codes": {"*": "장학"}}, "취업", "[학사] 가짜", "장학"),  # 게시판 전체면 라벨·말머리를 보지 않는다
        (BOARD, "취업", "[학사] 가짜", "취업·인턴"),  # 목록 라벨이 말머리보다 먼저
        (BOARD, None, " [ 학사 ] 가짜", "학사·전공"),  # 라벨이 없으면 말머리
        (BOARD, "기타", "[공지] 가짜", None),  # 표에 없으면 모름(P6의 AI가 정한다)
        (BOARD, None, "가짜 [학사]", None),  # 제목 앞이 아니면 말머리가 아니다
        (BOARD, None, None, None),
    ],
)
def test_rule_category_order(board, label, title, expected):
    assert rule_category(board, label, title) == expected


@pytest.mark.parametrize(
    "board, label, title, expected",
    [
        (BOARD, None, "[학사][취업] 가짜", None),  # 말머리끼리 갈리면 AI가 정한다
        (BOARD, None, "[학사] [학사] 가짜", "학사·전공"),  # 모두 같으면 그 값
        (BOARD, None, "[공지][취업] 가짜", None),  # 첫 말머리가 표에 없으면 AI가 정한다
        (BOARD, None, "[학사][공지] 가짜", "학사·전공"),  # 뒤 말머리는 표에 있는 것만 맞춰 본다
        (BOARD, "학사", "[학사] 가짜", "학사·전공"),
        ({"category_codes": {"*": "장학"}}, "취업", "[학사][취업] 가짜", "장학"),  # 게시판 전체는 늘 그 값
    ],
)
def test_rule_category_left_to_ai_when_signs_disagree(board, label, title, expected):
    # 근거가 서로 다른 카테고리를 가리키면 확실하지 않으므로 규칙으로 정하지 않는다
    # (2026-10-17-category-rule-only-when-certain.md, P4 리뷰).
    assert rule_category(board, label, title) == expected


def test_rule_category_department_head_first_left_to_ai():
    # 첫 말머리가 부서 이름이면 다른 부서 글이 섞인 표시라, 뒤 말머리가 표에 있어도 정하지 않는다(P4 재리뷰).
    boards = {b["key"]: b for b in load_boards()}
    assert rule_category(boards["biz-notice"], None, "[국제교류팀][행사] 가짜") is None


def test_files_switch_is_required(tmp_path):
    # 포스터·첨부 받기를 게시판마다 끄는 칸(3절, 11절). 학교가 멈춰 달라고 하면 이 칸으로 끈다(2026-10-16-no-crawl-notice.md).
    # 빠뜨린 줄을 조용히 받기로 보지 않는다(10/18 사용자 정함).
    path = tmp_path / "boards.yaml"
    path.write_text(f"boards:\n  - {GOOD.replace('files: true, ', '')}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="빠진 칸 \\['files'\\]"):
        load_boards(path)


@pytest.mark.parametrize("value, expected", [("false", False), ("true", True)])
def test_files_switch_loads(tmp_path, value, expected):
    path = tmp_path / "boards.yaml"
    path.write_text(f"boards:\n  - {GOOD.replace('files: true', f'files: {value}')}\n", encoding="utf-8")
    assert load_boards(path)[0]["files"] is expected


@pytest.mark.parametrize("value", ["끔", "'false'", "0"])
def test_files_switch_must_be_bool(tmp_path, value):
    path = tmp_path / "boards.yaml"
    path.write_text(f"boards:\n  - {GOOD.replace('files: true', f'files: {value}')}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="true나 false"):
        load_boards(path)
