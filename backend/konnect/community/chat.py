"""대화 요청과 건 상태, 채팅 목록과 대화방(community 명세 4-4절, server.md S45~). 요청 하나가 대화방 하나다.

차단당한 사람이 보낸 요청은 `status='declined'`, `silent`로 넣는다(4-4절). 받는 쪽 목록·집계·알림에서 빠지고
(수락률만 24시간 뒤부터 거절로 센다, 4-5절), 보낸 쪽에는 처음 24시간 대기 중으로 보인다(12절 질문 4).
보내자마자 미수락이면 차단이 드러나기 때문이다.
"""

import re
from datetime import datetime, time, timedelta
from types import SimpleNamespace

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on

from konnect.account.profile import public_profile
from konnect.api.deps import api_error
from konnect.community import board, groups
from konnect.community.reports import add as add_report
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import board_posts, chat_blocks, chat_images, chat_messages, chat_requests, reports
from konnect.core.tables.notices import notices
from konnect.notify import alerts
from konnect.programs.query import brief

ANON = {"anon": True}  # 익명으로 온 질문의 보낸 사람(4-1절)
UNDO = timedelta(seconds=60)  # 거절을 되돌릴 수 있는 시간(4-4절 '거절'). 화면의 '되돌리기'는 4초다
# 링크 글은 http://나 https://로 시작하는 공백·줄바꿈 없는 한 줄 주소, 500자까지다. 서버는 주소를 열어 보지 않는다(v2-1106 11-2절)
LINK = re.compile(r"https?://\S+")
LINK_MAX = 500
DAILY_IMAGES = 30  # 한 사람이 하루(한국 날짜)에 보내는 사진 수(11-2절)
PUSH = {"image": "사진을 보냈어요", "link": "링크를 보냈어요"}  # 사진·링크 글의 휴대폰 알림 본문(11-2절)
PREVIEW = {"image": "사진", "link": "링크"}  # 알림함 새 메시지의 사진·링크 글(v2 `msgPreview`)
# 방 줄 잠금 세기(with_for_update 인자). 지우기만 막기, 칸 바꾸기, 지우기
LOCKS = {"key share": {"read": True, "key_share": True}, "no key update": {"key_share": True}, "update": {}}


def status(conn, sender, to_user, program_id, board_post_id=None):
    """건 상태(4-4절): `sender`가 `to_user`에게 `program_id`의 묶음이나 `board_post_id`의 채용 글(둘 다 None이면 기타 질문)로 보낸 요청.
    (`none`·`pending`·`declined`·`connected`·`blocked`, 연결됐으면 그 방 번호)이고 선배 목록·사람 프로필·칩·채팅이 같이 쓴다.
    채용 문의는 글마다 따로인 건이다. 같은 사람의 기타 질문과 섞지 않는다(v2-1106 3-6절)."""
    if _blocked(conn, sender, to_user):
        return "blocked", None
    c = chat_requests.c
    query = select(chat_requests).where(c.from_user == sender, c.to_user == to_user, c.from_state.is_(None))
    if board_post_id is not None:
        query = query.where(c.board_post_id == board_post_id)
    elif program_id is None:
        query = query.where(c.program_id.is_(None), c.board_post_id.is_(None))
    else:
        key = groups.keys(conn, [program_id]).get(program_id)
        if key is None:  # 없는 공지
            return "none", None
        query = query.where(c.program_id.in_(select(notices.c.id).where(notices.c.rep_id.in_(groups.reps(conn, [key])[key]))))
    return _state(conn.execute(query.order_by(c.id.desc()).limit(1)).first())  # 내가 나가지 않은 가장 최근 요청


def post_requests(conn, sender, post_ids):
    """{글 번호: 그 글에 내가 보낸 가장 최근 요청 `{"id", "status"}`}(v2-1106 4절 Board 글의 `request`). 상태는 보낸 쪽에 보이는 것이다.
    건 상태가 `none`이라 다시 문의할 수 있으면(내가 나갔거나 상대가 끝낸 방) 빠진다(AI가 정함). 내가 글쓴이를 차단했으면
    그 사람과의 실명 방이 모두 닫혀(block) 빠지고, 문의하면 409 `blocked_by_me`다."""
    c = chat_requests.c
    query = select(chat_requests).where(c.from_user == sender, c.from_state.is_(None), c.board_post_id.in_(post_ids))
    out = {}
    for r in conn.execute(query.ext(distinct_on(c.board_post_id)).order_by(c.board_post_id, c.id.desc())):
        state, _ = _state(r)
        if state != "none":
            out[r.board_post_id] = {"id": r.id, "status": "accepted" if state == "connected" else state}
    return out


