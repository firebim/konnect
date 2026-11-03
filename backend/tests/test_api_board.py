"""Board 목록·상세·글쓰기 API(server.md S63, v2-1106 명세 3-4절·4절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다. 가짜 시계는 2026-10-26 9시(한국)다.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select
from test_api_programs import error, login, mine  # noqa: F401  login은 시험 도구다
from test_tables_account import add_user

from konnect.community import board
from konnect.core import clock
from konnect.core.tables.community import board_posts, board_reactions


@pytest.fixture(autouse=True)
def auth_secret(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없어 로그인 전 401 시험이 RuntimeError가 난다


JOB = {"cat": "job", "sub": "인턴", "target": "student", "title": "서비스 기획 인턴 1명", "schedule": "11/15(토) 마감", "body": "하는 일"}


def person(conn, n, role="alumni", **values):
    return add_user(conn, email=f"s63board{n:02}@gmail.com", role=role, **values)


def post(conn, author, cat="job", sub="인턴", minutes=0, **values):
    """Board 글 번호. 올린 때는 지금부터 `minutes`분 뒤다. 채용은 대상이 기본 재학생이다."""
    row = {"author_id": author, "cat": cat, "sub": sub, "target": "student" if cat == "job" else None,
           "title": f"{cat} {sub}", "body": "본문", "created_at": clock.now() + timedelta(minutes=minutes)}
    return conn.scalar(board_posts.insert().values(row | values).returning(board_posts.c.id))


def event(conn, minutes=0, **values):
    """운영팀 행사(쓴 사람 없음)."""
    return post(conn, None, "event", "홈커밍", minutes, host="경영정보학부", **values)


def ids(client, tab):
    got = client.get("/api/board", params={"tab": tab})
    assert got.status_code == 200
    return [x["id"] for x in got.json()["items"]]


def write(client, me_id=None, **values):
    return client.post("/api/board", params={"me_id": mine() if me_id is None else me_id}, json=JOB | values)


def count(conn):
    return conn.scalar(select(func.count()).select_from(board_posts))


def test_tabs_latest_first(conn, client, login, fake_clock):
    alum = person(conn, 1)
    login(alum)
    ev = event(conn, minutes=1)
    job = post(conn, alum, minutes=3)
    wed = post(conn, alum, "occasion", "결혼", minutes=2)
    meet = post(conn, alum, "meetup", "취미", minutes=4)
    tie = post(conn, alum, "job", "알바", minutes=3, target="alumni")  # 같은 때면 나중에 넣은 것이 먼저
    assert ids(client, "konnect") == [tie, job, ev]  # 행사·채용
    assert ids(client, "news") == [meet, wed]  # 경조사·모임


def test_shape(conn, client, login, fake_clock):
    alum = person(conn, 1, name="김선배", department="경영정보학부", adm_year=2015)
    viewer = person(conn, 2)
    job = post(conn, alum, title="서비스 기획 인턴", schedule="11/15(토) 마감", body="하는 일", target="anyone")
    ev = event(conn, title="홈커밍데이", schedule="11/6 18:00 본관", due=date(2026, 11, 6), minutes=1)
    for uid in (alum, viewer):
        conn.execute(board_reactions.insert().values(post_id=job, user_id=uid, created_at=clock.now()))
    login(viewer)
    got = client.get(f"/api/board/{job}").json()
    assert got == {
        "id": job, "cat": "job", "sub": "인턴", "target": "anyone", "title": "서비스 기획 인턴", "schedule": "11/15(토) 마감",
        "due": None, "host": None, "body": "하는 일", "created_at": "2026-10-26T09:00:00+09:00",
        "author": {"id": alum, "name": "김선배", "role": "alumni", "department": "경영정보학부", "adm_year": 2015, "photo_url": None},
        "reactions": 2, "reacted": True, "mine": False, "request": None,
    }
    assert client.get("/api/board", params={"tab": "konnect"}).json()["items"][1] == got  # 목록 한 줄도 같은 모양
    shown = client.get(f"/api/board/{ev}").json()
    assert (shown["author"], shown["host"], shown["due"], shown["target"]) == (None, "경영정보학부", "2026-11-06", None)
    assert (shown["reactions"], shown["reacted"], shown["mine"]) == (0, False, False)
    login(alum)
    assert client.get(f"/api/board/{job}").json()["mine"] is True


def test_past_event_left_out_but_opens(conn, client, login, fake_clock):
    login(person(conn, 1))
    past = event(conn, due=date(2026, 10, 25))
    today = event(conn, due=date(2026, 10, 26), minutes=1)
    no_due = event(conn, minutes=2)
    assert ids(client, "konnect") == [no_due, today]
    assert client.get(f"/api/board/{past}").status_code == 200
    fake_clock.now = fake_clock.now.replace(hour=23, minute=59) + timedelta(minutes=1)  # 한국 날짜로 다음 날 0시
    assert ids(client, "konnect") == [no_due]


def test_hidden_post(conn, client, login, fake_clock):
    alum = person(conn, 1)
    login(alum)
    shown = post(conn, alum)
    hidden = post(conn, alum, minutes=1, hidden_at=clock.now())  # 쓴 사람에게도 보이지 않는다
    hidden_event = event(conn, minutes=2, hidden_at=clock.now())
    assert ids(client, "konnect") == [shown]
    error(client.get(f"/api/board/{hidden}"), 404, "post_not_found")
    error(client.get(f"/api/board/{hidden_event}"), 404, "post_not_found")
    error(client.get("/api/board/999999999"), 404, "post_not_found")


def test_author_left_between_reads(conn, client, login, fake_clock, monkeypatch):
    alum = person(conn, 1)
    login(alum)
    ev = event(conn)
    job = post(conn, alum, minutes=1)
    monkeypatch.setattr(board, "public_profile", lambda conn, ids: {})  # 글을 읽은 뒤 쓴 사람의 탈퇴가 먼저 확정됐다
    assert ids(client, "konnect") == [ev]  # 쓴 사람 없는 사용자 글을 주지 않는다
    error(client.get(f"/api/board/{job}"), 404, "post_not_found")


def test_student_sees_events_and_student_jobs(conn, client, login, fake_clock):
    alum = person(conn, 1)
    login(person(conn, 2, "student"))
    error(client.get("/api/board", params={"tab": "konnect"}), 403, "alumni_only")
    error(client.get("/api/board", params={"tab": "news"}), 403, "alumni_only")
    for pid in (event(conn), event(conn, due=date(2026, 10, 1)), post(conn, alum), post(conn, alum, target="anyone")):
        assert client.get(f"/api/board/{pid}").status_code == 200
    for pid in (post(conn, alum, target="alumni"), post(conn, alum, "occasion", "부고"), post(conn, alum, "meetup", "학번")):
        error(client.get(f"/api/board/{pid}"), 404, "post_not_found")


def test_list_needs_tab_and_login(conn, client, login):
    assert client.get("/api/board/1").status_code == 401
    assert client.get("/api/board", params={"tab": "konnect"}).status_code == 401
    login(person(conn, 1))
    assert client.get("/api/board", params={"tab": "all"}).status_code == 422
    assert client.get("/api/board").status_code == 422
    assert client.get("/api/board/99999999999999999999").status_code == 422  # bigint 밖


def test_write(conn, client, login, fake_clock):
    alum = person(conn, 1)
    login(alum)
    got = write(client, title=" 서비스 기획 인턴 ", schedule=" ", body=" 하는 일 ")
    assert got.status_code == 201
    pid = got.json()["id"]
    assert got.json() == {"id": pid}
    c = board_posts.c
    row = conn.execute(select(c.author_id, c.cat, c.sub, c.target, c.title, c.schedule, c.due, c.host, c.body, c.created_at,
                              c.hidden_at).where(c.id == pid)).one()
    assert tuple(row) == (alum, "job", "인턴", "student", "서비스 기획 인턴", None, None, None, "하는 일", fake_clock.now, None)
    for cat, sub in (("occasion", "결혼"), ("occasion", "부고"), ("meetup", "학회"), ("meetup", "학번"), ("meetup", "취미")):
        assert write(client, cat=cat, sub=sub, target=None).status_code == 201
    assert write(client, cat="meetup", sub="취미", target=None, schedule=None).status_code == 201
    no_target = JOB | {"cat": "occasion", "sub": "결혼"}
    del no_target["target"]
    assert client.post("/api/board", params={"me_id": alum}, json=no_target).status_code == 201  # 채용이 아니면 대상 칸이 없어도 된다
    for sub in ("알바", "계약직", "정규직"):
        for target in ("alumni", "anyone"):
            assert write(client, sub=sub, target=target).status_code == 201
    assert pid in ids(client, "konnect")


def test_write_alumni_only(conn, client, login):
    login(person(conn, 1, "student"))
    error(write(client), 403, "alumni_only")
    assert count(conn) == 0


def test_write_me_id(conn, client, login):
    alum = person(conn, 1)
    login(alum)
    error(write(client, me_id=alum + 1), 409, "account_changed")
    assert client.post("/api/board", json=JOB).status_code == 422  # me_id가 빠짐
    login(person(conn, 2, "student"))
    error(write(client, me_id=alum), 409, "account_changed")  # 신분보다 계정 확인이 먼저다
    assert count(conn) == 0


def test_write_rejects(conn, client, login):
    login(person(conn, 1))
    bad = [
        {"cat": "event", "sub": "홈커밍", "target": None},  # 행사는 운영팀만
        {"cat": "notice"},
        {"sub": "결혼"}, {"sub": "기타"}, {"cat": "occasion", "sub": "인턴", "target": None}, {"cat": "meetup", "sub": "결혼", "target": None},
        {"target": None}, {"target": "everyone"},  # 채용은 대상이 있어야 한다
        {"cat": "occasion", "sub": "결혼"}, {"cat": "meetup", "sub": "학회", "target": "anyone"},  # 채용이 아니면 대상이 없어야 한다
        {"title": ""}, {"title": "   "}, {"title": "가" * 41}, {"title": "a\x00b"},
        {"schedule": "가" * 41}, {"body": ""}, {"body": "가" * 1001}, {"body": "a\x00b"},
        {"due": "2026-11-06"}, {"host": "경영정보학부"}, {"author_id": 1}, {"hidden_at": None},  # 받지 않는 칸
        {"title": 1}, {"sub": None},
    ]
    for values in bad:
        assert write(client, **values).status_code == 422, values
    assert count(conn) == 0
    assert write(client, title="가" * 40, schedule="가" * 40, body="가" * 1000).status_code == 201
