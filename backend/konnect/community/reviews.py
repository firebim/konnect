"""리뷰 쓰기·고치기·지우기, 리뷰 하나, 참여 리뷰·참여 경험·내 리뷰, 도움이 됐어요, 참여 인증 사진
(community 명세 4-3절, 6-2~6-6·6-8·6-9절, server.md S42·S43·S54).

한 묶음(4-2절)에 한 사람 하나다. 지우기를 미룬 리뷰(`deleted_at`)는 쓴 사람을 포함한 모두에게 없는 리뷰다.
남이 쓴 숨긴 리뷰도 없는 리뷰로 다뤄, 고치기·지우기·도움이 됐어요도 404다(있는지 드러내지 않게, AI가 정함).
"""

import math
import os
import re
import secrets
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from konnect.account.profile import public_profile
from konnect.api.deps import api_error
from konnect.community import groups
from konnect.community.reports import add as add_report
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import reports, review_helpful, review_proofs, reviews
from konnect.core.tables.notices import notices
from konnect.programs.query import visible_ids


def mine_in_group(conn, user_id, program_id):
    """`program_id`의 묶음에 있는 내 리뷰(`id`, `hidden`). 숨기지 않은 것 가운데 가장 최근, 없으면 숨긴 것이다(6-3절 `my_review_id`)."""
    ids = _group_ids(conn, program_id)
    r = reviews.c
    hidden = r.hidden_at.is_not(None)
    query = select(r.id, hidden.label("hidden")).where(r.user_id == user_id, r.program_id.in_(ids), r.deleted_at.is_(None))
    return conn.execute(query.order_by(hidden, r.created_at.desc(), r.id.desc()).limit(1)).first()


def listing(conn, viewer, program_id):
    """참여 리뷰(6-3절). 묶음의 숨기지 않은 리뷰 전부다."""
    program, rows = _shown(conn, viewer, program_id)
    authors = public_profile(conn, {r.user_id for r in rows})
    mine = mine_in_group(conn, viewer, program_id)
    return _summary(rows) | {
        "program": program,
        "recommend_count": sum(r.recommend for r in rows),
        "my_review_id": mine.id if mine else None,
        "my_review_hidden": bool(mine and mine.hidden),
        "items": [
            {"id": r.id, "term": r.term, "score": r.score, "verified": r.verified, "mine": r.user_id == viewer, "body": r.body,
             "author": authors.get(r.user_id)}  # 탈퇴한 사람은 None이다(6-1절)
            for r in rows
        ],
    }


def experience(conn, viewer, program_id):
    """상세의 리뷰 한 줄과 참여 경험(6-2절). 팁은 참여 리뷰 순서에서 팁이 있는 첫 리뷰의 것이다(3-1절)."""
    _, rows = _shown(conn, viewer, program_id)
    tip = next((r.tip for r in rows if r.tip), None)
    return _summary(rows) | {"tip": tip, "people_count": len(groups.people(conn, program_id, viewer))}


def my_reviews(conn, user_id):
    """내 리뷰(6-8절). 숨긴 것도 `hidden`으로 주고, 처음 쓴 때가 늦은 순이다(3-6절).
    나에게 보이지 않게 된 프로그램의 리뷰는 뺀다(`view`처럼 404라 열 수 없다, 10/21 사용자 결정, server.md S43)."""
    r = reviews.c
    rows = conn.execute(select(reviews).where(r.user_id == user_id, r.deleted_at.is_(None)).order_by(r.created_at.desc(), r.id.desc())).all()
    key = groups.keys(conn, [x.program_id for x in rows])
    shown = groups.names(conn, user_id, set(key.values()))
    return [
        {"id": x.id, "program": shown[key[x.program_id]], "term": x.term, "score": x.score, "verified": x.verified,
         "hidden": x.hidden_at is not None, "body": x.body}
        for x in rows
        if key[x.program_id] in shown
    ]