def _state(r):
    """내가 나가지 않은 가장 최근 요청 `r`(없으면 None)의 건 상태와, 연결됐으면 그 방 번호(status)."""
    if r is None:
        return "none", None
    if r.silent:
        return _seen(r), None
    if r.status == "accepted":
        return ("connected", r.id) if r.to_state is None else ("none", None)  # 상대가 나갔거나 나를 차단해 끝난 방
    return r.status, None


def ask(conn, sender, to_user, program_id, anon, question, board_post_id=None):
    """대화 요청을 넣고 번호와 보낼 '새 질문' 휴대폰 알림을 준다(6-13절). 받는 사람이 나를 차단했으면 똑같이 넣되
    `silent`로 두고 알림은 None이다. 알림은 경로가 확정 뒤에 push.deliver로 보낸다(server.md S56에서 넘김).
    신분은 보지 않는다. 누구나 누구에게나(나 자신만 빼고) 보낸다(v2-1106 3-6절, 2026-11-02 개발자 결정).
    `board_post_id`가 있으면 그 채용 글을 올린 사람에게 보내는 채용 문의다(3-6절)."""
    if to_user == sender:
        raise api_error(400, "self")
    if board_post_id is not None and (program_id is not None or anon):  # 채용 문의는 공지 주제가 없고 익명이 아니다
        raise api_error(400, "bad_topic")
    # 두 사람 줄을 번호 순으로 잠근다. 같은 사람이 연달아 보내도 한 건이고, 탈퇴와 겹쳐 외래 키 오류(500)가 나지 않으며,
    # A→B와 B→A가 겹쳐도 서로 기다리다 멈추지 않는다. NO KEY UPDATE라 그동안 선배의 로그인 같은 외래 키 검사(KEY SHARE)는 막지 않는다
    query = select(users.c.id).where(users.c.id.in_([sender, to_user])).order_by(users.c.id).with_for_update(key_share=True)
    found = set(conn.scalars(query).all())
    if sender not in found:  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    if conn.scalar(select(users.c.name).where(users.c.id == sender)) is None:
        # 온보딩 전(이름 없음)에는 받지 않는다. 화면은 온보딩을 마쳐야 쓰고, 알림 제목에 넣을 이름이 없다(10/22 사용자 정함, S56 리뷰)
        raise api_error(403, "onboarding_required")
    from konnect.community.share import openable  # share가 이 파일을 가져오므로 위에서 가져오지 못한다

    topic = "기타 질문"
    if board_post_id is not None:
        # 채용 문의는 보내는 사람이 볼 수 있는 채용 글의 글쓴이에게만 간다. 글에 글쓴이가 보이므로 사람 프로필을 열 수 있는지는 보지 않는다
        topic = _job_topic(conn, sender, to_user, board_post_id)
    elif to_user not in found or not openable(conn, sender, to_user):
        # 사람 프로필을 열 수 있는 사람에게만 보낸다. 번호를 바꿔 가며 201·404로 가입자를 알아내지 못하게 한다(6-12절, server.md S45에서 넘김)
        raise api_error(404, "person_not_found")
    if program_id is not None:
        # 받는 사람의 참여한 활동이고 보내는 사람에게 보이는 묶음만 칩에 있다(3-9절)
        key = groups.keys(conn, [program_id]).get(program_id)
        shown = key is not None and to_user in groups.people(conn, program_id, sender) and groups.names(conn, sender, [key]).get(key)
        if not shown:
            raise api_error(400, "bad_topic")
        # 알림은 선배가 보므로 선배에게 보이는 이름이다(4-2절). 보이는 대표가 없으면(유학생 때 고른 한국어·문화) 보낸 쪽 이름
        topic = (groups.names(conn, to_user, [key]).get(key) or shown)["title"]
    state, _ = status(conn, sender, to_user, program_id, board_post_id)
    if state == "blocked":
        raise api_error(409, "blocked_by_me")
    if state != "none":
        raise api_error(409, "already_requested")

    b = chat_blocks.c
    # 사람 단위 차단은 실명·익명 모두, 익명 방에서 한 차단은 뒤 익명 요청만(12절 질문 3)
    silent = conn.scalar(select(exists().where(b.user_id == to_user, b.blocked_id == sender, ~b.anon_only | anon)))
    now = clock.now()
    row = {"from_user": sender, "to_user": to_user, "program_id": program_id, "board_post_id": board_post_id, "anon": anon,
           "silent": silent, "created_at": now}
    rid = conn.scalar(chat_requests.insert().values(row | {"status": "declined" if silent else "pending"}).returning(chat_requests.c.id))
    conn.execute(chat_messages.insert().values(request_id=rid, side="from", text=question, created_at=now))
    note = None
    if not silent:
        name = "익명 후배" if anon else public_profile(conn, [sender])[sender]["name"]
        note = alerts.request_received(conn, to_user, rid, name, anon, topic, question)
    return rid, note


