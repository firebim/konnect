# AI 추출(collect 명세 6-6, 6-7절, 작업 P6) 시험. llm-x를 부르지 않고 가짜 답 글자만 쓴다.
import json

import pytest

from konnect.crawler.mask import text_ok
from konnect.extract import facts

POST = {
    "title": "[장학] 2026 가명장학금 모집", "posted": "2026-10-20", "dept": "학생지원팀", "label": "장학",
    "body": "신청 기간 10. 28.(화)까지\n문의 [이름] [전화]", "files": [{"name": "신청서.hwp", "url": None}],
    "ocr": ["", "포스터 글 김나명 조교"],
}
FULL = {
    "apply_start": "2026-10-21", "apply_end": "2026-10-28T18:00",
    "summary": "가명장학금 신청 [이름] 안내", "info": "10명 · 100만 원",
    "fields": [["대상", "재학생"], ["문의", "[이름] ([전화])"]],
    "tasks": [{"ord": 3, "date": "2026-10-28", "text": "신청서 제출"}],
    "conds": [{"type": "grade", "text": "2~3학년", "value": {"min": 2, "max": 3}}],
    "nationality": "any", "notice_type": "모집", "program_name": "가명장학금", "not_for_students": False,
    "category": "장학", "names": ["김나명"],
}


def read(reply, ask=True, post=POST):
    text = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
    return facts.read_reply(text, ask, post, "본교 장학")


def test_prompt_file_is_the_version_and_has_no_contact_shape():
    system = facts.system()
    assert facts.PROMPT == "facts-v1" and "JSON" in system
    assert text_ok(system, set())  # 진짜 모양의 예시 번호·메일을 넣지 않는다(보내기 직전 검사에 걸린다).


def test_user_text_has_the_post_and_says_whether_to_pick_a_category():
    text, cut = facts.user_text(POST, "본교 장학", True)
    assert not cut
    for part in ("본교 장학", POST["title"], "2026-10-20", "학생지원팀", "신청서.hwp", POST["body"], "김나명"):
        assert part in text
    assert facts.user_text(POST, "본교 장학", True)[0] != facts.user_text(POST, "본교 장학", False)[0]


def test_long_text_is_cut():
    text, cut = facts.user_text({**POST, "body": "가" * 20000}, "본교 장학", False)
    assert cut and len(text) == facts.LIMIT


def test_full_reply_is_read_and_placeholders_are_dropped():
    result, names = read(FULL)
    assert result["apply_start"] == "2026-10-21" and result["apply_end"] == "2026-10-28T18:00"
    f = result["facts"]
    assert f["summary"] == "가명장학금 신청 안내" and f["info"] == "10명 · 100만 원"
    assert f["fields"] == [["대상", "재학생"]]  # 연락처만 남은 줄은 뺀다
    assert f["tasks"] == [{"ord": 1, "date": "2026-10-28", "text": "신청서 제출"}]
    assert f["conds"] == FULL["conds"] and f["category"] == "장학" and names == {"김나명"}
    assert result["notes"] == []


def test_category_key_only_when_asked():
    result, _ = read(FULL, ask=False)
    assert set(result["facts"]) == set(facts.KEYS)


def test_think_and_code_fence_around_json_are_dropped():
    reply = "<think>{먼저 생각}</think>\n```json\n" + json.dumps(FULL, ensure_ascii=False) + "\n```"
    assert read(reply)[0]["facts"]["summary"] == "가명장학금 신청 안내"


@pytest.mark.parametrize("reply", ["모르겠습니다", "[1, 2]", "{깨진 JSON"])
def test_reply_without_json_object_is_an_error(reply):
    with pytest.raises(ValueError):
        read(reply)


def test_missing_or_wrong_fields_become_unknown_with_notes():
    result, names = read({"apply_end": "10월 28일", "nationality": "외국인", "tasks": "없음", "not_for_students": "아니오",
                          "category": "생활", "names": "김나명"})
    f = result["facts"]
    assert result["apply_end"] is None and result["apply_start"] is None
    assert f == {"summary": None, "info": None, "fields": [], "tasks": [], "conds": [], "nationality": "모름",
                 "notice_type": "모름", "program_name": None, "not_for_students": None, "category": None}
    assert names == set()
    assert "apply_end 모양이 틀림" in result["notes"] and "summary 없음" in result["notes"]
    assert not any("김나명" in n or "외국인" in n for n in result["notes"])  # 메모에는 칸 이름만 쓴다


