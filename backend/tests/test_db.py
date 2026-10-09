# DB에 접속되는지, 운영 서버와 같은 PostgreSQL 17인지 확인한다.
# 내 PC에서 실행: backend 폴더에서 `uv run --env-file ../.env pytest` (개발용 DB를 먼저 켠다)
import os

import psycopg


def test_db_is_postgresql_17():
    # .env의 주소는 SQLAlchemy 형식(postgresql+psycopg://)이라 psycopg가 읽는 형식으로 바꾼다.
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url) as conn:
        version = conn.execute("SELECT version()").fetchone()[0]
    assert version.startswith("PostgreSQL 17."), version