def _job_topic(conn, sender, to_user, post_id):
    """채용 문의의 알림 주제 '채용 · {제목}'(v2 `topic`). 보내는 사람이 볼 수 있는 채용 글이 아니면 404 `post_not_found`,
    내 글이면 400 `self`, 받는 사람이 글쓴이가 아니면 400 `bad_topic`이다(3-6절). 볼 수 없는 글의 글쓴이가 드러나지 않게
    볼 수 있는지를 먼저 본다. 받는 사람 줄을 잠근 뒤라 글쓴이의 탈퇴로 글이 함께 지워지는 일은 기다린다."""
    p = board_posts.c
    role = conn.scalar(select(users.c.role).where(users.c.id == sender))
    post = conn.execute(select(p.author_id, p.title).where(p.id == post_id, p.cat == "job", board.visible(role))).first()
    if post is None:
        raise api_error(404, "post_not_found")
    if post.author_id == sender:
        raise api_error(400, "self")
    if post.author_id != to_user:
        raise api_error(400, "bad_topic")
    return f"채용 · {post.title}"


def _blocked(conn, user_id, other):
    """`user_id`가 `other`를 사람 단위로 차단했는지. 익명 방에서 한 차단은 그 방에만 적용한다(4-4절)."""
    b = chat_blocks.c
    return conn.scalar(select(exists().where(b.user_id == user_id, b.blocked_id == other, ~b.anon_only)))


def _list_at(r, x):
    """목록 줄의 시각(`x`는 마지막 글). 수락은 글을 만들지 않으므로 수락 뒤 글이 없으면 수락 시각이다(2026-11-06 사용자 의견)."""
    return max(x.created_at, r.decided_at) if r.status == "accepted" and r.decided_at else x.created_at


def listing(conn, user_id):
    """채팅 목록(6-14절): 수락된 방 `rooms`, 받은 대기 중 `received`, 보낸 대기 중·미수락 `sent`. 묶음마다 `_list_at`이 최근인 순이다.
    화면이 주기적으로 묻는다(4-11절). 사용자가 수천 명이 되면 SSE나 WebSocket으로 바꾼다."""
    c, m = chat_requests.c, chat_messages.c
    # 거절한 받은 요청은 어디에도 없다(3-10절)
    rows = conn.execute(select(chat_requests).where(_mine(user_id), or_(c.status != "declined", c.from_user == user_id))).all()
    ids = [r.id for r in rows]
    query = select(chat_messages).where(m.request_id.in_(ids)).ext(distinct_on(m.request_id)).order_by(m.request_id, m.id.desc())
    last = {x.request_id: x for x in conn.execute(query)}
    # 글이 모두 지워진 방(운영팀이 지운 글 5절)은 요청 시각의 숨긴 빈 글로 보인다(AI가 정함)
    for r in rows:
        last.setdefault(r.id, SimpleNamespace(id=0, side=None, kind="text", text="", hidden_at=r.created_at, created_at=r.created_at))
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
    posts = _board_posts(conn, user_id, {r.board_post_id for r in rows} - {None})

    out = {"rooms": [], "received": [], "sent": []}
    for r in sorted(rows, key=lambda r: (_list_at(r, last[r.id]), last[r.id].id), reverse=True):
        asker, peer, state = _peer(r, user_id)
        x = last[r.id]
        item = {
            "id": r.id,
            "asker": asker,
            "peer": people[r.id],
            "program": topics.get(r.program_id),
            "board_post": posts.get(r.board_post_id),
            "last": {"text": _text(x), "mine": x.side == ("from" if asker else "to"), "hidden": x.hidden_at is not None,
                     "at": _list_at(r, x).astimezone(clock.KST)},
            "last_kind": x.kind,  # 화면이 사진이면 '사진', 링크면 '링크'로 보인다(v2 `msgPreview`, 11-2절)
            "unread": unread.get(r.id, 0),
            "ended": _ended(r, peer, state),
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
    posts = _board_posts(conn, user_id, {r.board_post_id for r in rows} - {None})
    topic = {r.id: _topic_text(r, topics, posts) for r in rows}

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
            "msg_id": x.id, "request_id": r.id, "name": name[r.id], "from_senior": x.side == "to",
            "text": "" if x.hidden_at else PREVIEW.get(x.kind, x.text),
            "at": x.created_at.astimezone(clock.KST), "read": read is not None and read >= x.id,
        })
    return out


