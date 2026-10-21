# 내 정보 값 검사(server.md S13, account 4-5·4-6·6-7·10절). DB 없이 validate_patch만 부른다.
# 가짜 시계는 2026-10-26이라 '올해'는 2026이다.
import pytest
from fastapi import Body, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

from konnect.account.profile import validate_patch

pytestmark = pytest.mark.usefixtures("fake_clock")


def student_me(opt_info=True, **student):
    """저장된 재학생의 내 정보(GET /api/me 모양, 6-5절)."""
    s = {
        "is_intl": False, "academic_status": "재학", "grad_plan": None, "semesters_done": 4, "grade": 3,
        "adm_year": 2023, "gpa": None, "credits": None, "langs": {}, "topik": None, "income": None,
        "scholarships": [], "interests": ["job", "intl"], "purposes": [],
    }
    s.update(student)
    return {
        "id": 1, "role": "student", "name": "홍길동", "department": "경영정보학부", "consents": {"opt_info": opt_info},
        "notify_deadline": True, "student": s, "alumni": None,
    }


def refused(me, sent):
    """403이면 (상태, detail)."""
    with pytest.raises(HTTPException) as e:
        validate_patch(me, sent)
    return e.value.status_code, e.value.detail


def invalid(me, sent):
    """422면 FastAPI 기본 모양의 오류 목록."""
    with pytest.raises(RequestValidationError) as e:
        validate_patch(me, sent)
    return e.value.errors()


def test_all_student_fields_in_range():
    sent = {
        "name": " 홍길동 ", "department": "경영학부", "is_intl": False, "academic_status": "졸업예정",
        "grad_plan": {"year": 2029, "term": 8}, "semesters_done": 8, "adm_year": 2026, "gpa": 4.5, "credits": 30,
        "langs": {"TOEIC": "990", "TOEFL iBT": "0", "IELTS": "9.0", "TOEIC Speaking": "200", "OPIc": "AL"},
        "topik": 0, "income": 10, "scholarships": ["국가장학금", "외부 장학금"], "interests": ["sch", "intl"],
        "purposes": ["전공 심화"], "notify_deadline": False,
    }
    assert validate_patch(student_me(), sent) == {**sent, "name": "홍길동"}


def test_only_sent_fields():
    assert validate_patch(student_me(), {"notify_deadline": False}) == {"notify_deadline": False}
    assert validate_patch(student_me(), {"gpa": 4, "income": None}) == {"gpa": 4.0, "income": None}


@pytest.mark.parametrize(("field", "value"), [
    # 10절
    ("gpa", 4.6), ("semesters_done", 9), ("income", 11), ("department", "없는학과"),
    # 4-6절 표의 범위
    ("gpa", 3.555), ("gpa", -0.1), ("gpa", float("nan")), ("semesters_done", -1), ("income", 0), ("credits", 31),
    ("topik", 7), ("topik", -1), ("adm_year", 1989), ("adm_year", 2027), ("academic_status", "수료"),
    ("grad_plan", {"year": 2025, "term": 2}), ("grad_plan", {"year": 2030, "term": 2}),
    ("grad_plan", {"year": 2027, "term": 3}), ("grad_plan", {"year": 2027, "term": 2, "x": 1}),
    ("name", ""), ("name", "   "), ("name", "가" * 21), ("name", "홍\x00길동"), ("name", "홍\n길동"),
    ("name", "\u200b"), ("name", "홍\u202e길동"), ("name", "홍\x85길동"), ("name", "홍\u2028길동"),
    # 자료형은 바꿔 주지 않는다
    ("is_intl", 1), ("semesters_done", "3"), ("semesters_done", 3.0), ("notify_deadline", "true"),
    # 빈 이름처럼 보이는 글자(한글 채움 문자 등)
    *[("name", chr(c)) for c in (0x3164, 0x115F, 0x1160, 0xFFA0, 0x034F, 0x2800)], ("name", "홍" + chr(0x3164) + "길동"),
    # 필수는 비울 수 없다(학과는 3-8절 '모두 필수')
    ("name", None), ("department", None), ("is_intl", None), ("academic_status", None), ("semesters_done", None), ("adm_year", None),
    ("notify_deadline", None),
    # 비울 때 목록은 [], langs는 {}다
    ("langs", None), ("interests", None),
    # 어학 점수
    ("langs", {"TOEIC": "9"}), ("langs", {"TOEIC": "991"}), ("langs", {"TOEIC": 850}), ("langs", {"TOEIC": "0850"}),
    ("langs", {"TOEFL iBT": "121"}), ("langs", {"TOEIC Speaking": "201"}), ("langs", {"IELTS": "3.5"}),
    ("langs", {"IELTS": "6.3"}), ("langs", {"IELTS": "7"}), ("langs", {"IELTS": "9.5"}), ("langs", {"OPIc": "IM4"}),
    ("langs", {"HSK": "5"}),
    # 목록 칸
    ("scholarships", ["국가장학금", "국가장학금"]), ("scholarships", ["교외 장학금"]), ("purposes", ["없는 목적"]),
    ("interests", ["job", "job"]), ("interests", ["club", "없는 분야"]),
])
def test_out_of_range_is_422(field, value):
    me = student_me(academic_status="졸업예정", grad_plan={"year": 2027, "term": 2})
    errors = invalid(me, {field: value})
    assert errors and errors[0]["loc"][:2] == ("body", field)


