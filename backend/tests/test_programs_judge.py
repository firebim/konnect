"""programs 판정 시험(programs 명세 4-3절, 10절). 공지 조건과 내 정보는 시험 안에서 만든 가짜다."""

from decimal import Decimal

import pytest

from konnect.programs.judge import alt, cond_state, explain, gain, judge, nationality_state, needs_original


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


def test_status_that_does_not_mention_leave_asks_leave_students():
    # 원문이 휴학생을 받는지 빼는지 말하지 않으면('재학생') 휴학생은 담당자 문의(확인 필요)다(10/26 사용자)
    ask = cond("status", {"allowed": ["재학"], "ask": ["휴학"]})
    assert cond_state(ask, me(academic_status="휴학")) == "unknown"
    assert cond_state(ask, me(academic_status="재학")) == "pass"
    assert cond_state(ask, me(academic_status="졸업예정")) == "pass"


def test_status_that_excludes_expected_graduates():
    # 원문이 졸업예정자를 분명히 빼면('졸업심사대상자 신청 불가', 10/26 사용자) 재학 조건이어도 졸업예정은 미충족이다
    no_grad = cond("status", {"allowed": ["재학", "휴학"], "exclude": ["졸업예정"]})
    assert cond_state(no_grad, me(academic_status="졸업예정")) == "fail"
    assert cond_state(no_grad, me(academic_status="재학")) == "pass"


def test_major_outside_department_list_is_unknown():
    c = cond("major", {"majors": ["경영정보학부", "빅데이터경영학과"]})
    assert cond_state(c, me()) == "unknown"
    assert cond_state(c, me(department="경영학부")) == "unknown"


def test_major_college_name_means_its_departments():
    """단과대학 이름은 그 소속 학과 전체다(10/26 사용자: KIBS는 KMU International Business School)."""
    college = cond("major", {"majors": ["경영대학"]})
    assert cond_state(college, me()) == "pass"
    assert cond_state(college, me(department="법학부")) == "fail"
    kibs = cond("major", {"majors": ["경영정보학부", "KIBS"]})
    assert cond_state(kibs, me()) == "pass"
    assert cond_state(kibs, me(department="KMU International Business School")) == "pass"
    assert cond_state(kibs, me(department="법학부")) == "fail"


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


# 칩 글·이유·질문 문장(4-3절 '칩 설명과 질문 문장', S20)

UNKNOWN_TIP = "내 정보로는 판단할 수 없어 직접 확인이 필요해요"


def explained(conds, m=None, nationality="any", original=False, facts=True):
    m = m or me()
    verdict_, got = judge({"conds": conds, "nationality": nationality} if facts else None, m, original)
    return explain(verdict_, got, m)


def chip(c, m=None):
    """조건 하나의 칩. 내국인 '누구나' 공지라 국적 칩이 없다."""
    (got,) = explained([c], m)["conds"]
    return got["label"], got["state"], got["tone"], got["tip"]


@pytest.mark.parametrize(
    "c, m, label, tone, tip",
    [
        (GPA, me(), "학점 3.0 이상", "gpa", "내 학점 3.52"),
        (SEM, me(), "원문 문구", "sem", "나의 이수 학기 3학기"),
        (GRADE, me(), "원문 문구", "sem", "나의 학년 2학년"),
        (STATUS, me(academic_status="졸업예정"), "원문 문구", "any", "학적 졸업예정"),
        (MAJOR, me(), "원문 문구", "major", "나의 학과 경영정보학부"),
        (INCOME, me(), "원문 문구", "any", "소득 3분위"),
        (CREDITS, me(), "원문 문구", "gpa", "직전 학기 18학점"),
        (ADM, me(adm_year=2026), "원문 문구", "sem", "2026학년도 입학"),
        (LANG, me(), "TOEIC 700 이상", "lang", "내 TOEIC 850"),
        (TOPIK, me(**INTL, topik=4), "TOPIK 3급 이상", "lang", "내 TOPIK 4급"),
        (cond("none"), me(), "원문 문구", "any", "누구나 지원할 수 있어요"),
        (cond("gpa", {"min": 3.5, "scope": "cumulative"}), me(gpa=4.0), "학점 3.5 이상", "gpa", "내 학점 4.00"),
    ],
)
def test_pass_chip(c, m, label, tone, tip):
    assert chip(c, m) == (label, "pass", tone, tip)


