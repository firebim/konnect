"""묶음과 참여한 활동(server.md S41, community 명세 4-2·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import date

from sqlalchemy import update
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.groups import activities, people
from konnect.core.tables.community import activity_picks, chat_requests, reviews
from konnect.core.tables.notices import notices

REVIEW = {"term": "2026 여름방학 참가", "score": 5, "recommend": True, "body": "좋았어요", "tip": "", "verified": False}
REVIEW |= {"view_count": 0, "created_at": AT, "updated_at": AT}


def people_ids(conn, n):
    return [add_user(conn, email=f"s41groups{i:02}@gmail.com") for i in range(1, n + 1)]


def pick(conn, uid, pid):
    conn.execute(activity_picks.insert().values(user_id=uid, program_id=pid, added_at=AT))


def review(conn, uid, pid, **values):
    conn.execute(reviews.insert().values(user_id=uid, program_id=pid, **REVIEW | values))


def ask(conn, from_user, to_user, pid, silent=False):
    """대화 요청. 기타 질문은 `pid`가 None이다."""
    row = {"from_user": from_user, "to_user": to_user, "program_id": pid, "anon": False, "status": "pending"}
    conn.execute(chat_requests.insert().values(row | {"silent": silent, "created_at": AT}))


def mine(conn, uid):
    """{보이는 프로그램 식별자: (picked, auto)}"""
    return {a["program"]["id"]: (a["picked"], a["auto"]) for a in activities(conn, uid)}


def test_three_sources_merge(conn, make):
    me, junior = people_ids(conn, 2)
    picked, reviewed, asked, both = make(), make(), make(), make()
    pick(conn, me, picked)
    review(conn, me, reviewed, hidden_at=AT)  # 숨긴 리뷰도 든다
    ask(conn, junior, me, asked)
    pick(conn, me, both)
    review(conn, me, both)
    # 들지 않는 것: 지운 리뷰, 기타 질문, 차단으로 숨긴 요청, 내가 보낸 요청, 보이지 않는 프로그램
    review(conn, me, make(), deleted_at=AT)
    ask(conn, junior, me, None)
    ask(conn, junior, me, make(), silent=True)
    ask(conn, me, junior, make())
    pick(conn, me, make(category="화면에서 뺌"))
    assert mine(conn, me) == {picked: (True, False), reviewed: (False, True), asked: (False, True), both: (True, True)}


def test_series_is_one_group(conn, make):
    [me] = people_ids(conn, 1)
    old = make(series_key="s41-summer", posted_at=date(2025, 6, 1))
    new = make(series_key="s41-summer", posted_at=date(2026, 6, 1))
    moved = make(posted_at=date(2025, 1, 1))
    conn.execute(update(notices).where(notices.c.id == moved).values(rep_id=old))  # 대표가 바뀐 옛 식별자
    a, b = make(series_key=""), make(series_key="")  # 묶지 못한 공지는 각각 하나다
    pick(conn, me, old)
    review(conn, me, moved)
    pick(conn, me, a)
    pick(conn, me, b)
    # 다른 해 공지와 옛 식별자가 한 묶음이고, 이름은 게시일이 가장 늦은 대표다
    assert mine(conn, me) == {new: (True, True), a: (True, False), b: (True, False)}


def test_name_is_latest_visible_rep(conn, make):
    domestic = add_user(conn, email="s41groups01@gmail.com")
    intl = add_user(conn, email="s41groups02@gmail.com", is_intl=True)
    club = make(series_key="s41-kor", posted_at=date(2025, 9, 1), category="교내활동")
    kor = make(series_key="s41-kor", posted_at=date(2026, 9, 1), category="한국어·문화")
    make(series_key="s41-kor", posted_at=date(2027, 9, 1), category="화면에서 뺌")  # 모두에게 보이지 않는다
    pick(conn, domestic, club)
    pick(conn, intl, club)
    assert list(mine(conn, domestic)) == [club]  # 더 늦은 한국어·문화 대표가 있어도 보이는 대표의 이름이다
    assert list(mine(conn, intl)) == [kor]


def test_people(conn, make):
    me, picker, writer, senior, blocker, deleter, elsewhere = people_ids(conn, 7)
    old = make(series_key="s41-people", posted_at=date(2025, 6, 1))
    new = make(series_key="s41-people", posted_at=date(2026, 6, 1))
    pick(conn, picker, old)
    review(conn, writer, new, hidden_at=AT)
    ask(conn, me, senior, new)  # 질문을 받은 사람
    ask(conn, me, blocker, new, silent=True)  # 차단으로 숨긴 요청은 받은 사람의 활동이 아니다
    review(conn, deleter, old, deleted_at=AT)
    review(conn, None, new)  # 탈퇴한 사람의 리뷰는 번호가 빈 값이다(4-10절)
    pick(conn, me, new)  # 보는 사람 자신은 없다
    pick(conn, elsewhere, make())
    assert people(conn, new, me) == people(conn, old, me) == {picker, writer, senior}
