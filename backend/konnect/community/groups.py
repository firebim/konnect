"""묶음과 참여한 활동(community 명세 4-2절, server.md S41).

리뷰·고른 활동·대화 주제는 그때의 프로그램 식별자(notices.id)를 적는다. 읽을 때 rep_id로 지금의 대표를 찾고,
대표의 series_key가 있으면 같은 series_key의 대표들이, 없거나 빈 값이면 대표 하나가 한 묶음이다.
처음부터 series_key를 읽으므로 11/4 묶기(collect) 뒤에 따로 할 일이 없다(2절 11/4).
묶음 키는 series_key(글)이거나 대표 식별자(정수)다.
"""

from datetime import date

from sqlalchemy import func, select, union
from sqlalchemy.dialects.postgresql import insert

from konnect.core import clock
from konnect.core.tables.community import activity_picks, chat_requests, reviews
from konnect.core.tables.notices import notices
from konnect.programs.query import brief, visible_ids


def keys(conn, ids):
    """{공지 식별자: 묶음 키}. 없는 식별자는 빠진다."""
    rep = notices.alias("rep")
    query = (
        select(notices.c.id, rep.c.id, func.nullif(rep.c.series_key, ""))
        .join_from(notices, rep, rep.c.id == notices.c.rep_id)
        .where(notices.c.id.in_(ids))
    )
    return {i: series or rep_id for i, rep_id, series in conn.execute(query)}


def reps(conn, group_keys):
    """{묶음 키: [대표 식별자]}."""
    out = {k: [k] for k in group_keys if isinstance(k, int)}
    series = [k for k in group_keys if isinstance(k, str)]
    query = select(notices.c.series_key, notices.c.id).where(notices.c.id == notices.c.rep_id, notices.c.series_key.in_(series))
    for k, rep_id in conn.execute(query):
        out.setdefault(k, []).append(rep_id)
    return out


def names(conn, viewer, group_keys):
    """{묶음 키: 보일 프로그램(programs `brief` 줄)}. 묶음의 대표 가운데 사람 번호 `viewer`에게 보이는 것에서
    게시일이 가장 늦은 하나다(4-2절, pick과 같은 순서). 보이는 대표가 없는 묶음은 빠진다."""
    found = reps(conn, group_keys)
    shown = {p["id"]: p for p in brief(conn, visible_ids(conn, viewer, [i for ids in found.values() for i in ids]))}
    out = {}
    for k, ids in found.items():
        if ps := [shown[i] for i in ids if i in shown]:
            out[k] = max(ps, key=_newest)
    return out


def _newest(p):
    """programs `_newest`와 같은 순서: 게시일이 늦을수록, 게시일을 모르면 맨 뒤, 같으면 나중에 넣은 공지가 크다."""
    return p["posted_at"] is not None, p["posted_at"] or date.min, p["id"]


def _auto():
    """리뷰·질문으로 들어온 활동(`user_id`, `program_id`). 리뷰는 숨긴 것을 넣고 지운 것을 뺀다.
    받은 대화 요청은 기타 질문과 차단으로 숨긴 요청을 뺀다(4-2절). 탈퇴한 사람은 번호가 빈 값이다(4-10절)."""
    r, c = reviews.c, chat_requests.c
    written = select(r.user_id, r.program_id).where(r.deleted_at.is_(None))
    return union(written, select(c.to_user, c.program_id).where(c.program_id.is_not(None), ~c.silent)).subquery()


def activities(conn, user_id, viewer=None):
    """참여한 활동(4-2절, 6-10절): [{"program": `brief` 줄, "picked", "auto"}]. 묶음마다 한 줄이고 프로그램은 `viewer`(없으면 그 사람)에게
    보일 대표다. 보이는 대표가 없는 묶음은 빠진다(사람 프로필은 보는 사람에게 보이는 것만, 6-12절).
    고른 것(`activity_picks`) + 리뷰를 쓴 것 + 받은 대화 요청. 순서는 게시일이 늦은 순이다(AI가 정함, pick과 같다)."""
    a = _auto()
    picked = conn.scalars(select(activity_picks.c.program_id).where(activity_picks.c.user_id == user_id)).all()
    auto = conn.scalars(select(a.c.program_id).where(a.c.user_id == user_id)).all()
    key = keys(conn, picked + auto)
    picked, auto = {key[i] for i in picked}, {key[i] for i in auto}
    items = [{"program": p, "picked": k in picked, "auto": k in auto} for k, p in names(conn, user_id if viewer is None else viewer, picked | auto).items()]
    return sorted(items, key=lambda item: _newest(item["program"]), reverse=True)


def people(conn, program_id, viewer):
    """`program_id`의 묶음을 참여한 활동으로 가진 사람 번호(3-7절 목록의 줄, 6-2절 `people_count`).
    보는 사람 자신은 없다. 탈퇴한 사람은 고른 것이 지워지고 리뷰·요청의 번호가 비어 없다(4-10절)."""
    key = keys(conn, [program_id]).get(program_id)
    if key is None:
        return set()
    ids = select(notices.c.id).where(notices.c.rep_id.in_(reps(conn, [key])[key]))
    a = _auto()
    picked = select(activity_picks.c.user_id).where(activity_picks.c.program_id.in_(ids))
    return set(conn.scalars(union(picked, select(a.c.user_id).where(a.c.program_id.in_(ids))))) - {None, viewer}


def set_picks(conn, user_id, ids):
    """직접 고른 것을 `ids`로 바꾼다(6-10절). 같은 식별자로 남는 줄만 고른 때(`added_at`)를 둔다.
    옛 식별자로 남긴 줄은 화면이 묶음의 이름 대표로 보내면 지우고 새로 넣는다(`added_at`은 읽는 곳이 없다). 보이는지는 부르는 쪽이 거른다."""
    c = activity_picks.c
    conn.execute(activity_picks.delete().where(c.user_id == user_id, c.program_id.not_in(ids)))
    if ids:
        rows = [{"user_id": user_id, "program_id": i, "added_at": clock.now()} for i in set(ids)]
        conn.execute(insert(activity_picks).values(rows).on_conflict_do_nothing())