def room(conn, user_id, rid, after=None):
    """대화방(6-15절). `after`를 주면 그 번호 뒤 글만 담고 나머지 칸은 늘 준다. 받을 때마다 내 읽은 위치를 옮긴다(4-4절 '읽음').
    화면이 3초마다 묻는다(4-11절). 사용자가 수천 명이 되면 SSE나 WebSocket으로 바꾼다."""
    _lock_people(conn, user_id, [user_id])
    # 방 줄은 지우기만 막는다. 두 쪽이 다 나가 방을 지우는 나가기(FOR UPDATE, 보는 중 줄도 연쇄로 지운다)와 겹쳐도
    # 둘 다 방 줄 → 보는 중 줄 순서라 교착이 나지 않고, 보는 중 줄이 지워진 방을 가리켜 500이 나지 않는다(S47)
    r = _room_row(conn, user_id, rid, lock="key share")
    # 보는 중을 다른 쓰기보다 먼저 적는다. 방 줄을 바꾸려고 잡은 채 부르면 순서가 엇갈려 교착이 날 수 있다(S46 'S56에서 넘김')
    alerts.chat_viewing(conn, user_id, rid)
    return _view(conn, user_id, r, after)


def _view(conn, user_id, r, after=None):
    """대화방 모양(6-15절). 준 글까지 내 읽은 위치를 옮긴다(4-4절 '읽음')."""
    rid = r.id
    c, m = chat_requests.c, chat_messages.c
    query = select(chat_messages).where(m.request_id == rid, m.id > (after or 0)).order_by(m.id)
    msgs = conn.execute(query).all()
    asker, peer, state = _peer(r, user_id)
    if msgs:
        read = c.from_read_id if asker else c.to_read_id
        # 두 요청이 겹쳐도 읽은 위치가 뒤로 가지 않는다
        conn.execute(chat_requests.update().where(c.id == rid).values({read: func.greatest(func.coalesce(read, 0), msgs[-1].id)}))
    ended = _ended(r, peer, state)
    return {
        "id": rid,
        "asker": asker,
        "status": _seen(r),
        "anon": r.anon,
        "peer": _people(conn, user_id, [r])[rid],
        "program": _topics(conn, user_id, {r.program_id})[r.program_id] if r.program_id else None,
        "board_post": _board_posts(conn, user_id, {r.board_post_id} - {None}).get(r.board_post_id),
        "ended": ended,
        "thanked": r.thanked_at is not None,
        "can_thank": asker and _can_thank(conn, r),
        "messages": [_message(x, asker) for x in msgs],
    }


def accept(conn, user_id, rid):
    """받은 요청을 수락한다(6-17절). (대화방, 보낸 후배에게 보낼 '대화 요청 수락' 휴대폰 알림)을 준다.
    알림은 경로가 확정 뒤에 push.deliver로 보낸다(S47 'S56에서 넘김'). 방 줄을 잡은 채라 보는 중(chat_viewing)은
    부르지 않는다(S47 'S46에서 넘김'). 화면이 3초 뒤 새 글을 물을 때 적힌다."""
    r = _received(conn, user_id, rid)
    if r.status != "pending":
        raise api_error(409, "not_pending")
    # decided_at은 알림함의 '수락' 시각이다(chat_alert_items)
    query = chat_requests.update().where(chat_requests.c.id == rid).values(status="accepted", decided_at=clock.now())
    r = conn.execute(query.returning(chat_requests)).one()
    if r.from_state:  # 보낸 쪽이 나를 차단해 닫은 요청이다. 나에게는 나간 방으로 보이고 알리지 않는다(block)
        return _view(conn, user_id, r), None
    name = public_profile(conn, [user_id])[user_id]["name"]
    # 알림은 후배가 보므로 후배에게 보이는 이름이다(chat_alert_items와 같다)
    topics, posts = _topics(conn, r.from_user, {r.program_id} - {None}), _board_posts(conn, r.from_user, {r.board_post_id} - {None})
    topic = _topic_text(r, topics, posts)
    return _view(conn, user_id, r), alerts.request_accepted(conn, r.from_user, rid, name, topic)


