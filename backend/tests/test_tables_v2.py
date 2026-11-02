"""v2 반영 테이블(server.md S59, v2-1106 명세 2절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
users 세 칸과 chat_requests.board_post_id의 칸 모양은 test_tables_account·test_tables_community의 COLUMNS가 본다."""

import pytest
from sqlalchemy import func, inspect, select, text

from konnect.core.tables.account import feedback, users
from konnect.core.tables.community import board_posts, board_reactions, chat_requests, grad_credits
from test_tables_account import AT, USER, add_user, rejected
from test_tables_community import REQUEST
from test_tables_notices import add_notice, board  # noqa: F401  board는 시험 도구다

# v2-1106 2절. 자료형은 PostgreSQL udt 이름(int8=bigint, int4=integer), ?는 빈 값 가능.
COLUMNS = {
    "board_posts": "id int8, author_id int8?, cat text, sub text, target text?, title text, schedule text?, "
    "due date?, host text?, body text, created_at timestamptz, hidden_at timestamptz?",
    "board_reactions": "post_id int8, user_id int8, created_at timestamptz",
    "grad_credits": "id int8, year int4, society text, name text",
    "feedback": "id int8, user_id int8, kind text, body text, created_at timestamptz, answer text?, "
    "answered_at timestamptz?",
}

SOCIETIES = ["E-bizen", "ITIS", "SITA", "X-ville", "한사랑", "무소속"]
JOB = {"cat": "job", "sub": "인턴", "target": "student", "title": "서비스 기획 인턴", "body": "하는 일", "created_at": AT}
EVENT = {"cat": "event", "sub": "홈커밍", "title": "홈커밍데이", "host": "경영정보학부", "body": "안내", "created_at": AT}


def add_post(conn, **values):
    return conn.scalar(board_posts.insert().values(**values).returning(board_posts.c.id))


def test_columns_match_spec(conn):
    rows = conn.execute(
        text(
            "SELECT table_name, column_name, udt_name, is_nullable FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = ANY(:names) ORDER BY table_name, ordinal_position"
        ),
        {"names": list(COLUMNS)},
    )
    got = {}
    for table, column, udt, nullable in rows:
        got.setdefault(table, []).append(f"{column} {udt}{'?' if nullable == 'YES' else ''}")
    assert {t: ", ".join(cs) for t, cs in got.items()} == COLUMNS


def test_keys_and_indexes(conn):
    insp = inspect(conn)
    assert {t: insp.get_pk_constraint(t)["constrained_columns"] for t in COLUMNS} == {
        "board_posts": ["id"],
        "board_reactions": ["post_id", "user_id"],
        "grad_credits": ["id"],
        "feedback": ["id"],
    }
    # users를 지우면 글·반응·피드백이 함께 지워진다(2절 '탈퇴'). 모두 가리키는 테이블의 id다.
    fks = {
        (t, *fk["constrained_columns"], fk["referred_table"], *fk["referred_columns"], fk["options"].get("ondelete"))
        for t in COLUMNS
        for fk in insp.get_foreign_keys(t)
    }
    assert fks == {
        ("board_posts", "author_id", "users", "id", "CASCADE"),
        ("board_reactions", "post_id", "board_posts", "id", "CASCADE"),
        ("board_reactions", "user_id", "users", "id", "CASCADE"),
        ("feedback", "user_id", "users", "id", "CASCADE"),
    }
    assert {(t, *i["column_names"]) for t in COLUMNS for i in insp.get_indexes(t)} == {
        ("board_posts", "cat", "created_at"),
    }


@pytest.mark.parametrize("society", SOCIETIES)
def test_users_take_six_societies(conn, society):
    add_user(conn, society=society)


def test_users_profile_limits(conn):
    add_user(conn, email="s59tabletest01@gmail.com", intro="가" * 40, wish="나" * 30)
    rejected(conn, users.insert().values(**USER | {"society": "기타"}))
    rejected(conn, users.insert().values(**USER | {"intro": "가" * 41}))
    rejected(conn, users.insert().values(**USER | {"wish": "나" * 31}))


