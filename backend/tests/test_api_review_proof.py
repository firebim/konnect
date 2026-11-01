"""참여 인증 사진 올리기(server.md S54, community 명세 4-3·6-9절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다. 받는 방식과 검사(5MB, JPEG·PNG, 11/6 전 403)는 프로필 사진(S36)과 같은 함수다.
"""

import os
import subprocess
import sys
from datetime import timedelta

import pytest
from sqlalchemy import select
from test_api_common import BACKEND
from test_api_me import JPEG, MB5, NOV6, PNG
from test_api_programs import error, login, me, mine as logged_in_id  # noqa: F401  login·me는 시험 도구다
from test_api_reviews import delete, mine
from test_community_groups import review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account.session import current_user
from konnect.api.routers import me as me_router
from konnect.core.tables.community import reports, review_proofs, reviews


@pytest.fixture
def proof_dir(tmp_path, monkeypatch, fake_clock):
    monkeypatch.setenv("PROOF_DIR", str(tmp_path))
    fake_clock.now = NOV6
    return tmp_path


@pytest.fixture
def rid(conn, me, make):
    """내 리뷰 번호."""
    review(conn, me, make())
    return mine(conn, me)[0]


def put(client, rid, body, params=None):
    """올리기(6-9절). 본문이 그림이라 `me_id`는 쿼리다. params로 다른 쿼리를 보낼 수 있다."""
    params = {"me_id": logged_in_id()} if params is None else params
    return client.put(f"/api/reviews/{rid}/proof", params=params, content=body, headers={"content-type": "image/jpeg"})


def files(folder):
    return sorted(p.read_bytes() for p in folder.iterdir())


def proofs(conn):
    return conn.execute(select(review_proofs.c.review_id, review_proofs.c.path)).all()


def test_before_nov6_is_403(conn, client, rid, proof_dir, fake_clock):
    fake_clock.now = NOV6 - timedelta(seconds=1)
    error(put(client, rid, JPEG), 403, "not_yet")
    assert files(proof_dir) == []


def test_put_saves_and_replaces(conn, client, rid, proof_dir):
    assert put(client, rid, JPEG).status_code == 204
    [(got, path)] = proofs(conn)
    assert got == rid and path.startswith(f"proof-{rid}.") and path.endswith(".jpg")  # 프로필 사진 이름과 겹치지 않는다
    assert files(proof_dir) == [JPEG]
    assert put(client, rid, PNG).status_code == 204  # 다시 올리면 바꾸고 옛 파일은 지운다
    [(_, path)] = proofs(conn)
    assert path.endswith(".png")
    assert files(proof_dir) == [PNG]
    assert (proof_dir / path).read_bytes() == PNG


def test_up_to_5mb_without_64kb_limit(conn, client, me, rid, proof_dir):
    # 64KB 상한(S37)에서 빠지고 image_body가 5MB로 센다. 길이를 알리지 않는 본문(chunked)도 같다
    assert put(client, rid, JPEG.ljust(MB5, b"\0")).status_code == 204
    error(put(client, rid, PNG.ljust(MB5 + 1, b"\0")), 413, "too_large")
    assert client.put(f"/api/reviews/{rid}/proof", params={"me_id": me}, content=iter([PNG, b"\0" * (MB5 - len(PNG))])).status_code == 204
    error(client.put(f"/api/reviews/{rid}/proof", params={"me_id": me}, content=iter([JPEG, b"\0" * (MB5 - len(JPEG) + 1)])), 413, "too_large")
    assert [len(b) for b in files(proof_dir)] == [MB5]


@pytest.mark.parametrize("body", [b"", b"<html><script>alert(1)</script>", b"GIF89a" + b"\0" * 10])
def test_not_image_is_400(conn, client, rid, proof_dir, body):
    error(put(client, rid, body), 400, "bad_image")
    assert files(proof_dir) == [] and proofs(conn) == []


def test_refused(conn, client, me, make, proof_dir):
    other = add_user(conn, email="s54prooftest02@gmail.com")
    review(conn, other, make())
    review(conn, me, make(), verified=True)
    review(conn, me, make(), hidden_at=AT)
    review(conn, me, make(), deleted_at=AT)
    [theirs] = mine(conn, other)
    verified, hidden, deleted = mine(conn, me)
    error(put(client, theirs, JPEG), 403, "not_mine")
    error(put(client, verified, JPEG), 409, "already_verified")
    error(put(client, hidden, JPEG), 403, "hidden_review")  # 숨긴 리뷰는 고칠 수 없다(4-3절)
    for gone in (deleted, 2**62):
        error(put(client, gone, JPEG), 404, "review_not_found")
    assert files(proof_dir) == [] and proofs(conn) == []


