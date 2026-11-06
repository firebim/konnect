"""Board 글(v2-1106 명세 3-4절, server.md S63). 반응·홈 슬라이드와 채용 문의도 여기의 볼 수 있는 글(`visible`)을 쓴다.
졸업 정보 엔딩 크레딧(3-7절, S66)도 여기서 준다."""

from itertools import chain, zip_longest

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from konnect.account.profile import public_profile
from konnect.api.deps import api_error
from konnect.core import clock
from konnect.core.tables import SOCIETIES
from konnect.core.tables.account import users
from konnect.core.tables.community import board_posts, board_reactions, grad_credits

ANYONE = "누구나"  # 선후배 모임의 세부는 참여 조건이다. 이것 말고는 학회 이름이고 그 학회 회원만 참여한다(12-2절)
# 졸업생이 쓰는 종류의 세부(3-4절 표, 12-2절). 운영팀 행사의 세부는 자유 글이고 운영 명령으로 올린다
SUBS = {"event": ("특강", "멘토링", "네트워킹", "기타"), "job": ("인턴", "알바", "계약직", "정규직"),
        "occasion": ("결혼", "부고"), "meetup": ("학회", "학번", "취미"), "mixer": (ANYONE, *SOCIETIES)}
TABS = {"konnect": ("event", "job", "mixer"), "news": ("occasion", "meetup")}  # Konnect Board, Notice
PICKS = 5  # 재학생 홈 슬라이드 글 수(3-5절)
AUTHOR_ONLY = ("job", "occasion")  # 찜(구직 의사)과 축하·위로('누가 안 했나' 부담)는 민감해서 명단을 쓴 사람만 본다(12-3절)


def visible(role):
    """그 신분이 볼 수 있는 글. 숨긴 글은 쓴 사람에게도 보이지 않는다.
    졸업생이 아니면 선후배 모임, 대상이 재학생·누구나인 채용, 대상이 빈 값(운영팀)·재학생·누구나인 행사만 본다."""
    p = board_posts.c
    if role == "alumni":
        return p.hidden_at.is_(None)
    for_me = p.target.in_(("student", "anyone"))
    return and_(p.hidden_at.is_(None), or_(p.cat == "mixer", and_(p.cat == "job", for_me), and_(p.cat == "event", or_(p.target.is_(None), for_me))))


def listing(conn, viewer, role, tab):
    """탭의 글. 늦게 올린 것이 먼저이고, 마감일이 오늘(한국 날짜)보다 앞인 행사는 빠진다(상세는 열린다)."""
    return _current(conn, viewer, role, TABS[tab])


def detail(conn, viewer, role, post_id):
    """글 하나. 없거나 숨겼거나 볼 수 없으면 None이다."""
    found = _posts(conn, viewer, role, board_posts.c.id == post_id)
    return found[0] if found else None


def picks(conn, viewer, cat="all"):
    """재학생 홈 슬라이드(3-5절, 12-2절). 재학생이 볼 수 있는 Konnect Board 글에서 행사·채용·선후배 모임을 목록 순서대로 번갈아 놓고 앞의 5개다.
    모자라면 남은 쪽으로 채운다(v2 `boardPicks`). 졸업생에게도 같은 글을 준다.
    `cat`이 종류 하나면 다른 쪽을 읽지 않아 그 종류만 앞의 5개다(11-5절)."""
    # 쌓인 글을 다 읽지 않게 종류마다 5개까지만 읽는다
    lines = [_current(conn, viewer, "student", (c,), PICKS) for c in (TABS["konnect"] if cat == "all" else (cat,))]
    return [x for x in chain.from_iterable(zip_longest(*lines)) if x is not None][:PICKS]


def react(conn, viewer, role, post_id, on):
    """반응을 누르거나(`on`) 취소한다(3-4절). 두 번 눌러도 하나이고, 이미 그 상태여도 같은 응답이다. 볼 수 없는 글이면 None이다.
    대상이 재학생인 글은 졸업생이 누르지도 취소하지도 못해 403 `not_target`이다(10-2절, 12-2절). 볼 수 있는지를 먼저 본다.
    학회 선후배 모임은 그 학회 회원만 눌러 아니면 403 `society_only`다. 취소는 막지 않아 학회를 바꾼 사람도 빠질 수 있다(12-2절).
    글 줄을 FOR NO KEY UPDATE로 읽어 같은 글의 반응 요청끼리 차례로 하게 한다. 겹친 누르기·취소가 서로의 줄을 못 보고
    마지막 요청과 다르게 남거나 모순된 수를 주지 않게 하고, 쓴 사람의 탈퇴로 글이 함께 지워지는 것도 막아 외래 키 오류(500)가 나지 않는다."""
    p = board_posts.c
    r = board_reactions.c
    found = conn.execute(select(p.target, p.cat, p.sub).where(p.id == post_id, visible(role)).with_for_update(key_share=True)).first()
    if found is None:
        return None
    if role == "alumni" and found.target == "student":
        raise api_error(403, "not_target")
    if on and found.cat == "mixer" and found.sub != ANYONE and conn.scalar(select(users.c.society).where(users.c.id == viewer)) != found.sub:
        raise api_error(403, "society_only")
    if on:
        conn.execute(insert(board_reactions).values(post_id=post_id, user_id=viewer, created_at=clock.now()).on_conflict_do_nothing())
    else:
        conn.execute(board_reactions.delete().where(r.post_id == post_id, r.user_id == viewer))
    return {"reactions": conn.scalar(select(func.count()).where(r.post_id == post_id)), "reacted": on}


