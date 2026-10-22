"""동문 정보 파일 내려받기와 7일 지난 파일 지우기(server.md S35 ①, account 명세 5-2·6-12절).
개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select

from konnect.account import alumni
from konnect.core.tables.account import alumni_files

GONE = "이미 내려받았거나 기한이 지난 링크예요"
SEVEN_Z = b"7z\xbc\xaf\x27\x1c fake"  # 7z 파일의 앞 바이트를 흉내 낸 가짜 내용


@pytest.fixture
def folder(tmp_path, monkeypatch):
    files = tmp_path / "files"
    files.mkdir()
    monkeypatch.setenv("ALUMNI_FILE_DIR", str(files))
    return files


def add_file(conn, folder, token, name, created_at):
    (folder / name).write_bytes(SEVEN_Z)
    add_row(conn, token, name, created_at)


def add_row(conn, token, name, created_at):
    conn.execute(alumni_files.insert().values(
        token_hash=alumni.token_hash(token), path=name, department="경영정보학부", created_at=created_at,
    ))


def left(conn):
    return conn.scalar(select(func.count()).select_from(alumni_files))


def download(client, token):
    return client.post(f"/api/alumni-files/{token}")


def blocked_unlink(monkeypatch):
    # 지우지 못하는 파일(Windows에서 열려 있음)
    def busy(self, missing_ok=False):
        raise PermissionError

    monkeypatch.setattr(Path, "unlink", busy)


def test_page_does_not_use_link(conn, client, folder, fake_clock):
    # 메일 보안 검사·미리보기는 GET만 보낸다. GET은 버튼만 주고 링크를 쓰지 않는다
    add_file(conn, folder, "tok", "a.7z", fake_clock.now)
    r = client.get("/api/alumni-files/tok")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert '<form method="post">' in r.text
    assert left(conn) == 1 and (folder / "a.7z").exists()
    assert download(client, "tok").status_code == 200


def test_page_of_gone_link_is_404_text(conn, client, folder, fake_clock):
    add_file(conn, folder, "old", "old.7z", fake_clock.now - timedelta(days=7))
    for token in ("nope", "old"):
        r = client.get(f"/api/alumni-files/{token}")
        assert (r.status_code, r.text) == (404, GONE)


def test_download_once_then_gone(conn, client, folder, fake_clock):
    add_file(conn, folder, "tok", "a.7z", fake_clock.now)
    r = download(client, "tok")
    assert r.status_code == 200
    assert r.content == SEVEN_Z
    assert r.headers["content-type"] == "application/x-7z-compressed"
    assert r.headers["content-disposition"].startswith("attachment")
    assert left(conn) == 0 and list(folder.iterdir()) == []
    again = download(client, "tok")
    assert (again.status_code, again.text) == (404, GONE)


def test_unknown_token_is_404_text(conn, client, folder):
    r = download(client, "nope")
    assert (r.status_code, r.text) == (404, GONE)
    assert r.headers["content-type"].startswith("text/plain")  # 학과가 브라우저로 연다


def test_expires_after_7_days(conn, client, folder, fake_clock):
    add_file(conn, folder, "tok", "a.7z", fake_clock.now)
    fake_clock.now += timedelta(days=7)
    r = download(client, "tok")
    assert (r.status_code, r.text) == (404, GONE)
    assert left(conn) == 0 and list(folder.iterdir()) == []  # 404에도 지운 것은 확정된다


def test_just_before_7_days_downloads(conn, client, folder, fake_clock):
    add_file(conn, folder, "tok", "a.7z", fake_clock.now)
    fake_clock.now += timedelta(days=7) - timedelta(minutes=1)
    assert download(client, "tok").status_code == 200


def test_any_request_drops_other_expired_files(conn, client, folder, fake_clock):
    add_file(conn, folder, "old", "old.7z", fake_clock.now - timedelta(days=8))
    add_file(conn, folder, "new", "new.7z", fake_clock.now)
    assert download(client, "nope").status_code == 404
    assert [p.name for p in folder.iterdir()] == ["new.7z"]
    assert left(conn) == 1


def test_expired_file_left_undeleted_is_not_given(conn, client, folder, fake_clock, monkeypatch):
    # 지우지 못한 파일은 줄을 남겨 다음에 다시 지운다. 그 줄도 7일이 지났으니 내주지 않는다
    add_file(conn, folder, "old", "old.7z", fake_clock.now - timedelta(days=8))
    blocked_unlink(monkeypatch)
    r = download(client, "old")
    assert (r.status_code, r.text) == (404, GONE)
    assert left(conn) == 1


def test_failed_delete_after_read_keeps_link(conn, client, folder, fake_clock, monkeypatch):
    # 읽은 뒤 지우지 못하면 500으로 되돌린다. 학과는 같은 링크로 다시 받는다
    add_file(conn, folder, "tok", "a.7z", fake_clock.now)
    blocked_unlink(monkeypatch)
    with pytest.raises(PermissionError):
        download(client, "tok")
    assert left(conn) == 1 and (folder / "a.7z").exists()


def test_missing_file_is_404(conn, client, folder, fake_clock):
    add_file(conn, folder, "tok", "a.7z", fake_clock.now)
    (folder / "a.7z").unlink()
    r = download(client, "tok")
    assert (r.status_code, r.text) == (404, GONE)
    assert left(conn) == 0


@pytest.mark.parametrize("name", ["../secret.env", "../x.7z", "{tmp}/x.7z", "a.txt"])
def test_name_outside_folder_is_not_read(conn, client, folder, tmp_path, fake_clock, name):
    # 줄을 잘못 넣어도 로그인 없는 경로가 서비스 .env 같은 폴더 밖 파일을 내주거나 지우지 않는다
    outside = tmp_path / "secret.env"
    outside.write_text("AUTH_SECRET=leak")
    (tmp_path / "x.7z").write_bytes(SEVEN_Z)
    (folder / "a.txt").write_text("not 7z")
    add_row(conn, "tok", name.format(tmp=tmp_path), fake_clock.now)
    add_row(conn, "old", name.format(tmp=tmp_path), fake_clock.now - timedelta(days=8))
    with pytest.raises(ValueError):
        download(client, "tok")
    alumni.drop_expired(conn)  # 7일 지난 줄도 폴더 밖 파일을 지우지 않는다
    assert outside.read_text() == "AUTH_SECRET=leak" and (tmp_path / "x.7z").exists() and (folder / "a.txt").exists()
    assert left(conn) == 2


@pytest.mark.parametrize("value", ["", "files", "{tmp}/없음"])
def test_file_dir_must_be_absolute_folder(conn, client, tmp_path, fake_clock, monkeypatch, value):
    # 비었거나 상대 경로면 서버를 켠 폴더(웹 폴더 안일 수 있다)를 보고, 없는 폴더면 지우기가 조용히 지나간다
    monkeypatch.setenv("ALUMNI_FILE_DIR", value.format(tmp=tmp_path))
    add_row(conn, "tok", "a.7z", fake_clock.now)
    with pytest.raises(RuntimeError, match="ALUMNI_FILE_DIR"):
        download(client, "tok")
