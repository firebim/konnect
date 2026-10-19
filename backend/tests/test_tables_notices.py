"""공지 테이블(server.md S4, collect 명세 8-1·8-2절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import datetime

import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from konnect.core.clock import KST
from konnect.core.tables.notices import boards, notice_facts, notice_files, notices
from konnect.crawler.files import COUNTS
from konnect.extract.facts import CATEGORIES

# collect 8-2절 표. 자료형은 PostgreSQL udt 이름(int8=bigint, int4=integer, bool=boolean), ?는 빈 값 가능.
COLUMNS = {
    "boards": "key text, name text, site text, engine text, template text, list_url text, enabled bool, files bool",
    "crawl_runs": "started_at timestamptz, finished_at timestamptz?, step text, status text, new_posts jsonb, "
    "requests int4, errors jsonb",
    "notices": "id int8, board_key text, post_no text, rep_id int8, series_key text?, title text?, posted_at date?, "
    "dept text, board_label text?, url text?, raw_path text, is_pinned bool, category text?, info_location text?, "
    "template_unknown bool, test_data bool, fetched_at timestamptz",
    "notice_files": "notice_id int8, ord int4, kind text, name text?, type text?, size int4?, status text, has_text bool",
    "notice_facts": "notice_id int8, apply_start text?, apply_end text?, facts jsonb, model text, prompt_version text, "
    "extracted_at timestamptz",
}

# 개발 DB에 적재한 공지가 있어도 깨지지 않게, 실제 게시판과 겹치지 않는 키로 넣고 그 게시판만 읽는다.
BOARD = "s4-test"

NOTICE = {
    "board_key": BOARD,
    "post_no": "1",
    "title": "제목",
    "dept": "부서",
    "url": "https://example.kookmin.ac.kr/1",
    "raw_path": f"raw/{BOARD}/1",
    "is_pinned": False,
    "info_location": "본문",
    "template_unknown": False,
    "test_data": False,
    "fetched_at": datetime(2026, 10, 22, 9, 0, tzinfo=KST),
}


@pytest.fixture
def board(conn):
    conn.execute(
        boards.insert().values(
            key=BOARD,
            name="게시판",
            site="example.kookmin.ac.kr",
            engine="syworks",
            template="t",
            list_url="https://example.kookmin.ac.kr/list",
            enabled=True,
            files=False,
        )
    )


def next_id(conn):
    return conn.scalar(select(func.nextval(func.pg_get_serial_sequence("notices", "id"))))


def add_notice(conn, **values):
    """자기 자신이 대표인 새 공지를 넣고 id를 돌려준다. 번호를 먼저 받아 id와 rep_id에 같이 넣는다."""
    nid = next_id(conn)
    conn.execute(notices.insert().values(id=nid, rep_id=nid, **(NOTICE | values)))
    return nid


def rejected(conn, stmt):
    with pytest.raises(IntegrityError), conn.begin_nested():
        conn.execute(stmt)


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


def test_keys(conn):
    insp = inspect(conn)
    assert {t: insp.get_pk_constraint(t)["constrained_columns"] for t in COLUMNS} == {
        "boards": ["key"],
        "crawl_runs": ["started_at"],
        "notices": ["id"],
        "notice_files": ["notice_id", "ord"],
        "notice_facts": ["notice_id"],
    }
    fks = {
        (t, *fk["constrained_columns"], fk["referred_table"], *fk["referred_columns"])
        for t in COLUMNS
        for fk in insp.get_foreign_keys(t)
    }
    assert fks == {
        ("notices", "board_key", "boards", "key"),
        ("notices", "rep_id", "notices", "id"),
        ("notice_files", "notice_id", "notices", "id"),
        ("notice_facts", "notice_id", "notices", "id"),
    }
    assert [u["column_names"] for u in insp.get_unique_constraints("notices")] == [["board_key", "post_no"]]


def test_new_notice_is_its_own_rep(conn, board):
    nid = add_notice(conn)
    assert conn.execute(select(notices.c.id, notices.c.rep_id).where(notices.c.board_key == BOARD)).one() == (nid, nid)
    # 대표는 빈 값이 없다.
    rejected(conn, notices.insert().values(**NOTICE | {"post_no": "2"}))


def test_same_key_overwrites_and_keeps_id(conn, board):
    def load(title):
        nid = next_id(conn)
        stmt = insert(notices).values(id=nid, rep_id=nid, **NOTICE | {"title": title})
        stmt = stmt.on_conflict_do_update(index_elements=["board_key", "post_no"], set_={"title": stmt.excluded.title})
        return conn.scalar(stmt.returning(notices.c.id))

    first = load("처음")
    assert load("고침") == first
    assert conn.execute(select(notices.c.id, notices.c.title).where(notices.c.board_key == BOARD)).all() == [
        (first, "고침")
    ]
    # 덮어쓰지 않고 그냥 넣으면 막힌다.
    rejected(conn, notices.insert().values(id=next_id(conn), rep_id=first, **NOTICE))


def test_category_and_info_location_limits(conn, board):
    nid = add_notice(conn)
    row = notices.update().where(notices.c.id == nid)
    for category in (*CATEGORIES, None):
        conn.execute(row.values(category=category))
    for location in ("본문", "이미지만", "첨부만", "링크만", "원문 확인 필요", None):
        conn.execute(row.values(info_location=location))
    for bad in ("모르는 카테고리", ""):
        rejected(conn, row.values(category=bad))
    rejected(conn, row.values(info_location="본문만"))


def test_file_status_limit(conn, board):
    nid = add_notice(conn)
    for i, status in enumerate(COUNTS):
        conn.execute(notice_files.insert().values(notice_id=nid, ord=i, kind="file", status=status, has_text=False))
    rejected(conn, notice_files.insert().values(notice_id=nid, ord=99, kind="file", status="받는 중", has_text=False))


def test_apply_dates_are_date_or_minute_text(conn, board):
    nid = add_notice(conn)
    conn.execute(
        notice_facts.insert().values(
            notice_id=nid,
            facts={},
            model="m",
            prompt_version="facts-v1",
            extracted_at=datetime(2026, 10, 22, 9, 0, tzinfo=KST),
        )
    )
    row = notice_facts.update().where(notice_facts.c.notice_id == nid)
    for value in ("2026-10-30", "2026-10-30T18:00", None):
        conn.execute(row.values(apply_start=value, apply_end=value))
    for bad in ("2026-10-30 18:00", "2026-10-30T18:00:00", "10/30", ""):
        rejected(conn, row.values(apply_start=bad))
        rejected(conn, row.values(apply_end=bad))
