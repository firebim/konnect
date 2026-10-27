"""리뷰 규칙(server.md S42, community 명세 4-3·5·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text, update
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.community.reviews import delete, edit, view, write
from konnect.core.tables.community import reports, review_helpful, reviews

NEW = {"term": "2024 겨울방학 참가", "score": 5, "recommend": True, "body": "좋았어요", "tip": ""}

# 운영팀이 처리 끝남을 적은 뒤 돌리는 문장(5절 5번)
PURGE = (
    "DELETE FROM reviews v WHERE v.deleted_at IS NOT NULL AND NOT EXISTS "
    "(SELECT 1 FROM reports p WHERE p.review_id = v.id AND p.done_at IS NULL);"
)


def people(conn, n):
    return [add_user(conn, email=f"s42reviews{i:02}@gmail.com") for i in range(1, n + 1)]


def completed(conn, rid):
    return conn.scalar(select(reviews.c.completed_at).where(reviews.c.id == rid))


def report(conn, rid, uid, done_at=None):
    row = {"kind": "review", "review_id": rid, "reporter_id": uid, "created_at": AT, "done_at": done_at}
    return conn.scalar(reports.insert().values(row).returning(reports.c.id))


def test_completed_at_stays(conn, make, fake_clock):
    [me] = people(conn, 1)
    rid = write(conn, me, {"program_id": make()} | NEW)
    assert completed(conn, rid) is None
    fake_clock.now += timedelta(days=1)
    first = fake_clock.now
    edit(conn, me, rid, {"tip": "팁"})
    assert (view(conn, me, rid)["complete"], completed(conn, rid)) == (True, first)
    fake_clock.now += timedelta(days=1)
    edit(conn, me, rid, {"tip": ""})  # 팁을 비우면 complete만 거짓이다
    assert (view(conn, me, rid)["complete"], completed(conn, rid)) == (False, first)
    fake_clock.now += timedelta(days=1)
    edit(conn, me, rid, {"tip": "다른 팁"})  # 다시 채워도 처음 그대로다
    assert completed(conn, rid) == first
    assert completed(conn, write(conn, me, {"program_id": make()} | NEW | {"tip": "팁"})) == fake_clock.now


def test_term_needed_for_complete(conn, make, fake_clock):
    """참여 시기가 비어 있으면 팁이 있어도 다 채운 리뷰가 아니다. 참여 시기를 처음 채운 때 `completed_at`을 적는다."""
    [me] = people(conn, 1)
    rid = write(conn, me, {"program_id": make()} | NEW | {"term": "", "tip": "팁"})
    assert (view(conn, me, rid)["complete"], completed(conn, rid)) == (False, None)
    fake_clock.now += timedelta(days=1)
    first = fake_clock.now
    edit(conn, me, rid, {"term": "2026-1학기"})
    assert (view(conn, me, rid)["complete"], completed(conn, rid)) == (True, first)
    fake_clock.now += timedelta(days=1)
    edit(conn, me, rid, {"term": ""})  # 비우면 complete만 거짓이고 completed_at은 그대로다
    assert (view(conn, me, rid)["complete"], completed(conn, rid)) == (False, first)
    # 팁이 비어 있으면 참여 시기를 채워도 아니다
    rid = write(conn, me, {"program_id": make()} | NEW | {"term": ""})
    edit(conn, me, rid, {"term": "2026-1학기"})
    assert (view(conn, me, rid)["complete"], completed(conn, rid)) == (False, None)


def test_delete_waits_for_report(conn, make, fake_clock):
    me, other = people(conn, 2)
    plain, reported, done = (write(conn, me, {"program_id": make()} | NEW) for _ in range(3))
    for rid in (plain, reported, done):
        conn.execute(review_helpful.insert().values(review_id=rid, user_id=other, created_at=AT))
    pending, old = report(conn, reported, other), report(conn, done, other, done_at=AT)
    for rid in (plain, reported, done):
        delete(conn, me, rid)
    # 처리 전 신고가 있는 리뷰만 deleted_at을 적고 남는다. 나머지는 도움이 됐어요와 함께 없고, 신고 줄은 번호만 빈다
    assert conn.execute(select(reviews.c.id, reviews.c.deleted_at).where(reviews.c.user_id == me)).all() == [(reported, fake_clock.now)]
    assert conn.scalars(select(review_helpful.c.review_id).where(review_helpful.c.user_id == other)).all() == [reported]
    assert conn.scalar(select(reports.c.review_id).where(reports.c.id == old)) is None
    with pytest.raises(HTTPException) as e:
        view(conn, me, reported)  # 쓴 사람에게도 지운 리뷰다
    assert e.value.status_code == 404
    # 처리 끝남을 적고 5절 문장을 돌리면 리뷰가 없고, 신고 줄은 review_id가 빈 채 남는다
    conn.execute(update(reports).where(reports.c.id == pending).values(done_at=fake_clock.now))
    conn.execute(text(PURGE))
    assert conn.scalar(select(reviews.c.id).where(reviews.c.id == reported)) is None
    assert conn.execute(select(reports.c.id, reports.c.review_id).where(reports.c.id == pending)).all() == [(pending, None)]