def people(conn, viewer, role, post_id):
    """글에 반응한 사람(12-3절). 볼 수 없는 글이면 None이고, 채용·경조사를 쓴 사람이 아니면 403 `not_author`다.
    내가 맨 위, 그 뒤는 먼저 누른 순서다. 다른 사람의 이름은 여기서 가려 화면이 원래 이름을 받지 못한다. 사람 번호도 주지 않는다."""
    p = board_posts.c
    r = board_reactions.c
    u = users.c
    found = conn.execute(select(p.cat, p.author_id).where(p.id == post_id, visible(role))).first()
    if found is None:
        return None
    if found.cat in AUTHOR_ONLY and found.author_id != viewer:
        raise api_error(403, "not_author")
    rows = conn.execute(
        select(u.id, u.name, u.adm_year, u.role, u.society)
        .join_from(board_reactions, users, r.user_id == u.id)
        .where(r.post_id == post_id)
        .order_by((u.id == viewer).desc(), r.created_at, u.id)
    )
    return [
        {"name": (x.name or "") if x.id == viewer else f"{(x.name or '')[:1]}○○", "adm_year": x.adm_year, "role": x.role,
         "society": x.society, "me": x.id == viewer}
        for x in rows
    ]


def grads(conn):
    """올해(한국 날짜의 연도) 졸업 정보(3-7절). 학회는 SOCIETIES 순서, 사람은 넣은 순서이고 사람이 없는 학회는 뺀다."""
    year = clock.today().year
    g = grad_credits.c
    names = {s: [] for s in SOCIETIES}
    for x in conn.execute(select(g.society, g.name).where(g.year == year).order_by(g.id)):
        names[x.society].append(x.name)
    groups = [{"society": s, "names": n} for s, n in names.items() if n]
    return {"year": year, "total": sum(len(x["names"]) for x in groups), "groups": groups}


def write(conn, author, post):
    """졸업생의 글을 넣고 번호를 준다. 칸 검사는 API가 했다. 빈 일시·장소는 빈 값으로 둔다."""
    values = post | {"schedule": post.get("schedule") or None}
    return conn.scalar(
        board_posts.insert().values(author_id=author, created_at=clock.now(), **values).returning(board_posts.c.id)
    )


def edit(conn, viewer, role, post_id, values):
    """내 글의 제목·일시·내용을 고치고 고친 글을 준다(13절). 볼 수 없는 글이면 None이다. 올린 때·반응·대화 요청은 그대로다."""
    if not _own(conn, viewer, role, post_id):
        return None
    conn.execute(board_posts.update().where(board_posts.c.id == post_id).values(values | {"schedule": values["schedule"] or None}))
    return detail(conn, viewer, role, post_id)


def remove(conn, viewer, role, post_id):
    """내 글을 지운다(13절). 볼 수 없는 글이면 None이다. 반응은 함께 지워지고 그 글로 보낸 대화 요청은 남아 글 번호만 빈다(외래 키)."""
    if not _own(conn, viewer, role, post_id):
        return None
    conn.execute(board_posts.delete().where(board_posts.c.id == post_id))
    return True


def _own(conn, viewer, role, post_id):
    """볼 수 있는 글이면 True이고 글 줄을 FOR UPDATE로 잠근다. 쓴 사람이 아니면(운영팀 행사 포함) 403 `not_author`다.
    겹친 고치기·지우기와 반응은 차례로 하고, 앞 요청이 지운 글은 기다린 뒤 다시 읽어 없는 글(None)이 된다."""
    p = board_posts.c
    found = conn.execute(select(p.author_id).where(p.id == post_id, visible(role)).with_for_update()).first()
    if found is None:
        return False
    if found.author_id != viewer:
        raise api_error(403, "not_author")
    return True


def _current(conn, viewer, role, cats, limit=None):
    p = board_posts.c
    return _posts(conn, viewer, role, p.cat.in_(cats), or_(p.due.is_(None), p.due >= clock.today()), limit=limit)


def _posts(conn, viewer, role, *where, limit=None):
    from konnect.community import chat  # chat이 이 파일을 가져오므로 위에서 가져오지 못한다

    p = board_posts.c
    r = board_reactions.c
    count = select(func.count()).where(r.post_id == p.id).scalar_subquery()
    reacted = select(r.post_id).where(r.post_id == p.id, r.user_id == viewer).exists()
    rows = conn.execute(
        select(board_posts, count.label("reactions"), reacted.label("reacted"))
        .where(visible(role), *where)
        .order_by(p.created_at.desc(), p.id.desc())
        .limit(limit)
    ).all()
    authors = public_profile(conn, [x.author_id for x in rows if x.author_id is not None])
    asked = chat.post_requests(conn, viewer, [x.id for x in rows])  # 채용 문의(v2-1106 3-6절)
    return [
        {
            "id": x.id, "cat": x.cat, "sub": x.sub, "target": x.target, "title": x.title, "schedule": x.schedule,
            "due": x.due, "host": x.host, "author": authors.get(x.author_id), "body": x.body,
            "created_at": x.created_at.astimezone(clock.KST), "reactions": x.reactions, "reacted": x.reacted,
            "mine": x.author_id == viewer, "request": asked.get(x.id),
        }
        for x in rows
        if x.author_id is None or x.author_id in authors  # 글을 읽은 뒤 쓴 사람의 탈퇴(글도 지워짐)가 먼저 확정됐으면 없는 글이다
    ]
