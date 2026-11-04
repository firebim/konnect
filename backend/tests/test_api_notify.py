"""알림함 API(server.md S57 ①, notify 명세 6-2·6-3절)와 휴대폰 알림 API(server.md S55, notify 명세 6-4·6-5절)와 로그아웃 때 구독 지우기(account 6-9절, notify 8-2절).
개발 DB에 `alembic upgrade head`를 한 뒤 돈다. 로그인은 의존성을 바꿔 끼우고(test_api_me.py), 로그아웃은 진짜 세션 쿠키로 한다.
"""

from datetime import datetime, timedelta

import pytest
from test_account_delete import session_of
from test_api_me import login  # noqa: F401  시험 도구
from test_api_signup import fake_keys  # noqa: F401  세션 쿠키 서명 키
from test_notify import APPLE, BAD, FCM, KEYS, ask, box, endpoints, fake, msg_rows, two  # noqa: F401  box·fake·two는 시험 도구다

from konnect.account.session import SESSION
from konnect.core.clock import KST
from konnect.notify import push

NOV6 = datetime(2026, 11, 6, tzinfo=KST)
PUBLIC_KEY = "BFakePublicKeyForTestsOnly_0000"


def test_push_key(client, login, two, fake_clock, monkeypatch):
    monkeypatch.setenv("VAPID_PUBLIC_KEY", PUBLIC_KEY)
    login(two[0])
    fake_clock.now = NOV6 - timedelta(seconds=1)
    assert client.get("/api/push/key").json() == {"public_key": PUBLIC_KEY, "deadline_push": False}
    fake_clock.now = NOV6
    assert client.get("/api/push/key").json() == {"public_key": PUBLIC_KEY, "deadline_push": True}


def put(client, me_id, endpoint=FCM, **extra):
    return client.put("/api/push/subs", json={"me_id": me_id, "endpoint": endpoint, "keys": KEYS, **extra})


def test_put_subs(conn, client, login, two):
    me, you = two
    login(me)
    assert put(client, me, expirationTime=None).status_code == 204  # 브라우저 toJSON()에 있는 칸
    assert endpoints(conn, me) == [FCM]
    login(you)
    assert put(client, you).status_code == 204  # 같은 주소면 지금 계정으로 옮긴다
    assert (endpoints(conn, me), endpoints(conn, you)) == ([], [FCM])


@pytest.mark.parametrize("endpoint", BAD)
def test_put_subs_bad_endpoint(conn, client, login, two, endpoint):
    login(two[0])
    r = put(client, two[0], endpoint)
    assert (r.status_code, r.json()) == (400, {"detail": {"code": "bad_endpoint"}})
    assert endpoints(conn, two[0]) == []


@pytest.mark.parametrize(
    "body",
    [
        {"endpoint": FCM},
        {"endpoint": FCM, "keys": {"p256dh": KEYS["p256dh"]}},
        {"endpoint": FCM, "keys": {**KEYS, "auth": "a b"}},  # base64url 글자가 아니다
        {"endpoint": FCM, "keys": {**KEYS, "auth": ""}},
        {"endpoint": FCM, "keys": {**KEYS, "p256dh": "A" * 201}},
    ],
)
def test_put_subs_bad_body(client, login, two, body):
    login(two[0])
    assert client.put("/api/push/subs", json={"me_id": two[0]} | body).status_code == 422


def logout(client, conn, uid, endpoint):
    headers = {"cookie": f"{SESSION}={session_of(conn, uid)}"} if uid else {}
    return client.post("/api/auth/logout", json={"push_endpoint": endpoint}, headers=headers)


def test_logout_removes_endpoint_of_anyone(conn, client, two):
    # 그 주소는 그 기기에서만 알 수 있어 누구의 것이든 지운다(8-2절, 10/21 사용자 정함)
    me, you = two
    push.save(conn, you, FCM, **KEYS)
    push.save(conn, you, APPLE, **KEYS)
    assert logout(client, conn, me, FCM).status_code == 204
    assert endpoints(conn, you) == [APPLE]


def test_logout_without_session_removes_endpoint(conn, client, two):
    # 로그인이 풀린 기기의 syncPush(false)가 세션 없이 부른다(notify 3-9절)
    push.save(conn, two[0], FCM, **KEYS)
    assert logout(client, conn, None, FCM).status_code == 204
    assert endpoints(conn, two[0]) == []


def test_logout_with_nul_endpoint(conn, client, two):
    # DB는 NUL 글자를 받지 않는다. 500이면 로그아웃이 되돌려져 세션이 남는다(S55 보안 리뷰)
    assert logout(client, conn, two[0], FCM + chr(0)).status_code == 204