@pytest.mark.parametrize(
    "c, m, tip",
    [
        (SEM, me(semesters_done=0), "나의 이수 학기 0학기 · 1학기 부족"),
        (SEM, me(semesters_done=7), "나의 이수 학기 7학기 · 원문 문구 대상"),  # 위 한도를 넘음(DIFF-294)
        (GPA, me(gpa=2.8), "내 학점 2.80 · 0.20 부족"),
        (GPA, me(gpa=Decimal("2.80")), "내 학점 2.80 · 0.20 부족"),  # DB 학점은 Decimal
        (GRADE, me(grade=4), "나의 학년 4학년 · 원문 문구 대상"),
        (STATUS, me(academic_status="휴학"), "학적 휴학 · 원문 문구 대상"),
        (MAJOR, me(department="경영학부"), "나의 학과 경영학부 · 대상 학과가 아니에요"),
        (INCOME, me(income=9), "소득 9분위 · 원문 문구 대상"),
        (CREDITS, me(credits=12), "직전 학기 12학점 · 3학점 부족"),
        (ADM, me(adm_year=2025), "2025학년도 입학 · 원문 문구 대상"),
        (TOPIK, me(**INTL, topik=2), "내 TOPIK 2급 · TOPIK 3급 이상 필요"),
        (LANG, me(langs={"TOEIC": "650"}), "내 TOEIC 650 · TOEIC 700 이상 필요"),
        # 어학은 가진 요구 시험 가운데 첫 것으로 적는다(2026-10-19 사용자 정함)
        (cond("lang", {"tests": {"TOEIC": 700, "OPIc": "IM2"}}), me(langs={"OPIc": "IM1"}), "내 OPIc IM1 · OPIc IM2 이상 필요"),
    ],
)
def test_fail_tip(c, m, tip):
    assert chip(c, m)[1:] == ("fail", chip(c, me())[2], tip)


def test_missing_chip():
    assert chip(GPA, me(gpa=None)) == ("학점 3.0 이상", "missing", "gpa", "입력하지 않음")
    assert chip(LANG, me(langs={})) == ("TOEIC 700 이상", "missing", "lang", "입력하지 않음")
    assert chip(INCOME, no_opt(income=3)) == ("원문 문구", "missing", "any", "입력하지 않음")


def test_leave_student_chip_says_to_ask():
    # '재학생'만 쓴 공지의 휴학생 칩은 담당자에게 물어보라고 한다(10/26 사용자)
    ask = cond("status", {"allowed": ["재학"], "ask": ["휴학"]})
    assert chip(ask, me(academic_status="휴학"))[1:] == ("unknown", "any", "휴학생도 지원할 수 있는지 공지에 없어요. 담당자에게 문의해 주세요")


def test_unknown_chip():
    assert chip(HISTORY) == ("원문 문구", "unknown", "any", UNKNOWN_TIP)
    assert chip(cond("gpa", "모름")) == ("원문 문구", "unknown", "gpa", UNKNOWN_TIP)
    assert chip(cond("gpa", {"min": 3.0, "scope": "last"})) == ("원문 문구", "unknown", "gpa", UNKNOWN_TIP)
    assert chip(TOPIK) == ("TOPIK 3급 이상", "unknown", "lang", UNKNOWN_TIP)  # 내국인의 TOPIK
    assert chip(GPA, me(**INTL)) == ("학점 3.0 이상", "unknown", "gpa", "유학생 학점 기준은 별도 확인이 필요해요")
    assert chip(LANG, me(**INTL)) == ("TOEIC 700 이상", "unknown", "lang", "유학생 어학 기준은 별도 확인이 필요해요")
    two = cond("lang", {"tests": {"TOEIC": 700, "OPIc": "IM2"}})
    assert chip(two, me(langs={"TOEFL iBT": "100"})) == (
        "TOEIC 700 이상",
        "unknown",
        "lang",
        "TOEIC 700 이상 / OPIc IM2 이상",  # 가진 요구 시험이 없으면 요구 시험 목록
    )
    assert chip(cond("lang", {"tests": {"TOEIC": "높음"}})) == ("원문 문구", "unknown", "lang", UNKNOWN_TIP)