def test_422_is_fastapi_default_shape():
    app = FastAPI()

    @app.patch("/me")
    def patch(body: dict = Body()):
        return validate_patch(student_me(), body)

    r = TestClient(app).patch("/me", json={"gpa": 4.6})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "gpa"]


@pytest.mark.parametrize("field", ["grad_year", "grad_term", "career", "role", "grade", "consents", "foo"])
def test_field_not_for_student_is_403(field):
    assert refused(student_me(), {"name": "홍길동", field: None}) == (403, {"code": "not_allowed", "field": field})


@pytest.mark.parametrize(("field", "value"), [
    ("gpa", 3.0), ("credits", 18), ("langs", {"TOEIC": "850"}), ("topik", 0), ("income", 3),
    ("scholarships", ["국가장학금"]),
])
def test_opt_info_value_without_consent_is_403(field, value):
    assert refused(student_me(opt_info=False), {field: value}) == (403, {"code": "consent_required", "consent": "opt_info"})


def test_empty_opt_info_values_without_consent_are_accepted():
    sent = {"gpa": None, "credits": None, "langs": {}, "topik": None, "income": None, "scholarships": [],
            "interests": ["job"]}
    assert validate_patch(student_me(opt_info=False), sent) == sent


def test_grad_plan_cleared_unless_graduating():
    me = student_me(academic_status="졸업예정", grad_plan={"year": 2027, "term": 2})
    assert validate_patch(me, {"academic_status": "재학"}) == {"academic_status": "재학", "grad_plan": None}
    assert validate_patch(student_me(), {"grad_plan": {"year": 2027, "term": 2}}) == {"grad_plan": None}
    assert validate_patch(me, {"academic_status": "졸업예정"}) == {"academic_status": "졸업예정"}
    sent = {"academic_status": "졸업예정", "grad_plan": {"year": 2027, "term": 8}}
    assert validate_patch(student_me(), sent) == sent


def test_graduating_needs_grad_plan():
    assert invalid(student_me(), {"academic_status": "졸업예정"})
    assert invalid(student_me(academic_status="졸업예정", grad_plan={"year": 2027, "term": 2}), {"grad_plan": None})


def test_changing_is_intl_drops_interests_of_old_status():
    # 10절: 유학생으로 바꾸면 intl이 빠진다. 어학·TOPIK은 건드리지 않는다.
    me = student_me(langs={"TOEIC": "850"}, topik=3)
    assert validate_patch(me, {"is_intl": True}) == {"is_intl": True, "interests": ["job"]}
    me = student_me(is_intl=True, interests=["kor", "sch"])
    assert validate_patch(me, {"is_intl": False}) == {"is_intl": False, "interests": ["sch"]}


def test_interests_checked_against_new_status():
    assert invalid(student_me(), {"interests": ["kor"]})
    assert invalid(student_me(is_intl=True), {"interests": ["intl"]})
    assert invalid(student_me(), {"is_intl": True, "interests": ["intl"]})
    sent = {"is_intl": True, "interests": ["kor"]}
    assert validate_patch(student_me(), sent) == sent


def test_grad_plan_term_is_int():
    me = student_me(academic_status="졸업예정", grad_plan={"year": 2027, "term": 2})
    assert invalid(me, {"grad_plan": {"year": 2027, "term": 2.0}})[0]["loc"][:3] == ("body", "grad_plan", "term")


