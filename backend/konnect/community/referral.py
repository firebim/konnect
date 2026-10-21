"""추천인 찾기와 저장(community 명세 4-8절, server.md S52). 추천인은 온보딩을 마친 졸업생만 된다."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import referrals, referrer_searches

DAILY_LIMIT = 10


class BadReferrer(Exception):
    """추천인이 온보딩을 마친 졸업생이 아니거나 나 자신이다."""


class SearchLimit(Exception):
    """오늘 찾기를 10번 썼다."""


def _onboarded_alumni():
    return (users.c.role == "alumni") & users.c.onboarded_at.is_not(None)


def search(conn, user_id, adm_year, name):
    """오늘(한국 시간) 횟수를 1 올리고 입학년도와 이름이 같은 사람 `(줄 목록, 남은 횟수)`를 준다. 나는 뺀다.

    횟수는 한 문장으로 올려 요청이 겹쳐도 10을 넘지 않는다. 10번을 썼으면 `SearchLimit`.
    """
    count = conn.scalar(
        insert(referrer_searches)
        .values(user_id=user_id, day=clock.today(), count=1)
        .on_conflict_do_update(
            index_elements=[referrer_searches.c.user_id, referrer_searches.c.day],
            set_={"count": referrer_searches.c.count + 1},
            where=referrer_searches.c.count < DAILY_LIMIT,
        )
        .returning(referrer_searches.c.count)
    )
    if count is None:
        raise SearchLimit
    rows = conn.execute(
        select(users.c.id, users.c.name, users.c.department, users.c.adm_year)
        .where(_onboarded_alumni(), users.c.adm_year == adm_year, users.c.name == name, users.c.id != user_id)
        .order_by(users.c.id)
    ).mappings()
    return [dict(r) for r in rows], DAILY_LIMIT - count


def forget_user(conn, user_id):
    """탈퇴·'처음부터'·해지(account delete_user)가 부른다. 찾기 횟수와 추천인(내가 적은 것·나를 적은 것)을 지운다(4-10절).

    users 줄을 FOR UPDATE로 잠근 거래 안에서 부른다. S53의 community `forget_user`가 생기면 그쪽이 대신한다.
    """
    conn.execute(referrer_searches.delete().where(referrer_searches.c.user_id == user_id))
    conn.execute(referrals.delete().where((referrals.c.user_id == user_id) | (referrals.c.referrer_id == user_id)))


def save_referral(conn, user_id, referrer_id):
    """추천인을 저장한다. 한 사람은 한 번만이라 두 번째부터는 첫 줄이 남는다(온보딩이 409로 막아 API로는 닿지 않는다).

    추천인 줄을 잡고 검사해서, 그 사이 추천인이 탈퇴해 FK 오류(500)가 나지 않게 한다.
    """
    found = conn.scalar(
        select(users.c.id)
        .where(users.c.id == referrer_id, users.c.id != user_id, _onboarded_alumni())
        .with_for_update(read=True)
    )
    if found is None:
        raise BadReferrer
    conn.execute(
        insert(referrals).values(user_id=user_id, referrer_id=referrer_id, created_at=clock.now()).on_conflict_do_nothing()
    )