@pytest.mark.parametrize("text", [None, ""])
def test_chip_without_text(text):
    # 원문 문구는 가리기에 걸리면 빈다(extract.facts.mask_facts). 칩 글자는 종류 이름, 확인 필요는 '지원 자격 확인 필요'
    # (2026-10-19 사용자 정함)
    def bare(c, m=None):
        return chip({**c, "text": text}, m)

    assert bare(GRADE, me(grade=4)) == ("학년", "fail", "sem", "나의 학년 4학년 · 대상이 아니에요")
    assert bare(SEM, me(semesters_done=7))[::3] == ("이수 학기", "나의 이수 학기 7학기 · 대상이 아니에요")
    assert bare(SEM, me(semesters_done=0))[3] == "나의 이수 학기 0학기 · 1학기 부족"
    assert bare(STATUS)[::3] == ("학적", "학적 재학")
    assert bare(INCOME, me(income=None))[:2] == ("소득분위", "missing")
    assert bare(cond("none")) == ("누구나", "pass", "any", "누구나 지원할 수 있어요")
    assert bare(GPA)[0] == "학점 3.0 이상"  # 원문 문구를 쓰지 않는 칩 글자는 그대로
    for c in [cond("unresolved"), HISTORY, cond("grade", "모름")]:
        assert bare(c)[:2] == ("지원 자격 확인 필요", "unknown")
    assert explained([{**GRADE, "text": text}], me(grade=4))["reason"] == "나의 학년 4학년 · 대상이 아니에요"


def test_short_label_chip():
    # AI가 준 짧은 말(label)이 있으면 칩 글자로 쓰고, 원문 문구는 누르면 보이는 설명에 남긴다(10/25 사용자: 칩이 너무 길다)
    def short(c, label, m=None):
        return chip({**c, "label": label}, m)

    assert short(HISTORY, "장학 수혜 이력") == ("장학 수혜 이력", "unknown", "any", f"원문 문구 · {UNKNOWN_TIP}")
    assert short(cond("self"), "운전면허 소지") == ("운전면허 소지", "self", "any", "원문 문구 · 본인이 해당하는지 직접 확인해 주세요")
    assert short(STATUS, "재학생만", me(academic_status="휴학")) == ("재학생만", "fail", "any", "학적 휴학 · 원문 문구 대상")
    assert short(INCOME, "소득 8분위 이하", no_opt(income=3))[::3] == ("소득 8분위 이하", "원문 문구 · 입력하지 않음")
    assert short(GPA, "학점 기준")[0] == "학점 3.0 이상"  # 값으로 만드는 칩 글자는 그대로
    assert short(HISTORY, None) == chip(HISTORY)  # 짧은 말이 없으면 지금과 같다


def test_lang_label_and_tip():
    def lang(tests, langs):
        return chip(cond("lang", {"tests": tests}), me(langs=langs))

    # 충족이면 충족한 시험과 기준, IELTS 기준은 소수 한 자리, 정수인 소수는 정수로
    assert lang({"TOEIC": 700, "IELTS": 6.5}, {"TOEIC": "650", "IELTS": "7.0"})[::3] == ("IELTS 6.5 이상", "내 IELTS 7.0")
    assert lang({"IELTS": 7}, {"IELTS": "7.5"})[::3] == ("IELTS 7.0 이상", "내 IELTS 7.5")
    assert lang({"TOEIC": 700.0}, {"TOEIC": "850"})[::3] == ("TOEIC 700 이상", "내 TOEIC 850")
    assert lang({"OPIc": " IM2 "}, {"OPIc": "IH"})[::3] == ("OPIc IM2 이상", "내 OPIc IH")


