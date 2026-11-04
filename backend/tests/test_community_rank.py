"""랭킹의 시즌과 점수(server.md S49 ①, community 명세 4-7·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from test_community_groups import REVIEW, ask, review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.rank import _me, _table, close_last, ranking, score, season, stats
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
    assert got[senior] == {"reviews": 1, "first_review": 1, "helpful": 1, "answers": 1, "fast": 1, "satisfied": 1, "referred": 1}
    assert score(got[senior]) == 10 + 5 + 5 + 3 + 2 + 3 + 5


def test_student_has_no_alumni_items(conn, make):
    me, junior = person(conn, 1, "student"), person(conn, 2, "student")
    helpful(conn, done(conn, me, make()), junior)
    chat(conn, junior, me, answers=[(timedelta(hours=1), False)], thanked_at=IN)
    refer(conn, person(conn, 3), me)
    got = stats(conn, "student", NOW)
    assert got == {me: {"reviews": 1, "first_review": 1, "helpful": 1, "satisfied": 1}}
    assert score(got[me]) == 23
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
    assert stats(conn, "alumni", NOW)[me] == {
        "reviews": 1, "first_review": 1, "helpful": 1, "answers": 0, "fast": 0, "satisfied": 0, "referred": 0,
    }


def test_review_needs_term(conn, make):
    """참여 시기가 비어 있는 리뷰는 팁과 completed_at이 있어도 세지 않는다(참여 시기는 안 골라도 등록되지만 점수는 받지 못한다)."""
    me = person(conn, 1)
    done(conn, me, make(), term="")
    assert me not in stats(conn, "alumni", NOW)
    done(conn, me, make())
    assert stats(conn, "alumni", NOW)[me]["reviews"] == 1


# 첫 리뷰 보너스(S68, v2-1106 10-1절)
def test_first_review(conn, make):
    # 묶음에 리뷰가 없던 활동의 첫 다 채운 리뷰는 15점, 그 뒤 다른 사람의 리뷰는 10점이고 같은 사람의 둘째 리뷰는 0점이다
    first, later = person(conn, 1, "student"), person(conn, 2)  # 신분과 관계없이 받는다
    old = make(series_key="s68-camp", posted_at=date(2025, 6, 1))
    done(conn, first, old)
    done(conn, later, make(series_key="s68-camp", posted_at=date(2026, 6, 1)), at=IN + timedelta(hours=1))  # 같은 묶음의 다른 해
    done(conn, first, old, at=IN + timedelta(hours=2))
    student, alumni = stats(conn, "student", NOW), stats(conn, "alumni", NOW)
    assert student == {first: {"reviews": 1, "first_review": 1, "helpful": 0, "satisfied": 0}}
    assert score(student[first]) == 15
    assert alumni[later] == {"reviews": 1, "first_review": 0, "helpful": 0, "answers": 0, "fast": 0, "satisfied": 0, "referred": 0}
    assert score(alumni[later]) == 10


def test_first_review_moves(conn, make):
    # 첫 리뷰를 숨기거나 지우면 다음으로 다 채운 리뷰가 첫 리뷰다(저장하지 않고 셀 때 정한다)
    a, b, c = (person(conn, n) for n in (1, 2, 3))
    pid = make()
    ra = done(conn, a, pid)
    rb = done(conn, b, pid, at=IN + timedelta(hours=1))
    done(conn, c, pid, at=IN + timedelta(hours=2))

    def firsts():
        return {uid: got["first_review"] for uid, got in stats(conn, "alumni", NOW).items()}

    assert firsts() == {a: 1, b: 0, c: 0}
    conn.execute(update(reviews).where(reviews.c.id == ra).values(hidden_at=IN))
    assert firsts() == {b: 1, c: 0}
    conn.execute(update(reviews).where(reviews.c.id == rb).values(deleted_at=IN))
    assert firsts() == {c: 1}


def test_first_review_needs_complete(conn, make):
    # 덜 채운 리뷰(팁이나 참여 시기가 빈 것)는 먼저 썼어도 첫 리뷰를 차지하지 않는다
    a, b, c, me = (person(conn, n) for n in (1, 2, 3, 4))
    pid, early = make(), IN - timedelta(days=1)
    review(conn, a, pid, created_at=early)  # 팁 없음
    review(conn, b, pid, created_at=early, completed_at=early)  # 다 채웠다가 팁을 비움
    done(conn, c, pid, at=early, term="")  # 참여 시기 없음
    done(conn, me, pid)
    assert stats(conn, "alumni", NOW)[me]["first_review"] == 1


def test_first_review_out_of_season(conn, make):
    # 첫 리뷰가 지난 시즌이면 그 사람도 이번 시즌 5점이 없고, 이번 시즌에 쓴 다음 리뷰도 첫 리뷰가 아니다
    old, me = person(conn, 1), person(conn, 2)
    pid = make()
    done(conn, old, pid, at=LAST)
    done(conn, me, pid)
    got = stats(conn, "alumni", NOW)
    assert old not in got
    assert got[me]["first_review"] == 0
    # 오늘 쓴 첫 리뷰는 어제 점수(until이 오늘 0시)에 들지 않는다
    fresh, today = make(), datetime(2026, 10, 27, tzinfo=KST)
    done(conn, me, fresh, at=NOW - timedelta(hours=1))
    assert stats(conn, "alumni", today)[me]["first_review"] == 0
    assert stats(conn, "alumni", NOW)[me]["first_review"] == 1


def test_first_review_of_withdrawn(conn, make):
    # 탈퇴한 사람의 다 채운 리뷰도 숨기거나 지우지 않았으면 첫 리뷰 자리를 차지한다(화면의 리뷰 수에 든다, AI가 정함)
    me = person(conn, 1)
    pid = make()
    done(conn, None, pid, at=IN - timedelta(days=1))
    done(conn, me, pid)
    assert stats(conn, "alumni", NOW)[me]["first_review"] == 0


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
    """다 채운 리뷰 n개. 리뷰마다 새 활동이라 모두 첫 리뷰다(15n점, S68)."""
    for _ in range(n):
        done(conn, uid, make(), at=at)


def test_ties_and_order(conn, make):
    # 개인 순위는 경험 나누기의 my_rank와 프로필 열기(10번째까지)에 남는다(v2-1106 3-2절 '개인 점수는 그대로')
    a, b, me, top = (person(conn, n, created_at=AT + timedelta(days=n)) for n in range(1, 5))
    for uid in (a, b, me):
        points(conn, make, uid, 1)
    points(conn, make, top, 2)
    person(conn, 5)  # 0점은 줄·인원에 없다
    table = _table(conn, "alumni", me, NOW)
    # 같은 점수는 같은 등수, 자리는 보는 사람 먼저, 그다음 먼저 가입한 순
    assert [(uid, place) for uid, _, _, place in table] == [(top, 1), (me, 2), (a, 2), (b, 2)]
    assert _me(table, me) == {"total": 4, "rank": 2, "score": 15, "goal_rank": 1, "goal_left": 15, "progress": 50}


def test_goal(conn, make):
    people = [person(conn, n) for n in range(1, 12)]
    me = people[-1]
    for i, uid in enumerate(people[:-1]):
        points(conn, make, uid, 3 if i < 2 else 2)
    points(conn, make, me, 1)
    # 10등 밖이면 자리 10번째 사람의 점수가 목표다
    got = _me(_table(conn, "alumni", me, NOW), me)
    assert {k: got[k] for k in ("rank", "goal_rank", "goal_left", "progress")} == {
        "rank": 11, "goal_rank": 10, "goal_left": 15, "progress": 50,
    }
    # 1등이면 목표가 없고 막대는 100
    points(conn, make, me, 3)
    got = _me(_table(conn, "alumni", me, NOW), me)
    assert (got["rank"], got["goal_rank"], got["goal_left"], got["progress"]) == (1, None, None, 100)


def test_progress_below_100_unless_first():
    # 995 ÷ 1000을 반올림하면 100이 되어 1등이 아닌데 막대가 찬다(리뷰)
    assert _me([(1, {}, 1000, 1), (2, {}, 995, 2)], 2)["progress"] == 99


# 학회별 랭킹(S61, v2-1106 3-2·4절)
def member(conn, n, society, role="alumni"):
    return person(conn, n, role, onboarded_at=AT, society=society)


def rows_of(got):
    return [(s["name"], s["members"], s["score"], s["rank"], s["helped"]) for s in got["societies"]]


def test_society_sum(conn, make):
    # 학회마다 두 신분 회원의 점수를 더하고 0점 회원도 인원에 센다. 무소속·빈 값·온보딩 전은 빠지고, 회원 없는 학회도 0점으로 든다
    senior, junior = member(conn, 1, "ITIS"), member(conn, 2, "ITIS", "student")
    member(conn, 3, "ITIS")  # 0점
    points(conn, make, senior, 2)  # 30점
    chat(conn, person(conn, 10, "student"), senior, answers=[(timedelta(hours=1), False)], thanked_at=IN)  # 응답 3 + 빠른 2 + 만족 3
    rid = done(conn, junior, make())  # 15점
    helpful(conn, rid, person(conn, 11, "student"))  # 5점
    for n, society in ((4, "무소속"), (5, None)):
        points(conn, make, member(conn, n, society), 1)
    points(conn, make, person(conn, 6, society="SITA"), 1)  # 온보딩 전
    # 같은 점수는 같은 등수이고 자리는 가나다순이다(v2 localeCompare(…, 'ko')는 한글이 먼저)
    assert rows_of(ranking(conn, senior, "ITIS", NOW)) == [
        ("ITIS", 3, 38 + 20, 1, 2), ("한사랑", 0, 0, 2, 0), ("E-bizen", 0, 0, 2, 0), ("SITA", 0, 0, 2, 0), ("X-ville", 0, 0, 2, 0),
    ]


def test_society_skips_hidden_review(conn, make):
    # 숨긴 리뷰는 점수에도 도움 받은 후배 수에도 세지 않는다(community 4-7절)
    uid = member(conn, 1, "SITA")
    rid = done(conn, uid, make(), hidden_at=IN)
    helpful(conn, rid, person(conn, 2, "student"))
    assert ("SITA", 1, 0, 1, 0) in rows_of(ranking(conn, uid, "SITA", NOW))


def test_society_me(conn, make):
    e, i, s, h = (member(conn, n, name) for n, name in enumerate(("E-bizen", "ITIS", "SITA", "한사랑"), 1))
    points(conn, make, i, 12)
    points(conn, make, s, 12)
    points(conn, make, e, 8)
    ask(conn, person(conn, 9, "student"), e, None)  # 답을 기다리는 후배
    got = ranking(conn, e, "E-bizen", NOW)
    assert [(r["name"], r["rank"]) for r in got["societies"]] == [("ITIS", 1), ("SITA", 1), ("E-bizen", 3), ("한사랑", 4), ("X-ville", 4)]
    # 바로 위 점수의 학회까지 남은 점수와 진행 막대(120 ÷ 180을 반올림, v2 myRankCard)
    assert got["me"] == {"society": "E-bizen", "rank": 3, "score": 120, "goal_rank": 1, "goal_left": 60, "progress": 67, "waiting": 1}
    assert ranking(conn, h, "한사랑", NOW)["me"] == {
        "society": "한사랑", "rank": 4, "score": 0, "goal_rank": 3, "goal_left": 120, "progress": 0, "waiting": 0,
    }
    # 1등이면 목표가 없고 막대는 100
    first = ranking(conn, i, "ITIS", NOW)["me"]
    assert (first["rank"], first["goal_rank"], first["goal_left"], first["progress"]) == (1, None, None, 100)
    # 무소속이거나 빈 값이면 순위가 없다
    for society in ("무소속", None):
        assert ranking(conn, h, society, NOW)["me"] == {
            "society": society, "rank": None, "score": None, "goal_rank": None, "goal_left": None, "progress": None, "waiting": 0,
        }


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
    assert history(conn) == {a: ["alumni", 1, 3, 30], b: ["alumni", 1, 3, 30], c: ["alumni", 3, 3, 15], s1: ["student", 1, 1, 15]}
    assert conn.scalar(select(rank_seasons.c.closed_at).where(rank_seasons.c.season == "2026-2학기")) == at


def test_close_last_once(conn, make):
    me = person(conn, 1)
    points(conn, make, me, 1)
    close_last(conn, NEXT)
    points(conn, make, me, 1)  # 닫은 뒤 바뀐 점수는 다시 세지 않는다
    close_last(conn, NEXT + timedelta(days=1))
    assert history(conn) == {me: ["alumni", 1, 1, 15]}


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