def alumni_me(opt_career=True, alumni_share=True, **alumni):
    """저장된 졸업생의 내 정보(GET /api/me 모양, 6-5절)."""
    a = {"adm_year": 2015, "grad_year": 2021, "grad_term": 2, "career": None}
    a.update(alumni)
    return {
        "id": 2, "role": "alumni", "name": "김선배", "department": "경영정보학부",
        "consents": {"opt_career": opt_career, "alumni_share": alumni_share}, "notify_deadline": None,
        "student": None, "alumni": a,
    }


NO_PART = {"industry": None, "industry_etc": None, "jobs": [], "job_etc": None}


def career(**kw):
    """경력 7칸(6-6절 요청 예). 처음은 '취업 준비 중'이다."""
    return {"status": "취업 준비 중", **NO_PART, "years": None, "prev": None, **kw}


WORKING = career(status="재직 중", industry="금융", jobs=["기획"])


def test_all_alumni_fields_in_range():
    sent = {
        "name": "김선배", "adm_year": 2025, "grad_year": 2026, "grad_term": 8,
        "career": career(
            status="창업 또는 프리랜서", industry="기타", industry_etc=" 농업 ", jobs=["데이터", "기타"], job_etc="연구",
            years="8년 차 이상", prev={"industry": "IT·플랫폼", "industry_etc": None, "jobs": ["개발"], "job_etc": None},
        ),
    }
    out = validate_patch(alumni_me(grad_year=None), sent)
    assert out == {**sent, "career": {**sent["career"], "industry_etc": "농업"}}


def test_alumni_career_shapes_accepted():
    for c in (career(), career(status=None, prev={**NO_PART, "industry": "금융"}), WORKING, career(status="기타")):
        assert validate_patch(alumni_me(), {"career": c}) == {"career": c}


@pytest.mark.parametrize(("field", "value"), [
    # 10절: 졸업생 입학년도 올해
    ("adm_year", 2026), ("adm_year", 1979), ("grad_year", 2027), ("grad_year", 1980), ("grad_year", 0), ("grad_term", 3),
    # 필수는 비울 수 없다. 졸업 달은 처음부터 2다
    ("name", None), ("adm_year", None), ("grad_year", None), ("grad_term", None), ("name", "홍\u202e길동"),
    # 자료형은 바꿔 주지 않는다
    ("adm_year", "2015"), ("grad_term", 2.0), ("career", "재직 중"),
    # 목록에 없는 값
    ("career", career(status="은퇴")), ("career", {**WORKING, "industry": "농업"}), ("career", {**WORKING, "jobs": ["회계"]}),
    ("career", {**WORKING, "years": "10년 차"}),
    # 직무는 0~2개, 같은 값 두 번 안 됨
    ("career", {**WORKING, "jobs": ["기획", "데이터", "개발"]}), ("career", {**WORKING, "jobs": ["기획", "기획"]}),
    # 일하지 않으면 업종·직무·연차가 없다
    ("career", career(industry="금융")), ("career", career(jobs=["기획"])), ("career", career(years="1~3년 차")),
    ("career", career(status=None, industry="금융", prev=NO_PART)),
    # '기타'면 _etc 1~30자, 아니면 _etc가 없다
    ("career", {**WORKING, "industry": "기타"}), ("career", {**WORKING, "industry": "기타", "industry_etc": "   "}),
    ("career", {**WORKING, "industry": "기타", "industry_etc": "가" * 31}),
    ("career", {**WORKING, "industry": "기타", "industry_etc": "\u200b"}),
    ("career", {**WORKING, "industry": "기타", "industry_etc": chr(0x3164)}),
    ("career", {**WORKING, "jobs": ["기타"], "job_etc": None}), ("career", {**WORKING, "industry_etc": "농업"}),
    ("career", {**WORKING, "job_etc": "연구"}),
    ("career", career(prev={**NO_PART, "industry": "기타"})), ("career", career(prev={**NO_PART, "job_etc": "연구"})),
    # 7칸을 모두 보낸다. 모르는 칸은 422
    ("career", {k: v for k, v in WORKING.items() if k != "prev"}), ("career", {**WORKING, "x": 1}),
    ("career", career(prev={"industry": None, "jobs": []})),
])
def test_alumni_out_of_range_is_422(field, value):
    errors = invalid(alumni_me(), {field: value})
    assert errors and errors[0]["loc"][:2] == ("body", field)


