"""notify 테이블(server.md S40, notify 명세 7절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import timedelta

from sqlalchemy import func, inspect, select, text

from konnect.core.tables.community import chat_messages, chat_requests
from konnect.core.tables.notify import alerts, chat_viewing, push_subs
from test_tables_account import AT, add_user, rejected

# notify 7절 표. 자료형은 PostgreSQL udt 이름(int8=bigint, bool=boolean), ?는 빈 값 가능, =는 DB 기본값.
# 만든 때·누른 때 칸이 없다(7절, account PLAN-445). read·pushed의 처음 거짓도 앱이 넣는다.
COLUMNS = {
    "alerts": "user_id int8, key text, msg_id int8?, at timestamptz, read bool, pushed bool",
    "push_subs": "id int8, user_id int8, endpoint text, p256dh text, auth text",
    "chat_viewing": "user_id int8, request_id int8, until timestamptz",
}

ENDPOINT = "https://fcm.googleapis.com/fcm/send/fake-endpoint-0001"


def test_columns_match_spec(conn):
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
        "alerts": ["user_id", "key"],
        "push_subs": ["id"],
        "chat_viewing": ["user_id", "request_id"],
    }
    # 계정·글·대화가 지워지면 함께 지운다. 모두 가리키는 테이블의 id다.
    fks = {
        (t, *fk["constrained_columns"], fk["referred_table"], *fk["referred_columns"], fk["options"].get("ondelete"))
        for t in COLUMNS
        for fk in insp.get_foreign_keys(t)
    }
    assert fks == {
        ("alerts", "user_id", "users", "id", "CASCADE"),
        ("alerts", "msg_id", "chat_messages", "id", "CASCADE"),
        ("push_subs", "user_id", "users", "id", "CASCADE"),
        ("chat_viewing", "user_id", "users", "id", "CASCADE"),
        ("chat_viewing", "request_id", "chat_requests", "id", "CASCADE"),
    }
    assert [u["column_names"] for u in insp.get_unique_constraints("push_subs")] == [["endpoint"]]
    # 유일 제약이 만든 색인은 빼고 센다.
    assert {
        (t, *i["column_names"]) for t in COLUMNS for i in insp.get_indexes(t) if "duplicates_constraint" not in i
    } == {("push_subs", "user_id"), ("chat_viewing", "until")}


def test_deleting_message_or_chat_drops_rows(conn):
    me = add_user(conn, email="s40tabletest01@gmail.com")
    you = add_user(conn, email="s40tabletest02@gmail.com", role="alumni")
    rid = conn.scalar(
        chat_requests.insert()
        .values(from_user=me, to_user=you, anon=False, status="accepted", silent=False, created_at=AT)
        .returning(chat_requests.c.id)
    )
    mid = conn.scalar(
        chat_messages.insert()
        .values(request_id=rid, side="to", text="답변", created_at=AT)
        .returning(chat_messages.c.id)
    )
    conn.execute(alerts.insert().values(user_id=me, key=f"msg:{mid}", msg_id=mid, at=AT, read=False, pushed=False))
    conn.execute(chat_viewing.insert().values(user_id=you, request_id=rid, until=AT + timedelta(seconds=8)))

    def left(col, value):
        return conn.scalar(select(func.count()).select_from(col.table).where(col == value))

    conn.execute(chat_messages.delete().where(chat_messages.c.id == mid))
    assert left(alerts.c.key, f"msg:{mid}") == 0
    conn.execute(chat_requests.delete().where(chat_requests.c.id == rid))
    assert left(chat_viewing.c.request_id, rid) == 0


def test_endpoint_is_unique(conn):
    me = add_user(conn, email="s40tabletest01@gmail.com")
    you = add_user(conn, email="s40tabletest02@gmail.com", role="alumni")
    sub = push_subs.insert().values(endpoint=ENDPOINT, p256dh="BFakeP256dhKey0000", auth="FakeAuth0000")
    conn.execute(sub.values(user_id=me))
    rejected(conn, sub.values(user_id=you))