@pytest.mark.parametrize(
    "nationality, m, got",
    [
        ("intl_only", me(), ("외국인 유학생 대상", "fail", "any", "내국인 · 외국인 유학생 대상")),
        ("local_only", me(**INTL), ("내국인 재학생 대상", "fail", "any", "유학생 · 내국인 재학생 대상")),
        ("intl_only", me(**INTL), ("유학생 지원 가능", "pass", "any", "유학생")),
        ("모름", me(), ("유학생 지원 여부 확인 필요", "unknown", "any", UNKNOWN_TIP)),
        ("모름", me(**INTL), ("유학생 지원 여부 확인 필요", "unknown", "any", UNKNOWN_TIP)),
    ],
)
def test_nationality_chip_first(nationality, m, got):
    first, second = explained([SEM], m, nationality)["conds"]
    assert (first["label"], first["state"], first["tone"], first["tip"]) == got
    assert second["tip"] == "나의 이수 학기 3학기"


@pytest.mark.parametrize("nationality, m", [("any", me()), ("any", me(**INTL)), ("local_only", me())])
def test_other_nationality_pass_has_no_chip(nationality, m):
    assert [c["tip"] for c in explained([SEM], m, nationality)["conds"]] == ["나의 이수 학기 3학기"]


def test_added_chips():
    got = explained([], original=True)["conds"]
    assert [(c["label"], c["state"], c["tone"], c["tip"]) for c in got] == [
        ("원문 확인 필요", "unknown", "any", "포스터나 첨부에만 있어 읽지 못했어요. 공지 원문에서 확인해 주세요"),
        ("지원 자격 확인 필요", "unknown", "any", UNKNOWN_TIP),
    ]
    assert [c["label"] for c in explained([], facts=False)["conds"]] == ["지원 자격 확인 필요"]


def test_reason():
    # 지원 불가일 때만 첫 미충족 조건의 설명
    assert explained([SEM, GRADE, INCOME], me(grade=4, income=9))["reason"] == "나의 학년 4학년 · 원문 문구 대상"
    assert explained([GRADE], me(grade=4), "intl_only")["reason"] == "내국인 · 외국인 유학생 대상"
    assert explained([SEM, HISTORY])["reason"] is None
    assert explained([SEM])["reason"] is None
    # 동의하지 않아 정보 입력 필요가 되면 이유 줄이 없고 칩은 미충족 그대로(DIFF-259)
    got = explained([GRADE, GPA], no_opt(grade=4))
    assert got["reason"] is None
    assert [c["state"] for c in got["conds"]] == ["fail", "missing"]


def test_asks():
    langs = cond("lang", {"tests": {"TOEIC": 700, "OPIc": "IM2", "IELTS": 6.5}})
    empty = me(department=None, adm_year=None, gpa=None, credits=None, langs={}, income=None)
    conds = [MAJOR, ADM, GPA, CREDITS, langs, INCOME, cond("income", {"max": 5}), LANG, SEM]
    assert explained(conds, empty)["asks"] == [
        {"field": "department", "text": "학과 정보를 입력해 주시면 확인할 수 있어요"},
        {"field": "adm_year", "text": "입학년도를 알려주시면 판단할 수 있어요"},
        {"field": "gpa", "text": "평균 학점을 알려주시면 판단할 수 있어요"},
        {"field": "credits", "text": "직전 학기 이수학점을 알려주시면 판단할 수 있어요"},
        {"field": "langs", "text": "TOEIC이나 OPIc 성적 갖고 계신가요?"},  # 같은 칸은 한 번, 요구 시험 앞 둘
        {"field": "income", "text": "소득분위를 알려주시면 판단할 수 있어요"},
    ]
    assert explained([TOPIK], me(**INTL))["asks"] == [{"field": "topik", "text": "TOPIK 성적 갖고 계신가요?"}]
    # 확인 필요는 묻지 않는다
    assert explained([GPA, LANG], me(**INTL, gpa=None, langs={}))["asks"] == []
    assert explained([GPA, SEM])["asks"] == []
    # 동의하지 않은 칸도 묻는다('입력하기'가 동의 창을 먼저 연다)
    assert [a["field"] for a in explained([GPA], no_opt())["asks"]] == ["gpa"]


