# 게시판 목록 boards.yaml(collect 명세 3절) 시험.
from collections import Counter

import pytest

from konnect.crawler.boards import load_boards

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
    " list_url: 'https://a.kookmin.ac.kr/', enabled: true}"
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
