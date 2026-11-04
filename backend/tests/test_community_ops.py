"""참여 인증 운영 명령(server.md S54, community 명세 5절)과 Board 운영 명령(S66, v2-1106 명세 5절).
개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
운영 파일의 값 검사는 account 운영 명령과 같은 함수(check_env)이고 그 시험은 test_account_ops.py에 있다.
"""

import os
import time
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_community_groups import review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account import ops as account_ops
from konnect.community import ops
from konnect.core.tables.community import board_posts, grad_credits, review_proofs, reviews

OLD = time.time() - 2 * 3600  # 줄 없는 파일은 올린 지 1시간이 지나야 지운다
TOKEN = "a" * 22  # secrets.token_urlsafe(16)의 길이


def old_file(path):
    path.write_bytes(b"\xff\xd8\xff")
    os.utime(path, (OLD, OLD))
    return path


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOF_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def cli(conn, monkeypatch, folder):
    """운영 명령을 이 시험의 거래에서 돌린다(test_account_ops.py와 같다)."""
    monkeypatch.setenv("OPS_DATABASE_URL", os.environ["DATABASE_URL"])
    monkeypatch.setattr(account_ops, "ops_session", lambda: Session(bind=conn, join_transaction_mode="create_savepoint"))
    return ops.main


@pytest.fixture
def proof(conn, make, folder):
    """사진이 올라온 리뷰 번호와 파일."""
    uid = add_user(conn, email="s54opstest01@gmail.com")
    review(conn, uid, make())
    rid = conn.scalar(select(reviews.c.id).where(reviews.c.user_id == uid))
    path = old_file(folder / f"proof-{rid}.{TOKEN}.jpg")
    conn.execute(review_proofs.insert().values(review_id=rid, path=path.name, uploaded_at=AT))
    return rid, path


def verified(conn, rid):
    return conn.scalar(select(reviews.c.verified).where(reviews.c.id == rid))


def test_proofs_lists_and_removes_orphans(conn, cli, proof, folder, capsys):
    rid, path = proof
    old_file(folder / f"proof-9.{TOKEN}.png")  # 운영 문장으로 지운 리뷰의 파일
    (folder / f"proof-8.{TOKEN}.jpg").write_bytes(b"x")  # 올리는 중인 파일
    # 이름 모양이 다른 파일은 두면 안 되는 파일이다(PROOF_DIR를 PHOTO_DIR 같은 폴더로 잘못 적음)
    others = [old_file(folder / name) for name in (f"9.{TOKEN}.jpg", ".env", f"proof-9.{TOKEN}.gif", "proof-9.short.jpg")]
    cli(["proofs"])
    out = capsys.readouterr().out
    assert f"리뷰 {rid}" in out and str(path) in out and "파일 없음" not in out
    assert "줄 없는 파일 1개를 지웠다" in out
    assert "1시간 안이라 둔 파일 1개" in out  # 운영자가 1시간 뒤 다시 돌려야 한다는 것을 안다
    assert sorted(p.name for p in folder.iterdir()) == sorted([path.name, f"proof-8.{TOKEN}.jpg", *(p.name for p in others)])


def test_proofs_marks_missing_file(conn, cli, proof, capsys):
    # 운영 파일의 PROOF_DIR가 서비스와 다르면 줄의 파일이 없다
    proof[1].unlink()
    cli(["proofs"])
    assert "파일 없음" in capsys.readouterr().out


@pytest.mark.parametrize(("command", "badge"), [("verify", True), ("reject-proof", False)])
def test_verify_or_reject_removes_photo(conn, cli, proof, command, badge):
    rid, path = proof
    cli([command, "--review", str(rid)])
    assert verified(conn, rid) is badge
    assert not path.exists()
    assert conn.scalar(select(review_proofs.c.review_id)) is None


@pytest.mark.parametrize("command", ["verify", "reject-proof"])
def test_without_proof_is_refused(conn, cli, proof, command):
    rid, path = proof
    conn.execute(review_proofs.delete())
    with pytest.raises(SystemExit, match="no_proof"):  # 번호를 잘못 적어 다른 리뷰에 배지를 붙이지 않는다
        cli([command, "--review", str(rid)])
    assert verified(conn, rid) is False


@pytest.mark.parametrize("command", ["verify", "reject-proof"])
def test_missing_file_changes_nothing(conn, cli, proof, command):
    # 보지 않은 사진에 배지를 붙이지 않고, 서비스 폴더의 진짜 사진을 줄 없이 남기지 않는다
    rid, path = proof
    path.unlink()
    with pytest.raises(SystemExit, match="no_file.*PROOF_DIR"):
        cli([command, "--review", str(rid)])
    assert verified(conn, rid) is False
    assert conn.scalar(select(review_proofs.c.path)) == path.name


