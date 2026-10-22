# FastAPI 뼈대와 DB 연결(server.md S1) 시험: /api/health, 요청마다 DB 거래, 오류 응답 모양, 엔진 설정, 한국 시간, 시험 DB 확인.
import os
import subprocess
import sys
from contextlib import nullcontext
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.exc import IntegrityError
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


def _has_shape(content):
    # JSON 응답은 모양(schema)이 있어야 하고, 사진 같은 이미지 응답은 형식(image/jpeg 등)만 적혀 있다.
    return bool(content) and ("application/json" not in content or bool(content["application/json"].get("schema")))


def test_openapi_every_response_has_schema():
    # gen:api가 응답 자료형을 만들 수 있게 204 말고 2xx 응답마다 모양이 있어야 한다(base 6-3절).
    missing = [
        f"{method.upper()} {path} {code}"
        for path, ops in app.openapi()["paths"].items()
        for method, op in ops.items()
        for code, r in op["responses"].items()
        if code.startswith("2") and code != "204" and not _has_shape(r.get("content", {}))
    ]
    assert missing == []


def test_openapi_schema_names_have_no_module_path():
    # 두 라우터에 같은 이름의 모델이 있으면 schema.ts 이름에 경로가 붙는다(konnect__api__routers__auth__Sent, F42 ③)
    assert [name for name in app.openapi()["components"]["schemas"] if "__" in name] == []


def test_health_db_unreachable(monkeypatch, caplog):
    # psycopg는 연결 대기가 기본 130초이고, Windows에서는 닫힌 포트도 그때까지 기다린다. 시험만 2초(최소값)로 줄인다.
    unreachable = db.make_engine("postgresql+psycopg://konnect@127.0.0.1:1/konnect?connect_timeout=2")
    monkeypatch.setattr(db, "open_session", lambda: Session(unreachable))
    r = TestClient(app).get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"detail": {"code": "db_unavailable"}}  # 오류 문구(호스트 등)를 싣지 않는다
    assert "DB 오류 health" in caplog.text  # 원인은 서버 기록에 남긴다
    assert "127.0.0.1" not in caplog.text


# 거래 시험용 앱. 진짜 app에 경로를 붙이지 않는다(로그인 없는 경로 목록 시험, S9). 오류 처리기는 app 것을 쓴다.
probe = FastAPI(exception_handlers=app.exception_handlers)


@probe.get("/closed")
def closed():
    raise api_error(403, "closed", open_at=datetime(2026, 10, 26, 9, tzinfo=clock.KST))


def test_error_fields_are_json():
    r = TestClient(probe).get("/closed")
    assert r.status_code == 403
    assert r.json() == {"detail": {"code": "closed", "open_at": "2026-10-26T09:00:00+09:00"}}


@probe.post("/dup")
def dup(session: Conn, nested: bool):
    session.execute(text("CREATE TEMP TABLE dup (n int UNIQUE) ON COMMIT DROP"))
    session.execute(text("INSERT INTO dup VALUES (1)"))
    try:
        with session.begin_nested() if nested else nullcontext():
            session.execute(text("INSERT INTO dup VALUES (1)"))
    except IntegrityError:
        raise api_error(409, "dup") from None
    return {}


@pytest.mark.parametrize(("nested", "status"), [(True, 409), (False, 500)])
def test_broken_transaction_is_not_committed(engine, monkeypatch, nested, status):
    # 시험용 SAVEPOINT가 아니라 운영처럼 진짜 거래로 연다. 깨진 거래의 COMMIT은 오류 없이 모두 되돌린다.
    monkeypatch.setattr(db, "open_session", lambda: Session(engine))
    r = TestClient(probe, raise_server_exceptions=False).post(f"/dup?nested={nested}")
    assert r.status_code == status


@probe.post("/unique")
def unique(session: Conn):
    session.execute(text("CREATE TEMP TABLE uq (email text CONSTRAINT uq_email UNIQUE)"))
    session.execute(text("INSERT INTO uq VALUES (:e), (:e)"), {"e": "someone@gmail.com"})


def test_db_error_logs_no_values(conn, caplog):
    r = TestClient(probe).post("/unique")
    assert r.status_code == 500 and r.text == "Internal Server Error"
    assert "23505" in caplog.text and "uq_email" in caplog.text
    assert "someone" not in caplog.text  # PG 오류 DETAIL의 값을 기록하지 않는다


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


LOCAL = "postgresql+psycopg://konnect:fake-pw-x@127.0.0.1:5432/konnect"
REMOTE = "postgresql+psycopg://konnect:fake-pw-x@db.example.invalid:6543/konnect"


@pytest.mark.parametrize(
    "bad",
    [
        {"DATABASE_URL": REMOTE},
        {"DATABASE_URL": LOCAL + "?host=db.example.invalid"},
        {"DATABASE_URL": LOCAL, "OPS_DATABASE_URL": REMOTE},
        {"DATABASE_URL": LOCAL, "PGHOSTADDR": "192.0.2.1", "PGCONNECT_TIMEOUT": "2"},
    ],
)
def test_stops_when_db_is_not_local(bad):
    # DB를 쓰지 않는 시험도 멈춘다. engine을 거치지 않고 DB에 붙는 시험(test_db.py 등)이 있다.
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_api_health.py::test_now_is_korea_time"]
    r = subprocess.run(cmd, cwd=BACKEND, env={**os.environ, **bad}, capture_output=True)
    out = r.stdout + r.stderr
    assert r.returncode == 2, out
    assert b"fake-pw-x" not in out and b"example.invalid" not in out