@pytest.mark.parametrize("text", [chr(0xFE0F), chr(0xFE00), chr(0x16FE4), chr(0x0300) + "가"])
def test_text_starting_with_combining_mark_is_422(text):
    # 결합 문자로 시작하면 앞 글자에 붙거나 빈 칸처럼 보인다
    assert invalid(alumni_me(), {"name": text})[0]["loc"] == ("body", "name")
    c = {**WORKING, "industry": "기타", "industry_etc": text}
    assert invalid(alumni_me(), {"career": c})[0]["loc"] == ("body", "career", "industry_etc")


def test_combining_marks_inside_text_accepted():
    assert validate_patch(alumni_me(), {"name": "नमस्ते"}) == {"name": "नमस्ते"}  # 힌디어, 가운데에 결합 문자


def test_grad_year_after_adm_year_with_saved():
    assert invalid(alumni_me(), {"grad_year": 2015})[0]["loc"] == ("body",)  # 저장된 입학년도 2015
    assert invalid(alumni_me(), {"adm_year": 2021})  # 저장된 졸업 연도 2021
    assert invalid(alumni_me(), {"adm_year": 2021, "grad_year": 2021})
    assert invalid(alumni_me(adm_year=None, grad_year=None), {"grad_year": -5})  # 온보딩 전
    assert validate_patch(alumni_me(), {"adm_year": 2020}) == {"adm_year": 2020}
    sent = {"adm_year": 2022, "grad_year": 2025}
    assert validate_patch(alumni_me(), sent) == sent


@pytest.mark.parametrize("field", ["department", "notify_deadline", "is_intl", "gpa", "student", "consents", "foo"])
def test_field_not_for_alumni_is_403(field):
    # 10절: 졸업생 department 변경은 403
    assert refused(alumni_me(), {"name": "김선배", field: None}) == (403, {"code": "not_allowed", "field": field})


def test_career_without_opt_career_is_403():
    me = alumni_me(opt_career=False, alumni_share=False)
    assert refused(me, {"career": career()}) == (403, {"code": "consent_required", "consent": "opt_career"})
    assert refused(me, {"career": {**WORKING, "years": "1~3년 차"}})[1]["consent"] == "opt_career"


PREV = {**NO_PART, "jobs": ["기획"]}


@pytest.mark.parametrize("c", [{**WORKING, "years": "1~3년 차"}, career(prev=PREV), career(status=None, prev=PREV)])
def test_years_or_prev_without_alumni_share_is_403(c):
    # 10절: alumni_share 없이 career.years는 403
    assert refused(alumni_me(alumni_share=False), {"career": c}) == (403, {"code": "consent_required", "consent": "alumni_share"})


def test_empty_career_is_null_without_consent():
    me = alumni_me(opt_career=False, alumni_share=False)
    assert validate_patch(me, {"career": None}) == {"career": None}
    assert validate_patch(me, {"career": career(status=None)}) == {"career": None}
    # 칸이 모두 빈 이전 경력('+ 이전 경력 추가'만 누름)도 빈 값이다
    assert validate_patch(me, {"career": career(status=None, prev=NO_PART)}) == {"career": None}
    me = alumni_me(alumni_share=False)
    assert validate_patch(me, {"career": WORKING}) == {"career": WORKING}
    assert validate_patch(me, {"career": {**WORKING, "prev": NO_PART}}) == {"career": WORKING}


# 목록·dict가 길면 잘못된 항목마다 422 오류가 하나씩 생겨 응답이 수십 MB가 된다(S14 보안 리뷰). 오류 하나로 멈춘다.
@pytest.mark.parametrize("field", ["scholarships", "interests", "purposes"])
def test_long_list_is_one_error(field):
    assert len(invalid(student_me(), {field: ["x"] * 1000})) == 1


def test_many_langs_is_one_error():
    assert len(invalid(student_me(), {"langs": {f"k{i}": "" for i in range(1000)}})) == 1


def test_long_jobs_is_one_error():
    assert len(invalid(alumni_me(), {"career": WORKING | {"jobs": ["x"] * 1000}})) == 1


MANY = {f"k{i}": 1 for i in range(1000)}


@pytest.mark.parametrize(("me", "sent"), [
    (student_me(), {"grad_plan": {"year": 2027, "term": 2, **MANY}}),
    (alumni_me(), {"career": WORKING | MANY}),
    (alumni_me(), {"career": WORKING | {"prev": NO_PART | MANY}}),
])
def test_many_unknown_keys_inside_is_one_error(me, sent):
    assert len(invalid(me, sent)) == 1
