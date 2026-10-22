# 시험 도구(server.md S1): 시험마다 되돌리는 DB 연결, 그 연결을 쓰는 TestClient, 가짜 시계.
# 앱이 확정해도 시험의 바깥 거래 안에서 SAVEPOINT로만 확정되므로 시험이 끝나면 아무것도 남지 않는다.
import os
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url
from sqlalchemy.orm import Session

from konnect.core import clock, db

# 앱은 APP_URL이 없으면 켜지지 않는다(S1). 시험 파일이 앱을 불러오기 전에 넣으므로 이 파일은 앱을 위에서 불러오지 않는다.
os.environ.setdefault("APP_URL", "http://127.0.0.1:5173")


@pytest.fixture(scope="session", autouse=True)
def stop_unless_local_db():
    # Supabase 같은 바깥 DB에서 시험이 돌지 않게 한다. 문구에 주소를 넣지 않는다.
    # 모든 시험 앞에서 부른다. engine을 거치지 않고 DB에 붙는 시험도 있고, conftest를 읽는 순서와도 상관없게 한다.
    # 주소 뒤 ?host=·hostaddr=·service=와 PG 환경변수도 호스트를 바꾸므로 그런 모양은 받지 않는다.
    for name in ("PGHOST", "PGHOSTADDR", "PGSERVICE"):
        if os.environ.get(name):
            pytest.exit(f"{name} 환경변수가 있어 시험을 멈춘다(개발용 DB에서만 시험한다).", returncode=2)
    for name, value in os.environ.items():
        if not name.endswith("DATABASE_URL"):
            continue
        try:
            url = make_url(value)
        except Exception:
            url = None
        if url is None or url.host != "127.0.0.1" or url.query:
            pytest.exit(f"{name}이 127.0.0.1 개발용 DB가 아니라 시험을 멈춘다(개발용 DB에서만 시험한다).", returncode=2)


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
    from konnect.api.main import app

    return TestClient(app)


@pytest.fixture
def fake_clock(monkeypatch):
    """clock.now()를 바꿔 끼운다. 시간은 `fake_clock.now += timedelta(minutes=10)`처럼 넘긴다."""
    fake = SimpleNamespace(now=datetime(2026, 10, 26, 9, 0, tzinfo=clock.KST))
    monkeypatch.setattr(clock, "now", lambda: fake.now)
    return fake


# 로컬에서 `uv run --env-file ../.env pytest`로 돌려도 .env의 LLM 키로 llm-x를 부르지 않게 지운다.
# test_vlm.py는 진짜 게이트웨이를 보는 시험이라 뺀다(키가 없으면 그 파일이 스스로 건너뛴다).
@pytest.fixture(autouse=True)
def no_llm_keys(request, monkeypatch):
    if request.path.name != "test_vlm.py":
        for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_THINKING"):
            monkeypatch.delenv(name, raising=False)


# 메일 서버(SMTP·IMAP)에 붙지 않게 지운다(account 10절). 앱 전체 의존성(S8 ②)이 개발 DB에 확정된 사본 지우기 표시를 보면
# 어느 API 시험에서든 IMAP을 열고 알림 메일을 보낼 수 있다. 메일 시험은 자기 가짜 값을 다시 넣는다.
@pytest.fixture(autouse=True)
def no_mail_servers(monkeypatch):
    for name in ("SMTP_HOST", "IMAP_HOST"):
        monkeypatch.delenv(name, raising=False)


# 휴대폰 알림 서버에 보내지 않게 VAPID 키를 지운다(notify 10절). 키가 없으면 보내기는 기록만 하고 끝난다.
# 보내기 시험은 webpush를 가짜로 바꾸고 가짜 키를 다시 넣는다.
@pytest.fixture(autouse=True)
def no_push_keys(monkeypatch):
    for name in ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"):
        monkeypatch.delenv(name, raising=False)


# 가짜 시계로 7일 지우기가 돌 때 실제 동문 정보 파일 폴더를 지우지 않게 지운다(account 5-2절).
# 내려받기 시험은 임시 폴더를 다시 넣는다.
@pytest.fixture(autouse=True)
def no_alumni_file_dir(monkeypatch):
    monkeypatch.delenv("ALUMNI_FILE_DIR", raising=False)