def helpful(conn, user_id, review_id, on):
    """도움이 됐어요를 누르거나(`on`) 취소한다(6-6절). 이미 그 상태여도 같은 응답이다."""
    # 탈퇴(forget_user)와 겹쳐 줄이 들어가 users 삭제가 막히지 않게 users 줄을 FOR SHARE로 읽는다(programs.py와 같다)
    if conn.scalar(select(users.c.id).where(users.c.id == user_id).with_for_update(read=True)) is None:
        raise api_error(401, "not_logged_in")
    # 리뷰 줄은 지우기만 막는다(FOR KEY SHARE, reports.add와 같다). 쓴 사람이 그새 지웠으면 아래 _get이 404다
    conn.execute(select(reviews.c.id).where(reviews.c.id == review_id).with_for_update(read=True, key_share=True))
    r = _get(conn, user_id, review_id)
    if r.hidden_at is not None:
        raise api_error(403, "hidden_review")
    if r.user_id == user_id:
        raise api_error(403, "own_review")
    _program(conn, user_id, r.program_id)
    h = review_helpful.c
    if on:
        conn.execute(insert(review_helpful).values(review_id=r.id, user_id=user_id, created_at=clock.now()).on_conflict_do_nothing())
    else:
        conn.execute(review_helpful.delete().where(h.review_id == r.id, h.user_id == user_id))
    count, helped = _helpful(conn, user_id, r.id)
    return {"helpful_count": count, "helped_by_me": helped}


def write(conn, user_id, values):
    """리뷰를 넣고 번호를 준다. `values`는 검사를 마친 6-5절 요청이다."""
    # users 줄을 배타 잠금으로 읽어 같은 사람의 쓰기 둘이 겹쳐 한 묶음에 둘이 되지 않게 하고,
    # 탈퇴(forget_user) 뒤에 줄이 들어가 users 삭제가 막히지 않게 한다(S41 PUT /api/me/activities와 같다)
    if conn.scalar(select(users.c.id).where(users.c.id == user_id).with_for_update()) is None:
        raise api_error(401, "not_logged_in")
    if not visible_ids(conn, user_id, [values["program_id"]]):
        raise api_error(404, "program_not_found")
    if found := mine_in_group(conn, user_id, values["program_id"]):
        raise api_error(409, "review_exists", review_id=found.id, hidden=found.hidden)
    now = clock.now()
    row = {"user_id": user_id, "verified": False, "view_count": 0, "created_at": now, "updated_at": now}
    row["completed_at"] = now if values["tip"] and values["term"] else None
    return conn.scalar(reviews.insert().values(values | row).returning(reviews.c.id))


def edit(conn, user_id, review_id, values):
    """보낸 칸만 바꾼다(6-5절). 팁과 참여 시기를 처음 다 채운 때만 `completed_at`을 적는다(4-3절. 다른 칸은 늘 차 있다)."""
    r = _mine(conn, user_id, review_id)
    if r.hidden_at is not None:
        raise api_error(403, "hidden_review")
    _program(conn, user_id, r.program_id)  # 4xx도 확정되므로 쓰기 전에 본다
    values = values | {"updated_at": clock.now()}
    if values.get("tip", r.tip) and values.get("term", r.term):
        values["completed_at"] = func.coalesce(reviews.c.completed_at, clock.now())
    conn.execute(update(reviews).where(reviews.c.id == r.id).values(values))


def delete(conn, user_id, review_id):
    """지운다(4-3절). 도움이 됐어요는 함께 지워지고 신고 줄은 리뷰 번호만 빈다(테이블의 ON DELETE).
    처리 전 신고가 있으면 `deleted_at`만 적고, 운영팀이 처리 끝남을 적은 뒤 5절 문장으로 지운다.
    프로그램이 보이지 않게 됐어도 쓴 사람은 지울 수 있다(AI가 정함).
    참여 인증 사진은 어느 쪽이든 바로 지운다. 확정한 뒤 지울 사진 파일 이름(없으면 None)을 준다."""
    r = _mine(conn, user_id, review_id)
    photo = drop_proof(conn, r.id)
    pending = select(reports.c.id).where(reports.c.review_id == r.id, reports.c.done_at.is_(None)).exists()
    if conn.scalar(select(pending)):
        conn.execute(update(reviews).where(reviews.c.id == r.id).values(deleted_at=clock.now()))
    else:
        conn.execute(reviews.delete().where(reviews.c.id == r.id))
    return photo


