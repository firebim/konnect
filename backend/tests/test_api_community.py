"""community API(server.md S41~, community 명세 6절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다(로그인 시험은 S9의 test_account_session.py).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select
from test_api_programs import error, login, me  # noqa: F401  login·me는 시험 도구다
from test_community_chat import ask as send
from test_community_chat import block
from test_community_groups import ask, pick
from test_community_rank import done
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.core.tables.community import activity_picks

ACTIVITIES = "/api/me/activities"
RANK = "/api/rank"
SENIORS = "/api/programs/{}/seniors"


def picks(conn, uid):
    c = activity_picks.c
    return set(conn.execute(select(c.program_id, c.added_at).where(c.user_id == uid)).all())


def put(client, *ids):
    return client.put(ACTIVITIES, json={"program_ids": list(ids)})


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
    assert client.put(ACTIVITIES, json=body).status_code == 422


def test_rank(conn, client, me, make, fake_clock):
    senior = add_user(conn, email="s49apitest01@gmail.com", role="alumni", name="김선배", department="경영정보학부", adm_year=2015)
    done(conn, senior, make(), at=fake_clock.now - timedelta(days=1))
    ask(conn, add_user(conn, email="s49apitest02@gmail.com"), me, None)  # 나에게 답을 기다리는 후배
    response = client.get(RANK, params={"role": "alumni"})
    assert response.status_code == 200
    person = {"id": senior, "name": "김선배", "role": "alumni", "department": "경영정보학부", "adm_year": 2015, "photo_url": None}
    assert response.json() == {
        "role": "alumni",
        "season": {"name": "2026-2학기", "start": "2026-09-01", "end": "2027-02-28", "days_left": 125, "progress": 30},
        "total": 1,
        "podium": [{"person": person, "rank": 1, "score": 10, "title": "최고의 길잡이", "helped": 0, "me": False}],
        "list": [],
        # 탭과 관계없이 내 신분(재학생)의 순위다
        "me": {"role": "student", "total": 0, "rank": None, "score": 0, "goal_rank": None, "goal_left": None, "progress": 0, "waiting": 1},
    }


@pytest.mark.parametrize("query", ["", "?role=staff", "?role=Alumni"])
def test_rank_bad_role(client, me, query):
    assert client.get(RANK + query).status_code == 422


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

    login(plain)  # 졸업생에게는 건 상태가 없다
    items = client.get(SENIORS.format(pid)).json()["items"]
    assert plain not in [i["person"]["id"] for i in items]
    assert {(i["status"], i["request_id"]) for i in items} == {(None, None)}


def test_seniors_not_found(conn, client, me, make):
    assert client.get(SENIORS.format(make())).json()["items"] == []
    error(client.get(SENIORS.format(make(category="화면에서 뺌"))), 404, "program_not_found")
    error(client.get(SENIORS.format(2**62)), 404, "program_not_found")
