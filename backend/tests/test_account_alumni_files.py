"""동문 정보 파일 내려받기와 7일 지난 파일 지우기(server.md S35 ①, account 명세 5-2·6-12절).
개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import os
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select

from konnect.account import alumni
from konnect.core.tables.account import alumni_files
from konnect.notify import push

GONE = "이미 내려받았거나 기한이 지난 링크예요"
SEVEN_Z = b"7z\xbc\xaf\x27\x1c fake"  # 7z 파일의 앞 바이트를 흉내 낸 가짜 내용
A, OLD, NEW = (c * 32 + ".7z" for c in "abc")  # alumni-export가 만드는 이름 모양(secrets.token_hex(16))
TOKENS = ("tok", "old", "new")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    files = tmp_path / "files"
    files.mkdir()
    monkeypatch.setenv("ALUMNI_FILE_DIR", str(files))
    return files


def add_file(conn, folder, token, name, created_at):
    put(folder / name, created_at)
    add_row(conn, token, name, created_at)


def put(path, made_at):
    path.write_bytes(SEVEN_Z)
    os.utime(path, (made_at.timestamp(), made_at.timestamp()))  # 가짜 시계에 맞춘 만든 시각


def add_row(conn, token, name, created_at):
    conn.execute(alumni_files.insert().values(
        token_hash=alumni.token_hash(token), path=name, department="경영정보학부", created_at=created_at,
    ))


def left(conn):
    """이 시험이 넣은 줄 수. 같이 쓰는 개발 DB에 확정된 다른 줄은 세지 않는다."""
    mine = alumni_files.c.token_hash.in_([alumni.token_hash(t) for t in TOKENS])
    return conn.scalar(select(func.count()).select_from(alumni_files).where(mine))


def download(client, token, site=None):
    return client.post(f"/api/alumni-files/{token}", headers={"Sec-Fetch-Site": site} if site else {})


def blocked_unlink(monkeypatch):
    # 지우지 못하는 파일(Windows에서 열려 있음)
    def busy(self, missing_ok=False):
        raise PermissionError

    monkeypatch.setattr(Path, "unlink", busy)


def test_page_does_not_use_link(conn, client, folder, fake_clock):
    # 메일 보안 검사·미리보기는 GET만 보낸다. GET은 버튼만 주고 링크를 쓰지 않는다
    add_file(conn, folder, "tok", A, fake_clock.now)
    r = client.get("/api/alumni-files/tok")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "버튼을 누르면 파일을 한 번 내려받아요. 받은 뒤에는 이 링크를 다시 쓸 수 없어요." in r.text  # 6-12절 문구
    assert '<form method="post"' in r.text and "onsubmit" in r.text  # 두 번 눌러 두 번째 404가 첫 다운로드를 덮지 않게
    assert left(conn) == 1 and (folder / A).exists()
    assert download(client, "tok").status_code == 200


def test_page_of_gone_link_is_404_text(conn, client, folder, fake_clock):
    add_file(conn, folder, "old", OLD, fake_clock.now - timedelta(days=7))
    for token in ("nope", "old"):
        r = client.get(f"/api/alumni-files/{token}")
        assert (r.status_code, r.text) == (404, GONE)
        assert r.headers["content-type"].startswith("text/plain")


def test_download_once_then_gone(conn, client, folder, fake_clock):
    add_file(conn, folder, "tok", A, fake_clock.now)
    r = download(client, "tok", "same-origin")  # 버튼의 폼 POST는 같은 출처다
    assert r.status_code == 200
    assert r.content == SEVEN_Z
    assert r.headers["content-type"] == "application/x-7z-compressed"
    assert r.headers["content-disposition"].startswith("attachment")
    assert left(conn) == 0 and list(folder.iterdir()) == []
    again = download(client, "tok")
    assert (again.status_code, again.text) == (404, GONE)


@pytest.mark.parametrize("site", ["cross-site", "same-site", "none"])
def test_other_site_post_does_not_use_link(conn, client, folder, fake_clock, site):
    add_file(conn, folder, "tok", A, fake_clock.now)
    assert download(client, "tok", site).status_code == 403
    assert left(conn) == 1 and (folder / A).exists()


def test_unknown_token_is_404_text(conn, client, folder):
    r = download(client, "nope")
    assert (r.status_code, r.text) == (404, GONE)
    assert r.headers["content-type"].startswith("text/plain")  # 학과가 브라우저로 연다


def test_expires_after_7_days(conn, client, folder, fake_clock):
    add_file(conn, folder, "tok", A, fake_clock.now)
    fake_clock.now += timedelta(days=7)
    r = download(client, "tok")
    assert (r.status_code, r.text) == (404, GONE)
    assert left(conn) == 0 and list(folder.iterdir()) == []  # 404에도 지운 것은 확정된다


def test_just_before_7_days_downloads(conn, client, folder, fake_clock):
    add_file(conn, folder, "tok", A, fake_clock.now)
    fake_clock.now += timedelta(days=7) - timedelta(minutes=1)
    assert download(client, "tok").status_code == 200


def test_any_request_drops_other_expired_files(conn, client, folder, fake_clock):
    add_file(conn, folder, "old", OLD, fake_clock.now - timedelta(days=8))
    add_file(conn, folder, "new", NEW, fake_clock.now)
    assert download(client, "nope").status_code == 404
    assert [p.name for p in folder.iterdir()] == [NEW]
    assert left(conn) == 1


def test_drop_expired_removes_files_without_row(conn, folder, fake_clock):
    # 운영 명령이 파일을 만든 뒤 확정 전에 죽으면 줄 없는 파일이 남는다. 이름 모양이 아닌 파일은 건드리지 않는다
    put(folder / OLD, fake_clock.now - timedelta(days=7))
    put(folder / NEW, fake_clock.now - timedelta(days=6))
    put(folder / "other.7z", fake_clock.now - timedelta(days=30))
    alumni.drop_expired(conn)
    assert sorted(p.name for p in folder.iterdir()) == [NEW, "other.7z"]


def test_drop_expired_keeps_file_of_live_row(conn, client, folder, fake_clock):
    # 줄이 있는 파일은 수정 시각(옛 파일을 복사해 넣음, 7z를 만든 뒤 잡은 created_at)이 아니라 줄의 created_at으로 본다
    add_file(conn, folder, "tok", A, fake_clock.now)
    put(folder / A, fake_clock.now - timedelta(days=8))
    alumni.drop_expired(conn)
    assert download(client, "tok").status_code == 200


def test_drop_expired_without_folder_setting_does_nothing(conn, fake_clock):
    # Vercel·개발 PC에는 파일이 없다. 같이 쓰는 개발 DB에 7일 지난 줄이 확정돼 있어도 반복 작업 시험이 멈추지 않는다
    add_row(conn, "old", OLD, fake_clock.now - timedelta(days=8))
    alumni.drop_expired(conn)
    assert left(conn) == 1


def test_tick_drops_expired_files(conn, folder, fake_clock):
    # 교수님 서버의 1분 반복 작업이 자기 거래로 줄과 파일을 지운다(account 5-2절)
    add_file(conn, folder, "old", OLD, fake_clock.now - timedelta(days=7))
    push.tick({"day": fake_clock.now.date(), "tries": 0, "due": True, "purge": True})  # 알림·하루 지우기는 이미 했다
    assert left(conn) == 0 and list(folder.iterdir()) == []


def test_expired_file_left_undeleted_is_not_given(conn, client, folder, fake_clock, monkeypatch):
    # 지우지 못한 파일은 줄을 남겨 다음에 다시 지운다. 그 줄도 7일이 지났으니 내주지 않는다
    add_file(conn, folder, "old", OLD, fake_clock.now - timedelta(days=8))
    blocked_unlink(monkeypatch)
    r = download(client, "old")
    assert (r.status_code, r.text) == (404, GONE)
    assert left(conn) == 1


def test_failed_delete_after_read_keeps_link(conn, client, folder, fake_clock, monkeypatch):
    # 읽은 뒤 지우지 못하면 500으로 되돌린다. 학과는 같은 링크로 다시 받는다
    add_file(conn, folder, "tok", A, fake_clock.now)
    blocked_unlink(monkeypatch)
    with pytest.raises(PermissionError):
        download(client, "tok")
    assert left(conn) == 1 and (folder / A).exists()


def test_missing_file_keeps_link(conn, client, folder, fake_clock):
    # 운영 파일과 서비스의 ALUMNI_FILE_DIR이 다르면 생긴다. 500으로 되돌려 설정을 고친 뒤 같은 링크로 받는다
    add_file(conn, folder, "tok", A, fake_clock.now)
    (folder / A).unlink()
    with pytest.raises(FileNotFoundError):
        download(client, "tok")
    assert left(conn) == 1


def test_expired_row_without_file_is_logged_as_error(conn, folder, fake_clock, caplog):
    add_row(conn, "old", OLD, fake_clock.now - timedelta(days=7))
    alumni.drop_expired(conn)
    assert left(conn) == 0
    assert [r.levelname for r in caplog.records if "폴더에 없다" in r.message] == ["ERROR"]


@pytest.mark.parametrize("name", ["../secret.env", "../x.7z", "{tmp}/x.7z", "a.txt", "CON.7z", "a.7z"])
def test_name_outside_folder_is_not_read(conn, client, folder, tmp_path, fake_clock, name):
    # 줄을 잘못 넣어도 로그인 없는 경로가 서비스 .env 같은 폴더 밖 파일이나 장치 이름(CON)을 열거나 지우지 않는다
    outside = tmp_path / "secret.env"
    outside.write_text("AUTH_SECRET=leak")
    (tmp_path / "x.7z").write_bytes(SEVEN_Z)
    (folder / "a.txt").write_text("not 7z")
    add_row(conn, "tok", name.format(tmp=tmp_path), fake_clock.now)
    add_row(conn, "old", name.format(tmp=tmp_path), fake_clock.now - timedelta(days=8))
    with pytest.raises(ValueError):
        download(client, "tok")
    alumni.drop_expired(conn)  # 7일 지난 줄도 폴더 밖 파일을 지우지 않는다. 줄만 지워 1분마다 기록이 쌓이지 않게 한다
    assert outside.read_text() == "AUTH_SECRET=leak" and (tmp_path / "x.7z").exists() and (folder / "a.txt").exists()
    assert left(conn) == 1


@pytest.mark.parametrize("value", ["", "files", "{tmp}/없음"])
def test_file_dir_must_be_absolute_folder(conn, client, tmp_path, fake_clock, monkeypatch, value):
    # 비었거나 상대 경로면 서버를 켠 폴더(웹 폴더 안일 수 있다)를 보고, 없는 폴더면 지우기가 조용히 지나간다
    monkeypatch.setenv("ALUMNI_FILE_DIR", value.format(tmp=tmp_path))
    add_row(conn, "tok", A, fake_clock.now)
    with pytest.raises(RuntimeError, match="ALUMNI_FILE_DIR"):
        download(client, "tok")
