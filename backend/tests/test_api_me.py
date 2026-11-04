"""내 정보 읽기·바꾸기, 동의하기·거두기, 학과 목록과 프로필 사진(server.md S10·S14·S16·S36, account 명세 4-5·4-6·6-5·6-7·6-8·6-10·6-11·8·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다(로그인 시험은 S9의 test_account_session.py). 값 검사 자체의 시험은 S13의 test_account_profile.py다.
"""

import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import event, select
from test_tables_account import AT, add_user

from konnect.account.delete import delete_user
from konnect.account.profile import grade, public_profile
from konnect.account.session import current_user
from konnect.api.deps import Conn
from konnect.api.main import app
from konnect.core.clock import KST
from konnect.core.departments import DEPARTMENTS
from konnect.core.tables.account import consents, login_codes, sessions, users
from konnect.core.tables.community import referrals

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
ME = {
    "photo_url": None, "onboarded": True, "alumni_share_reask": False, "features": {"photo": False, "delete_reviews": False},
    "society": None, "intro": None, "wish": None,
}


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
    s = add_user(conn, email="s10metest01@gmail.com", **STUDENT, society="ITIS", intro="소개", wish="진로")
    a = add_user(conn, email="s10metest02@gmail.com", **ALUMNI)
    for uid, kind in ((s, "opt_info"), (a, "opt_career"), (a, "alumni_share")):
        agree(conn, uid, kind)
    got = public_profile(conn, [s, a, 2**62])  # 없는 사람은 빠진다
    assert got == {
        s: {
            "id": s, "name": "홍길동", "role": "student", "department": "경영정보학부", "adm_year": 2023, "photo_url": None, "career_line": None,
            "society": "ITIS", "intro": "소개", "wish": "진로",  # 프로필 카드에 보인다(v2-1106 3-1절, 6절)
        },
        a: {
            "id": a, "name": "김선배", "role": "alumni", "department": "경영정보학부", "adm_year": 2015, "photo_url": None, "career_line": None,
            "society": None, "intro": None, "wish": None,
        },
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


def patch_me(client, body, status=200):
    me_id = app.dependency_overrides[current_user]()  # login(uid)가 정한 사람의 번호
    r = client.patch("/api/me", json={"me_id": me_id} | body)
    assert r.status_code == status, r.text
    return r.json()


def test_patch_changes_only_sent_fields(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)
    agree(conn, uid, "opt_info")
    before = get_me(client, login, uid)
    got = patch_me(client, {"interests": ["job", "intl"], "purposes": ["해외 경험"]})
    assert got == before | {"student": before["student"] | {"interests": ["job", "intl"], "purposes": ["해외 경험"]}}
    assert get_me(client, login, uid) == got  # 저장됐다


def test_patch_clears_optional_fields(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT, topik=3)
    agree(conn, uid, "opt_info")
    login(uid)
    fields = ("gpa", "credits", "langs", "topik", "income", "scholarships", "purposes")
    got = patch_me(client, {"gpa": None, "credits": None, "langs": {}, "topik": None, "income": None, "scholarships": [], "purposes": []})
    assert [got["student"][f] for f in fields] == [None, None, {}, None, None, [], []]
    assert get_me(client, login, uid) == got


def test_patch_notify_deadline(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)
    login(uid)
    assert patch_me(client, {"notify_deadline": False})["notify_deadline"] is False
    assert get_me(client, login, uid)["notify_deadline"] is False
    assert patch_me(client, {"notify_deadline": True})["notify_deadline"] is True


def test_patch_semesters_changes_grade(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)  # 6학기 4학년
    login(uid)
    got = patch_me(client, {"semesters_done": 3})["student"]
    assert (got["semesters_done"], got["grade"]) == (3, 2)


def test_patch_grad_plan(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT | {"academic_status": "재학", "grad_plan_year": None, "grad_plan_term": None})
    login(uid)
    got = patch_me(client, {"academic_status": "졸업예정", "grad_plan": {"year": 2028, "term": 2}})
    assert got["student"]["grad_plan"] == {"year": 2028, "term": 2}
    assert get_me(client, login, uid) == got
    # 졸업예정이 아니면 grad_plan을 비운다(4-6절)
    assert patch_me(client, {"academic_status": "휴학"})["student"]["grad_plan"] is None
    assert get_me(client, login, uid)["student"]["grad_plan"] is None


def test_patch_alumni(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **ALUMNI)
    agree(conn, uid, "opt_career")
    agree(conn, uid, "alumni_share")
    login(uid)
    career = CAREER | {"status": "창업 또는 프리랜서", "years": "1~3년 차", "prev": None}
    got = patch_me(client, {"grad_year": 2020, "grad_term": 8, "career": career})["alumni"]
    assert got == {"adm_year": 2015, "grad_year": 2020, "grad_term": 8, "career": career}
    assert get_me(client, login, uid)["alumni"] == got


def test_patch_403_saves_nothing(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)  # opt_info 동의 없음
    login(uid)
    r = client.patch("/api/me", json={"me_id": uid, "name": "새이름", "gpa": 4.0})
    assert (r.status_code, r.json()) == (403, {"detail": {"code": "consent_required", "consent": "opt_info"}})
    assert get_me(client, login, uid)["name"] == "홍길동"  # 403은 확정되므로 쓰기 전에 검사한다


def test_patch_alumni_department_not_allowed(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **ALUMNI)
    login(uid)
    r = client.patch("/api/me", json={"me_id": uid, "department": "경영학부"})
    assert (r.status_code, r.json()) == (403, {"detail": {"code": "not_allowed", "field": "department"}})


# 본문이 dict가 아니면 validate_patch까지 가지 않는다(5·null은 500, "abc"는 글자마다 not_allowed가 된다, S13)
@pytest.mark.parametrize("body", [{"gpa": 4.6}, {"name": None}, {"notify_deadline": None}, 5, None, "abc", []])
def test_patch_422(conn, client, login, fake_clock, body):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)
    agree(conn, uid, "opt_info")
    login(uid)
    sent = {"me_id": uid} | body if isinstance(body, dict) else body  # dict가 아닌 본문은 me_id를 실을 수 없다
    r = client.patch("/api/me", content=json.dumps(sent), headers={"content-type": "application/json"})
    assert r.status_code == 422


