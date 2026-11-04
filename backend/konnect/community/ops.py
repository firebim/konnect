"""참여 인증 운영 명령(community 명세 5절, server.md S54)과 Board 운영 명령(v2-1106 명세 5절, S66). 이사 뒤 교수님 서버에서
`uv run --env-file <자기 운영 파일> python -m konnect.community.ops <명령>`으로 돌린다(account 5-1절과 같은 운영 파일).
운영팀은 사진을 보는 즉시 verify나 reject-proof를 한다. 어느 쪽이든 사진을 바로 지운다(INT-022).
Board 명령은 이사를 마칠 때까지 쓰지 않고 SQL 편집기에서 같은 값을 넣는다(결정 기록 2026-11-02-v2-ops-sql-editor-before-move.md).
"""

import argparse
import sys
import time
from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError

from konnect.account import ops as account_ops
from konnect.community.reviews import PROOF_NAME, drop_proof, proof_dir, proof_file
from konnect.core import clock
from konnect.core.tables import SOCIETIES
from konnect.core.tables.community import board_posts, grad_credits, review_proofs, reviews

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


def board_event(conn, args):
    """운영팀 행사 한 줄을 넣는다(쓴 사람은 빈 값). 빈 칸은 명령 줄에서 막고, 글자 수는 DB 제약(v2-1106 2절)이 막는다."""
    pid = conn.scalar(board_posts.insert().values(cat="event", created_at=clock.now(), **args).returning(board_posts.c.id))
    print(f"행사 글 {pid}번을 넣는다.")


def board_hide(conn, args):
    """글을 숨긴다. 이미 숨긴 글이면 처음 숨긴 때를 둔다. 쓴 사람에게 이유를 알리는 메일은 운영팀이 따로 보낸다(약관 제9조 4항)."""
    _hidden(conn, args["post"], func.coalesce(board_posts.c.hidden_at, clock.now()))


def board_unhide(conn, args):
    _hidden(conn, args["post"], None)


def _hidden(conn, post_id, value):
    p = board_posts.c
    if conn.scalar(update(board_posts).where(p.id == post_id).values(hidden_at=value).returning(p.id)) is None:
        raise account_ops.Refused("no_post")  # 번호를 잘못 적었다


def credits_add(conn, args):
    """졸업 정보를 적은 순서대로 넣는다(v2-1106 3-7절). 학회가 본인 동의를 받은 명단만 넣는다(6절).
    한 줄씩 넣어 번호(id)가 적은 순서가 된다. 이름은 개인정보라 화면에 다시 찍지 않는다."""
    for name in args["names"]:
        conn.execute(grad_credits.insert().values(year=args["year"], society=args["society"], name=name))
    print(f"{args['year']}년 {args['society']} {len(args['names'])}명을 넣는다.")


def credits_clear(conn, args):
    """그해 졸업 정보를 모두 지운다."""
    gone = conn.execute(grad_credits.delete().where(grad_credits.c.year == args["year"])).rowcount
    print(f"{args['year']}년 {gone}명을 지운다.")


COMMANDS = {"proofs": proofs, "verify": verify, "reject-proof": reject_proof, "board-event": board_event,
            "board-hide": board_hide, "board-unhide": board_unhide, "credits-add": credits_add, "credits-clear": credits_clear}
PROOFS = ("proofs", "verify", "reject-proof")  # 참여 인증 사진 폴더(PROOF_DIR)가 있어야 하는 명령


def _parser():
    p = argparse.ArgumentParser(prog="python -m konnect.community.ops", description="참여 인증·Board 운영 명령(community 명세 5절, v2-1106 명세 5절)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("proofs", help="사진이 올라온 리뷰 목록과 파일 경로. 줄 없는 파일은 지운다")
    for name, text in (("verify", "배지를 붙이고 사진을 지운다"), ("reject-proof", "배지 없이 사진만 지운다")):
        sub.add_parser(name, help=text).add_argument("--review", required=True, type=int, help="리뷰 번호(proofs 목록)")
    event = sub.add_parser("board-event", help="운영팀 행사 한 줄을 넣는다(Konnect Board)")
    for name, text in (("title", "제목(40자까지)"), ("sub", "세부(예: 홈커밍, 학회 특강)"), ("host", "주최"),
                       ("schedule", "일시·장소(40자까지)"), ("body", "본문(1000자까지)")):
        event.add_argument(f"--{name}", required=True, type=account_ops._reason, help=text)
    event.add_argument("--due", type=date.fromisoformat, help="YYYY-MM-DD. 이날이 지나면 목록에서 빠진다. 매주 모임처럼 없으면 뺀다")
    for name, text in (("board-hide", "글을 숨긴다"), ("board-unhide", "숨긴 글을 다시 보인다")):
        sub.add_parser(name, help=text).add_argument("post", type=int, help="글 번호")
    add = sub.add_parser("credits-add", help="졸업 정보를 넣는다. 학회가 본인 동의를 받은 명단만 넣는다")
    add.add_argument("year", type=int, help="졸업 연도")
    add.add_argument("society", choices=SOCIETIES)
    add.add_argument("names", nargs="+", type=account_ops._reason, help="이름. 적은 순서대로 보인다")
    sub.add_parser("credits-clear", help="그해 졸업 정보를 모두 지운다").add_argument("year", type=int, help="졸업 연도")
    return p


def main(argv=None):
    """명령 하나를 한 거래로 돌리고, 확정한 뒤 사진 파일을 지운다. 거절되면 까닭을 말하고 1로 끝난다(바꾼 것은 되돌린다)."""
    args = vars(_parser().parse_args(argv))
    command = args.pop("command")
    run = COMMANDS[command]
    account_ops.check_env(("PROOF_DIR",) if command in PROOFS else ())
    if command in PROOFS:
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
