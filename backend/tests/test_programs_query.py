"""programs DB 함수(server.md S22·S23, programs 명세 4-1·4-2·4-9·5절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import date, datetime, timedelta
from itertools import count

import pytest
from sqlalchemy import func, select
from test_tables_account import AT, add_user, rejected
from test_tables_notices import BOARD, add_notice, board  # noqa: F401  board는 시험 도구다

from konnect.account.profile import INTERESTS
from konnect.core import clock
from konnect.core.clock import KST
from konnect.core.tables.account import users
from konnect.core.tables.notices import boards, notice_facts, notices
from konnect.core.tables.programs import program_views, saved_programs, task_checks
from konnect.extract.facts import CATEGORIES
from konnect.programs.query import CATEGORY_KEYS, _maybe_open, brief, forget_student_plans, forget_user, read, saved_plans, visible_ids

ALL = {"saved_programs": 1, "program_views": 1, "task_checks": 1}


def record(conn, uid, pid):
    """담기·조회·준비할 일 체크를 한 줄씩 남긴다."""
    conn.execute(saved_programs.insert().values(user_id=uid, program_id=pid, notify=True, saved_at=AT))
    conn.execute(program_views.insert().values(user_id=uid, program_id=pid, viewed_at=AT))
    conn.execute(task_checks.insert().values(user_id=uid, program_id=pid, task_no=1, task_text="서류 내기", done_at=AT))


def rows(conn, uid):
    tables = (saved_programs, program_views, task_checks)
    return {t.name: conn.scalar(select(func.count()).select_from(t).where(t.c.user_id == uid)) for t in tables}


def views(conn, pid):
    return conn.scalar(select(func.count()).select_from(program_views).where(program_views.c.program_id == pid))


@pytest.fixture
def two_users(conn, board):
    """같은 프로그램에 기록을 남긴 나와 다른 사람."""
    pid = add_notice(conn)
    me, other = add_user(conn), add_user(conn, email="s22querytest02@gmail.com")
    record(conn, me, pid)
    record(conn, other, pid)
    return pid, me, other


def test_forget_user(conn, two_users):
    pid, me, other = two_users
    # 연쇄 삭제가 없어 기록이 남은 채로는 users 줄을 지우지 못한다.
    rejected(conn, users.delete().where(users.c.id == me))
    assert views(conn, pid) == 2
    forget_user(conn, me)
    assert rows(conn, me) == dict.fromkeys(ALL, 0)
    assert rows(conn, other) == ALL
    assert views(conn, pid) == 1  # 조회 수가 준다
    conn.execute(users.delete().where(users.c.id == me))


def test_forget_student_plans_keeps_views(conn, two_users):
    pid, me, other = two_users
    forget_student_plans(conn, me)
    assert rows(conn, me) == {"saved_programs": 0, "program_views": 1, "task_checks": 0}
    assert rows(conn, other) == ALL
    assert views(conn, pid) == 2


FACTS = {"summary": "한 줄 요약", "info": "30명", "fields": [], "tasks": [], "conds": [], "nationality": "any"}
FACTS |= {"notice_type": "모집", "program_name": None, "not_for_students": False}


@pytest.fixture
def make(conn, board):
    """가짜 공지를 넣고 id를 준다. `facts=None`이면 notice_facts 줄이 없다(AI 추출 실패·명단 글, 5절)."""
    post_no = count(1)

    def make(facts=FACTS, apply_start=None, apply_end=None, **values):
        nid = add_notice(conn, post_no=str(next(post_no)), **values)
        if facts is not None:
            row = {"facts": facts, "model": "m", "prompt_version": "v", "extracted_at": AT}
            conn.execute(notice_facts.insert().values(notice_id=nid, apply_start=apply_start, apply_end=apply_end, **row))
        return nid

    return make


def shown(conn, intl=True):
    return {p["id"]: p for p in read(conn, intl)}


def still_open(conn, ids):
    """`open_only`가 SQL에서 먼저 남기는 공지. 지난 날짜는 빠지고, `closed`가 아닌 것은 빠지면 안 된다."""
    query = select(notices.c.id).select_from(notices.outerjoin(notice_facts)).where(notices.c.id.in_(ids))
    return sorted(conn.scalars(query.where(_maybe_open(clock.now()))))


def test_read_category(conn, make):
    sch, hidden, none = make(category="장학"), make(category="화면에서 뺌"), make(category=None)
    got = shown(conn)
    assert got[sch]["category"] == "sch"
    assert hidden not in got
    assert read(conn, True, [hidden]) == []  # 상세도 404가 된다(10절)
    assert got[none]["category"] is None  # 아직 못 정한 공지도 프로그램이다(4-1절)
    # 키 표는 collect의 이름(collect 6-5절)과 base 7절의 키(account 관심 분야도 같은 키)에 맞는다
    assert set(CATEGORY_KEYS) | {"화면에서 뺌"} == set(CATEGORIES)
    assert set(CATEGORY_KEYS.values()) == INTERESTS[False] | INTERESTS[True]


def test_read_hides_notices_of_disabled_board(conn, make):
    # 대상을 줄여 끈 게시판(boards.enabled 거짓)의 공지는 이미 적재돼 있어도 보이지 않는다(2026-10-25-scope-mis-students.md).
    pid = make()
    assert pid in shown(conn)
    conn.execute(boards.update().where(boards.c.key == BOARD).values(enabled=False))
    assert pid not in shown(conn)
    assert read(conn, True, [pid]) == []  # 상세도 없다
    assert visible_ids(conn, add_user(conn), [pid]) == []


def test_read_closed(conn, make, fake_clock):  # 지금 2026-10-26 09:00(한국 시간)
    ends = ["2026-10-25", "2026-10-26", "2026-10-26T08:59", "2026-10-26T09:01"]
    ids = [make(apply_end=end) for end in ends]
    got = shown(conn)
    # 어제 마감과 오늘 지난 마감 시각은 지났고, 시각 없는 오늘 마감은 남아 있다(DIFF-290)
    assert [got[i]["closed"] for i in ids] == [True, False, True, False]
    assert still_open(conn, ids) == ids[1:]  # 오늘 마감은 시각과 관계없이 남기고 _closed가 마저 가른다
    assert [p["id"] for p in read(conn, True, ids, open_only=True)] == [ids[1], ids[3]]


def test_read_unknown_deadline(conn, make, fake_clock):
    day60 = make(posted_at=date(2026, 8, 27))  # 게시일 + 60일이 오늘
    day61 = make(posted_at=date(2026, 8, 26))
    pinned = make(posted_at=date(2026, 1, 5), is_pinned=True)  # 고정이 풀릴 때까지
    # 게시일을 모르면 처음 받은 날. 한국 시간 8/27 0시 30분은 UTC로 8/26이다
    fetched = make(posted_at=None, fetched_at=datetime(2026, 8, 27, 0, 30, tzinfo=KST))
    old = make(posted_at=None, fetched_at=datetime(2026, 8, 26, 23, 30, tzinfo=KST))
    got = shown(conn)
    ids = [day60, day61, pinned, fetched, old]
    assert [got[i]["closed"] for i in ids] == [False, True, False, False, True]
    assert still_open(conn, ids) == [day60, pinned, fetched]


def test_read_korean_only_for_intl(conn, make):
    kor = make(category="한국어·문화")
    assert kor in shown(conn, intl=True)
    assert kor not in shown(conn, intl=False)
    assert read(conn, False, [kor]) == []  # 상세도 404가 된다(4-2절)


def test_read_rep(conn, make):
    rep, child, lone = make(), make(), make()
    conn.execute(notices.update().where(notices.c.id == child).values(rep_id=rep))
    me, other = add_user(conn), add_user(conn, email="s23querytest02@gmail.com")
    # 내가 옛 식별자(child)와 대표에 남긴 조회는 한 번만 센다(4-1절)
    for uid, pid in ((me, child), (me, rep), (other, child)):
        conn.execute(program_views.insert().values(user_id=uid, program_id=pid, viewed_at=AT))
    conn.execute(saved_programs.insert().values(user_id=me, program_id=child, notify=True, saved_at=AT))
    got = shown(conn)
    assert child not in got
    assert (got[rep]["views"], got[rep]["saved_count"]) == (2, 1)
    assert (got[lone]["views"], got[lone]["saved_count"]) == (0, 0)  # 기록은 그 대표만 센다
    assert [p["id"] for p in read(conn, True, [child, rep])] == [rep]


def test_read_dates_and_no_facts(conn, make, fake_clock):
    timed = make(apply_start="2026-10-20T10:00", apply_end="2026-10-30T18:00")
    bare = make(facts=None)
    got = shown(conn)
    p = got[timed]
    assert (p["apply_start"], p["apply_end"], p["summary"], p["info"]) == ("2026-10-20", "2026-10-30T18:00", "한 줄 요약", "30명")
    p = got[bare]  # 마감 모름으로 목록에 있다(5절)
    assert (p["apply_start"], p["apply_end"], p["summary"], p["info"], p["facts"]) == (None,) * 5
    assert (p["closed"], p["views"], p["saved_count"]) == (False, 0, 0)


def test_visible_ids(conn, make):
    sch, kor, hidden, none = make(category="장학"), make(category="한국어·문화"), make(category="화면에서 뺌"), make(category=None)
    old, child, kor_child = make(apply_end="2026-01-05"), make(), make(category="장학")
    conn.execute(notices.update().where(notices.c.id == child).values(rep_id=sch))
    conn.execute(notices.update().where(notices.c.id == kor_child).values(rep_id=kor))  # 자기 카테고리가 아니라 대표로 거른다
    intl = add_user(conn, is_intl=True)
    local = add_user(conn, email="s38querytest02@gmail.com")
    alum = add_user(conn, email="s38querytest03@gmail.com", role="alumni", is_intl=True)  # 졸업생은 신분을 받지 않는다(4-2절)
    ids = [child, kor, kor_child, hidden, none, old, sch, 0]  # 0은 없는 공지
    # 지금 대표가 보이면 옛 식별자도 남고(4-1절), 마감이 지난 것도 남는다. 순서는 받은 그대로다
    assert visible_ids(conn, intl, ids) == [child, kor, kor_child, none, old, sch]
    assert visible_ids(conn, local, ids) == visible_ids(conn, alum, ids) == [child, none, old, sch]


def test_brief(conn, make, fake_clock):  # 지금 2026-10-26 09:00(한국 시간)
    rep = make(category="장학", posted_at=date(2026, 10, 1), apply_end="2026-10-26T08:00")
    kor, hidden, child = make(facts=None, category="한국어·문화"), make(category="화면에서 뺌"), make()
    conn.execute(notices.update().where(notices.c.id == child).values(rep_id=rep))
    conn.execute(saved_programs.insert().values(user_id=add_user(conn), program_id=child, notify=True, saved_at=AT))
    got = sorted(brief(conn, [child, kor, hidden]), key=lambda p: p["id"])
    # 옛 식별자는 지금 대표로 나오고 화면에서 뺀 공지는 프로그램이 아니다(4-1절). 사람마다 보이는지는 visible_ids가 거른다
    base = {"title": "제목", "dept": "부서"}
    assert got == [
        base | {"id": rep, "category": "sch", "posted_at": date(2026, 10, 1), "apply_end": "2026-10-26T08:00", "closed": True, "saved_count": 1},
        base | {"id": kor, "category": "kor", "posted_at": None, "apply_end": None, "closed": False, "saved_count": 0},
    ]


def test_saved_plans(conn, make, fake_clock):  # 지금 2026-10-26 09:00(한국 시간)
    # notify가 부르는 담은 것(8절): 마감이 지난 것도 있고, 담은 뒤 보이지 않게 된 것(내국인의 한국어·문화, 화면에서 뺀 공지)은 없다
    local, intl = add_user(conn), add_user(conn, email="s38querytest04@gmail.com", is_intl=True)
    tasks = [{"ord": 1, "date": "2026-10-28", "text": "재학증명서 발급"}, {"ord": 2, "date": "2026-10-30", "text": "포털에서 신청서 제출"}]
    timed, closed = make(facts=FACTS | {"tasks": tasks}, apply_end="2026-10-30T18:00"), make(apply_end="2026-10-15")
    old, rep, kor = make(), make(), make(category="한국어·문화")
    saves = [(timed, True, AT), (closed, False, AT), (old, False, AT - timedelta(days=1)), (rep, True, AT), (kor, True, AT)]
    for pid, notify, at in saves + [(make(category="화면에서 뺌"), True, AT)]:
        conn.execute(saved_programs.insert().values(user_id=local, program_id=pid, notify=notify, saved_at=at))
    conn.execute(saved_programs.insert().values(user_id=intl, program_id=kor, notify=True, saved_at=AT))
    for no, text in [(1, "재학증명서 발급"), (2, "다시 추출하기 전 글자")]:
        conn.execute(task_checks.insert().values(user_id=local, program_id=timed, task_no=no, task_text=text, done_at=AT))
    conn.execute(notices.update().where(notices.c.id == old).values(rep_id=rep))  # 담은 뒤 대표가 바뀌어 rep에 두 줄
    base = {"title": "제목", "apply_end": None, "closed": False, "notify": True, "saved_at": AT, "tasks": []}
    assert sorted(saved_plans(conn, local), key=lambda p: p["id"]) == [
        base | {"id": timed, "apply_end": "2026-10-30T18:00", "tasks": [  # 끝낸 표시의 글자가 지금 글자와 다르면 끝내지 않은 것이다
            {"no": 1, "date": "2026-10-28", "text": "재학증명서 발급", "done": True},
            {"no": 2, "date": "2026-10-30", "text": "포털에서 신청서 제출", "done": False},
        ]},
        base | {"id": closed, "apply_end": "2026-10-15", "closed": True, "notify": False},
        # 지금 대표 하나로 나온다. 하나라도 알림을 켰으면 켠 것이고(my_saved), 담은 시각은 먼저 담은 때다
        base | {"id": rep, "saved_at": AT - timedelta(days=1)},
    ]
    assert [p["id"] for p in saved_plans(conn, intl)] == [kor]
