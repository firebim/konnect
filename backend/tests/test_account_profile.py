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
