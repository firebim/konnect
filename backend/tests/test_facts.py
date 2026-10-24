# AI 추출(collect 명세 6-6, 6-7절, 작업 P6) 시험. llm-x를 부르지 않고 가짜 답 글자와 가짜 응답만 쓴다.
import hashlib
import json
import os
import time
from functools import partial

import httpx
import pytest

from konnect.crawler import run
from konnect.crawler.mask import text_ok
from konnect.extract import facts
from konnect.extract.llm import LLM
from test_process import NOW, SY, raw, sy_page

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
    assert facts.PROMPT == "facts-v8" and "JSON" in system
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


def test_names_are_checked_on_the_copy_that_masking_reads():
    # 보이지 않는 글자(U+200B)는 가리기용 사본에서 지워져 '김솔장학'이 된다. 그 사본에서 낱말이 아니면 가려지지 않으므로
    # 받지 않는다(③ 재리뷰).
    post = {**POST, "body": f"강사 김솔{chr(0x200B)}장학 안내, 남궁가명{chr(0x200B)}드림행사"}
    assert read({**FULL, "names": ["김솔", "남궁가명"]}, post=post)[1] == set()


def test_roster_post_is_not_made_into_text():
    with pytest.raises(RuntimeError):  # 부르는 쪽이 먼저 거른다. '답 못 읽음'(ValueError)과 섞이지 않게 다른 오류다.
        facts.user_text({**POST, "title": "2026 장학생 선발 결과 발표"}, "본교 장학", False)  # 명단 글(결정 기록)


@pytest.mark.parametrize(
    "kind, text, value, widened",
    [
        ("admission_year", "'27년 2월 졸업 예정자", {"min": 2027, "max": 2027}, True),  # 졸업 시기를 입학년도로
        ("admission_year", "2024년 이후 입학한 졸업예정자", {"min": 2024, "max": None}, False),
        ("major", "전공 무관, 휴학생 포함", {"majors": ["전공 무관"]}, True),
        ("major", "경영정보학부 학생", {"majors": ["경영정보학부"]}, False),
        ("status", "기졸업자 및 '27년 2월 졸업예정자", {"allowed": ["졸업예정"]}, True),  # 10/19 사용자 정함
        ("status", "2027년 2월 졸업예정자", {"allowed": ["졸업예정"]}, False),
        ("major", "전공 무관", "모름", False),  # 값이 "모름"이면 모양을 보지 않는다(가공이 멈추지 않게)
        ("lang", "토익스피킹 160점", "모름", False),
        ("lang", "토익스피킹 Lv.6 이상", {"tests": {"TOEIC Speaking": "Lv.6"}}, False),  # 공지가 등급으로 썼다
        ("lang", "토익스피킹 160점 이상", {"tests": {"TOEIC Speaking": "Lv.6"}}, True),  # 점수를 등급으로 바꿔 더 좁아짐
        ("lang", "토익스피킹 160점 이상", {"tests": {"TOEIC Speaking": 160}}, False),
        ("lang", "OPIc IH 이상", {"tests": {"OPIc": "IH"}}, False),
    ],
)
def test_conditions_easy_to_read_too_narrow_become_unresolved(kind, text, value, widened):
    # P7 ④ 다듬기 채점에서 공지를 숨긴 모양. 해석 못 함은 늘 확인 필요라 숨지 않는다(10/19 사용자 정함).
    [cond] = read({**FULL, "conds": [{"type": kind, "text": text, "value": value}]})[0]["facts"]["conds"]
    assert cond == ({"type": "unresolved", "text": text, "value": None} if widened else {"type": kind, "text": text, "value": value})


