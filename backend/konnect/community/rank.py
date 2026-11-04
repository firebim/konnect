"""랭킹의 시즌과 점수(community 명세 4-7절, server.md S49)와 학회별 랭킹(v2-1106 3-2절, S61).

점수는 저장하지 않고 읽을 때 센다(7절). 항목마다 그 일이 생긴 때가 시즌 안이면 센다. 신분은 지금의 users.role이다.
"""

from collections import Counter
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from konnect.community.groups import keys
from konnect.community.share import waiting
from konnect.core.clock import KST
from konnect.core.tables import SOCIETIES
from konnect.core.tables.account import users
from konnect.core.tables.community import (
    chat_messages, chat_requests, rank_history, rank_seasons, referrals, review_helpful, reviews,
)

# 항목 이름은 사람 프로필의 stats 칸이다(6-12절). answers·fast·referred는 졸업생만이다. first_review는 v2-1106 10-1절이다.
POINTS = {"reviews": 10, "first_review": 5, "helpful": 5, "answers": 3, "fast": 2, "satisfied": 3, "referred": 5}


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


def close_last(conn, now):
    """새 시즌이 된 뒤 첫 요청이면 바로 앞 시즌의 등수·인원·점수를 신분마다 `rank_history`에 남긴다(4-7절 '지난 학기 기록').

    `rank_seasons`에 먼저 넣어 시즌을 차지하고 차지했을 때만 센다. 겹친 요청은 기본 키에서 앞 거래를 기다렸다가 아무것도 넣지 않는다.
    신분은 기록할 때의 users.role이다.
    shortcut: 바로 앞 시즌만 닫아서 한 시즌 내내 요청이 없으면 그 앞 시즌 기록은 빠진다. 서비스를 한 학기 넘게 쉬게 되면 빠진 시즌도 닫게 바꾼다.
    """
    start = season(now.astimezone(KST).date())["start"]
    last = season(start - timedelta(days=1))
    taken = conn.scalar(
        insert(rank_seasons).values(season=last["name"], closed_at=now).on_conflict_do_nothing().returning(rank_seasons.c.season)
    )
    if taken is None:
        return
    since, until = (datetime.combine(d, time(), KST) for d in (last["start"], start))
    rows = []
    for role in ("student", "alumni"):
        scores = {uid: score(c) for uid, c in stats(conn, role, until, since).items()}
        places = _ranks(scores)
        rows += [
            {"season": last["name"], "user_id": uid, "role": role, "rank": places[uid], "total": len(scores), "score": s}
            for uid, s in scores.items()
        ]
    if rows:
        conn.execute(rank_history.insert(), rows)


def history(conn, user_id):
    """내 지난 학기 기록(6-20절). 시즌 이름이 'YYYY-N학기'라 글자 순이 시간 순이다."""
    c = rank_history.c
    query = select(c.season, c.role, c.rank, c.total, c.score).where(c.user_id == user_id).order_by(c.season.desc())
    return [dict(row) for row in conn.execute(query).mappings()]


def stats(conn, role, until, since=None):
    """`role`인 사람마다 `since`부터 `until` 전까지의 항목 수 {user_id: {항목: 수}}. 1점 이상인 사람만 든다.

    `since`가 없으면 `until`이 든 시즌의 첫날 0시(한국 시간)부터 센다. 어제 점수는 `until`에 오늘 0시를 넣어 다시 센다(4-7절 '어제보다').
    숨긴 리뷰·메시지와 지운 리뷰는 세지 않는다(4-7절 '숨긴 게시물과 점수').
    """
    if since is None:
        since = datetime.combine(season(until.astimezone(KST).date())["start"], time(), KST)

    def within(col):
        return (col >= since) & (col < until)

    def per_user(who, query):
        return dict(conn.execute(query.add_columns(func.count()).group_by(who)).all())

    r, h, c, m, f = reviews.c, review_helpful.c, chat_requests.c, chat_messages.c, referrals.c
    shown = r.hidden_at.is_(None) & r.deleted_at.is_(None)
    done, first = _reviews(conn, shown, since, until)
    counts = {
        "reviews": done,
        "first_review": first,
        "helpful": per_user(r.user_id, select(r.user_id).join_from(review_helpful, reviews).where(shown, within(h.created_at))),
        "satisfied": per_user(c.to_user, select(c.to_user).where(within(c.thanked_at))),
    }
    if role == "alumni":
        # 응답은 받은 쪽의 숨기지 않은 첫 글이 있는 대화, 빠른 응답은 그 첫 글이 첫 질문 + 24시간보다 앞인 대화다(fast_until과 같은 경계).
        # 사진·링크는 답으로 세지 않는다. 사진·링크만 보내 점수를 받지 못하게 한다(v2-1106 11-2절)
        first = select(m.request_id, func.min(m.created_at).label("at")).where(m.side == "to", m.kind == "text", m.hidden_at.is_(None))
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
    """({user_id: 다 채운 리뷰 수}, {user_id: 첫 리뷰 수}). 한 묶음에 다 채운 리뷰가 둘 이상이면 `completed_at`이 가장 이른 하나만 센다(4-7절).
    다 채운 리뷰는 지금 팁과 참여 시기가 있는 리뷰다(4-3절. 다른 칸은 늘 차 있다).
    첫 리뷰는 묶음의 모든 다 채운 리뷰 가운데 `completed_at`이 가장 이른 것이다(v2-1106 10-1절). 시즌 밖이어도 자리를 차지한다.
    탈퇴한 사람의 리뷰도 자리를 차지하고 아무도 받지 않는다(화면의 리뷰 수에 들어서 '+15점'이 나오지 않는다, AI가 정함)."""
    r = reviews.c
    # completed_at이 빈 줄은 S42가 만들지 않지만, DB에서 손으로 넣은 한 줄로 랭킹 전체가 500이 되지 않게 거른다(리뷰)
    query = select(r.user_id, r.program_id, r.completed_at, r.id)
    rows = conn.execute(query.where(shown, r.tip != "", r.term != "", r.completed_at.is_not(None))).all()
    group = keys(conn, [row.program_id for row in rows])
    mine, first = {}, {}
    for uid, pid, at, rid in rows:
        g = group[pid]
        first[g] = min(first.get(g, (at, rid, uid)), (at, rid, uid))  # 같은 때면 먼저 넣은 리뷰다
        if uid is not None:
            mine[uid, g] = min(mine.get((uid, g), at), at)
    return (
        Counter(uid for (uid, _), at in mine.items() if since <= at < until),
        Counter(uid for at, _, uid in first.values() if uid is not None and since <= at < until),
    )


