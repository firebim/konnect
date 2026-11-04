"""v2 둘째 마이그레이션 테이블(server.md S70, v2-1106 명세 11-1절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
chat_messages.kind와 reports.reason·detail의 칸 모양은 test_tables_community의 COLUMNS가 본다."""

import pytest
from sqlalchemy import func, inspect, select, text

from konnect.core.tables.community import chat_images, chat_messages, chat_requests, reports
from test_tables_account import AT, add_user, rejected
from test_tables_community import REQUEST

REASONS = ["abuse", "harass", "spam", "privacy", "fraud", "other"]
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16


def add_room(conn):
    me = add_user(conn, email="s70tabletest01@gmail.com")
    you = add_user(conn, email="s70tabletest02@gmail.com", role="alumni")
    rid = conn.scalar(
        chat_requests.insert().values(from_user=me, to_user=you, **REQUEST).returning(chat_requests.c.id)
    )
    return me, rid


def add_message(conn, rid, **values):
    row = {"request_id": rid, "side": "from", "text": "질문", "created_at": AT} | values
    return conn.scalar(chat_messages.insert().values(**row).returning(chat_messages.c.id))


def test_chat_images_columns_and_key(conn):
    rows = conn.execute(
        text(
            "SELECT column_name, udt_name, is_nullable, column_default FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = 'chat_images' ORDER BY ordinal_position"
        )
    )
    got = [f"{c} {udt}{'?' if n == 'YES' else ''}{' =' if d else ''}" for c, udt, n, d in rows]
    assert ", ".join(got) == "message_id int8, data bytea, created_at timestamptz"
    insp = inspect(conn)
    assert insp.get_pk_constraint("chat_images")["constrained_columns"] == ["message_id"]
    fks = [
        (*fk["constrained_columns"], fk["referred_table"], *fk["referred_columns"], fk["options"].get("ondelete"))
        for fk in insp.get_foreign_keys("chat_images")
    ]
    assert fks == [("message_id", "chat_messages", "id", "CASCADE")]


def test_message_kind(conn):
    _, rid = add_room(conn)
    old = add_message(conn, rid)  # 운영 중인 코드처럼 kind 없이 넣는다
    assert conn.scalar(select(chat_messages.c.kind).where(chat_messages.c.id == old)) == "text"
    for kind in ("text", "image", "link"):
        add_message(conn, rid, kind=kind)
    rejected(conn, chat_messages.insert().values(request_id=rid, side="to", text="", kind="video", created_at=AT))


def test_one_image_per_message(conn):
    _, rid = add_room(conn)
    mid = add_message(conn, rid, kind="image", text="")
    image = chat_images.insert().values(message_id=mid, data=JPEG, created_at=AT)
    conn.execute(image)
    rejected(conn, image)


@pytest.mark.parametrize("reason", REASONS)
def test_report_takes_six_reasons(conn, reason):
    me, rid = add_room(conn)
    conn.execute(reports.insert().values(kind="chat", request_id=rid, reporter_id=me, created_at=AT, reason=reason))


def test_report_reason_and_detail_limits(conn):
    me, rid = add_room(conn)
    report = {"kind": "chat", "request_id": rid, "reporter_id": me, "created_at": AT}
    old = conn.scalar(reports.insert().values(**report).returning(reports.c.id))  # 사유 없이 온 옛 신고
    assert conn.execute(select(reports.c.reason, reports.c.detail).where(reports.c.id == old)).one() == (None, None)
    conn.execute(reports.insert().values(**report, reason="other", detail="가" * 300))
    rejected(conn, reports.insert().values(**report, reason="etc"))
    rejected(conn, reports.insert().values(**report, reason="other", detail="가" * 301))


def test_deleting_room_or_message_drops_images(conn):
    _, rid = add_room(conn)
    mids = [add_message(conn, rid, kind="image", text="") for _ in range(2)]
    conn.execute(chat_images.insert(), [{"message_id": m, "data": JPEG, "created_at": AT} for m in mids])

    def images():
        return conn.scalar(select(func.count()).select_from(chat_images).where(chat_images.c.message_id.in_(mids)))

    conn.execute(chat_messages.delete().where(chat_messages.c.id == mids[0]))  # 운영팀이 글 하나를 지움
    assert images() == 1
    conn.execute(chat_requests.delete().where(chat_requests.c.id == rid))  # 대화방을 지움
    assert images() == 0
    assert conn.scalar(select(func.count()).select_from(chat_messages).where(chat_messages.c.request_id == rid)) == 0