def test_invisible_program_is_404(conn, client, me, make, proof_dir):
    # 리뷰 고치기와 같다. 국제학생이 아니면 '한국어·문화' 공지는 보이지 않는다
    review(conn, me, make(category="한국어·문화"))
    [rid] = mine(conn, me)
    error(put(client, rid, JPEG), 404, "program_not_found")
    assert files(proof_dir) == []


def test_logged_out_is_401_before_reading_body(conn, client, rid, proof_dir, monkeypatch):
    # 로그인 확인이 본문 받기(image_body)보다 먼저다. 로그인 없는 요청이 5MB를 읽히지 못한다
    monkeypatch.delitem(client.app.dependency_overrides, current_user)
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    called = []
    monkeypatch.setattr(me_router, "_photo_open", lambda: called.append(1))  # image_body가 맨 먼저 부른다
    error(put(client, rid, JPEG, params={}), 401, "not_logged_in")  # me_id가 없어도 로그인이 먼저다
    assert called == [] and files(proof_dir) == []


def test_other_account_is_409_before_date_and_body(conn, client, me, rid, proof_dir, fake_clock):
    # 다른 탭에서 계정이 바뀌었다. 11/6 전 403 not_yet과 본문 받기(image_body)보다 먼저 거절하고 아무것도 올리지 않는다
    other = add_user(conn, email="s54prooftest02@gmail.com")
    for now in (NOV6, NOV6 - timedelta(seconds=1)):
        fake_clock.now = now
        for target in (rid, 2**62):  # 내 리뷰·없는 리뷰도 account_changed가 먼저다
            error(put(client, target, JPEG, params={"me_id": other}), 409, "account_changed")
    assert files(proof_dir) == [] and proofs(conn) == []


@pytest.mark.parametrize("params", [{}, {"me_id": "text"}, {"me_id": ""}])
def test_me_id_must_be_int(conn, client, rid, proof_dir, fake_clock, params):
    assert put(client, rid, JPEG, params=params).status_code == 422  # 배포 전에 열어 둔 옛 탭
    assert put(client, rid, b"", params=params).status_code == 422  # 본문 검사(400 bad_image)보다 먼저다
    fake_clock.now = NOV6 - timedelta(seconds=1)
    assert put(client, rid, JPEG, params=params).status_code == 422  # 날짜 검사(403 not_yet)보다 먼저다
    assert files(proof_dir) == [] and proofs(conn) == []


def test_delete_review_removes_proof(conn, client, rid, proof_dir):
    assert put(client, rid, JPEG).status_code == 204
    assert delete(client, rid).status_code == 204
    assert files(proof_dir) == [] and proofs(conn) == []


def test_deferred_delete_removes_proof_now(conn, client, rid, proof_dir):
    # 처리 전 신고가 있어 리뷰 줄은 남아도 사진은 바로 지운다(4-3절 '리뷰를 지우면 남은 사진도 지운다')
    assert put(client, rid, JPEG).status_code == 204
    reporter = add_user(conn, email="s54prooftest03@gmail.com")
    conn.execute(reports.insert().values(reporter_id=reporter, kind="review", review_id=rid, created_at=AT))
    assert delete(client, rid).status_code == 204
    assert conn.scalar(select(reviews.c.deleted_at).where(reviews.c.id == rid)) is not None
    assert files(proof_dir) == [] and proofs(conn) == []


@pytest.mark.parametrize("delete_reviews", [False, True])
def test_withdraw_removes_proof(conn, client, me, rid, proof_dir, delete_reviews):
    # '탈퇴한 사용자'로 남는 리뷰에도 사진이 남지 않는다(4-10절, S54 ②)
    assert put(client, rid, JPEG).status_code == 204
    assert client.post("/api/me/withdraw", json={"me_id": me, "delete_reviews": delete_reviews}).status_code == 204
    assert files(proof_dir) == [] and proofs(conn) == []


def test_app_does_not_start_with_bad_proof_dir(tmp_path):
    # 폴더가 틀리면 사진이 있는 리뷰 지우기가 500이 되므로 켤 때 본다(PHOTO_DIR와 같다)
    env = {**os.environ, "PROOF_DIR": str(tmp_path / "없음")}
    r = subprocess.run([sys.executable, "-c", "import konnect.api.main"], cwd=BACKEND, env=env, capture_output=True)
    assert r.returncode != 0
    assert b"PROOF_DIR" in r.stderr
