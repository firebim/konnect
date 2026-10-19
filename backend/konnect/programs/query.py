"""programs DB 읽기·쓰기(programs 명세 9절). 보이는 프로그램 읽기(4-1·4-2·5절, server.md S23)와
다른 모듈이 부르는 지우기 둘(4-9절, S22)이 있다."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, distinct, func, or_, select

from konnect.core import clock
from konnect.core.tables.notices import notice_facts, notices
from konnect.core.tables.programs import program_views, saved_programs, task_checks

# collect가 낸 한국어 카테고리 이름 → API 키(5절). base 7절의 키 표와 같다. "화면에서 뺌"은 프로그램이 아니다(4-1절).
CATEGORY_KEYS = {"장학": "sch", "취업·인턴": "job", "국제교류": "intl", "교내활동": "club", "학사·전공": "acad", "한국어·문화": "kor"}


def read(conn, intl, ids=None, open_only=False):
    """보이는 프로그램(4-1절, 4-2절의 카테고리·한국어·문화 거르기) 줄 목록. 순서는 정하지 않는다.

    `intl`은 유학생 재학생이면 참이다(한국어·문화가 보인다). `ids`를 주면 그 공지들의 지금 대표만 읽는다(4-1절).
    마감이 지난 것도 `closed`를 달고 들어 있다. `open_only`면 지난 것을 뺀다(홈 목록·추천·건수, 4-2절).
    """
    now = clock.now()
    views, saved = _counts(program_views), _counts(saved_programs)
    hidden = ["화면에서 뺌"] if intl else ["화면에서 뺌", "한국어·문화"]
    query = (
        select(
            *notices.c["id", "title", "dept", "category", "posted_at", "fetched_at", "is_pinned", "url"],
            *notices.c["series_key", "info_location"],
            *notice_facts.c["apply_start", "apply_end", "facts"],
            func.coalesce(views.c.users, 0).label("views"),
            func.coalesce(saved.c.users, 0).label("saved_count"),
        )
        .select_from(
            notices.outerjoin(notice_facts)  # facts 줄이 없는 공지도 프로그램이다(5절)
            .outerjoin(views, views.c.rep_id == notices.c.id)
            .outerjoin(saved, saved.c.rep_id == notices.c.id)
        )
        .where(notices.c.id == notices.c.rep_id, or_(notices.c.category.is_(None), notices.c.category.not_in(hidden)))
    )
    if ids is not None:
        n = notices.alias("n")
        query = query.where(notices.c.id.in_(select(n.c.rep_id).where(n.c.id.in_(ids))))
    if open_only:
        query = query.where(_maybe_open(now))
    rows = [_program(dict(row), now) for row in conn.execute(query).mappings()]
    return [p for p in rows if not p["closed"]] if open_only else rows


def _counts(table):
    """대표마다 기록을 남긴 사람 수(`rep_id`, `users`). 같은 사람의 기록이 한 대표로 겹치면 하나로 센다(4-1절)."""
    n = notices.alias("n")
    return (
        select(n.c.rep_id, func.count(distinct(table.c.user_id)).label("users"))
        .join_from(table, n, n.c.id == table.c.program_id)
        .group_by(n.c.rep_id)
        .subquery()
    )


def _maybe_open(now):
    """마감이 지난 것을 SQL에서 먼저 뺀다. 1년치 공지의 facts를 다 읽지 않으려는 것이다. 마감 모름은 `_closed`와 같고,
    마감이 있으면 날짜만 글자로 견줘 오늘 마감을 시각과 관계없이 남긴다. 남은 줄의 마지막 판단은 `_closed`다."""
    end = notice_facts.c.apply_end
    cutoff = now.date() - timedelta(days=60)
    unknown = or_(
        notices.c.is_pinned,
        notices.c.posted_at >= cutoff,
        and_(notices.c.posted_at.is_(None), notices.c.fetched_at >= datetime.combine(cutoff, time(), clock.KST)),
    )
    return or_(end >= now.date().isoformat(), and_(end.is_(None), unknown))


def _program(p, now):
    facts = p["facts"] or {}
    p["category"] = CATEGORY_KEYS.get(p["category"])  # 표에 없는 이름은 빈 값처럼 다룬다(5절)
    p["apply_start"] = p["apply_start"] and p["apply_start"][:10]  # 시각이 있어도 날짜만(6-1절)
    return p | {"summary": facts.get("summary"), "info": facts.get("info"), "closed": _closed(p, now)}


def _closed(p, now):
    """마감이 지났나(4-2절, DIFF-290). 마감을 모르면 고정이 풀릴 때까지, 아니면 게시일(모르면 처음 받은 날)부터
    60일 남기고 그 뒤로는 지난 것으로 본다(DIFF-260). 게시일 + 60일을 시각 없는 마감일처럼 본다(AI가 정함)."""
    end = p["apply_end"]
    if end is None:
        if p["is_pinned"]:
            return False
        start = p["posted_at"] or p["fetched_at"].astimezone(clock.KST).date()  # DB 시각은 UTC로 온다(S7)
        return start + timedelta(days=60) < now.date()
    if "T" in end:  # 한국 시간, 시간대 표시 없음(5절)
        return datetime.fromisoformat(end).replace(tzinfo=clock.KST) < now
    return date.fromisoformat(end) < now.date()


def forget_user(conn, user_id):
    """탈퇴·해지(account delete_user)가 부른다. 조회 기록도 개인정보라 지우고 그만큼 조회 수가 준다(4-9절).

    users 줄을 FOR UPDATE로 잠근 거래 안에서 부른다. 아니면 그사이 같은 사람의 새 줄이 들어와 users 삭제가 막힌다(S17).
    """
    forget_student_plans(conn, user_id)
    conn.execute(program_views.delete().where(program_views.c.user_id == user_id))


def forget_student_plans(conn, user_id):
    """졸업생으로 바꿀 때 account가 부른다. 담기·체크만 지우고 조회 기록은 둔다(4-9절, DIFF-181).

    역할을 바꾸는 UPDATE 뒤에 같은 거래에서 부른다. 담기·체크 쪽은 users 줄을 FOR SHARE로 읽어 재학생인지 본다(S26).
    """
    for table in (saved_programs, task_checks):
        conn.execute(table.delete().where(table.c.user_id == user_id))
