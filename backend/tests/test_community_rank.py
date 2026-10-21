"""랭킹의 시즌과 점수(server.md S49 ①, community 명세 4-7·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import date, datetime, timedelta

from sqlalchemy import update
from test_community_groups import REVIEW, review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.rank import score, season, stats
from konnect.core.clock import KST
from konnect.core.tables.community import chat_messages, chat_requests, referrals, review_helpful, reviews

NOW = datetime(2026, 10, 27, 12, 0, tzinfo=KST)
IN = datetime(2026, 10, 1, 12, 0, tzinfo=KST)  # 이번 시즌(2026-2학기)
LAST = datetime(2026, 8, 31, 23, 0, tzinfo=KST)  # 지난 시즌(2026-1학기)


def person(conn, n, role="alumni"):
    return add_user(conn, email=f"s49rank{n:02}@gmail.com", role=role)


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