# me_id(6-7절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 저장이 새 계정에 붙지 않는다.
# 같이 보낸 칸이 403(동의 없음, 신분에 없는 칸)·422 감이어도 계정 확인이 먼저다.
@pytest.mark.parametrize("body", [{"interests": ["club"]}, {"gpa": 3.9}, {"gpa": 4.6}, {"no_such_field": 1}])
def test_patch_other_account_is_409(conn, client, login, fake_clock, body):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)  # opt_info 동의 없음
    other = add_user(conn, email="s14metest02@gmail.com", **STUDENT)
    before = (get_me(client, login, uid), get_me(client, login, other))
    login(uid)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    r = client.patch("/api/me", json={"me_id": other} | body)
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_changed"})
    assert not any("FOR UPDATE" in sql for sql in sqls)  # users 줄을 잠그기 전에 거절한다
    assert (get_me(client, login, uid), get_me(client, login, other)) == before


def test_patch_other_account_beats_alumni_department_403(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **ALUMNI)
    other = add_user(conn, email="s14metest02@gmail.com", **ALUMNI)
    before = get_me(client, login, uid)
    r = client.patch("/api/me", json={"me_id": other, "department": "경영학부"})  # 맞는 번호면 403 not_allowed다
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_changed"})
    assert get_me(client, login, uid) == before


# strict라서 자기 번호와 같은 실수·글자도 422다(strict가 없으면 5.0이 5로 바뀌어 저장된다).
@pytest.mark.parametrize("kind", ["missing", "null", "text", "true", "float", "same_float"])
def test_patch_me_id_must_be_int(conn, client, login, fake_clock, kind):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)
    me_ids = {"null": None, "text": str(uid), "true": True, "float": uid + 0.5, "same_float": float(uid)}
    before = get_me(client, login, uid)
    r = client.patch("/api/me", json={"interests": ["club"]} | ({} if kind == "missing" else {"me_id": me_ids[kind]}))
    assert r.status_code == 422
    assert get_me(client, login, uid) == before


def test_patch_response_model_in_openapi():
    schema = app.openapi()["paths"]["/api/me"]["patch"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema == {"$ref": "#/components/schemas/Me"}


def test_patch_is_intl_drops_interests(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT | {"interests": ["intl", "job"]})
    login(uid)
    assert patch_me(client, {"is_intl": True})["student"]["interests"] == ["job"]  # 유학생에게 없는 intl이 빠진다(4-6절)
    assert get_me(client, login, uid)["student"]["interests"] == ["job"]


def test_patch_empty_body_changes_nothing(conn, client, login, fake_clock):
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)
    before = get_me(client, login, uid)
    assert patch_me(client, {}) == before


def test_patch_locks_user_before_reading_consents(conn, client, login, fake_clock):
    # 동의 거두기(S16)와 겹쳐도 거둔 동의를 보고 검사하게 users 줄을 먼저 잠근다(4-5절 '바로 지운다')
    uid = add_user(conn, email="s14metest01@gmail.com", **STUDENT)
    login(uid)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    patch_me(client, {"notify_deadline": False})
    lock = next(i for i, sql in enumerate(sqls) if "FOR UPDATE" in sql)
    assert "FROM users" in sqls[lock]
    assert lock < next(i for i, sql in enumerate(sqls) if "FROM consents" in sql)


def onboard(client, body, status=200):
    me_id = app.dependency_overrides[current_user]()  # login(uid)가 정한 사람의 번호
    r = client.post("/api/me/onboarding", json={"me_id": me_id} | body)
    assert r.status_code == status, r.text
    return r.json()


def put_consent(client, kind, agreed, status=200):
    me_id = app.dependency_overrides[current_user]()  # login(uid)가 정한 사람의 번호
    r = client.put(f"/api/me/consents/{kind}", json={"me_id": me_id, "agreed": agreed})
    assert r.status_code == status, r.text
    return r.json()


# 6-6절 요청 예. 동의하지 않았어도 성적·장학 칸의 빈 값은 받는다.
NEW_STUDENT = {
    "name": "홍길동", "academic_status": "재학", "grad_plan": None, "semester_now": 3, "adm_year": 2025,
    "interests": ["job", "club"], "purposes": ["진로 탐색"],
    "gpa": None, "credits": None, "langs": {}, "income": None, "scholarships": [], "society": "ITIS",
}
NEW_CAREER = {"status": "취업 준비 중", "industry": None, "industry_etc": None, "jobs": [], "job_etc": None, "years": None, "prev": None}
NEW_ALUMNI = {"name": "김선배", "adm_year": 2015, "grad_year": 2021, "career": NEW_CAREER, "referrer_id": None, "society": "E-bizen"}


def without(body, field):
    return {k: v for k, v in body.items() if k != field}


def test_onboarding_student(conn, client, login, fake_clock):
    uid = add_user(conn, email="s15metest01@gmail.com")
    login(uid)
    got = onboard(client, NEW_STUDENT)
    assert (got["name"], got["onboarded"]) == ("홍길동", True)
    student = got["student"]
    # 몇 학기 차 3은 이수 학기 2로 저장한다(PLAN-528)
    assert [student[f] for f in ("academic_status", "grad_plan", "semesters_done", "grade", "adm_year", "interests", "purposes")] == [
        "재학", None, 2, 2, 2025, ["job", "club"], ["진로 탐색"],
    ]
    assert get_me(client, login, uid) == got
    r = client.post("/api/me/onboarding", json={"me_id": uid} | NEW_STUDENT)
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "already_onboarded"}})


@pytest.mark.parametrize(("sent", "term"), [({}, 2), ({"grad_term": 8}, 8)])  # 졸업 달은 묻지 않고 2월로 둔다(3-6절)
def test_onboarding_alumni(conn, client, login, fake_clock, sent, term):
    uid = add_user(conn, email="s15metest01@gmail.com", role="alumni")
    agree(conn, uid, "opt_career")
    login(uid)
    got = onboard(client, NEW_ALUMNI | sent)
    assert (got["name"], got["onboarded"]) == ("김선배", True)
    assert got["alumni"] == {"adm_year": 2015, "grad_year": 2021, "grad_term": term, "career": NEW_CAREER}
    assert get_me(client, login, uid) == got
    onboard(client, NEW_ALUMNI, 409)


def test_onboarding_409_before_checking_body(conn, client, login, fake_clock):
    uid = add_user(conn, email="s15metest01@gmail.com", **STUDENT)
    login(uid)
    onboard(client, {}, 409)