def proof_dir():
    """참여 인증 사진 폴더. PROOF_DIR은 웹 폴더 밖이다(4-3절). 확인은 프로필 사진의 photo_dir과 같다."""
    folder = Path(os.environ.get("PROOF_DIR", ""))
    if not folder.is_absolute() or not folder.is_dir():
        raise RuntimeError("PROOF_DIR이 비었거나, 절대 경로가 아니거나, 없는 폴더다. .env.example의 PROOF_DIR 줄을 본다.")
    return folder


# put_proof가 짓는 이름 모양. 프로필 사진({사람 번호}.…)과 겹치지 않아 PROOF_DIR를 PHOTO_DIR 같은 폴더로 잘못 적어도
# 운영 명령 proofs나 탈퇴가 서로의 파일을 지우지 않는다. 폴더 밖(../, 절대 경로)도 가리키지 못한다(S54 보안 리뷰)
PROOF_NAME = re.compile(r"proof-[0-9]+\.[A-Za-z0-9_-]{22}\.(jpg|png)")


def proof_file(name):
    """사진 파일 이름을 폴더에 붙인다. 이름 모양이 아니면 쓰지도 지우지도 않는다(alumni._file과 같다)."""
    if not PROOF_NAME.fullmatch(name):
        raise ValueError("review_proofs.path가 참여 인증 사진 이름이 아니다")
    return proof_dir() / name


def put_proof(conn, user_id, review_id, body, ext):
    """참여 인증 사진을 둔다(6-9절). 다시 올리면 바꾸고, 확정한 뒤 지울 옛 파일 이름(없으면 None)을 준다.
    본문을 받은 뒤에 부른다(image_body가 그 전 거래를 확정한다). 리뷰 줄을 먼저 잠가 운영 명령 verify와 겹치지 않는다.
    파일은 줄보다 먼저 쓴다. 거래가 되돌려져 남은 파일은 운영 명령 proofs가 거둔다."""
    r = _mine(conn, user_id, review_id)
    if r.hidden_at is not None:
        raise api_error(403, "hidden_review")
    if r.verified:
        raise api_error(409, "already_verified")
    _program(conn, user_id, r.program_id)  # 고치기와 같다
    name = f"proof-{r.id}.{secrets.token_urlsafe(16)}.{ext}"  # 덮어쓰지 않고 새 파일을 쓴다
    proof_file(name).write_bytes(body)
    old = drop_proof(conn, r.id)
    conn.execute(review_proofs.insert().values(review_id=r.id, path=name, uploaded_at=clock.now()))
    return old


def drop_proof(conn, review_id):
    """사진 줄을 지우고 파일 이름을 준다(없으면 None). 리뷰 줄을 잠근 뒤 부른다(잠금 순서 reviews → review_proofs)."""
    return conn.scalar(review_proofs.delete().where(review_proofs.c.review_id == review_id).returning(review_proofs.c.path))


def report(conn, user_id, review_id):
    """리뷰를 신고한다(6-7절). 메일로 알릴 신고 번호 또는 None이다(`reports.add`).
    내 리뷰는 아무것도 하지 않는다(화면에 메뉴가 없다, 2026-10-21 개발자 정함). 보이지 않는 프로그램은 `view`와 같은 404다."""
    r = _get(conn, user_id, review_id)
    if r.user_id == user_id:
        return None
    _program(conn, user_id, r.program_id)
    return add_report(conn, user_id, "review", review_id)


