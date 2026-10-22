"""참여 인증 운영 명령(server.md S54, community 명세 5절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
운영 파일의 값 검사는 account 운영 명령과 같은 함수(check_env)이고 그 시험은 test_account_ops.py에 있다.
"""

import os
import time

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_community_groups import review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account import ops as account_ops
from konnect.community import ops
from konnect.core.tables.community import review_proofs, reviews

OLD = time.time() - 2 * 3600  # 줄 없는 파일은 올린 지 1시간이 지나야 지운다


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
    path = folder / f"{rid}.abc.jpg"
    path.write_bytes(b"\xff\xd8\xff")
    os.utime(path, (OLD, OLD))
    conn.execute(review_proofs.insert().values(review_id=rid, path=path.name, uploaded_at=AT))
    return rid, path


def verified(conn, rid):
    return conn.scalar(select(reviews.c.verified).where(reviews.c.id == rid))


def test_proofs_lists_and_removes_orphans(conn, cli, proof, folder, capsys):
    rid, path = proof
    orphan, fresh = folder / "9.old.jpg", folder / "9.new.jpg"  # 운영 문장으로 지운 리뷰의 파일, 올리는 중인 파일
    orphan.write_bytes(b"x")
    os.utime(orphan, (OLD, OLD))
    fresh.write_bytes(b"x")
    cli(["proofs"])
    out = capsys.readouterr().out
    assert f"리뷰 {rid}" in out and str(path) in out
    assert "줄 없는 파일 1개를 지웠다" in out
    assert sorted(p.name for p in folder.iterdir()) == sorted([path.name, fresh.name])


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