@pytest.mark.parametrize(
    "kind, text, value, widened",
    [
        # 다음 학기 기준 학년을 지금 학년으로 읽음(v6 다듬기 1바퀴)
        ("grade", "2027년 1학기에 2,3,4학년이 되는", {"min": 2, "max": 4}, True),
        ("grade", "2학년 1학기 진학 예정자", {"min": 2, "max": 2}, True),
        ("grade", "재학생(2·3·4학년/2027년1학기 기준)", {"min": 2, "max": 4}, True),
        ("grade", "2~3학년 재학생", {"min": 2, "max": 3}, False),
        # 권하는 문장을 조건으로 읽음
        ("grade", "1,2학년 대학생 분들의 많은 관심 부탁드립니다.", {"min": 1, "max": 2}, True),
        ("major", "경영정보학부 학생 참여 권장", {"majors": ["경영정보학부"]}, True),
        # 빼는 학과·학적을 대상으로 읽음
        ("major", "건축학부 및 영어영문학부 학생은 학부에서 별도 진행", {"majors": ["건축학부", "영어영문학부"]}, True),
        ("major", "경영정보학부 제외", {"majors": ["경영정보학부"]}, True),
        ("status", "졸업대상자,졸업유예자 제외", {"allowed": ["재학"]}, True),
        ("status", "재학생", {"allowed": ["재학"]}, False),
    ],
)
def test_v6_conditions_read_too_narrow_become_unresolved(kind, text, value, widened):
    [cond] = read({**FULL, "conds": [{"type": kind, "text": text, "value": value}]})[0]["facts"]["conds"]
    assert cond == ({"type": "unresolved", "text": text, "value": None} if widened else {"type": kind, "text": text, "value": value})


@pytest.mark.parametrize(
    "kind, text, value, widened",
    [
        # 한 학기 평점을 누적 평점으로 읽음(v6 다듬기 2바퀴). 직전 학기 평점은 늘 확인 필요다.
        ("gpa", "2026년1학기 평균 평점4.5만점에3.0이상", {"min": 3.0, "scope": "cumulative"}, True),
        ("gpa", "직전학기 평점 3.0 이상", {"min": 3.0, "scope": "cumulative"}, True),
        ("gpa", "전체 평점평균 3.0 이상", {"min": 3.0, "scope": "cumulative"}, False),
        # 졸업자도 받는 '졸업(예정)'을 졸업예정만으로 읽음
        ("status", "국내외 대학(원) 졸업(예정)", {"allowed": ["졸업예정"]}, True),
        # 선발된 뒤 지킬 일을 학적 조건으로 읽음
        ("status", "선발 후 2027년 1학기,2학기 모두 재학이 가능한 자", {"allowed": ["재학"]}, True),
        ("status", "재학생", {"allowed": ["재학"]}, False),
    ],
)
def test_v7_conditions_read_too_narrow_become_unresolved(kind, text, value, widened):
    [cond] = read({**FULL, "conds": [{"type": kind, "text": text, "value": value}]})[0]["facts"]["conds"]
    assert cond == ({"type": "unresolved", "text": text, "value": None} if widened else {"type": kind, "text": text, "value": value})


@pytest.mark.parametrize(
    "body, nationality, expected",
    [
        ("신청 기간 10. 28.(화)까지", "local_only", "모름"),  # 국적 말이 없는데 내국인만으로 둠(v6 다듬기 1바퀴)
        ("신청 기간 10. 28.(화)까지", "intl_only", "모름"),
        ("외국인 유학생 제외", "local_only", "local_only"),
        ("대한민국 국적자", "local_only", "local_only"),
        ("외국인 유학생 대상", "intl_only", "intl_only"),
        ("신청 기간 10. 28.(화)까지", "any", "any"),
    ],
)
def test_nationality_limit_needs_a_nationality_word_in_the_post(body, nationality, expected):
    got = read({**FULL, "nationality": nationality}, post={**POST, "body": body})[0]["facts"]["nationality"]
    assert got == expected


def test_v8_condition_kinds(monkeypatch):
    # 2026-10-25 fewer-check-verdicts: 조건 아님은 버리고, 스스로 확인·늘 충족은 값 없이 남긴다.
    conds = [
        {"type": "not_cond", "text": "선착순 20명", "value": None},
        {"type": "self", "text": "운전면허 소지자", "value": {"x": 1}},
        {"type": "always", "text": "국내 4년제 대학생", "value": None},
        {"type": "always", "text": "4년제 대학 졸업(예정)자", "value": None},  # 졸업은 늘 충족이 아니다
    ]
    got = read({**FULL, "conds": conds})[0]["facts"]["conds"]
    assert got == [
        {"type": "self", "text": "운전면허 소지자", "value": None},
        {"type": "always", "text": "국내 4년제 대학생", "value": None},
        {"type": "unresolved", "text": "4년제 대학 졸업(예정)자", "value": None},
    ]


