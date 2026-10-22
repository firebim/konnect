"""대화 요청과 건 상태, 채팅 목록(community 명세 4-4절, server.md S45~). 요청 하나가 대화방 하나다.

차단당한 사람이 보낸 요청은 `status='declined'`, `silent`로 넣는다(4-4절). 받는 쪽 목록·집계·알림에서 빠지고
(수락률만 24시간 뒤부터 거절로 센다, 4-5절), 보낸 쪽에는 처음 24시간 대기 중으로 보인다(12절 질문 4).
보내자마자 미수락이면 차단이 드러나기 때문이다.
"""

from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on

from konnect.account.profile import public_profile
from konnect.api.deps import api_error
from konnect.community import groups
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_blocks, chat_messages, chat_requests
from konnect.core.tables.notices import notices
from konnect.notify import alerts
from konnect.programs.query import brief

ANON = {"anon": True}  # 익명으로 온 질문의 보낸 사람(4-1절)


def status(conn, sender, to_user, program_id):
    """건 상태(4-4절): `sender`가 `to_user`에게 `program_id`의 묶음(None이면 기타 질문)으로 보낸 요청.
    (`none`·`pending`·`declined`·`connected`·`blocked`, 연결됐으면 그 방 번호)이고 선배 목록·사람 프로필·칩·채팅이 같이 쓴다."""
    if _blocked(conn, sender, to_user):
        return "blocked", None
    c = chat_requests.c
    query = select(chat_requests).where(c.from_user == sender, c.to_user == to_user, c.from_state.is_(None))
    if program_id is None:
        query = query.where(c.program_id.is_(None))
    else:
        key = groups.keys(conn, [program_id]).get(program_id)
        if key is None:  # 없는 공지
            return "none", None
        query = query.where(c.program_id.in_(select(notices.c.id).where(notices.c.rep_id.in_(groups.reps(conn, [key])[key]))))
    r = conn.execute(query.order_by(c.id.desc()).limit(1)).first()  # 내가 나가지 않은 가장 최근 요청
    if r is None:
        return "none", None
    if r.silent:
        return _seen(r), None
    if r.status == "accepted":
        return ("connected", r.id) if r.to_state is None else ("none", None)  # 상대가 나갔거나 나를 차단해 끝난 방
    return r.status, None


def ask(conn, sender, to_user, program_id, anon, question):
    """대화 요청을 넣고 번호와 보낼 '새 질문' 휴대폰 알림을 준다(6-13절). 받는 사람이 나를 차단했으면 똑같이 넣되
    `silent`로 두고 알림은 None이다. 알림은 경로가 확정 뒤에 push.deliver로 보낸다(server.md S56에서 넘김)."""
    if to_user == sender:
        raise api_error(400, "self")
    # 두 사람 줄을 번호 순으로 잠근다. 같은 사람이 연달아 보내도 한 건이고, 탈퇴와 겹쳐 외래 키 오류(500)가 나지 않으며,
    # A→B와 B→A가 겹쳐도 서로 기다리다 멈추지 않는다. NO KEY UPDATE라 그동안 선배의 로그인 같은 외래 키 검사(KEY SHARE)는 막지 않는다
    query = select(users.c.id, users.c.role).where(users.c.id.in_([sender, to_user])).order_by(users.c.id).with_for_update(key_share=True)
    roles = dict(conn.execute(query).all())
    if sender not in roles:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    if roles[sender] == "alumni":
        raise api_error(403, "alumni_cannot_request")
    if conn.scalar(select(users.c.name).where(users.c.id == sender)) is None:
        # 온보딩 전(이름 없음)에는 받지 않는다. 화면은 온보딩을 마쳐야 쓰고, 알림 제목에 넣을 이름이 없다(10/22 사용자 정함, S56 리뷰)
        raise api_error(403, "onboarding_required")
    if to_user not in roles:
        raise api_error(404, "person_not_found")
    topic = "기타 질문"
    if program_id is not None:
        # 받는 사람의 참여한 활동이고 보내는 사람에게 보이는 묶음만 칩에 있다(3-9절)
        key = groups.keys(conn, [program_id]).get(program_id)
        shown = key is not None and to_user in groups.people(conn, program_id, sender) and groups.names(conn, sender, [key]).get(key)
        if not shown:
            raise api_error(400, "bad_topic")
        # 알림은 선배가 보므로 선배에게 보이는 이름이다(4-2절). 보이는 대표가 없으면(유학생 때 고른 한국어·문화) 보낸 쪽 이름
        topic = (groups.names(conn, to_user, [key]).get(key) or shown)["title"]
    state, _ = status(conn, sender, to_user, program_id)
    if state == "blocked":
        raise api_error(409, "blocked_by_me")
    if state != "none":
        raise api_error(409, "already_requested")

    b = chat_blocks.c
    # 사람 단위 차단은 실명·익명 모두, 익명 방에서 한 차단은 뒤 익명 요청만(12절 질문 3)
    silent = conn.scalar(select(exists().where(b.user_id == to_user, b.blocked_id == sender, ~b.anon_only | anon)))
    now = clock.now()
    row = {"from_user": sender, "to_user": to_user, "program_id": program_id, "anon": anon, "silent": silent, "created_at": now}
    rid = conn.scalar(chat_requests.insert().values(row | {"status": "declined" if silent else "pending"}).returning(chat_requests.c.id))
    conn.execute(chat_messages.insert().values(request_id=rid, side="from", text=question, created_at=now))
    note = None
    if not silent:
        name = "익명 후배" if anon else public_profile(conn, [sender])[sender]["name"]
        note = alerts.request_received(conn, to_user, rid, name, anon, topic, question)
    return rid, note


