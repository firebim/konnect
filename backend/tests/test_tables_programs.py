"""programs 테이블(server.md S22, programs 명세 7절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from sqlalchemy import inspect, text

# programs 7절 표. 자료형은 PostgreSQL udt 이름(int8=bigint, int4=integer, bool=boolean). 빈 값 가능한 칸이 없다.
# 조회 수·담은 인원 숫자 칸이 없다(그때그때 센다).
COLUMNS = {
    "program_views": "user_id int8, program_id int8, viewed_at timestamptz",
    "saved_programs": "user_id int8, program_id int8, notify bool, saved_at timestamptz",
    "task_checks": "user_id int8, program_id int8, task_no int4, task_text text, done_at timestamptz",
}


def test_columns_match_spec(conn):
    # 시각은 clock.now()로 넣으므로 DB 기본값도 없다(S1).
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


def test_keys(conn):
    insp = inspect(conn)
    assert {t: insp.get_pk_constraint(t)["constrained_columns"] for t in COLUMNS} == {
        "program_views": ["user_id", "program_id"],
        "saved_programs": ["user_id", "program_id"],
        "task_checks": ["user_id", "program_id", "task_no"],
    }
    # 연쇄 삭제가 없다. delete_user가 forget_user로 먼저 지운다(account 4-8절).
    fks = {
        (t, *fk["constrained_columns"], fk["referred_table"], *fk["referred_columns"], fk["options"].get("ondelete"))
        for t in COLUMNS
        for fk in insp.get_foreign_keys(t)
    }
    assert fks == {(t, "user_id", "users", "id", None) for t in COLUMNS} | {
        (t, "program_id", "notices", "id", None) for t in COLUMNS
    }
