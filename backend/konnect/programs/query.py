"""programs DB 읽기·쓰기(programs 명세 9절). 보이는 프로그램 읽기(4-1·4-2·5절, server.md S23), 활동 고르기 찾기(6-9절, S29),
담기·준비할 일 체크(4-8절, S26), 조회 기록(4-8절, S25), 판정 순서(`judged`, S24·S25), 다른 모듈이 부르는 지우기 둘(4-9절, S22)과
이름 등·보이는지 거르기·판정·담은 것(8절, S38)이 있다."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, case, distinct, exists, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on, insert

from konnect.account import profile
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.notices import boards, notice_facts, notice_files, notices
from konnect.core.tables.programs import program_views, saved_programs, task_checks
from konnect.programs import judge

# collect가 낸 한국어 카테고리 이름 → API 키(5절). base 7절의 키 표와 같다. "화면에서 뺌"은 프로그램이 아니다(4-1절).
CATEGORY_KEYS = {"장학": "sch", "취업·인턴": "job", "국제교류": "intl", "교내활동": "club", "학사·전공": "acad", "한국어·문화": "kor"}


def read(conn, intl, ids=None, open_only=False):
    """보이는 프로그램(4-1절, 4-2절의 카테고리·한국어·문화 거르기) 줄 목록. 순서는 정하지 않는다.

    `intl`은 유학생 재학생이면 참이다(한국어·문화가 보인다). `ids`를 주면 그 공지들의 지금 대표만 읽는다(4-1절).
    마감이 지난 것도 `closed`를 달고 들어 있다. `open_only`면 지난 것을 뺀다(홈 목록·추천·건수, 4-2절).
    """
    now = clock.now()
    views, saved = _counts(program_views), _counts(saved_programs)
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
        .where(_shown(intl))
    )
    if ids is not None:
        n = notices.alias("n")
        query = query.where(notices.c.id.in_(select(n.c.rep_id).where(n.c.id.in_(ids))))
    if open_only:
        query = query.where(_maybe_open(now))
    rows = [_program(dict(row), now) for row in conn.execute(query).mappings()]
    return [p for p in rows if not p["closed"]] if open_only else rows


def _shown(intl):
    """보이는 프로그램: 대표 공지 가운데 화면에서 뺀 것과 보이지 않는 한국어·문화(유학생 재학생에게만)를 뺀다(4-1·4-2절)."""
    hidden = ["화면에서 뺌"] if intl else ["화면에서 뺌", "한국어·문화"]
    return and_(
        notices.c.id == notices.c.rep_id,
        or_(notices.c.category.is_(None), notices.c.category.not_in(hidden)),
        # 끈 게시판(boards.enabled 거짓)의 공지는 이미 적재돼 있어도 보이지 않는다(2026-10-25-scope-mis-students.md).
        notices.c.board_key.in_(select(boards.c.key).where(boards.c.enabled)),
    )


def brief(conn, ids):
    """community·notify가 부르는 이름 등(8절). `ids`의 지금 대표마다 한 줄이고 `id`는 대표다(4-1절).
    사람마다 보이는지는 거르지 않는다(`visible_ids`). 화면에서 뺀 공지는 프로그램이 아니라 없다."""
    keys = ["id", "title", "category", "dept", "posted_at", "apply_end", "closed", "saved_count"]
    return [{k: p[k] for k in keys} for p in read(conn, True, ids)]  # True: 한국어·문화도 거르지 않는다


def visible_ids(conn, user, ids):
    """`ids` 가운데 사람 번호 `user`에게 보이는 것(8절). 지금 대표가 `read`처럼 보이면 남고, 마감이 지난 것도 남는다.
    신분은 pick처럼 졸업생이면 유학생이 아닌 것으로 본다(S29). 없는 사람 번호(탈퇴)도 같다. 순서는 받은 그대로다."""
    intl = conn.scalar(select(users.c.is_intl).where(users.c.id == user, users.c.role == "student"))
    n = notices.alias("n")
    shown = set(conn.scalars(select(n.c.id).where(n.c.id.in_(ids), n.c.rep_id.in_(select(notices.c.id).where(_shown(intl))))))
    return [i for i in ids if i in shown]


def pick(conn, intl, q, category):
    """활동 고르기(6-9절): 마감이 지난 것을 포함한 보이는 프로그램 가운데 `q`가 제목·부서에 들어 있는 것을 게시일이 늦은 순
    50개 준다. 영문 대소문자는 가리지 않는다(홈 검색과 같다, 3-2절). LIKE가 아니라 strpos로 찾아 `%`·`_`도 글자 그대로다.
    `category`는 API 키나 None이다. 같은 `series_key`는 거른 뒤 게시일이 가장 늦은 것 하나만 준다(2026-10-21 개발자 정함)."""
    has_q = [func.strpos(func.lower(col), func.lower(q)) > 0 for col in (notices.c.title, notices.c.dept)]
    query = select(*notices.c["id", "title", "category", "dept", "posted_at"]).where(_shown(intl), or_(*has_q))
    if category is not None:
        query = query.where(notices.c.category == {v: k for k, v in CATEGORY_KEYS.items()}[category])
    key = func.nullif(notices.c.series_key, "")  # 묶지 못한 공지(빈 값)는 각각 하나다
    alone = case((key.is_(None), notices.c.id))
    latest = query.ext(distinct_on(key, alone)).order_by(key, alone, *_newest(notices)).subquery()
    rows = conn.execute(select(latest).order_by(*_newest(latest)).limit(50)).mappings()
    return [dict(p) | {"category": CATEGORY_KEYS.get(p["category"])} for p in rows]


def _newest(t):
    """게시일이 늦은 순. 게시일을 모르면 맨 뒤, 같으면 나중에 넣은 공지가 앞이다(AI가 정함)."""
    return t.c.posted_at.desc().nulls_last(), t.c.id.desc()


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
    until_filled = facts.get("until_filled") is True  # 마감 날짜 없이 채용 시까지(화면은 '채용 시 마감')
    return p | {"summary": facts.get("summary"), "info": facts.get("info"), "until_filled": until_filled, "closed": _closed(p, now)}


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


def saved_count(conn, rep_id):
    """이 대표를 담은 사람 수(4-8절). `read`와 같게 센다."""
    s = _counts(saved_programs)
    return conn.scalar(select(s.c.users).where(s.c.rep_id == rep_id)) or 0


def my_saved(conn, user_id):
    """{지금 대표: 알림 값} 내가 담은 것 전부(6-2절). 옛 식별자로 남긴 줄과 겹친 줄을 맞추는 규칙은 `_saved`다."""
    return {rep: notify for rep, (notify, _) in _saved(conn, user_id).items()}


def _saved(conn, user_id):
    """{지금 대표: (알림 값, 담은 시각)}. 옛 식별자로 남긴 줄도 지금 대표로 맞추고(4-1절), 한 대표로 줄이 겹치면
    하나로 보고 하나라도 알림을 켰으면 켠 것, 담은 시각은 먼저 담은 때로 본다(AI가 정함)."""
    n = notices.alias("n")
    query = (
        select(n.c.rep_id, func.bool_or(saved_programs.c.notify), func.min(saved_programs.c.saved_at))
        .join_from(saved_programs, n, n.c.id == saved_programs.c.program_id)
        .where(saved_programs.c.user_id == user_id)
        .group_by(n.c.rep_id)
    )
    return {rep: (notify, at) for rep, notify, at in conn.execute(query)}


def saved_plans(conn, user_id):
    """notify가 부르는 담은 것 전부(8절). 마감이 지난 것도 있고, 담은 뒤 보이지 않게 된 것은 없다(plans와 같다, S26 리뷰).
    대표 찾기·마감 지남·할 일 글자 맞추기는 `_saved`·`read`·`tasks`로 목록·달력과 같게 한다. 순서는 정하지 않는다."""
    mine = _saved(conn, user_id)
    intl = conn.scalar(select(users.c.is_intl).where(users.c.id == user_id, users.c.role == "student"))
    out = []
    for p in read(conn, intl, list(mine)):
        notify, saved_at = mine[p["id"]]
        # shortcut: 담은 프로그램마다 체크를 한 번씩 읽는다(plans와 같다). 담은 수가 수십을 넘으면 한 문장으로 읽는다
        todo = [{k: t[k] for k in ("no", "date", "text", "done")} for t in tasks(p, checks(conn, user_id, p["id"]))]
        out.append({k: p[k] for k in ("id", "title", "apply_end", "closed")} | {"notify": notify, "saved_at": saved_at, "tasks": todo})
    return out


def verdicts(conn, user, ids):
    """{지금 대표: 6-2절 `verdict`}(8절). 목록과 같은 `judged`로 판정하고, `brief`처럼 지금 대표마다 하나이며
    보이지 않는 것(`read`)은 없다. 졸업생과 없는 사람 번호(탈퇴)는 판정 함수가 받지 않아 빈 dict다."""
    if conn.scalar(select(users.c.role).where(users.c.id == user)) != "student":
        return {}
    me = profile.read_me(conn, user)
    return {item["id"]: verdict for item, verdict, _ in judged(conn, me, read(conn, me["student"]["is_intl"], ids), {})}


def files(conn, ids):
    """{공지 id: [`notice_files` 줄(`status`, `has_text`)]}. 원문 확인 필요(`judge.needs_original`)에 넘긴다."""
    out = {}
    query = select(*notice_files.c["notice_id", "status", "has_text"]).where(notice_files.c.notice_id.in_(ids))
    for f in conn.execute(query).mappings():
        out.setdefault(f["notice_id"], []).append(f)
    return out


def judged(conn, me, found, mine):
    """[(6-2절 줄, 판정, 판정 줄)]. 목록·상세·판정 물어보기·건수·`verdicts`가 같은 순서(파일 → 원문 확인 필요 → 판정)로
    판정하게 하나로 둔다(S24 리뷰). `me`는 `profile.read_me`, `found`는 `read`의 줄, `mine`은 `my_saved`다.
    줄에는 상세가 쓰는 `needs_original`·`original_blocked`도 있다."""
    got = files(conn, [p["id"] for p in found])
    out = []
    for p in found:
        original = judge.needs_original(p["info_location"], got.get(p["id"], []))
        verdict, rows = judge.judge(p["facts"], me, original, p["info_location"])
        told = judge.explain(verdict, rows, me)
        # '담당자 문의 필요' 카드 말풍선의 조건 이름(v2 checkWhy): 확인 필요 칩의 이름을 줄 순서대로 한 번씩
        check = list(dict.fromkeys(c["label"] for c in told["conds"] if c["state"] == "unknown")) if verdict == "check" else []
        blocked = judge.original_blocked(p["info_location"], got.get(p["id"], []))
        item = p | {"needs_original": original, "original_blocked": blocked, "saved": p["id"] in mine, "notify": mine.get(p["id"]), "verdict": verdict,
                    "reason": told["reason"], "check_conds": check}
        out.append((item, verdict, rows))
    return out


def is_saved(conn, user_id, rep_id):
    return conn.scalar(select(exists().where(_mine(saved_programs, user_id, rep_id))))


def others(conn, rep_id):
    """같은 공지로 묶인 다른 글(이 대표를 가리키는 줄)의 [{dept, url}]. 원문 주소가 없는 줄은 뺀다(10/25 사용자: 중복 공지는 합집합)."""
    n = notices.c
    query = select(n.dept, n.url).where(n.rep_id == rep_id, n.id != rep_id, n.url.is_not(None)).order_by(n.id)
    return [dict(r) for r in conn.execute(query).mappings()]


def views(conn, rep_id):
    """이 대표를 열어 본 사람 수(4-8절). `read`와 같게 센다."""
    v = _counts(program_views)
    return conn.scalar(select(v.c.users).where(v.c.rep_id == rep_id)) or 0


def view(conn, user_id, rep_id):
    """상세를 처음 열면 조회 기록을 남긴다(4-8절). 대표가 바뀌기 전 식별자로 남긴 줄이 있으면 처음이 아니다(4-1절).
    거의 동시에 두 번 열면 둘 다 줄이 없다고 보므로 ON CONFLICT로 넣는다(기본 키 충돌 500, S22 리뷰)."""
    if not conn.scalar(select(exists().where(_mine(program_views, user_id, rep_id)))):
        row = {"user_id": user_id, "program_id": rep_id, "viewed_at": clock.now()}
        conn.execute(insert(program_views).values(row).on_conflict_do_nothing())


def checks(conn, user_id, rep_id):
    """{(할 일 순서, 끝냈을 때의 할 일 글자)}. 대표가 바뀌기 전 식별자로 남긴 줄도 들어 한 순서에 둘일 수 있다(4-1절)."""
    query = select(task_checks.c.task_no, task_checks.c.task_text).where(_mine(task_checks, user_id, rep_id))
    return {tuple(row) for row in conn.execute(query)}


def tasks(p, done):
    """준비할 것(4-8절). 상세·달력·`saved_plans`가 같이 쓴다. `p`는 `read`의 줄, `done`은 `checks`다.
    끝낸 표시의 글자가 지금 글자와 다르면 다시 추출된 것이라 끝내지 않은 것이다."""
    end = p["apply_end"] and p["apply_end"][:10]
    return [
        {"no": t["ord"], "date": t["date"], "text": t["text"], "done": (t["ord"], t["text"]) in done}
        | {"is_deadline": end is not None and t["date"] == end}
        for t in (p["facts"] or {}).get("tasks") or []
    ]


def save(conn, user_id, rep_id, notify):
    """담기(4-8절). 담았으면 알림 값만 바꾸고 담은 날(`saved_at`)은 둔다."""
    row = {"user_id": user_id, "program_id": rep_id, "notify": notify, "saved_at": clock.now()}
    _put(conn, saved_programs, _mine(saved_programs, user_id, rep_id), row, {"notify": notify})


def unsave(conn, user_id, rep_id):
    """담기 해제. 준비할 일 체크(`task_checks`)는 둔다(4-8절)."""
    conn.execute(saved_programs.delete().where(_mine(saved_programs, user_id, rep_id)))


def check_task(conn, user_id, rep_id, task_no, text):
    """준비할 일을 끝냄. 그때의 할 일 글자를 함께 둔다(4-8절)."""
    changes = {"task_text": text, "done_at": clock.now()}
    mine = and_(_mine(task_checks, user_id, rep_id), task_checks.c.task_no == task_no)
    _put(conn, task_checks, mine, {"user_id": user_id, "program_id": rep_id, "task_no": task_no} | changes, changes)


def uncheck_task(conn, user_id, rep_id, task_no):
    conn.execute(task_checks.delete().where(_mine(task_checks, user_id, rep_id), task_checks.c.task_no == task_no))


def _mine(table, user_id, rep_id):
    """그 사람이 이 대표에 남긴 줄. 대표가 바뀌기 전 식별자로 남긴 줄도 든다(4-1절, S22 리뷰)."""
    return and_(table.c.user_id == user_id, table.c.program_id.in_(select(notices.c.id).where(notices.c.rep_id == rep_id)))


def _put(conn, table, mine, row, changes):
    """같은 대표의 줄이 있으면 그 줄을 고치고, 없을 때만 지금 대표로 넣는다. 그래야 한 대표에 줄이 둘 생기지 않는다.
    거의 동시에 두 번 누르면 둘 다 줄이 없다고 보므로 ON CONFLICT로 넣는다(기본 키 충돌 500, S22 리뷰)."""
    if not conn.execute(table.update().where(mine).values(changes)).rowcount:
        key = [c.name for c in table.primary_key]
        conn.execute(insert(table).values(row).on_conflict_do_update(index_elements=key, set_=changes))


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