def _blocked(conn, user_id, other):
    """`user_id`가 `other`를 사람 단위로 차단했는지. 익명 방에서 한 차단은 그 방에만 적용한다(4-4절)."""
    b = chat_blocks.c
    return conn.scalar(select(exists().where(b.user_id == user_id, b.blocked_id == other, ~b.anon_only)))


def listing(conn, user_id):
    """채팅 목록(6-14절): 수락된 방 `rooms`, 받은 대기 중 `received`, 보낸 대기 중·미수락 `sent`. 묶음마다 마지막 글이 최근인 순이다.
    화면이 주기적으로 묻는다(4-11절). 사용자가 수천 명이 되면 SSE나 WebSocket으로 바꾼다."""
    c, m = chat_requests.c, chat_messages.c
    # 거절한 받은 요청은 어디에도 없다(3-10절)
    rows = conn.execute(select(chat_requests).where(_mine(user_id), or_(c.status != "declined", c.from_user == user_id))).all()
    ids = [r.id for r in rows]
    query = select(chat_messages).where(m.request_id.in_(ids)).ext(distinct_on(m.request_id)).order_by(m.request_id, m.id.desc())
    last = {x.request_id: x for x in conn.execute(query)}
    # 글이 모두 지워진 방(운영팀이 지운 글 5절, 탈퇴한 사람의 숨긴 글 4-10절)은 요청 시각의 숨긴 빈 글로 보인다(AI가 정함)
    for r in rows:
        last.setdefault(r.id, SimpleNamespace(id=0, side=None, text="", hidden_at=r.created_at, created_at=r.created_at))
    # 안 읽은 수는 내 읽은 위치 뒤의 상대 글 수다(4-4절 '읽음')
    peer_side = case((c.from_user == user_id, "to"), else_="from")
    read = case((c.from_user == user_id, c.from_read_id), else_=c.to_read_id)
    query = (
        select(m.request_id, func.count())
        .join_from(chat_messages, chat_requests)
        .where(m.request_id.in_(ids), m.side == peer_side, m.id > func.coalesce(read, 0))
        .group_by(m.request_id)
    )
    unread = dict(conn.execute(query).all())
    people = _people(conn, user_id, rows)
    topics = _topics(conn, user_id, {r.program_id for r in rows} - {None})

    out = {"rooms": [], "received": [], "sent": []}
    for r in sorted(rows, key=lambda r: (last[r.id].created_at, last[r.id].id), reverse=True):
        asker, peer, state = _peer(r, user_id)
        x = last[r.id]
        item = {
            "id": r.id,
            "asker": asker,
            "peer": people[r.id],
            "program": topics.get(r.program_id),
            "last": {"text": _text(x), "mine": x.side == ("from" if asker else "to"), "hidden": x.hidden_at is not None,
                     "at": x.created_at.astimezone(clock.KST)},
            "unread": unread.get(r.id, 0),
            # 상대가 나갔거나 나를 차단했으면 '나감'이다. 차단을 드러내지 않는다(3-11절)
            "ended": "withdrawn" if peer is None else "left" if state else None,
        }
        if r.status == "accepted":
            out["rooms"].append(item)
        elif asker:
            out["sent"].append(item | {"status": _seen(r)})
        else:
            out["received"].append(item)
    return out