@pytest.mark.parametrize(
    "where, category, expected",
    [
        ("이미지만", "화면에서 뺌", None),  # 이미지 속 내용을 못 본 채 화면에서 뺄 수 없다. 빈 값은 빠지지 않는다(6-5절)
        ("본문", "화면에서 뺌", "화면에서 뺌"),
        ("이미지만", "장학", "장학"),
    ],
)
def test_screen_out_category_needs_the_body_to_have_been_read(where, category, expected):
    got = read({**FULL, "category": category}, post={**POST, "info_location": where})[0]["facts"]["category"]
    assert got == expected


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


@pytest.mark.parametrize("grade, ok", [("IM2", True), ("AL", True), ("AH", True), ("Lv.6", True), ("010-0000-0000", False),
                                       ("김가명", False), ("IM9", False)])
def test_language_grade_must_look_like_a_grade(grade, ok):
    # 글자 값은 가리지 않으므로 등급 모양만 받는다(번호·이름이 facts에 남지 않게).
    [cond] = read({**FULL, "conds": [{"type": "lang", "text": "어학", "value": {"tests": {"OPIc": grade}}}]})[0]["facts"]["conds"]
    assert cond["value"] == ({"tests": {"OPIc": grade}} if ok else "모름")


def test_reply_with_text_that_cannot_be_written_is_an_error():
    with pytest.raises(ValueError):  # 짝 없는 대리 글자는 processed/에 쓰다 실행 전체를 멈춘다
        read('{"summary": "안내 \\ud800"}')


def test_masked_facts_drop_text_that_still_has_a_contact_shape():
    f = {**read(FULL)[0]["facts"], "summary": "메일 김가명@example.com",
         "conds": [{"type": "unresolved", "text": "문의 02\n000\n0000", "value": None},
                   {"type": "major", "text": "학과", "value": {"majors": ["경영정보학부", "user\n@example.com"]}}]}

    got = facts.mask_facts(f, set())

    # 가리기(P2)가 놓치고 보내기 직전 검사만 잡는 모양은 비운다.
    assert got["summary"] is None and got["conds"][0]["text"] is None
    assert got["conds"][1]["value"] == {"majors": ["경영정보학부"]}


# 가공에 잇기(②). run --step process를 돌리고 가짜 llm-x(httpx.MockTransport)만 부른다.
REPLY = {
    "apply_start": None, "apply_end": "2026-10-28", "summary": "가짜 장학금 신청 안내", "info": None, "fields": [],
    "tasks": [], "conds": [], "nationality": "any", "notice_type": "모집", "program_name": None,
    "not_for_students": False, "category": "장학", "names": [],
}
OCR_NONE = {"read": 0, "empty": 0, "failed": 0, "given_up": 0, "left": 0, "notes": [], "error": None}


