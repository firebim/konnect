"""휴대폰 알림 구독·보내기·지우기(server.md S55, notify 명세 5-1·5-2·5-4·8-2·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
보내기는 pywebpush.webpush를 가짜로 바꿔 받은 인자만 본다(10절, 바깥에 요청하지 않는다).
"""

import json
import os
from types import SimpleNamespace

import pytest
import pywebpush
import requests
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid01, b64urlencode
from sqlalchemy import func, select
from test_tables_account import AT, add_user

from konnect.account.delete import delete_user
from konnect.core.tables import notify as t
from konnect.core.tables.account import users
from konnect.core.tables.community import chat_requests
from konnect.notify import alerts, push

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


def test_send_with_real_pywebpush(conn, two, monkeypatch):
    # 진짜 webpush가 암호화·서명하고 바깥 요청(requests.post)만 가짜다. 넘기는 인자가 라이브러리와 맞는지 본다.
    vapid, browser = Vapid01(), Vapid01()
    vapid.generate_keys()
    browser.generate_keys()
    raw = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    monkeypatch.setenv("VAPID_PRIVATE_KEY", b64urlencode(raw))  # .env.example의 만들기 명령과 같은 모양
    monkeypatch.setenv("VAPID_SUBJECT", "mailto:team@example.com")
    p256dh = b64urlencode(browser.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))
    push.save(conn, two[0], FCM, p256dh=p256dh, auth=b64urlencode(os.urandom(16)))
    posts = []
    monkeypatch.setattr(requests, "post", lambda url, **kw: posts.append((url, kw)) or SimpleNamespace(status_code=201, text="", headers={}))
    push.send(conn, two[0], **NOTE)
    [(url, kw)] = posts
    assert (url, kw["timeout"], kw["headers"]["ttl"], kw["headers"]["content-encoding"]) == (FCM, 5, "86400", "aes128gcm")
    assert kw["headers"]["Authorization"].startswith("vapid t=")
    assert "김하늘".encode() not in kw["data"]  # 암호화돼 나간다(5-2절)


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