def prog(conds, category="sch", apply_end="2026-11-03", m=None, id=0, closed=False, nationality="any"):
    """4-2절로 보이는 목록의 한 줄 (프로그램, 판정, 줄). 프로그램은 6-2절 줄 칸 가운데 쓰는 것만 둔다."""
    verdict, got = judge({"conds": conds, "nationality": nationality}, m or me(), False)
    return {"id": id, "category": category, "apply_end": apply_end, "closed": closed}, verdict, got


THIS = {"id": 99, "category": "sch"}  # 대신 지원을 고를 지원 불가 프로그램


def test_alt_same_category():
    # 같은 카테고리의 지원 가능 가운데 마감이 가장 빠른 것(4-6절)
    judged = [
        prog([SEM, GRADE], "job", "2026-10-25", id=1),  # 다른 카테고리는 더 빨라도 아니다
        prog([SEM, GRADE], "sch", "2026-11-03", id=2),
        prog([SEM, GRADE], "sch", "2026-10-30T18:00", id=3),
        prog([HISTORY], "sch", "2026-10-26", id=4),  # 확인 필요
    ]
    assert alt(THIS, "no", judged)["id"] == 3
    # 지원 불가일 때만 고른다
    assert alt(THIS, "need_info", judged) is None
    assert alt(THIS, "ok", judged) is None


def test_alt_skips_closed_and_self():
    # 마감이 지난 것(6-2절 목록에 섞인 담은 것)과 이 프로그램은 고르지 않는다(4-6절)
    judged = [
        prog([STATUS], "sch", "2026-10-15", id=1, closed=True),
        prog([STATUS], "sch", "2026-10-21", id=99),  # 보낸 값으로 따로 판정한 이 프로그램(4-4절)
        prog([STATUS], "sch", "2026-11-03", id=2),
    ]
    assert alt(THIS, "no", judged)["id"] == 2


def test_alt_basic_cond():
    # 같은 카테고리에 지원 가능이 없으면 status나 none 하나뿐인 지원 가능(자동 유학생 여부는 빼고 센다, DIFF-292)
    judged = [
        prog([HISTORY], "sch", "2026-10-21", id=1),
        prog([SEM, GRADE], "job", "2026-10-25", id=2),
        prog([STATUS], "job", "2026-11-03", id=3),
        prog([cond("none")], "club", "2026-10-30", id=4),
        prog([cond("course")], "club", "2026-10-21", id=5),  # course 하나뿐은 확인 필요라 고르지 않는다
        prog([SEM], "club", "2026-10-21", id=6),  # status·none이 아닌 하나
    ]
    assert alt(THIS, "no", judged)["id"] == 4
    assert alt(THIS, "no", judged[:2]) is None
    assert alt(THIS, "no", []) is None


def test_alt_deadline_order():
    # 시각이 없는 마감은 그날 끝, 마감을 모르는 것은 가장 늦다(DIFF-261)
    judged = [prog([STATUS], "sch", None, id=1), prog([STATUS], "sch", "2026-10-30", id=2)]
    judged.append(prog([STATUS], "sch", "2026-10-30T18:00", id=3))
    assert alt(THIS, "no", judged)["id"] == 3
    assert alt(THIS, "no", judged[:2])["id"] == 2
    assert alt(THIS, "no", judged[:1])["id"] == 1
    # 마감이 같으면 식별자 순
    judged = [prog([STATUS], "sch", "2026-10-30", id=5), prog([STATUS], "sch", "2026-10-30", id=4)]
    assert alt(THIS, "no", judged)["id"] == 4


def test_alt_no_category():
    # 카테고리를 못 정한 프로그램끼리는 같은 카테고리로 보지 않는다(AI가 정함)
    judged = [prog([SEM, GRADE], None, "2026-10-21", id=1), prog([STATUS], "job", "2026-11-03", id=2)]
    assert alt({"id": 99, "category": None}, "no", judged)["id"] == 2


EMPTY = {"department": None, "adm_year": None, "gpa": None, "credits": None, "langs": {}, "income": None}
GAIN_FIELDS = ["department", "adm_year", "gpa", "credits", "langs", "topik", "income"]


