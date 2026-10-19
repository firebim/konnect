"""programs 판정 시험(programs 명세 4-3절, 10절). 공지 조건과 내 정보는 시험 안에서 만든 가짜다."""

from decimal import Decimal

import pytest

from konnect.programs.judge import cond_state, judge, nationality_state, needs_original


def me(department="경영정보학부", **student):
    """account `GET /api/me`(6-5절) 모양의 재학생 내 정보. 바꿀 칸만 넘긴다."""
    base = {
        "is_intl": False,
        "academic_status": "재학",
        "semesters_done": 3,
        "grade": 2,
        "adm_year": 2025,
        "gpa": 3.52,
        "credits": 18,
        "langs": {"TOEIC": "850"},
        "topik": None,
        "income": 3,
    }
    return {"department": department, "consents": {"opt_info": True}, "student": {**base, **student}}


def cond(type_, value=None):
    return {"type": type_, "text": "원문 문구", "value": value}


GPA = cond("gpa", {"min": 3.0, "scope": "cumulative"})
SEM = cond("semesters", {"min": 1, "max": 6})
GRADE = cond("grade", {"min": 1, "max": 3})
STATUS = cond("status", {"allowed": ["재학"]})
MAJOR = cond("major", {"majors": ["경영정보학부"]})
INCOME = cond("income", {"max": 8})
CREDITS = cond("credits", {"min": 15})
ADM = cond("admission_year", {"min": 2026, "max": 2026})
LANG = cond("lang", {"tests": {"TOEIC": 700}})
TOPIK = cond("topik", {"min": 3})
INTL = {"is_intl": True}


@pytest.mark.parametrize(
    "c, passing, failing",
    [
        (GPA, me(gpa=3.0), me(gpa=2.99)),
        (SEM, me(semesters_done=1), me(semesters_done=0)),
        (SEM, me(semesters_done=6), me(semesters_done=7)),
        (cond("semesters", {"min": 2}), me(semesters_done=8), me(semesters_done=1)),  # 없는 쪽은 끝 없음
        (GRADE, me(grade=3), me(grade=4)),
        (STATUS, me(academic_status="재학"), me(academic_status="휴학")),
        (MAJOR, me(), me(department="경영학부")),
        (INCOME, me(income=8), me(income=9)),
        (CREDITS, me(credits=15), me(credits=14)),
        (ADM, me(adm_year=2026), me(adm_year=2025)),
        (cond("admission_year", {"max": 2024}), me(adm_year=2020), me(adm_year=2025)),
        (LANG, me(langs={"TOEIC": "850"}), me(langs={"TOEIC": "650"})),
        (TOPIK, me(**INTL, topik=3), me(**INTL, topik=2)),
    ],
)
def test_each_kind_pass_and_fail(c, passing, failing):
    assert cond_state(c, passing) == "pass"
    assert cond_state(c, failing) == "fail"


@pytest.mark.parametrize(
    "c, empty",
    [
        (GPA, me(gpa=None)),
        (SEM, me(semesters_done=None)),
        (GRADE, me(grade=None)),
        (STATUS, me(academic_status=None)),
        (MAJOR, me(department=None)),
        (INCOME, me(income=None)),
        (CREDITS, me(credits=None)),
        (ADM, me(adm_year=None)),
        (LANG, me(langs={})),
        (TOPIK, me(**INTL, topik=None)),
        (TOPIK, me(**INTL, topik=0)),  # '아직 없어요'도 정보 없음(12절 질문 1)
    ],
)
def test_empty_field_is_missing(c, empty):
    assert cond_state(c, empty) == "missing"


# 내국인과 유학생 둘 다 본다(유학생 규칙이나 내국인 TOPIK 규칙만으로 확인 필요가 되는 것을 가리려고).
WHO = [me(), me(**INTL, topik=6)]
EMPTY = [me(department=None, gpa=None, credits=None, income=None, langs={}), me(**INTL, topik=None)]


@pytest.mark.parametrize("c", [GPA, SEM, GRADE, STATUS, MAJOR, INCOME, CREDITS, ADM, LANG, TOPIK])
@pytest.mark.parametrize("who", WHO + EMPTY)
def test_unknown_value_is_unknown_even_if_field_empty(c, who):
    # "모름"은 1단계라 칸이 비어 있어도 정보 없음보다 먼저다.
    assert cond_state(cond(c["type"], "모름"), who) == "unknown"