@pytest.mark.parametrize(("user", "body"), [
    ({}, without(NEW_STUDENT, "name")),
    ({}, without(NEW_STUDENT, "academic_status")),
    ({}, without(NEW_STUDENT, "semester_now")),
    ({}, without(NEW_STUDENT, "adm_year")),
    ({}, NEW_STUDENT | {"semester_now": 9}),
    ({}, NEW_STUDENT | {"semester_now": 0}),
    ({}, NEW_STUDENT | {"semester_now": "3"}),
    ({}, NEW_STUDENT | {"semester_now": True}),
    ({}, NEW_STUDENT | {"semester_now": None}),
    ({}, NEW_STUDENT | {"name": None}),
    ({}, NEW_STUDENT | {"academic_status": "졸업예정"}),  # 졸업예정이면 grad_plan도 필수다
    ({"role": "alumni"}, without(NEW_ALUMNI, "name")),
    ({"role": "alumni"}, without(NEW_ALUMNI, "adm_year")),
    ({"role": "alumni"}, without(NEW_ALUMNI, "grad_year")),
    ({"role": "alumni"}, NEW_ALUMNI | {"name": "", "referrer_id": 5}),  # 추천인보다 값 검사가 먼저다
])
def test_onboarding_422_saves_nothing(conn, client, login, fake_clock, user, body):
    uid = add_user(conn, email="s15metest01@gmail.com", **user)
    agree(conn, uid, "opt_career")
    login(uid)
    onboard(client, body, 422)
    assert get_me(client, login, uid)["onboarded"] is False


def test_onboarding_missing_field_is_fastapi_422(conn, client, login, fake_clock):
    uid = add_user(conn, email="s15metest01@gmail.com")
    login(uid)
    # 빠진 칸마다 본문 전체를 input으로 되돌려주지 않는다(큰 칸 하나로 응답이 칸 수만큼 커진다, S15 보안 리뷰)
    detail = onboard(client, without(NEW_STUDENT, "semester_now") | {"pad": "a" * 1000}, 422)["detail"]
    assert detail == [{"type": "missing", "loc": ["body", "semester_now"], "msg": "Field required"}]


def test_onboarding_referrer_rejected(conn, client, login, fake_clock):
    # community의 추천인 저장 함수가 생기기 전에는 null이 아닌 값을 모두 거절한다(server.md S15)
    uid = add_user(conn, email="s15metest01@gmail.com", role="alumni")
    agree(conn, uid, "opt_career")
    login(uid)
    assert onboard(client, NEW_ALUMNI | {"referrer_id": 5}, 400) == {"detail": {"code": "bad_referrer"}}
    assert get_me(client, login, uid)["onboarded"] is False


def test_onboarding_student_referrer_not_allowed(conn, client, login, fake_clock):
    uid = add_user(conn, email="s15metest01@gmail.com")
    login(uid)
    assert onboard(client, NEW_STUDENT | {"referrer_id": None}, 403) == {"detail": {"code": "not_allowed", "field": "referrer_id"}}


def referrer_user(conn, n, **values):
    return add_user(conn, email=f"s52metest{n:02d}@gmail.com", **ALUMNI | values)


def test_onboarding_saves_referrer(conn, client, login, fake_clock):
    referrer = referrer_user(conn, 1)
    uid = add_user(conn, email="s15metest01@gmail.com", role="alumni")
    agree(conn, uid, "opt_career")
    login(uid)
    assert onboard(client, NEW_ALUMNI | {"referrer_id": referrer})["onboarded"] is True
    assert conn.execute(select(referrals)).one() == (uid, referrer, fake_clock.now)


def test_onboarding_without_referrer_saves_none(conn, client, login, fake_clock):
    uid = add_user(conn, email="s15metest01@gmail.com", role="alumni")
    agree(conn, uid, "opt_career")
    login(uid)
    assert onboard(client, NEW_ALUMNI)["onboarded"] is True
    assert conn.execute(select(referrals)).all() == []


def test_onboarding_bad_referrer_is_400_and_can_retry(conn, client, login, fake_clock):
    uid = add_user(conn, email="s15metest01@gmail.com", role="alumni")
    others = {
        "student": add_user(conn, email="s52metest01@gmail.com", **STUDENT),
        "not_onboarded": referrer_user(conn, 2, onboarded_at=None),
        "me": uid,
        "absent": 2**62,
    }
    agree(conn, uid, "opt_career")
    login(uid)
    for referrer in others.values():
        assert onboard(client, NEW_ALUMNI | {"referrer_id": referrer}, 400) == {"detail": {"code": "bad_referrer"}}
    assert (get_me(client, login, uid)["onboarded"], conn.execute(select(referrals)).all()) == (False, [])
    assert onboard(client, NEW_ALUMNI | {"referrer_id": referrer_user(conn, 3)})["onboarded"] is True


@pytest.mark.parametrize("referrer", [True, "5", 5.0, [5], {"id": 5}, 2**63, -(2**63) - 1])
def test_onboarding_referrer_not_an_integer_is_422(conn, client, login, fake_clock, referrer):
    uid = add_user(conn, email="s15metest01@gmail.com", role="alumni")
    agree(conn, uid, "opt_career")
    login(uid)
    onboard(client, NEW_ALUMNI | {"referrer_id": referrer}, 422)
    assert (get_me(client, login, uid)["onboarded"], conn.execute(select(referrals)).all()) == (False, [])


def test_onboarding_403_does_not_save_referrer(conn, client, login, fake_clock):
    # 4xx도 확정되므로 추천인은 값 검사(403) 뒤에 저장한다
    referrer = referrer_user(conn, 1)
    uid = add_user(conn, email="s15metest01@gmail.com", role="alumni")
    agree(conn, uid, "opt_career")
    login(uid)
    onboard(client, NEW_ALUMNI | {"career": CAREER, "referrer_id": referrer}, 403)
    assert conn.execute(select(referrals)).all() == []


@pytest.mark.parametrize(("user", "body", "consent"), [
    ({}, NEW_STUDENT | {"gpa": 3.5}, "opt_info"),
    ({"role": "alumni"}, NEW_ALUMNI | {"career": CAREER}, "alumni_share"),  # 연차·이전 경력
    ({"role": "alumni"}, NEW_ALUMNI | {"career": CAREER, "referrer_id": 5}, "alumni_share"),  # 추천인보다 먼저다
])
def test_onboarding_403_saves_nothing(conn, client, login, fake_clock, user, body, consent):
    uid = add_user(conn, email="s15metest01@gmail.com", **user)
    agree(conn, uid, "opt_career")
    login(uid)
    assert onboard(client, body, 403) == {"detail": {"code": "consent_required", "consent": consent}}
    me = get_me(client, login, uid)
    assert (me["name"], me["onboarded"]) == (None, False)  # 403은 확정되므로 쓰기 전에 검사한다


