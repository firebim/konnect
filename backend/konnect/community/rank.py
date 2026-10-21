"""랭킹의 시즌과 점수(community 명세 4-7절, server.md S49).

점수는 저장하지 않고 읽을 때 센다(7절). 항목마다 그 일이 생긴 때가 시즌 안이면 센다. 신분은 지금의 users.role이다.
"""

from collections import Counter
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select

from konnect.community.groups import keys
from konnect.core.clock import KST
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_messages, chat_requests, referrals, review_helpful, reviews

# 항목 이름은 사람 프로필의 stats 칸이다(6-12절). answers·fast·referred는 졸업생만이다.
POINTS = {"reviews": 10, "helpful": 5, "answers": 3, "fast": 2, "satisfied": 3, "referred": 5}


def season(day):
    """한국 날짜 `day`가 든 시즌. 3~8월은 1학기, 9~2월은 2학기다. 남은 날·진행은 시안 식이다(AI가 정함)."""
    if 3 <= day.month <= 8:
        name, start, end = f"{day.year}-1학기", date(day.year, 3, 1), date(day.year, 8, 31)
    else:
        y = day.year if day.month >= 9 else day.year - 1
        name, start, end = f"{y}-2학기", date(y, 9, 1), date(y + 1, 3, 1) - timedelta(days=1)
    total = (end - start).days + 1
    progress = int((day - start).days * 100 / total + 0.5)  # 시안의 Math.round(round는 .5를 짝수 쪽으로 보낸다)
    return {"name": name, "start": start, "end": end, "days_left": (end - day).days, "progress": progress}


def score(counts):
    return sum(POINTS[k] * n for k, n in counts.items())


def stats(conn, role, until):
    """`role`인 사람마다 `until` 전까지의 이번 시즌 항목 수 {user_id: {항목: 수}}. 1점 이상인 사람만 든다.

    `until`이 든 시즌의 첫날 0시(한국 시간)부터 센다. 어제 점수는 `until`에 오늘 0시를 넣어 다시 센다(4-7절 '어제보다').
    숨긴 리뷰·메시지와 지운 리뷰는 세지 않는다(4-7절 '숨긴 게시물과 점수').
    """
    since = datetime.combine(season(until.astimezone(KST).date())["start"], time(), KST)

    def within(col):
        return (col >= since) & (col < until)

    def per_user(who, query):
        return dict(conn.execute(query.add_columns(func.count()).group_by(who)).all())

    r, h, c, m, f = reviews.c, review_helpful.c, chat_requests.c, chat_messages.c, referrals.c
    shown = r.hidden_at.is_(None) & r.deleted_at.is_(None)
    counts = {
        "reviews": _reviews(conn, shown, since, until),
        "helpful": per_user(r.user_id, select(r.user_id).join_from(review_helpful, reviews).where(shown, within(h.created_at))),
        "satisfied": per_user(c.to_user, select(c.to_user).where(within(c.thanked_at))),
    }
    if role == "alumni":
        # 응답은 받은 쪽의 숨기지 않은 첫 글이 있는 대화, 빠른 응답은 그 첫 글이 첫 질문 + 24시간보다 앞인 대화다(fast_until과 같은 경계)
        first = select(m.request_id, func.min(m.created_at).label("at")).where(m.side == "to", m.hidden_at.is_(None))
        first = first.group_by(m.request_id).subquery()
        answered = select(c.to_user, first.c.at < c.created_at + timedelta(hours=24)).join(first, first.c.request_id == c.id)
        answered = conn.execute(answered.where(within(first.c.at))).all()
        counts["answers"] = Counter(uid for uid, _ in answered)
        counts["fast"] = Counter(uid for uid, fast in answered if fast)
        counts["referred"] = per_user(f.referrer_id, select(f.referrer_id).where(within(f.created_at)))
    members = set(conn.scalars(select(users.c.id).where(users.c.role == role)))
    found = members & {uid for v in counts.values() for uid in v}
    return {uid: {k: v.get(uid, 0) for k, v in counts.items()} for uid in found}


def _reviews(conn, shown, since, until):
    """{user_id: 다 채운 리뷰 수}. 한 묶음에 다 채운 리뷰가 둘 이상이면 `completed_at`이 가장 이른 하나만 센다(4-7절).
    다 채운 리뷰는 지금 팁이 있는 리뷰다(4-3절. 다른 칸은 늘 차 있다)."""
    r = reviews.c
    # completed_at이 빈 줄은 S42가 만들지 않지만, DB에서 손으로 넣은 한 줄로 랭킹 전체가 500이 되지 않게 거른다(리뷰)
    query = select(r.user_id, r.program_id, r.completed_at)
    rows = conn.execute(query.where(shown, r.tip != "", r.completed_at.is_not(None), r.user_id.is_not(None))).all()
    group = keys(conn, [pid for _, pid, _ in rows])
    first = {}
    for uid, pid, at in rows:
        k = (uid, group[pid])
        first[k] = min(first.get(k, at), at)
    return Counter(uid for (uid, _), at in first.items() if since <= at < until)
