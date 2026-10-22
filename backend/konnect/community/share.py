"""경험 나누기 집계, 응답 정보, 선배 목록과 사람 프로필(community 명세 4-5·4-6절, 6-11·6-12절, server.md S49 ②~·S50)."""

import math
import statistics
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import exists, func, select

from konnect.account.profile import public_profile
from konnect.api.deps import api_error
from konnect.community import chat, groups
from konnect.community.reviews import _group_ids, _shown
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_messages, chat_requests, reviews
from konnect.programs.query import visible_ids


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


def openable(conn, viewer, user_id):
    """`viewer`가 `user_id`의 사람 프로필을 열 수 있는지(6-12절): 보는 사람에게 보이는 프로그램의 선배 목록(보이는 묶음의 참여한 활동이
    있다. 리뷰를 쓴 사람은 숨긴 리뷰여도 여기 든다, 4-2절), 보는 사람의 이번 시즌 랭킹 화면(그 사람 신분 탭의 자리 10번째까지),
    내가 보낸 대화 요청(익명·나간 방·숨긴 요청 포함)의 받는 사람. 나 자신과 그 밖은 아니다.
    번호를 바꿔 가며 다른 이용자를 모으지 못하게 한다. 대화 요청(`chat.ask`)도 같은 제한이다(server.md S45에서 넘김)."""
    from konnect.community import rank  # rank가 이 파일을 가져오므로 위에서 가져오지 못한다

    if user_id == viewer:
        return False
    c = chat_requests.c
    if conn.scalar(select(exists().where(c.from_user == viewer, c.to_user == user_id))) or groups.activities(conn, user_id, viewer):
        return True
    role = conn.scalar(select(users.c.role).where(users.c.id == user_id))
    # 1점 이상 전원이 아니라 화면에 나오는 자리만이다. 화면 밖 사람을 번호로 모으지 못하게(10/22 사용자 결정, S50 ② 보안 리뷰)
    return role is not None and user_id in [uid for uid, *_ in rank._table(conn, role, viewer, clock.now())[:10]]


def profile(conn, viewer, role, user_id, program_id, request_id):
    """사람 프로필(6-12절). `role`은 보는 사람의 신분이다. 열 수 없는 사람은 404다.
    버튼과 `connected`는 연 곳의 건 상태다(3-8절). `request_id`는 내가 보낸 그 사람의 방일 때 그 방 주제의 건으로, `program_id`는
    나에게 보이는 프로그램일 때만 쓰고(둘 다 오면 `request_id`, AI가 정함), 그 밖에는 랭킹에서 연 것처럼 답한다.
    익명 질문을 받은 사람이 그 방 번호에 번호를 바꿔 넣어도 답이 달라지지 않게 하려는 것이다."""
    from konnect.community import rank  # rank가 이 파일을 가져오므로 위에서 가져오지 못한다

    found = public_profile(conn, [user_id]).get(user_id)  # 먼저 읽어, 그 사이 탈퇴한 사람은 여기서 404다
    if found is None or not openable(conn, viewer, user_id):
        raise api_error(404, "person_not_found")
    student_items = ("reviews", "helpful", "satisfied")
    counts = rank.stats(conn, found["role"], clock.now()).get(user_id)
    counts = counts or dict.fromkeys(rank.POINTS if found["role"] == "alumni" else student_items, 0)
    programs = [a["program"] for a in groups.activities(conn, user_id, viewer)]

    r = reviews.c
    query = select(reviews).where(r.user_id == user_id, r.hidden_at.is_(None), r.deleted_at.is_(None))
    rows = conn.execute(query.order_by(r.created_at.desc(), r.id.desc())).all()
    key = groups.keys(conn, [x.program_id for x in rows])
    shown = groups.names(conn, viewer, set(key.values()))
    recent = [
        {"id": x.id, "program_title": shown[key[x.program_id]]["title"], "score": x.score, "body": x.body}
        for x in rows
        if key[x.program_id] in shown
    ][:2]

    c = chat_requests.c
    room = None
    if request_id is not None:
        room = conn.execute(select(c.program_id).where(c.id == request_id, c.from_user == viewer, c.to_user == user_id)).first()
    if room is not None:
        state, rid = chat.status(conn, viewer, user_id, room.program_id)
    elif program_id is not None and visible_ids(conn, viewer, [program_id]):
        state, rid = chat.status(conn, viewer, user_id, program_id)
    else:  # 랭킹에서 연 것: 연결됐어도 '대화 요청'이고, 고를 활동이 하나도 남지 않았으면 잠근다(3-8절)
        states = {t["status"] for t in _topics(conn, viewer, user_id, programs)}
        state, rid = ("blocked" if "blocked" in states else "none" if "none" in states else "request_locked"), None
    kind = {"none": "request", "connected": "chat"}.get(state, state) if role == "student" else "none"
    return {
        "person": found, "career_line": found["career_line"], "resp": resp(conn, [user_id])[user_id],
        "stats": counts, "score": rank.score(counts), "activities": programs, "recent_reviews": recent,
        "connected": state == "connected", "button": {"kind": kind, "request_id": rid if kind == "chat" else None},
    }


def topics(conn, viewer, user_id):
    """대화 요청 창의 칩(6-12절). 열 수 없는 사람은 404다."""
    if not openable(conn, viewer, user_id):
        raise api_error(404, "person_not_found")
    return _topics(conn, viewer, user_id, [a["program"] for a in groups.activities(conn, user_id, viewer)])


def _topics(conn, viewer, user_id, programs):
    """보는 사람에게 보이는 참여한 활동과 기타 질문마다 건 상태. `none`인 것만 고를 수 있다."""
    items = [{"program_id": p["id"], "title": p["title"]} for p in programs] + [{"program_id": None, "title": "기타 질문"}]
    # shortcut: 칩마다 건 상태를 따로 묻는다(seniors와 같다), 참여한 활동이 수십 개를 넘으면 한 번에 묻게 바꾼다
    return [t | {"status": chat.status(conn, viewer, user_id, t["program_id"])[0]} for t in items]
