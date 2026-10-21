"""알림함의 알림과 문구(notify 명세 3-2절, 4절, 9절). 지금은 재학생의 programs 셋(마감 알림·준비할 일·새 프로그램,
server.md S57 ②)과 마감 표시 함수, 탈퇴 때 부르는 forget_user(S55)가 있다. 대화 셋과 읽음·30일·정렬로 목록을 합치는 것은 S57 ①이다."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, or_, select

from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.notices import notices
from konnect.core.tables.notify import alerts, chat_viewing, push_subs
from konnect.programs import query

WEEKDAYS = "월화수목금토일"  # date.weekday() 순서
LABELS = {"due": "마감 알림", "task": "준비할 일", "rec": "새로 올라온 지원 가능 프로그램"}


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
            out.append(_item("due", f"{p['id']}:{n}", title, _next_task(p["tasks"], today), at, p["id"]))
        for t in p["tasks"]:
            if not t["done"] and t["date"] and 0 <= (date.fromisoformat(t["date"]) - today).days <= 1:
                title = f"{t['text']} · {until_text(t['date'], today)}"
                out.append(_item("task", f"{p['id']}:{t['no']}", title, p["title"], at, p["id"]))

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
            out.append(_item("rec", b["id"], b["title"], sub, at, b["id"]) | {"category": b["category"]})
    return out


def request_received(conn, to_user, request_id, name, anon, topic, text):
    """대화 요청을 저장한 뒤 받은 선배에게 '새 질문' 휴대폰 알림(8-1절, community S45가 부른다)."""
    # shortcut: 아직 알림 줄도 휴대폰 알림도 만들지 않는다, S56이 채운다


def forget_user(conn, user_id):
    """탈퇴·해지 때 그 사람의 알림 줄, 구독, 보는 중 줄을 지운다(5-4절). account delete_user가 부른다."""
    for table in (alerts, push_subs, chat_viewing):
        conn.execute(table.delete().where(table.c.user_id == user_id))


def _next_task(tasks, today):
    """마감 알림의 아래 글. '다음 준비'는 끝내지 않은 가장 빠른 할 일이고, 날짜를 모르면 뒤, 같으면 collect 순서다(3-2절)."""
    if not tasks:
        return "공지 원문에서 준비할 것을 확인해 주세요"
    todo = [t for t in tasks if not t["done"]]
    if not todo:
        return "준비할 일을 모두 마쳤어요"
    t = min(todo, key=lambda x: (x["date"] is None, x["date"] or ""))  # min은 같은 값이면 앞의 것이다
    return f"다음 준비: {t['text']} · {until_text(t['date'], today)}" if t["date"] else f"다음 준비: {t['text']}"


def _item(kind, key, title, sub, at, pid):
    return {"key": f"{kind}:{key}", "kind": kind, "label": LABELS[kind], "title": title, "sub": sub, "category": None, "at": at, "link": f"/programs/{pid}"}