def test_gain_fields_always_present():
    assert gain([]) == {"by_field": dict.fromkeys(GAIN_FIELDS, 0), "unknown_total": 0}


def test_gain_counts():
    judged = [
        prog([GPA, INCOME], m=me(**EMPTY)),  # 두 칸이 비어도 unknown_total은 1
        prog([GPA, cond("gpa", {"min": 2.5, "scope": "cumulative"})], m=me(**EMPTY)),  # 같은 칸은 한 번
        prog([MAJOR, ADM], m=me(**EMPTY)),  # 학과·입학년도는 unknown_total에 들지 않는다
        prog([LANG, CREDITS], m=me(**EMPTY)),
        prog([GPA, HISTORY], m=me(**EMPTY)),  # 확인 필요가 있어도 센다
        prog([GPA, GRADE], m=me(**EMPTY, grade=4)),  # 다른 조건으로 이미 지원 불가(DIFF-293)
        prog([GPA], m=me(**EMPTY), nationality="intl_only"),  # 자동 유학생 여부로 이미 지원 불가
        prog([GPA], m=me(**EMPTY), closed=True),  # 마감이 지난 것(4-2절)
        prog([GPA, SEM]),  # 빈 칸이 없다
    ]
    got = gain(judged)
    assert got["by_field"] == {
        "department": 1, "adm_year": 1, "gpa": 3, "credits": 1, "langs": 1, "topik": 0, "income": 1,
    }
    assert got["unknown_total"] == 4
    assert list(got["by_field"]) == GAIN_FIELDS


def test_gain_skips_fields_not_used():
    # 유학생의 학점 3.0 이상·어학과 내국인의 TOPIK은 그 칸을 쓰지 않는다(4-7절, DIFF-293)
    intl = me(**INTL, gpa=None, langs={}, topik=None)
    gpa25 = cond("gpa", {"min": 2.5, "scope": "cumulative"})
    judged = [prog([GPA], m=intl), prog([LANG], m=intl), prog([gpa25], m=intl), prog([TOPIK], m=intl), prog([TOPIK])]
    got = gain(judged)
    assert (got["by_field"]["gpa"], got["by_field"]["langs"], got["by_field"]["topik"]) == (1, 0, 1)
    assert got["unknown_total"] == 2


def test_gain_before_consent_rule():
    # 동의 규칙의 판정을 쓰기 전 상태로 본다: 다른 조건이 미충족이면 정보 입력 필요여도 세지 않고,
    # 동의하지 않아 빈 값으로 본 칸은 값이 있어도 센다(4-7절)
    judged = [prog([GPA, GRADE], m=no_opt(grade=4)), prog([GPA], m=no_opt())]
    assert judged[0][1] == "need_info"
    got = gain(judged)
    assert (got["by_field"]["gpa"], got["unknown_total"]) == (1, 1)


# 문의 필요를 줄이는 판정(결정 2026-10-24-fewer-check-verdicts). 공지는 본문에 정보가 있고 AI가 글 전체를 읽었다.
BODY = {"nationality": "any", "notice_type": "모집", "read_all": True}


def body_rows(conds, m=None, place="본문", original=False, **facts):
    verdict, got = judge({**BODY, "conds": conds, **facts}, m or me(), original, place)
    return verdict, [(c["type"], s) for c, s in got]


def test_guide_notice_verdict():
    # 1번: '안내' 공지는 판정하지 않는다. 줄(칩)도 없다. 다만 공지가 정한 대상이 아닌 학생에게는 '지원 불가'와 걸린 조건 칩만
    # 보인다(10/25 사용자 정함, 결정 2026-10-25-guide-notice-not-eligible: 휴학생이 재학생 대상 이수 안내를 보는 경우)
    on_leave = me(academic_status="휴학")
    assert body_rows([STATUS], on_leave, notice_type="안내") == ("no", [("status", "fail")])
    assert body_rows([GRADE, HISTORY], me(grade=4), notice_type="안내") == ("no", [("grade", "fail")])  # 확인 필요 줄은 두지 않는다
    assert body_rows([], me(**INTL), notice_type="안내", nationality="local_only") == ("no", [("nationality", "fail")])
    assert body_rows([STATUS, HISTORY], me(), notice_type="안내") == ("guide", [])  # 걸리는 조건이 없으면 판정 없음
    assert body_rows([], notice_type="안내", place="이미지만", original=True) == ("guide", [])
    assert explain("guide", [], me()) == {"reason": None, "conds": [], "asks": []}


