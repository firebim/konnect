"""참여 인증 운영 명령(community 명세 5절, server.md S54). 2026-11-06부터 교수님 서버에서
`uv run --env-file <자기 운영 파일> python -m konnect.community.ops <명령>`으로 돌린다(account 5-1절과 같은 운영 파일).
운영팀은 사진을 보는 즉시 verify나 reject-proof를 한다. 어느 쪽이든 사진을 바로 지운다(INT-022).
"""

import argparse
import sys
import time

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from konnect.account import ops as account_ops
from konnect.community.reviews import PROOF_NAME, drop_proof, proof_dir, proof_file
from konnect.core import clock
from konnect.core.tables.community import review_proofs, reviews

ORPHAN_AGE = 3600  # 줄 없는 파일은 이만큼(초) 지난 것만 지운다. 올리는 중인 사진은 파일을 쓴 뒤 줄이 확정된다
NO_FILE = " (파일 없음: 운영 파일의 PROOF_DIR가 서비스 .env와 같은지 본다)"


def proofs(conn, args):
    """사진이 올라온 리뷰 목록과 파일 경로. 줄 없는 사진 파일은 지운다. 운영 문장으로 지운 리뷰의 사진(줄만 ON DELETE CASCADE로
    사라진다, S39에서 넘김), 열려 있어 지우지 못한 파일, 되돌려진 올리기의 파일이다. 이름 모양이 다른 파일은 건드리지 않는다."""
    p = review_proofs.c
    rows = conn.execute(select(p.review_id, p.path, p.uploaded_at).order_by(p.uploaded_at)).all()
    for r in rows:
        f = proof_file(r.path)
        print(f"리뷰 {r.review_id}  {r.uploaded_at.astimezone(clock.KST):%Y-%m-%d %H:%M}  {f}{'' if f.exists() else NO_FILE}")
    kept, old, gone, young = {r.path for r in rows}, time.time() - ORPHAN_AGE, 0, 0
    for f in proof_dir().iterdir():
        try:
            if not PROOF_NAME.fullmatch(f.name) or f.name in kept:
                continue
            if f.stat().st_mtime >= old:
                young += 1
                continue
            f.unlink()
            gone += 1
        except OSError:  # Windows에서 열려 있는 파일은 지우지 못한다
            print(f"지우지 못했다(사진 창을 닫고 다시 돌린다): {f}")
    print(f"사진 {len(rows)}장. 줄 없는 파일 {gone}개를 지웠다.")
    if young:  # 방금 DELETE한 리뷰의 사진일 수 있다. 다시 돌리지 않으면 남는다
        print(f"1시간 안이라 둔 파일 {young}개. 1시간 뒤 proofs를 다시 돌린다.")


def verify(conn, args):
    """배지를 붙이고 사진 줄을 지운다. 확정한 뒤 지울 파일 이름을 준다."""
    path = _take(conn, args["review"])
    conn.execute(update(reviews).where(reviews.c.id == args["review"]).values(verified=True))
    return path


def reject_proof(conn, args):
    """배지 없이 사진 줄만 지운다."""
    return _take(conn, args["review"])


def _take(conn, review_id):
    """리뷰 줄을 잠그고(사진 올리기·리뷰 지우기와 같은 순서) 사진 줄을 지운다. 사진이 없으면 거절한다(번호를 잘못 적었다).
    파일이 없어도 거절한다. 운영 파일의 PROOF_DIR가 서비스와 다르면 보지 않은 사진에 배지를 붙이고 진짜 사진은 줄 없이 남는다."""
    conn.execute(select(reviews.c.id).where(reviews.c.id == review_id).with_for_update())
    if (path := drop_proof(conn, review_id)) is None:
        raise account_ops.Refused("no_proof")
    if not proof_file(path).exists():
        raise account_ops.Refused("no_file")
    return path


COMMANDS = {"proofs": proofs, "verify": verify, "reject-proof": reject_proof}


def _parser():
    p = argparse.ArgumentParser(prog="python -m konnect.community.ops", description="참여 인증 운영 명령(community 명세 5절)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("proofs", help="사진이 올라온 리뷰 목록과 파일 경로. 줄 없는 파일은 지운다")
    for name, text in (("verify", "배지를 붙이고 사진을 지운다"), ("reject-proof", "배지 없이 사진만 지운다")):
        sub.add_parser(name, help=text).add_argument("--review", required=True, type=int, help="리뷰 번호(proofs 목록)")
    return p


def main(argv=None):
    """명령 하나를 한 거래로 돌리고, 확정한 뒤 사진 파일을 지운다. 거절되면 까닭을 말하고 1로 끝난다(바꾼 것은 되돌린다)."""
    args = vars(_parser().parse_args(argv))
    run = COMMANDS[args.pop("command")]
    account_ops.check_env(("PROOF_DIR",))
    try:
        proof_dir()
    except RuntimeError as e:
        sys.exit(str(e))
    try:
        with account_ops.ops_session() as s, s.begin():
            path = run(s, args)
    except account_ops.Refused as e:
        sys.exit(f"하지 않았다: Refused: {e}{NO_FILE if str(e) == 'no_file' else ''}")
    except SQLAlchemyError as e:
        sys.exit(f"DB 오류로 되돌렸다: {account_ops._kind(e)}")
    if path:
        try:
            proof_file(path).unlink()
        except OSError:
            sys.exit("배지와 사진 줄은 이미 처리했다(같은 명령을 다시 돌리지 않는다). 사진 파일만 지우지 못했다. "
                     "사진 창을 닫고 proofs를 돌리면 지워진다(올린 지 1시간이 지난 파일).")
    print("끝났다.")


if __name__ == "__main__":
    main()
