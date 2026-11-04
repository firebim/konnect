"""community API(server.md S41~, community 명세 6절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다(로그인 시험은 S9의 test_account_session.py).
"""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import event, select, update
from test_api_programs import error, login, me  # noqa: F401  login·me는 시험 도구다
from test_community_chat import ask as send
from test_community_chat import block, say
from test_community_groups import ask, pick
from test_community_rank import LAST, done, refer
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account.delete import delete_user
from konnect.account.session import current_user
from konnect.api.main import app
from konnect.community import chat
from konnect.core.clock import KST
from konnect.core.tables.account import users
from konnect.core.tables.community import activity_picks, rank_history

ACTIVITIES = "/api/me/activities"
RANK = "/api/rank"
HISTORY = "/api/me/rank-history"
SENIORS = "/api/programs/{}/seniors"
PEOPLE = "/api/people/{}"
TOPICS = "/api/people/{}/topics"
CONTACTS = "/api/contacts"


def picks(conn, uid):
    c = activity_picks.c
    return set(conn.execute(select(c.program_id, c.added_at).where(c.user_id == uid)).all())


def put(client, *ids, me_id=None):
    me_id = app.dependency_overrides[current_user]() if me_id is None else me_id  # login(uid)가 정한 사람의 번호
    return client.put(ACTIVITIES, json={"me_id": me_id, "program_ids": list(ids)})


def test_get_activities(conn, client, me, make):
    a = make(title="s41 하계 연수", category="국제교류", dept="국제교류팀", posted_at=date(2026, 6, 1))
    b = make(title="s41 현장실습", category="취업·인턴", dept="경영대학", posted_at=date(2026, 9, 1))
    pick(conn, me, a)
    ask(conn, add_user(conn, email="s41apitest02@gmail.com"), me, b)
    # 6-10절 모양. 순서는 게시일이 늦은 순이다(AI가 정함, pick과 같다)
    assert client.get(ACTIVITIES).json() == {
        "items": [
            {"program": {"id": b, "title": "s41 현장실습", "category": "job", "dept": "경영대학"}, "picked": False, "auto": True},
            {"program": {"id": a, "title": "s41 하계 연수", "category": "intl", "dept": "국제교류팀"}, "picked": True, "auto": False},
        ]
    }


def test_put_replaces_picks(conn, client, me, make, fake_clock):
    a, b, c = make(), make(), make()
    assert put(client, a, b).status_code == 200
    fake_clock.now += timedelta(days=1)
    got = put(client, b, c, c).json()["items"]  # 같은 식별자가 두 번 있어도 하나다
    assert {i["program"]["id"] for i in got} == {b, c}
    assert picks(conn, me) == {(b, AT), (c, AT + timedelta(days=1))}  # 남은 것의 고른 때는 그대로다
    assert put(client).json() == {"items": []}


def test_put_invisible_is_404(conn, client, me, make, fake_clock):
    a = make()
    put(client, a)
    # 화면에서 뺀 공지, 내국인에게 한국어·문화, 없는 식별자. pick을 거치지 않고 보낸 것도 다시 거른다(S29 보안 리뷰)
    for bad in (make(category="화면에서 뺌"), make(category="한국어·문화"), 2**63 - 1):
        error(put(client, a, bad), 404, "program_not_found")
    assert picks(conn, me) == {(a, AT)}  # 바꾸지 않았다


@pytest.mark.parametrize(
    "body",
    [
        {"program_ids": [2**63]},  # bigint 밖은 visible_ids에서 500이라 422로 막는다(S38 리뷰)
        {"program_ids": [-(2**63) - 1]},
        {"program_ids": [1] * 101},
        {"program_ids": [True]},
        {"program_ids": ["1"]},
        {"program_ids": [1], "extra": 1},
        {},
    ],
)
def test_put_bad_body(client, me, body):
    assert client.put(ACTIVITIES, json={"me_id": me} | body).status_code == 422


# me_id(6-10절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 저장이 새 계정의 고른 것을 덮지 않는다.
# 보이지 않는 프로그램(맞는 번호면 404)을 같이 보내도 계정 확인이 먼저다.
def test_put_other_account_is_409(conn, client, me, make):
    a, b = make(), make()
    put(client, a)
    other = add_user(conn, email="s41apitest03@gmail.com")
    pick(conn, other, b)
    before = (picks(conn, me), picks(conn, other))
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    for ids in ([b], [make(category="화면에서 뺌"), 2**63 - 1], []):
        error(put(client, *ids, me_id=other), 409, "account_changed")
    assert not any("FOR UPDATE" in sql for sql in sqls)  # users 줄을 잠그기 전에 거절한다
    assert (picks(conn, me), picks(conn, other)) == before