def test_onboarding_missing_user_is_401(client, login, fake_clock):
    login(2**62)  # 로그인을 확인한 뒤 처음부터(S17)나 탈퇴가 먼저 확정됐다
    r = client.post("/api/me/onboarding", json={"me_id": 2**62} | NEW_STUDENT)
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


def test_onboarding_response_model_in_openapi():
    schema = app.openapi()["paths"]["/api/me/onboarding"]["post"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema == {"$ref": "#/components/schemas/Me"}


def test_onboarding_locks_user_before_reading(conn, client, login, fake_clock):
    # 두 번 눌러 겹쳐 와도 뒤의 요청은 앞의 온보딩을 보고 409가 되게 users 줄을 먼저 잠근다
    uid = add_user(conn, email="s15metest01@gmail.com")
    login(uid)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    onboard(client, NEW_STUDENT)
    lock = next(i for i, sql in enumerate(sqls) if "FOR UPDATE" in sql)
    assert "FROM users" in sqls[lock]
    assert lock < next(i for i, sql in enumerate(sqls) if "FROM consents" in sql)


# me_id(6-6절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 '시작하기'가 새 계정에 저장되지 않는다.
# 같이 보낸 칸이 403(동의 없음)·422 감이어도 계정 확인이 먼저다.
@pytest.mark.parametrize(("user", "body"), [
    ({}, NEW_STUDENT),
    ({}, NEW_STUDENT | {"gpa": 3.5}),  # opt_info 동의 없음
    ({}, NEW_STUDENT | {"semester_now": 9}),
    ({"role": "alumni"}, NEW_ALUMNI),  # opt_career에 동의했으니 me_id가 맞으면 저장되는 본문이다
    ({"role": "alumni"}, NEW_ALUMNI | {"career": CAREER}),  # alumni_share 동의 없음
])
def test_onboarding_other_account_is_409(conn, client, login, fake_clock, user, body):
    uid = add_user(conn, email="s15metest01@gmail.com", **user)
    other = add_user(conn, email="s15metest02@gmail.com", **user)
    if user:
        agree(conn, uid, "opt_career")
    # read_me는 동의하지 않은 칸을 비워 보여 주므로 DB 칸도 본다
    cols = ("name", "onboarded_at", "semesters_done", "gpa", "career")
    before = (get_me(client, login, uid), get_me(client, login, other), saved(conn, uid, *cols), saved(conn, other, *cols))
    login(uid)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    r = client.post("/api/me/onboarding", json={"me_id": other} | body)
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_changed"})
    assert not any("FOR UPDATE" in sql for sql in sqls)  # users 줄을 잠그기 전에 거절한다
    assert (get_me(client, login, uid), get_me(client, login, other), saved(conn, uid, *cols), saved(conn, other, *cols)) == before


def test_onboarding_other_account_saves_no_referral(conn, client, login, fake_clock):
    # 맞는 번호였다면 저장될 진짜 추천인을 실어도 계정 확인이 먼저라 referrals에 쓰지 않는다
    referrer = referrer_user(conn, 1)
    uid = add_user(conn, email="s15metest01@gmail.com", role="alumni")
    other = add_user(conn, email="s15metest02@gmail.com", role="alumni")
    agree(conn, uid, "opt_career")
    login(uid)
    r = client.post("/api/me/onboarding", json={"me_id": other} | NEW_ALUMNI | {"referrer_id": referrer})
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_changed"})
    assert conn.execute(select(referrals)).all() == []


def test_onboarding_other_account_beats_already_onboarded(conn, client, login, fake_clock):
    # 마친 계정에 다른 번호를 보내도 already_onboarded가 아니라 account_changed다. 그래야 옛 탭이 첫 탭으로 가 버려 모르는 일이 없다.
    uid = add_user(conn, email="s15metest01@gmail.com", **STUDENT)
    other = add_user(conn, email="s15metest02@gmail.com", **STUDENT)
    before = (get_me(client, login, uid), get_me(client, login, other))
    login(uid)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    r = client.post("/api/me/onboarding", json={"me_id": other} | NEW_STUDENT)
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_changed"})
    assert not any("FOR UPDATE" in sql for sql in sqls)
    assert (get_me(client, login, uid), get_me(client, login, other)) == before


# strict라서 자기 번호와 같은 실수·글자도 422다(6-6절).
@pytest.mark.parametrize("kind", ["missing", "null", "text", "true", "float", "same_float"])
def test_onboarding_me_id_must_be_int(conn, client, login, fake_clock, kind):
    uid = add_user(conn, email="s15metest01@gmail.com")
    login(uid)
    me_ids = {"null": None, "text": str(uid), "true": True, "float": uid + 0.5, "same_float": float(uid)}
    r = client.post("/api/me/onboarding", json=NEW_STUDENT | ({} if kind == "missing" else {"me_id": me_ids[kind]}))
    assert r.status_code == 422
    assert get_me(client, login, uid)["onboarded"] is False


# 학회·한 줄 소개·희망 진로(v2-1106 3-1절, server.md S60). 두 신분 모두 같은 칸이다.
SIW = ("society", "intro", "wish")
NEW = {"student": NEW_STUDENT, "alumni": NEW_ALUMNI}


def siw(me):
    return tuple(me[k] for k in SIW)


def test_me_gives_society_intro_wish(conn, client, login, fake_clock):
    s = add_user(conn, email="s60metest01@gmail.com", **STUDENT, society="ITIS", intro="데이터로 문제를 풀어요", wish="서비스 기획자")
    a = add_user(conn, email="s60metest02@gmail.com", **ALUMNI, society="무소속", intro="핀테크 PM")
    assert siw(get_me(client, login, s)) == ("ITIS", "데이터로 문제를 풀어요", "서비스 기획자")
    assert siw(get_me(client, login, a)) == ("무소속", "핀테크 PM", None)


@pytest.mark.parametrize("role", ["student", "alumni"])
@pytest.mark.parametrize("society", ["E-bizen", "ITIS", "SITA", "X-ville", "한사랑", "무소속"])
def test_onboarding_saves_society(conn, client, login, fake_clock, role, society):
    uid = add_user(conn, email="s60metest01@gmail.com", role=role)
    agree(conn, uid, "opt_career")
    login(uid)
    got = onboard(client, NEW[role] | {"society": society})
    assert (got["onboarded"], got["society"]) == (True, society)
    assert saved(conn, uid, "society") == (society,)


@pytest.mark.parametrize("role", ["student", "alumni"])
@pytest.mark.parametrize("society", ["missing", None, "", "기타", "itis", 1])
def test_onboarding_needs_society(conn, client, login, fake_clock, role, society):
    uid = add_user(conn, email="s60metest01@gmail.com", role=role)
    agree(conn, uid, "opt_career")
    login(uid)
    onboard(client, without(NEW[role], "society") | ({} if society == "missing" else {"society": society}), 422)
    assert saved(conn, uid, "onboarded_at", "society") == (None, None)


@pytest.mark.parametrize("user", [STUDENT, ALUMNI])
def test_patch_society_intro_wish(conn, client, login, fake_clock, user):
    uid = add_user(conn, email="s60metest01@gmail.com", **user, society="ITIS")
    login(uid)
    # 앞뒤 공백은 지우고 지운 뒤 40자·30자까지다
    got = patch_me(client, {"society": "한사랑", "intro": f"  {'가' * 40}  ", "wish": "나" * 30})
    assert siw(got) == ("한사랑", "가" * 40, "나" * 30)
    assert get_me(client, login, uid) == got
    assert patch_me(client, {"intro": " 다시 쓴 소개 "})["intro"] == "다시 쓴 소개"  # 보낸 칸만 바뀐다
    # 빈 글·공백뿐인 글·null은 빈 값으로 저장한다
    assert siw(patch_me(client, {"intro": "", "wish": "   "})) == ("한사랑", None, None)
    assert saved(conn, uid, *SIW) == ("한사랑", None, None)
    patch_me(client, {"intro": "소개", "wish": "진로"})
    assert siw(patch_me(client, {"intro": None, "wish": None})) == ("한사랑", None, None)


@pytest.mark.parametrize("body", [
    {"society": None}, {"society": ""}, {"society": "기타"}, {"society": "itis"},  # 학회는 빈 값으로 바꿀 수 없다
    {"intro": "가" * 41}, {"wish": "나" * 31}, {"intro": "줄\n바꿈"}, {"wish": "\u202e거꾸로"}, {"intro": 5}, {"wish": ["진로"]},
    {"society": "SITA", "intro": "가" * 41},  # 하나라도 틀리면 아무것도 저장하지 않는다
])
def test_patch_society_intro_wish_422(conn, client, login, fake_clock, body):
    uid = add_user(conn, email="s60metest01@gmail.com", **STUDENT, society="ITIS", intro="소개", wish="진로")
    before = get_me(client, login, uid)
    patch_me(client, body, 422)
    assert get_me(client, login, uid) == before


def test_patch_society_other_account_is_409(conn, client, login, fake_clock):
    uid = add_user(conn, email="s60metest01@gmail.com", **STUDENT, society="ITIS", intro="소개", wish="진로")
    other = add_user(conn, email="s60metest02@gmail.com", **ALUMNI, society="SITA")
    before = (get_me(client, login, uid), get_me(client, login, other))
    login(uid)
    r = client.patch("/api/me", json={"me_id": other, "society": "한사랑", "intro": "새 소개", "wish": "새 진로"})
    assert (r.status_code, r.json()["detail"]) == (409, {"code": "account_changed"})
    assert (get_me(client, login, uid), get_me(client, login, other)) == before


def saved(conn, uid, *cols):
    """DB에 남은 값. read_me는 동의하지 않은 칸을 비워 보여 주므로 지웠는지는 DB에서 본다."""
    return tuple(conn.execute(select(*(users.c[c] for c in cols)).where(users.c.id == uid)).one())


def consent_rows(conn, uid):
    c = consents.c
    return conn.execute(select(c.kind, c.agreed, c.department).where(c.user_id == uid).order_by(c.id)).all()


def test_withdraw_opt_info_deletes_six_fields(conn, client, login, fake_clock):
    uid = add_user(conn, email="s16metest01@gmail.com", **STUDENT, topik=3)
    agree(conn, uid, "opt_info")
    login(uid)
    assert put_consent(client, "opt_info", False)["consents"] == {"opt_info": False}
    assert saved(conn, uid, "gpa", "credits", "langs", "topik", "income", "scholarships") == (None, None, {}, None, None, [])
    assert saved(conn, uid, "interests") == (["job", "club"],)  # 동의와 관계없는 칸은 그대로다
    assert consent_rows(conn, uid)[-1] == ("opt_info", False, None)


def test_withdraw_alumni_share_deletes_years_and_prev(conn, client, login, fake_clock):
    uid = add_user(conn, email="s16metest01@gmail.com", **ALUMNI)
    agree(conn, uid, "opt_career")
    agree(conn, uid, "alumni_share")
    login(uid)
    got = put_consent(client, "alumni_share", False)
    assert got["consents"] == {"opt_career": True, "alumni_share": False}
    assert saved(conn, uid, "career") == (CAREER | {"years": None, "prev": None},)
    assert consent_rows(conn, uid)[-1] == ("alumni_share", False, "경영정보학부")


def test_withdraw_alumni_share_empties_career_without_status(conn, client, login, fake_clock):
    # 이전 경력만 있던 경력은 남는 것이 없어 null이다(6-5절 '비었으면 null', validate_patch와 같다)
    career = CAREER | {"status": None, "industry": None, "jobs": [], "years": None}
    uid = add_user(conn, email="s16metest01@gmail.com", **ALUMNI | {"career": career})
    agree(conn, uid, "opt_career")
    agree(conn, uid, "alumni_share")
    login(uid)
    put_consent(client, "alumni_share", False)
    assert saved(conn, uid, "career") == (None,)


def test_withdraw_opt_career_deletes_career(conn, client, login, fake_clock):
    uid = add_user(conn, email="s16metest01@gmail.com", **ALUMNI)
    agree(conn, uid, "opt_career")
    agree(conn, uid, "alumni_share")
    login(uid)
    assert put_consent(client, "opt_career", False)["alumni"]["career"] is None
    assert saved(conn, uid, "career") == (None,)


def test_agree_records_consent(conn, client, login, fake_clock):
    uid = add_user(conn, email="s16metest01@gmail.com", **STUDENT)
    login(uid)
    got = put_consent(client, "opt_info", True)
    assert (got["consents"], got["student"]["gpa"]) == ({"opt_info": True}, 3.52)
    assert consent_rows(conn, uid) == [("opt_info", True, None)]


@pytest.mark.parametrize("agreed", [True, False])
def test_alumni_share_turns_off_reask(conn, client, login, fake_clock, agreed):
    uid = add_user(conn, email="s16metest01@gmail.com", **ALUMNI | {"alumni_share_reask": True})
    login(uid)
    got = put_consent(client, "alumni_share", agreed)
    assert (got["consents"]["alumni_share"], got["alumni_share_reask"]) == (agreed, False)
    assert saved(conn, uid, "alumni_share_reask") == (False,)
    # 동의 줄에는 그때의 받는 학과를 적는다(4-5절). 꺼진 채 '동의 안 함'(3-15절)은 줄을 쌓지 않는다
    assert consent_rows(conn, uid) == ([("alumni_share", True, "경영정보학부")] if agreed else [])


def test_same_answer_adds_no_row(conn, client, login, fake_clock):
    # 상태가 바뀔 때만 쌓는다. 동의한 적 없이 거두는 것은 거두기가 아니다(가입 S12와 같다)
    uid = add_user(conn, email="s16metest01@gmail.com", **STUDENT)
    login(uid)
    put_consent(client, "opt_info", False)
    assert saved(conn, uid, "gpa", "langs") == (None, {})  # 값 지우기는 같은 답이어도 한다
    put_consent(client, "opt_info", True)
    put_consent(client, "opt_info", True)
    assert consent_rows(conn, uid) == [("opt_info", True, None)]


@pytest.mark.parametrize("who, kind", [(STUDENT, "alumni_share"), (ALUMNI, "opt_info"), (STUDENT, "foo")])
def test_bad_kind(conn, client, login, fake_clock, who, kind):
    uid = add_user(conn, email="s16metest01@gmail.com", **who)
    login(uid)
    r = client.put(f"/api/me/consents/{kind}", json={"me_id": uid, "agreed": True})
    assert (r.status_code, r.json()) == (404, {"detail": {"code": "bad_kind"}})
    assert consent_rows(conn, uid) == []  # 404는 확정되므로 쓰기 전에 낸다


def test_alumni_share_needs_department(conn, client, login, fake_clock):
    uid = add_user(conn, email="s16metest01@gmail.com", **ALUMNI | {"department": None})
    login(uid)
    r = client.put("/api/me/consents/alumni_share", json={"me_id": uid, "agreed": True})
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "no_department"}})
    assert consent_rows(conn, uid) == []
    put_consent(client, "alumni_share", False)  # 거두기는 학과가 없어도 된다


