# API 공통(server.md S1, base 6-1절) 시험: 다른 출처에서 온 요청 막기, 모든 응답의 Cache-Control: no-store, APP_URL 없으면 켜지지 않기.
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

from konnect.api import main
from konnect.api.main import app

BACKEND = Path(__file__).parents[1]

# 진짜 app과 같은 미들웨어·오류 처리기를 쓰는 시험용 앱. 진짜 app에 경로를 붙이지 않는다(S9).
probe = FastAPI(middleware=app.user_middleware, exception_handlers=app.exception_handlers)


@probe.post("/write")
def write():
    return {}


@probe.get("/read")
def read():
    return {}


@probe.post("/number/{n}")
def number(n: int):
    return {}


@probe.post("/boom")
def boom():
    raise RuntimeError("예상 밖 예외")


@probe.post("/db-boom")
def db_boom():
    raise DBAPIError("SELECT 1", {}, Exception("DB 오류"))


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(main, "APP_ORIGIN", main.app_origin("https://x.example/konnect"))
    return TestClient(probe, raise_server_exceptions=False)


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "same-site", "Origin": "https://x.example"},  # Sec-Fetch-Site가 있으면 Origin은 보지 않는다
        {"Sec-Fetch-Site": "cross-site"},
        {"Origin": "https://other.example"},
        {"Origin": "http://x.example"},
    ],
)
def test_cross_site_post_is_403(api, headers):
    r = api.post("/write", headers=headers)
    assert r.status_code == 403
    assert r.json() == {"detail": {"code": "cross_site"}}
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "same-origin"},
        {"Origin": "https://x.example"},  # APP_URL의 경로(/konnect)는 출처에 들지 않는다
        {},  # 두 헤더가 다 없으면 브라우저가 아닌 요청이다
    ],
)
def test_same_origin_post_passes(api, headers):
    r = api.post("/write", headers=headers)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"


def test_get_is_not_checked(api):
    r = api.get("/read", headers={"Sec-Fetch-Site": "cross-site", "Origin": "https://other.example"})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"


def test_error_responses_are_no_store(api):
    r = api.post("/number/abc")
    assert r.status_code == 422
    assert r.headers["cache-control"] == "no-store"
    # 예상 밖 예외(server_error)와 DB 오류(db_error)는 처리기가 도는 층이 달라 둘 다 본다.
    for path in ("/boom", "/db-boom"):
        r = api.post(path)
        assert r.status_code == 500 and r.text == "Internal Server Error"
        assert r.headers["cache-control"] == "no-store"


def test_app_origin():
    assert main.app_origin("https://X.example ") == "https://x.example"
    assert main.app_origin("http://127.0.0.1:5173") == "http://127.0.0.1:5173"
    assert main.app_origin("http://x.example:443") == "http://x.example:443"  # http의 기본 포트는 80이다


# 기본 포트·빈 포트·사용자 이름이 든 값은 브라우저의 Origin과 모양이 달라 옛 브라우저의 POST가 모두 403이 된다. 켤 때 막는다.
@pytest.mark.parametrize(
    "bad",
    [
        None,
        "",
        "127.0.0.1:5173",
        "ftp://x.example",
        "https://x.example:443/konnect",
        "https://x.example:/konnect",
        "https://x.example:08080",
        "https://u@x.example",
        "https://x.example:abc",
    ],
)
def test_app_origin_needs_http_url(bad):
    with pytest.raises(RuntimeError, match="APP_URL"):
        main.app_origin(bad)


def test_app_does_not_start_without_app_url():
    env = {k: v for k, v in os.environ.items() if k != "APP_URL"}
    r = subprocess.run([sys.executable, "-c", "import konnect.api.main"], cwd=BACKEND, env=env, capture_output=True)
    assert r.returncode != 0
    assert b"APP_URL" in r.stderr
