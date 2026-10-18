# FastAPI 뼈대와 DB 연결(server.md S1) 시험: /api/health, 요청마다 DB 거래, 오류 응답 모양, 엔진 설정, 한국 시간, 시험 DB 확인.
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from konnect.api.deps import Conn, api_error
from konnect.api.main import app
from konnect.core import clock, db

BACKEND = Path(__file__).parents[1]


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": 1}


def test_health_db_unreachable(monkeypatch):
    # psycopg는 연결 대기가 기본 130초이고, Windows에서는 닫힌 포트도 그때까지 기다린다. 시험만 2초(최소값)로 줄인다.
    unreachable = db.make_engine("postgresql+psycopg://konnect@127.0.0.1:1/konnect?connect_timeout=2")
    monkeypatch.setattr(db, "open_session", lambda: Session(unreachable))
    r = TestClient(app).get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"detail": {"code": "db_unavailable"}}  # 오류 문구(호스트 등)를 싣지 않는다


# 거래 시험용 앱. 진짜 app에 경로를 붙이지 않는다(로그인 없는 경로 목록 시험, S9).
probe = FastAPI()


@probe.post("/write/{status}")
def write(status: int, session: Conn):
    session.execute(text("INSERT INTO probe VALUES (1)"))
    if status == 500:
        raise RuntimeError("예상 밖 예외")
    if status != 200:
        raise api_error(status, "probe", n=1)
    return {}


@pytest.mark.parametrize(("status", "rows"), [(200, 1), (400, 1), (500, 0), (502, 0)])
def test_commit_unless_5xx(conn, status, rows):
    conn.execute(text("CREATE TEMP TABLE probe (n int)"))
    r = TestClient(probe, raise_server_exceptions=False).post(f"/write/{status}")
    assert r.status_code == status
    if status == 500:
        assert r.text == "Internal Server Error"  # 예외 내용을 응답에 싣지 않는다
    elif status != 200:
        assert r.json() == {"detail": {"code": "probe", "n": 1}}
    assert conn.execute(text("SELECT count(*) FROM probe")).scalar_one() == rows


def test_bad_value_is_default_422(conn):
    r = TestClient(probe).post("/write/abc")
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], list)


def test_engine_options(engine, monkeypatch):
    with engine.connect() as c:
        assert c.connection.driver_connection.prepare_threshold is None
    url = make_url(os.environ["DATABASE_URL"])
    assert not isinstance(db.make_engine(url).pool, NullPool)
    monkeypatch.setenv("VERCEL", "1")
    assert isinstance(db.make_engine(url).pool, NullPool)


def test_import_does_not_need_database_url():
    env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    r = subprocess.run([sys.executable, "-c", "import konnect.api.main"], cwd=BACKEND, env=env, capture_output=True)
    assert r.returncode == 0, r.stderr


def test_now_is_korea_time():
    assert clock.now().utcoffset() == timedelta(hours=9)


def test_fake_clock(fake_clock):
    fake_clock.now += timedelta(minutes=10)
    assert clock.now() == datetime(2026, 10, 26, 9, 10, tzinfo=clock.KST)


def test_stops_when_db_is_not_local():
    env = {**os.environ, "DATABASE_URL": "postgresql+psycopg://konnect:fake-pw-x@db.example.invalid:6543/konnect"}
    cmd = [sys.executable, "-m", "pytest", "--co", "-q", "-p", "no:cacheprovider", "tests/test_api_health.py"]
    r = subprocess.run(cmd, cwd=BACKEND, env=env, capture_output=True)
    out = r.stdout + r.stderr
    assert r.returncode == 2 and b"Exit:" in r.stderr, out
    assert b"fake-pw-x" not in out and b"example.invalid" not in out
