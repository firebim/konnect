"""대화 요청과 건 상태(community 명세 4-4절, server.md S45~). 요청 하나가 대화방 하나다.

차단당한 사람이 보낸 요청은 `status='declined'`, `silent`로 넣는다(4-4절). 받는 쪽 목록·집계·알림에서 빠지고
(수락률만 24시간 뒤부터 거절로 센다, 4-5절), 보낸 쪽에는 처음 24시간 대기 중으로 보인다(12절 질문 4).
보내자마자 미수락이면 차단이 드러나기 때문이다.
"""

from datetime import timedelta

from sqlalchemy import exists, select

from konnect.account.profile import public_profile
from konnect.api.deps import api_error
from konnect.community import groups
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_blocks, chat_messages, chat_requests
from konnect.core.tables.notices import notices
from konnect.notify import alerts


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
        return ("pending" if clock.now() < r.created_at + timedelta(hours=24) else "declined"), None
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
    from konnect.community.share import openable  # share가 이 파일을 가져오므로 위에서 가져오지 못한다

    # 사람 프로필을 열 수 있는 사람에게만 보낸다. 번호를 바꿔 가며 201·404로 가입자를 알아내지 못하게 한다(6-12절, server.md S45에서 넘김)
    if to_user not in roles or not openable(conn, sender, to_user):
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