@pytest.mark.parametrize(
    "c",
    [
        cond("gpa", {"min": "삼점"}),
        cond("gpa", {"min": 3.0}),  # scope가 없음
        cond("gpa", {"min": True, "scope": "cumulative"}),
        cond("semesters", {}),
        cond("semesters", {"min": 6, "max": 1}),  # min > max
        cond("grade", {"min": "1학년"}),
        cond("status", {"allowed": ["수료"]}),
        cond("status", {"allowed": []}),
        cond("income", {"max": None}),
        cond("credits", None),
        cond("lang", {"tests": {"TOEIC": "높음"}}),  # 기준 값을 읽지 못함
        cond("lang", {"tests": {}}),
        cond("lang", {"tests": {"TOEIC": 700.5}}),  # 정수가 아닌 소수는 TOEIC 기준으로 읽지 못함
        cond("topik", {"min": "3급"}),
        cond("unknown_kind", {"min": 1}),
    ],
)
@pytest.mark.parametrize("who", WHO)
def test_value_not_in_table_shape_is_unknown(c, who):
    assert cond_state(c, who) == "unknown"


@pytest.mark.parametrize(
    "c",
    [
        cond("gpa", {"min": 3.0, "scope": "last"}),
        cond("history"),
        cond("unresolved"),
        cond("course"),
    ],
)
def test_always_unknown(c):
    assert cond_state(c, me()) == "unknown"
    assert cond_state(c, me(**INTL)) == "unknown"


def test_none_always_pass():
    assert cond_state(cond("none"), me()) == "pass"
    assert cond_state(cond("none", "모름"), me(**INTL)) == "pass"


def test_nationality():
    local, intl = me(), me(**INTL)
    assert nationality_state("intl_only", local) == "fail"
    assert nationality_state("intl_only", intl) == "pass"
    assert nationality_state("local_only", intl) == "fail"
    assert nationality_state("local_only", local) == "pass"
    assert nationality_state("any", local) == nationality_state("any", intl) == "pass"
    assert nationality_state("모름", local) == nationality_state("모름", intl) == "unknown"


def test_intl_gpa_and_lang_are_unknown():
    assert cond_state(GPA, me(**INTL, gpa=4.0)) == "unknown"
    assert cond_state(GPA, me(**INTL, gpa=None)) == "unknown"  # 2단계라 정보 없음보다 먼저
    assert cond_state(LANG, me(**INTL, langs={"TOEIC": "990"})) == "unknown"
    assert cond_state(LANG, me(**INTL, langs={})) == "unknown"
    low = cond("gpa", {"min": 2.5, "scope": "cumulative"})  # 3.0 미만은 평균 학점으로 판정
    assert cond_state(low, me(**INTL, gpa=2.5)) == "pass"
    assert cond_state(low, me(**INTL, gpa=2.0)) == "fail"
    assert cond_state(low, me(**INTL, gpa=None)) == "missing"


def test_local_topik_is_unknown():
    assert cond_state(TOPIK, me(topik=6)) == "unknown"
    assert cond_state(TOPIK, me(topik=None)) == "unknown"


def test_lang_scores():
    def lang(tests, langs):
        return cond_state(cond("lang", {"tests": tests}), me(langs=langs))

    assert lang({"TOEIC": 700}, {"TOEIC": "850"}) == "pass"
    assert lang({"TOEIC": "700"}, {"TOEIC": "850"}) == "pass"  # 기준 값도 글자로 올 수 있다
    assert lang({"TOEIC": 700.0}, {"TOEIC": "850"}) == "pass"  # 정수인 소수는 정수로 읽는다
    assert lang({"IELTS": 6.5}, {"IELTS": "6.5"}) == "pass"
    assert lang({"IELTS": 7.0}, {"IELTS": "6.5"}) == "fail"
    assert lang({"OPIc": "IM2"}, {"OPIc": "IM1"}) == "fail"
    assert lang({"OPIc": "IM2"}, {"OPIc": "IH"}) == "pass"
    # 가진 요구 시험 가운데 하나라도 기준 이상이면 충족
    assert lang({"TOEIC": 700, "IELTS": 6.5}, {"TOEIC": "650", "IELTS": "7.0"}) == "pass"
    # 요구 시험 가운데 가진 것이 없으면 확인 필요
    assert lang({"TOEIC": 700}, {"TOEFL iBT": "100"}) == "unknown"
    # 읽지 못하는 점수 글자는 가지지 않은 것으로 본다
    assert lang({"TOEIC": 700}, {"TOEIC": "높음"}) == "unknown"
    assert lang({"TOEIC": 700, "OPIc": "AL"}, {"TOEIC": "", "OPIc": "IM1"}) == "fail"
    assert lang({"OPIc": "IM2"}, {"OPIc": "IM9"}) == "unknown"


