"""Board 목록·상세·글쓰기 API(server.md S63, v2-1106 명세 3-4절·4절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다. 가짜 시계는 2026-10-26 9시(한국)다.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, text
from test_api_programs import error, login, mine  # noqa: F401  login은 시험 도구다
from test_community_chat import ask
from test_tables_account import add_user

from konnect.community import board
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import board_posts, board_reactions, chat_requests, grad_credits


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


def react(client, pid, on=True, me_id=None):
    method = client.put if on else client.delete
    return method(f"/api/board/{pid}/reaction", params={"me_id": mine() if me_id is None else me_id})


def reactions(conn):
    r = board_reactions.c
    return sorted(tuple(x) for x in conn.execute(select(r.post_id, r.user_id)))


def test_reaction_once_and_cancel(conn, client, login, fake_clock):
    alum = person(conn, 1)
    other = person(conn, 2)
    pid = post(conn, alum, target="anyone")  # 대상이 재학생이면 졸업생은 못 누른다(test_reaction_only_target)
    conn.execute(board_reactions.insert().values(post_id=pid, user_id=other, created_at=clock.now()))
    login(alum)  # 내 글에도 누른다
    for _ in range(2):  # 두 번 눌러도 하나다
        got = react(client, pid)
        assert (got.status_code, got.json()) == (200, {"reactions": 2, "reacted": True})
    assert reactions(conn) == sorted([(pid, alum), (pid, other)])
    shown = client.get(f"/api/board/{pid}").json()
    assert (shown["reactions"], shown["reacted"]) == (2, True)
    for _ in range(2):  # 이미 취소했어도 같은 응답이다
        got = react(client, pid, on=False)
        assert (got.status_code, got.json()) == (200, {"reactions": 1, "reacted": False})
    assert reactions(conn) == [(pid, other)]


def test_reaction_student_and_past_event(conn, client, login, fake_clock):
    student = person(conn, 1, "student")
    login(student)
    job = post(conn, person(conn, 2), target="anyone")
    past = event(conn, due=date(2026, 10, 1))  # 지난 행사도 상세가 열리므로 누른다
    for pid in (job, past):
        assert react(client, pid).json() == {"reactions": 1, "reacted": True}
    assert reactions(conn) == sorted([(job, student), (past, student)])


def test_reaction_invisible_post(conn, client, login, fake_clock):
    alum = person(conn, 1)
    student = person(conn, 2, "student")
    hidden = post(conn, alum, hidden_at=clock.now())
    for_alumni = post(conn, alum, target="alumni")
    news = post(conn, alum, "occasion", "부고")
    conn.execute(board_reactions.insert().values(post_id=for_alumni, user_id=student, created_at=clock.now()))
    before = reactions(conn)
    login(alum)
    for on in (True, False):
        error(react(client, hidden, on), 404, "post_not_found")  # 숨긴 글은 쓴 사람도 못 누른다
        error(react(client, 999999999, on), 404, "post_not_found")
    login(student)
    for pid in (for_alumni, news, hidden):
        for on in (True, False):
            error(react(client, pid, on), 404, "post_not_found")
    assert reactions(conn) == before


def test_reaction_only_target(conn, client, login, fake_clock):
    # 대상이 재학생인 채용에는 졸업생이 누르지도 취소하지도 못한다(v2-1106 10-2절, v2 `boardWatcher`)
    alum = person(conn, 1)
    student = person(conn, 2, "student")
    for_students = post(conn, alum)
    other_students = post(conn, person(conn, 3))
    conn.execute(board_reactions.insert().values(post_id=other_students, user_id=alum, created_at=clock.now()))  # 전에 눌러 둔 것
    before = reactions(conn)
    login(alum)
    for pid in (for_students, other_students):  # 내 글이어도 같다
        for on in (True, False):
            error(react(client, pid, on), 403, "not_target")
    assert reactions(conn) == before
    for pid in (post(conn, alum, target="anyone"), event(conn), post(conn, alum, "occasion", "결혼"), post(conn, alum, "meetup", "학번")):
        assert react(client, pid).json() == {"reactions": 1, "reacted": True}
        assert react(client, pid, on=False).json() == {"reactions": 0, "reacted": False}
    login(student)
    for pid in (for_students, post(conn, alum, target="anyone"), event(conn)):
        assert react(client, pid).json() == {"reactions": 1, "reacted": True}
    error(react(client, post(conn, alum, target="alumni")), 404, "post_not_found")  # 볼 수 없는 글은 지금처럼 404다


def test_reaction_me_id(conn, client, login, fake_clock):
    alum = person(conn, 1)
    pid = post(conn, alum, target="anyone")
    login(alum)
    error(react(client, pid, me_id=alum + 1), 409, "account_changed")
    assert reactions(conn) == []
    assert client.put(f"/api/board/{pid}/reaction").status_code == 422  # me_id가 빠짐
    react(client, pid)
    error(react(client, pid, on=False, me_id=alum + 1), 409, "account_changed")
    assert client.delete(f"/api/board/{pid}/reaction").status_code == 422
    assert reactions(conn) == [(pid, alum)]


def test_reaction_overlap(engine):
    # 같은 사람의 누르기와 취소가 겹치면(빠르게 두 번 누름) 뒤 요청은 앞 요청이 확정할 때까지 기다려 마지막 요청대로 남는다.
    # 다른 연결이 보려면 확정해야 해서 사람과 글을 확정해 넣고 끝나면 지운다(글·반응은 함께 지워진다)
    with engine.connect() as first, engine.connect() as second, ThreadPoolExecutor(1) as pool:
        uid = add_user(first, email="s64reactoverlap01@gmail.com", role="alumni")
        pid = post(first, uid, target="anyone")
        first.commit()
        try:
            second.execute(text("SET lock_timeout = '5s'"))  # 잘못 기다리면 멈추지 않고 오류로 드러나게 한다
            assert board.react(first, uid, "alumni", pid, True) == {"reactions": 1, "reacted": True}  # 아직 확정하지 않았다
            second_pid = second.scalar(text("SELECT pg_backend_pid()"))
            later = pool.submit(board.react, second, uid, "alumni", pid, False)
            for _ in range(100):  # 두 번째 연결이 실제로 잠금에서 기다리는 것을 DB에서 볼 때까지(최대 5초)
                if first.scalar(text("SELECT wait_event_type FROM pg_stat_activity WHERE pid = :p"), {"p": second_pid}) == "Lock":
                    break
                time.sleep(0.05)
            assert not later.done()  # 기다리는 중이어야 한다. 잠금이 없으면 벌써 끝나 있다
            first.commit()
            assert later.result(timeout=10) == {"reactions": 0, "reacted": False}
            second.commit()
            assert first.scalar(select(func.count()).where(board_reactions.c.post_id == pid)) == 0
        finally:
            first.rollback()
            second.rollback()
            first.execute(users.delete().where(users.c.id == uid))
            first.commit()


def test_reaction_needs_login(conn, client):
    assert client.put("/api/board/1/reaction", params={"me_id": 1}).status_code == 401
    assert client.delete("/api/board/1/reaction", params={"me_id": 1}).status_code == 401


def picks(client, **params):
    got = client.get("/api/board/picks", params=params)
    assert got.status_code == 200
    return [x["id"] for x in got.json()["items"]]


def test_picks_alternate(conn, client, login, fake_clock):
    alum = person(conn, 1)
    login(person(conn, 2, "student"))
    assert picks(client) == []
    e = [event(conn, minutes=m) for m in (1, 3, 5, 7)]
    j = [post(conn, alum, minutes=m, target=t) for m, t in ((2, "student"), (4, "anyone"), (6, "student"))]
    assert picks(client) == [e[3], j[2], e[2], j[1], e[1]]  # 행사·채용을 번갈아 늦게 올린 것부터 5개


def test_picks_fill_with_other_side(conn, client, login, fake_clock):
    alum = person(conn, 1)
    login(alum)
    ev = event(conn)
    jobs = [post(conn, alum, minutes=m) for m in range(1, 6)]
    assert picks(client) == [ev, jobs[4], jobs[3], jobs[2], jobs[1]]  # 행사가 모자라면 채용으로 채운다
    more = [event(conn, minutes=m) for m in range(6, 10)]
    conn.execute(board_posts.delete().where(board_posts.c.id.in_(jobs)))
    assert picks(client) == [more[3], more[2], more[1], more[0], ev]  # 채용이 없으면 행사만


def test_picks_left_out(conn, client, login, fake_clock):
    alum = person(conn, 1)
    shown_event = event(conn, due=date(2026, 10, 26))  # 오늘 마감은 든다
    shown_job = post(conn, alum, minutes=1)
    event(conn, minutes=2, due=date(2026, 10, 25))  # 지난 행사
    event(conn, minutes=3, hidden_at=clock.now())
    post(conn, alum, minutes=4, hidden_at=clock.now())
    post(conn, alum, minutes=5, target="alumni")  # 졸업생 대상 채용
    post(conn, alum, "occasion", "결혼", minutes=6)
    post(conn, alum, "meetup", "학회", minutes=7)
    conn.execute(board_reactions.insert().values(post_id=shown_job, user_id=alum, created_at=clock.now()))
    login(alum)  # 졸업생에게도 같은 값이다
    got = client.get("/api/board/picks").json()["items"]
    assert [x["id"] for x in got] == [shown_event, shown_job]
    assert got[1] == client.get(f"/api/board/{shown_job}").json()  # 글 상세와 같은 모양
    assert (got[1]["reactions"], got[1]["reacted"], got[1]["mine"]) == (1, True, True)
    login(person(conn, 2, "student"))
    assert picks(client) == [shown_event, shown_job]


def test_picks_cat(conn, client, login, fake_clock):
    # 슬라이드 종류(v2-1106 11-5절). 행사·채용을 고르면 그 종류만 앞의 5개이고, 전체(생략)는 번갈아 놓은 지금 값이다
    alum = person(conn, 1)
    e = [event(conn, minutes=m) for m in range(1, 7)]
    j = [post(conn, alum, minutes=m, target=t) for m, t in zip(range(11, 17), ("student", "anyone") * 3)]
    event(conn, minutes=20, due=date(2026, 10, 25))  # 지난 행사
    event(conn, minutes=21, hidden_at=clock.now())
    post(conn, alum, minutes=22, hidden_at=clock.now())
    post(conn, alum, minutes=23, target="alumni")  # 졸업생 대상 채용
    post(conn, alum, "occasion", "결혼", minutes=24)
    post(conn, alum, "meetup", "학회", minutes=25)
    for viewer in (person(conn, 2, "student"), alum):  # 졸업생이 불러도 같은 규칙이다
        login(viewer)
        assert picks(client, cat="event") == e[:-6:-1]
        assert picks(client, cat="job") == j[:-6:-1]
        assert picks(client, cat="all") == picks(client) == [e[5], j[5], e[4], j[4], e[3]]
        for cat in ("occasion", "meetup", "EVENT", "전체", ""):
            assert client.get("/api/board/picks", params={"cat": cat}).status_code == 422, cat


def test_picks_needs_login(conn, client):
    assert client.get("/api/board/picks").status_code == 401


def test_picks_reads_five_each(conn, client, login, fake_clock, monkeypatch):
    authors = [person(conn, n) for n in range(1, 9)]
    jobs = [post(conn, a, minutes=m) for m, a in enumerate(authors)]
    seen = []
    real = board.public_profile
    monkeypatch.setattr(board, "public_profile", lambda conn, ids: seen.extend(ids) or real(conn, ids))
    login(authors[0])
    assert picks(client) == jobs[:-6:-1]
    assert len(seen) == 5  # 채용 글이 쌓여도 슬라이드에 쓰지 않을 글까지 읽고 가공하지 않는다


def request_of(client, pid):
    got = client.get(f"/api/board/{pid}")
    assert got.status_code == 200
    return got.json()["request"]


def test_request(conn, client, login, fake_clock):
    # 채용 글에 내가 보낸 가장 최근 대화 요청(S65 ②, 4절). 보낸 쪽에 보이는 상태이고, 다시 문의할 수 있으면(끝난 방) null이다
    alum, student = person(conn, 1), person(conn, 2, "student")
    job = post(conn, alum)
    login(student)
    assert request_of(client, job) is None
    ask(conn, student, alum, None, board_post_id=job, status="accepted", to_state="left")  # 상대가 나간 방
    ask(conn, student, alum, None, status="accepted")  # 같은 사람의 기타 질문은 이 글의 요청이 아니다
    ask(conn, person(conn, 3, "student"), alum, None, board_post_id=job)  # 남의 요청
    assert request_of(client, job) is None
    rid = ask(conn, student, alum, None, board_post_id=job)
    assert request_of(client, job) == {"id": rid, "status": "pending"}
    assert client.get("/api/board/picks").json()["items"] == [client.get(f"/api/board/{job}").json()]  # 슬라이드도 같은 모양
    for values, want in (
        ({"status": "accepted"}, {"id": rid, "status": "accepted"}),
        ({"status": "declined"}, {"id": rid, "status": "declined"}),
        ({"status": "declined", "silent": True}, {"id": rid, "status": "pending"}),  # 차단당해 숨긴 요청은 처음 24시간 대기 중
        ({"status": "accepted", "from_state": "left"}, None),  # 내가 나간 방
    ):
        conn.execute(chat_requests.update().where(chat_requests.c.id == rid).values(values))
        assert request_of(client, job) == want
    other = person(conn, 4)
    asked = ask(conn, other, alum, None, board_post_id=job)
    login(other)
    assert ids(client, "konnect") == [job]
    assert client.get("/api/board", params={"tab": "konnect"}).json()["items"][0]["request"] == {"id": asked, "status": "pending"}
    login(alum)
    assert request_of(client, job) is None  # 내 글


def credit(conn, year, society, *names):
    for name in names:
        conn.execute(grad_credits.insert().values(year=year, society=society, name=name))


def test_credits(conn, client, login, fake_clock):
    # 졸업 정보 엔딩 크레딧(S66, 3-7절). 올해(한국 날짜)만, 학회는 SOCIETIES 순서, 사람은 넣은 순서다
    login(person(conn, 1))
    credit(conn, 2026, "한사랑", "가가가")
    credit(conn, 2026, "E-bizen", "나나나", "다다다")
    credit(conn, 2025, "ITIS", "라라라")  # 지난해
    credit(conn, 2026, "E-bizen", "마마마")
    credit(conn, 2027, "SITA", "바바바")  # 내년
    got = client.get("/api/board/credits")
    assert got.status_code == 200
    assert got.json() == {"year": 2026, "total": 4, "groups": [
        {"society": "E-bizen", "names": ["나나나", "다다다", "마마마"]}, {"society": "한사랑", "names": ["가가가"]},
    ]}


def test_credits_empty(conn, client, login, fake_clock):
    login(person(conn, 1))
    credit(conn, 2025, "ITIS", "라라라")
    assert client.get("/api/board/credits").json() == {"year": 2026, "total": 0, "groups": []}  # 화면이 칸을 숨긴다


def test_credits_alumni_only(conn, client, login, fake_clock):
    assert client.get("/api/board/credits").status_code == 401
    login(person(conn, 1, "student"))
    error(client.get("/api/board/credits"), 403, "alumni_only")


# 선후배 모임·졸업생 행사(v2-1106 12-2절, S76)
def mixer(conn, author, sub="ITIS", **values):
    return post(conn, author, "mixer", sub, **values)


def test_write_event_and_mixer(conn, client, login, fake_clock):
    alum = person(conn, 1)
    login(alum)
    for sub in ("특강", "멘토링", "네트워킹", "기타"):
        for target in ("student", "alumni", "anyone"):
            assert write(client, cat="event", sub=sub, target=target).status_code == 201
    for sub in ("누구나", "E-bizen", "ITIS", "SITA", "X-ville", "한사랑"):
        assert write(client, cat="mixer", sub=sub, target=None).status_code == 201
    c = board_posts.c
    pid = write(client, cat="event", sub="특강", target="student").json()["id"]
    row = conn.execute(select(c.author_id, c.cat, c.sub, c.target, c.due, c.host).where(c.id == pid)).one()
    assert tuple(row) == (alum, "event", "특강", "student", None, None)
    got = client.get(f"/api/board/{pid}").json()
    assert (got["cat"], got["author"]["id"], got["host"], got["mine"]) == ("event", alum, None, True)
    assert [x["cat"] for x in client.get("/api/board", params={"tab": "konnect"}).json()["items"]].count("mixer") == 6
    assert "mixer" not in [x["cat"] for x in client.get("/api/board", params={"tab": "news"}).json()["items"]]


def test_write_event_and_mixer_rejects(conn, client, login):
    login(person(conn, 1))
    before = count(conn)
    for values in (
        {"cat": "event", "sub": "특강", "target": None},  # 행사는 대상이 있어야 한다
        {"cat": "event", "sub": "홈커밍", "target": "anyone"},  # 자유 글 세부는 운영팀만
        {"cat": "mixer", "sub": "ITIS", "target": "anyone"},  # 모임은 대상이 없어야 한다
        {"cat": "mixer", "sub": "무소속", "target": None},
        {"cat": "mixer", "sub": "학회 상관없이", "target": None},  # 화면이 '누구나'로 보낸다
    ):
        assert write(client, **values).status_code == 422, values
    assert count(conn) == before


def test_student_sees_mixer_and_allowed_events(conn, client, login, fake_clock):
    alum = person(conn, 1)
    login(person(conn, 2, "student"))
    for pid in (mixer(conn, alum), mixer(conn, alum, "누구나"), post(conn, alum, "event", "특강", target="student"),
                post(conn, alum, "event", "특강", target="anyone"), event(conn)):
        assert client.get(f"/api/board/{pid}").status_code == 200
    error(client.get(f"/api/board/{post(conn, alum, 'event', '특강', target='alumni')}"), 404, "post_not_found")
    hidden = mixer(conn, alum, hidden_at=clock.now())
    error(client.get(f"/api/board/{hidden}"), 404, "post_not_found")


def test_reaction_event_target(conn, client, login, fake_clock):
    # 대상이 재학생인 행사에는 졸업생이 누르지도 취소하지도 못한다(12-2절). 재학생은 대상 졸업생 행사를 볼 수 없다
    alum = person(conn, 1)
    for_students = post(conn, alum, "event", "특강", target="student")
    login(alum)
    for on in (True, False):
        error(react(client, for_students, on), 403, "not_target")
    assert react(client, post(conn, alum, "event", "특강", target="alumni")).status_code == 200
    login(person(conn, 2, "student"))
    assert react(client, for_students).json() == {"reactions": 1, "reacted": True}
    error(react(client, post(conn, alum, "event", "특강", target="alumni")), 404, "post_not_found")


def test_reaction_society_only(conn, client, login, fake_clock):
    # 학회 모임은 그 학회 회원만 누른다. 취소는 막지 않는다(12-2절, 시안과-다른-것 112번)
    alum = person(conn, 1, society="ITIS")
    pid = mixer(conn, alum)
    both = mixer(conn, alum, "누구나")
    for viewer in (alum, person(conn, 2, "student", society="ITIS")):
        login(viewer)
        assert react(client, pid).status_code == 200
        assert react(client, both).status_code == 200
    before = reactions(conn)
    for viewer in (person(conn, 3, "student", society="SITA"), person(conn, 4, "student", society="무소속"), person(conn, 5, "student")):
        login(viewer)
        error(react(client, pid), 403, "society_only")
        assert reactions(conn) == before
        assert react(client, pid, on=False).status_code == 200  # 안 눌렀어도 취소는 같은 응답이다
        assert react(client, both).status_code == 200
        assert react(client, both, on=False).status_code == 200
    moved = person(conn, 6, "student", society="SITA")
    conn.execute(board_reactions.insert().values(post_id=pid, user_id=moved, created_at=clock.now()))  # 누른 뒤 학회를 바꿨다
    login(moved)
    assert react(client, pid, on=False).json() == {"reactions": 2, "reacted": False}


def test_picks_with_mixer(conn, client, login, fake_clock):
    alum = person(conn, 1)
    e = [event(conn, minutes=m) for m in (1, 2)]
    j = [post(conn, alum, minutes=m) for m in (3, 4)]
    m = [mixer(conn, alum, minutes=x) for x in (5, 6)]
    post(conn, alum, "event", "특강", minutes=7, target="alumni")  # 졸업생 대상 행사는 슬라이드에 없다
    newest = post(conn, alum, "event", "특강", minutes=8, target="student")
    mixer(conn, alum, minutes=9, hidden_at=clock.now())
    for viewer in (person(conn, 2, "student", society="SITA"), alum):  # 다른 학회 모임도 슬라이드에 나온다
        login(viewer)
        assert picks(client) == [newest, j[1], m[1], e[1], j[0]]
        assert picks(client, cat="mixer") == m[::-1]
        assert picks(client, cat="event") == [newest, e[1], e[0]]
        assert picks(client, cat="job") == j[::-1]


# 참여자 명단(v2-1106 12-3절, S77)
def people(client, pid):
    return client.get(f"/api/board/{pid}/people")


def joined(conn, pid, *who):
    for i, user_id in enumerate(who):
        conn.execute(board_reactions.insert().values(post_id=pid, user_id=user_id, created_at=clock.now() + timedelta(minutes=i)))


def test_people_rows_are_masked(conn, client, login, fake_clock):
    alum = person(conn, 1, name="김선배", adm_year=2015, society="ITIS")
    me = person(conn, 2, "student", name="이재학", adm_year=2021, society="SITA")
    short = person(conn, 3, "student", name="박", adm_year=None, society=None)
    pid = event(conn)
    joined(conn, pid, alum, short, me)
    login(me)
    got = people(client, pid)
    assert got.status_code == 200
    assert got.json() == {"items": [  # 내가 맨 위, 그 뒤는 먼저 누른 순서이고 다른 칸은 주지 않는다
        {"name": "이재학", "adm_year": 2021, "role": "student", "society": "SITA", "me": True},
        {"name": "김○○", "adm_year": 2015, "role": "alumni", "society": "ITIS", "me": False},
        {"name": "박○○", "adm_year": None, "role": "student", "society": None, "me": False},  # 글자 수를 드러내지 않는다
    ]}
    assert "김선배" not in got.text
    assert "photo" not in got.text and "department" not in got.text
    login(person(conn, 4))
    assert [x["name"] for x in people(client, pid).json()["items"]] == ["김○○", "박○○", "이○○"]  # 안 눌렀으면 내 줄이 없다


def test_people_open_to_viewers_of_join_posts(conn, client, login, fake_clock):
    alum = person(conn, 1, society="ITIS")
    other_alum = person(conn, 2, society="SITA")
    student = person(conn, 3, "student", society="SITA")
    opened = [event(conn), post(conn, alum, "event", "특강", target="anyone"), mixer(conn, alum), mixer(conn, alum, "누구나")]
    for viewer in (alum, other_alum, student):  # 다른 학회 사람도 본다
        login(viewer)
        for pid in opened:
            assert people(client, pid).status_code == 200
    for_students = post(conn, alum, "event", "특강", target="student")
    meetup = post(conn, alum, "meetup", "학번")
    login(other_alum)
    assert people(client, for_students).status_code == 200  # 반응을 못 하는 사람도 본다
    assert people(client, meetup).status_code == 200
    login(student)
    error(people(client, meetup), 404, "post_not_found")
    error(people(client, post(conn, alum, "event", "특강", target="alumni")), 404, "post_not_found")


def test_people_of_job_and_occasion_only_author(conn, client, login, fake_clock):
    alum = person(conn, 1)
    other = person(conn, 2)
    student = person(conn, 3, "student", name="이재학")
    job = post(conn, alum, target="anyone")
    wedding = post(conn, alum, "occasion", "결혼")
    joined(conn, job, student)
    joined(conn, wedding, other)
    login(other)
    for pid in (job, wedding):  # 내가 누른 글이어도 쓴 사람이 아니면 못 본다
        got = people(client, pid)
        error(got, 403, "not_author")
    login(student)
    error(people(client, job), 403, "not_author")
    error(people(client, wedding), 404, "post_not_found")
    login(alum)
    assert [x["name"] for x in people(client, job).json()["items"]] == ["이○○"]
    assert len(people(client, wedding).json()["items"]) == 1


def test_people_hidden_missing_and_login(conn, client, login, fake_clock):
    alum = person(conn, 1)
    hidden = mixer(conn, alum, "누구나", hidden_at=clock.now())
    assert people(client, event(conn)).status_code == 401
    login(alum)
    error(people(client, hidden), 404, "post_not_found")  # 쓴 사람에게도 숨긴다
    missing = conn.scalar(select(func.coalesce(func.max(board_posts.c.id), 0))) + 1
    error(people(client, missing), 404, "post_not_found")
    assert client.get("/api/board/abc/people").status_code == 422


def test_people_drops_withdrawn(conn, client, login, fake_clock):
    alum = person(conn, 1)
    gone = person(conn, 2)
    pid = event(conn)
    joined(conn, pid, gone, alum)
    conn.execute(users.delete().where(users.c.id == gone))
    login(alum)
    assert [x["me"] for x in people(client, pid).json()["items"]] == [True]


# 내 글 고치기·지우기(v2-1106 13절, S78)
EDIT = {"title": "고친 제목", "schedule": "11/20(목) 마감", "body": "고친 내용"}


def edit(client, pid, me_id=None, **values):
    return client.patch(f"/api/board/{pid}", params={"me_id": mine() if me_id is None else me_id}, json=EDIT | values)


def remove(client, pid, me_id=None):
    return client.delete(f"/api/board/{pid}", params={"me_id": mine() if me_id is None else me_id})


def rows(conn):
    """글 줄 전부. 고치기·지우기가 실패하면 그대로여야 한다."""
    return sorted(tuple(x) for x in conn.execute(select(board_posts)))


def test_edit(conn, client, login, fake_clock):
    alum = person(conn, 1)
    pid = post(conn, alum, target="anyone")
    joined(conn, pid, alum, person(conn, 2))
    login(alum)
    before = client.get(f"/api/board/{pid}").json()
    fake_clock.now += timedelta(hours=1)
    got = edit(client, pid, title=" 고친 제목 ", schedule=" ", body=" 고친 내용 ")
    assert got.status_code == 200
    assert got.json() == before | {"title": "고친 제목", "schedule": None, "body": "고친 내용"}  # 올린 때·반응·순서는 그대로다
    assert client.get(f"/api/board/{pid}").json() == got.json()
    c = board_posts.c
    row = conn.execute(select(c.cat, c.sub, c.target, c.title, c.schedule, c.body, c.created_at).where(c.id == pid)).one()
    assert tuple(row) == ("job", "인턴", "anyone", "고친 제목", None, "고친 내용", fake_clock.now - timedelta(hours=1))
    assert edit(client, pid, schedule=None).json()["schedule"] is None
    assert edit(client, pid, title="가" * 40, schedule="가" * 40, body="가" * 1000).status_code == 200
    assert edit(client, post(conn, alum, "occasion", "부고")).json()["mine"] is True  # 다른 종류도 같다


def test_edit_rejects(conn, client, login, fake_clock):
    alum = person(conn, 1)
    pid = post(conn, alum)
    login(alum)
    before = rows(conn)
    for values in (
        {"title": ""}, {"title": "   "}, {"title": "가" * 41}, {"title": "a\x00b"},
        {"schedule": "가" * 41}, {"schedule": "a\x00b"}, {"body": ""}, {"body": "  "}, {"body": "가" * 1001}, {"body": "a\x00b"},
        {"cat": "job"}, {"sub": "알바"}, {"target": "alumni"}, {"hidden_at": None}, {"author_id": alum}, {"title": 1},
    ):
        assert edit(client, pid, **values).status_code == 422, values
    for field in EDIT:  # 세 칸 모두 보낸다
        assert client.patch(f"/api/board/{pid}", params={"me_id": alum}, json={k: v for k, v in EDIT.items() if k != field}).status_code == 422
    assert rows(conn) == before


def test_edit_and_remove_only_author(conn, client, login, fake_clock):
    alum = person(conn, 1)
    other = person(conn, 2)
    student = person(conn, 3, "student")
    job = post(conn, alum, target="anyone")
    ev = event(conn)
    joined(conn, job, other)
    before = rows(conn), reactions(conn)
    for viewer, pids in ((other, (job, ev)), (student, (job, ev)), (alum, (ev,))):  # 볼 수 있는 남의 글과 운영팀 행사
        login(viewer)
        for pid in pids:
            error(edit(client, pid), 403, "not_author")
            error(remove(client, pid), 403, "not_author")
    assert (rows(conn), reactions(conn)) == before


def test_edit_and_remove_invisible(conn, client, login, fake_clock):
    alum = person(conn, 1)
    hidden = post(conn, alum, hidden_at=clock.now())
    for_alumni = post(conn, alum, target="alumni")
    missing = conn.scalar(select(func.max(board_posts.c.id))) + 1
    before = rows(conn)
    login(alum)
    for pid in (hidden, missing):  # 숨긴 글은 쓴 사람도 못 고치고 못 지운다
        error(edit(client, pid), 404, "post_not_found")
        error(remove(client, pid), 404, "post_not_found")
    login(person(conn, 2, "student"))
    for pid in (for_alumni, hidden):
        error(edit(client, pid), 404, "post_not_found")
        error(remove(client, pid), 404, "post_not_found")
    assert rows(conn) == before


def test_remove(conn, client, login, fake_clock):
    alum = person(conn, 1)
    student = person(conn, 2, "student")
    job = post(conn, alum, title="기획 인턴", target="anyone")
    kept = post(conn, alum, minutes=1)
    joined(conn, job, student, alum)
    joined(conn, kept, student)
    rid = ask(conn, student, alum, None, board_post_id=job)
    login(student)
    assert [(x["id"], x["board_post"]) for x in client.get("/api/chat").json()["sent"]] == [(rid, {"id": job, "title": "기획 인턴"})]
    login(alum)
    got = remove(client, job)
    assert (got.status_code, got.content) == (204, b"")
    assert reactions(conn) == [(kept, student)]  # 반응이 함께 사라진다
    assert conn.execute(select(chat_requests.c.board_post_id).where(chat_requests.c.id == rid)).scalar_one() is None  # 요청은 남는다
    error(client.get(f"/api/board/{job}"), 404, "post_not_found")
    error(people(client, job), 404, "post_not_found")
    error(remove(client, job), 404, "post_not_found")  # 한 번 더 보내도 404다
    error(edit(client, job), 404, "post_not_found")
    assert ids(client, "konnect") == [kept]
    assert picks(client) == [kept]
    login(student)
    assert [(x["id"], x["board_post"]) for x in client.get("/api/chat").json()["sent"]] == [(rid, None)]  # 기타 질문으로 보인다


def test_edit_and_remove_me_id(conn, client, login, fake_clock):
    alum = person(conn, 1)
    pid = post(conn, alum)
    joined(conn, pid, alum)
    assert client.patch(f"/api/board/{pid}", params={"me_id": alum}, json=EDIT).status_code == 401
    assert client.delete(f"/api/board/{pid}", params={"me_id": alum}).status_code == 401
    login(alum)
    before = rows(conn), reactions(conn)
    error(edit(client, pid, me_id=alum + 1), 409, "account_changed")
    error(remove(client, pid, me_id=alum + 1), 409, "account_changed")
    assert client.patch(f"/api/board/{pid}", json=EDIT).status_code == 422  # me_id가 빠짐
    assert client.delete(f"/api/board/{pid}").status_code == 422
    assert (rows(conn), reactions(conn)) == before


def test_remove_overlap(engine):
    # 같은 글의 지우기가 겹치면 뒤 요청은 앞 요청이 확정할 때까지 기다리고, 글이 이미 없으므로 오류 없이 404(None)다.
    # 다른 연결이 보려면 확정해야 해서 사람과 글을 확정해 넣고 끝나면 지운다(글은 함께 지워진다)
    with engine.connect() as first, engine.connect() as second, ThreadPoolExecutor(1) as pool:
        uid = add_user(first, email="s78removeoverlap01@gmail.com", role="alumni")
        pid = post(first, uid)
        first.commit()
        try:
            second.execute(text("SET lock_timeout = '5s'"))
            assert board.remove(first, uid, "alumni", pid) is True  # 아직 확정하지 않았다
            second_pid = second.scalar(text("SELECT pg_backend_pid()"))
            later = pool.submit(board.remove, second, uid, "alumni", pid)
            for _ in range(100):
                if first.scalar(text("SELECT wait_event_type FROM pg_stat_activity WHERE pid = :p"), {"p": second_pid}) == "Lock":
                    break
                time.sleep(0.05)
            assert not later.done()
            first.commit()
            assert later.result(timeout=10) is None
            second.commit()
        finally:
            first.rollback()
            second.rollback()
            first.execute(users.delete().where(users.c.id == uid))
            first.commit()