def decline(conn, user_id, rid):
    """받은 요청을 거절한다(4-4절 '거절'). 보낸 쪽에는 미수락으로 보이고 알림은 만들지 않는다."""
    r = _received(conn, user_id, rid)
    if r.status != "pending":
        raise api_error(409, "not_pending")
    _set(conn, rid, status="declined", decided_at=clock.now())


def undo_decline(conn, user_id, rid):
    """거절한 지 60초 안이면 대기 중으로 되돌린다(4-4절 '거절'). 이미 대기 중이면 그대로 둔다(두 번 누름, AI가 정함).
    그새 보낸 사람을 사람 단위로 차단했으면 실명 요청은 되돌리지 않는다. 차단한 사람과의 실명 방이 다시 열린다(S48 리뷰)."""
    r = _received(conn, user_id, rid)
    if r.status == "pending":
        return
    if r.status != "declined" or clock.now() >= r.decided_at + UNDO or (not r.anon and _blocked(conn, user_id, r.from_user)):
        raise api_error(409, "too_late")
    _set(conn, rid, status="pending", decided_at=None)


def thank(conn, user_id, rid):
    """도움이 됐어요(4-4절): 보낸 쪽만(받은 쪽은 404), 대화마다 한 번이고 되돌릴 수 없다. 누를 수 없으면 409 `cannot_thank`."""
    # 상대의 글·나가기와 줄을 세운다. 그새 끝났거나 두 번 누른 것은 아래에서 409다
    r = _room_row(conn, user_id, rid, lock="no key update")
    if r.from_user != user_id:
        raise api_error(404, "room_not_found")
    if not _can_thank(conn, r):
        raise api_error(409, "cannot_thank")
    _set(conn, rid, thanked_at=clock.now())


def leave(conn, user_id, rid):
    """대화방을 나간다(4-4절 '나가기'). 수락된 방만 된다. 나간 쪽 `*_state`를 `left`로 적고, 두 쪽이 다 차면 방과 글을
    그 자리에서 지운다. 처리 전 신고가 있으면 두었다가 운영팀이 처리 끝남을 적은 뒤 5절 문장으로 지운다(DEC-208)."""
    # 지울 수 있어 FOR UPDATE로 잠근다. 신고(reports.add)는 이 줄을 FOR KEY SHARE로 잡고 넣으므로 잠근 뒤 본 처리 전 신고가 전부다
    r = _room_row(conn, user_id, rid, lock="update")
    if r.status != "accepted":
        # 대기 중·미수락(차단으로 숨긴 요청 포함)은 나갈 수 없다. 나갈 수 있으면 차단당한 사람이 나가고 다시 요청하기를
        # 되풀이해 선배의 수락률을 깎는다(S47 'S50 보안 재리뷰에서 넘김')
        raise api_error(409, "not_allowed")
    asker, _, state = _peer(r, user_id)
    _set(conn, rid, **{"from_state" if asker else "to_state": "left"})
    p = reports.c
    if state and not conn.scalar(select(exists().where(p.request_id == rid, p.done_at.is_(None)))):
        # 글·보는 중·새 메시지 알림 줄은 외래 키로 함께 지워진다. 그 대화의 수락·첫 답·도움이 됐어요도 사라져
        # 점수·응답 정보가 준다(community 11절, 10/22 사용자 정함)
        conn.execute(chat_requests.delete().where(chat_requests.c.id == rid))


