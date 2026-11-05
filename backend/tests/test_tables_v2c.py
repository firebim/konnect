"""v2 셋째 마이그레이션 제약(server.md S75, v2-1106 명세 12-1절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from konnect.core.tables.community import board_posts
from test_tables_account import add_user, rejected
from test_tables_v2 import EVENT, JOB, add_post

MIXER = JOB | {"cat": "mixer", "sub": "ITIS", "target": None}


def test_mixer_needs_author_and_no_target(conn):
    me = add_user(conn, role="alumni")
    add_post(conn, author_id=me, **MIXER)
    add_post(conn, author_id=me, **MIXER | {"sub": "누구나"})
    post = board_posts.insert()
    rejected(conn, post.values(**MIXER))
    rejected(conn, post.values(author_id=me, **MIXER | {"target": "anyone"}))


def test_event_by_alumni_or_operators(conn):
    me = add_user(conn, role="alumni")
    add_post(conn, author_id=me, **EVENT | {"target": "student"})
    add_post(conn, author_id=me, **EVENT)
    add_post(conn, **EVENT)
    add_post(conn, **EVENT | {"target": "alumni"})


def test_others_stay_rejected(conn):
    me = add_user(conn, role="alumni")
    post = board_posts.insert()
    rejected(conn, post.values(**JOB))  # 쓴 사람 없는 글은 행사뿐이다
    rejected(conn, post.values(author_id=me, **JOB | {"target": None}))  # 채용은 대상이 필수다
    for cat, sub in (("occasion", "결혼"), ("meetup", "학번")):
        rejected(conn, post.values(author_id=me, **JOB | {"cat": cat, "sub": sub}))  # 대상이 없어야 한다
    rejected(conn, post.values(author_id=me, **JOB | {"cat": "notice", "target": None}))
