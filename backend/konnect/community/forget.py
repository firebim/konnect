"""탈퇴·해지 때 community가 지우는 것(community 명세 4-10절, 8-2절). account delete_user가 users 줄을 잠근 뒤,
그 줄을 지우기 전에 부른다(숨긴 메시지 보관에 이메일을 쓴다).
"""

import base64
import logging

from sqlalchemy import and_, exists, func, or_, select, true

from konnect.community import chat, referral
from konnect.community.reviews import proof_file
from konnect.core import clock
from konnect.core.clock import KST
from konnect.core.tables.account import users
from konnect.core.tables.community import (
    activity_picks,
    chat_blocks,
    chat_images,
    chat_messages,
    chat_requests,
    rank_history,
    report_holds,
    reports,
    review_helpful,
    review_proofs,
    reviews,
)

log = logging.getLogger(__name__)


def forget_user(conn, user_id, delete_reviews, hold_id):
    """4-10절. `hold_id`가 있으면 이의 검토 중 탈퇴다(account 4-9절).
    지운 참여 인증 사진 줄의 파일 이름을 돌려준다. 부른 쪽이 거래를 확정한 뒤 unlink_proofs로 지운다."""
    c, r, p = chat_requests.c, reviews.c, reports.c
    # 방 줄을 번호 순으로 맨 먼저(신고 줄 지우기보다도 먼저) 잠근다. 나가기(방 줄 → 신고의 SET NULL 연쇄)·대화방 보기와
    # 같은 순서라 교착하지 않고, 잠근 뒤 본 처리 전 신고가 전부다(S44·S47)
    rooms = conn.scalars(select(c.id).where(or_(c.from_user == user_id, c.to_user == user_id)).order_by(c.id).with_for_update()).all()
    mine = r.user_id == user_id
    # 내 처리 전 신고 때문에 지우기를 미룬 남의 리뷰는 신고를 지운 뒤 바로 지운다(처리방침 제7조 '지체 없이', S53 재리뷰)
    reported = conn.scalars(select(p.review_id).where(p.reporter_id == user_id, p.review_id.is_not(None), p.done_at.is_(None))).all()
    deferred = and_(r.id.in_(reported), r.deleted_at.is_not(None))
    # 리뷰는 신고 줄보다 먼저 모두 잠근다. 미룬 리뷰를 지우며 신고를 고치는 purge_expired와 같은 순서이고, 지울 것만 잠그면
    # 그사이 운영팀이 숨긴 리뷰가 맨 끝 줄에서 사람만 비고 남는다(S53 리뷰·재리뷰). 내가 신고한 리뷰는 미뤘는지와 관계없이 잠근다.
    # 쓴 사람이 같은 때 지우며 아직 확정하지 않은 리뷰도 기다렸다가 다음 문장에서 지운다(S53 재리뷰 2)
    conn.execute(select(r.id).where(or_(mine, r.id.in_(reported))).order_by(r.id).with_for_update())
    # 내 리뷰의 사진은 남는 리뷰('탈퇴한 사용자'), 결과까지 두는 숨긴 리뷰, 지우는 리뷰 모두 지금 지운다(4-10절, S54 ②).
    # 리뷰 줄을 잠근 뒤라 put_proof(리뷰 → 사진 줄)와 같은 순서다. 그래서 release_hold·purge_expired가 지우는 리뷰에는 사진이 없다
    p_ = review_proofs.c
    proofs = conn.scalars(review_proofs.delete().where(p_.review_id.in_(select(r.id).where(mine))).returning(p_.path)).all()
    # 내가 한 신고는 처리 전 것도 지운다(4-10절). 그래서 아래에서 보관하거나 남길지 볼 신고는 남의 것뿐이다
    conn.execute(reports.delete().where(p.reporter_id == user_id))
    _delete_unreported(conn, deferred)
    _hold_messages(conn, user_id)
    _forget_chats(conn, user_id, c.id.in_(rooms))

    if hold_id is not None:
        # 이의 검토 중 탈퇴: 숨긴 리뷰는 결과가 나올 때까지 사람만 비우고 둔다. release_hold가 지운다
        conn.execute(reviews.update().where(mine, r.hidden_at.is_not(None), r.deleted_at.is_(None)).values(user_id=None, hold_id=hold_id))
    _drop_reviews(conn, mine if delete_reviews else and_(mine, or_(r.hidden_at.is_not(None), r.deleted_at.is_not(None))))
    conn.execute(reviews.update().where(mine).values(user_id=None))  # 남는 리뷰는 '탈퇴한 사용자'(4-1절)

    # 내가 누른 도움이 됐어요가 사라지면 남의 리뷰의 수와 받은 사람의 점수가 준다(DIFF-323)
    for table in (review_helpful, activity_picks, rank_history):
        conn.execute(table.delete().where(table.c.user_id == user_id))
    conn.execute(chat_blocks.delete().where(or_(chat_blocks.c.user_id == user_id, chat_blocks.c.blocked_id == user_id)))
    referral.forget_user(conn, user_id)
    return proofs


