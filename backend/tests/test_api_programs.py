"""programs API(server.md S26, programs 명세 4-1·4-8·6-4·6-5·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다(로그인 시험은 S9의 test_account_session.py).
"""

from datetime import timedelta

import pytest
from sqlalchemy import select
from test_programs_query import FACTS, make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account.session import current_user
from konnect.api.main import app
from konnect.core.tables.notices import notices
from konnect.core.tables.programs import saved_programs, task_checks

TASKS = FACTS | {"tasks": [{"ord": 1, "date": "2026-10-28", "text": "재학증명서 발급"}, {"ord": 2, "date": None, "text": "서류 내기"}]}
UNSAVED = {"saved": False, "notify": None, "saved_count": 0}


@pytest.fixture
def login(client, monkeypatch):
    """login(사람 번호) 뒤의 요청은 그 사람이 보낸 것이다."""
    return lambda uid: monkeypatch.setitem(app.dependency_overrides, current_user, lambda: uid)


@pytest.fixture
def me(conn, login):
    uid = add_user(conn, email="s26apitest01@gmail.com")  # 내국인 재학생
    login(uid)
    return uid


def save(client, pid, notify=True):
    return client.put(f"/api/programs/{pid}/save", json={"notify": notify})


def unsave(client, pid):
    return client.delete(f"/api/programs/{pid}/save")


def check(client, pid, no, done=True):
    return client.put(f"/api/programs/{pid}/tasks/{no}", json={"done": done})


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
    assert client.put(f"/api/programs/{hidden}/save", json={"notify": "false"}).status_code == 422