def block(conn, user_id, rid):
    """대화방에서 차단한다(4-4절 '차단'). 수락됐고 끝나지 않은 방만 된다(끝난 방은 메뉴에 차단이 없다, DIFF-046).
    익명으로 온 질문의 방이면 그 방만, 아니면 사람 단위로 두 사람 사이의 실명 방(과 누른 방)을 내 쪽에서 닫는다.
    상대가 보낸 실명 대기 중 요청은 숨긴 요청으로 바꾸고, 상대가 보낸 미수락·내가 보낸 요청의 상대 쪽·익명 요청과 방은 그대로 둔다.
    지우거나 상태를 되돌리면 상대 화면에서 요청이 사라지거나 바뀌어 차단이 드러난다(S48, 10/22 사용자 정함)."""
    _, peer, _ = _peer(_room_row(conn, user_id, rid), user_id)
    # 두 사람 줄 → 방 줄 순서로 잠근다. ask와 같은 세기라 그새 온 요청은 이 차단을 보고 숨긴 요청으로 들어가거나,
    # 먼저 확정돼 아래에서 바뀐다(S45 리뷰). 신고(users 줄 → 방 줄)와도 순서가 같다
    query = select(users.c.id).where(users.c.id.in_([user_id, peer])).order_by(users.c.id).with_for_update(key_share=True)
    if user_id not in conn.scalars(query).all():
        raise api_error(401, "not_logged_in")
    r = _room_row(conn, user_id, rid, lock="update")
    asker, peer, state = _peer(r, user_id)
    if r.status != "accepted" or state or peer is None:
        raise api_error(409, "not_allowed")
    anon_only = r.anon and not asker
    conn.execute(chat_blocks.insert().values(user_id=user_id, blocked_id=peer, anon_only=anon_only, created_at=clock.now()))
    c = chat_requests.c
    between = or_(and_(c.from_user == user_id, c.to_user == peer), and_(c.from_user == peer, c.to_user == user_id))
    # 지울 수 있어 FOR UPDATE로 잠근다(leave와 같다). 번호 순이라 같은 방들을 잠그는 다른 차단과 엇갈리지 않는다
    query = select(c.id).where(c.id == rid if anon_only else or_(c.id == rid, and_(between, ~c.anon))).order_by(c.id)
    ids = c.id.in_(conn.scalars(query.with_for_update()).all())
    conn.execute(chat_requests.update().where(ids, c.from_user == user_id, c.from_state.is_(None)).values(from_state="blocked"))
    received = and_(ids, c.to_user == user_id)
    conn.execute(chat_requests.update().where(received, c.status == "accepted", c.to_state.is_(None)).values(to_state="blocked"))
    conn.execute(chat_requests.update().where(received, c.status == "pending", ~c.silent).values(status="declined", silent=True))
    _drop_unseen(conn, ids)


def _drop_unseen(conn, where):
    """`where`의 방 가운데 두 사람 모두에게 보이지 않는 것을 방과 글째 지운다(4-4절 '지우기'): 두 쪽이 다 나갔거나 차단했거나
    탈퇴한 방, 그리고 보낸 쪽이 차단해 닫은 거절된 요청(받은 쪽에는 거절한 요청이 어디에도 없다, 3-10절. S48 리뷰 10/22 사용자 정함).
    거절한 지 60초 안이면 받은 쪽이 되돌릴 수 있게 둔다. 되돌리기가 실패하면 차단이 드러난다(S48 재리뷰).
    처리 전 신고가 있으면 두었다가 운영팀이 처리 끝남을 적은 뒤 5절 문장으로 지운다(DEC-208)."""
    c, p = chat_requests.c, reports.c
    # decided_at이 빈 거절은 숨긴 요청(silent)이다. 받은 쪽이 찾지 못해(_received) 되돌릴 수 없으므로 지워도 드러나지 않는다
    refused = (c.status == "declined") & (c.decided_at.is_(None) | (c.decided_at <= clock.now() - UNDO))
    unseen = c.from_state.is_not(None) & (c.to_state.is_not(None) | refused)
    reported = exists().where(p.request_id == c.id, p.done_at.is_(None))
    # 번호 순으로 잠근 뒤 지운다. 표 전체를 보는 purge_expired와 방을 번호 순으로 잠그는 탈퇴가 엇갈려 교착하지 않게(S53 리뷰)
    conn.execute(select(c.id).where(where, unseen).order_by(c.id).with_for_update())
    conn.execute(chat_requests.delete().where(where, unseen, ~reported))


def report(conn, user_id, rid, reason=None, detail=None):
    """대화를 신고한다(6-17절, 사유는 v2-1106 11-3절). 메일로 알릴 신고 번호 또는 None이다(`reports.add`). 대화는 그대로다(3-12절).
    방은 잠그지 않고 확인한다. `add`가 users 줄 → 방 줄 순서로 잠그므로 방을 먼저 잠그면 교착이 난다(S47 'S44에서 넘김')."""
    _room_row(conn, user_id, rid)
    return add_report(conn, user_id, "chat", rid, reason, detail)


