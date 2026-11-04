"""community 테이블(server.md S39, community 명세 7절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import pytest
from sqlalchemy import func, inspect, select, text

from konnect.core.tables.community import (
    chat_messages,
    chat_requests,
    report_holds,
    reports,
    review_helpful,
    review_proofs,
    reviews,
)
from test_tables_account import AT, add_user, rejected
from test_tables_notices import add_notice, board  # noqa: F401  board는 시험 도구다

# community 7절 표. 자료형은 PostgreSQL udt 이름(int8=bigint, int4=integer, bool=boolean), ?는 빈 값 가능, =는 DB 기본값.
# career_checks는 경력 확인(11/6 뒤)을 만들 때 더한다. 점수·리뷰 수·평균·응답 정보 숫자 칸이 없다(읽을 때 센다).
COLUMNS = {
    "activity_picks": "user_id int8, program_id int8, added_at timestamptz",
    "reviews": "id int8, user_id int8?, program_id int8, term text, score int4, recommend bool, body text, tip text, "
    "verified bool, view_count int4, created_at timestamptz, updated_at timestamptz, completed_at timestamptz?, "
    "hidden_at timestamptz?, hidden_reason text?, hold_id int8?, deleted_at timestamptz?",
    "review_helpful": "review_id int8, user_id int8, created_at timestamptz",
    "review_proofs": "review_id int8, path text, uploaded_at timestamptz",
    "chat_requests": "id int8, from_user int8?, to_user int8?, program_id int8?, anon bool, status text, silent bool, "
    "created_at timestamptz, decided_at timestamptz?, thanked_at timestamptz?, from_state text?, to_state text?, "
    "from_read_id int8?, to_read_id int8?, board_post_id int8?",
    "chat_messages": "id int8, request_id int8, side text, text text, created_at timestamptz, hidden_at timestamptz?, "
    "kind text =",
    "chat_blocks": "id int8, user_id int8, blocked_id int8, anon_only bool, created_at timestamptz",
    "reports": "id int8, kind text, review_id int8?, request_id int8?, reporter_id int8, created_at timestamptz, "
    "done_at timestamptz?, reason text?, detail text?",
    "report_holds": "id int8, data jsonb, writer_email text, expires_at date",
    "referrals": "user_id int8, referrer_id int8, created_at timestamptz",
    "referrer_searches": "user_id int8, day date, count int4",
    "rank_seasons": "season text, closed_at timestamptz",
    "rank_history": "season text, user_id int8, role text, rank int4, total int4, score int4",
}

REVIEW = {
    "term": "2025 겨울방학 참가",
    "score": 5,
    "recommend": True,
    "body": "실제 활동 내용",
    "tip": "",
    "verified": False,
    "view_count": 0,
    "created_at": AT,
    "updated_at": AT,
}
REQUEST = {"anon": False, "status": "pending", "silent": False, "created_at": AT}


@pytest.fixture
def people(conn, board):
    """재학생, 졸업생, 공지 하나."""
    me = add_user(conn, email="s39tabletest01@gmail.com")
    you = add_user(conn, email="s39tabletest02@gmail.com", role="alumni")
    return me, you, add_notice(conn)


def test_columns_match_spec(conn):
    # 시각은 clock.now()로, 참거짓과 수는 앱이 넣으므로 DB 기본값이 없다(S1).
    # chat_messages.kind만 기본값 'text'다. 칸을 모르는 운영 중인 코드가 글을 넣어도 되게 한다(v2-1106 11-1절).
    rows = conn.execute(
        text(
            "SELECT table_name, column_name, udt_name, is_nullable, column_default FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = ANY(:names) ORDER BY table_name, ordinal_position"
        ),
        {"names": list(COLUMNS)},
    )
    got = {}
    for table, column, udt, nullable, default in rows:
        got.setdefault(table, []).append(f"{column} {udt}{'?' if nullable == 'YES' else ''}{' =' if default else ''}")
    assert {t: ", ".join(cs) for t, cs in got.items()} == COLUMNS


def test_keys_and_indexes(conn):
    insp = inspect(conn)
    assert {t: insp.get_pk_constraint(t)["constrained_columns"] for t in COLUMNS} == {
        "activity_picks": ["user_id", "program_id"],
        "reviews": ["id"],
        "review_helpful": ["review_id", "user_id"],
        "review_proofs": ["review_id"],
        "chat_requests": ["id"],
        "chat_messages": ["id"],
        "chat_blocks": ["id"],
        "reports": ["id"],
        "report_holds": ["id"],
        "referrals": ["user_id"],
        "referrer_searches": ["user_id", "day"],
        "rank_seasons": ["season"],
        "rank_history": ["season", "user_id"],
    }
    # 계정 쪽 연쇄 삭제가 없다. forget_user(4-10절)가 users 줄보다 먼저 지운다.
    # 리뷰·대화에 딸린 줄은 5절 운영 문장(DELETE)이 막히지 않게 함께 지우고, 신고 줄은 번호 칸만 비운다.
    # hold_id(objection_holds.id)와 *_read_id(chat_messages.id)는 번호만 두고 가리키지 않는다.
    fks = {
        (t, *fk["constrained_columns"], fk["referred_table"], *fk["referred_columns"], fk["options"].get("ondelete"))
        for t in COLUMNS
        for fk in insp.get_foreign_keys(t)
    }
    to_id = {
        ("activity_picks", "user_id", "users", None),
        ("activity_picks", "program_id", "notices", None),
        ("reviews", "user_id", "users", None),
        ("reviews", "program_id", "notices", None),
        ("review_helpful", "review_id", "reviews", "CASCADE"),
        ("review_helpful", "user_id", "users", None),
        ("review_proofs", "review_id", "reviews", "CASCADE"),
        ("chat_requests", "from_user", "users", None),
        ("chat_requests", "to_user", "users", None),
        ("chat_requests", "program_id", "notices", None),
        ("chat_requests", "board_post_id", "board_posts", "SET NULL"),  # 글을 지우면 기타 질문처럼(v2-1106 2절)
        ("chat_messages", "request_id", "chat_requests", "CASCADE"),
        ("chat_blocks", "user_id", "users", None),
        ("chat_blocks", "blocked_id", "users", None),
        ("reports", "review_id", "reviews", "SET NULL"),
        ("reports", "request_id", "chat_requests", "SET NULL"),
        ("reports", "reporter_id", "users", None),
        ("referrals", "user_id", "users", None),
        ("referrals", "referrer_id", "users", None),
        ("referrer_searches", "user_id", "users", None),
        ("rank_history", "user_id", "users", None),
    }
    # 모두 가리키는 테이블의 id다.
    assert fks == {(t, col, ref, "id", on) for t, col, ref, on in to_id}
    # 자주 읽는 쪽만. 더 필요한지는 10/24 QA에서 잰다.
    assert {(t, *i["column_names"]) for t in COLUMNS for i in insp.get_indexes(t)} == {
        ("reviews", "program_id"),
        ("reviews", "user_id"),
        ("chat_requests", "from_user"),
        ("chat_requests", "to_user"),
        ("chat_messages", "request_id"),
    }


def test_value_limits(conn, people):
    me, you, pid = people
    review = reviews.insert().values(user_id=me, program_id=pid, **REVIEW)
    for score in (1, 5):
        conn.execute(review.values(score=score))
    for score in (0, 6):
        rejected(conn, review.values(score=score))

    request = chat_requests.insert().values(from_user=me, to_user=you, **REQUEST)
    for status in ("accepted", "declined"):
        conn.execute(request.values(status=status))
    rejected(conn, request.values(status="blocked"))
    for state in ("left", "blocked", "withdrawn"):
        conn.execute(request.values(from_state=state, to_state=state))
    rejected(conn, request.values(from_state="deleted"))
    rejected(conn, request.values(to_state="deleted"))

    rid = conn.scalar(request.returning(chat_requests.c.id))
    message = chat_messages.insert().values(request_id=rid, text="질문", created_at=AT)
    for side in ("from", "to"):
        conn.execute(message.values(side=side))
    rejected(conn, message.values(side="me"))

    report = reports.insert().values(reporter_id=you, created_at=AT)
    for kind in ("review", "chat"):
        conn.execute(report.values(kind=kind))
    rejected(conn, report.values(kind="person"))

    # 보관하는 이메일은 users.email에서 옮긴 정리한 주소다(objection_holds와 같다).
    hold = report_holds.insert().values(data={"messages": []}, expires_at=AT.date())
    conn.execute(hold.values(writer_email="s39tabletest01@gmail.com"))
    rejected(conn, hold.values(writer_email="S39table.test01@gmail.com"))
    rejected(conn, report_holds.insert().values(data=None, writer_email="s39tabletest01@gmail.com", expires_at=AT))


def test_deleting_review_or_chat_keeps_reports(conn, people):
    me, you, pid = people
    vid = conn.scalar(reviews.insert().values(user_id=you, program_id=pid, **REVIEW).returning(reviews.c.id))
    conn.execute(review_helpful.insert().values(review_id=vid, user_id=me, created_at=AT))
    conn.execute(review_proofs.insert().values(review_id=vid, path="proofs/1.jpg", uploaded_at=AT))
    rid = conn.scalar(chat_requests.insert().values(from_user=me, to_user=you, **REQUEST).returning(chat_requests.c.id))
    conn.execute(chat_messages.insert().values(request_id=rid, side="from", text="질문", created_at=AT))
    report = reports.insert().values(reporter_id=me, created_at=AT).returning(reports.c.id)
    report_ids = [
        conn.scalar(report.values(kind="review", review_id=vid)),
        conn.scalar(report.values(kind="chat", request_id=rid)),
    ]

    # 5절 운영 문장처럼 리뷰와 대화를 지운다.
    conn.execute(reviews.delete().where(reviews.c.id == vid))
    conn.execute(chat_requests.delete().where(chat_requests.c.id == rid))

    def left(col, value):
        return conn.scalar(select(func.count()).select_from(col.table).where(col == value))

    assert left(chat_messages.c.request_id, rid) == 0
    assert left(review_helpful.c.review_id, vid) == 0
    assert left(review_proofs.c.review_id, vid) == 0
    rows = conn.execute(select(reports.c.review_id, reports.c.request_id).where(reports.c.id.in_(report_ids)))
    assert rows.all() == [(None, None)] * 2
