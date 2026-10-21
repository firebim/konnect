"""리뷰 쓰기·고치기·지우기와 리뷰 하나(community 명세 4-3절, 6-4·6-5절, server.md S42).

한 묶음(4-2절)에 한 사람 하나다. 지우기를 미룬 리뷰(`deleted_at`)는 쓴 사람을 포함한 모두에게 없는 리뷰다.
남이 쓴 숨긴 리뷰도 없는 리뷰로 다뤄, 고치기·지우기도 404다(있는지 드러내지 않게, AI가 정함).
"""

from sqlalchemy import func, select, update

from konnect.account.profile import public_profile
from konnect.api.deps import api_error
from konnect.community import groups
from konnect.community.reports import add as add_report
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import reports, review_helpful, reviews
from konnect.core.tables.notices import notices
from konnect.programs.query import visible_ids


def mine_in_group(conn, user_id, program_id):
    """`program_id`의 묶음에 있는 내 리뷰(`id`, `hidden`). 숨기지 않은 것 가운데 가장 최근, 없으면 숨긴 것이다(6-3절 `my_review_id`)."""
    key = groups.keys(conn, [program_id])[program_id]
    ids = select(notices.c.id).where(notices.c.rep_id.in_(groups.reps(conn, [key])[key]))
    r = reviews.c
    hidden = r.hidden_at.is_not(None)
    query = select(r.id, hidden.label("hidden")).where(r.user_id == user_id, r.program_id.in_(ids), r.deleted_at.is_(None))
    return conn.execute(query.order_by(hidden, r.created_at.desc(), r.id.desc()).limit(1)).first()


def write(conn, user_id, values):
    """리뷰를 넣고 번호를 준다. `values`는 검사를 마친 6-5절 요청이다."""
    # users 줄을 배타 잠금으로 읽어 같은 사람의 쓰기 둘이 겹쳐 한 묶음에 둘이 되지 않게 하고,
    # 탈퇴(forget_user) 뒤에 줄이 들어가 users 삭제가 막히지 않게 한다(S41 PUT /api/me/activities와 같다)
    if conn.scalar(select(users.c.id).where(users.c.id == user_id).with_for_update()) is None:
        raise api_error(401, "not_logged_in")
    if not visible_ids(conn, user_id, [values["program_id"]]):
        raise api_error(404, "program_not_found")
    if found := mine_in_group(conn, user_id, values["program_id"]):
        raise api_error(409, "review_exists", review_id=found.id, hidden=found.hidden)
    now = clock.now()
    row = {"user_id": user_id, "verified": False, "view_count": 0, "created_at": now, "updated_at": now}
    row["completed_at"] = now if values["tip"] else None
    return conn.scalar(reviews.insert().values(values | row).returning(reviews.c.id))


def edit(conn, user_id, review_id, values):
    """보낸 칸만 바꾼다(6-5절). 팁을 처음 채운 때만 `completed_at`을 적는다(4-3절. 다른 칸은 늘 차 있다)."""
    r = _mine(conn, user_id, review_id)
    if r.hidden_at is not None:
        raise api_error(403, "hidden_review")
    _program(conn, user_id, r.program_id)  # 4xx도 확정되므로 쓰기 전에 본다
    values = values | {"updated_at": clock.now()}
    if values.get("tip", r.tip):
        values["completed_at"] = func.coalesce(reviews.c.completed_at, clock.now())
    conn.execute(update(reviews).where(reviews.c.id == r.id).values(values))


def delete(conn, user_id, review_id):
    """지운다(4-3절). 도움이 됐어요는 함께 지워지고 신고 줄은 리뷰 번호만 빈다(테이블의 ON DELETE).
    처리 전 신고가 있으면 `deleted_at`만 적고, 운영팀이 처리 끝남을 적은 뒤 5절 문장으로 지운다.
    프로그램이 보이지 않게 됐어도 쓴 사람은 지울 수 있다(AI가 정함)."""
    r = _mine(conn, user_id, review_id)
    pending = select(reports.c.id).where(reports.c.review_id == r.id, reports.c.done_at.is_(None)).exists()
    if conn.scalar(select(pending)):
        conn.execute(update(reviews).where(reviews.c.id == r.id).values(deleted_at=clock.now()))
    else:
        conn.execute(reviews.delete().where(reviews.c.id == r.id))


def report(conn, user_id, review_id):
    """리뷰를 신고한다(6-7절). 메일로 알릴 신고 번호 또는 None이다(`reports.add`).
    내 리뷰는 아무것도 하지 않는다(화면에 메뉴가 없다, 2026-10-21 개발자 정함). 보이지 않는 프로그램은 `view`와 같은 404다."""
    r = _get(conn, user_id, review_id)
    if r.user_id == user_id:
        return None
    _program(conn, user_id, r.program_id)
    return add_report(conn, user_id, "review", review_id)


def view(conn, viewer, review_id):
    """리뷰 하나(6-4절). 남이 열 때마다 조회수가 1 늘고, 누가 열었는지는 남기지 않는다(4-3절)."""
    r = _get(conn, viewer, review_id)
    program = _program(conn, viewer, r.program_id)
    mine = r.user_id == viewer
    if not mine:
        conn.execute(update(reviews).where(reviews.c.id == r.id).values(view_count=reviews.c.view_count + 1))
    h = review_helpful.c
    helpful, helped = conn.execute(select(func.count(), func.bool_or(h.user_id == viewer)).where(h.review_id == r.id)).one()
    return {
        "id": r.id,
        "program": program,
        "author": public_profile(conn, [r.user_id]).get(r.user_id),  # 탈퇴한 사람은 None이다(6-1절)
        "mine": mine,
        **{k: r._mapping[k] for k in ("term", "score", "recommend", "body", "tip", "verified")},
        "complete": r.tip != "",
        "hidden": r.hidden_at is not None,
        "helpful_count": helpful,
        "helped_by_me": bool(helped),
        "views": r.view_count if mine else None,
    }


def _get(conn, viewer, review_id, lock=False):
    """없는 리뷰, 지운 리뷰, 남이 쓴 숨긴 리뷰는 404다(6-1절)."""
    query = select(reviews).where(reviews.c.id == review_id, reviews.c.deleted_at.is_(None))
    r = conn.execute(query.with_for_update() if lock else query).first()
    if r is None or (r.hidden_at is not None and r.user_id != viewer):
        raise api_error(404, "review_not_found")
    return r


def _mine(conn, user_id, review_id):
    """고치기·지우기. 줄을 잠가 읽어, 확인과 쓰기 사이에 신고 넣기(S44)나 운영팀의 숨김이 끼어 처리 전 신고가 있는 리뷰를
    지우거나 숨긴 리뷰를 고치지 않게 한다. GET은 잠그지 않는다. 잠그면 그동안 도움이 됐어요·신고 넣기가 기다린다(S42 리뷰)."""
    r = _get(conn, user_id, review_id, lock=True)
    if r.user_id != user_id:
        raise api_error(403, "not_mine")
    return r


def _program(conn, viewer, program_id):
    """보는 사람에게 보일 묶음의 이름(4-2절). 보이는 대표가 없으면 404다."""
    key = groups.keys(conn, [program_id])[program_id]
    if (p := groups.names(conn, viewer, [key]).get(key)) is None:
        raise api_error(404, "program_not_found")
    return p