def write(conn, user_id, rid, text, kind="text", image=None):
    """수락됐고 두 사람 모두 방에 있을 때만 글을 넣는다(4-4절 '글'). (글, 보낼 휴대폰 알림)을 주고, 상대가 그 방을 보고 있으면
    알림은 None이다. 알림은 경로가 확정 뒤에 push.deliver로 보낸다(server.md S46 'S56에서 넘김').
    `kind`가 `link`면 `text`가 LINK 모양이 아닐 때 400 `bad_link`(`text`인데 LINK 모양이면 `link`로 저장), `image`면 `image`(JPEG 바이트)를 chat_images에 두고
    `text`는 빈 값이다. 사진은 한 사람이 하루에 DAILY_IMAGES장까지이고 넘으면 429 `too_many`다(v2-1106 11-2절)."""
    is_link = len(text) <= LINK_MAX and LINK.fullmatch(text)
    if kind == "link" and not is_link:
        raise api_error(400, "bad_link")
    if kind == "text" and is_link:
        kind = "link"  # 주소 한 줄뿐인 글은 링크로 저장한다. 사진·링크만 보내 답 점수를 받지 못하게 하는 규칙(rank.py)이 글로 새지 않게
    r = _room_row(conn, user_id, rid)
    # 두 사람 줄 → 방 줄 순서로 잠근다(S44·S47과 같다). 탈퇴(users 줄 FOR UPDATE 뒤 방)와 엇갈려 교착이 나지 않고,
    # 그새 상대가 나가거나 탈퇴했으면 아래에서 409다
    _lock_people(conn, user_id, [i for i in (r.from_user, r.to_user) if i is not None])
    if kind == "image":
        # 내 줄을 FOR NO KEY UPDATE로 올려 잡는다. 같은 사람이 겹쳐 보낸 둘이 함께 30번째로 세어지지 않게 한다(피드백과 같다).
        # 남의 대화방 보기·글·요청이 잡는 FOR KEY SHARE는 막지 않는다
        conn.execute(select(users.c.id).where(users.c.id == user_id).with_for_update(key_share=True))
    # 방 줄을 FOR NO KEY UPDATE로 잡아 같은 방의 글이 줄을 서서 글 번호 순서대로 확정된다.
    # 어긋나면 `after`로 묻는 화면이 늦게 확정된 앞 번호 글을 건너뛰고 읽은 위치도 그 글을 넘는다(S46 리뷰)
    r = _room_row(conn, user_id, rid, lock="no key update")
    if r.status != "accepted" or r.from_state or r.to_state:
        raise api_error(409, "room_closed")
    if kind == "image" and _images_today(conn, user_id) >= DAILY_IMAGES:
        raise api_error(429, "too_many")
    asker, peer, _ = _peer(r, user_id)
    now = clock.now()
    row = {"request_id": rid, "side": "from" if asker else "to", "kind": kind, "text": text, "created_at": now}
    x = conn.execute(chat_messages.insert().values(row).returning(chat_messages)).one()
    if kind == "image":
        conn.execute(chat_images.insert().values(message_id=x.id, data=image, created_at=now))
    name = "익명 후배" if asker and r.anon else public_profile(conn, [user_id])[user_id]["name"]
    return _message(x, asker), alerts.message_sent(conn, peer, rid, x.id, name, r.anon, not asker, PUSH.get(kind, text))


def _images_today(conn, user_id):
    """오늘(한국 날짜) 내가 보낸 사진 수. 모든 방에서 센다. 숨긴 사진도 들고, 지워진 방의 사진은 빠진다."""
    c, m = chat_requests.c, chat_messages.c
    today = datetime.combine(clock.now().astimezone(clock.KST).date(), time(), clock.KST)
    mine = or_(and_(c.from_user == user_id, m.side == "from"), and_(c.to_user == user_id, m.side == "to"))
    query = select(func.count()).select_from(chat_messages.join(chat_requests))
    return conn.scalar(query.where(mine, m.kind == "image", m.created_at >= today))


def read_image(conn, user_id, rid, message_id):
    """대화 사진(JPEG 바이트, v2-1106 11-2절). 그 방에 낄 수 있는 두 사람만 받는다(아니면 404 `room_not_found`).
    그 방의 사진 글이 아니거나 운영팀이 숨긴 글이면 404 `image_not_found`다."""
    _room_row(conn, user_id, rid)
    m, i = chat_messages.c, chat_images.c
    query = select(i.data).join_from(chat_images, chat_messages).where(m.id == message_id, m.request_id == rid, m.hidden_at.is_(None))
    data = conn.scalar(query)
    if data is None:
        raise api_error(404, "image_not_found")
    return data


def _lock_people(conn, user_id, ids):
    """사람 줄을 번호 순으로 잠근다. FOR KEY SHARE라 이름 바꾸기 같은 쓰기는 막지 않고 탈퇴만 기다리게 한다.
    로그인을 확인한 뒤 내 탈퇴가 먼저 확정됐으면 외래 키 오류(500) 대신 401이다."""
    query = select(users.c.id).where(users.c.id.in_(ids)).order_by(users.c.id).with_for_update(read=True, key_share=True)
    if user_id not in conn.scalars(query).all():
        raise api_error(401, "not_logged_in")


