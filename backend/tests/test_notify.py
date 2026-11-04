"""알림함의 programs 셋(server.md S57 ②, notify 명세 3-2절·4-2절·10절)과 휴대폰 알림 구독·보내기·지우기(S55, 5-1·5-2·5-4·8-2·10절),
대화 휴대폰 알림과 보는 중(S56, 3-8·4-3·8-1·10절),
반복 작업과 마감 휴대폰 알림(S58, 5-3절), 알림함 목록과 읽음(S57 ①, 4-1·6-2·6-3절).
programs·community 함수는 가짜로 바꾼다(10절). 새 프로그램은 notices를 직접 읽으므로 시험 안에서 만든 가짜 공지를 쓴다.
보내기는 pywebpush.webpush를 가짜로 바꿔 받은 인자만 본다(10절, 바깥에 요청하지 않는다). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import asyncio
import json
import os
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pywebpush
import requests
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
from py_vapid import Vapid01, b64urlencode
from requests.adapters import HTTPAdapter
from requests.structures import CaseInsensitiveDict
from sqlalchemy import func, select
from test_tables_account import AT, add_user
from test_tables_notices import add_notice, board  # noqa: F401  board는 시험 도구다

from konnect.account import alumni
from konnect.account.delete import delete_user
from konnect.community import chat
from konnect.core.clock import KST
from konnect.core.tables import notify as t
from konnect.core.tables.account import feedback, users
from konnect.core.tables.community import chat_messages, chat_requests
from konnect.core.tables.notices import notices
from konnect.notify import alerts, push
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


# 휴대폰 알림(S55)

FCM = "https://fcm.googleapis.com/fcm/send/fake-endpoint-0001"
APPLE = "https://web.push.apple.com/QFakeEndpoint-0001"
KEYS = {"p256dh": "BFakeP256dhKey0000", "auth": "FakeAuth0000"}
LONG = "https://fcm.googleapis.com/".ljust(2001, "a")  # 상한(2000자)보다 한 글자 길다(10/21 사용자 정함)

GOOD = [
    FCM,
    APPLE,
    "https://updates.push.services.mozilla.com/wpush/v2/gAAAAFake-0001",
    "https://wns2-par02p.notify.windows.com/w/?token=BQYAAAFake%2b0001",
    pytest.param(LONG[:-1], id="2000자"),
]
BAD = [
    "http://fcm.googleapis.com/fcm/send/x",
    "https://fcm.googleapis.com",
    "https://fcm.googleapis.com.evil.example/x",
    "https://evil.example/fcm.googleapis.com/x",
    "https://evil.example/x?.push.apple.com/",
    "https://x@fcm.googleapis.com/x",
    "https://fcm.googleapis.com@evil.example/x",
    "https://fcm.googleapis.com:8443/x",
    "https://fcm.googleapis.com\\@evil.example/x",
    "https://push.apple.com/x",
    "https://.push.apple.com/x",
    "https://fcm.googleapis.com/x y",
    "https://fcm.googleapis.com/x#y",
    FCM + "\n",
    pytest.param(LONG, id="2001자"),
]


@pytest.fixture
def two(conn):
    return add_user(conn, email="s55pushtest01@gmail.com"), add_user(conn, email="s55pushtest02@gmail.com")


def endpoints(conn, uid):
    c = t.push_subs.c
    return conn.scalars(select(c.endpoint).where(c.user_id == uid).order_by(c.id)).all()


@pytest.mark.parametrize("endpoint", GOOD)
def test_known_push_servers(endpoint):
    assert push.valid_endpoint(endpoint)


@pytest.mark.parametrize("endpoint", BAD)
def test_other_addresses(endpoint):
    # 서버가 그 주소로 요청을 보내므로 알려진 알림 서버만 받는다(5-1절)
    assert not push.valid_endpoint(endpoint)


def test_save_moves_endpoint_to_new_account(conn, two):
    me, you = two
    push.save(conn, me, FCM, **KEYS)
    push.save(conn, you, FCM, p256dh="BNewP256dh", auth="NewAuth")  # 한 기기를 다른 계정으로 쓸 때
    c = t.push_subs.c
    rows = conn.execute(select(c.user_id, c.p256dh, c.auth).where(c.endpoint == FCM)).all()
    assert [tuple(r) for r in rows] == [(you, "BNewP256dh", "NewAuth")]


def test_save_keeps_five_per_person(conn, two):
    me, you = two
    push.save(conn, you, APPLE, **KEYS)
    saved = [f"{FCM}-{n}" for n in range(6)]
    for endpoint in saved:
        push.save(conn, me, endpoint, **KEYS)
    assert endpoints(conn, me) == saved[1:]  # 가장 먼저 저장한 것부터 지운다(10/21 사용자 정함)
    assert endpoints(conn, you) == [APPLE]


def test_save_moved_is_newest_saved_again_keeps_order(conn, two):
    # 다른 계정에서 옮겨 온 구독은 방금 저장한 것이라 5개 제한에 먼저 걸리지 않는다(S55 리뷰).
    # 같은 계정이 다시 저장하면 순서가 그대로다. 앱을 연 순서를 남기지 않는다(S55 재리뷰, 10/21 '가장 먼저 저장한 것부터')
    me, you = two
    push.save(conn, you, APPLE, **KEYS)
    saved = [f"{FCM}-{n}" for n in range(5)]
    for endpoint in saved:
        push.save(conn, me, endpoint, **KEYS)
    push.save(conn, me, APPLE, **KEYS)
    assert endpoints(conn, me) == saved[1:] + [APPLE]
    assert endpoints(conn, you) == []
    push.save(conn, me, saved[1], **KEYS)  # 앱을 열 때 syncPush가 다시 저장한다(3-9절)
    push.save(conn, me, f"{FCM}-new", **KEYS)
    assert endpoints(conn, me) == saved[2:] + [APPLE, f"{FCM}-new"]


def test_remove_endpoint(conn, two):
    me, _ = two
    push.save(conn, me, FCM, **KEYS)
    push.save(conn, me, APPLE, **KEYS)
    push.remove_endpoint(conn, FCM)
    push.remove_endpoint(conn, LONG)  # 저장될 수 없는 길이라 찾지 않는다
    assert endpoints(conn, me) == [APPLE]


@pytest.fixture
def sent(monkeypatch):
    """webpush를 가짜로 바꾼다. 받은 인자를 남기고, fail[주소]가 있으면 그 예외를 낸다."""
    monkeypatch.setenv("VAPID_PRIVATE_KEY", "fake-private-key")
    monkeypatch.setenv("VAPID_SUBJECT", "mailto:team@example.com")
    calls, fail = [], {}

    def fake(subscription_info, data, **kw):
        calls.append({"subscription_info": subscription_info, "data": json.loads(data), **kw, "vapid_claims": dict(kw["vapid_claims"])})
        kw["vapid_claims"]["aud"] = "https://fcm.googleapis.com"  # 진짜 webpush도 받은 claims에 aud를 적는다
        if subscription_info["endpoint"] in fail:
            raise fail[subscription_info["endpoint"]]

    monkeypatch.setattr(pywebpush, "webpush", fake)
    return SimpleNamespace(calls=calls, fail=fail)


NOTE = {"title": "김하늘 선배가 답변했어요", "body": "제 경우에는 마감 일주일 전에 서류를 다 준비해 뒀어요.", "path": "chat/9", "tag": "chat:9"}


def test_send(conn, two, sent):
    me, you = two
    push.save(conn, me, FCM, **KEYS)
    push.save(conn, me, APPLE, **KEYS)
    push.save(conn, you, f"{FCM}-other", **KEYS)
    push.send(conn, me, **NOTE)
    assert sorted(c["subscription_info"]["endpoint"] for c in sent.calls) == sorted([FCM, APPLE])
    for c in sent.calls:
        assert c["subscription_info"]["keys"] == KEYS
        assert c["data"] == NOTE
        # TTL 1일, 구독 하나에 5초(5-2절). claims는 보낼 때마다 새것이다(webpush가 aud를 적는다)
        assert (c["ttl"], c["timeout"], c["vapid_private_key"], c["vapid_claims"]) == (
            86400, 5, "fake-private-key", {"sub": "mailto:team@example.com"}
        )


@pytest.fixture
def wire(conn, two, monkeypatch):
    """진짜 webpush·requests가 암호화·서명하고 맨 아래 연결(HTTPAdapter.send)만 가짜다(바깥에 요청하지 않는다).
    two[0]의 FCM 구독 하나를 저장한다. 나간 요청을 남기고 status·headers로 답한다."""
    vapid, browser = Vapid01(), Vapid01()
    vapid.generate_keys()
    browser.generate_keys()
    raw = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    monkeypatch.setenv("VAPID_PRIVATE_KEY", b64urlencode(raw))  # .env.example의 만들기 명령과 같은 모양
    monkeypatch.setenv("VAPID_SUBJECT", "mailto:team@example.com")
    p256dh = b64urlencode(browser.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))
    push.save(conn, two[0], FCM, p256dh=p256dh, auth=b64urlencode(os.urandom(16)))
    w = SimpleNamespace(sent=[], status=201, headers={})

    def fake(adapter, request, **kw):
        w.sent.append((request, kw))
        r = requests.Response()
        r.status_code, r.headers, r.request, r.url, r._content = w.status, CaseInsensitiveDict(w.headers), request, request.url, b""
        return r

    monkeypatch.setattr(HTTPAdapter, "send", fake)
    return w


def test_send_with_real_pywebpush(conn, two, wire):
    # 넘기는 인자가 라이브러리와 맞는지 본다
    push.send(conn, two[0], **NOTE)
    [(req, kw)] = wire.sent
    assert (req.url, kw["timeout"], req.headers["ttl"], req.headers["content-encoding"]) == (FCM, 5, "86400", "aes128gcm")
    assert req.headers["Authorization"].startswith("vapid t=")
    assert "김하늘".encode() not in req.body  # 암호화돼 나간다(5-2절)


def test_send_does_not_follow_redirects(conn, two, wire, caplog):
    # 주소 검사(5-1절)는 첫 주소만 보므로 알림 서버가 다른 곳으로 넘겨도 따라가지 않고 실패로 남긴다(S55 보안 리뷰)
    wire.status, wire.headers = 302, {"Location": "http://127.0.0.1/"}
    push.send(conn, two[0], **NOTE)
    assert [req.url for req, _ in wire.sent] == [FCM]
    assert f"사람 {two[0]} 상태 TooManyRedirects" in caplog.text


def test_send_failures(conn, two, sent, caplog):
    me, _ = two
    failed = {f"{FCM}-{status}": status for status in (404, 410, 500)}
    for endpoint in [*failed, APPLE]:
        push.save(conn, me, endpoint, **KEYS)
    for endpoint, status in failed.items():
        response = SimpleNamespace(status_code=status, text=f"응답 {endpoint}")
        sent.fail[endpoint] = pywebpush.WebPushException("Push failed", response=response)
    sent.fail[APPLE] = requests.ConnectionError(f"연결 실패 {APPLE}")
    push.send(conn, me, **NOTE)  # 실패해도 예외를 내지 않는다
    # 404·410이면 그 구독을 지우고, 그 밖의 실패는 남긴다(5-2절)
    assert endpoints(conn, me) == [f"{FCM}-500", APPLE]
    # 기록에는 받는 사람 번호와 상태 코드(없으면 예외 이름)만 있다
    records = [r for r in caplog.records if r.name == push.__name__]
    assert {r.args for r in records} == {(me, 500), (me, "ConnectionError")}
    assert all(r.exc_info is None for r in records)
    assert not any(s in caplog.text for s in ("김하늘", "서류", "fcm", "apple", "응답"))


def test_send_time_cap(conn, two, sent, monkeypatch, caplog):
    # 한 번 부를 때 전체 5초를 넘으면 남은 구독은 건너뛰고 기록만 남긴다(10/22 사용자 정함, PR #243)
    me, _ = two
    for endpoint in (FCM, APPLE, f"{FCM}-3"):
        push.save(conn, me, endpoint, **KEYS)
    now = [100.0]
    monkeypatch.setattr(push, "monotonic", lambda: now[0])
    fake = pywebpush.webpush  # sent가 넣은 가짜

    def slow(*a, **kw):
        fake(*a, **kw)
        now[0] += 3

    monkeypatch.setattr(pywebpush, "webpush", slow)
    push.send(conn, me, **NOTE)
    assert len(sent.calls) == 2  # 0초·3초에 보내고 6초에는 건너뛴다
    assert len(endpoints(conn, me)) == 3  # 건너뛴 구독은 지우지 않는다
    [record] = [r for r in caplog.records if r.name == push.__name__]
    assert record.args == (me, 1)


def test_send_without_keys(conn, two, monkeypatch, caplog):
    me, _ = two
    push.save(conn, me, FCM, **KEYS)
    monkeypatch.setattr(pywebpush, "webpush", lambda *a, **kw: pytest.fail("키 없이 보냈다"))
    push.send(conn, me, **NOTE)  # 예외 없이 끝난다
    assert "VAPID_PRIVATE_KEY" in caplog.text


def left(conn, uid):
    return {
        table.name: conn.scalar(select(func.count()).select_from(table).where(table.c.user_id == uid))
        for table in (t.alerts, t.push_subs, t.chat_viewing)
    }


def test_forget_user(conn, two):
    me, you = two
    rid = conn.scalar(
        chat_requests.insert()
        .values(from_user=me, to_user=you, anon=False, status="accepted", silent=False, created_at=AT)
        .returning(chat_requests.c.id)
    )
    for uid, endpoint in ((me, FCM), (you, APPLE)):
        conn.execute(t.alerts.insert().values(user_id=uid, key=f"acc:{rid}", at=AT, read=True, pushed=False))
        push.save(conn, uid, endpoint, **KEYS)
        conn.execute(t.chat_viewing.insert().values(user_id=uid, request_id=rid, until=AT))
    alerts.forget_user(conn, me)
    assert left(conn, me) == {"alerts": 0, "push_subs": 0, "chat_viewing": 0}
    assert left(conn, you) == {"alerts": 1, "push_subs": 1, "chat_viewing": 1}


def test_delete_user_calls_forget_user(conn, two, monkeypatch):
    # 연쇄 삭제가 있어 줄 수로는 빠뜨린 것을 알 수 없으므로 부른 것을 본다(account 4-8절)
    me, _ = two
    seen = []
    alive = lambda c, uid: c.scalar(select(users.c.id).where(users.c.id == uid)) is not None  # noqa: E731
    monkeypatch.setattr(alerts, "forget_user", lambda c, uid: seen.append((uid, alive(c, uid))))
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)
    assert seen == [(me, True)]  # users 줄을 지우기 전에 부른다


# 대화 휴대폰 알림과 보는 중(S56). community(S45~S47)가 저장을 마친 뒤 부르는 네 함수다(8-1절).
# 네 함수는 보낼 알림을 돌려주기만 하고, 부른 경로가 확정 뒤 BackgroundTasks로 push.deliver에 넘긴다(10/22 사용자 정함).


@pytest.fixture
def room(conn, two, sent, fake_clock):
    """two[0](후배)이 two[1](선배)에게 보내 수락된 대화 rid와 다른 대화 other. 후배는 FCM, 선배는 아이폰 구독이 있다."""
    fake_clock.now = NOW
    junior, senior = two
    rid, other = [
        conn.scalar(
            chat_requests.insert()
            .values(from_user=junior, to_user=senior, anon=False, status="accepted", silent=False, created_at=AT)
            .returning(chat_requests.c.id)
        )
        for _ in range(2)
    ]
    push.save(conn, junior, FCM, **KEYS)
    push.save(conn, senior, APPLE, **KEYS)
    return SimpleNamespace(junior=junior, senior=senior, rid=rid, other=other, clock=fake_clock, sent=sent)


def write(conn, rid, side="to"):
    """community가 저장한 글 하나. 번호를 준다."""
    return conn.scalar(chat_messages.insert().values(request_id=rid, side=side, text="글", created_at=AT).returning(chat_messages.c.id))


def msg_rows(conn, uid):
    c = t.alerts.c
    return [tuple(r) for r in conn.execute(select(c.key, c.msg_id, c.at, c.read, c.pushed).where(c.user_id == uid))]


def sent_to(sent):
    return [(c["subscription_info"]["endpoint"], c["data"]) for c in sent.calls]


def chat_note(uid, rid, title, body):
    return {"user_id": uid, "title": title, "body": body, "path": f"chat/{rid}", "tag": f"chat:{rid}"}


def viewing(conn, room):
    c = t.chat_viewing.c
    rows = conn.execute(select(c.user_id, c.request_id, c.until).where(c.user_id.in_([room.junior, room.senior])))
    return {(r.user_id, r.request_id): r.until for r in rows}


@pytest.mark.parametrize(
    "name, anon, from_senior, title",
    [
        ("김하늘", False, True, "김하늘 선배가 답변했어요"),
        (alerts.WITHDRAWN, False, True, "탈퇴한 사용자가 답변했어요"),  # ' 선배'를 붙이지 않는다(DIFF-342)
        ("이도윤", False, False, "이도윤 님이 메시지를 보냈어요"),
        ("익명 후배", True, False, "익명 후배가 메시지를 보냈어요"),
    ],
)
def test_message_sent(conn, room, name, anon, from_senior, title):
    mid = write(conn, room.rid)
    got = alerts.message_sent(conn, room.junior, room.rid, mid, name, anon, from_senior, NOTE["body"])
    assert got == chat_note(room.junior, room.rid, title, NOTE["body"])
    # 받는 사람에게 msg: 줄 하나. msg_id가 그 글 번호여야 글이 지워질 때 줄도 지워진다(5-4절, S40 리뷰)
    assert msg_rows(conn, room.junior) == [(f"msg:{mid}", mid, NOW, False, False)]
    assert msg_rows(conn, room.senior) == []
    assert room.sent.calls == []  # 거래 안에서는 보내지 않는다


@pytest.mark.parametrize("n", [100, 101])
def test_long_body(conn, room, n):
    # 내용은 100자까지 보이고 넘치면 '…'(3-8절). 새 질문은 주제를 붙인 내용으로 센다('기타 질문 · '은 8자)
    text = "가" * n
    cut = text if n == 100 else text[:100] + "…"
    assert alerts.message_sent(conn, room.junior, room.rid, write(conn, room.rid), "김하늘", False, True, text)["body"] == cut
    assert alerts.request_received(conn, room.senior, room.rid, "이도윤", False, "기타 질문", text[8:])["body"] == "기타 질문 · " + cut[8:]


def test_viewing_room_gets_nothing(conn, room):
    # 받는 사람이 8초 안에 그 대화방을 물었으면 msg: 줄도 휴대폰 알림도 없다. 구독이 아이폰이어도 같다(4-3절, DIFF-348)
    alerts.chat_viewing(conn, room.senior, room.rid)
    room.clock.now = NOW + timedelta(seconds=7)
    assert alerts.message_sent(conn, room.senior, room.rid, write(conn, room.rid, "from"), "이도윤", False, False, "질문 하나 더요") is None
    assert msg_rows(conn, room.senior) == []
    # 8초가 지나면 보고 있지 않다
    room.clock.now = NOW + timedelta(seconds=8)
    mid = write(conn, room.rid, "from")
    got = alerts.message_sent(conn, room.senior, room.rid, mid, "이도윤", False, False, "질문 하나 더요")
    assert got == chat_note(room.senior, room.rid, "이도윤 님이 메시지를 보냈어요", "질문 하나 더요")
    assert msg_rows(conn, room.senior) == [(f"msg:{mid}", mid, room.clock.now, False, False)]


def test_viewing_other_room(conn, room):
    alerts.chat_viewing(conn, room.senior, room.other)
    mid = write(conn, room.rid, "from")
    assert alerts.message_sent(conn, room.senior, room.rid, mid, "이도윤", False, False, "질문") is not None
    assert [r[0] for r in msg_rows(conn, room.senior)] == [f"msg:{mid}"]


def test_chat_viewing_overwrites(conn, room):
    # 기록으로 쌓지 않고 (그 사람, 그 대화) 줄 하나를 '지금 + 8초'로 덮어쓴다(4-3절)
    alerts.chat_viewing(conn, room.senior, room.rid)
    room.clock.now = NOW + timedelta(seconds=3)
    alerts.chat_viewing(conn, room.senior, room.rid)
    assert viewing(conn, room) == {(room.senior, room.rid): NOW + timedelta(seconds=11)}


@pytest.mark.parametrize("call", ["chat_viewing", "message_sent"])
def test_expired_rows_dropped(conn, room, call):
    # 시각이 지난 줄은 누구 것이든 다음 chat_viewing·message_sent 뒤 없다(4-3절)
    second = timedelta(seconds=1)
    rows = [(room.junior, room.rid, NOW), (room.junior, room.other, NOW + second), (room.senior, room.rid, NOW - second)]
    for uid, rid, until in rows:
        conn.execute(t.chat_viewing.insert().values(user_id=uid, request_id=rid, until=until))
    left = {(room.junior, room.other): NOW + second}
    if call == "chat_viewing":
        alerts.chat_viewing(conn, room.senior, room.rid)  # 자기 줄이 지났어도 덮어쓴다
        left[room.senior, room.rid] = NOW + 8 * second
    else:
        # 후배 줄은 지금 지났다(지금까지 보던 것은 보고 있지 않다)
        assert alerts.message_sent(conn, room.junior, room.rid, write(conn, room.rid), "김하늘", False, True, "답") is not None
    assert viewing(conn, room) == left


@pytest.mark.parametrize("name, anon, title", [("이도윤", False, "이도윤 님이 질문을 보냈어요"), ("익명 후배", True, "익명 후배가 질문을 보냈어요")])
def test_request_received(conn, room, name, anon, title):
    got = alerts.request_received(conn, room.senior, room.rid, name, anon, "근로장학생 모집", "기부처별 제출 서류는 어디서 확인하나요?")
    assert got == chat_note(room.senior, room.rid, title, "근로장학생 모집 · 기부처별 제출 서류는 어디서 확인하나요?")
    assert msg_rows(conn, room.senior) == []  # 새 질문은 알림함이 chat_alert_items로 만든다(4-2절)


def test_request_accepted(conn, room):
    got = alerts.request_accepted(conn, room.junior, room.rid, "김하늘", "근로장학생 모집")
    assert got == chat_note(room.junior, room.rid, "김하늘 선배가 대화 요청을 수락했어요", "근로장학생 모집 · 곧 답변이 올 거예요")
    assert msg_rows(conn, room.junior) == []


def test_deliver(conn, room):
    # 확정한 뒤 따로 연 거래에서 그 사람의 구독마다 보낸다. 보고 있는 대화(None)는 보내지 않는다
    push.deliver(alerts.request_accepted(conn, room.junior, room.rid, "김하늘", "근로장학생 모집"))
    push.deliver(None)
    body = {"title": "김하늘 선배가 대화 요청을 수락했어요", "body": "근로장학생 모집 · 곧 답변이 올 거예요"}
    assert sent_to(room.sent) == [(FCM, body | {"path": f"chat/{room.rid}", "tag": f"chat:{room.rid}"})]


# 반복 작업(S58, 5-3절, 10절 '반복 작업'·'마감 반복 작업'·'지우기'의 뒤 문장)

NOV6_9 = datetime(2026, 11, 6, 9, 0, tzinfo=KST)  # 금요일


@pytest.fixture
def due(conn, fake, fake_clock, two, sent):
    """2026-11-06 9시. 첫 사람이 구독 하나를 가진다. 가짜 saved_plans는 개발 DB의 누구에게나 같은 목록을 주므로
    보낸 것은 이 구독으로만 센다."""
    fake_clock.now = NOV6_9
    push.save(conn, two[0], FCM, **KEYS)
    return fake


def pushed(sent, endpoint=FCM):
    return [c["data"] for c in sent.calls if c["subscription_info"]["endpoint"] == endpoint]


def note(pid, n, body="공지 원문에서 준비할 것을 확인해 주세요"):
    return {"title": f"근로장학생 모집 마감이 {n}일 남았어요", "body": body, "path": f"programs/{pid}", "tag": f"due:{pid}"}


def test_deadline_push_only_7_and_1_days(conn, due, sent):
    due.plans += [
        plan(1, "2026-11-13"),  # 7일
        plan(2, "2026-11-07T18:00"),  # 1일
        plan(3, "2026-11-09"),  # 3일
        plan(4, "2026-11-06T18:00"),  # 오늘 마감은 알림함에만
        plan(5, "2026-11-13", saved_at=NOV6_9 - timedelta(hours=1)),  # 오늘 담음
        plan(6, "2026-11-07", notify=False),  # 프로그램 알림 끔
    ]
    assert push.push_deadlines() is True
    assert sorted(pushed(sent), key=lambda d: d["tag"]) == [note(1, 7), note(2, 1)]


def test_deadline_push_once(conn, due, sent, two):
    due.plans += [plan(1, "2026-11-13"), plan(2, "2026-11-07")]
    nov6 = datetime(2026, 11, 6, tzinfo=KST)
    # 9시 전에 알림함에서 읽은 줄도 보낸다. 보냄 표시만 바꾼다
    conn.execute(t.alerts.insert().values(user_id=two[0], key="due:2:1", at=nov6, read=True, pushed=False))
    push.push_deadlines()
    push.push_deadlines()
    assert len(pushed(sent)) == 2
    c = t.alerts.c
    rows = conn.execute(select(c.key, c.at, c.read, c.pushed).where(c.user_id == two[0]).order_by(c.key)).all()
    assert [tuple(r) for r in rows] == [("due:1:7", nov6, False, True), ("due:2:1", nov6, True, True)]


def test_deadline_push_retries_after_failure(conn, due, sent, two, monkeypatch, caplog):
    # 한 사람이 실패해도 다음 사람에게는 보내고, 그날을 끝내지 않아 다음에 다시 훑는다(리뷰). 이미 보낸 것은 다시 가지 않는다
    me, you = two
    push.save(conn, you, APPLE, **KEYS)
    due.plans.append(plan(1, "2026-11-13"))
    real, fail = alerts.program_alerts, {me}

    def flaky(c, uid):
        if uid in fail:
            raise RuntimeError("DB 연결이 끊겼다")
        return real(c, uid)

    monkeypatch.setattr(alerts, "program_alerts", flaky)
    assert push.push_deadlines() is False
    assert (pushed(sent), pushed(sent, APPLE)) == ([], [note(1, 7)])
    assert "마감 휴대폰 알림" in caplog.text
    fail.clear()
    assert push.push_deadlines() is True
    assert (pushed(sent), pushed(sent, APPLE)) == ([note(1, 7)], [note(1, 7)])


@pytest.mark.parametrize("now", [datetime(2026, 11, 5, 10, 0, tzinfo=KST), datetime(2026, 11, 6, 8, 59, tzinfo=KST)])
def test_deadline_push_waits(conn, due, sent, fake_clock, now):
    fake_clock.now = now
    due.plans.append(plan(1, "2026-11-12" if now.day == 5 else "2026-11-13"))
    assert push.push_deadlines() is None  # 보낼 때 전은 실패(거짓)와 다르다
    assert pushed(sent) == []


def test_deadline_push_needs_my_page_switch(conn, due, sent, two):
    due.plans.append(plan(1, "2026-11-13"))
    conn.execute(users.update().where(users.c.id == two[0]).values(notify_deadline=False))
    push.push_deadlines()
    assert pushed(sent) == []


@pytest.mark.parametrize(
    "tasks, body",
    [
        ([task(1, "2026-11-09")], "다음 준비: 재학증명서 발급 · 11월 9일(월)까지"),
        ([task(1, None)], "다음 준비: 재학증명서 발급"),
        ([task(1, "2026-11-09", done=True)], "준비할 일을 모두 마쳤어요. 공식 경로로 지원하세요"),
        ([], "공지 원문에서 준비할 것을 확인해 주세요"),
        ([task(1, None, text="가" * 120)], ("다음 준비: " + "가" * 120)[:100] + "…"),  # 내용은 100자까지(3-8절)
    ],
)
def test_deadline_push_body(conn, due, sent, tasks, body):
    due.plans.append(plan(1, "2026-11-13", tasks=tasks))
    push.push_deadlines()
    assert pushed(sent) == [note(1, 7, body)]


def test_purge(conn, two, fake_clock):
    me, you = two
    fake_clock.now = NOW
    rid = conn.scalar(
        chat_requests.insert()
        .values(from_user=me, to_user=you, anon=False, status="accepted", silent=False, created_at=AT)
        .returning(chat_requests.c.id)
    )
    conn.execute(
        t.alerts.insert(),
        [
            {"user_id": me, "key": "due:1:7", "at": NOW - timedelta(days=30, seconds=1), "read": True, "pushed": True},
            {"user_id": me, "key": "due:2:7", "at": NOW - timedelta(days=29), "read": False, "pushed": True},
        ],
    )
    conn.execute(
        t.chat_viewing.insert(),
        [{"user_id": me, "request_id": rid, "until": NOW - timedelta(seconds=1)}, {"user_id": you, "request_id": rid, "until": NOW + timedelta(seconds=5)}],
    )
    push.purge(conn)
    assert conn.scalars(select(t.alerts.c.key).where(t.alerts.c.user_id == me)).all() == ["due:2:7"]
    assert conn.scalars(select(t.chat_viewing.c.user_id).where(t.chat_viewing.c.request_id == rid)).all() == [you]


def test_tick_once_a_day(conn, fake_clock, monkeypatch):
    # 마감 휴대폰 알림은 보낼 때가 된 뒤 하루 한 번, 지우기는 하루 한 번. 지우기가 실패해도 알림을 막지 않게 알림이 먼저다(리뷰)
    calls = []
    monkeypatch.setattr(push, "purge", lambda c: calls.append("purge"))
    monkeypatch.setattr(push, "push_deadlines", lambda: calls.append("due") or (True if fake_clock.now.hour >= 9 else None))
    done = {}
    for now in [(6, 8, 0), (6, 8, 1), (6, 9, 0), (6, 9, 1), (7, 0, 0)]:
        fake_clock.now = datetime(2026, 11, *now, tzinfo=KST)
        push.tick(done)
    assert calls == ["due", "purge", "due", "due", "due", "purge"]


def test_tick_retries_failures_five_times_a_day(conn, fake_clock, monkeypatch):
    # 계속 실패하는 사람이 있어도 1분마다 모두를 훑지 않는다(S58 재리뷰). 다음 날은 다시 한다
    calls = []
    monkeypatch.setattr(push, "purge", lambda c: None)
    monkeypatch.setattr(push, "push_deadlines", lambda: calls.append(fake_clock.now.day) or False)
    done = {}
    for day, minute in [(6, m) for m in range(8)] + [(7, 0)]:
        fake_clock.now = datetime(2026, 11, day, 9, minute, tzinfo=KST)
        push.tick(done)
    assert calls == [6] * 5 + [7]


def test_tick_drops_expired_alumni_files_every_minute(conn, fake_clock, monkeypatch):
    # 처리방침 '늦어도 만든 날부터 7일'이라 사람이 destruction-list를 돌리기를 기다리지 않는다(account 5-2절, S35 리뷰)
    calls = []
    monkeypatch.setattr(push, "purge", lambda c: calls.append("purge"))
    monkeypatch.setattr(push, "push_deadlines", lambda: calls.append("due") or True)
    monkeypatch.setattr(alumni, "drop_expired", lambda c: calls.append("alumni"))
    done = {}
    for minute in range(2):
        fake_clock.now = datetime(2026, 11, 6, 9, minute, tzinfo=KST)
        push.tick(done)
    assert calls == ["due", "purge", "alumni", "alumni"]  # 알림·지우기 뒤라 실패해도 그것들을 막지 않는다


def test_tick_drops_alumni_files_even_if_purge_fails(conn, fake_clock, monkeypatch):
    # 하루 지우기가 날마다 실패해도 동문 정보 파일은 7일에 지운다(S35 재리뷰)
    calls = []

    def purge(c):
        raise RuntimeError("지우기가 시간 초과로 끊겼다")

    monkeypatch.setattr(push, "purge", purge)
    monkeypatch.setattr(push, "push_deadlines", lambda: True)
    monkeypatch.setattr(alumni, "drop_expired", lambda c: calls.append("alumni"))
    fake_clock.now = datetime(2026, 11, 6, 9, 0, tzinfo=KST)
    with pytest.raises(RuntimeError):
        push.tick({})
    assert calls == ["alumni"]


class Stop(BaseException):
    pass


def test_jobs_keep_running_after_failure(monkeypatch, caplog):
    seen = []

    def tick(done):
        seen.append(done)
        if len(seen) == 1:
            raise RuntimeError("DB에 붙지 못했다")
        if len(seen) == 3:
            raise Stop

    monkeypatch.setattr(push, "tick", tick)
    monkeypatch.setattr(push, "EVERY", 0)
    with pytest.raises(Stop):
        asyncio.run(push.jobs())
    assert len(seen) == 3 and seen[0] is seen[2]  # 같은 '마친 날'을 넘긴다
    assert "반복 작업" in caplog.text


@pytest.mark.parametrize("value, started", [("true", 1), ("false", 0)])
def test_jobs_start_with_app_only_when_on(monkeypatch, value, started):
    from konnect.api.main import app

    calls = []
    monkeypatch.setenv("NOTIFY_JOBS", value)
    monkeypatch.setattr(push, "jobs", lambda: calls.append(1) or asyncio.sleep(0))
    with TestClient(app):  # with로 열어야 lifespan이 돈다
        pass
    assert len(calls) == started


# 알림함 목록과 읽음(S57 ①, 4-1절, 6-2·6-3절, 10절 '종류'·'대화'·'정렬'·'읽음'). 대화 셋은 community 함수를 가짜로 바꾼다(10절).


@pytest.fixture
def box(fake, monkeypatch):
    """chat_alert_items를 가짜로 바꾼다. 시험이 세 줄을 채우고, notify가 넘긴 msg_ids를 남긴다."""
    f = SimpleNamespace(asks=[], accepted=[], messages=[], msg_ids=None)

    def items(conn, user_id, msg_ids):
        f.msg_ids = msg_ids
        return {"asks": f.asks, "accepted": f.accepted, "messages": f.messages}

    monkeypatch.setattr(chat, "chat_alert_items", items)
    return f


def ask(rid, at=NOW, name="익명 후배", topic="기타 질문", text="기부처별 제출 서류는 어디서 확인하나요?"):
    return {"request_id": rid, "name": name, "topic": topic, "text": text, "at": at}


def accepted(rid, at=NOW, name="김하늘", topic="IT 현장실습생 모집"):
    return {"request_id": rid, "name": name, "topic": topic, "at": at}


def message(mid, rid, at=NOW, name="김하늘", from_senior=True, read=False):
    return {"msg_id": mid, "request_id": rid, "name": name, "from_senior": from_senior, "text": "서류를 다 준비해 뒀어요.", "at": at, "read": read}


def mark(conn, uid, key, at=NOW, read=True, msg_id=None, pushed=False):
    """alerts 줄 하나(새 메시지 줄이나 읽음·보냄 표시)."""
    conn.execute(t.alerts.insert().values(user_id=uid, key=key, msg_id=msg_id, at=at, read=read, pushed=pushed))


def test_list_chat(conn, box, room):
    me = room.junior
    a, b, c = (write(conn, room.rid) for _ in range(3))
    for mid in (a, b, c):
        mark(conn, me, f"msg:{mid}", read=False, msg_id=mid)
    other = write(conn, room.rid, side="from")
    mark(conn, room.senior, f"msg:{other}", read=False, msg_id=other)  # 남의 줄은 넘기지 않는다
    box.asks = [ask(12)]
    box.accepted = [accepted(9), accepted(10, name=alerts.WITHDRAWN)]
    box.messages = [message(a, 9), message(b, 9, name=alerts.WITHDRAWN), message(c, 11, name="이도윤", from_senior=False)]

    got = {x["key"]: x for x in alerts.alert_list(conn, me)}
    assert sorted(box.msg_ids) == [a, b, c]
    common = {"category": None, "at": NOW, "read": False}
    msg = {"kind": "msg", "label": "새 메시지", "sub": "서류를 다 준비해 뒀어요.", "link": "/chat/9"} | common
    acc = {"kind": "acc", "label": "대화 연결", "sub": "IT 현장실습생 모집 · 지금 대화를 시작할 수 있어요"} | common
    assert got == {
        "req:12": {
            "key": "req:12", "kind": "req", "label": "새 질문", "title": "익명 후배 · 기타 질문",
            "sub": "기부처별 제출 서류는 어디서 확인하나요?", "link": "/chat/12",
        } | common,
        "acc:9": {"key": "acc:9", "title": "김하늘 선배가 대화 요청을 수락했어요", "link": "/chat/9"} | acc,
        "acc:10": {"key": "acc:10", "title": "탈퇴한 사용자가 대화 요청을 수락했어요", "link": "/chat/10"} | acc,  # DIFF-342
        f"msg:{a}": msg | {"key": f"msg:{a}", "title": "김하늘 선배"},
        f"msg:{b}": msg | {"key": f"msg:{b}", "title": "탈퇴한 사용자"},
        f"msg:{c}": msg | {"key": f"msg:{c}", "title": "이도윤", "link": "/chat/11"},  # 후배 글
    }


def test_list_alumni_gets_accepted_too(conn, box):
    # 대화 연결은 신분이 아니라 방향으로 정한다. 내가 보낸 요청이 수락되면 졸업생에게도 간다(v2-1106 3-6절)
    box.asks, box.accepted, box.messages = [ask(12)], [accepted(9)], [message(301, 9)]
    assert [x["kind"] for x in alerts.alert_list(conn, add_user(conn, role="alumni"))] == ["msg", "req", "acc"]


def test_list_30_days(conn, box):
    edge = NOW - alerts.KEEP  # 반복 작업이 지우는 줄과 같은 경계(5-3절)
    box.asks = [ask(1, at=edge), ask(2, at=edge - timedelta(seconds=1))]
    assert [x["key"] for x in alerts.alert_list(conn, add_user(conn))] == ["req:1"]


def test_list_order(conn, box, fake):
    # 온 시각이 늦은 순, 같으면 3-2절 표의 순서, 그다음 key 순(4-1절)
    fake.plans.append(plan(tasks=[task(1, "2026-10-28")]))  # due·task는 오늘 0시
    box.asks = [ask(4, at=MIDNIGHT), ask(3, at=MIDNIGHT)]
    box.accepted = [accepted(9, at=MIDNIGHT)]
    box.messages = [message(301, 9, at=MIDNIGHT), message(302, 9)]
    got = [x["key"] for x in alerts.alert_list(conn, add_user(conn))]
    assert got == ["msg:302", "msg:301", "req:3", "req:4", "acc:9", "due:41230:3", "task:41230:1"]


def answered(conn, uid, kind="inquiry", at=MIDNIGHT, answer="다음 학기 첫날에 바뀌어요."):
    """운영팀이 답한 피드백·문의 한 줄(v2-1106 3-8절). 번호를 준다."""
    row = {"user_id": uid, "kind": kind, "body": "본문", "created_at": AT, "answer": answer, "answered_at": at}
    return conn.scalar(feedback.insert().values(row).returning(feedback.c.id))


@pytest.mark.parametrize("role", ["student", "alumni"])
def test_list_feedback_reply(conn, box, fake, role):
    # 재학생·졸업생 모두 받는다. 같은 시각이면 3-2절 표의 종류 다음이다(v2-1106 3-8절)
    me = add_user(conn, role=role)
    box.asks = [ask(12, at=MIDNIGHT)]
    fid = answered(conn, me)
    answered(conn, me, answer=None, at=None)  # 답이 없다
    answered(conn, add_user(conn, email="s67notifytest02@gmail.com"))  # 남의 것
    got = alerts.alert_list(conn, me)
    assert [x["key"] for x in got] == ["req:12", f"feedback:{fid}"]
    assert got[1] == {
        "key": f"feedback:{fid}", "kind": "feedback", "label": "피드백·문의", "title": "문의에 답했어요",
        "sub": "다음 학기 첫날에 바뀌어요.", "category": None, "at": MIDNIGHT, "read": False, "link": None,
    }


def test_list_read(conn, box, room):
    me = room.junior
    a, b, c = (write(conn, room.rid) for _ in range(3))
    mark(conn, me, f"msg:{a}", msg_id=a)  # 알림을 눌렀다
    mark(conn, me, f"msg:{b}", read=False, msg_id=b)
    mark(conn, me, f"msg:{c}", read=False, msg_id=c)
    mark(conn, me, "req:12")
    box.asks = [ask(12), ask(13)]
    box.messages = [message(a, room.rid), message(b, room.rid, read=True), message(c, room.rid)]  # b는 대화방에서 읽었다(DIFF-337)
    got = {x["key"]: x["read"] for x in alerts.alert_list(conn, me)}
    assert got == {f"msg:{a}": True, f"msg:{b}": True, f"msg:{c}": False, "req:12": True, "req:13": False}


def test_read(conn, box, fake):
    me = add_user(conn)
    fake.plans.append(plan())
    asked = MIDNIGHT + timedelta(hours=8)
    box.asks = [ask(12, at=asked)]
    for key in ("due:41230:3", "req:12"):
        alerts.mark_read(conn, me, key)
    # 줄의 at은 알림의 온 시각이고 누른 시각(NOW)은 어디에도 없다(6-3절, 7절)
    assert sorted(msg_rows(conn, me)) == [("due:41230:3", None, MIDNIGHT, True, False), ("req:12", None, asked, True, False)]
    assert [x["read"] for x in alerts.alert_list(conn, me)] == [True, True]


def test_read_keeps_pushed(conn, box, fake):
    me = add_user(conn)
    fake.plans.append(plan())
    mark(conn, me, "due:41230:3", at=MIDNIGHT, read=False, pushed=True)  # 마감 휴대폰 알림을 보낸 줄(5-3절)
    alerts.mark_read(conn, me, "due:41230:3")
    alerts.mark_read(conn, me, "due:41230:3")  # 이미 읽었어도 된다
    assert msg_rows(conn, me) == [("due:41230:3", None, MIDNIGHT, True, True)]


def test_read_msg(conn, box, room):
    mine, others = write(conn, room.rid), write(conn, room.rid, side="from")
    mark(conn, room.junior, f"msg:{mine}", read=False, msg_id=mine)
    mark(conn, room.senior, f"msg:{others}", read=False, msg_id=others)
    alerts.mark_read(conn, room.junior, f"msg:{mine}")
    alerts.mark_read(conn, room.junior, f"msg:{others}")  # 줄이 없는 msg: 키는 줄을 만들지 않는다
    assert msg_rows(conn, room.junior) == [(f"msg:{mine}", mine, NOW, True, False)]
    assert msg_rows(conn, room.senior) == [(f"msg:{others}", others, NOW, False, False)]


def test_read_not_in_list(conn, box):
    # 지금 목록에 없는 키는 온 시각을 몰라 줄을 만들지 않는다(AI가 정함). 아무 키로 줄을 쌓지 못하게도 한다
    me = add_user(conn)
    alerts.mark_read(conn, me, "req:12")
    assert msg_rows(conn, me) == []
