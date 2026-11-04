"""경험 나누기, summary, 응답 정보, 선배 목록과 사람 프로필(community 명세 4-5·4-6절, 6-11·6-12·6-18·6-21절, server.md S49 ②~·S50·S51)."""

import math
import statistics
from collections import Counter, defaultdict
from datetime import timedelta

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import distinct_on

from konnect.account.profile import public_profile
from konnect.api.deps import api_error
from konnect.community import chat, groups
from konnect.community.reviews import _group_ids, _shown, my_reviews
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_messages, chat_requests, review_helpful, reviews
from konnect.programs.query import visible_ids


def _waiting(user_id):
    """답을 기다리는 후배(4-6절): 받은 요청 가운데 (대기 중이고 숨기지 않았고 받은 쪽이 닫지 않음) 또는
    (수락됐고, 두 사람 모두 방에 있고, 마지막 글이 상대 글이고, 도움이 됐어요가 없음)인 것.
    마지막 글은 숨긴 글도 본다. 도움이 됐어요(`chat._can_thank`)와 같은 기준이라 끝나지 않은 방은 둘 가운데 하나다(AI가 정함, S51).
    받은 쪽이 닫은 대기 중 요청은 신고 처리 전에 보낸 사람이 탈퇴해 남긴 것이다(채팅 목록 `chat._mine`과 같은 기준, S53 재리뷰)."""
    c, m = chat_requests.c, chat_messages.c
    last = select(m.side).where(m.request_id == c.id).order_by(m.id.desc()).limit(1).scalar_subquery()
    pending = (c.status == "pending") & ~c.silent & c.to_state.is_(None)
    open_ = (c.status == "accepted") & c.from_state.is_(None) & c.to_state.is_(None) & (last == "from") & c.thanked_at.is_(None)
    return (c.to_user == user_id) & (pending | open_)


def waiting(conn, user_id):
    """답을 기다리는 후배 수(4-6절). 경험 나누기의 목록과 같은 조건이다."""
    return conn.scalar(select(func.count()).where(_waiting(user_id)))


def share(conn, user_id, role, now):
    """경험 나누기(6-18절). `role`은 보는 사람의 신분이다."""
    from konnect.community import rank  # rank가 이 파일을 가져오므로 위에서 가져오지 못한다

    c, m, r = chat_requests.c, chat_messages.c, reviews.c
    rows = conn.execute(select(chat_requests).where(_waiting(user_id))).all()
    ids = [x.id for x in rows]
    query = select(chat_messages).where(m.request_id.in_(ids)).ext(distinct_on(m.request_id)).order_by(m.request_id, m.id.desc())
    last = {x.request_id: x for x in conn.execute(query)}  # 기다리는 방의 마지막 글은 후배의 가장 최근 글이다
    # 빠른 응답의 '답'은 랭킹의 응답처럼 숨기지 않은 내 글(사진·링크 말고)이다(AI가 정함, v2-1106 11-2절)
    query = select(m.request_id).where(m.request_id.in_(ids), m.side == "to", m.kind == "text", m.hidden_at.is_(None))
    answered = set(conn.scalars(query))
    written = my_reviews(conn, user_id)
    acts = [a["program"] for a in groups.activities(conn, user_id)]
    mine_pids = conn.scalars(select(r.program_id).where(r.user_id == user_id, r.deleted_at.is_(None))).all()  # 숨긴 리뷰도 든다
    got = conn.scalars(select(c.program_id).where(c.to_user == user_id, c.program_id.is_not(None), ~c.silent)).all()
    asked_pids = [x.program_id for x in rows if x.program_id is not None]
    key = groups.keys(conn, asked_pids + [p["id"] for p in acts] + [w["program"]["id"] for w in written] + mine_pids + got)
    reviewed, asked = {key[p] for p in mine_pids}, Counter(key[p] for p in got)
    people, topics = chat._people(conn, user_id, rows), chat._topics(conn, user_id, set(asked_pids))

    items = []
    for x in rows:
        msg = last.get(x.id)  # 운영팀이 글을 모두 지웠으면 요청 시각의 빈 글이다(채팅 목록과 같다)
        fast = x.created_at + timedelta(hours=24)
        items.append({
            "id": x.id, "status": x.status, "program": topics.get(x.program_id),
            "from_review": x.program_id is not None and key[x.program_id] in reviewed,
            "question": chat._text(msg) if msg else "", "asked_at": (msg or x).created_at.astimezone(clock.KST),
            "peer": people[x.id],
            "fast_until": fast.astimezone(clock.KST) if role == "alumni" and x.id not in answered and now < fast else None,
        })
    items.sort(key=lambda w: (w["asked_at"], w["id"]))  # 오래 기다린 순(4-6절)

    # shortcut: 활동마다 묶음의 리뷰를 따로 읽는다(seniors와 같다), 참여한 활동이 수십 개를 넘으면 한 번에 세게 바꾼다
    todo = [
        {"program": p, "saved_count": p["saved_count"], "review_count": len(_shown(conn, user_id, p["id"])[1])}
        for p in acts
        if key[p["id"]] not in reviewed
    ]
    h = review_helpful.c
    rids = [w["id"] for w in written]
    views = dict(conn.execute(select(r.id, r.view_count).where(r.id.in_(rids))).all())
    helpful = dict(conn.execute(select(h.review_id, func.count()).where(h.review_id.in_(rids)).group_by(h.review_id)).all())
    done = [
        {"review_id": w["id"], "program": w["program"], "score": w["score"], "views": views[w["id"]],
         "helpful": helpful.get(w["id"], 0), "asked": asked[key[w["program"]["id"]]]}
        for w in written  # 내 리뷰(6-8절)와 같은 줄이라 summary의 my_reviews와 수가 같다(AI가 정함)
        if w["id"] in views  # 두 문장 사이에 지워진 리뷰는 뺀다(KeyError로 500이 나지 않게, 리뷰)
    ]
    return {
        "waiting": items, "todo": todo, "done": done, "has_activities": bool(acts),
        "my_rank": {"role": role, **rank._me(rank._table(conn, role, user_id, now), user_id), "waiting": len(items)},
        "career_check": False,  # 경력 확인 창은 11/6 뒤다(3-17절)
    }