def chat_alert_items(conn, user_id, msg_ids):
    """알림함의 대화 셋(8-2절, notify가 부른다): 나에게 온 수락 대기 중 `asks`, 내가 보낸 요청 가운데 수락된 `accepted`,
    `msg_ids` 가운데 지금 낄 수 있는 방의 상대 글 `messages`. 이름은 익명 규칙(4-1절)을 지키고 탈퇴한 사람은 '탈퇴한 사용자'다.
    notify는 대화 테이블을 직접 읽지 않는다."""
    c, m = chat_requests.c, chat_messages.c
    is_ask = and_(c.to_user == user_id, c.status == "pending")
    is_accepted = and_(c.from_user == user_id, c.status == "accepted")
    has_msg = c.id.in_(select(m.request_id).where(m.id.in_(msg_ids)))
    rows = conn.execute(select(chat_requests).where(_mine(user_id), or_(is_ask, is_accepted, has_msg)).order_by(c.id)).all()
    by_id = {r.id: r for r in rows}
    asks = [r for r in rows if r.to_user == user_id and r.status == "pending"]
    query = select(chat_messages).where(m.request_id.in_([r.id for r in asks])).ext(distinct_on(m.request_id)).order_by(m.request_id, m.id)
    first = {x.request_id: x for x in conn.execute(query)}  # 첫 질문
    msgs = conn.execute(select(chat_messages).where(m.id.in_(msg_ids), m.request_id.in_(list(by_id))).order_by(m.id)).all()
    people = _people(conn, user_id, rows)
    name = {i: alerts.WITHDRAWN if p is None else "익명 후배" if p is ANON else p["name"] for i, p in people.items()}
    topics = _topics(conn, user_id, {r.program_id for r in rows} - {None})
    topic = {r.id: t["title"] if (t := topics.get(r.program_id)) else "기타 질문" for r in rows}

    out = {"asks": [], "accepted": [], "messages": []}
    for r in asks:
        text = _text(x) if (x := first.get(r.id)) else ""  # 운영팀이 첫 질문을 지웠으면 빈 값(5절)
        out["asks"].append({"request_id": r.id, "name": name[r.id], "topic": topic[r.id], "text": text, "at": r.created_at.astimezone(clock.KST)})
    for r in rows:
        if r.from_user == user_id and r.status == "accepted":
            out["accepted"].append({"request_id": r.id, "name": name[r.id], "topic": topic[r.id], "at": r.decided_at.astimezone(clock.KST)})
    for x in msgs:
        r = by_id[x.request_id]
        asker = r.from_user == user_id
        if x.side == ("from" if asker else "to"):  # 내가 쓴 글
            continue
        read = r.from_read_id if asker else r.to_read_id
        out["messages"].append({
            "msg_id": x.id, "request_id": r.id, "name": name[r.id], "from_senior": x.side == "to", "text": _text(x),
            "at": x.created_at.astimezone(clock.KST), "read": read is not None and read >= x.id,
        })
    return out


def _mine(user_id):
    """`user_id`가 낄 수 있는 방: 내가 나가거나 차단하지 않았고, 받은 쪽이면 차단으로 숨긴 요청이 아니다(4-4절)."""
    c = chat_requests.c
    return or_(and_(c.from_user == user_id, c.from_state.is_(None)), and_(c.to_user == user_id, c.to_state.is_(None), ~c.silent))


def _peer(r, user_id):
    """(내가 보낸 요청인지, 상대 번호, 상대 쪽 state). 상대가 탈퇴했으면 번호가 빈 값이다(4-10절)."""
    return (True, r.to_user, r.to_state) if r.from_user == user_id else (False, r.from_user, r.from_state)


def _people(conn, user_id, rows):
    """{대화 번호: 상대 사람 칸}(6-1절). 탈퇴한 상대는 None이고, 익명으로 온 질문의 보낸 사람은 ANON이며 읽지도 않는다(4-1절)."""
    peers = {}
    for r in rows:
        asker, peer, _ = _peer(r, user_id)
        peers[r.id] = ANON if peer is not None and r.anon and not asker else peer
    shown = public_profile(conn, [p for p in peers.values() if isinstance(p, int)])
    return {i: p if p is ANON else shown.get(p) for i, p in peers.items()}


def _topics(conn, viewer, ids):
    """{프로그램 식별자: 보일 프로그램(`brief` 줄)}. 묶음의 이름(4-2절)이고, 보는 사람에게 보이는 대표가 없으면
    (유학생 때 받은 한국어·문화 질문) 적힌 공지의 지금 대표다(AI가 정함). 화면에서 뺀 공지뿐이면 None이다."""
    key = groups.keys(conn, ids)
    named = groups.names(conn, viewer, set(key.values()))
    return {i: named.get(key.get(i)) or (brief(conn, [i]) or [None])[0] for i in ids}


def _seen(r):
    """보낸 쪽에 보이는 요청 상태. 차단으로 숨긴 요청은 처음 24시간 대기 중, 그 뒤 미수락이다(12절 질문 4)."""
    if r.silent:
        return "pending" if clock.now() < r.created_at + timedelta(hours=24) else "declined"
    return r.status


def _text(x):
    """글. 운영팀이 숨긴 글은 빈 값이다(6-15절)."""
    return "" if x.hidden_at else x.text