class Gateway:
    """가짜 llm-x. replies(답 dict·글자, 또는 httpx.Response)를 차례로 돌려주고, 다 쓰면 REPLY다. sent: 받은 user 글."""

    def __init__(self):
        self.replies, self.model, self.sent = [], None, []

    def __call__(self, request):
        self.sent.append(json.loads(request.content)["messages"][1]["content"])
        r = self.replies.pop(0) if self.replies else REPLY
        if isinstance(r, httpx.Response):
            return r
        event = {"type": "token", "text": r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)}
        if self.model:
            event["model"] = self.model
        return httpx.Response(200, text=f"data: {json.dumps(event, ensure_ascii=False)}\n\ndata: [DONE]\n\n")


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/api")
    monkeypatch.setenv("LLM_API_KEY", "test-key-123")
    (tmp_path / "state").mkdir()
    (tmp_path / "state/start-date.txt").write_text("2026-08-17\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def gateway(monkeypatch):
    gw = Gateway()
    monkeypatch.setattr(facts, "LLM", partial(LLM, transport=httpx.MockTransport(gw)))
    return gw


def notice(data, no, body="신청 기간 10. 28.까지", title="가짜 장학금 모집", posted="2026.10.02", **meta):
    raw(data, "www-notice-11", no, SY.format(no), sy_page(title=title, body=body, posted=posted), **meta)


def edit(data, no, body):
    (data / f"raw/www-notice-11/{no}/detail.html").write_text(sy_page(body=body), encoding="utf-8")


def saved(data, no):
    return json.loads((data / f"processed/www-notice-11/{no}.json").read_text(encoding="utf-8"))


def start(data):
    """run --step process를 돌린다. (돌려준 값, 실행 기록)"""
    code = run.main(["--step", "process", "--boards", "www-notice-11"], now=lambda: NOW)
    [log] = (data / "logs").glob("*.json")  # 시작 시각이 같아 실행마다 같은 파일에 쓴다
    return code, json.loads(log.read_text(encoding="utf-8"))


def test_local_llm_keys_are_not_used_by_tests():
    # conftest가 지운다. --env-file로 돌려도 가공 시험이 진짜 llm-x를 부르지 않는다(test_vlm.py만 뺀다).
    assert not {"LLM_BASE_URL", "LLM_API_KEY", "LLM_THINKING"} & set(os.environ)


def test_new_post_is_sent_masked_and_its_facts_saved(data, gateway):
    notice(data, "1001", body="신청 10. 28.까지<br>문의 02-000-0000")

    code, log = start(data)

    [sent] = gateway.sent
    assert code == 0 and "[전화]" in sent and "02-000-0000" not in sent  # processed/의 가린 글을 보낸다
    assert "카테고리 정하기: 예" in sent  # 규칙이 카테고리를 못 정한 글
    got = saved(data, "1001")
    assert got["facts"]["summary"] == "가짜 장학금 신청 안내" and got["facts"]["category"] == "장학"
    assert got["extract"] == {
        "prompt": "facts-v8", "model": "llm-x qwen3-27b", "reply_model": "llm-x qwen3-27b",
        "hash": hashlib.sha256(sent.encode()).hexdigest(), "extracted_at": NOW.isoformat(timespec="seconds"),
        "apply_start": None, "apply_end": "2026-10-28", "notes": [], "net": True,
    }
    assert log["facts"]["called"] == 1 and "names" not in got["facts"]


def test_same_text_is_not_sent_again_and_facts_stay(data, gateway):
    notice(data, "1001")
    start(data)

    code, log = start(data)

    assert code == 0 and len(gateway.sent) == 1 and log["facts"]["reused"] == 1
    assert saved(data, "1001")["facts"]["summary"] == "가짜 장학금 신청 안내"  # 원본에서 새로 쓸 때 이어 쓴다


@pytest.mark.parametrize("change", ["body", "thinking"])
def test_changed_text_or_model_is_sent_again(data, gateway, monkeypatch, change):
    notice(data, "1001")
    start(data)
    if change == "body":
        edit(data, "1001", "마감 연장")
    else:
        monkeypatch.setenv("LLM_THINKING", "1")  # 요청하는 모델이 바뀐다(+thinking)

    start(data)

    assert len(gateway.sent) == 2


def test_posts_from_an_older_reply_model_are_sent_again(data, gateway):
    notice(data, "1001")
    notice(data, "1002")
    gateway.model = "qwen3-27b"
    start(data)
    edit(data, "1002", "바뀐 본문")
    gateway.model = "qwen3-32b"  # 운영자가 모델을 바꿨다

    _, log = start(data)

    assert len(gateway.sent) == 4 and log["facts"]["model_changed"] == 1
    assert saved(data, "1001")["extract"]["reply_model"] == "llm-x qwen3-32b"


def test_failed_post_keeps_old_facts_and_goes_last(data, gateway):
    notice(data, "1001")
    notice(data, "1002")
    start(data)
    edit(data, "1001", "1001 바뀐 본문")
    edit(data, "1002", "1002 바뀐 본문")
    gateway.replies = [httpx.Response(400)]

    code, log = start(data)

    got = saved(data, "1001")
    assert code == 1 and log["status"] == "failed" and log["facts"]["failed"] == ["www-notice-11 1001: 400"]
    assert got["extract_failures"] == 1 and got["facts"]["summary"] == "가짜 장학금 신청 안내"  # 10/18 사용자 정함
    edit(data, "1002", "1002 또 바뀐 본문")
    start(data)
    assert "1002 또 바뀐 본문" in gateway.sent[-2] and "1001 바뀐 본문" in gateway.sent[-1]  # 실패한 글은 맨 뒤로
    assert "extract_failures" not in saved(data, "1001")


def test_reply_without_json_is_a_failure_and_leaves_facts_empty(data, gateway):
    notice(data, "1001")
    gateway.replies = ["모르겠다"]

    code, log = start(data)

    assert code == 1 and "facts" not in saved(data, "1001")
    assert log["facts"]["failed"] == ["www-notice-11 1001: 답에서 JSON 객체를 읽지 못함"]


def test_gateway_stop_leaves_the_rest_for_the_next_run(data, gateway):
    notice(data, "1001")
    notice(data, "1002")
    gateway.replies = [httpx.Response(429)]

    code, log = start(data)

    assert code == 1 and log["status"] == "stopped" and "429" in log["reason"]
    assert len(gateway.sent) == 1 and log["facts"]["left"] == 1 and saved(data, "1001")["extract_failures"] == 1
    assert log["facts"]["failed"] == ["www-notice-11 1001: 429"]  # 멈춘 글도 게시판 key·글번호를 남긴다


def test_posts_not_sent_again_are_not_counted_as_left_when_stopped(data, gateway):
    notice(data, "1001")
    notice(data, "1002")
    start(data)
    edit(data, "1001", "바뀐 본문")
    gateway.replies = [httpx.Response(429)]

    _, log = start(data)

    assert log["facts"]["left"] == 0 and log["facts"]["reused"] == 1  # 1002는 그대로 둔 글이다


def test_posts_left_for_time_are_not_a_failure(data, gateway, monkeypatch):
    monkeypatch.setattr(run, "PROCESS_SECONDS", 30)  # 새 호출을 시작할 여유가 없다
    notice(data, "1001")

    code, log = start(data)

    assert code == 0 and gateway.sent == [] and log["facts"]["left"] == 1  # 10/18 사용자 정함


def test_poster_reading_gets_at_most_30_minutes(data, gateway, monkeypatch):
    seconds = []

    def read_posters(data_dir, posts, deadline):
        seconds.append(deadline - time.monotonic())
        return OCR_NONE, []

    monkeypatch.setattr(run, "read_posters", read_posters)
    notice(data, "1001")

    start(data)

    assert seconds[0] <= 30 * 60 and len(gateway.sent) == 1  # 남은 시간은 AI 추출이 쓴다(10/18 사용자 정함)


def test_text_p2_missed_is_not_sent_and_is_marked(data, gateway):
    notice(data, "1001", body="문의 02<br>000<br>0000")  # 줄로 나뉜 번호는 P2가 놓치고 보내기 직전 검사가 막는다

    code, log = start(data)

    got = saved(data, "1001")
    assert code == 1 and gateway.sent == [] and got["unmasked"] is True and "facts" not in got
    assert log["facts"]["unmasked"] == ["www-notice-11 1001"]


def test_roster_empty_and_login_pages_are_not_sent(data, gateway):
    notice(data, "1001", title="가짜 장학 합격자 발표")  # 명단 글
    raw(data, "www-notice-11", "1002", SY.format(1002), "<html></html>")  # 제목·본문이 없는 글
    raw(data, "www-notice-11", "1003", SY.format(1003), "<html><form>로그인</form></html>", final_url="https://x/login")

    _, log = start(data)

    assert gateway.sent == [] and log["facts"]["skipped"] == 3 and log["facts"]["failed"] == []
    assert all("facts" not in saved(data, no) for no in ("1001", "1002", "1003"))


def test_post_that_became_a_roster_loses_its_old_facts(data, gateway):
    notice(data, "1001")
    start(data)
    (data / "raw/www-notice-11/1001/detail.html").write_text(sy_page(title="가짜 장학 합격자 발표"), encoding="utf-8")

    start(data)

    assert len(gateway.sent) == 1 and not set(facts.KEPT) & set(saved(data, "1001"))


@pytest.mark.parametrize("why", ["no settings", "no time", "already extracted"])
def test_text_p2_missed_is_marked_even_when_not_sent(data, gateway, monkeypatch, why):
    # 적재(P9)는 이 표시로 거른다. 보내지 않는 실행에서도 붙인다.
    notice(data, "1001")
    start(data)
    if why == "already extracted":  # 보낸 글이 그대로인데 검사가 넓어졌다(작업 목록 P2 'MAIL_END를 넓힌다')
        monkeypatch.setattr(facts, "text_ok", lambda text, names: "10. 28." not in text)
    else:
        edit(data, "1001", "문의 02<br>000<br>0000")
    if why == "no settings":
        monkeypatch.delenv("LLM_BASE_URL")
        monkeypatch.delenv("LLM_API_KEY")
    elif why == "no time":
        monkeypatch.setattr(run, "PROCESS_SECONDS", 30)

    code, log = start(data)

    got = saved(data, "1001")
    assert code == 1 and len(gateway.sent) == 1 and got["unmasked"] is True and "facts" not in got
    assert log["facts"]["unmasked"] == ["www-notice-11 1001"]


def test_text_p2_missed_after_the_cut_is_marked(data, gateway):
    notice(data, "1001", body="가" * 8100 + "<br>문의 02<br>000<br>0000")  # 보내는 앞 8,000자 뒤

    code, log = start(data)

    assert code == 1 and gateway.sent == [] and saved(data, "1001")["unmasked"] is True


def test_poster_name_that_is_also_in_the_frame_lines_does_not_hide_the_post(data, gateway):
    # 틀 줄(게시판 이름 '본교 교외채용')은 가리기가 보지 않으므로, 그 글의 포스터 이름은 글의 칸에만 대 본다.
    notice(data, "1001", ocr_names=["교외채"])

    code, _ = start(data)

    assert code == 0 and len(gateway.sent) == 1 and "unmasked" not in saved(data, "1001")


def test_test_data_post_p2_missed_is_counted_apart_from_failures(data, gateway):
    notice(data, "1001", body="문의 02<br>000<br>0000", posted="2025.09.15", pinned=True)

    code, log = start(data)

    assert code == 1 and log["facts"]["test_data_unmasked"] == 1 and log["facts"]["test_data_failed"] == 0
    assert log["facts"]["unmasked"] == [] and "1001" not in json.dumps(log["facts"])


def test_facts_text_is_masked_when_saved_and_again_when_names_grow(data, gateway):
    notice(data, "1001")
    gateway.replies = [{**REPLY, "summary": "가짜 특강 이가명 안내", "info": "문의 02-000-0000",
                        "fields": [["연락처", "user@example.com"], ["대상", "재학생"]]}]
    start(data)
    got = saved(data, "1001")["facts"]
    # AI가 다시 쓴 연락처도 가리고 자리 표시는 뺀다. 연락처만 남은 줄은 뺀다.
    assert got["info"] == "문의" and got["fields"] == [["대상", "재학생"]] and got["summary"] == "가짜 특강 이가명 안내"
    (data / "state/names.txt").write_text("이가명\n", encoding="utf-8")  # 다음 실행 전에 이름 목록이 늘었다

    start(data)

    assert len(gateway.sent) == 1 and saved(data, "1001")["facts"]["summary"] == "가짜 특강 안내"


def test_without_llm_settings_extraction_is_skipped_and_facts_stay(data, gateway, monkeypatch):
    notice(data, "1001")
    start(data)
    monkeypatch.delenv("LLM_BASE_URL")
    monkeypatch.delenv("LLM_API_KEY")

    code, log = start(data)

    assert code == 0 and log["facts"]["note"] and saved(data, "1001")["facts"]  # 10/18 사용자 정함


def test_half_set_llm_settings_stop_extraction(data, gateway, monkeypatch):
    monkeypatch.delenv("LLM_BASE_URL")
    notice(data, "1001")

    code, log = start(data)

    assert code == 1 and log["status"] == "stopped" and "LLM_BASE_URL" in log["reason"] and gateway.sent == []


def test_prompt_word_in_the_name_list_stops_before_any_post(data, gateway):
    notice(data, "1001")
    (data / "state/names.txt").write_text("서비스\n", encoding="utf-8")  # 이름 목록에 잘못 든 낱말이 지시문에 있다

    code, log = start(data)

    assert code == 1 and log["status"] == "stopped" and "지시문" in log["reason"] and gateway.sent == []


def test_test_data_post_failure_is_counted_without_its_number(data, gateway):
    notice(data, "1001", posted="2025.09.15", pinned=True)  # 지금도 고정인 시험 기간 글(화면에 남는다)
    gateway.replies = [httpx.Response(400)]

    code, log = start(data)

    assert code == 1 and log["facts"]["failed"] == [] and log["facts"]["test_data_failed"] == 1
    assert "1001" not in json.dumps(log["facts"])  # 시험 글번호는 기록에 내지 않는다(DEC-021)


def test_test_data_is_sent_from_test_processed(data, gateway):
    # 시험 데이터(P7)도 같은 코드로 가린 글을 보내고 결과는 test-processed/에 쓴다. 로그인 화면 원본은 test-raw/의 meta로 거른다.
    raw(data, "www-notice-11", "1001", SY.format(1001), sy_page(body="신청 10. 28.까지<br>문의 02-000-0000"), root="test-raw")
    raw(data, "www-notice-11", "1002", SY.format(1002), "<html><form>로그인</form></html>", root="test-raw",
        final_url="https://x/login")

    run.main(["--step", "process", "--test-data", "--boards", "www-notice-11"], now=lambda: NOW)

    [log] = (data / "logs").glob("*.json")
    log = json.loads(log.read_text(encoding="utf-8"))
    [sent] = gateway.sent
    assert "[전화]" in sent and log["facts"]["called"] == 1 and log["facts"]["skipped"] == 1
    got = json.loads((data / "test-processed/www-notice-11/1001.json").read_text(encoding="utf-8"))
    assert got["facts"]["summary"] == "가짜 장학금 신청 안내" and not (data / "processed").exists()


@pytest.mark.parametrize("old", ["{", '{"facts": "x", "extract": {}}'])
def test_broken_old_processed_file_is_written_again(data, gateway, old):
    notice(data, "1001")
    path = data / "processed/www-notice-11/1001.json"
    path.parent.mkdir(parents=True)
    path.write_text(old, encoding="utf-8")

    code, _ = start(data)

    assert code == 0 and saved(data, "1001")["facts"]["summary"] == "가짜 장학금 신청 안내"


# AI 이름 그물(③). 받은 이름은 그 글의 state/ai-names/ 파일에만 두고, 그 글을 원본에서 바로 다시 가려 쓴다.
NET = "state/ai-names/www-notice-11/1001.txt"


def test_names_the_net_catches_are_masked_in_that_post_only(data, gateway):
    notice(data, "1001", title="가짜 홍가명 특강", body="강사 홍가명 특강 신청 10. 28.까지")  # P2가 놓치는 이름
    notice(data, "1002", body="강사 홍가명 특강 신청 10. 29.까지")
    gateway.replies = [{**REPLY, "summary": "홍가명 특강 안내", "names": ["홍가명"]}, REPLY]

    code, log = start(data)

    got = saved(data, "1001")
    assert code == 0 and got["title"] == "가짜 [이름] 특강" and "홍가명" not in json.dumps(got, ensure_ascii=False)
    assert got["facts"]["summary"] == "특강 안내" and got["extract"]["net"] is True
    assert (data / NET).read_text(encoding="utf-8") == "홍가명\n"
    assert "홍가명" in saved(data, "1002")["body"]  # 그 글에만 쓴다(10/18 사용자 정함)
    assert log["facts"]["names_found"] == 1 and "홍가명" not in json.dumps(log, ensure_ascii=False)


def test_post_with_new_names_is_sent_once_more_masked(data, gateway):
    notice(data, "1001", body="강사 홍가명 특강 신청 10. 28.까지")
    gateway.replies = [{**REPLY, "names": ["홍가명"]}]
    start(data)

    start(data)  # 가리기가 state/의 이름으로 가려 보낸 글이 바뀌었다
    start(data)

    assert len(gateway.sent) == 2 and "홍가명" in gateway.sent[0] and "[이름]" in gateway.sent[1]


def test_facts_from_before_the_net_are_sent_again_once(data, gateway):
    notice(data, "1001")
    start(data)
    path = data / "processed/www-notice-11/1001.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    del old["extract"]["net"]  # ②에서 추출한 글은 그물 표시가 없다
    path.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")

    start(data)
    start(data)

    assert len(gateway.sent) == 2 and saved(data, "1001")["extract"]["net"] is True


def test_net_names_are_masked_wherever_the_net_took_them(data, gateway):
    # 두 글자 이름과 '학생'이 붙은 네 글자 이름은 이름 목록 규칙으로는 가려지지 않는다. 김솔은 이름 목록에도 있다.
    notice(data, "1001", body="강사 김솔 특강 신청 10. 28.까지<br>남궁가명학생 담당")
    (data / "state/names.txt").write_text("김솔\n", encoding="utf-8")
    gateway.replies = [{**REPLY, "summary": "김솔 특강 안내", "names": ["김솔", "남궁가명"]}]

    start(data)

    got = json.dumps(saved(data, "1001"), ensure_ascii=False)
    assert "김솔" not in got and "남궁가명" not in got and "[이름]학생 담당" in got
    assert (data / NET).read_text(encoding="utf-8") == "김솔\n남궁가명\n"


def test_reply_without_names_does_not_mark_the_net(data, gateway):
    notice(data, "1001")
    gateway.replies = [{k: v for k, v in REPLY.items() if k != "names"}]
    start(data)
    assert "net" not in saved(data, "1001")["extract"] and saved(data, "1001")["facts"]

    start(data)  # 그물이 돌지 않은 글은 다시 부른다

    assert len(gateway.sent) == 2 and saved(data, "1001")["extract"]["net"] is True


def test_cut_post_net_is_false_and_not_sent_again(data, gateway):
    notice(data, "1001", body="가" * 8100)  # 그물이 앞 8,000자만 봤다. P9는 템플릿 모름 글의 본문을 적재하지 않는다.
    start(data)

    start(data)

    assert len(gateway.sent) == 1 and saved(data, "1001")["extract"]["net"] is False


@pytest.mark.parametrize("why", ["failed", "no settings"])
def test_net_mark_is_dropped_when_the_text_changed_but_was_not_sent(data, gateway, monkeypatch, why):
    notice(data, "1001")
    start(data)
    edit(data, "1001", "바뀐 본문")
    if why == "failed":
        gateway.replies = [httpx.Response(400)]
    else:
        monkeypatch.delenv("LLM_BASE_URL")
        monkeypatch.delenv("LLM_API_KEY")

    start(data)

    got = saved(data, "1001")
    assert got["facts"] and "net" not in got["extract"]  # 그물이 보지 않은 글이다(P9가 본문을 적재하지 않는다)


def test_net_names_file_not_in_utf8_stops_before_writing(data, gateway):
    notice(data, "1001")
    (data / NET).parent.mkdir(parents=True)
    (data / NET).write_text("홍가명\n", encoding="cp949")  # 메모장의 ANSI 저장

    code, log = start(data)

    assert code == 1 and log["status"] == "stopped" and "UTF-8로 다시 저장" in log["reason"]
    assert not (data / "processed").exists() and gateway.sent == []
