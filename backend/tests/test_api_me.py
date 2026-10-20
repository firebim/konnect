"""내 정보 읽기와 학과 목록(server.md S10, account 명세 4-6·6-5·6-11·8·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다(로그인 시험은 S9의 test_account_session.py).
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from test_tables_account import AT, add_user

from konnect.account.profile import grade, public_profile
from konnect.account.session import current_user
from konnect.api.main import app
from konnect.core.clock import KST
from konnect.core.departments import DEPARTMENTS
from konnect.core.tables.account import consents, login_codes, sessions

NOV6 = datetime(2026, 11, 6, tzinfo=KST)
STUDENT = {
    "name": "홍길동", "department": "경영정보학부", "onboarded_at": AT, "academic_status": "졸업예정",
    "grad_plan_year": 2027, "grad_plan_term": 2, "semesters_done": 6, "adm_year": 2023, "gpa": 3.52, "credits": 18,
    "langs": {"TOEIC": "850", "OPIc": "IM2"}, "income": 3, "scholarships": ["국가장학금"], "interests": ["job", "club"],
    "purposes": ["진로 탐색", "프로젝트 경험"],
}
PREV = {"industry": "금융", "industry_etc": None, "jobs": ["마케팅"], "job_etc": None}
CAREER = {
    "status": "재직 중", "industry": "IT·플랫폼", "industry_etc": None, "jobs": ["기획", "데이터"], "job_etc": None,
    "years": "4~7년 차", "prev": PREV,
}
ALUMNI = {
    "role": "alumni", "name": "김선배", "department": "경영정보학부", "onboarded_at": AT, "adm_year": 2015,
    "alum_grad_year": 2021, "alum_grad_term": 2, "career": CAREER,
}
ME = {"photo_url": None, "onboarded": True, "alumni_share_reask": False, "features": {"photo": False, "delete_reviews": False}}


@pytest.fixture
def login(client, monkeypatch):
    """login(사람 번호) 뒤의 요청은 그 사람이 보낸 것이다."""
    return lambda uid: monkeypatch.setitem(app.dependency_overrides, current_user, lambda: uid)


def agree(conn, uid, kind, agreed=True):
    conn.execute(consents.insert().values(user_id=uid, kind=kind, agreed=agreed, at=AT))


def get_me(client, login, uid):
    login(uid)
    r = client.get("/api/me")
    assert r.status_code == 200
    return r.json()


def test_student(conn, client, login, fake_clock):
    uid = add_user(conn, email="s10metest01@gmail.com", **STUDENT)
    agree(conn, uid, "opt_info")
    assert get_me(client, login, uid) == ME | {
        "id": uid, "role": "student", "name": "홍길동", "department": "경영정보학부",
        "consents": {"opt_info": True}, "notify_deadline": True,
        "student": {
            "is_intl": False, "academic_status": "졸업예정", "grad_plan": {"year": 2027, "term": 2}, "semesters_done": 6,
            "grade": 4, "adm_year": 2023, "gpa": 3.52, "credits": 18, "langs": {"TOEIC": "850", "OPIc": "IM2"},
            "topik": None, "income": 3, "scholarships": ["국가장학금"], "interests": ["job", "club"],
            "purposes": ["진로 탐색", "프로젝트 경험"],
        },
        "alumni": None,
    }


def test_opt_info_withdrawn_hides_six_fields(conn, client, login, fake_clock):
    uid = add_user(conn, email="s10metest01@gmail.com", **STUDENT, topik=3)
    other = add_user(conn, email="s10metest02@gmail.com")
    agree(conn, uid, "opt_info")
    agree(conn, other, "opt_info")
    agree(conn, uid, "opt_info", False)  # kind마다 마지막 줄이 지금 상태다
    me = get_me(client, login, uid)
    assert me["consents"] == {"opt_info": False}
    student = me["student"]
    assert [student[f] for f in ("gpa", "credits", "langs", "topik", "income", "scholarships")] == [None, None, {}, None, None, []]
    assert student["interests"] == ["job", "club"]  # 동의와 관계없는 칸은 그대로다


def test_before_onboarding(conn, client, login, fake_clock):
    uid = add_user(conn, email="s10metest01@gmail.com")
    me = get_me(client, login, uid)
    assert (me["name"], me["onboarded"], me["consents"]) == (None, False, {"opt_info": False})
    assert me["student"] == {
        "is_intl": False, "academic_status": None, "grad_plan": None, "semesters_done": None, "grade": None,
        "adm_year": None, "gpa": None, "credits": None, "langs": {}, "topik": None, "income": None,
        "scholarships": [], "interests": [], "purposes": [],
    }


def test_alumni(conn, client, login, fake_clock):
    uid = add_user(conn, email="s10metest01@gmail.com", **ALUMNI)
    agree(conn, uid, "opt_career")
    assert get_me(client, login, uid) == ME | {
        "id": uid, "role": "alumni", "name": "김선배", "department": "경영정보학부",
        "consents": {"opt_career": True, "alumni_share": False}, "notify_deadline": None, "student": None,
        # 연차·이전 경력은 alumni_share에도 동의해야 보인다(4-5절)
        "alumni": {"adm_year": 2015, "grad_year": 2021, "grad_term": 2, "career": CAREER | {"years": None, "prev": None}},
    }


def test_alumni_share_shows_years_and_prev(conn, client, login, fake_clock):
    uid = add_user(conn, email="s10metest01@gmail.com", **ALUMNI)
    agree(conn, uid, "opt_career")
    agree(conn, uid, "alumni_share")
    me = get_me(client, login, uid)
    assert me["consents"] == {"opt_career": True, "alumni_share": True}
    assert me["alumni"]["career"] == CAREER


def test_career_hidden_without_consent(conn, client, login, fake_clock):
    uid = add_user(conn, email="s10metest01@gmail.com", **ALUMNI)
    assert get_me(client, login, uid)["alumni"]["career"] is None
    agree(conn, uid, "alumni_share")  # 동문 정보 제공만으로는 경력이 보이지 않는다
    assert get_me(client, login, uid)["alumni"]["career"] is None
    # 이전 경력만 있는 경력은 alumni_share가 없으면 남는 것이 없어 null이다
    only_prev = {"status": None, "industry": None, "industry_etc": None, "jobs": [], "job_etc": None, "years": None, "prev": PREV}
    other = add_user(conn, email="s10metest02@gmail.com", **ALUMNI | {"career": only_prev})
    agree(conn, other, "opt_career")
    assert get_me(client, login, other)["alumni"]["career"] is None


@pytest.mark.parametrize("done, want", [(0, 1), (1, 1), (2, 2), (3, 2), (4, 3), (5, 3), (6, 4), (7, 4), (8, 4)])
def test_grade(done, want):
    assert grade(done) == want


def test_grade_follows_semesters(conn, client, login, fake_clock):
    uid = add_user(conn, email="s10metest01@gmail.com", **STUDENT | {"semesters_done": 3})
    assert get_me(client, login, uid)["student"]["grade"] == 2


def test_features_from_nov6(conn, client, login, fake_clock):
    uid = add_user(conn, email="s10metest01@gmail.com")
    fake_clock.now = NOV6 - timedelta(seconds=1)
    assert get_me(client, login, uid)["features"] == {"photo": False, "delete_reviews": False}
    fake_clock.now = NOV6
    assert get_me(client, login, uid)["features"] == {"photo": True, "delete_reviews": True}


def test_drops_expired_codes_and_sessions_even_when_logged_out(conn, client, fake_clock, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    uid = add_user(conn, email="s10metest01@gmail.com")
    now = fake_clock.now
    conn.execute(login_codes.insert().values(
        email_key="0" * 64, code_hash="1" * 64, code_expires_at=now - timedelta(minutes=1),
        sent_at=now - timedelta(minutes=11), wrong_count=0,
    ))
    conn.execute(sessions.insert().values(token_hash="old", user_id=uid, max_expires_at=now - timedelta(seconds=1)))
    r = client.get("/api/me")  # 스플래시의 로그아웃 상태 요청도 '올 때마다 먼저 지운다'(4-2절)
    assert r.status_code == 401
    # 개발 DB를 여러 세션이 같이 쓰므로 이 시험이 넣은 줄만 본다
    assert conn.execute(select(login_codes).where(login_codes.c.email_key == "0" * 64)).all() == []
    assert conn.execute(select(sessions).where(sessions.c.token_hash == "old")).all() == []


def test_missing_user_is_401(client, login, fake_clock):
    login(2**62)  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
    r = client.get("/api/me")
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


def test_departments(client, login):
    login(1)
    r = client.get("/api/departments")
    assert r.status_code == 200
    assert [d["college"] for d in r.json()] == list(DEPARTMENTS)
    assert {"college": "경영대학", "departments": ["경영학부", "경영정보학부", "AI빅데이터융합경영학과", "기업경영학부", "회계세무학과"]} in r.json()


def test_response_models_in_openapi():
    # gen:api가 /openapi.json으로 types.ts를 만든다(base 6-3절). 응답 모양이 빈 schema면 형이 unknown이 된다.
    paths = app.openapi()["paths"]
    ok = lambda p: paths[p]["get"]["responses"]["200"]["content"]["application/json"]["schema"]  # noqa: E731
    assert ok("/api/me") == {"$ref": "#/components/schemas/Me"}
    assert ok("/api/departments")["items"] == {"$ref": "#/components/schemas/College"}


def test_public_profile_shows_only_public_fields(conn, fake_clock):
    s = add_user(conn, email="s10metest01@gmail.com", **STUDENT)
    a = add_user(conn, email="s10metest02@gmail.com", **ALUMNI)
    for uid, kind in ((s, "opt_info"), (a, "opt_career"), (a, "alumni_share")):
        agree(conn, uid, kind)
    got = public_profile(conn, [s, a, 2**62])  # 없는 사람은 빠진다
    assert got == {
        s: {"id": s, "name": "홍길동", "role": "student", "department": "경영정보학부", "adm_year": 2023, "photo_url": None, "career_line": None},
        a: {"id": a, "name": "김선배", "role": "alumni", "department": "경영정보학부", "adm_year": 2015, "photo_url": None, "career_line": None},
    }
    fake_clock.now = NOV6  # 경력 한 줄은 2026-11-06부터, 연차·이전 경력은 넣지 않는다
    assert public_profile(conn, [s, a])[a]["career_line"] == "재직 중 · IT·플랫폼 · 기획·데이터"


@pytest.mark.parametrize("career, line", [
    (CAREER | {"industry": "기타", "industry_etc": "핀테크", "jobs": ["기타"], "job_etc": "리서치"}, "재직 중 · 핀테크 · 리서치"),
    ({"status": "취업 준비 중", "industry": None, "industry_etc": None, "jobs": [], "job_etc": None, "years": None, "prev": PREV}, "취업 준비 중"),
    (CAREER | {"status": None, "industry": None, "jobs": [], "years": None}, None),
])
def test_career_line(conn, fake_clock, career, line):
    fake_clock.now = NOV6
    uid = add_user(conn, email="s10metest01@gmail.com", **ALUMNI | {"career": career})
    agree(conn, uid, "opt_career")
    assert public_profile(conn, [uid])[uid]["career_line"] == line


def test_career_line_needs_opt_career(conn, fake_clock):
    fake_clock.now = NOV6
    uid = add_user(conn, email="s10metest01@gmail.com", **ALUMNI)
    agree(conn, uid, "opt_career")
    agree(conn, uid, "opt_career", False)
    other = add_user(conn, email="s10metest02@gmail.com", **ALUMNI)
    agree(conn, other, "opt_career")  # 같이 받은 다른 사람의 동의가 섞이지 않는다
    got = public_profile(conn, [uid, other])
    assert (got[uid]["career_line"], got[other]["career_line"]) == (None, "재직 중 · IT·플랫폼 · 기획·데이터")
