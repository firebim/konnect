"""랭킹의 시즌과 점수(server.md S49 ①, community 명세 4-7·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from test_community_groups import REVIEW, review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.rank import _me, close_last, ranking, score, season, stats, title
from konnect.core.clock import KST
from konnect.core.tables.community import (
    chat_messages, chat_requests, rank_history, rank_seasons, referrals, review_helpful, reviews,
)

NOW = datetime(2026, 10, 27, 12, 0, tzinfo=KST)
IN = datetime(2026, 10, 1, 12, 0, tzinfo=KST)  # 이번 시즌(2026-2학기)
LAST = datetime(2026, 8, 31, 23, 0, tzinfo=KST)  # 지난 시즌(2026-1학기)


def person(conn, n, role="alumni", **values):
    return add_user(conn, email=f"s49rank{n:02}@gmail.com", role=role, **values)


def done(conn, uid, pid, at=IN, **values):
    """다 채운 리뷰(팁 있음)의 번호."""
    row = REVIEW | {"user_id": uid, "program_id": pid, "tip": "미리 준비하세요", "completed_at": at} | values
    return conn.scalar(reviews.insert().values(row).returning(reviews.c.id))


def helpful(conn, review_id, uid, at=IN):
    conn.execute(review_helpful.insert().values(review_id=review_id, user_id=uid, created_at=at))


def chat(conn, junior, senior, asked=IN, answers=(), thanked_at=None):
    """수락된 대화. `answers`는 받은 쪽 글의 (질문 뒤 시간, 숨김 여부)다."""
    row = {"from_user": junior, "to_user": senior, "program_id": None, "anon": False, "status": "accepted", "silent": False}
    rid = conn.scalar(
        chat_requests.insert().values(row | {"created_at": asked, "thanked_at": thanked_at}).returning(chat_requests.c.id)
    )
    conn.execute(chat_messages.insert().values(request_id=rid, side="from", text="질문", created_at=asked))
    for after, hidden in answers:
        at = asked + after
        conn.execute(chat_messages.insert().values(request_id=rid, side="to", text="답", created_at=at, hidden_at=at if hidden else None))
    return rid


def refer(conn, uid, referrer, at=IN):
    conn.execute(referrals.insert().values(user_id=uid, referrer_id=referrer, created_at=at))


def test_season():
    s = season(date(2026, 10, 27))
    assert s == {"name": "2026-2학기", "start": date(2026, 9, 1), "end": date(2027, 2, 28), "days_left": 124, "progress": 31}
    assert season(date(2027, 2, 28))["name"] == "2026-2학기"
    assert season(date(2027, 2, 28))["days_left"] == 0
    assert season(date(2028, 2, 29))["end"] == date(2028, 2, 29)  # 윤년
    first = season(date(2027, 3, 1))
    assert (first["name"], first["start"], first["end"], first["progress"]) == ("2027-1학기", date(2027, 3, 1), date(2027, 8, 31), 0)
    assert season(date(2026, 8, 31))["name"] == "2026-1학기"


def test_six_items(conn, make):
    senior, junior, other = person(conn, 1), person(conn, 2, "student"), person(conn, 3)
    rid = done(conn, senior, make())
    helpful(conn, rid, junior)
    chat(conn, junior, senior, answers=[(timedelta(hours=1), False)], thanked_at=IN + timedelta(hours=2))
    refer(conn, other, senior)
    got = stats(conn, "alumni", NOW)
    assert got[senior] == {"reviews": 1, "helpful": 1, "answers": 1, "fast": 1, "satisfied": 1, "referred": 1}
    assert score(got[senior]) == 10 + 5 + 3 + 2 + 3 + 5


def test_student_has_no_alumni_items(conn, make):
    me, junior = person(conn, 1, "student"), person(conn, 2, "student")
    helpful(conn, done(conn, me, make()), junior)
    chat(conn, junior, me, answers=[(timedelta(hours=1), False)], thanked_at=IN)
    refer(conn, person(conn, 3), me)
    got = stats(conn, "student", NOW)
    assert got == {me: {"reviews": 1, "helpful": 1, "satisfied": 1}}
    assert score(got[me]) == 18
    assert stats(conn, "alumni", NOW) == {}  # 재학생은 졸업생 줄에 없다


def test_one_review_per_group(conn, make):
    me = person(conn, 1)
    done(conn, me, make(series_key="s49-summer", posted_at=date(2025, 6, 1)), at=IN)
    done(conn, me, make(series_key="s49-summer", posted_at=date(2026, 6, 1)), at=IN + timedelta(days=1))
    done(conn, me, make())
    assert stats(conn, "alumni", NOW)[me]["reviews"] == 2
    # 묶음의 가장 이른 리뷰가 지난 시즌이면 이번 시즌의 둘째 리뷰는 세지 않는다
    other = person(conn, 2)
    done(conn, other, make(series_key="s49-winter", posted_at=date(2025, 1, 1)), at=LAST)
    done(conn, other, make(series_key="s49-winter", posted_at=date(2026, 1, 1)), at=IN)
    assert other not in stats(conn, "alumni", NOW)


def test_review_needs_tip_and_visibility(conn, make):
    me, fan = person(conn, 1), person(conn, 2)
    review(conn, me, make())  # 팁 없음
    review(conn, me, make(), completed_at=IN)  # 다 채웠다가 팁을 비움
    review(conn, me, make(), tip="팁")  # completed_at이 빈 줄(손으로 넣은 줄)도 오류 없이 세지 않는다
    hidden = done(conn, me, make(), hidden_at=IN)
    helpful(conn, hidden, fan)
    helpful(conn, done(conn, me, make(), deleted_at=IN), fan)
    assert me not in stats(conn, "alumni", NOW)
    conn.execute(update(reviews).where(reviews.c.id == hidden).values(hidden_at=None))  # 숨김을 풀면 다시 센다
    assert stats(conn, "alumni", NOW)[me] == {"reviews": 1, "helpful": 1, "answers": 0, "fast": 0, "satisfied": 0, "referred": 0}


def test_review_needs_term(conn, make):
    """참여 시기가 비어 있는 리뷰는 팁과 completed_at이 있어도 세지 않는다(참여 시기는 안 골라도 등록되지만 점수는 받지 못한다)."""
    me = person(conn, 1)
    done(conn, me, make(), term="")
    assert me not in stats(conn, "alumni", NOW)
    done(conn, me, make())
    assert stats(conn, "alumni", NOW)[me]["reviews"] == 1


def test_answers_and_fast(conn):
    me, junior = person(conn, 1), person(conn, 2, "student")
    hour = timedelta(hours=1)
    chat(conn, junior, me, answers=[(hour, False), (2 * hour, False)])  # 답이 둘이어도 응답 하나, 빠른 응답 하나
    chat(conn, junior, me, answers=[(24 * hour, False)])  # 24시간이 지난 첫 답
    chat(conn, junior, me, answers=[(hour, True), (30 * hour, False)])  # 숨긴 첫 답은 세지 않는다
    chat(conn, junior, me, answers=[(hour, True)])  # 숨긴 답뿐
    chat(conn, junior, me)  # 수락만 하고 답하지 않음
    got = stats(conn, "alumni", NOW)[me]
    assert (got["answers"], got["fast"]) == (3, 1)


def test_only_this_season_and_until(conn, make):
    me, junior = person(conn, 1), person(conn, 2, "student")
    rid = done(conn, me, make(), at=LAST)
    helpful(conn, rid, junior, at=LAST)
    chat(conn, junior, me, asked=LAST - timedelta(hours=2), answers=[(timedelta(hours=1), False)], thanked_at=LAST)
    refer(conn, person(conn, 3), me, at=LAST)
    assert me not in stats(conn, "alumni", NOW)
    # 시즌 첫날 0시는 이번 시즌이다. until 뒤의 일(어제 점수를 다시 셀 때 오늘 일)은 세지 않는다
    helpful(conn, rid, person(conn, 4, "student"), at=datetime(2026, 9, 1, tzinfo=KST))
    assert stats(conn, "alumni", NOW)[me]["helpful"] == 1
    helpful(conn, rid, person(conn, 5, "student"), at=NOW)
    assert stats(conn, "alumni", NOW)[me]["helpful"] == 1



def points(conn, make, uid, n, at=IN):
    """다 채운 리뷰 n개(10n점)."""
    for _ in range(n):
        done(conn, uid, make(), at=at)


def ids(rows):
    return [(r["person"]["id"], r["rank"]) for r in rows]


def test_ties_and_order(conn, make):
    a, b, me, top = (person(conn, n, created_at=AT + timedelta(days=n)) for n in range(1, 5))
    for uid in (a, b, me):
        points(conn, make, uid, 1)
    points(conn, make, top, 2)
    person(conn, 5)  # 0점은 줄·인원에 없다
    got = ranking(conn, "alumni", me, "alumni", NOW)
    assert got["total"] == 4
    # 같은 점수는 같은 등수, 자리는 보는 사람 먼저, 그다음 먼저 가입한 순
    assert (ids(got["podium"]), ids(got["list"])) == ([(top, 1), (me, 2), (a, 2)], [(b, 2)])
    assert [r["me"] for r in got["podium"]] == [False, True, False]
    assert got["me"] == {
        "role": "alumni", "total": 4, "rank": 2, "score": 10, "goal_rank": 1, "goal_left": 10, "progress": 50, "waiting": 0,
    }


def test_my_row_within_ten_and_top_ties(conn, make):
    people = [person(conn, n) for n in range(1, 13)]
    me = people[-1]  # 가장 늦게 가입했어도 같은 점수에서는 맨 앞이다
    for uid in people:
        points(conn, make, uid, 1)
    got = ranking(conn, "alumni", me, "alumni", NOW)
    assert got["total"] == 12 and len(got["list"]) == 7
    assert got["podium"][0]["person"]["id"] == me
    # 등수 1이 여럿이면 모두 칭호와 도움 받은 후배 수를 받는다
    a, b = person(conn, 20), person(conn, 21)
    points(conn, make, a, 1)
    rid = done(conn, a, make())
    helpful(conn, rid, person(conn, 22, "student"))
    helpful(conn, rid, person(conn, 23, "student"))
    points(conn, make, b, 3)
    got = ranking(conn, "alumni", me, "alumni", NOW)
    assert [(r["person"]["id"], r["rank"], r["title"], r["helped"]) for r in got["podium"]] == [
        (a, 1, "최고의 길잡이", 2), (b, 1, "최고의 길잡이", 0), (me, 3, "첫 리뷰", None),
    ]


def test_goal(conn, make):
    people = [person(conn, n) for n in range(1, 12)]
    me = people[-1]
    for i, uid in enumerate(people[:-1]):
        points(conn, make, uid, 3 if i < 2 else 2)
    points(conn, make, me, 1)
    # 10등 밖이면 자리 10번째 사람의 점수가 목표다
    got = ranking(conn, "alumni", me, "alumni", NOW)
    assert me not in [r["person"]["id"] for r in got["podium"] + got["list"]]
    assert {k: got["me"][k] for k in ("rank", "goal_rank", "goal_left", "progress")} == {
        "rank": 11, "goal_rank": 10, "goal_left": 10, "progress": 50,
    }
    # 1등이면 목표가 없고 막대는 100
    points(conn, make, me, 3)
    got = ranking(conn, "alumni", me, "alumni", NOW)["me"]
    assert (got["rank"], got["goal_rank"], got["goal_left"], got["progress"]) == (1, None, None, 100)


def test_progress_below_100_unless_first():
    # 995 ÷ 1000을 반올림하면 100이 되어 1등이 아닌데 막대가 찬다(리뷰)
    assert _me([(1, {}, 1000, 1), (2, {}, 995, 2)], 2)["progress"] == 99


def test_zero_point_me_and_other_tab(conn, make):
    points(conn, make, person(conn, 1), 1)
    me = person(conn, 2, "student")
    got = ranking(conn, "alumni", me, "student", NOW)
    assert got["total"] == 1
    assert got["me"] == {
        "role": "student", "total": 0, "rank": None, "score": 0, "goal_rank": None, "goal_left": None, "progress": 0, "waiting": 0,
    }


def test_move(conn, make):
    viewer = person(conn, 9)
    x, y, z, a, b, c = (person(conn, n, created_at=AT + timedelta(days=n)) for n in range(1, 7))
    today = NOW - timedelta(hours=1)
    for uid in (x, y, z):
        points(conn, make, uid, 3)
    points(conn, make, a, 2)
    points(conn, make, b, 1)
    points(conn, make, b, 2, at=today)
    points(conn, make, c, 1, at=today)
    got = ranking(conn, "alumni", viewer, "alumni", NOW)["list"]
    # 어제(오늘 0시 전) a 4등·b 5등, 오늘 b 1등·a 5등. 어제 0점이면 0이다
    assert [(r["person"]["id"], r["rank"], r["move"]) for r in got] == [(b, 1, 4), (a, 5, -1), (c, 6, 0)]


@pytest.mark.parametrize(
    ("counts", "place", "want"),
    [
        ({"reviews": 1, "helpful": 0, "satisfied": 0}, 1, "최고의 길잡이"),
        ({"reviews": 1, "helpful": 5, "satisfied": 0}, 2, "꼼꼼한 리뷰어"),
        ({"reviews": 2, "helpful": 4, "satisfied": 0}, 2, "성실한 리뷰어"),
        ({"reviews": 1, "helpful": 4, "satisfied": 0}, 2, "첫 리뷰"),
        ({"reviews": 1, "helpful": 0, "satisfied": 5}, 2, "친절한 답변왕"),
        ({"reviews": 0, "helpful": 0, "satisfied": 2}, 2, "성실한 답변러"),
        # 응답 쪽(6 + 4)이 리뷰 쪽(10) 이상이면 응답 쪽이다
        ({"reviews": 1, "helpful": 0, "answers": 2, "fast": 2, "satisfied": 0, "referred": 0}, 2, "첫 답변"),
        # 추천인은 두 쪽보다 클 때만이다
        ({"reviews": 1, "helpful": 0, "answers": 0, "fast": 0, "satisfied": 0, "referred": 2}, 2, "첫 리뷰"),
        ({"reviews": 1, "helpful": 0, "answers": 0, "fast": 0, "satisfied": 0, "referred": 3}, 2, "든든한 연결고리"),
    ],
)
def test_title(counts, place, want):
    assert title(counts, place) == want



# 지난 학기 기록(S51 ②, 4-7절 '지난 학기 기록', 10절 '기록')
NEXT = datetime(2027, 3, 1, tzinfo=KST)  # 다음 시즌(2027-1학기) 첫날 0시


def history(conn, season="2026-2학기"):
    c = rank_history.c
    rows = conn.execute(select(c.user_id, c.role, c.rank, c.total, c.score).where(c.season == season)).all()
    return {uid: rest for uid, *rest in rows}


def test_close_last(conn, make):
    a, b, c = (person(conn, n) for n in (1, 2, 3))
    s1, s2 = person(conn, 4, "student"), person(conn, 5, "student")
    points(conn, make, a, 2)
    points(conn, make, b, 2)
    points(conn, make, c, 1)
    points(conn, make, c, 1, at=LAST)  # 그 앞 시즌의 일은 세지 않는다
    points(conn, make, s1, 1, at=datetime(2026, 9, 1, tzinfo=KST))  # 시즌 첫날 0시는 그 시즌이다
    points(conn, make, s2, 3, at=NEXT)  # 새 시즌 첫날 0시의 일은 새 시즌이다. 지난 시즌 0점이라 기록이 없다
    at = NEXT + timedelta(hours=9)
    close_last(conn, at)
    # 신분마다 1점 이상인 사람만, 인원도 그 사람 수다(DIFF-321). 같은 점수는 같은 등수다
    assert history(conn) == {a: ["alumni", 1, 3, 20], b: ["alumni", 1, 3, 20], c: ["alumni", 3, 3, 10], s1: ["student", 1, 1, 10]}
    assert conn.scalar(select(rank_seasons.c.closed_at).where(rank_seasons.c.season == "2026-2학기")) == at


def test_close_last_once(conn, make):
    me = person(conn, 1)
    points(conn, make, me, 1)
    close_last(conn, NEXT)
    points(conn, make, me, 1)  # 닫은 뒤 바뀐 점수는 다시 세지 않는다
    close_last(conn, NEXT + timedelta(days=1))
    assert history(conn) == {me: ["alumni", 1, 1, 10]}


def test_close_last_overlap(engine, conn, make):
    # 두 요청이 겹치면 뒤 요청은 앞 요청이 확정할 때까지 기다렸다가 아무것도 넣지 않는다.
    # 다른 연결이 보려면 확정해야 해서 개발 DB에 없을 먼 시즌(2030-2학기)을 쓰고 끝나면 지운다
    far, season_name = datetime(2031, 3, 2, tzinfo=KST), "2030-2학기"
    me = person(conn, 1)
    points(conn, make, me, 1, at=datetime(2030, 10, 1, tzinfo=KST))
    conn.execute(text("SET lock_timeout = '5s'"))  # 잘못 기다리면 멈추지 않고 오류로 드러나게 한다
    with engine.connect() as other, ThreadPoolExecutor(1) as pool:
        try:
            close_last(other, far)  # 앞 요청이 시즌을 차지하고 아직 확정하지 않았다
            later = pool.submit(close_last, conn, far)
            time.sleep(0.5)
            waited = not later.done()
            other.commit()
            later.result(timeout=10)
            assert waited
            assert history(conn, season_name) == {}  # 앞 요청은 me를 보지 못했고, 뒤 요청은 넣지 않았다
        finally:
            other.rollback()
            other.execute(rank_history.delete().where(rank_history.c.season == season_name))
            other.execute(rank_seasons.delete().where(rank_seasons.c.season == season_name))
            other.commit()
