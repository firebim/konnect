"""account 테이블(server.md S5, account 명세 7절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import datetime

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from konnect.core.clock import KST
from konnect.core.tables.account import (
    alumni_provision_batches,
    alumni_provisions,
    consents,
    destruction_requests,
    login_codes,
    objection_holds,
    ops_queue,
    sessions,
    termination_records,
    users,
)

# account 7절 표. 자료형은 PostgreSQL udt 이름(int8=bigint, int4=integer, bool=boolean, _text=text[]), ?는 빈 값 가능.
# 마지막 로그인 시각·IP 칸이 없고(4-4절), sessions는 세 칸뿐이며, login_codes에는 이메일 칸이 없다(4-1절).
COLUMNS = {
    "users": "id int8, email text, role text, name text?, department text?, created_at timestamptz, "
    "terms_version text, terms_agreed_at timestamptz, onboarded_at timestamptz?, notify_deadline bool, is_intl bool, "
    "academic_status text?, grad_plan_year int4?, grad_plan_term int4?, semesters_done int4?, adm_year int4?, "
    "gpa numeric?, credits int4?, langs jsonb, topik int4?, income int4?, scholarships _text, interests _text, "
    "purposes _text, alum_grad_year int4?, alum_grad_term int4?, career jsonb?, photo_path text?, "
    "alumni_share_reask bool, google_sub text?, society text?, intro text?, wish text?",
    "consents": "id int8, user_id int8, kind text, agreed bool, department text?, at timestamptz",
    "sessions": "token_hash text, user_id int8, max_expires_at timestamptz",
    "login_codes": "email_key text, code_hash text?, code_expires_at timestamptz, sent_at timestamptz, "
    "wrong_count int4, last_wrong_at timestamptz?, locked_until timestamptz?",
    "termination_records": "email_hash text, reason text, notified_at timestamptz, terminated_at timestamptz, "
    "expires_at date",
    "mail_cleanup": "since timestamptz, last_try_at timestamptz, alerted bool",
    "ops_queue": "id int8, action text, email text?, args jsonb, created_at timestamptz, error text?",
    "account_warnings": "id int8, user_id int8, reason text, warned_at timestamptz",
    "termination_notices": "user_id int8, reason text, notified_at timestamptz, objection_at timestamptz?",
    "objection_holds": "id int8, email text, reason text, notified_at timestamptz, objection_at timestamptz, "
    "withdrawn_at timestamptz",
    # 이름·학번은 준 때의 값이고 빈 값이 없다(S35는 온보딩을 마친 졸업생만 준다). 파기 요청의 사람 번호는 탈퇴하면 비운다(7절)
    "alumni_provisions": "id int8, user_id int8, department text, sent_to text, provided_at timestamptz, batch_id int8, "
    "name text, student_no text",
    "alumni_provision_batches": "id int8, department text, sent_to text, provided_at timestamptz, count int4, fields _text",
    "destruction_requests": "id int8, user_id int8?, department text, name text, student_no text, added_at timestamptz",
    "alumni_files": "token_hash text, path text, department text, created_at timestamptz",
}

AT = datetime(2026, 10, 26, 9, 0, tzinfo=KST)

USER = {
    "email": "s5tabletest01@gmail.com",
    "role": "student",
    "created_at": AT,
    "terms_version": "2026-10-26",
    "terms_agreed_at": AT,
    "notify_deadline": True,
    "is_intl": False,
    "langs": {},
    "scholarships": [],
    "interests": [],
    "purposes": [],
    "alumni_share_reask": False,
}


def add_user(conn, **values):
    return conn.scalar(users.insert().values(**USER | values).returning(users.c.id))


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
        "users": ["id"],
        "consents": ["id"],
        "sessions": ["token_hash"],
        "login_codes": ["email_key"],
        "termination_records": ["email_hash", "terminated_at"],
        "mail_cleanup": ["since"],
        "ops_queue": ["id"],
        "account_warnings": ["id"],
        "termination_notices": ["user_id"],
        "objection_holds": ["id"],
        "alumni_provisions": ["id"],
        "alumni_provision_batches": ["id"],
        "destruction_requests": ["id"],
        "alumni_files": ["token_hash"],
    }
    fks = {
        (t, *fk["constrained_columns"], fk["referred_table"], *fk["referred_columns"])
        for t in COLUMNS
        for fk in insp.get_foreign_keys(t)
    }
    assert fks == {
        ("consents", "user_id", "users", "id"),
        ("sessions", "user_id", "users", "id"),
        ("account_warnings", "user_id", "users", "id"),
        ("termination_notices", "user_id", "users", "id"),
        ("alumni_provisions", "user_id", "users", "id"),
        ("alumni_provisions", "batch_id", "alumni_provision_batches", "id"),
        ("destruction_requests", "user_id", "users", "id"),
    }
    assert sorted(u["column_names"] for u in insp.get_unique_constraints("users")) == [["email"], ["google_sub"]]


def test_sent_to_is_kookmin(conn):
    # 받는 주소는 학교 도메인만 받는다. 학과 공식 주소인지(DEC-245)는 S35가 본다. 학과 고치기(S32)가 이 주소로 이름·학번을 보낸다
    batch = {"department": "경영정보학부", "provided_at": AT, "count": 1, "fields": ["이름"]}
    rejected(conn, alumni_provision_batches.insert().values(sent_to="mis@kookmin.ac.kr.evil.com", **batch))
    b = alumni_provision_batches
    batch_id = conn.scalar(b.insert().values(sent_to="mis@kookmin.ac.kr", **batch).returning(b.c.id))
    uid = add_user(conn, role="alumni")
    row = {"user_id": uid, "department": "경영정보학부", "provided_at": AT, "batch_id": batch_id, "name": "김선배", "student_no": "15"}
    rejected(conn, alumni_provisions.insert().values(sent_to="mis@gmail.com", **row))
    conn.execute(alumni_provisions.insert().values(sent_to="mis@kookmin.ac.kr", **row))


def test_one_pending_request_per_person_and_department(conn):
    # 같은 사람·같은 학과의 처리 전 줄은 하나다(5-3절). 탈퇴해 사람 번호를 비운 줄은 겹쳐도 된다
    uid = add_user(conn, role="alumni")
    row = {"department": "경영정보학부", "name": "김선배", "student_no": "15", "added_at": AT}
    conn.execute(destruction_requests.insert().values(user_id=uid, **row))
    rejected(conn, destruction_requests.insert().values(user_id=uid, **row))
    conn.execute(destruction_requests.insert().values(user_id=None, **row))
    conn.execute(destruction_requests.insert().values(user_id=None, **row))


def test_consents_index(conn):
    # 지금 동의는 kind마다 마지막 줄이다. 줄을 부풀려도 그 사람·kind의 마지막 줄만 읽게 한다(S16 재리뷰)
    assert [i["column_names"] for i in inspect(conn).get_indexes("consents")] == [["user_id", "kind", "id"]]


def test_times_come_from_clock_not_db(conn):
    # 서비스가 넣는 시각은 clock.now()로 넣는다(가짜 시계, S1). ops_queue·경고·해지 알림은 사람이 SQL 편집기로 넣어 기본값을 둔다(5-1절).
    rows = conn.execute(
        text(
            "SELECT table_name, column_name FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = ANY(:names) AND column_default IS NOT NULL"
        ),
        {"names": list(COLUMNS)},
    )
    assert set(rows) == {
        ("ops_queue", "created_at"),
        ("ops_queue", "args"),
        ("account_warnings", "warned_at"),
        ("termination_notices", "notified_at"),
    }


def test_email_is_normalized_and_unique(conn):
    add_user(conn)
    rejected(conn, users.insert().values(**USER))
    # 정리하지 않은 주소(점, 대문자, '+', googlemail.com)는 넣지 못한다(4-1절). Gmail 밖의 도메인은 정리한 소문자 주소만 넣는다.
    for bad in (
        "s5table.test02@gmail.com",
        "S5tabletest02@gmail.com",
        "s5tabletest02+x@gmail.com",
        "s5tabletest02@googlemail.com",
        "s5tabletest02@gmail.com ",
        "@gmail.com",
    ):
        rejected(conn, users.insert().values(**USER | {"email": bad}))


def test_objection_hold_email_is_normalized(conn):
    # 이의 결과(S32)는 정리한 주소로 찾는다. users.email과 같은 모양만 받는다(S6 보안 리뷰).
    hold = {"email": "s31holdtest01@gmail.com", "reason": "사유", "notified_at": AT, "objection_at": AT, "withdrawn_at": AT}
    conn.execute(objection_holds.insert().values(**hold))
    for bad in ("s31hold.test01@gmail.com", "S31holdtest01@gmail.com", "s31holdtest01+x@gmail.com"):
        rejected(conn, objection_holds.insert().values(**hold | {"email": bad}))


def test_role_kind_action_limits(conn):
    uid = add_user(conn)
    add_user(conn, email="s5tabletest02@gmail.com", role="alumni")
    rejected(conn, users.insert().values(**USER | {"email": "s5tabletest03@gmail.com", "role": "staff"}))
    for kind in ("opt_info", "opt_career", "alumni_share"):
        conn.execute(consents.insert().values(user_id=uid, kind=kind, agreed=True, at=AT))
    rejected(conn, consents.insert().values(user_id=uid, kind="marketing", agreed=True, at=AT))
    # 사람이 SQL 편집기에서 넣는 모양 그대로. 받는 시각과 빈 인자가 채워진다. 개발 DB에 원래 있던 줄은 보지 않는다.
    ids = [
        conn.scalar(text("INSERT INTO ops_queue (action) VALUES (:a) RETURNING id"), {"a": action})
        for action in ("purge-test-accounts", "terminate", "objection-result", "fix-department")
    ]
    rows = conn.execute(select(ops_queue.c.args, ops_queue.c.created_at.is_not(None)).where(ops_queue.c.id.in_(ids)))
    assert rows.all() == [({}, True)] * 4
    rejected(conn, text("INSERT INTO ops_queue (action) VALUES ('purge_test_accounts')"))


def test_keys_and_hashes_are_hex(conn):
    # 원래 주소나 인증번호가 잘못 들어가지 않게 HMAC 16진 64자만 받는다(4-1·4-2절, 처리방침 제4조).
    # token_hash는 원래 토큰과 모양이 같을 수 있어 막지 않는다.
    key = "ab" * 32
    code = {"email_key": key, "code_hash": key, "code_expires_at": AT, "sent_at": AT, "wrong_count": 0}
    record = {"email_hash": key, "reason": "사유", "notified_at": AT, "terminated_at": AT, "expires_at": AT.date()}
    conn.execute(login_codes.insert().values(**code))
    conn.execute(termination_records.insert().values(**record))
    this_code = login_codes.update().where(login_codes.c.email_key == key)
    conn.execute(this_code.values(code_hash=None))
    for bad in ("s5tabletest01@gmail.com", "123456", "AB" * 32, key + "0"):
        rejected(conn, login_codes.insert().values(**code | {"email_key": bad}))
        rejected(conn, this_code.values(code_hash=bad))
        rejected(conn, termination_records.insert().values(**record | {"email_hash": bad}))


def test_json_none_is_sql_null(conn):
    # None은 JSON 'null'이 아니라 빈 값이다. 그래야 NOT NULL이 막고 career IS NULL이 빈 경력을 찾는다.
    uid = add_user(conn, career=None)
    assert conn.scalar(select(users.c.id).where(users.c.id == uid, users.c.career.is_(None))) == uid
    rejected(conn, users.insert().values(**USER | {"email": "s5tabletest02@gmail.com", "langs": None}))
    rejected(conn, ops_queue.insert().values(action="terminate", args=None))


def test_user_row_goes_last(conn):
    # 연쇄 삭제가 없다. delete_user(4-8절 4단계)가 동의·세션을 지우지 않고 users 줄을 지우면 막힌다.
    uid = add_user(conn)
    conn.execute(sessions.insert().values(token_hash="ab" * 32, user_id=uid, max_expires_at=AT))
    conn.execute(consents.insert().values(user_id=uid, kind="opt_info", agreed=True, at=AT))
    rejected(conn, users.delete().where(users.c.id == uid))
    conn.execute(sessions.delete().where(sessions.c.user_id == uid))
    conn.execute(consents.delete().where(consents.c.user_id == uid))
    conn.execute(users.delete().where(users.c.id == uid))