def test_bad_proof_dir_stops_before_db(cli, monkeypatch, tmp_path):
    monkeypatch.setenv("PROOF_DIR", str(tmp_path / "없음"))
    monkeypatch.setattr(account_ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    with pytest.raises(SystemExit, match="PROOF_DIR"):
        cli(["proofs"])


def test_service_account_is_refused(cli, monkeypatch):
    # 운영 파일 검사를 account 운영 명령과 같이 한다(5-1절)
    monkeypatch.setenv("OPS_DATABASE_URL", "postgresql+psycopg://konnect_app:fake-pw-x@127.0.0.1:5432/konnect")
    monkeypatch.setattr(account_ops, "ops_session", lambda: pytest.fail("DB에 붙었다"))
    with pytest.raises(SystemExit, match="사람 계정"):
        cli(["proofs"])


@pytest.fixture
def board_cli(conn, monkeypatch):
    """Board 운영 명령은 PROOF_DIR 없이 돈다."""
    monkeypatch.delenv("PROOF_DIR", raising=False)
    monkeypatch.setenv("OPS_DATABASE_URL", os.environ["DATABASE_URL"])
    monkeypatch.setattr(account_ops, "ops_session", lambda: Session(bind=conn, join_transaction_mode="create_savepoint"))
    return ops.main


EVENT = ["board-event", "--title", " 홈커밍데이 ", "--sub", "홈커밍", "--host", "경영정보학부 학생회",
         "--schedule", "11/6(금) 18:00 · 본부관", "--due", "2026-11-06", "--body", "선후배가 함께 저녁을 먹어요."]


def latest(conn):
    return conn.execute(select(board_posts).order_by(board_posts.c.id.desc()).limit(1)).one()


def posts(conn):
    return conn.scalar(select(func.count()).select_from(board_posts))


def without(argv, name):
    i = argv.index(name)
    return argv[:i] + argv[i + 2:]


def test_board_event(conn, board_cli, fake_clock, capsys):
    board_cli(EVENT)
    row = latest(conn)
    assert row._asdict() == {
        "id": row.id, "author_id": None, "cat": "event", "sub": "홈커밍", "target": None, "title": "홈커밍데이",
        "schedule": "11/6(금) 18:00 · 본부관", "due": date(2026, 11, 6), "host": "경영정보학부 학생회",
        "body": "선후배가 함께 저녁을 먹어요.", "created_at": fake_clock.now, "hidden_at": None,
    }
    assert f"글 {row.id}번" in capsys.readouterr().out  # board-hide에 쓸 번호


def test_board_event_without_due(conn, board_cli, fake_clock):
    board_cli(without(EVENT, "--due"))  # 매주 모임처럼 마감일이 없는 행사(v2 b5)
    assert latest(conn).due is None


@pytest.mark.parametrize("name", ["--title", "--sub", "--host", "--schedule", "--body"])
def test_board_event_needs(conn, board_cli, name):
    before = posts(conn)
    with pytest.raises(SystemExit):
        board_cli(without(EVENT, name))
    i = EVENT.index(name)
    with pytest.raises(SystemExit):
        board_cli(EVENT[:i + 1] + [" "] + EVENT[i + 2:])  # 빈 글
    assert posts(conn) == before


@pytest.mark.parametrize(("name", "value", "refused"), [
    ("--title", "가" * 41, "제약=ck_board_posts_title"), ("--schedule", "가" * 41, "제약=ck_board_posts_schedule"), ("--body", "가" * 1001, "제약=ck_board_posts_body"),
    ("--due", "2026-11-31", None),
], ids=["title", "schedule", "body", "due"])
def test_board_event_refuses(conn, board_cli, name, value, refused):
    before = posts(conn)
    i = EVENT.index(name)
    with pytest.raises(SystemExit, match=refused):
        board_cli(EVENT[:i + 1] + [value] + EVENT[i + 2:])
    assert posts(conn) == before


def test_board_hide_and_unhide(conn, board_cli, fake_clock):
    board_cli(EVENT)
    pid = latest(conn).id

    def hidden():
        return conn.scalar(select(board_posts.c.hidden_at).where(board_posts.c.id == pid))

    board_cli(["board-hide", str(pid)])
    assert hidden() == fake_clock.now
    fake_clock.now += timedelta(hours=1)
    board_cli(["board-hide", str(pid)])  # 이미 숨긴 글은 처음 숨긴 때를 둔다
    assert hidden() == fake_clock.now - timedelta(hours=1)
    board_cli(["board-unhide", str(pid)])
    assert hidden() is None


@pytest.mark.parametrize("command", ["board-hide", "board-unhide"])
def test_board_hide_unknown_post(conn, board_cli, command):
    missing = conn.scalar(select(func.coalesce(func.max(board_posts.c.id), 0))) + 1
    with pytest.raises(SystemExit, match="no_post"):  # 번호를 잘못 적었다
        board_cli([command, str(missing)])


def credits(conn, year):
    g = grad_credits.c
    return [tuple(x) for x in conn.execute(select(g.society, g.name).where(g.year == year).order_by(g.id))]


def test_credits_add_and_clear(conn, board_cli, capsys):
    board_cli(["credits-add", "2026", "ITIS", "가나다", " 라마바 "])
    board_cli(["credits-add", "2026", "E-bizen", "사아자"])
    board_cli(["credits-add", "2025", "ITIS", "차카타"])
    assert credits(conn, 2026) == [("ITIS", "가나다"), ("ITIS", "라마바"), ("E-bizen", "사아자")]  # 적은 순서
    board_cli(["credits-clear", "2026"])
    assert credits(conn, 2026) == []
    assert credits(conn, 2025) == [("ITIS", "차카타")]
    assert "3명" in capsys.readouterr().out  # 지운 수


@pytest.mark.parametrize("argv", [
    ["credits-add", "2026", "무소속", "가나다"], ["credits-add", "2026", "itis", "가나다"], ["credits-add", "2026", "ITIS"],
    ["credits-add", "2026", "ITIS", "가나다", " "], ["credits-add", "올해", "ITIS", "가나다"], ["credits-clear", "올해"],
])
def test_credits_refuses(conn, board_cli, argv):
    with pytest.raises(SystemExit):
        board_cli(argv)
    assert credits(conn, 2026) == []
