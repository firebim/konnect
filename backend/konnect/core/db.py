"""DB 연결(server.md S1). 엔진은 불러올 때(import) 만들지 않고 처음 쓸 때 만든다.

서비스는 DATABASE_URL, 운영 명령(S34)은 서비스 DATABASE_URL 없이 OPS_DATABASE_URL로 make_engine을 부른다.
"""

import os
from functools import cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool


def make_engine(url):
    return create_engine(
        url,
        # psycopg의 자동 준비 문장을 끈다. Supabase 연결 묶음(pooler)에서 깨진다.
        connect_args={"prepare_threshold": None},
        # Vercel은 요청마다 켜질 수 있어 연결을 묶어 두지 않는다. None이면 기본 연결 묶음이다.
        poolclass=NullPool if os.environ.get("VERCEL") else None,
        # SQL 인자(이메일 등)가 오류 기록에 나오지 않게 한다.
        hide_parameters=True,
    )


@cache
def _service_engine():
    return make_engine(os.environ["DATABASE_URL"])


def open_session():
    """서비스 DB의 새 거래. 요청(api/deps.py get_conn)과, 요청과 따로 확정하는 일(S8 ②, S30)이 쓴다.

    시험(tests/conftest.py)이 이 함수를 바꿔 끼우므로 `db.open_session()`으로 부른다.
    따로 확정하는 일은 요청 거래의 첫 문장 전에 끝낸다. 시험에서는 둘 다 같은 연결의 SAVEPOINT라,
    요청 거래 안쪽에서 열면 요청을 되돌릴 때 함께 되돌려진다.
    Session을 쓰지만 ORM 매핑 없이 Core 문장을 session.execute()로 보낸다.
    """
    return Session(_service_engine())
