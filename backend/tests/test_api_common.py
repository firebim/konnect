# API 공통(server.md S1, base 6-1절) 시험: 다른 출처에서 온 요청 막기, 모든 응답의 Cache-Control: no-store, APP_URL 없으면 켜지지 않기(S36: PHOTO_DIR가 틀려도).
# S37: 422는 input을 뺀 앞의 10개, 오류 응답은 ASCII JSON, 64KB를 넘는 본문은 413 too_large.
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import Body, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError
from test_tables_account import AT, add_user

from konnect.account.session import current_user
from konnect.api import main
from konnect.api.main import app
from konnect.core.tables.account import consents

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


@probe.post("/numbers")
def numbers(body: list[int]):
    return {}


@probe.post("/json")
def json_body(body: dict = Body()):
    return {}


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


def test_app_does_not_start_with_bad_photo_dir(tmp_path):
    # 사진 폴더가 틀리면 사진이 없는 사람의 탈퇴·해지까지 모두 멈추므로 켤 때 본다(S36 리뷰)
    env = {**os.environ, "PHOTO_DIR": str(tmp_path / "없음")}
    r = subprocess.run([sys.executable, "-c", "import konnect.api.main"], cwd=BACKEND, env=env, capture_output=True)
    assert r.returncode != 0
    assert b"PHOTO_DIR" in r.stderr


def test_app_does_not_start_with_bad_alumni_file_dir(tmp_path):
    # 동문 정보 파일 폴더가 틀리면 내려받기가 모두 500이 되므로 켤 때 본다(S35 리뷰)
    env = {**os.environ, "ALUMNI_FILE_DIR": str(tmp_path / "없음")}
    r = subprocess.run([sys.executable, "-c", "import konnect.api.main"], cwd=BACKEND, env=env, capture_output=True)
    assert r.returncode != 0
    assert b"ALUMNI_FILE_DIR" in r.stderr


def test_jobs_server_does_not_start_without_alumni_file_dir():
    # 반복 작업이 도는 곳(교수님 서버)에서 이 값이 비면 7일 지우기가 돌지 않는다(S35 재리뷰)
    env = {k: v for k, v in os.environ.items() if k != "ALUMNI_FILE_DIR"} | {"NOTIFY_JOBS": "true"}
    r = subprocess.run([sys.executable, "-c", "import konnect.api.main"], cwd=BACKEND, env=env, capture_output=True)
    assert r.returncode != 0
    assert b"ALUMNI_FILE_DIR" in r.stderr


# --- S37: 오류 응답 줄이기와 본문 크기 상한(base 6-1절) ---

LIMIT = 64 * 1024
BIG = "x" * 60000  # 상한 안에서 가장 큰 칸 하나


@pytest.fixture
def login(monkeypatch):
    """login(사람 번호) 뒤의 요청은 그 사람이 보낸 것이다(test_api_me.py와 같다)."""
    return lambda uid: monkeypatch.setitem(app.dependency_overrides, current_user, lambda: uid)


def test_422_drops_input_and_keeps_first_ten(api):
    r = api.post("/numbers", json=["x"] * 11)
    assert r.status_code == 422
    msg = "Input should be a valid integer, unable to parse string as an integer"
    assert r.json()["detail"] == [{"type": "int_parsing", "loc": ["body", i], "msg": msg} for i in range(10)]


# FastAPI 기본 422는 빠진 칸마다 보낸 본문 전체를 input으로 되돌려 줘 응답이 본문의 몇 배였다(로그인 없는 verify도).
# 모르는 키는 422 loc·403 field에 그대로 실려, 키가 길면 같은 일이 생겼다(S37 리뷰).
@pytest.mark.parametrize(
    ("role", "method", "path", "body", "status"),
    [
        (None, "POST", "/api/auth/verify", {"big": BIG}, 422),
        (None, "POST", "/api/auth/verify", {BIG: 1}, 422),
        ("student", "POST", "/api/me/onboarding", {"big": BIG}, 422),
        ("alumni", "PATCH", "/api/me", {"career": {"industry_etc": BIG}}, 422),  # 경력 칸이 빠졌다
        ("student", "PATCH", "/api/me", {BIG: 1}, 403),
    ],
)
def test_error_is_small_for_big_body(conn, client, login, fake_clock, role, method, path, body, status):
    if role:
        uid = add_user(conn, email="s37commontest01@gmail.com", role=role)
        login(uid)
        if method == "PATCH" or path == "/api/me/onboarding":
            body = {"me_id": uid} | body  # PATCH /api/me와 온보딩은 me_id를 먼저 본다(6-7절, 6-6절)
    r = client.request(method, path, json=body)
    assert r.status_code == status
    assert len(r.content) < 2000


# 짝 없는 서로게이트 글자가 오류 응답에 실리면 UTF-8로 바꾸다 500이 됐다(S14 리뷰). 본문은 JSON 글 그대로 보낸다.
@pytest.mark.parametrize(
    ("sent", "status", "detail"),
    [
        (rb'{"me_id": %d, "\ud800": 1}', 403, {"code": "not_allowed", "field": "\ud800"}),
        (rb'{"me_id": %d, "name": "\ud800"}', 422, [{
            "type": "string_unicode", "loc": ["body", "name"],
            "msg": "Input should be a valid string, unable to parse raw data as a unicode string",
        }]),
    ],
)
def test_lone_surrogate_is_not_500(conn, client, login, fake_clock, sent, status, detail):
    uid = add_user(conn, email="s37commontest01@gmail.com")
    login(uid)
    r = client.patch("/api/me", content=sent % uid, headers={"content-type": "application/json"})
    assert (r.status_code, r.json()["detail"]) == (status, detail)


def sized(n):
    """꼭 n바이트인 JSON 본문."""
    return b'{"a":"' + b"x" * (n - 8) + b'"}'


def chunked(data):
    """httpx는 제너레이터 본문을 Content-Length 없이(chunked) 보낸다."""
    yield data


@pytest.mark.parametrize("send", [bytes, chunked])
def test_body_over_64kb_is_413(api, send):
    for size, status in ((LIMIT, 200), (LIMIT + 1, 413)):
        r = api.post("/json", content=send(sized(size)), headers={"content-type": "application/json"})
        assert ("content-length" in r.request.headers) == (send is bytes)
        assert r.status_code == status
    assert r.json() == {"detail": {"code": "too_large"}}
    assert r.headers["cache-control"] == "no-store"


def test_body_over_64kb_is_413_before_route(api):
    r = api.post("/boom", content=b"x" * (LIMIT + 1))  # 경로가 돌면 500이다
    assert (r.status_code, r.json()) == (413, {"detail": {"code": "too_large"}})


def test_full_patch_passes(conn, client, login, fake_clock):
    uid = add_user(conn, email="s37commontest01@gmail.com")
    conn.execute(consents.insert().values(user_id=uid, kind="opt_info", agreed=True, at=AT))
    login(uid)
    full = {
        "name": "홍길동", "department": "경영정보학부", "is_intl": False, "academic_status": "졸업예정",
        "grad_plan": {"year": 2027, "term": 2}, "semesters_done": 6, "adm_year": 2023, "gpa": 3.52, "credits": 18,
        "langs": {"TOEIC": "850", "OPIc": "IM2"}, "topik": None, "income": 3, "scholarships": ["국가장학금"],
        "interests": ["job", "club"], "purposes": ["진로 탐색", "프로젝트 경험"], "notify_deadline": True,
    }
    r = client.patch("/api/me", json={"me_id": uid} | full)
    assert r.status_code == 200, r.text