def test_status_expected_graduate():
    assert cond_state(STATUS, me(academic_status="졸업예정")) == "pass"
    assert cond_state(STATUS, me(academic_status="휴학")) == "fail"
    assert cond_state(cond("status", {"allowed": ["휴학"]}), me(academic_status="졸업예정")) == "fail"


def test_major_outside_department_list_is_unknown():
    c = cond("major", {"majors": ["경영정보학부", "빅데이터경영학과"]})
    assert cond_state(c, me()) == "unknown"
    assert cond_state(c, me(department="경영학부")) == "unknown"


def test_cond_not_dict_is_unknown():
    assert cond_state("gpa", me()) == cond_state(None, me()) == "unknown"


def test_decimal_gpa():
    # DB numeric 칸의 평균 학점은 Decimal로 온다(account 4-6절, 소수 둘째 자리).
    c = cond("gpa", {"min": 2.7, "scope": "cumulative"})
    assert cond_state(c, me(gpa=Decimal("2.70"))) == "pass"
    assert cond_state(c, me(**INTL, gpa=Decimal("2.70"))) == "pass"  # 3.0 미만은 유학생도 평균 학점으로 판정
    assert cond_state(c, me(gpa=Decimal("2.69"))) == "fail"


def test_grade_uses_account_grade():
    # 이수 학기로 다시 계산하지 않고 student.grade를 그대로 쓴다.
    assert cond_state(cond("grade", {"min": 3}), me(semesters_done=0, grade=3)) == "pass"


def rows(facts, m=None, original=False):
    """판정과 줄의 (종류, 상태). 덧붙는 조건과 자동 유학생 여부도 종류로 본다."""
    verdict, got = judge(facts, m or me(), original)
    return verdict, [(c["type"], s) for c, s in got]


def verdict(conds, m=None, nationality="any", original=False):
    return rows({"conds": conds, "nationality": nationality}, m, original)[0]


def no_opt(**student):
    """[선택] 지원 조건 판단용 정보에 동의하지 않은 재학생."""
    return {**me(**student), "consents": {"opt_info": False}}


HISTORY = cond("history")


def test_verdict_order():
    # 미충족 → 정보 없음 → 확인 필요 → 모두 충족(PLAN-302)
    assert verdict([GPA, SEM]) == "ok"
    assert verdict([GPA, HISTORY]) == "check"
    assert verdict([INCOME, HISTORY], me(income=None)) == "need_info"
    assert verdict([GRADE, INCOME, HISTORY], me(grade=4, income=None)) == "no"
    assert verdict([GPA], nationality="intl_only") == "no"
    assert verdict([GPA], nationality="모름") == "check"


def test_rows_order():
    # 자동 유학생 여부가 맨 앞, 그다음 collect가 준 순서
    assert rows({"conds": [SEM, GPA], "nationality": "local_only"}) == (
        "ok",
        [("nationality", "pass"), ("semesters", "pass"), ("gpa", "pass")],
    )


def test_empty_conds_is_check():
    assert rows({"conds": [], "nationality": "any"}) == ("check", [("nationality", "pass"), ("no_conds", "unknown")])
    assert verdict([cond("none")]) == "ok"
    assert verdict([cond("none")], nationality="모름") == "check"


def test_no_facts_is_check_without_nationality():
    # facts가 없으면 국적 조건을 두지 않고 '지원 자격 확인 필요' 하나만 붙는다(2026-10-19 사용자 정함)
    assert rows(None) == ("check", [("no_conds", "unknown")])
    assert rows(None, me(**INTL)) == ("check", [("no_conds", "unknown")])