@pytest.mark.parametrize("body", [{"agreed": "true"}, {"agreed": 1}, {}, {"agreed": True, "x": 1}, None])
def test_consent_422(conn, client, login, fake_clock, body):
    uid = add_user(conn, email="s16metest01@gmail.com", **STUDENT)
    login(uid)
    if body is not None:
        body = {"me_id": uid} | body
    r = client.put("/api/me/consents/opt_info", content=json.dumps(body), headers={"content-type": "application/json"})
    assert r.status_code == 422
    assert consent_rows(conn, uid) == []


@pytest.mark.parametrize("me_id", [None, "1", True, 1.5])  # None은 칸을 뺀다
def test_consent_me_id_must_be_int(conn, client, login, fake_clock, me_id):
    uid = add_user(conn, email="s16metest01@gmail.com", **STUDENT)
    login(uid)
    r = client.put("/api/me/consents/opt_info", json={"agreed": True} | ({} if me_id is None else {"me_id": me_id}))
    assert r.status_code == 422
    assert consent_rows(conn, uid) == []


@pytest.mark.parametrize("who, kind, agreed", [(STUDENT, "opt_info", True), (STUDENT, "opt_info", False),
                                               (ALUMNI, "alumni_share", False), (ALUMNI, "alumni_share", True)])