def test_no_conds_when_whole_body_read():
    # 2번: 본문을 다 읽었는데 조건이 없는 모집 공지
    assert body_rows([]) == ("no_conds", [("nationality", "pass")])
    assert body_rows([cond("not_cond")]) == ("no_conds", [("nationality", "pass")])  # 조건이 아닌 문장은 줄이 없다
    # 국적이 미충족이면 지원 불가, 국적을 모르면 지금처럼 확인 필요
    assert body_rows([], nationality="intl_only")[0] == "no"
    assert body_rows([], nationality="모름")[0] == "check"


@pytest.mark.parametrize(
    "place, facts, original",
    [
        ("이미지만", {}, False),  # 이미지·첨부에 기대는 글
        ("첨부만", {}, True),
        ("링크만", {}, False),
        ("본문", {"read_all": False}, False),  # 글이 길어 AI가 다 읽지 못함
        ("본문", {"read_all": None}, False),  # 표시가 없는 옛 추출
        (None, {}, False),  # 정보 위치를 넘기지 않음
    ],
)
def test_no_conds_needs_body_fully_read(place, facts, original):
    got = body_rows([], place=place, original=original, **facts)
    assert got[0] == "check"
    assert got[1][-1] == ("no_conds", "unknown")


def test_no_facts_still_check():
    # 추출에 실패한 글(facts 없음)은 본문이어도 지금처럼 확인 필요
    verdict_, got = judge(None, me(), False, "본문")
    assert (verdict_, [(c["type"], s) for c, s in got]) == ("check", [("no_conds", "unknown")])


def test_self_does_not_block():
    # 3번: self는 칩으로 보이되 판정을 막지 않는다
    assert cond_state(cond("self"), me()) == "self"
    assert body_rows([cond("self"), SEM]) == ("ok", [("nationality", "pass"), ("self", "self"), ("semesters", "pass")])
    assert body_rows([cond("self")])[0] == "ok"  # self만 있으면 조건이 있는 공지라 지원 가능
    assert body_rows([cond("self"), GRADE], me(grade=4))[0] == "no"
    assert body_rows([cond("self"), HISTORY])[0] == "check"


def test_always_passes_and_unresolved_still_unknown():
    # 3번: always는 충족, unresolved는 지금처럼 확인 필요
    assert cond_state(cond("always"), me()) == "pass"
    assert cond_state(cond("always"), me(**INTL)) == "pass"
    assert body_rows([cond("always")])[0] == "ok"
    assert body_rows([cond("always"), cond("unresolved")])[0] == "check"


@pytest.mark.parametrize(
    "text, state",
    [
        ("학부생만 지원 가능", "pass"),
        ("학사과정 재학생", "pass"),
        ("대학원생만", "unknown"),  # 대학원만 받는 조건은 지원 불가가 아니라 확인 필요
        ("학부·대학원 재학생", "unknown"),
        ("2026학년도 2학기 학부 재학생 (휴학생, 수료생, 대학원생 신청불가)", "pass"),  # 대학원생을 빼는 말(11/5: 12574)
        ("학부생(대학원생 제외)", "pass"),
        ("원문 문구", "unknown"),
        ("", "unknown"),
    ],
)
def test_course_undergraduate_passes(text, state):
    # 4번: 과정 '학부'는 충족(konnect 재학생은 모두 학부생)
    assert cond_state({"type": "course", "text": text, "value": None}, me()) == state


def test_new_chips():
    m = me()
    self_chip = _chip_of(cond("self"), "self", m)
    assert self_chip == {"label": "원문 문구", "state": "self", "tone": "any", "tip": "본인이 해당하는지 직접 확인해 주세요"}
    always_chip = _chip_of(cond("always"), "pass", m)
    assert (always_chip["state"], always_chip["tip"]) == ("pass", "국민대 학부 재학생은 해당돼요")
    course_chip = _chip_of({"type": "course", "text": "학부생만", "value": None}, "pass", m)
    assert (course_chip["label"], course_chip["tip"]) == ("학부생만", "국민대 학부 재학생은 해당돼요")


