"""programs API(server.md S24~S29, programs 명세 4-1·4-8·6-2~6-5·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다(로그인 시험은 S9의 test_account_session.py).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import event, select
from test_programs_query import FACTS, make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account.session import current_user
from konnect.api.main import app
from konnect.core.tables.account import users
from konnect.core.tables.notices import notice_files, notices
from konnect.core.tables.programs import program_views, saved_programs, task_checks
from konnect.programs.judge import ASKS
from konnect.programs.query import verdicts

TASKS = FACTS | {"tasks": [{"ord": 1, "date": "2026-10-28", "text": "재학증명서 발급"}, {"ord": 2, "date": None, "text": "서류 내기"}]}
UNSAVED = {"saved": False, "notify": None, "saved_count": 0}
ANYONE = FACTS | {"conds": [{"type": "none", "text": "누구나", "value": None}]}  # 판정 "ok"
GRADE = FACTS | {"conds": [{"type": "grade", "text": "1~3학년", "value": {"min": 1, "max": 3}}]}
# 학과·이수 학기·입학년도가 있는 4학년(이수 학기 6) 재학생
READY = {"department": "경영정보학부", "semesters_done": 6, "adm_year": 2023}


@pytest.fixture
def login(client, monkeypatch):
    """login(사람 번호) 뒤의 요청은 그 사람이 보낸 것이다."""
    return lambda uid: monkeypatch.setitem(app.dependency_overrides, current_user, lambda: uid)


@pytest.fixture
def me(conn, login):
    uid = add_user(conn, email="s26apitest01@gmail.com")  # 내국인 재학생
    login(uid)
    return uid


def mine():
    return app.dependency_overrides[current_user]()  # login(uid)가 정한 사람의 번호


def save(client, pid, notify=True):
    return client.put(f"/api/programs/{pid}/save", json={"me_id": mine(), "notify": notify})


def unsave(client, pid):
    return client.delete(f"/api/programs/{pid}/save", params={"me_id": mine()})


def check(client, pid, no, done=True):
    return client.put(f"/api/programs/{pid}/tasks/{no}", json={"me_id": mine(), "done": done})


def error(response, status, code):
    assert (response.status_code, response.json()) == (status, {"detail": {"code": code}})


def saved(conn, uid):
    c = saved_programs.c
    return conn.execute(select(c.program_id, c.notify, c.saved_at).where(c.user_id == uid)).all()


def checks(conn, uid):
    c = task_checks.c
    return conn.execute(select(c.program_id, c.task_no, c.task_text).where(c.user_id == uid).order_by(c.task_no)).all()


def test_save_twice_counts_once(conn, client, me, make):
    pid = make()
    other = add_user(conn, email="s26apitest02@gmail.com")
    conn.execute(saved_programs.insert().values(user_id=other, program_id=pid, notify=True, saved_at=AT))
    assert save(client, pid).json() == {"saved": True, "notify": True, "saved_count": 2}
    assert save(client, pid).json() == {"saved": True, "notify": True, "saved_count": 2}


def test_notify_off_keeps_saved(conn, client, me, make, fake_clock):
    pid = make()
    save(client, pid)
    fake_clock.now += timedelta(days=1)
    assert save(client, pid, notify=False).json() == {"saved": True, "notify": False, "saved_count": 1}
    assert saved(conn, me) == [(pid, False, AT)]  # 담은 날은 그대로다


def test_save_closed_program(conn, client, me, make, fake_clock):
    pid = make(apply_end="2026-10-25")  # 마감이 지난 것도 담는다(관심 탭의 되돌리기)
    assert save(client, pid).json() == {"saved": True, "notify": True, "saved_count": 1}


def test_unsave_keeps_checks(conn, client, me, make):
    pid = make(facts=TASKS)
    save(client, pid)
    check(client, pid, 1)
    assert unsave(client, pid).json() == UNSAVED
    assert unsave(client, pid).json() == UNSAVED  # 담지 않았어도 같은 모양
    assert saved(conn, me) == []
    assert checks(conn, me) == [(pid, 1, "재학증명서 발급")]  # 다시 담으면 그대로 보인다


def test_check_task(conn, client, me, make):
    pid = make(facts=TASKS)
    error(check(client, pid, 1), 409, "not_saved")
    save(client, pid)
    error(check(client, pid, 3), 404, "task_not_found")
    assert check(client, pid, 2).json() == {"done": True}
    assert checks(conn, me) == [(pid, 2, "서류 내기")]  # 그때의 할 일 글자를 함께 둔다
    assert check(client, pid, 2, done=False).json() == {"done": False}
    assert checks(conn, me) == []


def test_rep_changed(conn, client, me, make, fake_clock):
    # 옛 식별자로 남긴 줄도 같은 대표의 줄로 보고, 줄을 늘리지 않고 그 줄을 고친다(4-1절, S22 리뷰)
    old, rep = make(facts=TASKS), make(facts=TASKS)
    save(client, old)
    check(client, old, 1)
    conn.execute(notices.update().where(notices.c.id == old).values(rep_id=rep))
    fake_clock.now += timedelta(days=1)
    # 대표가 아닌 식별자(old)로 불러도 지금의 대표로 본다
    assert save(client, old).json() == {"saved": True, "notify": True, "saved_count": 1}
    assert save(client, rep, notify=False).json() == {"saved": True, "notify": False, "saved_count": 1}
    assert saved(conn, me) == [(old, False, AT)]  # 줄이 늘지 않고 담은 날도 그대로다
    assert check(client, old, 1).json() == {"done": True}  # 409가 아니다
    assert checks(conn, me) == [(old, 1, "재학증명서 발급")]
    check(client, old, 1, done=False)
    assert checks(conn, me) == []
    assert unsave(client, old).json() == UNSAVED
    assert saved(conn, me) == []


def test_students_only(conn, client, login, make):
    pid = make(facts=TASKS)
    login(add_user(conn, email="s26apitest03@gmail.com", role="alumni"))
    for response in (save(client, pid), unsave(client, pid), check(client, pid, 1)):
        error(response, 403, "students_only")


def test_user_gone(conn, client, login, make):
    # 로그인을 확인한 뒤 같은 사람의 탈퇴가 먼저 확정되면 users 줄이 없다
    login(-1)
    error(save(client, make()), 401, "not_logged_in")


def test_response_shapes_in_openapi():
    # types.ts를 /openapi.json에서 만든다(base 6-3절)
    paths = app.openapi()["paths"]
    for path, method in [("save", "put"), ("save", "delete"), ("tasks/{no}", "put")]:
        response = paths[f"/api/programs/{{program_id}}/{path}"][method]["responses"]["200"]
        assert "$ref" in response["content"]["application/json"]["schema"]


def test_program_not_found(conn, client, me, make):
    hidden, kor = make(category="화면에서 뺌"), make(category="한국어·문화")  # 내국인에게 한국어·문화는 보이지 않는다
    for pid in (hidden, kor, 2**63 - 1):
        for response in (save(client, pid), unsave(client, pid), check(client, pid, 1)):
            error(response, 404, "program_not_found")
    assert save(client, 2**63).status_code == 422  # bigint 밖을 DB에 넘기면 500이다(S23 리뷰)
    assert client.put(f"/api/programs/{hidden}/save", json={"me_id": mine(), "notify": "false"}).status_code == 422


# me_id(6-4~6-6절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 담기·해제·체크·판정이 새 계정에 닿지 않는다.
# 담기·체크·판정은 본문에, 해제는 본문이 없어 쿼리에 싣는다.
def with_me_id(client, pid, me_id):
    return {
        "save": client.put(f"/api/programs/{pid}/save", json={"me_id": me_id, "notify": True}),
        "check": client.put(f"/api/programs/{pid}/tasks/1", json={"me_id": me_id, "done": True}),
        "judge": client.post(f"/api/programs/{pid}/judge", json={"me_id": me_id}),
        "unsave": client.delete(f"/api/programs/{pid}/save", params={"me_id": me_id}),
    }


# 계정 확인이 졸업생 확인(403)·찾기(404)보다 먼저이고, users 줄을 읽기 전에 거절한다.
def test_other_account_is_409_and_nothing_changes(conn, client, login, make):
    pid = make(facts=TASKS)
    me, other = add_user(conn, email="s61apitest01@gmail.com"), add_user(conn, email="s61apitest02@gmail.com")
    alumni = add_user(conn, email="s61apitest03@gmail.com", role="alumni")
    keep(conn, me, pid)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    for session in (me, alumni):  # 졸업생이어도 403이 아니라 409다
        login(session)
        for name, response in with_me_id(client, pid, other).items():
            assert (name, response.status_code, response.json()) == (name, 409, {"detail": {"code": "account_changed"}})
        for name, response in with_me_id(client, 2**63 - 1, other).items():  # 없는 프로그램이어도 404보다 먼저다
            assert (name, response.status_code, response.json()) == (name, 409, {"detail": {"code": "account_changed"}})
    assert sqls  # 앱 세션이 이 연결을 쓴다(retry_cleanup이 보낸 문장이 담긴다). 비어 있으면 아래 검사가 아무것도 못 잡는다
    assert not [sql for sql in sqls if "users" in sql]  # users 줄을 읽기 전에 거절한다
    assert (saved(conn, me), checks(conn, me), saved(conn, other), checks(conn, other)) == ([(pid, True, AT)], [], [], [])


def test_own_me_id_passes(conn, client, me, make):
    pid = make(facts=TASKS)
    assert {name: response.status_code for name, response in with_me_id(client, pid, me).items()} == {"save": 200, "check": 200, "judge": 200, "unsave": 200}
    assert (saved(conn, me), checks(conn, me)) == ([], [(pid, 1, "재학증명서 발급")])  # 해제해도 체크는 남는다


# strict라서 자기 번호와 같은 실수·글자도 422다(strict가 없으면 5.0이 5로 바뀐다).
@pytest.mark.parametrize("kind", ["missing", "null", "text", "true", "float", "same_float"])
def test_me_id_must_be_int_in_body(conn, client, me, make, kind):
    pid = make(facts=TASKS)
    keep(conn, me, pid)
    me_ids = {"null": None, "text": str(me), "true": True, "float": me + 0.5, "same_float": float(me)}
    extra = {} if kind == "missing" else {"me_id": me_ids[kind]}
    for response in (
        client.put(f"/api/programs/{pid}/save", json={"notify": False} | extra),
        client.put(f"/api/programs/{pid}/tasks/1", json={"done": True} | extra),
        client.post(f"/api/programs/{pid}/judge", json=extra),
    ):
        assert response.status_code == 422
    assert (saved(conn, me), checks(conn, me)) == ([(pid, True, AT)], [])


@pytest.mark.parametrize("params", [{}, {"me_id": "abc"}, {"me_id": ""}])
def test_me_id_must_be_int_in_query(conn, client, me, make, params):
    pid = make()
    keep(conn, me, pid)
    assert client.delete(f"/api/programs/{pid}/save", params=params).status_code == 422
    assert saved(conn, me) == [(pid, True, AT)]


@pytest.mark.parametrize("name", ["save", "unsave", "check", "judge"])
def test_login_comes_before_me_id(client, monkeypatch, name):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    response = {  # me_id 없이도 로그인이 먼저다
        "save": lambda: client.put("/api/programs/1/save", json={"notify": True}),
        "unsave": lambda: client.delete("/api/programs/1/save"),
        "check": lambda: client.put("/api/programs/1/tasks/1", json={"done": True}),
        "judge": lambda: client.post("/api/programs/1/judge", json={}),
    }[name]()
    assert (response.status_code, response.json()) == (401, {"detail": {"code": "not_logged_in"}})


def listed(client):
    response = client.get("/api/programs")
    assert response.status_code == 200
    body = response.json()
    assert len({p["id"] for p in body["items"]}) == len(body["items"])  # 마감 전에 담은 것도 한 번만
    return body["profile_ready"], {p["id"]: p for p in body["items"]}


def keep(conn, uid, pid, notify=True):
    conn.execute(saved_programs.insert().values(user_id=uid, program_id=pid, notify=notify, saved_at=AT))


def test_list(conn, client, login, make, fake_clock):
    uid = add_user(conn, email="s24apitest01@gmail.com", **READY)
    login(uid)
    no = make(facts=GRADE, apply_start="2026-10-20T09:00", apply_end="2026-10-30T18:00", category="장학")
    closed, closed_kept = make(apply_end="2026-10-25"), make(apply_end="2026-10-25")
    kept, old, rep = make(), make(), make()
    kor, kor_kept = make(category="한국어·문화"), make(category="한국어·문화")  # 내국인에게는 담았어도 없다(4-2절)
    keep(conn, uid, closed_kept, notify=False)
    keep(conn, uid, kept)
    keep(conn, uid, kor_kept)
    keep(conn, uid, old)
    keep(conn, uid, rep, notify=False)
    conn.execute(notices.update().where(notices.c.id == old).values(rep_id=rep))  # 담은 뒤 대표가 바뀌어 rep에 두 줄
    ready, items = listed(client)
    assert ready is True
    # 담지 않은 지난 것과 대표가 아닌 것은 없다. 개발 DB에 적재한 공지가 있어도 깨지지 않게 만든 것만 본다
    assert set(items) & {no, closed, closed_kept, kept, old, rep, kor, kor_kept} == {no, closed_kept, kept, rep}
    assert items[no] == {
        "id": no, "title": "제목", "dept": "부서", "category": "sch", "summary": "한 줄 요약", "info": "30명",
        "apply_start": "2026-10-20", "apply_end": "2026-10-30T18:00", "until_filled": False, "posted_at": None, "closed": False,
        "views": 0, "saved_count": 0, "saved": False, "notify": None,
        "verdict": "no", "reason": "나의 학년 4학년 · 1~3학년 대상", "needs_original": False, "original_blocked": False,
        "check_conds": [],
    }  # 6-2절 칸이 모두 있다. 원문 확인 필요 두 칸은 카드 문구가 쓴다(결정 2026-10-26-card-verdict-wording)
    assert {k: items[closed_kept][k] for k in ("closed", "saved", "notify")} == {"closed": True, "saved": True, "notify": False}
    assert {k: items[kept][k] for k in ("saved", "notify", "saved_count")} == {"saved": True, "notify": True, "saved_count": 1}
    # 겹친 두 줄 가운데 하나라도 알림을 켰으면 켠 것이다(S24 AI가 정함)
    assert {k: items[rep][k] for k in ("saved", "notify", "saved_count")} == {"saved": True, "notify": True, "saved_count": 1}


def test_list_needs_original(conn, client, login, make, fake_clock):
    # 정보 위치가 '이미지만'이고 글자를 읽은 받은 파일이 없으면 '원문 확인 필요'로 확인 필요다(4-3절)
    login(add_user(conn, email="s24apitest02@gmail.com", **READY))
    plain, picture, read_ok = make(facts=ANYONE), make(facts=ANYONE, info_location="이미지만"), make(facts=ANYONE, info_location="이미지만")
    conn.execute(notice_files.insert().values(notice_id=read_ok, ord=1, kind="image", status="받음", has_text=True))
    _, items = listed(client)
    assert [items[p]["verdict"] for p in (plain, picture, read_ok)] == ["ok", "check", "ok"]
    assert [items[p]["needs_original"] for p in (plain, picture, read_ok)] == [False, True, False]  # 카드가 '원문 확인 필요'를 가른다
    assert [items[p]["check_conds"] for p in (plain, picture, read_ok)] == [[], ["원문 확인 필요"], []]


def test_list_check_conds(conn, client, login, make, fake_clock):
    # '담당자 문의 필요' 카드의 말풍선(v2 checkWhy): 내 정보로 판단할 수 없는 조건의 칩 이름을 줄 순서대로, 같은 이름은 한 번만.
    # 확인 필요가 아닌 판정은 빈 목록이다(미충족이 함께 있으면 지원 불가라 말풍선이 없다)
    login(add_user(conn, email="s24apitest06@gmail.com", **READY))
    course = {"type": "history", "text": "경영정보 교과목 이수", "value": None}
    unknown = [course, {"type": "unresolved", "text": "학과장 추천을 받은 학생", "label": "학과장 추천", "value": None}, course]
    check, no = make(facts=FACTS | {"conds": unknown}), make(facts=FACTS | {"conds": unknown + GRADE["conds"]})
    _, items = listed(client)
    assert (items[check]["verdict"], items[check]["check_conds"]) == ("check", ["경영정보 교과목 이수", "학과장 추천"])
    assert (items[no]["verdict"], items[no]["check_conds"]) == ("no", [])


def test_profile_ready(conn, client, login):
    uid = add_user(conn, email="s24apitest03@gmail.com", **READY | {"semesters_done": 0})
    login(uid)
    assert listed(client)[0] is True  # 이수 학기 0(1학기 차)도 값이 있다
    for blank in ("department", "semesters_done", "adm_year"):
        conn.execute(users.update().where(users.c.id == uid).values(READY | {blank: None}))
        assert listed(client)[0] is False


def test_list_students_only(conn, client, login):
    login(add_user(conn, email="s24apitest04@gmail.com", role="alumni"))
    error(client.get("/api/programs"), 403, "students_only")
    response = app.openapi()["paths"]["/api/programs"]["get"]["responses"]["200"]  # types.ts를 만든다(base 6-3절)
    assert "$ref" in response["content"]["application/json"]["schema"]


def test_list_intl_sees_kor(conn, client, login, make, fake_clock):
    # 한국어·문화는 유학생 재학생에게 보인다(4-2절, PLAN-407). 담은 지난 것도 보인다
    uid = add_user(conn, email="s24apitest05@gmail.com", is_intl=True, **READY)
    login(uid)
    kor, kor_kept = make(category="한국어·문화"), make(category="한국어·문화", apply_end="2026-10-25")
    keep(conn, uid, kor_kept)
    _, items = listed(client)
    assert [(items[p]["category"], items[p]["saved"]) for p in (kor, kor_kept)] == [("kor", False), ("kor", True)]


def detail(client, pid):
    response = client.get(f"/api/programs/{pid}")
    assert response.status_code == 200
    return response.json()


def viewed(conn, uid):
    c = program_views.c
    return conn.execute(select(c.program_id, c.viewed_at).where(c.user_id == uid).order_by(c.program_id)).all()


def test_detail(conn, client, login, make, fake_clock):  # 지금 2026-10-26 09:00
    uid = add_user(conn, email="s25apitest01@gmail.com", **READY)
    login(uid)
    tasks = TASKS["tasks"] + [{"ord": 3, "date": "2026-10-30", "text": "포털에서 신청서 제출"}]
    facts = GRADE | {"fields": [["모집 인원", "30명"]], "tasks": tasks}
    pid = make(facts=facts, apply_start="2026-10-20T09:00", apply_end="2026-10-30T18:00", category="장학")
    # 대신 지원은 같은 카테고리의 지원 가능 가운데 마감이 가장 빠른 것이다. 적재한 공지보다 빠르게 오늘 아침으로 둔다
    sooner, later = make(facts=ANYONE, apply_end="2026-10-26T09:30", category="장학"), make(facts=ANYONE, apply_end="2026-11-03", category="장학")
    keep(conn, uid, pid)
    for no, text in [(1, "재학증명서 발급"), (3, "다시 추출하기 전 글자")]:
        conn.execute(task_checks.insert().values(user_id=uid, program_id=pid, task_no=no, task_text=text, done_at=AT))
    got = detail(client, pid)
    _, items = listed(client)
    assert got == items[pid] | {  # 6-2절 줄의 칸이 목록과 같다(목록도 이번 조회를 센다)
        "views": 1, "saved": True, "notify": True, "verdict": "no", "reason": "나의 학년 4학년 · 1~3학년 대상",
        "url": "https://example.kookmin.ac.kr/1", "needs_original": False, "original_blocked": False, "left_out": [], "summary_table": [["모집 인원", "30명"]], "others": [],
        "conds": [{"label": "1~3학년", "state": "fail", "tone": "sem", "tip": "나의 학년 4학년 · 1~3학년 대상"}],
        "asks": [],
        "alt": items[sooner],
        "tasks": [  # 끝낸 표시의 글자가 지금 글자와 다르면 끝내지 않은 것이다. 마감일과 같은 날이면 is_deadline
            {"no": 1, "date": "2026-10-28", "text": "재학증명서 발급", "done": True, "is_deadline": False},
            {"no": 2, "date": None, "text": "서류 내기", "done": False, "is_deadline": False},
            {"no": 3, "date": "2026-10-30", "text": "포털에서 신청서 제출", "done": False, "is_deadline": True},
        ],
    }
    assert items[pid]["views"] == 1 and later in items
    assert detail(client, sooner)["alt"] is None  # 지원 불가가 아니면 없다
    unsave(client, pid)
    assert [t["done"] for t in detail(client, pid)["tasks"]] == [False, False, False]  # 담았고 끝냈을 때만 참


def test_detail_no_facts(conn, client, login, make):
    # AI 추출 실패·명단 글(5절)도 상세가 열린다
    login(add_user(conn, email="s25apitest02@gmail.com", **READY))
    got = detail(client, make(facts=None))
    assert {k: got[k] for k in ("summary", "summary_table", "tasks", "verdict", "alt")} == {
        "summary": None, "summary_table": [], "tasks": [], "verdict": "check", "alt": None,
    }
    assert [c["label"] for c in got["conds"]] == ["지원 자격 확인 필요"]


def test_detail_alumni(conn, client, login, make, fake_clock):
    # 졸업생에게는 판정·담기·준비할 일 칸이 없다(6-3절, PLAN-402)
    pid = make(facts=TASKS | {"fields": [["모집 인원", "30명"]]}, apply_end="2026-10-30T18:00", category="장학", info_location="이미지만")
    uid = add_user(conn, email="s25apitest03@gmail.com", role="alumni")
    login(uid)
    assert detail(client, pid) == {
        "id": pid, "title": "제목", "dept": "부서", "category": "sch", "apply_start": None, "apply_end": "2026-10-30T18:00",
        "until_filled": False, "closed": False, "url": "https://example.kookmin.ac.kr/1", "needs_original": True, "original_blocked": False, "left_out": [], "summary_table": [["모집 인원", "30명"]],
        "others": [],
    }
    assert viewed(conn, uid) == [(pid, AT)]  # 졸업생도 센다


def test_detail_original_blocked(conn, client, login, make):
    # 포스터·첨부가 학교 파일 서버의 robots.txt로 막혀(notice_files '허가 필요') 읽지 못했으면 화면이 까닭을 학교 정책이라고 쓴다
    login(add_user(conn, email="s25apitest09@gmail.com", **READY))
    blocked, failed, read_ok = (make(facts=ANYONE, info_location="이미지만") for _ in range(3))
    conn.execute(notice_files.insert().values(notice_id=blocked, ord=1, kind="image", status="허가 필요", has_text=False))
    conn.execute(notice_files.insert().values(notice_id=failed, ord=1, kind="image", status="실패", has_text=False))
    conn.execute(notice_files.insert().values(notice_id=read_ok, ord=1, kind="image", status="받음", has_text=True))
    got = [detail(client, p) for p in (blocked, failed, read_ok)]
    assert [(g["needs_original"], g["original_blocked"]) for g in got] == [(True, True), (True, False), (False, False)]


def test_detail_left_out(conn, client, login, make):
    # 적재가 facts.left_out에 적은 '가져오지 않은 것'(본교 첨부 portal, 학교 밖 link)을 그대로 넘긴다. 없으면 빈 목록(10/26 사용자)
    login(add_user(conn, email="s25apitest10@gmail.com", **READY))
    both, none = make(facts=ANYONE | {"left_out": ["portal", "link"]}), make(facts=ANYONE)
    assert [detail(client, p)["left_out"] for p in (both, none)] == [["portal", "link"], []]


def test_until_filled(conn, client, login, make):
    # 마감 날짜 없이 '채용 시까지'인 공지는 화면이 '채용 시 마감'을 보이도록 목록·상세에 until_filled가 참이다(10/25 사용자)
    login(add_user(conn, email="s25apitest10@gmail.com", **READY))
    filled, plain = make(facts=ANYONE | {"until_filled": True}), make(facts=ANYONE)
    _, items = listed(client)
    assert [items[p]["until_filled"] for p in (filled, plain)] == [True, False]
    assert [detail(client, p)["until_filled"] for p in (filled, plain)] == [True, False]


def test_detail_views(conn, client, login, make, fake_clock):
    pid = make()
    conn.execute(program_views.insert().values(user_id=add_user(conn, email="s25apitest04@gmail.com"), program_id=pid, viewed_at=AT))
    uid = add_user(conn, email="s25apitest05@gmail.com")
    login(uid)
    assert detail(client, pid)["views"] == 2  # 이번 조회를 센다
    fake_clock.now += timedelta(days=1)
    assert detail(client, pid)["views"] == 2  # 같은 사람이 두 번 열어도 1 는다
    assert viewed(conn, uid) == [(pid, AT)]  # 처음 연 기록 그대로다
    login(add_user(conn, email="s25apitest06@gmail.com", role="alumni"))
    detail(client, pid)
    login(uid)
    assert detail(client, pid)["views"] == 3  # 졸업생도 센다


def test_detail_rep(conn, client, login, make, fake_clock):
    # 대표가 아닌 식별자면 대표를 돌려주고, 기록은 대표로 남긴다(4-1절, S23에서 넘김)
    old, rep, child = make(), make(), make()
    uid = add_user(conn, email="s25apitest07@gmail.com")
    login(uid)
    detail(client, old)
    conn.execute(notices.update().where(notices.c.id.in_([old, child])).values(rep_id=rep))
    got = detail(client, child)
    assert (got["id"], got["views"]) == (rep, 1)  # 대표가 바뀌기 전에 연 기록이 있어 처음이 아니다
    assert viewed(conn, uid) == [(old, AT)]
    other = add_user(conn, email="s25apitest08@gmail.com")
    login(other)
    assert detail(client, child)["views"] == 2
    assert viewed(conn, other) == [(rep, AT)]


def test_detail_others(conn, client, login, make):
    # 같은 공지로 묶인 다른 글(대표를 가리키는 줄)의 게시판과 원문 주소를 대표의 상세에 보인다(10/25 사용자: 중복 공지는 합집합)
    rep = make(dept="경영대 공지", url="https://biz.kookmin.ac.kr/1")
    other = make(dept="전자공학부 취업정보", url="https://ee.kookmin.ac.kr/2")
    alone = make()
    conn.execute(notices.update().where(notices.c.id == other).values(rep_id=rep))
    shared = [{"dept": "전자공학부 취업정보", "url": "https://ee.kookmin.ac.kr/2"}]
    login(add_user(conn, email="s25apitest21@gmail.com", **READY))
    assert detail(client, rep)["others"] == shared
    assert detail(client, other)["others"] == shared  # 다른 글로 열어도 대표를 돌려준다
    assert detail(client, alone)["others"] == []
    login(add_user(conn, email="s25apitest22@gmail.com", role="alumni"))
    assert detail(client, rep)["others"] == shared  # 졸업생도 같다


def test_detail_not_found(conn, client, login, make):
    hidden, kor = make(category="화면에서 뺌"), make(category="한국어·문화")
    local, alumni = add_user(conn, email="s25apitest09@gmail.com"), add_user(conn, email="s25apitest10@gmail.com", role="alumni")
    for uid in (local, alumni):  # 한국어·문화는 내국인 재학생과 졸업생에게 404다(4-2절)
        login(uid)
        for pid in (hidden, kor, 2**63 - 1):
            error(client.get(f"/api/programs/{pid}"), 404, "program_not_found")
        assert viewed(conn, uid) == []  # 404에는 기록이 없다
    assert client.get(f"/api/programs/{2**63}").status_code == 422  # bigint 밖을 DB에 넘기면 500이다(S23 리뷰)
    login(add_user(conn, email="s25apitest11@gmail.com", is_intl=True))
    assert detail(client, kor)["category"] == "kor"


def test_detail_cross_site_not_viewed(conn, client, login, make):
    # 10/28 뒤 다른 *.kookmin.ac.kr 페이지의 <img>도 SameSite=Lax 쿠키를 싣는다. 응답은 주되 기록은 남기지 않는다
    pid = make()
    uid = add_user(conn, email="s25apitest12@gmail.com")
    login(uid)
    for site in ("same-site", "cross-site", "none"):
        response = client.get(f"/api/programs/{pid}", headers={"Sec-Fetch-Site": site})
        assert (response.status_code, response.json()["views"]) == (200, 0)
    assert viewed(conn, uid) == []
    assert client.get(f"/api/programs/{pid}", headers={"Sec-Fetch-Site": "same-origin"}).json()["views"] == 1


def test_detail_closed(conn, client, login, make, fake_clock):
    # 마감이 지난 것도 상세는 열린다(4-2절, PLAN-294). 담지 않았어도 같다
    pid = make(apply_end="2026-10-25")
    for uid in (add_user(conn, email="s25apitest13@gmail.com"), add_user(conn, email="s25apitest14@gmail.com", role="alumni")):
        login(uid)
        assert detail(client, pid)["closed"] is True


def test_detail_checks_after_rep_change(conn, client, login, make):
    # 대표가 바뀌어 한 순서에 체크가 둘이면 하나만 지금 글자와 같아도 끝낸 것이다
    uid = add_user(conn, email="s25apitest15@gmail.com", **READY)
    login(uid)
    tasks = [{"ord": 1, "date": "2026-10-30", "text": "재학증명서 발급"}]
    old, rep = make(facts=TASKS), make(facts=FACTS | {"tasks": tasks}, apply_end="2026-10-30")
    keep(conn, uid, rep)
    for pid, text in [(old, "재학증명서 발급"), (rep, "다시 추출하기 전 글자")]:
        conn.execute(task_checks.insert().values(user_id=uid, program_id=pid, task_no=1, task_text=text, done_at=AT))
    conn.execute(notices.update().where(notices.c.id == old).values(rep_id=rep))
    # 시각이 없는 마감도 같은 날이면 is_deadline이다
    assert detail(client, old)["tasks"] == [{"no": 1, "date": "2026-10-30", "text": "재학증명서 발급", "done": True, "is_deadline": True}]


def test_detail_user_gone(client, login, make):
    login(-1)  # 로그인을 확인한 뒤 같은 사람의 탈퇴가 먼저 확정됐다
    error(client.get(f"/api/programs/{make()}"), 401, "not_logged_in")


def test_detail_shapes_in_openapi():
    # types.ts를 /openapi.json에서 만든다(base 6-3절). 재학생·졸업생 두 모양이다
    schema = app.openapi()["paths"]["/api/programs/{program_id}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert [list(s) for s in schema["anyOf"]] == [["$ref"], ["$ref"]]


def judge(client, pid, body):
    return client.post(f"/api/programs/{pid}/judge", json={"me_id": mine()} | body)


def test_judge(conn, client, login, make, fake_clock):
    # 저장하지 않은 값으로 판정이 바뀌고 DB의 내 정보는 그대로다(6-6절, DEC-512)
    uid = add_user(conn, email="s27apitest01@gmail.com", **READY)
    login(uid)
    pid, other = make(facts=GRADE, category="장학"), make(facts=ANYONE, category="장학")
    response = judge(client, pid, {})
    assert response.status_code == 200
    assert response.json() == {k: v for k, v in detail(client, pid).items() if k in ("verdict", "reason", "conds", "asks", "alt")}
    assert response.json()["alt"]["id"] == other
    # 이수 학기 2면 2학년이다. 학년을 다시 계산하지 않으면 저장된 4학년으로 판정된다(S18 리뷰)
    assert judge(client, pid, {"semesters_done": 2}).json() == {
        "verdict": "ok", "reason": None, "conds": [{"label": "1~3학년", "state": "pass", "tone": "sem", "tip": "나의 학년 2학년"}],
        "asks": [], "alt": None,
    }
    assert conn.scalar(select(users.c.semesters_done).where(users.c.id == uid)) == 6
    # 학과는 student 밖의 칸이다. student 안에 얹으면 저장된 학과로 판정된다
    major = make(facts=FACTS | {"conds": [{"type": "major", "text": "경영정보학부", "value": {"majors": ["경영정보학부"]}}]})
    assert [judge(client, major, body).json()["verdict"] for body in ({}, {"department": "경영학부"})] == ["ok", "no"]


def test_judge_errors(conn, client, me, make):
    pid = make(facts=GRADE)
    assert judge(client, pid, {"income": 11}).status_code == 422
    for bad in ("5", "null"):  # 본문이 dict가 아니면 validate_patch 전에 422다(S13)
        assert client.post(f"/api/programs/{pid}/judge", content=bad, headers={"content-type": "application/json"}).status_code == 422
    response = judge(client, pid, {"gpa": 3.5})  # opt_info에 동의하지 않았다
    assert (response.status_code, response.json()) == (403, {"detail": {"code": "consent_required", "consent": "opt_info"}})
    response = judge(client, pid, {"grade": 2})
    assert (response.status_code, response.json()) == (403, {"detail": {"code": "not_allowed", "field": "grade"}})
    for missing in (make(category="화면에서 뺌"), 2**63 - 1):
        error(judge(client, missing, {}), 404, "program_not_found")
    paths = app.openapi()["paths"]  # types.ts를 /openapi.json에서 만든다(base 6-3절)
    assert "$ref" in paths["/api/programs/{program_id}/judge"]["post"]["responses"]["200"]["content"]["application/json"]["schema"]


def test_judge_alumni(conn, client, login, make):
    # 졸업생은 값을 검사하기 전에 403이다(10절 '졸업생')
    login(add_user(conn, email="s27apitest02@gmail.com", role="alumni"))
    error(judge(client, make(facts=GRADE), {"income": 99}), 403, "students_only")


GPA = FACTS | {"conds": [{"type": "gpa", "text": "평균 학점 2.5 이상", "value": {"min": 2.5, "scope": "cumulative"}}]}


def gain(client):
    response = client.get("/api/programs/gain")  # {id}로 잡히면 422다
    assert response.status_code == 200
    return response.json()


def test_gain(conn, client, login, make, fake_clock):
    # 4-2절로 거른 프로그램(마감 전, 한국어·문화는 유학생에게만)만 센다(4-7절).
    # 개발 DB에 적재한 공지가 있어도 깨지지 않게 만들기 전과 견준다. 둘 다 opt_info에 동의하지 않아 평균 학점이 빈 값이다
    local = add_user(conn, email="s28apitest01@gmail.com", **READY)
    intl = add_user(conn, email="s28apitest02@gmail.com", is_intl=True, **READY)
    before = {}
    for uid in (local, intl):
        login(uid)
        before[uid] = gain(client)
    make(facts=GPA)
    make(facts=GPA, apply_end="2026-10-25")  # 마감이 지났다
    make(facts=GPA, category="한국어·문화")
    make(facts=GPA | {"conds": GPA["conds"] + GRADE["conds"]})  # 4학년이라 이미 지원 불가(DIFF-293)
    for uid, n in ((local, 1), (intl, 2)):
        login(uid)
        was = before[uid]
        assert gain(client) == {"by_field": was["by_field"] | {"gpa": was["by_field"]["gpa"] + n}, "unknown_total": was["unknown_total"] + n}


def plans(client):
    response = client.get("/api/me/plans")
    assert response.status_code == 200
    return response.json()


def test_plans(conn, client, login, make, fake_clock):  # 지금 2026-10-26 09:00
    uid = add_user(conn, email="s28apitest03@gmail.com", **READY)
    login(uid)
    assert plans(client) == {"programs": [], "tasks": []}
    tasks = TASKS["tasks"] + [{"ord": 3, "date": "2026-10-30", "text": "포털에서 신청서 제출"}]
    timed = make(facts=FACTS | {"tasks": tasks}, apply_start="2026-10-20T09:00", apply_end="2026-10-30T18:00", category="장학")
    closed = make(apply_end="2026-10-15", category="국제교류")
    unknown = make(apply_start="2026-10-20")  # 마감을 모른다
    make()  # 담지 않았다
    # 담은 뒤 보이지 않게 된 것(내국인의 한국어·문화, 화면에서 뺀 공지)은 없다(S26에서 넘김)
    for pid in (timed, closed, unknown, make(category="한국어·문화"), make(category="화면에서 뺌")):
        keep(conn, uid, pid)
    for no, text in [(1, "재학증명서 발급"), (3, "다시 추출하기 전 글자")]:
        conn.execute(task_checks.insert().values(user_id=uid, program_id=timed, task_no=no, task_text=text, done_at=AT))
    assert plans(client) == {
        "programs": [  # 막대는 날짜만이다(결정 기록 2026-10-19-plans-bar-end-date-only.md)
            {"id": timed, "title": "제목", "category": "sch", "bar_start": "2026-10-20", "bar_end": "2026-10-30", "closed": False},
            {"id": closed, "title": "제목", "category": "intl", "bar_start": "2026-10-12", "bar_end": "2026-10-15", "closed": True},
            {"id": unknown, "title": "제목", "category": None, "bar_start": None, "bar_end": None, "closed": False},
        ],
        "tasks": [  # 상세의 준비할 것과 같다
            {"program_id": timed, "no": 1, "date": "2026-10-28", "text": "재학증명서 발급", "done": True, "is_deadline": False},
            {"program_id": timed, "no": 2, "date": None, "text": "서류 내기", "done": False, "is_deadline": False},
            {"program_id": timed, "no": 3, "date": "2026-10-30", "text": "포털에서 신청서 제출", "done": False, "is_deadline": True},
        ],
    }


def test_plans_rep_changed(conn, client, login, make):
    # 대표가 바뀌기 전 식별자로 담고 끝낸 것도 지금의 대표로 한 번만 나온다(4-1절)
    uid = add_user(conn, email="s28apitest04@gmail.com", **READY)
    login(uid)
    old, rep = make(facts=TASKS), make(facts=TASKS)
    keep(conn, uid, old)
    keep(conn, uid, rep)
    conn.execute(task_checks.insert().values(user_id=uid, program_id=old, task_no=1, task_text="재학증명서 발급", done_at=AT))
    conn.execute(notices.update().where(notices.c.id == old).values(rep_id=rep))
    got = plans(client)
    assert [p["id"] for p in got["programs"]] == [rep]
    assert [(t["program_id"], t["no"], t["done"]) for t in got["tasks"]] == [(rep, 1, True), (rep, 2, False)]


def test_gain_plans_alumni(conn, client, login):
    login(add_user(conn, email="s28apitest05@gmail.com", role="alumni"))
    for path in ("/api/programs/gain", "/api/me/plans"):
        error(client.get(path), 403, "students_only")
        response = app.openapi()["paths"][path]["get"]["responses"]["200"]  # types.ts를 만든다(base 6-3절)
        assert "$ref" in response["content"]["application/json"]["schema"]


def test_plans_start_after_end(conn, client, login, make):
    # AI가 시작일을 마감보다 늦게 뽑았으면 시작일이 없는 것으로 본다. 거꾸로 된 막대는 달력이 그리지 못한다(S28 리뷰)
    uid = add_user(conn, email="s28apitest06@gmail.com", **READY)
    login(uid)
    keep(conn, uid, make(apply_start="2026-11-05", apply_end="2026-10-30T18:00"))
    [p] = plans(client)["programs"]
    assert (p["bar_start"], p["bar_end"]) == ("2026-10-27", "2026-10-30")


def pick(client, **params):
    response = client.get("/api/programs/pick", params=params)  # {id}로 잡히면 422다
    assert response.status_code == 200
    return [p["id"] for p in response.json()["items"]]


def test_pick(conn, client, login, make, fake_clock):
    # 마감이 지난 것을 포함한 보이는 프로그램에서 제목·부서로 찾는다(6-9절). 검색어는 홈 검색처럼 앞뒤 빈칸을 빼고
    # 영문 대소문자를 가리지 않는다(3-2절). 적재한 공지가 있어도 깨지지 않게 겹치지 않는 글자로 찾는다
    login(add_user(conn, email="s29apitest01@gmail.com"))  # 내국인 재학생
    closed = make(title="s29찾기 지난 것", apply_end="2026-10-01", posted_at=date(2026, 9, 1), category="장학")
    in_dept = make(title="다른 제목", dept="s29찾기 부서", posted_at=date(2026, 9, 2))
    make(title="s29찾기 뺌", category="화면에서 뺌", posted_at=date(2026, 9, 3))
    make(title="s29찾기 한국어", category="한국어·문화", posted_at=date(2026, 9, 4))  # 내국인에게 보이지 않는다
    child = make(title="s29찾기 대표 아님", posted_at=date(2026, 9, 5))
    conn.execute(notices.update().where(notices.c.id == child).values(rep_id=closed))
    no_date = make(title="s29찾기 게시일 모름")
    latest = make(title="s29 가장 늦은 공지", posted_at=date(2099, 1, 1))  # 적재한 공지보다 늦게 둔다
    assert pick(client, q="  S29찾기 ") == [in_dept, closed, no_date]  # 게시일이 늦은 순, 모르면 맨 뒤
    response = client.get("/api/programs/pick", params={"q": "s29찾기 지난"})
    assert response.json() == {"items": [{"id": closed, "title": "s29찾기 지난 것", "category": "sch", "dept": "부서", "posted_at": "2026-09-01"}]}
    assert pick(client)[0] == pick(client, q="   ")[0] == latest  # 검색어가 비면 모두


def test_pick_literal(conn, client, login, make):
    # %·_도 글자 그대로 찾는다. LIKE로 찾으면 "100%"가 "1000"에, "a_b"가 "axb"에 걸리고 "%"는 모두에 걸린다
    login(add_user(conn, email="s29apitest02@gmail.com"))
    pct, under, plain, axb = make(title="s29 참가비 100% 지원"), make(title="s29 a_b"), make(title="s29 참가비 1000 지원"), make(title="s29 axb")
    made = {pct, under, plain, axb}
    assert [set(pick(client, q=q)) & made for q in ("100%", "a_b", "%", "_")] == [{pct}, {under}, {pct}, {under}]


def test_pick_category(conn, client, login, make):
    login(add_user(conn, email="s29apitest03@gmail.com"))
    sch = make(title="s29분류", category="장학")
    make(title="s29분류", category="취업·인턴")
    make(title="s29분류")  # 카테고리를 못 정한 공지
    assert pick(client, q="s29분류", category="sch") == [sch]
    for bad in ({"category": "장학"}, {"category": "SCH"}, {"category": ""}, {"q": "s29\x00"}):  # NUL은 PostgreSQL이 받지 않아 500이 된다
        assert client.get("/api/programs/pick", params=bad).status_code == 422


def test_pick_series(conn, client, login, make):
    # 같은 series_key는 게시일이 가장 늦은 것 하나, 빈 series_key는 각각 하나다. 검색어로 거른 뒤 고른다(2026-10-21 개발자 정함)
    login(add_user(conn, email="s29apitest04@gmail.com"))
    old = make(title="s29묶음 2025 하계", series_key="s29-summer", posted_at=date(2025, 6, 1))
    new = make(title="s29묶음 2026 하계", series_key="s29-summer", posted_at=date(2026, 6, 1))
    make(title="s29묶음 2027 하계", series_key="s29-summer", posted_at=date(2027, 6, 1), category="화면에서 뺌")  # 보이지 않으면 후보가 아니다
    a, b = make(title="s29묶음 겨울", posted_at=date(2026, 1, 1)), make(title="s29묶음 겨울", posted_at=date(2026, 1, 1), series_key="")
    assert pick(client, q="s29묶음") == [new, b, a]  # 게시일이 같으면 나중에 넣은 것이 앞이다
    assert pick(client, q="s29묶음 2025") == [old]


def test_pick_limit_and_who(conn, client, login, make):
    # 게시일이 늦은 순 50개. 졸업생도 쓰고(6-1절 표) 한국어·문화는 유학생 재학생에게만 보인다(4-2절)
    made = [make(title="s29많이", posted_at=date(2026, 9, 1)) for _ in range(51)]
    kor = make(title="s29많이 한국어", category="한국어·문화", posted_at=date(2026, 9, 2))
    login(add_user(conn, email="s29apitest05@gmail.com", role="alumni"))
    assert pick(client, q="s29많이") == sorted(made, reverse=True)[:50]
    login(add_user(conn, email="s29apitest06@gmail.com", is_intl=True))
    assert pick(client, q="s29많이")[0] == kor
    response = app.openapi()["paths"]["/api/programs/pick"]["get"]["responses"]["200"]  # types.ts를 만든다(base 6-3절)
    assert "$ref" in response["content"]["application/json"]["schema"]


def test_pick_user_gone(client, login):
    login(-1)  # 로그인을 확인한 뒤 같은 사람의 탈퇴가 먼저 확정됐다
    error(client.get("/api/programs/pick"), 401, "not_logged_in")


def test_verdicts(conn, client, login, make):
    # notify가 부르는 판정(8절)은 상세 API의 판정과 같다. 키는 brief처럼 지금 대표이고 보이지 않는 것은 없다
    uid = add_user(conn, email="s38apitest01@gmail.com", **READY)
    login(uid)
    ok, no, need_info, check = make(facts=ANYONE), make(facts=GRADE), make(facts=GPA), make(facts=ANYONE, info_location="이미지만")
    child, kor, hidden = make(), make(category="한국어·문화"), make(category="화면에서 뺌")
    conn.execute(notices.update().where(notices.c.id == child).values(rep_id=ok))
    got = verdicts(conn, uid, [child, no, need_info, check, kor, hidden])
    assert got == {ok: "ok", no: "no", need_info: "need_info", check: "check"}
    assert got == {pid: detail(client, pid)["verdict"] for pid in got}
    alum = add_user(conn, email="s38apitest02@gmail.com", role="alumni")
    assert verdicts(conn, alum, [ok]) == verdicts(conn, -1, [ok]) == {}  # 졸업생과 없는 사람 번호(탈퇴)는 판정하지 않는다


def test_ask_field_is_profile_field():
    # '입력하기'가 field로 항목 창을 연다. 판정이 내는 칸만 OpenAPI에 나와야 화면 자료형이 항목 창 이름과 맞는지 tsc가 본다(F42 ②)
    field = app.openapi()["components"]["schemas"]["Ask"]["properties"]["field"]
    assert sorted(field.get("enum", [])) == sorted(f for f, _ in ASKS.values())


def test_guide_and_no_conds_verdicts(conn, client, login, make):
    # 결정 2026-10-24-fewer-check-verdicts: 안내 공지는 판정 없음, 본문을 다 읽었는데 조건이 없으면 '공지에 지원 조건 없음'
    login(add_user(conn, email="s24apitest31@gmail.com", **READY))
    unsure = [{"type": "unresolved", "text": "편입생 제외", "value": None}]
    guide = make(facts=FACTS | {"notice_type": "안내", "conds": unsure})
    # 결정 2026-10-25-guide-notice-not-eligible: 대상이 아닌 학생(1~3학년 대상을 보는 4학년)에게는 지원 불가와 걸린 칩만
    not_for_me = make(facts=FACTS | {"notice_type": "안내", "conds": GRADE["conds"] + unsure})
    no_conds, cut = make(facts=FACTS | {"read_all": True}), make(facts=FACTS | {"read_all": False})
    picture = make(facts=FACTS | {"read_all": True}, info_location="이미지만")
    _, items = listed(client)
    assert [items[p]["verdict"] for p in (guide, no_conds, cut, picture, not_for_me)] == ["guide", "no_conds", "check", "check", "no"]
    assert {k: detail(client, guide)[k] for k in ("verdict", "reason", "conds", "asks")} == {
        "verdict": "guide", "reason": None, "conds": [], "asks": []}
    assert [c["label"] for c in detail(client, not_for_me)["conds"]] == ["1~3학년"]
    assert {k: detail(client, no_conds)[k] for k in ("verdict", "conds")} == {"verdict": "no_conds", "conds": []}