def _room_row(conn, user_id, rid, lock=None):
    """내가 낄 수 있는 방 줄(`lock`이면 그 세기로 잠근다, LOCKS). 거절한 받은 요청은 어디에도 없다(3-10절). 없으면 404(6-1절)."""
    c = chat_requests.c
    query = select(chat_requests).where(c.id == rid, _mine(user_id), or_(c.status != "declined", c.from_user == user_id))
    r = conn.execute(query if lock is None else query.with_for_update(**LOCKS[lock])).first()
    if r is None:
        raise api_error(404, "room_not_found")
    return r


def _received(conn, user_id, rid):
    """받은 쪽만 되는 동작(수락·거절·되돌리기)의 방 줄을 FOR NO KEY UPDATE로 잠근다. 거절한 방도 찾는다(`_room_row`는 못 찾는다).
    보낸 쪽, 차단으로 숨긴 요청, 내가 끝낸 방이면 404다(6-17절)."""
    c = chat_requests.c
    query = select(chat_requests).where(c.id == rid, c.to_user == user_id, c.to_state.is_(None), ~c.silent)
    r = conn.execute(query.with_for_update(**LOCKS["no key update"])).first()
    if r is None:
        raise api_error(404, "room_not_found")
    return r


def _set(conn, rid, **values):
    """방 줄의 칸을 바꾼다."""
    conn.execute(chat_requests.update().where(chat_requests.c.id == rid).values(**values))


def _can_thank(conn, r):
    """보낸 쪽이 지금 도움이 됐어요를 누를 수 있는지: 수락된 끝나지 않은 대화에서 마지막 글(숨긴 글도)이 상대 글이고
    아직 누르지 않았다(4-4절 '도움이 됐어요')."""
    m = chat_messages.c
    last = conn.scalar(select(m.side).where(m.request_id == r.id).order_by(m.id.desc()).limit(1))
    return r.status == "accepted" and r.to_user is not None and not r.to_state and r.thanked_at is None and last == "to"


def _message(x, asker):
    """대화방의 글 하나(6-15절). 사진 글이면 `image_url`이 그 사진 주소이고, 사진 글이 아니거나 숨긴 글이면 None이다(v2-1106 11-2절)."""
    mine = x.side == ("from" if asker else "to")
    hidden = x.hidden_at is not None
    url = f"/api/chat/{x.request_id}/messages/{x.id}/image" if x.kind == "image" and not hidden else None
    return {"id": x.id, "mine": mine, "kind": x.kind, "text": _text(x), "image_url": url, "at": x.created_at.astimezone(clock.KST),
            "hidden": hidden}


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


def _board_posts(conn, viewer, ids):
    """{글 번호: `{"id", "title"}`}(6-14·6-15절의 `board_post`, v2-1106 3-6절). 보는 사람이 지금 볼 수 있는 글만이다.
    숨긴 글은 쓴 사람에게도 보이지 않으므로(3-4절) 글을 지운 요청처럼 기타 질문으로 보인다(2절 '탈퇴', AI가 정함)."""
    if not ids:
        return {}
    p = board_posts.c
    role = conn.scalar(select(users.c.role).where(users.c.id == viewer))
    rows = conn.execute(select(p.id, p.title).where(p.id.in_(ids), board.visible(role)))
    return {x.id: {"id": x.id, "title": x.title} for x in rows}


def _topic_text(r, topics, posts):
    """알림의 주제 글: 공지 주제면 묶음 이름(4-2절), 채용 문의면 '채용 · {제목}'(v2 `topic`), 그 밖은 기타 질문이다."""
    if t := topics.get(r.program_id):
        return t["title"]
    if p := posts.get(r.board_post_id):
        return f"채용 · {p['title']}"
    return "기타 질문"


def _ended(r, peer, state):
    """끝난 방 표시(6-14·6-15절). 상대가 나갔거나 나를 차단했으면 '나감'이다. 차단을 드러내지 않는다(3-11절).
    수락 전 요청은 늘 None이다. 차단한 사람이 보낸 대기 중 요청은 상대에게 받은 대기 중 요청으로 보여야 한다(S48 리뷰)."""
    if r.status != "accepted":
        return None
    return "withdrawn" if peer is None else "left" if state else None


def _seen(r):
    """보낸 쪽에 보이는 요청 상태. 차단으로 숨긴 요청은 처음 24시간 대기 중, 그 뒤 미수락이다(12절 질문 4)."""
    if r.silent:
        return "pending" if clock.now() < r.created_at + timedelta(hours=24) else "declined"
    return r.status


def _text(x):
    """글. 운영팀이 숨긴 글은 빈 값이다(6-15절)."""
    return "" if x.hidden_at else x.text