def test_consent_other_account_is_refused(conn, client, login, fake_clock, who, kind, agreed):
    # 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면, 옛 탭의 버튼이 새 계정의 동의를 바꾸지 못한다(6-8절)
    reask = {"alumni_share_reask": True} if who is ALUMNI else {}
    uid = add_user(conn, email="s16metest01@gmail.com", **who | reask)
    other = add_user(conn, email="s16metest02@gmail.com", **who)
    agree(conn, uid, kind, not agreed)
    login(uid)
    before = (consent_rows(conn, uid), saved(conn, uid, "gpa", "langs", "career", "alumni_share_reask"))
    r = client.put(f"/api/me/consents/{kind}", json={"me_id": other, "agreed": agreed})
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "account_changed"}})
    assert (consent_rows(conn, uid), saved(conn, uid, "gpa", "langs", "career", "alumni_share_reask")) == before
    assert consent_rows(conn, other) == []


def test_consent_other_account_is_checked_before_kind(conn, client, login, fake_clock):
    uid = add_user(conn, email="s16metest01@gmail.com", **STUDENT)
    login(uid)
    r = client.put("/api/me/consents/alumni_share", json={"me_id": uid + 1, "agreed": True})
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "account_changed"}})


def test_consent_locks_user_before_reading_consents(conn, client, login, fake_clock):
    # 같이 온 PATCH(S14)가 지운 값을 다시 쓰지 않게 users 줄을 먼저 잠근다(S13에서 넘김)
    uid = add_user(conn, email="s16metest01@gmail.com", **STUDENT)
    login(uid)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    put_consent(client, "opt_info", False)
    lock = next(i for i, sql in enumerate(sqls) if "FOR UPDATE" in sql)
    assert "FROM users" in sqls[lock]
    assert lock < next(i for i, sql in enumerate(sqls) if "FROM consents" in sql)