def test_bad_condition_is_kept_as_unresolved_and_bad_value_is_unknown():
    conds = [
        {"type": "grade", "text": "1학년", "value": {"min": 1, "max": "1"}},
        {"type": "학점", "text": "평점 3.0 이상", "value": 3.0},
        "TOPIK 3급",
        {"type": "none", "text": "누구나", "value": {"x": 1}},
        {"type": "gpa", "text": "평점 3.0", "value": {"min": 3.0, "scope": "last"}},
        {"type": "status", "text": "재학·휴학", "value": "모름"},
    ]
    got = read({**FULL, "conds": conds})[0]["facts"]["conds"]
    assert got == [
        {"type": "grade", "text": "1학년", "value": "모름"},
        {"type": "unresolved", "text": "평점 3.0 이상", "value": None},  # 버리면 판정에서 조건이 빠진다
        {"type": "unresolved", "text": "TOPIK 3급", "value": None},
        {"type": "none", "text": "누구나", "value": None},
        {"type": "gpa", "text": "평점 3.0", "value": {"min": 3.0, "scope": "last"}},
        {"type": "status", "text": "재학·휴학", "value": "모름"},
    ]


@pytest.mark.parametrize(
    "kind, value, ok",
    [
        ("major", {"majors": ["경영정보학부"]}, True), ("major", {"majors": []}, False),
        ("semesters", {"min": 1, "max": None}, True), ("semesters", {"min": 6, "max": 1}, False),
        ("status", {"allowed": ["재학", "졸업예정"]}, True), ("status", {"allowed": ["수료"]}, False),
        ("gpa", {"min": 3.5, "scope": "cumulative"}, True), ("gpa", {"min": 3.5}, False),
        ("credits", {"min": 15}, True), ("income", {"max": 8}, True), ("income", {"max": True}, False),
        ("admission_year", {"min": 2026, "max": 2026}, True), ("admission_year", {"min": None, "max": None}, False),
        ("lang", {"tests": {"TOEIC": 700, "OPIc": "IM2"}}, True), ("lang", {"tests": {"TEPS": 300}}, False),
        ("lang", {"tests": {"IELTS": 65}}, False), ("lang", {"tests": {"TOEIC": "700"}}, False),
        ("lang", {"tests": {"TOEIC Speaking": "Lv.6"}}, True), ("lang", {"tests": {"TOEIC Speaking": 150}}, True),
        ("lang", {"tests": {"OPIc": 5}}, False),
        ("topik", {"min": 3}, True), ("topik", {"min": 9}, False),
    ],
)
def test_condition_value_shapes(kind, value, ok):
    [cond] = read({**FULL, "conds": [{"type": kind, "text": "조건", "value": value}]})[0]["facts"]["conds"]
    assert cond["value"] == (value if ok else "모름")


def test_names_are_filtered_to_words_in_the_post():
    post = {
        **POST, "title": "홍가명 교수 특강", "files": [{"name": "신청서_정가명.hwp", "url": None}],
        "body": POST["body"] + "\n박다명님께 제출, 최라명에게 문의, 가명장학금\n선정: 김다명학생, 담당 오가명입니다\n분류 본문 본교",
    }
    reply = {**FULL, "names": ["김나명", "박다명", "최라명", "홍가명", "정가명", "김다명", "오가명", "이없명", "김 나명", "Kim",
                               "학생", "이메일", "김나명조교님", 3, "가명장", "생지원", "정하기", "나명", "분류", "본문", "본교"]}
    # 글의 칸(제목·부서·라벨·첨부 이름·본문·OCR)에 앞뒤가 끊긴 낱말로 있는 한글 2~4자만(뒤에 직함·조사·'학생'·'입니다'는
    # 된다). 낱말 조각과, 코드가 붙이는 틀 줄·게시판 이름의 낱말은 뺀다(③에서 그 줄이 늘 걸려 글이 숨는다).
    assert read(reply, post=post)[1] == {"김나명", "박다명", "최라명", "홍가명", "정가명", "김다명", "오가명"}


def test_roster_post_is_not_made_into_text():
    with pytest.raises(RuntimeError):  # 부르는 쪽이 먼저 거른다. '답 못 읽음'(ValueError)과 섞이지 않게 다른 오류다.
        facts.user_text({**POST, "title": "2026 장학생 선발 결과 발표"}, "본교 장학", False)  # 명단 글(결정 기록)


@pytest.mark.parametrize("kind", [["grade"], {"a": 1}, 3])
def test_condition_type_that_is_not_text_is_unresolved(kind):
    [cond] = read({**FULL, "conds": [{"type": kind, "text": "1학년", "value": None}]})[0]["facts"]["conds"]
    assert cond == {"type": "unresolved", "text": "1학년", "value": None}


def test_non_finite_numbers_are_empty_and_task_date_must_be_a_calendar_day():
    reply = (
        '{"conds": [{"type": "lang", "text": "x", "value": {"tests": {"TOEIC": Infinity}}}, '
        '{"type": "gpa", "text": "y", "value": {"min": NaN, "scope": "last"}}], '
        '"tasks": [{"text": "제출", "date": "2026-W44-2"}]}'
    )
    f = read(reply)[0]["facts"]
    assert [c["value"] for c in f["conds"]] == ["모름", "모름"]
    assert f["tasks"] == [{"ord": 1, "date": None, "text": "제출"}]