def test_logout_with_long_endpoint(conn, client, two):
    # 422면 세션이 남으므로 지우기만 건너뛴다(S17 리뷰, 10/21 사용자 정함)
    assert logout(client, conn, two[0], "https://fcm.googleapis.com/".ljust(5000, "a")).status_code == 204


def test_get_alerts_and_read(client, login, two, box):
    box.asks = [ask(12, at=datetime(2026, 10, 27, 8, 47, tzinfo=KST))]
    login(two[0])
    item = {
        "key": "req:12", "kind": "req", "label": "새 질문", "title": "익명 후배 · 기타 질문", "sub": "기부처별 제출 서류는 어디서 확인하나요?",
        "category": None, "at": "2026-10-27T08:47:00+09:00", "read": False, "link": "/chat/12",
    }
    assert client.get("/api/alerts").json() == {"items": [item]}
    r = client.post("/api/alerts/read", json={"me_id": two[0], "key": "req:12"})
    assert (r.status_code, r.content) == (204, b"")
    assert client.get("/api/alerts").json() == {"items": [item | {"read": True}]}


def test_read_msg_without_row(conn, client, login, two):
    login(two[0])
    assert client.post("/api/alerts/read", json={"me_id": two[0], "key": "msg:301"}).status_code == 204
    assert msg_rows(conn, two[0]) == []


@pytest.mark.parametrize(
    "body",
    [
        {"key": "x:1"},
        {"key": "msg:abc"},
        {"key": "msg:1:2"},
        {"key": "due:41230"},
        {"key": "task:41230:"},
        {"key": "feedback:1:2"},
        {"key": "msg:" + "9" * 19},  # 아주 긴 값은 500이 아니라 422(S40 DB 리뷰)
        {"key": "msg:٣"},  # 아라비아 숫자가 아닌 숫자 글자
        {"key": 301},
        {},
        {"key": "req:12", "at": "2026-10-27"},
    ],
)
def test_read_bad_key(client, login, two, body):
    login(two[0])
    assert client.post("/api/alerts/read", json={"me_id": two[0]} | body).status_code == 422


# me_id(6-3·6-5절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 요청이 새 계정으로 처리되지 않는다.
# 계정 확인이 다른 검사(400 bad_endpoint)보다 먼저이고, 아무것도 저장하거나 옮기지 않는다.
def test_put_subs_other_account_is_409_and_saves_nothing(conn, client, login, two):
    me, you = two
    push.save(conn, you, FCM, **KEYS)  # 옛 탭 계정(you)이 저장해 둔 이 기기의 구독
    login(me)  # 새 계정
    for endpoint in (FCM, APPLE, BAD[0]):  # 옮기려는 주소, 새 주소, 틀린 주소 모두 409가 먼저다
        r = put(client, you, endpoint)
        assert (r.status_code, r.json()) == (409, {"detail": {"code": "account_changed"}})
    assert (endpoints(conn, me), endpoints(conn, you)) == ([], [FCM])


def test_read_other_account_is_409_and_saves_nothing(client, login, two, box):
    me, you = two
    box.asks = [ask(12, at=datetime(2026, 10, 27, 8, 47, tzinfo=KST))]
    login(me)
    r = client.post("/api/alerts/read", json={"me_id": you, "key": "req:12"})
    assert (r.status_code, r.json()) == (409, {"detail": {"code": "account_changed"}})
    assert [i["read"] for i in client.get("/api/alerts").json()["items"]] == [False]


# strict라서 자기 번호와 같은 실수·글자도 422다(strict가 없으면 5.0이 5로 바뀐다).
@pytest.mark.parametrize("kind", ["missing", "null", "text", "true", "float", "same_float"])
def test_me_id_must_be_int(conn, client, login, two, kind):
    me = two[0]
    login(me)
    me_ids = {"null": None, "text": str(me), "true": True, "float": me + 0.5, "same_float": float(me)}
    me_id = {} if kind == "missing" else {"me_id": me_ids[kind]}
    assert client.put("/api/push/subs", json={"endpoint": FCM, "keys": KEYS} | me_id).status_code == 422
    assert client.post("/api/alerts/read", json={"key": "req:12"} | me_id).status_code == 422
    assert endpoints(conn, me) == []


def test_needs_login_even_without_me_id(client, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    for r in (client.put("/api/push/subs", json={"endpoint": FCM, "keys": KEYS}), client.post("/api/alerts/read", json={"key": "req:12"})):
        assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})