def test_consent_response_model_in_openapi():
    schema = app.openapi()["paths"]["/api/me/consents/{kind}"]["put"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema == {"$ref": "#/components/schemas/Me"}


# 프로필 사진(S36, 6-10절). 앞 바이트만 보므로 그림 뒤는 아무 바이트다.
JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 100
MB5 = 5 * 1024 * 1024


@pytest.fixture
def photo_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def photo_user(conn, login, fake_clock, photo_dir):
    fake_clock.now = NOV6
    uid = add_user(conn, email="s36metest01@gmail.com", **STUDENT)
    login(uid)
    return uid


def photo_api():
    """me_id를 실은 사진 올리기·지우기 주소(6-10절). login(uid)가 정한 사람의 번호를 싣는다."""
    return f"/api/me/photo?me_id={app.dependency_overrides[current_user]()}"


def put_photo(client, body):
    return client.put(photo_api(), content=body, headers={"content-type": "image/jpeg"})


def files(photo_dir):
    return [p.read_bytes() for p in photo_dir.iterdir()]


def test_photo_before_nov6_is_403(conn, client, login, fake_clock, photo_dir):
    fake_clock.now = NOV6 - timedelta(seconds=1)
    uid = add_user(conn, email="s36metest01@gmail.com", **STUDENT)
    login(uid)
    for r in (put_photo(client, JPEG), client.delete(photo_api()), client.get(f"/api/users/{uid}/photo")):
        assert (r.status_code, r.json()) == (403, {"detail": {"code": "not_yet"}})
    assert files(photo_dir) == []


def test_photo_url_hidden_before_nov6(conn, client, login, fake_clock, photo_dir):
    # 11/6 전에는 올릴 수 없지만, 옮기거나 되살린 DB에 값이 있어도 날짜로 가린다(S36 보안 리뷰)
    fake_clock.now = NOV6 - timedelta(seconds=1)
    uid = add_user(conn, email="s36metest01@gmail.com", photo_path="1.token.jpg")
    assert get_me(client, login, uid)["photo_url"] is None
    assert public_profile(conn, [uid])[uid]["photo_url"] is None


def test_put_photo(conn, client, login, photo_user):
    r = put_photo(client, JPEG)
    url = r.json()["photo_url"]
    assert r.status_code == 200 and url.startswith(f"/api/users/{photo_user}/photo?v=")
    assert len(url.split("?v=")[1]) >= 16  # 짐작할 수 없는 값이라 사람 번호만으로는 사진을 받지 못한다
    assert client.get("/api/me").json()["photo_url"] == url
    assert public_profile(conn, [photo_user])[photo_user]["photo_url"] == url
    login(add_user(conn, email="s36metest02@gmail.com"))  # 다른 사람도 받은 주소로 본다(community)
    got = client.get(url)
    assert (got.status_code, got.content, got.headers["content-type"]) == (200, JPEG, "image/jpeg")
    assert got.headers["x-content-type-options"] == "nosniff"
    assert got.headers["cross-origin-resource-policy"] == "same-origin"
    assert got.headers["cache-control"] == "no-store"  # 사진도 개인정보라 캐시하지 않는다(S36 사용자 정함)


@pytest.mark.parametrize("v", ["", "?v=", "?v=wrong", "?v=%ED%95%9C"])
def test_get_photo_needs_v(conn, client, photo_user, v):
    put_photo(client, JPEG)
    r = client.get(f"/api/users/{photo_user}/photo{v}")
    assert (r.status_code, r.json()) == (404, {"detail": {"code": "no_photo"}})


def test_put_photo_replaces_old_file(conn, client, photo_user, photo_dir):
    old = put_photo(client, JPEG).json()["photo_url"]
    url = put_photo(client, PNG).json()["photo_url"]
    assert url != old
    assert files(photo_dir) == [PNG]  # 옛 사진은 지운다
    got = client.get(url)
    assert (got.content, got.headers["content-type"]) == (PNG, "image/png")
    assert client.get(old).status_code == 404


@pytest.mark.parametrize("body", [b"", b"<html><script>alert(1)</script>", b"GIF89a" + b"\0" * 10, JPEG[:2]])
def test_put_photo_not_image_is_400(conn, client, photo_user, photo_dir, body):
    r = put_photo(client, body)
    assert (r.status_code, r.json()) == (400, {"detail": {"code": "bad_image"}})
    assert files(photo_dir) == []
    assert client.get("/api/me").json()["photo_url"] is None


def test_put_photo_up_to_5mb(conn, client, photo_user, photo_dir):
    assert put_photo(client, JPEG.ljust(MB5, b"\0")).status_code == 200
    r = put_photo(client, PNG.ljust(MB5 + 1, b"\0"))
    assert (r.status_code, r.json()) == (413, {"detail": {"code": "too_large"}})
    assert [len(b) for b in files(photo_dir)] == [MB5]


def test_put_photo_without_length_counts_bytes(conn, client, photo_user, photo_dir):
    # 길이를 알리지 않는 본문(chunked)도 읽은 바이트로 센다. 64KB 상한(S37)에서도 빠진다
    assert client.put(photo_api(), content=iter([JPEG, b"\0" * (MB5 - len(JPEG))])).status_code == 200
    r = client.put(photo_api(), content=iter([PNG, b"\0" * (MB5 - len(PNG) + 1)]))
    assert (r.status_code, r.json()) == (413, {"detail": {"code": "too_large"}})
    assert [len(b) for b in files(photo_dir)] == [MB5]


def test_put_photo_after_withdrawal_is_401(conn, client, photo_user, photo_dir):
    # 로그인을 확인한 뒤 같은 사람의 탈퇴가 먼저 확정됐다. 지운 사람의 사진을 남기지 않는다
    conn.execute(users.delete().where(users.c.id == photo_user))
    r = put_photo(client, JPEG)
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})
    assert files(photo_dir) == []


def test_delete_photo(conn, client, photo_user, photo_dir):
    url = put_photo(client, JPEG).json()["photo_url"]
    r = client.delete(photo_api())
    assert (r.status_code, r.json()) == (200, {"photo_url": None})
    assert files(photo_dir) == []
    assert client.get("/api/me").json()["photo_url"] is None
    r = client.get(url)
    assert (r.status_code, r.json()) == (404, {"detail": {"code": "no_photo"}})
    assert client.delete(photo_api()).json() == {"photo_url": None}  # 없어도 된다


def test_get_photo_without_photo_or_file_is_404(conn, client, photo_user):
    other = add_user(conn, email="s36metest02@gmail.com")
    lost = add_user(conn, email="s36metest03@gmail.com", photo_path="9.token.jpg")  # 파일이 없다
    for uid in (other, lost, 2**63 - 1):
        r = client.get(f"/api/users/{uid}/photo?v=token")
        assert (r.status_code, r.json()) == (404, {"detail": {"code": "no_photo"}})