def unlink_proofs(names):
    """확정한 뒤 참여 인증 사진 파일을 지운다. 응답 뒤와 run_queue(예외를 내지 않는다)에서 부르므로 실패는 기록만 한다.
    남은 파일은 줄이 없어 운영 명령 proofs가 거둔다(1시간 지난 것)."""
    for name in names:
        try:
            proof_file(name).unlink(missing_ok=True)
        except (OSError, RuntimeError, ValueError) as e:  # 열린 파일, PROOF_DIR 틀림, 이름 모양이 아님
            log.error("참여 인증 사진을 지우지 못했다(운영 명령 proofs가 거둔다): %s %s", name, type(e).__name__)


def release_hold(conn, hold_id):
    """이의 결과가 나오면 account objection-result가 두 갈래 모두에서 부른다. 둔 리뷰를 지운다(4-10절)."""
    _drop_reviews(conn, reviews.c.hold_id == hold_id)


def purge_expired(conn):
    """6개월 지난 숨긴 메시지 보관 줄을 지운다(4-10절). account destruction-list가 부른다.
    두 사람 모두에게 없는 대화도 5절 문장대로 지운다. 차단 뒤 상대가 거절한 요청은 되돌리기 때문에 그 자리에서 지우지 않아
    이것이 없으면 계속 남는다(S48에서 넘김, community 11절). 그런 방은 누구도 볼 수 없어 새 신고가 들어오지 않는다.
    지우기를 미룬 리뷰도 5절 문장대로 지운다. 신고한 사람이 탈퇴해 신고가 지워지면 처리 끝남을 적을 일이 없어 남는다(S53 리뷰)."""
    conn.execute(report_holds.delete().where(report_holds.c.expires_at <= clock.now().date()))
    chat._drop_unseen(conn, true())
    _delete_unreported(conn, reviews.c.deleted_at.is_not(None))


