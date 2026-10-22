"""경험 나누기 집계, 응답 정보와 선배 목록(community 명세 4-5·4-6절, 6-11절, server.md S49 ②~·S50)."""

import math
import statistics
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import func, select

from konnect.account.profile import public_profile
from konnect.community import chat, groups
from konnect.community.reviews import _group_ids, _shown
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_messages, chat_requests


def waiting(conn, user_id):
    """답을 기다리는 후배 수(4-6절). 받은 요청 가운데 (대기 중이고 숨기지 않음) 또는
    (수락됐고, 두 사람 모두 방에 있고, 마지막 글이 상대 글이고, 도움이 됐어요가 없음)인 것이다.
    S51의 목록도 같은 조건이다."""
    c, m = chat_requests.c, chat_messages.c
    last = select(m.side).where(m.request_id == c.id).order_by(m.id.desc()).limit(1).scalar_subquery()
    pending = (c.status == "pending") & ~c.silent
    open_ = (c.status == "accepted") & c.from_state.is_(None) & c.to_state.is_(None) & (last == "from") & c.thanked_at.is_(None)
    return conn.scalar(select(func.count()).where(c.to_user == user_id, pending | open_))


def resp(conn, user_ids):
    """{사람 번호: 응답 정보 또는 None}(4-5절). 기간은 시즌과 관계없이 전체다.
    날 수는 답한 대화마다 첫 질문 → 받은 쪽의 숨기지 않은 첫 글(랭킹의 응답과 같다)을 24시간마다 1일로 올림(최소 1)한 것의
    가운데 값이다. 짝수 개면 가운데 두 값의 평균을 올린다(문서에 없어 AI가 정함). 수락률은 대기 중을 빼고, 차단으로 숨긴 요청은
    보낸 쪽에 미수락으로 보이는 24시간 뒤부터 거절로 센다(`chat.status`와 같은 경계). 미수락인데 수락률이 그대로면 차단이 드러난다."""
    c, m = chat_requests.c, chat_messages.c
    first = select(m.request_id, func.min(m.created_at).label("at")).where(m.side == "to", m.hidden_at.is_(None))
    first = first.group_by(m.request_id).subquery()
    answered = select(c.to_user, c.created_at, first.c.at).join(first, first.c.request_id == c.id).where(c.to_user.in_(user_ids))
    days = defaultdict(list)
    for uid, asked, at in conn.execute(answered):
        days[uid].append(max(1, math.ceil((at - asked) / timedelta(days=1))))
    decided = select(c.to_user, func.count().filter(c.status == "accepted"), func.count())
    shown = ~c.silent | (c.created_at <= clock.now() - timedelta(hours=24))
    decided = decided.where(c.to_user.in_(user_ids), shown, c.status != "pending").group_by(c.to_user)
    # 반올림이다(round()는 짝수 쪽이라 12.5가 12다)
    rates = {uid: math.floor(accepted * 100 / n + 0.5) for uid, accepted, n in conn.execute(decided)}
    out = {}
    for uid in user_ids:
        d = math.ceil(statistics.median(days[uid])) if uid in days else None
        out[uid] = None if d is None and uid not in rates else {"days": d, "accept_rate": rates.get(uid)}
    return out


def seniors(conn, viewer, role, program_id):
    """선배에게 질문하기·함께 경험한 사람(6-11절). 보이지 않는 프로그램은 404다(4-2절).
    도움 받은 후배 수는 받은 대화 가운데 주제가 이 묶음이고 도움이 됐어요를 받은 대화 수다(4-5절).
    순서는 그 수가 많은 순, 같으면 먼저 가입한 순이다(3-7절). 건 상태는 재학생(`role`)이 볼 때만 준다."""
    program, rows = _shown(conn, viewer, program_id)
    ids = groups.people(conn, program_id, viewer)
    joined = dict(conn.execute(select(users.c.id, users.c.created_at).where(users.c.id.in_(ids))).all())
    profiles = public_profile(conn, ids)  # joined 뒤에 읽어, 그 사이 탈퇴한 사람은 여기서 빠진다
    c = chat_requests.c
    thanked = select(c.to_user, func.count()).where(c.to_user.in_(ids), c.program_id.in_(_group_ids(conn, program_id)))
    helped = dict(conn.execute(thanked.where(c.thanked_at.is_not(None)).group_by(c.to_user)).all())
    reviewed = {}
    for r in rows:  # 처음 쓴 때가 늦은 순이라 사람마다 가장 최근의 숨기지 않은 리뷰가 남는다
        reviewed.setdefault(r.user_id, r)
    resps = resp(conn, list(profiles))
    items = []
    for uid in sorted(profiles, key=lambda uid: (-helped.get(uid, 0), joined[uid], uid)):
        r = reviewed.get(uid)
        # shortcut: 사람마다 건 상태를 따로 묻는다(4번씩), 한 묶음의 선배가 수십 명을 넘으면 한 번에 묻게 바꾼다
        state, request_id = chat.status(conn, viewer, uid, program_id) if role == "student" else (None, None)
        items.append({
            "person": profiles[uid], "term": r.term if r else None, "resp": resps[uid], "helped": helped.get(uid, 0),
            "review": {"id": r.id, "score": r.score} if r else None, "status": state, "request_id": request_id,
        })
    return {"program": program, "items": items}