def summary(conn, user_id):
    """메뉴 점과 마이페이지 칸의 수(6-21절, 3-18절). 대화 수는 채팅 목록에서 세어 채팅 요청 탭의 줄 수와 같다."""
    # shortcut: 30초마다 채팅 목록을 통째로 만들어 센다(4-11절), 사용자가 수천 명이 되면 수만 세는 문장으로 바꾼다
    chats = chat.listing(conn, user_id)
    return {
        "chat_dot": bool(chats["received"]) or any(x["unread"] for x in chats["rooms"]),
        "request_count": len(chats["received"]) + len(chats["sent"]),
        "new_request": bool(chats["received"]),
        "waiting": waiting(conn, user_id),
        "my_reviews": len(my_reviews(conn, user_id)),
        "activities": len(groups.activities(conn, user_id)),
    }


def resp(conn, user_ids):
    """{사람 번호: 응답 정보 또는 None}(4-5절). 기간은 시즌과 관계없이 전체다.
    날 수는 답한 대화마다 첫 질문 → 받은 쪽의 숨기지 않은 첫 글(사진·링크 말고, 랭킹의 응답과 같다)을 24시간마다 1일로 올림(최소 1)한 것의
    가운데 값이다. 짝수 개면 가운데 두 값의 평균을 올린다(문서에 없어 AI가 정함). 수락률은 대기 중을 빼고, 차단으로 숨긴 요청은
    보낸 쪽에 미수락으로 보이는 24시간 뒤부터 거절로 센다(`chat.status`와 같은 경계). 미수락인데 수락률이 그대로면 차단이 드러난다."""
    c, m = chat_requests.c, chat_messages.c
    first = select(m.request_id, func.min(m.created_at).label("at")).where(m.side == "to", m.kind == "text", m.hidden_at.is_(None))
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


def seniors(conn, viewer, program_id):
    """선배에게 질문하기·함께 경험한 사람(6-11절). 보이지 않는 프로그램은 404다(4-2절).
    도움 받은 후배 수는 받은 대화 가운데 주제가 이 묶음이고 도움이 됐어요를 받은 대화 수다(4-5절).
    순서는 그 수가 많은 순, 같으면 먼저 가입한 순이다(3-7절). 건 상태는 보는 사람의 신분과 관계없이 준다(v2-1106 3-6절)."""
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
        state, request_id = chat.status(conn, viewer, uid, program_id)
        items.append({
            "person": profiles[uid], "term": r.term if r else None, "resp": resps[uid], "helped": helped.get(uid, 0),
            "review": {"id": r.id, "score": r.score} if r else None, "status": state, "request_id": request_id,
        })
    return {"program": program, "items": items}