def view(conn, viewer, review_id):
    """리뷰 하나(6-4절). 남이 열 때마다 조회수가 1 늘고, 누가 열었는지는 남기지 않는다(4-3절)."""
    r = _get(conn, viewer, review_id)
    program = _program(conn, viewer, r.program_id)
    mine = r.user_id == viewer
    if not mine:
        conn.execute(update(reviews).where(reviews.c.id == r.id).values(view_count=reviews.c.view_count + 1))
    helpful, helped = _helpful(conn, viewer, r.id)
    return {
        "id": r.id,
        "program": program,
        "author": public_profile(conn, [r.user_id]).get(r.user_id),  # 탈퇴한 사람은 None이다(6-1절)
        "mine": mine,
        **{k: r._mapping[k] for k in ("term", "score", "recommend", "body", "tip", "verified")},
        "complete": r.tip != "" and r.term != "",
        "hidden": r.hidden_at is not None,
        "helpful_count": helpful,
        "helped_by_me": helped,
        "views": r.view_count if mine else None,
    }


def _helpful(conn, viewer, review_id):
    """(도움이 됐어요 수, 보는 사람이 눌렀는지)."""
    h = review_helpful.c
    count, helped = conn.execute(select(func.count(), func.bool_or(h.user_id == viewer)).where(h.review_id == review_id)).one()
    return count, bool(helped)


def _group_ids(conn, program_id):
    """`program_id`의 묶음에 든 공지 식별자(대표가 아닌 옛 식별자도)를 고르는 문장(4-2절)."""
    key = groups.keys(conn, [program_id])[program_id]
    return select(notices.c.id).where(notices.c.rep_id.in_(groups.reps(conn, [key])[key]))


def _shown(conn, viewer, program_id):
    """(보일 묶음 이름, 묶음의 숨기지 않은 리뷰). 리뷰는 처음 쓴 때가 늦은 순이다(3-2절. 고쳐도 자리는 그대로).
    `program_id`가 보는 사람에게 보이지 않으면 404다(4-2절, programs 상세와 같다)."""
    if not visible_ids(conn, viewer, [program_id]):
        raise api_error(404, "program_not_found")
    r = reviews.c
    query = select(reviews).where(r.program_id.in_(_group_ids(conn, program_id)), r.deleted_at.is_(None), r.hidden_at.is_(None))
    return _program(conn, viewer, program_id), conn.execute(query.order_by(r.created_at.desc(), r.id.desc())).all()


def _summary(rows):
    """리뷰 수와 만족도 평균. 평균은 소수 한 자리로 반올림한다(4.25 → 4.3. round()는 짝수 쪽인 4.2다)."""
    n = len(rows)
    return {"review_count": n, "score_avg": math.floor(sum(r.score for r in rows) * 10 / n + 0.5) / 10 if n else None}


def _get(conn, viewer, review_id, lock=False):
    """없는 리뷰, 지운 리뷰, 남이 쓴 숨긴 리뷰는 404다(6-1절)."""
    query = select(reviews).where(reviews.c.id == review_id, reviews.c.deleted_at.is_(None))
    r = conn.execute(query.with_for_update() if lock else query).first()
    if r is None or (r.hidden_at is not None and r.user_id != viewer):
        raise api_error(404, "review_not_found")
    return r


def _mine(conn, user_id, review_id):
    """고치기·지우기. 줄을 잠가 읽어, 확인과 쓰기 사이에 신고 넣기(S44)나 운영팀의 숨김이 끼어 처리 전 신고가 있는 리뷰를
    지우거나 숨긴 리뷰를 고치지 않게 한다. GET은 잠그지 않는다. 잠그면 그동안 도움이 됐어요·신고 넣기가 기다린다(S42 리뷰)."""
    r = _get(conn, user_id, review_id, lock=True)
    if r.user_id != user_id:
        raise api_error(403, "not_mine")
    return r


def _program(conn, viewer, program_id):
    """보는 사람에게 보일 묶음의 이름(4-2절). 보이는 대표가 없으면 404다."""
    key = groups.keys(conn, [program_id])[program_id]
    if (p := groups.names(conn, viewer, [key]).get(key)) is None:
        raise api_error(404, "program_not_found")
    return p