# strict라서 자기 번호와 같은 실수·글자도 422다(strict가 없으면 5.0이 5로 바뀐다).
@pytest.mark.parametrize("kind", ["missing", "null", "text", "true", "float", "same_float"])
def test_put_me_id_must_be_int(conn, client, me, make, fake_clock, kind):
    a = make()
    put(client, a)
    me_ids = {"null": None, "text": str(me), "true": True, "float": me + 0.5, "same_float": float(me)}
    body = {"program_ids": []} | ({} if kind == "missing" else {"me_id": me_ids[kind]})
    assert client.put(ACTIVITIES, json=body).status_code == 422
    assert picks(conn, me) == {(a, AT)}


def test_put_needs_login_even_without_me_id(client, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    error(client.put(ACTIVITIES, json={"program_ids": []}), 401, "not_logged_in")


def test_rank(conn, client, me, make, fake_clock):
    # 학회별 랭킹(v2-1106 3-2·4절). 보는 사람의 신분과 관계없이 같은 순위이고, 내 학회가 빈 값이면 순위 칸이 null이다
    senior = add_user(conn, email="s49apitest01@gmail.com", role="alumni", onboarded_at=AT, society="ITIS")
    done(conn, senior, make(), at=fake_clock.now - timedelta(days=1))
    ask(conn, add_user(conn, email="s49apitest02@gmail.com"), me, None)  # 나에게 답을 기다리는 후배
    response = client.get(RANK)
    assert response.status_code == 200
    zero = {"members": 0, "score": 0, "rank": 2, "helped": 0}
    assert response.json() == {
        "season": {"name": "2026-2학기", "start": "2026-09-01", "end": "2027-02-28", "days_left": 125, "progress": 30},
        "societies": [
            {"name": "ITIS", "members": 1, "score": 15, "rank": 1, "helped": 0},
            *({"name": name} | zero for name in ("한사랑", "E-bizen", "SITA", "X-ville")),
        ],
        "me": {"society": None, "rank": None, "score": None, "goal_rank": None, "goal_left": None, "progress": None, "waiting": 1},
    }
    conn.execute(update(users).where(users.c.id == me).values(onboarded_at=AT, society="E-bizen"))
    assert client.get(RANK).json()["me"] == {
        "society": "E-bizen", "rank": 2, "score": 0, "goal_rank": 1, "goal_left": 15, "progress": 0, "waiting": 1,
    }


def test_rank_needs_login(client, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    error(client.get(RANK), 401, "not_logged_in")


def test_rank_history(conn, client, me, make, fake_clock):
    # 지난 학기 기록(6-20절). 새 시즌 첫 요청이 지난 시즌을 닫고, 최근 시즌이 먼저이며 내 기록만 나온다
    assert client.get(HISTORY).json() == {"items": []}
    other = add_user(conn, email="s51apitest01@gmail.com")
    done(conn, me, make(), at=fake_clock.now)
    done(conn, other, make(), at=fake_clock.now)
    done(conn, other, make(), at=fake_clock.now)
    fake_clock.now = datetime(2027, 3, 1, 9, 0, tzinfo=KST)
    autumn = {"season": "2026-2학기", "role": "student", "rank": 2, "total": 2, "score": 15}
    assert client.get(HISTORY).json() == {"items": [autumn]}
    done(conn, me, make(), at=fake_clock.now)
    fake_clock.now = datetime(2027, 9, 1, 9, 0, tzinfo=KST)
    spring = {"season": "2027-1학기", "role": "student", "rank": 1, "total": 1, "score": 15}
    assert client.get(HISTORY).json() == {"items": [spring, autumn]}


def test_rank_history_needs_login(client, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    error(client.get(HISTORY), 401, "not_logged_in")


def test_rank_closes_last_season(conn, client, me, make, fake_clock):
    done(conn, me, make(), at=fake_clock.now)
    fake_clock.now = datetime(2027, 3, 1, 9, 0, tzinfo=KST)
    assert client.get(RANK).status_code == 200
    assert conn.scalar(select(rank_history.c.score).where(rank_history.c.user_id == me)) == 15


@pytest.mark.parametrize("path", ["/api/share", "/api/community/summary"])
def test_share_and_summary_close_last_season(conn, client, me, make, fake_clock, path):
    # 경험 나누기·summary 요청도 새 시즌 첫 요청이면 지난 시즌을 닫는다(4-7절)
    done(conn, me, make(), at=fake_clock.now)
    fake_clock.now = datetime(2027, 3, 1, 9, 0, tzinfo=KST)
    assert client.get(path).status_code == 200
    assert conn.scalar(select(rank_history.c.score).where(rank_history.c.user_id == me)) == 15


def test_seniors(conn, client, me, login, make):
    intern = {"title": "s50 현장실습", "category": "취업·인턴", "dept": "경영대학", "series_key": "s50-intern"}
    old, pid = make(**intern, posted_at=date(2025, 6, 1)), make(**intern, posted_at=date(2026, 6, 1))
    helper = add_user(conn, email="s50apitest01@gmail.com", role="alumni", name="김선배", department="경영정보학부", adm_year=2015)
    plain, waiting, declined, connected, blocked, hidden, anon_blocked = (  # 먼저 가입한 순
        add_user(conn, email=f"s50apitest{n:02}@gmail.com", role="alumni", created_at=AT - timedelta(days=10 - n)) for n in range(2, 9)
    )
    junior = add_user(conn, email="s50apitest09@gmail.com")
    for _ in range(2):
        send(conn, junior, helper, old, status="accepted", thanked_at=AT)  # 같은 묶음의 다른 해 공지도 센다
    send(conn, junior, helper, make(), status="accepted", thanked_at=AT)  # 다른 프로그램은 세지 않는다
    rid = done(conn, helper, pid, term="2024 겨울방학 참가", score=4)
    pick(conn, plain, pid)
    send(conn, me, waiting, pid)
    send(conn, me, declined, pid, status="declined")
    room = send(conn, me, connected, pid, status="accepted")
    pick(conn, blocked, pid)
    block(conn, me, blocked)
    done(conn, hidden, pid, hidden_at=AT)  # 숨긴 리뷰의 참여 시기·리뷰는 보이지 않는다
    pick(conn, anon_blocked, pid)
    block(conn, me, anon_blocked, anon_only=True)  # 익명 방의 차단이 보이면 익명으로 보낸 사람이 드러난다(4-4절)
    pick(conn, me, pid)  # 나 자신은 없다

    got = client.get(SENIORS.format(old)).json()
    assert got["program"] == {"id": pid, "title": "s50 현장실습", "category": "job", "dept": "경영대학"}
    assert got["items"][0] == {  # 도움 받은 후배가 많은 순
        "person": {"id": helper, "name": "김선배", "role": "alumni", "department": "경영정보학부", "adm_year": 2015, "photo_url": None},
        "term": "2024 겨울방학 참가", "resp": {"days": None, "accept_rate": 100}, "helped": 2, "review": {"id": rid, "score": 4},
        "status": "none", "request_id": None,
    }
    rows = [(i["person"]["id"], i["status"], i["request_id"], i["term"], i["review"], i["helped"]) for i in got["items"][1:]]
    assert rows == [
        (plain, "none", None, None, None, 0),
        (waiting, "pending", None, None, None, 0),
        (declined, "declined", None, None, None, 0),
        (connected, "connected", room, None, None, 0),
        (blocked, "blocked", None, None, None, 0),
        (hidden, "none", None, None, None, 0),
        (anon_blocked, "none", None, None, None, 0),
    ]

    room = send(conn, plain, helper, pid, status="accepted")
    login(plain)  # 졸업생도 건 상태를 받는다(v2-1106 3-6절)
    items = {i["person"]["id"]: (i["status"], i["request_id"]) for i in client.get(SENIORS.format(pid)).json()["items"]}
    assert plain not in items
    assert (items[helper], items[waiting]) == (("connected", room), ("none", None))


def test_seniors_not_found(conn, client, me, make):
    assert client.get(SENIORS.format(make())).json()["items"] == []
    error(client.get(SENIORS.format(make(category="화면에서 뺌"))), 404, "program_not_found")
    error(client.get(SENIORS.format(2**62)), 404, "program_not_found")


def alumni(conn, n, **values):
    return add_user(conn, email=f"s50people{n:02}@gmail.com", role="alumni", **values)


def test_people_only_openable(conn, client, me, make, fake_clock):
    # 열 수 있는 사람(6-12절): 보이는 프로그램의 선배 목록, 이번 시즌 랭킹 화면(두 신분, 자리 10번째까지, 10/22 사용자 결정),
    # 내가 보낸 요청의 받는 사람(보이는 리뷰를 쓴 사람은 선배 목록에 든다)
    pid, hidden = make(), make(category="화면에서 뺌")
    picked, eleventh, asked, only_hidden, last_season, asker, stranger = (alumni(conn, n) for n in range(1, 8))
    student, ranked_student = (add_user(conn, email=f"s50people{n:02}@gmail.com") for n in (8, 30))
    pick(conn, picked, pid)
    pick(conn, student, pid)
    top = [alumni(conn, n) for n in range(20, 30)]
    for uid in [*top, ranked_student]:
        done(conn, uid, hidden)  # 이번 시즌 10점(맨 앞 사람은 첫 리뷰라 15점). 보이지 않는 프로그램이라 선배 목록에는 없다
    refer(conn, alumni(conn, 9), eleventh)  # 이번 시즌 5점이지만 졸업생 랭킹 자리 11번째라 화면에 없다
    send(conn, me, asked, None, anon=True)  # 내가 익명으로 보낸 기타 질문
    pick(conn, only_hidden, hidden)
    refer(conn, alumni(conn, 10), last_season, at=LAST)  # 지난 시즌 점수뿐
    send(conn, asker, me, None, anon=True)  # 나에게 익명으로 보낸 요청의 보낸 사람은 들지 않는다(실명이면 든다, v2-1106 11-4절)
    for uid in (picked, asked, student, ranked_student, *top):
        assert client.get(PEOPLE.format(uid)).status_code == 200
        assert client.get(TOPICS.format(uid)).status_code == 200
    for uid in (eleventh, only_hidden, last_season, asker, stranger, 2**62):  # 가입만 한 사람
        error(client.get(PEOPLE.format(uid)), 404, "person_not_found")
        error(client.get(TOPICS.format(uid)), 404, "person_not_found")
    # 나 자신은 프로필만 열 수 있다(랭킹에서 내 줄을 누르면 다른 사람처럼 열린다). 대화 요청 칩은 열 수 없다
    error(client.get(TOPICS.format(me)), 404, "person_not_found")
    assert client.get(PEOPLE.format(student)).json()["stats"] == {"reviews": 0, "first_review": 0, "helpful": 0, "satisfied": 0}  # 재학생은 네 칸


def test_people_open_contacts(conn, client, me, fake_clock):
    # 연락처 목록에 나오는 사람(온보딩을 마쳤고 학회를 고름, v2-1106 3-1·3-3절)은 다른 조건 없이 열린다. 재학생·무소속도 연다
    student = add_user(conn, email="s60people01@gmail.com", onboarded_at=AT, society="무소속")
    for uid in (alumni(conn, 40, onboarded_at=AT, society="ITIS"), student):
        assert client.get(PEOPLE.format(uid)).status_code == 200
        assert client.get(TOPICS.format(uid)).status_code == 200
    # 학회가 빈 값이거나 온보딩 전이고 다른 조건도 없으면 지금처럼 404다
    for uid in (alumni(conn, 41, onboarded_at=AT), alumni(conn, 42, society="SITA")):
        error(client.get(PEOPLE.format(uid)), 404, "person_not_found")
        error(client.get(TOPICS.format(uid)), 404, "person_not_found")


def test_contacts(conn, client, me, fake_clock):
    # 연락처 목록(v2-1106 3-3·4절): 그 신분에서 온보딩을 마치고 학회를 고른 사람 모두(무소속 포함, 나도 든다). 순서는 정하지 않는다
    conn.execute(update(users).where(users.c.id == me).values(onboarded_at=AT, society="한사랑", name="나재학", adm_year=2023))
    junior = add_user(
        conn, email="s62contact01@gmail.com", onboarded_at=AT, society="무소속", name="김후배", department="경영정보학부", adm_year=2024,
    )
    senior = alumni(conn, 60, onboarded_at=AT, society="ITIS", name="김선배", department="경영정보학부", adm_year=2015)
    hidden = [  # 학회가 빈 값(다시 묻는 창에서 고르기 전의 기존 가입자)이거나 온보딩 전인 사람은 두 신분 모두 빠진다(6절)
        add_user(conn, email="s62contact02@gmail.com", onboarded_at=AT),
        add_user(conn, email="s62contact03@gmail.com", society="SITA"),
        alumni(conn, 61, onboarded_at=AT),
        alumni(conn, 62, society="X-ville"),
    ]
    gone = alumni(conn, 63, onboarded_at=AT, society="E-bizen")
    delete_user(conn, gone, reason="탈퇴", delete_reviews=False)
    ours = {me, junior, senior, gone, *hidden}

    def items(role):
        response = client.get(CONTACTS, params={"role": role})
        assert response.status_code == 200
        return sorted((i for i in response.json()["items"] if i["person"]["id"] in ours), key=lambda i: i["person"]["id"])

    assert items("student") == [
        {"person": {"id": me, "name": "나재학", "role": "student", "department": None, "adm_year": 2023, "photo_url": None},
         "society": "한사랑", "me": True},
        {"person": {"id": junior, "name": "김후배", "role": "student", "department": "경영정보학부", "adm_year": 2024, "photo_url": None},
         "society": "무소속", "me": False},
    ]
    assert items("alumni") == [
        {"person": {"id": senior, "name": "김선배", "role": "alumni", "department": "경영정보학부", "adm_year": 2015, "photo_url": None},
         "society": "ITIS", "me": False},
    ]


@pytest.mark.parametrize("query", ["", "?role=", "?role=all", "?role=Student"])
def test_contacts_bad_role(client, me, query):
    assert client.get(CONTACTS + query).status_code == 422


def test_contacts_needs_login(client, login, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    error(client.get(CONTACTS, params={"role": "student"}), 401, "not_logged_in")
    login(2**62)  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
    error(client.get(CONTACTS, params={"role": "student"}), 401, "not_logged_in")


def test_person_society_intro_wish(conn, client, me, fake_clock):
    # 사람 프로필은 학회·한 줄 소개·희망 진로를 저장된 그대로 준다(v2-1106 3-1절). 졸업생 카드에 희망 진로를 보일지는 화면이 정한다
    junior = add_user(conn, email="s60people01@gmail.com", onboarded_at=AT, society="한사랑", intro="데이터로 문제를 풀어요", wish="서비스 기획자")
    senior = alumni(conn, 40, onboarded_at=AT, society="ITIS", intro="핀테크 PM", wish="창업")

    def card(uid):
        got = client.get(PEOPLE.format(uid)).json()
        return got["society"], got["intro"], got["wish"]

    assert card(junior) == ("한사랑", "데이터로 문제를 풀어요", "서비스 기획자")
    assert card(senior) == ("ITIS", "핀테크 PM", "창업")
    assert card(me) == (None, None, None)


def test_own_person(conn, client, me, make, fake_clock):
    """내 프로필: 다른 사람 것과 같은 모양이고, 대화 버튼이 없으며 연결된 것으로 보이지 않는다."""
    pid = make(title="s50 내 활동")
    pick(conn, me, pid)
    done(conn, me, pid)
    got = client.get(PEOPLE.format(me))
    assert got.status_code == 200
    body = got.json()
    assert body["person"]["id"] == me
    assert [(p["id"], p["title"]) for p in body["activities"]] == [(pid, "s50 내 활동")]
    assert body["stats"]["reviews"] == 1
    assert (body["connected"], body["button"]) == (False, {"kind": "none", "request_id": None})
    # 대화방 번호를 붙여도 같다
    assert client.get(PEOPLE.format(me), params={"request_id": 1, "program_id": pid}).json()["button"] == {"kind": "none", "request_id": None}


def test_person(conn, client, me, make, fake_clock):
    senior = alumni(conn, 11, name="김선배", department="경영정보학부", adm_year=2015)
    a = make(title="s50 가", category="취업·인턴", dept="경영대학", posted_at=date(2026, 9, 1))
    b, c, hid = (make(title=f"s50 {t}", posted_at=date(2026, m, 1)) for t, m in (("나", 8), ("다", 7), ("숨김", 6)))
    gone = make(title="s50 뺀 것", category="화면에서 뺌", posted_at=date(2026, 10, 1))
    pick(conn, senior, a)
    rb = done(conn, senior, b, created_at=AT - timedelta(days=2))
    rc = done(conn, senior, c, created_at=AT - timedelta(days=1), score=4, body="둘째")
    done(conn, senior, gone, created_at=AT)  # 보이지 않는 프로그램은 활동·최근 리뷰에서 빠진다(점수에는 든다)
    done(conn, senior, hid, created_at=AT, hidden_at=AT)  # 숨긴 리뷰는 최근 리뷰·점수에 없고 참여한 활동에는 있다(4-2절)
    refer(conn, alumni(conn, 12), senior)
    got = client.get(PEOPLE.format(senior)).json()
    assert [(p["id"], p["title"]) for p in got.pop("activities")] == [(a, "s50 가"), (b, "s50 나"), (c, "s50 다"), (hid, "s50 숨김")]
    assert got == {
        "person": {"id": senior, "name": "김선배", "role": "alumni", "department": "경영정보학부", "adm_year": 2015, "photo_url": None},
        "career_line": None,
        "society": None, "intro": None, "wish": None,
        "resp": None,
        "stats": {"reviews": 3, "first_review": 3, "helpful": 0, "answers": 0, "fast": 0, "satisfied": 0, "referred": 1},
        "score": 50,
        "recent_reviews": [  # 처음 쓴 때가 늦은 2개
            {"id": rc, "program_title": "s50 다", "score": 4, "body": "둘째"},
            {"id": rb, "program_title": "s50 나", "score": 5, "body": "좋았어요"},
        ],
        "reviews": [  # 쓴 리뷰 전체(v2-1106 11-4절)
            {"id": rc, "program_title": "s50 다", "score": 4, "body": "둘째", "tip": "미리 준비하세요", "recommend": True},
            {"id": rb, "program_title": "s50 나", "score": 5, "body": "좋았어요", "tip": "미리 준비하세요", "recommend": True},
        ],
        "asked": [],  # 나에게 보낸 요청이 없다
        "connected": False,
        "button": {"kind": "request", "request_id": None},
    }


def test_person_reviews(conn, client, me, make, fake_clock):
    # 쓴 리뷰 전체(v2-1106 11-4절): 보이는 것 모두, 처음 쓴 때가 늦은 순, recent_reviews 모양에 tip·recommend를 더한다
    senior = alumni(conn, 70)
    a, b, c, d, e = (make(title=f"s73 {t}") for t in ("가", "나", "다", "라", "마"))
    ra = done(conn, senior, a, created_at=AT - timedelta(days=3), score=3, body="첫째", tip="", recommend=False)
    rb = done(conn, senior, b, created_at=AT - timedelta(days=2))
    rc = done(conn, senior, c, created_at=AT - timedelta(days=1), body="셋째")
    done(conn, senior, make(category="화면에서 뺌"), created_at=AT)  # 보이지 않는 프로그램
    done(conn, senior, d, created_at=AT, hidden_at=AT)  # 숨긴 리뷰
    done(conn, senior, e, created_at=AT, deleted_at=AT)  # 처리 전 신고가 있어 지우기를 미룬 리뷰
    got = client.get(PEOPLE.format(senior)).json()
    assert got["reviews"] == [
        {"id": rc, "program_title": "s73 다", "score": 5, "body": "셋째", "tip": "미리 준비하세요", "recommend": True},
        {"id": rb, "program_title": "s73 나", "score": 5, "body": "좋았어요", "tip": "미리 준비하세요", "recommend": True},
        {"id": ra, "program_title": "s73 가", "score": 3, "body": "첫째", "tip": "", "recommend": False},
    ]
    assert got["recent_reviews"] == [  # 최근 리뷰는 그대로 앞의 2개
        {"id": rc, "program_title": "s73 다", "score": 5, "body": "셋째"},
        {"id": rb, "program_title": "s73 나", "score": 5, "body": "좋았어요"},
    ]


def test_person_opens_asker(conn, client, me, make, fake_clock):
    # 내가 받은 실명 대화 요청을 보낸 사람은 열린다(v2-1106 11-4절). 대화 요청 칩(과 대화 요청)도 같은 제한이다.
    # asked는 그 요청들의 활동이다. 같은 묶음은 한 번, 기타 질문·보이지 않는 프로그램·익명 요청은 빼고,
    # 순서는 참여한 활동과 같이 게시일이 늦은 순이다(AI가 정함)
    old = make(title="s73 옛", series_key="s73-series", posted_at=date(2025, 6, 1))
    new = make(title="s73 새", series_key="s73-series", posted_at=date(2026, 6, 1))
    other = make(title="s73 다른", posted_at=date(2026, 3, 1))
    anon_pid = make(title="s73 익명", posted_at=date(2026, 9, 1))
    asker, anon_asker, blocked, blocker = (add_user(conn, email=f"s73people{n:02}@gmail.com") for n in range(1, 5))
    send(conn, asker, me, old, status="declined")
    send(conn, asker, me, new, status="accepted")
    send(conn, asker, me, other)
    send(conn, asker, me, make(category="화면에서 뺌"))
    send(conn, asker, me, None)
    send(conn, asker, me, anon_pid, anon=True, status="accepted")
    block(conn, me, asker, anon_only=True)  # 익명 방에서 한 차단은 그 방에만 적용한다(사람 단위가 아니다)
    send(conn, anon_asker, me, other, anon=True)
    send(conn, blocked, me, other)
    block(conn, me, blocked)
    send(conn, blocker, me, other)
    block(conn, blocker, me)
    got = client.get(PEOPLE.format(asker))
    assert got.status_code == 200
    assert [(p["id"], p["title"]) for p in got.json()["asked"]] == [(new, "s73 새"), (other, "s73 다른")]
    assert client.get(TOPICS.format(asker)).status_code == 200

    conn.execute(update(users).where(users.c.id == me).values(name="나재학"))  # 이름이 없으면 대화 요청을 보내지 못한다

    def reply(uid):
        return client.post("/api/chat", json={"me_id": me, "to_user": uid, "program_id": None, "anon": False, "question": "답장이에요"})

    assert reply(asker).status_code == 201
    # 나를 차단한 사람은 열린다. 404면 차단이 드러나고, 익명 방의 질문자가 한 차단이면 그 질문자가 누구인지 드러난다
    # (community 4-4절, 11/4 개발자 결정). 대화 요청은 chat.ask가 숨긴 요청으로 넣는다
    assert client.get(PEOPLE.format(blocker)).status_code == 200
    assert client.get(TOPICS.format(blocker)).status_code == 200
    assert reply(blocker).status_code == 201
    # 익명 요청의 보낸 사람, 내가 차단한 사람은 열지 않는다
    for uid in (anon_asker, blocked):
        error(client.get(PEOPLE.format(uid)), 404, "person_not_found")
        error(client.get(TOPICS.format(uid)), 404, "person_not_found")
        error(reply(uid), 404, "person_not_found")
    # 나 말고 다른 사람에게 보낸 요청은 열 수 있게 하지 않고 asked에도 없다(누가 누구에게 무엇을 물었는지 드러나지 않게)
    third, stranger = (add_user(conn, email=f"s73people{n:02}@gmail.com") for n in (5, 6))
    send(conn, asker, third, anon_pid)
    send(conn, stranger, third, other)
    assert [p["id"] for p in client.get(PEOPLE.format(asker)).json()["asked"]] == [new, other]
    error(client.get(PEOPLE.format(stranger)), 404, "person_not_found")


def test_person_asked_hides_block(conn, client, me, make, fake_clock):
    # 다른 길(연락처 목록)로 열리는 사람의 asked는 차단과 관계없이 나에게 보인 요청의 활동이다. 상대가 나를 차단해도
    # 나간 것과 같아야 차단이 드러나지 않는다(community 4-4절). 차단으로 숨긴 요청(받은 쪽에 보인 적이 없다)은 뺀다(4-2절과 같다)
    pid, later = make(title="s73 차단 전"), make(title="s73 차단 뒤")
    blocker, blocked = (add_user(conn, email=f"s73people{n:02}@gmail.com", onboarded_at=AT, society="ITIS") for n in (7, 8))
    rooms = {uid: send(conn, uid, me, pid, status="accepted") for uid in (blocker, blocked)}
    chat.block(conn, blocker, rooms[blocker])  # 대화방 메뉴의 차단과 같다(방 상태도 바뀐다)
    chat.block(conn, me, rooms[blocked])
    send(conn, blocked, me, later, status="declined", silent=True)  # 차단한 뒤 온 요청은 chat.ask가 숨긴 요청으로 넣는다
    for uid in (blocker, blocked):
        assert [p["id"] for p in client.get(PEOPLE.format(uid)).json()["asked"]] == [pid]


def test_person_button(conn, client, me, login, make, fake_clock):
    senior = alumni(conn, 13)
    pid, other, hidden = make(), make(), make(category="화면에서 뺌")
    pick(conn, senior, pid)
    pick(conn, senior, other)
    room = send(conn, me, senior, pid, status="accepted")

    def button(query=""):
        got = client.get(PEOPLE.format(senior) + query).json()
        return got["connected"], got["button"]

    ranking = (False, {"kind": "request", "request_id": None})
    assert button() == ranking  # 랭킹에서 열면 연결됐어도 '대화 요청'(3-8절)
    assert button(f"?program_id={pid}") == button(f"?request_id={room}") == (True, {"kind": "chat", "request_id": room})
    assert button(f"?program_id={other}") == ranking
    for query in (f"?program_id={hidden}", f"?program_id={2**62}", f"?request_id={2**62}"):
        assert button(query) == ranking  # 조건에 맞지 않으면 없는 것처럼(6-12절)
    assert button(f"?program_id={other}&request_id={room}")[0] is True  # 둘 다 오면 request_id(AI가 정함)

    send(conn, me, senior, other, status="declined")
    asked = send(conn, me, senior, None)
    assert button() == (False, {"kind": "request_locked", "request_id": None})  # 고를 활동이 하나도 남지 않았다
    assert button(f"?program_id={other}") == (False, {"kind": "declined", "request_id": None})
    assert button(f"?request_id={asked}") == (False, {"kind": "pending", "request_id": None})

    block(conn, me, senior)
    for query in ("", f"?program_id={pid}", f"?request_id={room}"):
        assert button(query) == (False, {"kind": "blocked", "request_id": None})  # 어디서 열든 차단함

    viewer = alumni(conn, 14)
    login(viewer)
    assert button(f"?program_id={pid}") == ranking  # 졸업생이 봐도 요청 상태대로다(v2-1106 3-6절)
    room = send(conn, viewer, senior, pid, status="accepted")
    assert button(f"?program_id={pid}") == (True, {"kind": "chat", "request_id": room})


def test_waiting_any_role(conn, client, login):
    # 답 기다리는 후배 수는 신분과 관계없이 내가 받은 대기 중 요청 수다(v2-1106 3-6절)
    asker = alumni(conn, 40)
    for uid in (add_user(conn, email="s65people01@gmail.com"), alumni(conn, 41)):
        send(conn, asker, uid, None)
        login(uid)
        assert client.get("/api/community/summary").json()["waiting"] == 1
    login(asker)
    assert client.get("/api/community/summary").json()["waiting"] == 0  # 보낸 사람에게는 들지 않는다


def test_topics(conn, client, me, make, fake_clock):
    senior = alumni(conn, 15)
    new, old = make(title="s50 새", posted_at=date(2026, 9, 1)), make(title="s50 옛", posted_at=date(2026, 3, 1))
    for p in (old, new, make(category="화면에서 뺌")):
        pick(conn, senior, p)
    send(conn, me, senior, old, status="accepted")
    assert client.get(TOPICS.format(senior)).json() == {
        "items": [
            {"program_id": new, "title": "s50 새", "status": "none"},
            {"program_id": old, "title": "s50 옛", "status": "connected"},
            {"program_id": None, "title": "기타 질문", "status": "none"},
        ]
    }


def test_anon_room_request_id_is_ignored(conn, client, me, make, fake_clock):
    # 받은 쪽이 익명 방 번호에 user_id를 바꿔 넣어도 답이 request_id 없이 부른 것과 같다(10절 '익명')
    pid = make()
    junior, other, stranger = (add_user(conn, email=f"s50people{n:02}@gmail.com") for n in (16, 17, 18))
    pick(conn, junior, pid)
    pick(conn, other, pid)
    room = send(conn, junior, me, None, anon=True, status="accepted")
    for uid in (junior, other, stranger):
        for path in (PEOPLE, TOPICS):
            plain, guessed = client.get(path.format(uid)), client.get(path.format(uid) + f"?request_id={room}")
            assert (guessed.status_code, guessed.json()) == (plain.status_code, plain.json())


@pytest.mark.parametrize("query", ["?program_id=x", f"?request_id={2**63}"])
def test_person_bad_query(client, me, query):
    assert client.get(PEOPLE.format(1) + query).status_code == 422


def test_topics_chip_is_seniors_program(conn, client, me, make, fake_clock):
    # 선배 목록의 program.id와 칩의 program_id는 같은 묶음 대표 번호다. 지난 공지 상세에서 들어와도 칩이 미리 골라진다(server.md S50 'F53에서 넘김')
    old = make(series_key="s50-camp", title="2025 캠프", posted_at=date(2025, 7, 1))
    new = make(series_key="s50-camp", title="2026 캠프", posted_at=date(2026, 7, 1))
    senior = alumni(conn, 31)
    pick(conn, senior, old)  # 옛 번호로 고른 활동
    program = client.get(SENIORS.format(old)).json()["program"]
    chips = client.get(TOPICS.format(senior)).json()["items"]
    assert program["id"] == chips[0]["program_id"] == new


def test_share(conn, client, me, make, fake_clock):
    pid = make(title="s51 현장실습", category="취업·인턴", dept="경영대학")
    pick(conn, me, pid)
    junior = add_user(conn, email="s51apitest01@gmail.com")
    asked = fake_clock.now - timedelta(hours=1)
    rid = send(conn, junior, me, None, anon=True, created_at=asked)
    say(conn, rid, "from", "진로를 어떻게 정하셨나요?", created_at=asked)
    response = client.get("/api/share")
    assert response.status_code == 200
    assert response.json() == {
        "waiting": [{  # 재학생에게는 빠른 응답 안내가 없다
            "id": rid, "status": "pending", "program": None, "from_review": False, "question": "진로를 어떻게 정하셨나요?",
            "asked_at": "2026-10-26T08:00:00+09:00", "peer": {"anon": True}, "fast_until": None,
        }],
        "todo": [{"program": {"id": pid, "title": "s51 현장실습", "category": "job", "dept": "경영대학"}, "saved_count": 0, "review_count": 0}],
        "done": [],
        "has_activities": True,
        "my_rank": {"role": "student", "total": 0, "rank": None, "score": 0, "goal_rank": None, "goal_left": None, "progress": 0, "waiting": 1},
        "career_check": False,
    }


def test_summary(conn, client, me):
    send(conn, add_user(conn, email="s51apitest02@gmail.com"), me, None)
    response = client.get("/api/community/summary")
    assert response.status_code == 200
    assert response.json() == {"chat_dot": True, "request_count": 1, "new_request": True, "waiting": 1, "my_reviews": 0, "activities": 0}


def test_program_title_is_str_in_openapi():
    # 제목은 programs brief에서 오고 보이는 대표 공지는 제목이 빈 값이 아니다(programs 5절). 넓으면 화면의
    # `program?.title ?? '기타 질문'`이 실제 프로그램을 '기타 질문'으로 보일 수 있는 모양이 된다(F42 ③)
    title = app.openapi()["components"]["schemas"]["Program"]["properties"]["title"]
    assert title.get("type") == "string"