def _chip_of(c, state, m):
    return explain("ok", [(c, state)], m)["conds"][0]


def test_guide_notice_applies():
    # '안내' 공지의 조건을 모두 충족하면 '나에게 해당'(applies, 10/25 사용자: 8차 학기 이상 대상인 졸업사정 안내를 4학년이 보는 경우).
    # 모르는 조건·직접 확인할 조건이 하나라도 있거나 조건이 없으면 지금처럼 판정 없음
    eighth = cond("semesters", {"min": 7})
    assert body_rows([eighth], me(semesters_done=7), notice_type="안내") == ("applies", [("nationality", "pass"), ("semesters", "pass")])
    assert body_rows([eighth, HISTORY], me(semesters_done=7), notice_type="안내")[0] == "guide"
    assert body_rows([eighth, cond("self")], me(semesters_done=7), notice_type="안내")[0] == "guide"
    assert body_rows([], notice_type="안내")[0] == "guide"
    assert body_rows([eighth], me(semesters_done=3), notice_type="안내")[0] == "no"  # 대상이 아니면 지금처럼 지원 불가
    assert explain("applies", [({"type": "nationality", "value": "any"}, "pass"), (eighth, "pass")], me(semesters_done=7))["reason"] is None
def test_graduation_cond(fake_clock):
    # 졸업 시기 조건(10/25 사용자): 8학기에 졸업한다고 보고 졸업 예정 달을 계산한다. 지금(2026-10-26)은 2학기라 이번 학기는 2027년 2월에 끝난다.
    # 기준 달까지 졸업하면 충족, 6개월 넘게 늦으면 미충족, 그 사이는 조기졸업이 있을 수 있어 확인 필요다
    feb, aug, now = cond("graduation", {"by": "2027-02"}), cond("graduation", {"by": "2027-08"}), cond("graduation", {"by": None})
    cases = [
        (feb, me(semesters_done=7), "pass"),  # 4학년 2학기 재학 → 2027년 2월 졸업
        (feb, me(semesters_done=3), "fail"),  # 2학년 재학 → 2029년 2월
        (feb, me(semesters_done=3, academic_status="휴학"), "fail"),  # 휴학이면 다음 학기부터 센다 → 2029년 8월
        (feb, me(semesters_done=6, academic_status="졸업예정"), "pass"),  # 졸업예정은 이번 학기에 졸업
        (aug, me(semesters_done=6), "pass"),  # 2027년 8월
        (aug, me(semesters_done=5), "unknown"),  # 2028년 2월: 6개월 늦음
        (aug, me(semesters_done=3), "fail"),
        (now, me(semesters_done=7), "unknown"),  # 날짜 없는 '대졸'은 이번 학기에 졸업하는 학생도 직접 확인
        (now, me(semesters_done=6), "unknown"),
        (now, me(semesters_done=3), "fail"),
        (feb, me(semesters_done=None), "unknown"),
        (cond("graduation", {"by": "2월"}), me(semesters_done=7), "unknown"),  # 모양이 아니면 확인 필요
    ]
    assert [cond_state(c, m) for c, m, _ in cases] == [want for _, _, want in cases]


def test_graduation_chip(fake_clock):
    # 미충족 설명은 계산한 졸업 예정 달과 원문 문구다
    c = {"type": "graduation", "text": "2027년 2월 졸업예정자", "label": "2027년 2월 졸업예정", "value": {"by": "2027-02"}}
    facts = {"notice_type": "모집", "nationality": "any", "conds": [c]}
    student = me(semesters_done=3)
    verdict, rows = judge(facts, student, False, "본문")
    got = explain(verdict, rows, student)
    assert verdict == "no"
    assert got["reason"] == "나의 졸업 예정 2029년 2월(8학기 기준) · 2027년 2월 졸업예정자 대상"
