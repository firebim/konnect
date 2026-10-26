"""추천인 찾기와 저장(server.md S52, community 명세 4-8·6-22절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
온보딩이 save_referral을 부르는 쪽은 test_api_me.py다.
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import event, func, select
from test_api_me import ALUMNI, STUDENT, login  # noqa: F401  login은 시험 도구다
from test_tables_account import add_user

from konnect.account.delete import PURGE, delete_user
from konnect.account.session import current_user
from konnect.api.main import app
from konnect.community import referral
from konnect.core.clock import KST
from konnect.core.tables.account import users
from konnect.core.tables.community import referrals, referrer_searches


def alum(conn, n, **values):
    """온보딩을 마친 졸업생(김선배, 2015학번). 값을 바꿔 다른 사람을 만든다."""
    return add_user(conn, email=f"s52reftest{n:02d}@gmail.com", **ALUMNI | values)


def search(client, status=200, **body):
    me_id = app.dependency_overrides[current_user]()  # login(uid)가 정한 사람의 번호
    r = client.post("/api/referrers/search", json={"me_id": me_id, "adm_year": 2015, "name": "김선배"} | body)
    assert r.status_code == status, r.text
    return r.json()


def item(uid, **values):
    return {"id": uid, "name": "김선배", "department": "경영정보학부", "adm_year": 2015} | values


def searches(conn, uid):
    return conn.scalar(select(referrer_searches.c.count).where(referrer_searches.c.user_id == uid))


def test_search_finds_only_onboarded_alumni_with_same_year_and_name(conn, client, login, fake_clock):
    me = alum(conn, 1)  # 나도 김선배·2015학번이라 찾기에 맞지만 나 자신은 뺀다
    found = [alum(conn, 2), alum(conn, 3, department=None)]
    alum(conn, 4, onboarded_at=None)  # 온보딩 전
    add_user(conn, email="s52reftest05@gmail.com", **STUDENT | {"name": "김선배", "adm_year": 2015})  # 재학생
    alum(conn, 6, adm_year=2016)
    alum(conn, 7, name="김선")
    alum(conn, 8, name="김선배 일세")
    login(me)
    assert search(client) == {"items": [item(found[0]), item(found[1], department=None)], "left": 9}


def test_search_strips_name_edges(conn, client, login, fake_clock):
    me, other = alum(conn, 1, name="나"), alum(conn, 2)
    login(me)
    assert search(client, name="  김선배\t")["items"] == [item(other)]


def test_search_student_is_403_and_not_counted(conn, client, login, fake_clock):
    uid = add_user(conn, email="s52reftest01@gmail.com", **STUDENT)
    login(uid)
    assert search(client, 403) == {"detail": {"code": "alumni_only"}}
    assert searches(conn, uid) is None


def test_search_missing_user_is_401(conn, client, login, fake_clock):
    login(2**62)  # 로그인을 확인한 뒤 탈퇴가 먼저 확정됐다
    assert search(client, 401) == {"detail": {"code": "not_logged_in"}}


def test_search_limit_is_10_a_day_by_korean_date(conn, client, login, fake_clock):
    me = alum(conn, 1, name="나")
    login(me)
    fake_clock.now = datetime(2026, 10, 26, 23, 50, tzinfo=KST)
    assert [search(client)["left"] for _ in range(10)] == list(range(9, -1, -1))
    assert search(client, 429) == {"detail": {"code": "search_limit"}}
    assert searches(conn, me) == 10  # 넘어도 올라가지 않는다
    fake_clock.now += timedelta(minutes=11)  # 한국 시간 자정이 지났다
    assert search(client)["left"] == 9


def test_search_limit_is_per_person(conn, client, login, fake_clock):
    first, second = alum(conn, 1, name="나"), alum(conn, 2, name="너")
    login(first)
    for _ in range(10):
        search(client)
    search(client, 429)
    login(second)
    assert search(client)["left"] == 9


@pytest.mark.parametrize("body", [
    {"adm_year": 201}, {"adm_year": 20150}, {"adm_year": "2015"}, {"adm_year": 2015.0}, {"adm_year": True},
    {"adm_year": None}, {"name": ""}, {"name": "   "}, {"name": "가" * 21}, {"name": None}, {"name": 5},
    {"name": "김" + chr(0)},  # NUL은 PostgreSQL이 거절해 500이 된다
])
def test_search_422_is_not_counted(conn, client, login, fake_clock, body):
    me = alum(conn, 1, name="나")
    login(me)
    search(client, 422, **body)
    assert searches(conn, me) is None


@pytest.mark.parametrize("missing", ["adm_year", "name"])
def test_search_missing_field_is_422(conn, client, login, fake_clock, missing):
    me = alum(conn, 1, name="나")
    login(me)
    r = client.post("/api/referrers/search", json={k: v for k, v in {"me_id": me, "adm_year": 2015, "name": "김선배"}.items() if k != missing})
    assert r.status_code == 422


# me_id(6-22절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 찾기가 새 계정의 하루 10번을 쓰지 않는다.
# 계정 확인이 졸업생 확인(403)보다 먼저이고, users 줄을 읽기 전에 거절한다.
def test_search_other_account_is_409_and_not_counted(conn, client, login, fake_clock):
    me, other = alum(conn, 1, name="나"), alum(conn, 2)
    student = add_user(conn, email="s52reftest03@gmail.com", **STUDENT)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    for session in (me, student):  # 재학생이어도 403이 아니라 409다
        login(session)
        assert search(client, 409, me_id=other) == {"detail": {"code": "account_changed"}}
    assert sqls  # 요청이 이 연결로 나갔다(비어 있으면 아래 검사가 아무것도 못 잡는다)
    assert not [sql for sql in sqls if "users" in sql]  # users 줄을 읽기 전에 거절한다
    assert [searches(conn, uid) for uid in (me, other, student)] == [None, None, None]


# strict라서 자기 번호와 같은 실수·글자도 422다(strict가 없으면 5.0이 5로 바뀐다).
@pytest.mark.parametrize("kind", ["missing", "null", "text", "true", "float", "same_float"])
def test_search_me_id_must_be_int(conn, client, login, fake_clock, kind):
    me = alum(conn, 1, name="나")
    login(me)
    me_ids = {"null": None, "text": str(me), "true": True, "float": me + 0.5, "same_float": float(me)}
    body = {"adm_year": 2015, "name": "김선배"} | ({} if kind == "missing" else {"me_id": me_ids[kind]})
    assert client.post("/api/referrers/search", json=body).status_code == 422
    assert searches(conn, me) is None


def test_search_needs_login_even_without_me_id(client, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    r = client.post("/api/referrers/search", json={"adm_year": 2015, "name": "김선배"})
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


def test_search_name_may_be_20_chars(conn, client, login, fake_clock):
    me, other = alum(conn, 1, name="나"), alum(conn, 2, name="가" * 20)
    login(me)
    assert search(client, name="가" * 20)["items"] == [item(other, name="가" * 20)]


def test_save_referral(conn, fake_clock):
    me, referrer = alum(conn, 1, onboarded_at=None), alum(conn, 2)
    referral.save_referral(conn, me, referrer)
    assert conn.execute(select(referrals)).one() == (me, referrer, fake_clock.now)


def test_save_referral_keeps_the_first(conn, fake_clock):
    me, first, second = alum(conn, 1, onboarded_at=None), alum(conn, 2), alum(conn, 3)
    referral.save_referral(conn, me, first)
    referral.save_referral(conn, me, second)
    assert conn.scalars(select(referrals.c.referrer_id)).all() == [first]


def test_save_referral_rejects_everyone_else(conn, fake_clock):
    me = alum(conn, 1)  # 온보딩을 마친 나도 나 자신은 안 된다
    not_onboarded = alum(conn, 2, onboarded_at=None)
    student = add_user(conn, email="s52reftest03@gmail.com", **STUDENT)
    for referrer in (me, not_onboarded, student, 2**62):
        with pytest.raises(referral.BadReferrer):
            referral.save_referral(conn, me, referrer)
    assert conn.execute(select(referrals)).all() == []


@pytest.mark.parametrize("reason", ["탈퇴", "처음부터", PURGE])
def test_delete_user_forgets_searches_and_referrals(conn, fake_clock, reason):
    # 진짜 community 모듈로 지운다. 찾기 횟수와 추천인(내가 적은 것·나를 적은 것)이 남으면 외래 키 때문에 막힌다(S52 리뷰).
    me, referrer = alum(conn, 1), alum(conn, 2)
    fan, writer, written = alum(conn, 3, onboarded_at=None), alum(conn, 4, onboarded_at=None), alum(conn, 5)
    referral.search(conn, me, 2015, "김선배")
    referral.save_referral(conn, me, referrer)
    referral.save_referral(conn, fan, me)
    referral.save_referral(conn, writer, written)  # 남의 추천인은 그대로다
    delete_user(conn, me, reason, delete_reviews=False)
    assert conn.scalar(select(users.c.id).where(users.c.id == me)) is None
    assert conn.scalar(select(func.count()).select_from(referrer_searches)) == 0
    assert conn.execute(select(referrals.c.user_id, referrals.c.referrer_id)).all() == [(writer, written)]


def test_restart_after_search(conn, client, login, fake_clock):
    uid = alum(conn, 1, onboarded_at=None)
    login(uid)
    search(client)
    assert client.post("/api/me/restart", json={"me_id": uid}).status_code == 204
    assert conn.scalar(select(users.c.id).where(users.c.id == uid)) is None


def test_withdraw_as_referrer(conn, client, login, fake_clock):
    me, fan = alum(conn, 1), alum(conn, 2, onboarded_at=None)
    referral.save_referral(conn, fan, me)
    login(me)
    assert client.post("/api/me/withdraw", json={"me_id": me, "delete_reviews": False}).status_code == 204
    assert conn.execute(select(referrals)).all() == []
    assert conn.scalar(select(users.c.id).where(users.c.id == fan)) == fan