def _hold_messages(conn, user_id):
    """그 사람이 쓴 숨긴 메시지와 그 대화의 신고 기록을 대화마다 한 줄로 6개월 둔다(4-10절, 처리방침 제4조).
    방이 남으면 상대에게 '숨긴 메시지'로 계속 보여야 해서 대화의 글·신고 줄은 그대로 두고 옮겨 적기만 한다.
    글마다 종류(`kind`)를 적고, 사진 글은 사진을 base64로 `image`에 둔다. 방이 지워지면 사진 줄도 지워지기 때문이다(v2-1106 11-1절)."""
    from konnect.account.delete import six_months_later  # delete가 이 파일을 가져오므로 위에서 가져오지 못한다

    c, m, p, i = chat_requests.c, chat_messages.c, reports.c, chat_images.c
    wrote = or_(and_(c.from_user == user_id, m.side == "from"), and_(c.to_user == user_id, m.side == "to"))
    # 내가 쓴 글을 숨김과 관계없이 모두 먼저 잠근다. 숨긴 글만 읽으면 그사이 운영팀이 숨긴 글이 보관에서 빠진다(S53 재리뷰)
    conn.execute(select(m.id).join_from(chat_messages, chat_requests).where(wrote).order_by(m.id).with_for_update(of=chat_messages))
    query = select(m.request_id, m.id, m.kind, m.text, m.created_at, i.data).join_from(chat_messages, chat_requests)
    held = {}
    for x in conn.execute(query.outerjoin(chat_images, i.message_id == m.id).where(wrote, m.hidden_at.is_not(None)).order_by(m.id)):
        msg = {"id": x.id, "kind": x.kind, "text": x.text, "at": x.created_at.isoformat()}
        if x.data is not None:
            msg["image"] = base64.b64encode(x.data).decode()
        held.setdefault(x.request_id, []).append(msg)
    if not held:
        return
    found = {rid: [] for rid in held}
    # 신고 사유도 둔다. 신고한 사람이 탈퇴하면 신고 줄이 지워지기 때문이다(v2-1106 11-3절)
    query = select(p.id, p.request_id, p.reporter_id, p.created_at, p.done_at, p.reason, p.detail)
    for x in conn.execute(query.where(p.request_id.in_(list(held))).order_by(p.id)):
        done = x.done_at and x.done_at.isoformat()
        found[x.request_id].append({
            "id": x.id, "reporter_id": x.reporter_id, "created_at": x.created_at.isoformat(), "done_at": done,
            "reason": x.reason, "detail": x.detail,
        })
    email = conn.scalar(select(users.c.email).where(users.c.id == user_id))
    expires = six_months_later(clock.now().astimezone(KST).date())
    rows = [{"data": {"request_id": rid, "messages": msgs, "reports": found[rid]}, "writer_email": email, "expires_at": expires}
            for rid, msgs in held.items()]
    conn.execute(report_holds.insert(), rows)


def _forget_chats(conn, user_id, rooms):
    """`rooms`(그 사람의 방)에서 대기 중·미수락 요청(양쪽 방향)은 상대 쪽도 left로 닫아 두 사람 모두에게서 없앤다(4-10절).
    수락된 방은 내 쪽을 비우고 withdrawn으로 적어 상대에게 '탈퇴한 사용자'로 보인다. 두 사람 모두에게 없는 방은
    4-4절 '지우기'대로 지우고, 처리 전 신고가 있으면 처리 끝남 뒤까지 남긴다(처리방침 제7조 6항, S53 리뷰 10/22 사용자 정함).
    남기는 방도 내 쪽을 비워야 users 줄을 지울 수 있다(S39 리뷰). 글은 쪽(side)만 남는다."""
    c = chat_requests.c
    closed = {"from_state": func.coalesce(c.from_state, "left"), "to_state": func.coalesce(c.to_state, "left")}
    conn.execute(chat_requests.update().where(rooms, c.status != "accepted").values(closed))
    for side in ("from", "to"):
        conn.execute(chat_requests.update().where(c[f"{side}_user"] == user_id).values({f"{side}_user": None, f"{side}_state": "withdrawn"}))
    chat._drop_unseen(conn, rooms)


def _drop_reviews(conn, cond):
    """`cond`의 리뷰를 지운다. 처리 전 신고가 있으면 `deleted_at`만 적고 사람·보관 번호를 비운다(4-3절). 운영팀이 처리 끝남을
    적은 뒤 5절 문장으로 지운다."""
    r = reviews.c
    _delete_unreported(conn, cond)
    conn.execute(reviews.update().where(cond).values(user_id=None, hold_id=None, deleted_at=func.coalesce(r.deleted_at, clock.now())))


def _delete_unreported(conn, cond):
    """`cond`의 리뷰 가운데 처리 전 신고가 없는 것을 지운다. 줄을 FOR UPDATE로 잠근 뒤 신고를 본다. 남의 신고(reports.add,
    리뷰 줄 FOR KEY SHARE)가 그사이 확정돼 처리 전 신고가 있는 리뷰를 지우지 않게 한다(S44에서 넘김)."""
    r = reviews.c
    conn.execute(select(r.id).where(cond).order_by(r.id).with_for_update())
    pending = exists().where(reports.c.review_id == r.id, reports.c.done_at.is_(None))
    conn.execute(reviews.delete().where(cond, ~pending))
