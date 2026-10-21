"""알림함의 programs 셋(server.md S57 ②, notify 명세 3-2절·4-2절·10절). programs 함수는 가짜로 바꾼다(10절).
새 프로그램은 notices를 직접 읽으므로 시험 안에서 만든 가짜 공지를 쓴다. 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from test_tables_account import add_user
from test_tables_notices import add_notice, board  # noqa: F401  board는 시험 도구다

from konnect.core.clock import KST
from konnect.core.tables.notices import notices
from konnect.notify import alerts
from konnect.programs import query

NOW = datetime(2026, 10, 27, 15, 0, tzinfo=KST)  # 화요일
MIDNIGHT = datetime(2026, 10, 27, tzinfo=KST)
OLD = datetime(2026, 10, 20, 13, 2, tzinfo=KST)  # 오늘 전에 담은 때


@pytest.fixture
def fake(monkeypatch, fake_clock):
    """programs 함수를 가짜로 바꾼다(10절). 시험이 값을 채운다. `visible_ids`는 `shown`의 공지만 보이고,
    판정은 `verdicts`에 없으면 지원 가능이다. 개발 DB에 적재한 공지는 `shown`에 없어 보이지 않는다."""
    fake_clock.now = NOW
    f = SimpleNamespace(plans=[], shown=set(), verdicts={}, brief={})
    monkeypatch.setattr(query, "saved_plans", lambda conn, user_id: f.plans)
    monkeypatch.setattr(query, "visible_ids", lambda conn, user, ids: [i for i in ids if i in f.shown])
    monkeypatch.setattr(query, "verdicts", lambda conn, user, ids: {i: f.verdicts.get(i, "ok") for i in ids})
    monkeypatch.setattr(query, "brief", lambda conn, ids: [f.brief[i] for i in ids if i in f.brief])
    return f


def plan(pid=41230, apply_end="2026-10-30T18:00", closed=False, notify=True, saved_at=OLD, tasks=()):
    """`saved_plans`의 줄 하나(notify 8-1절 모양)."""
    title = "근로장학생 모집"
    return {"id": pid, "title": title, "apply_end": apply_end, "closed": closed, "notify": notify, "saved_at": saved_at, "tasks": list(tasks)}


def task(no, day, text="재학증명서 발급", done=False):
    return {"no": no, "date": day, "text": text, "done": done}


def kinds(conn, uid, kind):
    return [a for a in alerts.program_alerts(conn, uid) if a["kind"] == kind]


@pytest.mark.parametrize(
    "day, text",
    [
        ("2026-10-26", "지남"),
        ("2026-10-27", "오늘까지"),
        ("2026-10-28T18:00", "내일까지"),
        ("2026-11-09", "11월 9일(월)까지"),
        ("2027-01-04", "2027년 1월 4일(월)까지"),
    ],
)
def test_until_text(day, text):
    assert alerts.until_text(day, date(2026, 10, 27)) == text


def test_due(conn, fake):
    fake.plans.append(plan(tasks=[task(1, "2026-10-28")]))
    assert kinds(conn, add_user(conn), "due") == [
        {
            "key": "due:41230:3",
            "kind": "due",
            "label": "마감 알림",
            "title": "근로장학생 모집 마감이 3일 남았어요",
            "sub": "다음 준비: 재학증명서 발급 · 내일까지",
            "category": None,
            "at": MIDNIGHT,
            "link": "/programs/41230",
        }
    ]


@pytest.mark.parametrize(
    "end, key, title",
    [
        ("2026-11-03", "due:41230:7", "근로장학생 모집 마감이 7일 남았어요"),
        ("2026-10-27T18:00", "due:41230:0", "근로장학생 모집 오늘 마감이에요"),
    ],
)
def test_due_days(conn, fake, end, key, title):
    fake.plans.append(plan(apply_end=end))
    assert [(a["key"], a["title"]) for a in kinds(conn, add_user(conn), "due")] == [(key, title)]


@pytest.mark.parametrize(
    "p, deadline",
    [
        (plan(notify=False), True),  # 프로그램 알림 끔
        (plan(), False),  # 마이페이지 끔
        (plan(apply_end="2026-11-04"), True),  # 8일 남음
        (plan(apply_end=None), True),  # 마감 모름
        (plan(apply_end="2026-10-27T12:00", closed=True), True),  # 오늘 마감 시각이 지남
    ],
)
def test_no_due(conn, fake, p, deadline):
    fake.plans.append(p)
    assert kinds(conn, add_user(conn, notify_deadline=deadline), "due") == []


@pytest.mark.parametrize(
    "tasks, sub",
    [
        (
            [task(1, None, "면접"), task(2, "2026-10-29", "서류 내기"), task(3, "2026-10-28", "추천서", done=True)],
            "다음 준비: 서류 내기 · 10월 29일(목)까지",
        ),
        ([task(1, "2026-10-29", "먼저"), task(2, "2026-10-29", "나중")], "다음 준비: 먼저 · 10월 29일(목)까지"),
        ([task(1, None, "면접")], "다음 준비: 면접"),
        ([task(1, "2026-10-28", done=True)], "준비할 일을 모두 마쳤어요"),
        ([], "공지 원문에서 준비할 것을 확인해 주세요"),
    ],
)
def test_due_next_task(conn, fake, tasks, sub):
    fake.plans.append(plan(tasks=tasks))
    assert [a["sub"] for a in kinds(conn, add_user(conn), "due")] == [sub]


def test_due_key_and_at(conn, fake, fake_clock):
    me = add_user(conn)
    saved_today = datetime(2026, 10, 27, 1, 30, tzinfo=timezone.utc)  # 한국 10:30. DB 시각은 UTC로 온다
    fake.plans += [plan(), plan(41231, saved_at=saved_today)]
    assert [(a["key"], a["at"]) for a in kinds(conn, me, "due")] == [("due:41230:3", MIDNIGHT), ("due:41231:3", saved_today)]
    assert {a["at"].utcoffset() for a in kinds(conn, me, "due")} == {timedelta(hours=9)}  # 6-1절 시각은 +09:00
    fake_clock.now += timedelta(days=1)  # 남은 날이 바뀌면 다른 알림이다(3-3절)
    tomorrow = MIDNIGHT + timedelta(days=1)
    assert [(a["key"], a["at"]) for a in kinds(conn, me, "due")] == [("due:41230:2", tomorrow), ("due:41231:2", tomorrow)]


def test_tasks(conn, fake):
    me = add_user(conn, notify_deadline=False)  # 마이페이지 스위치와 관계없다
    done, later = task(3, "2026-10-28", "면접 준비", done=True), task(4, "2026-10-29", "면접")
    fake.plans.append(plan(closed=True, notify=False, tasks=[task(1, "2026-10-27", "추천서"), task(2, "2026-10-28"), done, later, task(5, None)]))
    common = {"kind": "task", "label": "준비할 일", "sub": "근로장학생 모집", "category": None, "at": MIDNIGHT, "link": "/programs/41230"}
    assert kinds(conn, me, "task") == [
        {"key": "task:41230:1", "title": "추천서 · 오늘까지"} | common,
        {"key": "task:41230:2", "title": "재학증명서 발급 · 내일까지"} | common,
    ]


def brief(pid, apply_end="2026-11-06", closed=False):
    title, dept = "학습 튜터 모집", "교수학습지원센터"
    return {"id": pid, "title": title, "category": "sch", "dept": dept, "posted_at": None, "apply_end": apply_end, "closed": closed, "saved_count": 0}


def test_new_programs(conn, fake, board):
    fetched = datetime(2026, 10, 27, 12, 4, tzinfo=KST)
    new = add_notice(conn, post_no="1", posted_at=date(2026, 10, 27), fetched_at=fetched)
    yday = add_notice(conn, post_no="2", posted_at=date(2026, 10, 26))
    unknown = add_notice(conn, post_no="3", fetched_at=datetime(2026, 10, 26, 0, 0, tzinfo=KST))  # 게시일 모름, 어제 받음
    old = add_notice(conn, post_no="4", posted_at=date(2026, 10, 25))  # 그제
    old_fetch = add_notice(conn, post_no="5", fetched_at=datetime(2026, 10, 25, 23, 59, tzinfo=KST))
    saved, no, hidden, closed, copy = (add_notice(conn, post_no=str(n), posted_at=date(2026, 10, 27)) for n in range(6, 11))
    conn.execute(notices.update().where(notices.c.id == copy).values(rep_id=new))  # 대표가 아닌 공지
    every = [new, yday, unknown, old, old_fetch, saved, no, hidden, closed, copy]
    fake.shown = set(every) - {hidden}
    fake.verdicts = {no: "need_info"}
    fake.plans.append(plan(saved, apply_end=None))
    fake.brief = {i: brief(i) for i in every} | {yday: brief(yday, apply_end=None), closed: brief(closed, closed=True)}

    got = {a["key"]: a for a in kinds(conn, add_user(conn), "rec")}
    assert set(got) == {f"rec:{new}", f"rec:{yday}", f"rec:{unknown}"}
    assert got[f"rec:{new}"] == {
        "key": f"rec:{new}",
        "kind": "rec",
        "label": "새로 올라온 지원 가능 프로그램",
        "title": "학습 튜터 모집",
        "sub": "교수학습지원센터 · 11월 6일(금)까지",
        "category": "sch",
        "at": fetched,
        "link": f"/programs/{new}",
    }
    assert got[f"rec:{new}"]["at"].utcoffset() == timedelta(hours=9)  # DB가 UTC로 준 시각을 한국 시간으로
    assert got[f"rec:{yday}"]["sub"] == "교수학습지원센터"  # 마감을 모르면 ' · {마감 표시}'를 뺀다


def test_alumni_get_none(conn, fake):
    fake.plans.append(plan(tasks=[task(1, "2026-10-27")]))
    assert alerts.program_alerts(conn, add_user(conn, role="alumni")) == []