def test_post_author_and_target_follow_cat(conn):
    me = add_user(conn, role="alumni")
    add_post(conn, **EVENT)
    add_post(conn, author_id=me, **JOB)
    for cat, sub in (("occasion", "결혼"), ("meetup", "학번")):
        add_post(conn, **JOB | {"author_id": me, "cat": cat, "sub": sub, "target": None})
    post = board_posts.insert()
    rejected(conn, post.values(author_id=me, **EVENT))  # 행사는 운영팀만 올린다
    rejected(conn, post.values(**JOB))  # 사용자 글은 쓴 사람이 있다
    rejected(conn, post.values(author_id=me, **JOB | {"target": None}))
    rejected(conn, post.values(author_id=me, **JOB | {"cat": "meetup", "sub": "학번"}))  # 채용만 대상이 있다
    rejected(conn, post.values(**EVENT | {"target": "student"}))


def test_value_limits(conn):
    me = add_user(conn, role="alumni")
    post = board_posts.insert().values(author_id=me)
    for target in ("alumni", "anyone"):
        add_post(conn, author_id=me, **JOB | {"target": target})
    add_post(conn, author_id=me, **JOB | {"title": "가" * 40, "schedule": "나" * 40, "body": "다" * 1000})
    for bad in (
        {"cat": "notice", "target": None},
        {"target": "everyone"},
        {"title": ""},
        {"title": "가" * 41},
        {"schedule": "나" * 41},
        {"body": ""},
        {"body": "다" * 1001},
    ):
        rejected(conn, post.values(**JOB | bad))

    credit = grad_credits.insert().values(year=2026, name="가짜이름")
    for society in SOCIETIES[:5]:
        conn.execute(credit.values(society=society))
    rejected(conn, credit.values(society="무소속"))

    fb = feedback.insert().values(user_id=me, created_at=AT)
    conn.execute(fb.values(kind="feedback", body="다" * 1000, answer="라" * 500, answered_at=AT))
    conn.execute(fb.values(kind="inquiry", body="문의"))
    for bad in ({"kind": "report"}, {"body": ""}, {"body": "다" * 1001}, {"answer": "라" * 501}):
        rejected(conn, fb.values(**{"kind": "inquiry", "body": "문의"} | bad))


def test_reaction_once_per_person(conn):
    me = add_user(conn, role="alumni")
    pid = add_post(conn, **EVENT)
    reaction = board_reactions.insert().values(post_id=pid, user_id=me, created_at=AT)
    conn.execute(reaction)
    rejected(conn, reaction)


def test_request_has_one_topic(conn, board):
    me = add_user(conn, email="s59tabletest01@gmail.com")
    you = add_user(conn, email="s59tabletest02@gmail.com", role="alumni")
    post_id = add_post(conn, author_id=you, **JOB)
    request = chat_requests.insert().values(from_user=me, to_user=you, **REQUEST)
    conn.execute(request.values(board_post_id=post_id))
    rejected(conn, request.values(board_post_id=post_id, program_id=add_notice(conn)))


def test_deleting_user_drops_posts_reactions_feedback(conn):
    me = add_user(conn, email="s59tabletest01@gmail.com", role="alumni")
    you = add_user(conn, email="s59tabletest02@gmail.com")
    mine = add_post(conn, author_id=me, **JOB)
    event = add_post(conn, **EVENT)
    react = board_reactions.insert().values(created_at=AT)
    conn.execute(react.values(post_id=mine, user_id=you))  # 남이 내 글에 단 반응
    conn.execute(react.values(post_id=event, user_id=me))  # 내가 남의 글에 단 반응
    conn.execute(feedback.insert().values(user_id=me, kind="inquiry", body="문의", created_at=AT))

    conn.execute(users.delete().where(users.c.id == me))

    def left(col, value):
        return conn.scalar(select(func.count()).select_from(col.table).where(col == value))

    assert left(board_posts.c.id, mine) == 0
    assert left(board_reactions.c.post_id, mine) == 0
    assert left(board_reactions.c.user_id, me) == 0
    assert left(feedback.c.user_id, me) == 0
    assert left(board_posts.c.id, event) == 1


def test_deleting_post_keeps_request(conn):
    me = add_user(conn, email="s59tabletest01@gmail.com")
    you = add_user(conn, email="s59tabletest02@gmail.com", role="alumni")
    post_id = add_post(conn, author_id=you, **JOB)
    rid = conn.scalar(
        chat_requests.insert()
        .values(from_user=me, to_user=you, board_post_id=post_id, **REQUEST)
        .returning(chat_requests.c.id)
    )
    conn.execute(board_posts.delete().where(board_posts.c.id == post_id))
    # 요청 줄은 남고 글 번호만 빈다(.one()은 줄이 없으면 실패한다)
    assert conn.execute(select(chat_requests.c.board_post_id).where(chat_requests.c.id == rid)).one() == (None,)