def ranking(conn, viewer, society, now):
    """학회별 랭킹(v2-1106 3-2·4절). 회원은 온보딩을 마치고 그 학회를 고른 사람이고 두 신분을 나누지 않으며 0점이어도 인원에 든다.
    줄에는 무소속을 뺀 다섯 학회가 늘 들고, 자리는 점수가 높은 순, 같으면 v2 `localeCompare(…, 'ko')`처럼 한글이 먼저이고 로마자는
    대소문자 없이 글자 순이다. `society`는 보는 사람의 학회다."""
    points, helped = {}, {}
    for role in ("student", "alumni"):
        for uid, counts in stats(conn, role, now).items():
            points[uid], helped[uid] = score(counts), counts["helpful"] + counts["satisfied"]
    rows = {name: {"name": name, "members": 0, "score": 0, "helped": 0} for name in SOCIETIES}
    u = users.c
    for uid, name in conn.execute(select(u.id, u.society).where(u.onboarded_at.is_not(None), u.society.in_(SOCIETIES))):
        row = rows[name]
        row["members"] += 1
        row["score"] += points.get(uid, 0)
        row["helped"] += helped.get(uid, 0)
    places = _ranks({name: row["score"] for name, row in rows.items()})
    order = sorted(rows.values(), key=lambda row: (-row["score"], row["name"].isascii(), row["name"].casefold()))
    for row in order:
        row["rank"] = places[row["name"]]
    return {
        "season": season(now.astimezone(KST).date()), "societies": order,
        "me": {"society": society, **_goal(order, rows.get(society)), "waiting": waiting(conn, viewer)},
    }


def _goal(order, mine):
    """내 학회 카드(3-2절). 위 학회는 점수가 나보다 높은 학회 가운데 가장 낮은 점수의 학회다. 무소속이거나 빈 값이면 `mine`이 없다."""
    if mine is None:
        return dict.fromkeys(("rank", "score", "goal_rank", "goal_left", "progress"))
    up = [row for row in order if row["score"] > mine["score"]]
    if not up:
        return {"rank": mine["rank"], "score": mine["score"], "goal_rank": None, "goal_left": None, "progress": 100}
    goal = up[-1]
    return {
        "rank": mine["rank"], "score": mine["score"], "goal_rank": goal["rank"], "goal_left": goal["score"] - mine["score"],
        "progress": (mine["score"] * 200 + goal["score"]) // (goal["score"] * 2),  # 반올림이다(v2 myRankCard의 Math.round, 4절 예시 67)
    }


def _table(conn, role, viewer, now):
    """1점 이상인 사람을 자리 순서로 [(user_id, 항목 수, 점수, 등수)]. 자리는 점수가 높은 순, 같으면 보는 사람 먼저,
    그다음 먼저 가입한 순이라 내 자리 번호는 늘 내 등수와 같다(4-7절)."""
    counts = stats(conn, role, now)
    scores = {uid: score(c) for uid, c in counts.items()}
    joined = dict(conn.execute(select(users.c.id, users.c.created_at).where(users.c.id.in_(scores))).all())
    places = _ranks(scores)
    order = sorted(scores, key=lambda uid: (-scores[uid], uid != viewer, joined[uid], uid))
    return [(uid, counts[uid], scores[uid], places[uid]) for uid in order]


def _ranks(scores):
    """{user_id 또는 학회: 등수}. 등수는 나보다 점수가 높은 수 + 1이다."""
    ordered = sorted(scores.values(), reverse=True)
    return {uid: ordered.index(s) + 1 for uid, s in scores.items()}


def _me(table, viewer):
    """내 순위와 다음 목표(4-7절). 목표 등수는 10등 밖이면 10, 안이면 내 등수 − 1이고, 자리 그 번째 사람의 점수가 목표 점수다."""
    row = next((r for r in table if r[0] == viewer), None)
    if row is None:
        return {"total": len(table), "rank": None, "score": 0, "goal_rank": None, "goal_left": None, "progress": 0}
    _, _, points, place = row
    if place == 1:
        return {"total": len(table), "rank": 1, "score": points, "goal_rank": None, "goal_left": None, "progress": 100}
    goal = 10 if place > 10 else place - 1
    target = table[goal - 1][2]  # 앞 자리는 모두 나보다 점수가 높아서 target > points다
    return {
        "total": len(table), "rank": place, "score": points, "goal_rank": goal, "goal_left": target - points,
        "progress": points * 100 // target,  # 내림이다. 반올림이면 1등이 아닌데 100이 될 수 있다(리뷰)
    }