def openable(conn, viewer, user_id):
    """`viewer`가 `user_id`의 사람 프로필을 열 수 있는지(6-12절): 보는 사람에게 보이는 프로그램의 선배 목록(보이는 묶음의 참여한 활동이
    있다. 리뷰를 쓴 사람은 숨긴 리뷰여도 여기 든다, 4-2절), 보는 사람의 이번 시즌 랭킹 화면(그 사람 신분 탭의 자리 10번째까지),
    내가 보낸 대화 요청(익명·나간 방·숨긴 요청 포함)의 받는 사람, 내가 받은 실명 대화 요청의 보낸 사람(내가 사람 단위로
    차단하지 않았을 때), 연락처 목록에 나오는 사람(온보딩을 마쳤고 학회를 고름, 두 신분 모두, v2-1106 3-1·3-3절). 나 자신과 그 밖은 아니다.
    번호를 바꿔 가며 다른 이용자를 모으지 못하게 한다. 대화 요청(`chat.ask`)도 같은 제한이다(server.md S45에서 넘김).
    연락처 목록이 학회를 고른 사람을 모두 보이므로 그 사람들은 번호로 열어도 더 드러나는 것이 없다."""
    from konnect.community import rank  # rank가 이 파일을 가져오므로 위에서 가져오지 못한다

    if user_id == viewer:
        return False
    c = chat_requests.c
    if conn.scalar(select(exists().where(c.from_user == viewer, c.to_user == user_id))) or groups.activities(conn, user_id, viewer):
        return True
    # 내가 받은 실명 요청의 보낸 사람. 내가 사람 단위로 차단했으면 이 길로 열지 않는다(v2-1106 11-4절). 상대가 나를 차단한 것은
    # 보지 않는다. 404가 되면 차단이 드러나고 익명 방 질문자의 차단이면 그 질문자가 드러난다(community 4-4절, 11/4 개발자 결정)
    if _asked(conn, viewer, user_id) and not chat._blocked(conn, viewer, user_id):
        return True
    person = conn.execute(select(users.c.role, users.c.onboarded_at, users.c.society).where(users.c.id == user_id)).first()
    if person is None:
        return False
    if person.onboarded_at is not None and person.society is not None:
        return True
    # 1점 이상 전원이 아니라 화면에 나오는 자리만이다. 화면 밖 사람을 번호로 모으지 못하게(10/22 사용자 결정, S50 ② 보안 리뷰)
    return user_id in [uid for uid, *_ in rank._table(conn, person.role, viewer, clock.now())[:10]]


def contacts(conn, viewer, role):
    """연락처 목록(v2-1106 3-3·4절): 신분 `role`에서 온보딩을 마치고 학회를 고른 사람 모두(무소속 포함, 나도 든다). 순서는 정하지 않는다.
    학회가 빈 값인 기존 가입자는 약관 변경 알림을 보내지 않아 본인이 고르기 전에는 넣지 않는다(6절). 차단 관계는 보지 않는다.
    shortcut: 가입자가 수백 명이라 걸러 주지 않고 한 번에 준다. 1,000명을 넘으면 서버 검색과 나눠 받기로 바꾼다."""
    c = users.c
    rows = conn.execute(select(c.id, c.society).where(c.role == role, c.onboarded_at.is_not(None), c.society.is_not(None))).all()
    people = public_profile(conn, [r.id for r in rows])  # 그 사이 탈퇴한 사람은 여기서 빠진다
    return [{"person": people[r.id], "society": r.society, "me": r.id == viewer} for r in rows if r.id in people]