@pytest.mark.parametrize("method", ["PUT", "DELETE", "GET"])
def test_photo_needs_login(conn, client, fake_clock, monkeypatch, method):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")
    fake_clock.now = NOV6
    uid = add_user(conn, email="s36metest01@gmail.com")
    path = f"/api/users/{uid}/photo" if method == "GET" else "/api/me/photo"
    # 로그인을 본문보다 먼저 본다. 로그인 없이 5MB를 넘게 보내도 413이 아니라 401이다
    r = client.request(method, path, content=JPEG.ljust(MB5 + 1, b"\0") if method == "PUT" else None)
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


def test_delete_user_removes_photos(conn, client, photo_user, photo_dir):
    put_photo(client, JPEG)
    (photo_dir / f"{photo_user}.left.jpg").write_bytes(JPEG)  # 지우지 못하고 남은 옛 사진(Windows에서 열려 있었다)
    (photo_dir / f"{photo_user}0.other.jpg").write_bytes(PNG)  # 번호의 앞자리만 같은 다른 사람
    delete_user(conn, photo_user, reason="탈퇴", delete_reviews=False)
    assert files(photo_dir) == [PNG]


def test_delete_user_removes_left_photos_without_photo(conn, photo_user, photo_dir):
    (photo_dir / f"{photo_user}.left.jpg").write_bytes(JPEG)
    delete_user(conn, photo_user, reason="탈퇴", delete_reviews=False)
    assert files(photo_dir) == []


@pytest.mark.parametrize("folder", ["", "photos", "{tmp}/없음"])
def test_photo_dir_must_be_absolute_folder(conn, client, photo_user, monkeypatch, tmp_path, folder):
    # 비었거나 상대 경로면 서버를 켠 폴더(웹 폴더 안일 수 있다)에 쓰고, 없는 폴더면 지우기가 조용히 지나간다
    monkeypatch.setenv("PHOTO_DIR", folder.format(tmp=tmp_path))
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match="PHOTO_DIR"):
        put_photo(client, JPEG)
    conn.execute(users.update().where(users.c.id == photo_user).values(photo_path=f"{photo_user}.token.jpg"))
    with pytest.raises(RuntimeError, match="PHOTO_DIR"):
        delete_user(conn, photo_user, reason="탈퇴", delete_reviews=False)
    assert list(tmp_path.rglob("*")) == []


def test_put_photo_reads_body_after_commit(conn, client, photo_user, monkeypatch):
    # 본문을 받는 동안 요청 거래(시험에서는 SAVEPOINT)가 닫혀 있어야 느린 업로드가 DB 연결을 붙잡지 않는다(S36 리뷰)
    def db_login(c: Conn):  # 진짜 로그인 확인처럼 DB를 읽어 거래를 연다
        c.execute(select(users.c.id).where(users.c.id == photo_user))
        return photo_user

    monkeypatch.setitem(app.dependency_overrides, current_user, db_login)
    open_while_reading = []

    def body():
        open_while_reading.append(conn.in_nested_transaction())
        yield JPEG

    assert client.put(f"/api/me/photo?me_id={photo_user}", content=body()).status_code == 200  # 로그인을 바꿔치웠으므로 번호는 직접 싣는다
    assert open_while_reading == [False]


def test_photo_openapi():
    paths = app.openapi()["paths"]
    body = paths["/api/me/photo"]["put"]["requestBody"]["content"]
    assert set(body) == {"image/jpeg", "image/png"}
    assert set(paths["/api/users/{uid}/photo"]["get"]["responses"]["200"]["content"]) == {"image/jpeg", "image/png"}


# me_id(6-10절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 사진 올리기·지우기가 새 계정의 사진을 바꾸지 않는다.
# 계정 확인이 not_yet·본문 검사(400·413)보다 먼저라, 본문을 읽기 전에 거절한다.
@pytest.mark.parametrize("body", [PNG, b"<html>", PNG.ljust(MB5 + 1, b"\0")], ids=["그림", "그림이_아님", "5MB_넘음"])
def test_put_photo_other_account_is_409(conn, client, photo_user, photo_dir, body):
    other = add_user(conn, email="s36metest02@gmail.com")
    url = put_photo(client, JPEG).json()["photo_url"]
    r = client.put(f"/api/me/photo?me_id={other}", content=body, headers={"content-type": "image/png"})
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "account_changed"}})
    assert files(photo_dir) == [JPEG]
    assert client.get("/api/me").json()["photo_url"] == url


def test_delete_photo_other_account_is_409(conn, client, photo_user, photo_dir):
    other = add_user(conn, email="s36metest02@gmail.com")
    url = put_photo(client, JPEG).json()["photo_url"]
    r = client.delete(f"/api/me/photo?me_id={other}")
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "account_changed"}})
    assert files(photo_dir) == [JPEG]
    assert client.get("/api/me").json()["photo_url"] == url


# 번호가 없거나 정수가 아니면 422이고, 본문(5MB를 넘는 것)도 날짜(not_yet)도 보기 전이다.
@pytest.mark.parametrize("query", ["", "?me_id=", "?me_id=abc", "?me_id=true", "?me_id=1.5"])
@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_photo_me_id_must_be_int(conn, client, photo_user, photo_dir, method, query):
    body = PNG.ljust(MB5 + 1, b"\0") if method == "PUT" else None
    r = client.request(method, f"/api/me/photo{query}", content=body)
    assert r.status_code == 422
    assert files(photo_dir) == []


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_photo_me_id_checked_before_not_yet(conn, client, login, fake_clock, photo_dir, method):
    fake_clock.now = NOV6 - timedelta(seconds=1)
    uid = add_user(conn, email="s36metest01@gmail.com", **STUDENT)
    other = add_user(conn, email="s36metest02@gmail.com")
    login(uid)
    body = JPEG if method == "PUT" else None
    r = client.request(method, f"/api/me/photo?me_id={other}", content=body)
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "account_changed"}})
    assert client.request(method, "/api/me/photo", content=body).status_code == 422
    r = client.request(method, f"/api/me/photo?me_id={uid}", content=body)  # 맞는 번호면 11/6 전이라 403이다
    assert (r.status_code, r.json()) == (403, {"detail": {"code": "not_yet"}})


def test_photo_openapi_me_id():
    paths = app.openapi()["paths"]
    for method in ("put", "delete"):
        me_id = next(p for p in paths["/api/me/photo"][method]["parameters"] if p["name"] == "me_id")
        assert (me_id["in"], me_id["required"], me_id["schema"]["type"]) == ("query", True, "integer")