def test_needs_original():
    def got(has_text):
        return {"status": "받음", "has_text": has_text}

    assert needs_original("이미지만", [])
    assert needs_original("첨부만", [got(False), {"status": "실패", "has_text": False}])
    assert needs_original("이미지만", [{"status": "건너뜀", "has_text": True}])  # 받은 파일만 본다
    assert not needs_original("이미지만", [got(False), got(True)])
    assert not needs_original("첨부만", [got(True)])
    for place in ["본문", "링크만", "원문 확인 필요"]:
        assert not needs_original(place, [])


def test_needs_original_adds_check():
    assert rows({"conds": [cond("none")], "nationality": "any"}, original=True) == (
        "check",
        [("nationality", "pass"), ("none", "pass"), ("needs_original", "unknown")],
    )
    # unresolved가 있어도 더한다(DIFF-252)
    got = rows({"conds": [cond("unresolved")], "nationality": "any"}, original=True)
    assert got[1][-1] == ("needs_original", "unknown")
    # 조건이 없으면 '지원 자격 확인 필요'도 함께
    assert rows({"conds": [], "nationality": "any"}, original=True)[1][-2:] == [
        ("needs_original", "unknown"),
        ("no_conds", "unknown"),
    ]
    assert rows(None, original=True) == ("check", [("needs_original", "unknown"), ("no_conds", "unknown")])
    # 미충족이 있으면 그대로 지원 불가
    assert verdict([GRADE], me(grade=4), original=True) == "no"


def test_no_consent_blanks_fields():
    # 동의하지 않으면 값이 있어도 빈 값으로 본다(DIFF-259)
    assert rows({"conds": [GPA, INCOME], "nationality": "any"}, no_opt(gpa=4.0, income=1)) == (
        "need_info",
        [("nationality", "pass"), ("gpa", "missing"), ("income", "missing")],
    )
    assert verdict([LANG], no_opt(langs={"TOEIC": "990"})) == "need_info"
    assert verdict([TOPIK], no_opt(**INTL, topik=6)) == "need_info"
    # 동의 칸이 아닌 칸은 그대로 판정한다
    assert verdict([MAJOR, SEM], no_opt()) == "ok"


@pytest.mark.parametrize(
    "c, who",
    [
        (GPA, {}),
        (CREDITS, {}),
        (LANG, {}),
        (INCOME, {}),
        (TOPIK, INTL),
        (cond("gpa", {"min": 2.5, "scope": "cumulative"}), INTL),  # 3.0 미만은 유학생도 평균 학점을 쓴다
    ],
)
def test_no_consent_need_info_even_if_other_fails(c, who):
    # 그 칸을 실제로 쓰는 조건이 하나라도 있으면 다른 조건이 미충족이어도 정보 입력 필요(DIFF-259)
    got = rows({"conds": [GRADE, c], "nationality": "any"}, no_opt(**who, grade=4))
    assert got[0] == "need_info"
    assert ("grade", "fail") in got[1]  # 칩은 그대로 미충족을 보인다
    assert verdict([c], no_opt(**who), nationality="intl_only" if not who else "local_only") == "need_info"


@pytest.mark.parametrize(
    "c, who",
    [
        (HISTORY, {}),
        (cond("gpa", {"min": 3.0, "scope": "last"}), {}),
        (LANG, INTL),  # 유학생의 어학·학점 3.0 이상과 내국인의 TOPIK은 내 칸을 쓰지 않는다
        (GPA, INTL),
        (TOPIK, {}),
        (cond("gpa", "모름"), {}),  # 값을 읽지 못한 조건도 내 칸을 쓰지 않는다
    ],
)
def test_no_consent_rule_skips_conds_not_using_fields(c, who):
    assert verdict([c], no_opt(**who)) == "check"
    assert verdict([GRADE, c], no_opt(**who, grade=4)) == "no"


def test_consented_but_empty_is_no():
    # 동의했지만 칸을 비운 사람은 PLAN-302 그대로
    assert verdict([GRADE, INCOME], me(grade=4, income=None)) == "no"