def profile(conn, viewer, user_id, program_id, request_id):
    """사람 프로필(6-12절). 열 수 없는 사람은 404다. 나 자신은 열리고 버튼은 늘 `none`이다.
    버튼은 보는 사람의 신분과 관계없이 정한다(v2-1106 3-6절).
    버튼과 `connected`는 연 곳의 건 상태다(3-8절). `request_id`는 내가 보낸 그 사람의 방일 때 그 방 주제의 건으로, `program_id`는
    나에게 보이는 프로그램일 때만 쓰고(둘 다 오면 `request_id`, AI가 정함), 그 밖에는 랭킹에서 연 것처럼 답한다.
    익명 질문을 받은 사람이 그 방 번호에 번호를 바꿔 넣어도 답이 달라지지 않게 하려는 것이다."""
    from konnect.community import rank  # rank가 이 파일을 가져오므로 위에서 가져오지 못한다

    found = public_profile(conn, [user_id]).get(user_id)  # 먼저 읽어, 그 사이 탈퇴한 사람은 여기서 404다
    own = user_id == viewer  # 랭킹에서 내 줄을 누르면 다른 사람처럼 열린다(10/27 QA). 내 프로필에는 대화 버튼이 없다
    if found is None or not (own or openable(conn, viewer, user_id)):
        raise api_error(404, "person_not_found")
    student_items = ("reviews", "first_review", "helpful", "satisfied")
    counts = rank.stats(conn, found["role"], clock.now()).get(user_id)
    counts = counts or dict.fromkeys(rank.POINTS if found["role"] == "alumni" else student_items, 0)
    programs = [a["program"] for a in groups.activities(conn, user_id, viewer)]

    r = reviews.c
    query = select(reviews).where(r.user_id == user_id, r.hidden_at.is_(None), r.deleted_at.is_(None))
    rows = conn.execute(query.order_by(r.created_at.desc(), r.id.desc())).all()
    key = groups.keys(conn, [x.program_id for x in rows])
    shown = groups.names(conn, viewer, set(key.values()))
    written = [  # 쓴 리뷰 전체(v2-1106 11-4절). 최근 리뷰는 그 앞의 2개이고 tip·recommend가 없다
        {"id": x.id, "program_title": shown[key[x.program_id]]["title"], "score": x.score, "body": x.body, "tip": x.tip, "recommend": x.recommend}
        for x in rows
        if key[x.program_id] in shown
    ]
    recent = [{k: x[k] for k in ("id", "program_title", "score", "body")} for x in written[:2]]
    # 나에게 보낸 실명 요청의 활동. 같은 묶음은 한 번, 기타 질문·채용 문의·보이지 않는 프로그램은 빠진다.
    # 순서는 참여한 활동과 같이 게시일이 늦은 순(AI가 정함)
    asked_key = groups.keys(conn, [i for i in _asked(conn, viewer, user_id) if i is not None])
    asked = sorted(groups.names(conn, viewer, set(asked_key.values())).values(), key=groups._newest, reverse=True)

    c = chat_requests.c
    room = None
    if request_id is not None:
        query = select(c.program_id, c.board_post_id).where(c.id == request_id, c.from_user == viewer, c.to_user == user_id)
        room = conn.execute(query).first()
    if own:
        state, rid = "none", None
    elif room is not None:
        state, rid = chat.status(conn, viewer, user_id, room.program_id, room.board_post_id)
    elif program_id is not None and visible_ids(conn, viewer, [program_id]):
        state, rid = chat.status(conn, viewer, user_id, program_id)
    else:  # 랭킹에서 연 것: 연결됐어도 '대화 요청'이고, 고를 활동이 하나도 남지 않았으면 잠근다(3-8절)
        states = {t["status"] for t in _topics(conn, viewer, user_id, programs)}
        state, rid = ("blocked" if "blocked" in states else "none" if "none" in states else "request_locked"), None
    kind = "none" if own else {"none": "request", "connected": "chat"}.get(state, state)
    return {
        "person": found, "career_line": found["career_line"], "society": found["society"], "intro": found["intro"], "wish": found["wish"],
        "resp": resp(conn, [user_id])[user_id],
        "stats": counts, "score": rank.score(counts), "activities": programs, "recent_reviews": recent, "reviews": written, "asked": asked,
        "connected": state == "connected", "button": {"kind": kind, "request_id": rid if kind == "chat" else None},
    }


def _asked(conn, viewer, user_id):
    """`user_id`가 `viewer`에게 보낸 실명 대화 요청의 공지 번호(기타 질문·채용 문의는 None, v2-1106 11-4절). 익명 요청은 보낸 사람을
    알 수 없고, 차단으로 숨긴 요청(`silent`)은 받은 쪽에 보인 적이 없어 뺀다(4-2절 참여한 활동과 같다).
    차단은 여기서 보지 않는다. 상대가 나를 차단해도 나간 것과 같아야 차단이 드러나지 않는다(community 4-4절)."""
    c = chat_requests.c
    return conn.scalars(select(c.program_id).where(c.from_user == user_id, c.to_user == viewer, ~c.anon, ~c.silent)).all()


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
