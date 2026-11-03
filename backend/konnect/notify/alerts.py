"""알림함의 알림과 문구(notify 명세 3-2절, 4절, 9절). 알림함 목록과 읽음(S57 ①), 재학생의 programs 셋(마감 알림·준비할 일·새 프로그램,
S57 ②)과 마감 표시 함수, 탈퇴 때 부르는 forget_user(S55), community가 부르는 대화 휴대폰 알림·보는 중 네 함수(S56, 8-1절)가 있다."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, exists, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert

from konnect.community import chat  # chat도 이 모듈을 불러온다. 함수를 바로 불러오면 순환 import 오류다
from konnect.core import clock
from konnect.core.tables.account import feedback, users
from konnect.core.tables.notices import notices
from konnect.core.tables.notify import alerts, push_subs
from konnect.core.tables.notify import chat_viewing as viewing  # 함수 chat_viewing(8-1절)과 이름이 겹친다
from konnect.programs import query

WEEKDAYS = "월화수목금토일"  # date.weekday() 순서
LABELS = {  # 3-2절 표의 순서. 같은 시각이면 이 순서다
    "msg": "새 메시지", "req": "새 질문", "acc": "대화 연결",
    "due": "마감 알림", "task": "준비할 일", "rec": "새로 올라온 지원 가능 프로그램",
    "feedback": "피드백·문의",  # 운영팀의 답(v2-1106 3-8절). v2에 이름표가 없어 기능 이름을 쓴다(S67, AI가 정함)
}
KEEP = timedelta(days=30)  # 알림함은 온 시각이 30일 안인 것만 보인다(DIFF-336). 반복 작업도 이보다 오래된 줄을 지운다(5-3절)
VIEWING = timedelta(seconds=8)  # 대화방이 묻는 간격(3초, community 4-11절)보다 넉넉하게. 간격이 바뀌면 맞춘다(4-3절)
BODY_MAX = 100  # 휴대폰 알림 내용은 100자까지, 넘치면 '…'(3-8절)
WITHDRAWN = "탈퇴한 사용자"  # 탈퇴한 사람의 이름(community가 준다). community도 이 값을 쓴다


def until_text(day, today):
    """base 7-3절 `untilText`와 같은 규칙(9절). `day`는 6-1절 날짜·마감 글이고 시각은 보지 않는다.
    올해가 아니면 연도를 붙인다(`formatDate`와 같다)."""
    d = date.fromisoformat(day[:10])
    n = (d - today).days
    if n < 0:
        return "지남"
    if n <= 1:
        return ("오늘까지", "내일까지")[n]
    md = f"{d.month}월 {d.day}일({WEEKDAYS[d.weekday()]})"
    return f"{md}까지" if d.year == today.year else f"{d.year}년 {md}까지"


def program_alerts(conn, user_id):
    """재학생의 마감 알림·준비할 일·새 프로그램(3-2절, 4-2절). 6-2절 줄에서 `read`만 없고, 졸업생과 없는 사람은 빈 목록이다.
    온 시각은 한국 시간이다. 프로그램 식별자는 programs가 준 지금 대표다(4-1절)."""
    me = conn.execute(select(users.c.role, users.c.notify_deadline).where(users.c.id == user_id)).first()
    if me is None or me.role != "student":
        return []
    today = clock.now().date()
    midnight = datetime.combine(today, time(), clock.KST)
    out = []
    plans = query.saved_plans(conn, user_id)
    for p in plans:
        at = max(midnight, p["saved_at"].astimezone(clock.KST))  # 오늘 담았으면 담은 때(DIFF-335)
        end = p["apply_end"]
        n = end and (date.fromisoformat(end[:10]) - today).days
        if p["notify"] and me.notify_deadline and end and not p["closed"] and 0 <= n <= 7:
            title = f"{p['title']} 오늘 마감이에요" if n == 0 else f"{p['title']} 마감이 {n}일 남았어요"
            out.append(_item("due", f"{p['id']}:{n}", title, _next_task(p["tasks"], today), at, f"/programs/{p['id']}"))
        for t in p["tasks"]:
            if not t["done"] and t["date"] and 0 <= (date.fromisoformat(t["date"]) - today).days <= 1:
                title = f"{t['text']} · {until_text(t['date'], today)}"
                out.append(_item("task", f"{p['id']}:{t['no']}", title, p["title"], at, f"/programs/{p['id']}"))

    # 새 프로그램: 대표 공지 가운데 게시일(모르면 처음 받은 날)이 오늘·어제인 것(4-2절)
    start = midnight - timedelta(days=1)
    posted = or_(
        notices.c.posted_at.in_([today - timedelta(days=1), today]),
        and_(notices.c.posted_at.is_(None), notices.c.fetched_at >= start, notices.c.fetched_at < midnight + timedelta(days=1)),
    )
    fetched = dict(conn.execute(select(notices.c.id, notices.c.fetched_at).where(notices.c.id == notices.c.rep_id, posted)).all())
    saved = {p["id"] for p in plans}
    ids = [i for i in query.visible_ids(conn, user_id, list(fetched)) if i not in saved]
    ok = query.verdicts(conn, user_id, ids)
    for b in query.brief(conn, [i for i in ids if ok.get(i) == "ok"]):
        if not b["closed"]:
            sub = " · ".join([b["dept"]] + ([until_text(b["apply_end"], today)] if b["apply_end"] else []))
            at = fetched[b["id"]].astimezone(clock.KST)
            out.append(_item("rec", b["id"], b["title"], sub, at, f"/programs/{b['id']}") | {"category": b["category"]})
    return out


def alert_list(conn, user_id):
    """알림함 목록(4-1절, 6-2절). programs 셋과 community 대화 셋(8-2절)을 합쳐 `alerts` 줄로 `read`를 달고, 온 시각이
    30일 안인 것만 늦은 순, 같으면 3-2절 표의 순서, 그다음 `key` 순으로 준다. 졸업생은 새 메시지·새 질문과 피드백·문의 답만이다
    (PLAN-654, v2-1106 3-8절)."""
    c = alerts.c
    rows = conn.execute(select(c.key, c.msg_id, c.read).where(c.user_id == user_id)).all()
    got = chat.chat_alert_items(conn, user_id, [r.msg_id for r in rows if r.msg_id is not None])
    out = program_alerts(conn, user_id)
    for a in got["asks"]:
        out.append(_item("req", a["request_id"], f"{a['name']} · {a['topic']}", a["text"], a["at"], f"/chat/{a['request_id']}"))
    if conn.scalar(select(users.c.role).where(users.c.id == user_id)) == "student":  # 재학생 때 보낸 요청도 졸업 뒤엔 뺀다
        for a in got["accepted"]:
            title, sub = f"{_senior(a['name'])}가 대화 요청을 수락했어요", f"{a['topic']} · 지금 대화를 시작할 수 있어요"
            out.append(_item("acc", a["request_id"], title, sub, a["at"], f"/chat/{a['request_id']}"))
    for m in got["messages"]:
        title = _senior(m["name"]) if m["from_senior"] else m["name"]
        # 새 메시지는 대화방에서 그 글을 읽어도 읽음이다(3-3절, DIFF-337)
        out.append(_item("msg", m["msg_id"], title, m["text"], m["at"], f"/chat/{m['request_id']}") | {"read": m["read"]})
    f = feedback.c  # 답한 피드백·문의는 신분과 관계없이 받는다(v2-1106 3-8절). 누르면 갈 곳이 없다
    for r in conn.execute(select(f.id, f.kind, f.answer, f.answered_at).where(
        f.user_id == user_id, f.answer.is_not(None), f.answered_at.is_not(None),
    )):
        title = "문의에 답했어요" if r.kind == "inquiry" else "의견에 답했어요"
        out.append(_item("feedback", r.id, title, r.answer, r.answered_at.astimezone(clock.KST), None))
    read = {r.key for r in rows if r.read}
    since = clock.now() - KEEP
    out = [a | {"read": a.get("read", False) or a["key"] in read} for a in out if a["at"] >= since]
    kinds = list(LABELS)
    return sorted(out, key=lambda a: (-a["at"].timestamp(), kinds.index(a["kind"]), a["key"]))


def mark_read(conn, user_id, key):
    """알림 하나를 읽음으로 적는다(6-3절). `msg:` 키는 그 줄이 있을 때만 적는다. 다른 키는 지금 목록에 있을 때만 그 온 시각으로
    줄을 만들고, 없으면 온 시각을 몰라 아무것도 하지 않는다(AI가 정함). 누른 시각은 남기지 않는다(7절)."""
    c = alerts.c
    if key.startswith("msg:"):
        conn.execute(alerts.update().where(c.user_id == user_id, c.key == key).values(read=True))
        return
    item = next((a for a in alert_list(conn, user_id) if a["key"] == key), None)
    if item:
        stmt = insert(alerts).values(user_id=user_id, key=key, at=item["at"], read=True, pushed=False)
        conn.execute(stmt.on_conflict_do_update(index_elements=[c.user_id, c.key], set_={"read": True}))


def forget_user(conn, user_id):
    """탈퇴·해지 때 그 사람의 알림 줄, 구독, 보는 중 줄을 지운다(5-4절). account delete_user가 부른다."""
    for table in (alerts, push_subs, viewing):
        conn.execute(table.delete().where(table.c.user_id == user_id))


def request_received(conn, to_user, request_id, name, anon, topic, text):
    """대화 요청을 저장한 뒤 받은 선배에게 보낼 '새 질문' 휴대폰 알림(3-8절). 알림함의 새 질문은 chat_alert_items로 만든다(4-2절).
    네 함수는 보낼 알림을 돌려주기만 한다. 부른 경로가 `background.add_task(push.deliver, …)`로 확정 뒤에 보낸다(10/22 사용자 정함)."""
    title = "익명 후배가 질문을 보냈어요" if anon else f"{name} 님이 질문을 보냈어요"
    return _note(to_user, request_id, title, f"{topic} · {text}")


def request_accepted(conn, to_user, request_id, name, topic):
    """수락한 뒤 보낸 후배에게 보낼 '대화 요청 수락' 휴대폰 알림(3-8절)."""
    return _note(to_user, request_id, f"{_senior(name)}가 대화 요청을 수락했어요", f"{topic} · 곧 답변이 올 거예요")


def message_sent(conn, to_user, request_id, msg_id, name, anon, from_senior, text):
    """수락된 대화에 글을 저장한 뒤 상대에게. 상대가 그 대화방을 보고 있으면 아무것도 하지 않고 None을 돌려준다.
    아니면 새 메시지 줄을 만들고 모든 기기에 보낼 휴대폰 알림을 돌려준다(4-3절)."""
    now = clock.now()
    _drop_expired(conn, now)
    c = viewing.c
    if conn.scalar(select(exists().where(c.user_id == to_user, c.request_id == request_id, c.until > now))):
        return None
    conn.execute(alerts.insert().values(user_id=to_user, key=f"msg:{msg_id}", msg_id=msg_id, at=now, read=False, pushed=False))
    if from_senior:
        title = f"{_senior(name)}가 답변했어요"
    else:
        title = "익명 후배가 메시지를 보냈어요" if anon else f"{name} 님이 메시지를 보냈어요"
    return _note(to_user, request_id, title, text)


def chat_viewing(conn, user_id, request_id):
    """대화방을 열 때와 새 글을 물을 때마다 community가 부른다(4-11절). (그 사람, 그 대화) 줄 하나를 '지금 + 8초'로
    덮어쓰고 시각이 지난 줄을 누구 것이든 지운다(4-3절)."""
    now = clock.now()
    c = viewing.c
    until = now + VIEWING
    stmt = insert(viewing).values(user_id=user_id, request_id=request_id, until=until)
    conn.execute(stmt.on_conflict_do_update(index_elements=[c.user_id, c.request_id], set_={"until": until}))
    # 덮어쓴 뒤에 지운다. 한 문장(CTE)이면 PostgreSQL이 순서를 정하지 않아, 지우기가 먼저 돌면
    # 두 사람이 서로의 지난 줄을 잡고 자기 줄을 기다려 교착이 난다(S56 리뷰)
    _drop_expired(conn, now)


def _drop_expired(conn, now):
    """시각이 지난 보는 중 줄을 지운다. 다른 요청이 잡은 줄은 기다리지 않고 건너뛴다(다음 요청이 지운다).
    기다리면 그 요청이 끝날 때까지 대화방이 줄을 선다(S7 `_free`와 같다)."""
    c = viewing.c
    gone = select(c.user_id, c.request_id).where(c.until <= now).with_for_update(skip_locked=True)
    conn.execute(viewing.delete().where(tuple_(c.user_id, c.request_id).in_(gone)))


def _senior(name):
    """'{이름} 선배'. '탈퇴한 사용자'에는 ' 선배'를 붙이지 않는다(3-2절, DIFF-342)."""
    return name if name == WITHDRAWN else f"{name} 선배"


def _note(to_user, request_id, title, body):
    """push.deliver에 넘길 대화 휴대폰 알림. 누르면 그 대화방이고 같은 대화의 앞 알림을 바꾼다(3-8절)."""
    if len(body) > BODY_MAX:
        body = body[:BODY_MAX] + "…"
    return {"user_id": to_user, "title": title, "body": body, "path": f"chat/{request_id}", "tag": f"chat:{request_id}"}


def _next_task(tasks, today):
    """마감 알림의 아래 글. '다음 준비'는 끝내지 않은 가장 빠른 할 일이고, 날짜를 모르면 뒤, 같으면 collect 순서다(3-2절)."""
    if not tasks:
        return "공지 원문에서 준비할 것을 확인해 주세요"
    todo = [t for t in tasks if not t["done"]]
    if not todo:
        return "준비할 일을 모두 마쳤어요"
    t = min(todo, key=lambda x: (x["date"] is None, x["date"] or ""))  # min은 같은 값이면 앞의 것이다
    return f"다음 준비: {t['text']} · {until_text(t['date'], today)}" if t["date"] else f"다음 준비: {t['text']}"


def _item(kind, key, title, sub, at, link):
    return {"key": f"{kind}:{key}", "kind": kind, "label": LABELS[kind], "title": title, "sub": sub, "category": None, "at": at, "link": link}
