# 시험 도구(server.md S1): 시험마다 되돌리는 DB 연결, 그 연결을 쓰는 TestClient, 가짜 시계.
# 앱이 확정해도 시험의 바깥 거래 안에서 SAVEPOINT로만 확정되므로 시험이 끝나면 아무것도 남지 않는다.
import os
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url
from sqlalchemy.orm import Session

from konnect.api.main import app
from konnect.core import clock, db


def pytest_sessionstart(session):
    # Supabase 같은 바깥 DB에서 시험이 돌지 않게 한다. 문구에 주소를 넣지 않는다.
    url = os.environ.get("DATABASE_URL")
    if not url:
        return
    try:
        host = make_url(url).host
    except Exception:
        host = None
    if host != "127.0.0.1":
        pytest.exit("DATABASE_URL의 호스트가 127.0.0.1이 아니라 시험을 멈춘다(개발용 DB에서만 시험한다).", returncode=2)


@pytest.fixture(scope="session")
def engine():
    # URL 객체는 repr에서 비밀번호를 가려, 오류 출력에 인자로 찍혀도 보이지 않는다.
    eng = db.make_engine(make_url(os.environ["DATABASE_URL"]))
    yield eng
    eng.dispose()


@pytest.fixture
def conn(engine, monkeypatch):
    """시험 하나의 바깥 거래. 앱이 여는 거래(db.open_session)는 이 연결의 SAVEPOINT가 된다."""
    with engine.connect() as c:
        outer = c.begin()
        monkeypatch.setattr(db, "open_session", lambda: Session(bind=c, join_transaction_mode="create_savepoint"))
        yield c
        outer.rollback()


@pytest.fixture
def client(conn):
    return TestClient(app)


@pytest.fixture
def fake_clock(monkeypatch):
    """clock.now()를 바꿔 끼운다. 시간은 `fake_clock.now += timedelta(minutes=10)`처럼 넘긴다."""
    fake = SimpleNamespace(now=datetime(2026, 10, 26, 9, 0, tzinfo=clock.KST))
    monkeypatch.setattr(clock, "now", lambda: fake.now)
    return fake
