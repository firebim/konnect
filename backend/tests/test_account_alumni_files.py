"""동문 정보 파일 내려받기와 7일 지난 파일 지우기(server.md S35 ①), 만들기와 받기 전 파일 지우기(S35 ②). account 명세 5-2·6-12절.
개발 DB에 `alembic upgrade head`를 한 뒤 돈다."""

import csv
import io
import os
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import event, func, select
from test_account_delete import alerts, put_share  # noqa: F401  alerts는 시험 도구다
from test_api_me import ALUMNI, PREV
from test_api_signup import fake_keys  # noqa: F401  로그인 쿠키에 쓰는 가짜 키(.env 없이 CI에서도 돈다)
from test_tables_account import AT, add_user

from konnect.account import alumni, delete, mail, ops
from konnect.core.tables.account import alumni_files, alumni_provision_batches, alumni_provisions, consents, destruction_requests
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



# 만들기(S35 ②). 같이 쓰는 개발 DB에 확정된 다른 졸업생이 있을 수 있어 이 시험이 만든 사람만 본다
DEPT, OTHER_DEPT = "러시아·유라시아학과", "행정학과"
TO = "russia@kookmin.ac.kr"
E1, E2, E3 = (f"s35export0{n}@gmail.com" for n in (1, 2, 3))
HEADER = ["이름", "학과", "학번", "지금 상태", "업종", "직무", "연차", "이전 업종", "이전 직무", "구글 이메일"]


@pytest.fixture
def seven_zip(folder, tmp_path, monkeypatch):
    """가짜 7-Zip. 받은 인자와 표준 입력을 남기고 .7z 자리에 가짜 내용을 쓴다."""
    exe = tmp_path / "7z.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv("SEVEN_ZIP", str(exe))
    calls = []

    def fake(args, **kw):
        calls.append((args, kw["input"]))
        archive(args).write_bytes(SEVEN_Z)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(subprocess, "run", fake)
    return calls


def archive(args):
    return Path(next(a for a in args if a.endswith(".7z")))


def alum(conn, email, share=True, department=DEPT, **values):
    """[선택] 경력과 동문 정보 제공 동의가 있는 졸업생."""
    uid = add_user(conn, **ALUMNI | {"email": email, "department": department} | values)
    conn.execute(consents.insert(), [
        {"user_id": uid, "kind": "opt_career", "agreed": True, "at": AT},
        {"user_id": uid, "kind": "alumni_share", "agreed": share, "department": department, "at": AT},
    ])
    return uid


def table(data):
    """7-Zip이 받은 CSV. 엑셀이 한글을 읽게 BOM이 붙는다. 이 시험이 만든 사람의 줄만."""
    assert data.startswith("\ufeff".encode())
    header, *rows = csv.reader(io.StringIO(data.decode("utf-8-sig")))
    assert header == HEADER
    return [r for r in rows if r[-1].startswith("s35export")]


def given(conn, *uids):
    p = alumni_provisions.c
    return conn.execute(select(p.user_id, p.department, p.sent_to, p.name, p.student_no, p.provided_at)
                        .where(p.user_id.in_(uids)).order_by(p.user_id)).all()


def live(conn, token):
    return conn.scalar(select(func.count()).select_from(alumni_files).where(alumni_files.c.token_hash == alumni.token_hash(token)))


def test_export(conn, client, folder, seven_zip, fake_clock):
    a = alum(conn, E1)
    b = alum(conn, E2, name="=HYPERLINK(\"x\")", adm_year=2009, career={
        "status": "창업 또는 프리랜서", "industry": "기타", "industry_etc": "+농업", "jobs": ["기타", "개발"], "job_etc": "@운영",
        "years": None, "prev": None,
    })
    alum(conn, E3, share=False)  # 동의하지 않았다
    alum(conn, "s35export04@gmail.com", department=OTHER_DEPT)  # 다른 학과
    alum(conn, "s35export05@gmail.com", onboarded_at=None, name=None, adm_year=None)  # 온보딩 전
    # 처리 전 파기 요청 줄이 있으면 내보내지 않는다(10/21 사용자 정함). 다른 학과의 줄은 막지 않는다
    pending = alum(conn, "s35export06@gmail.com")
    conn.execute(destruction_requests.insert(), [
        {"user_id": u, "department": d, "name": "김선배", "student_no": "15", "added_at": AT} for u, d in ((pending, DEPT), (a, OTHER_DEPT))
    ])
    out = alumni.export(conn, DEPT, " Russia@Kookmin.ac.kr ")
    [(args, data)] = seven_zip
    # 표준 입력으로 넘겨 암호 없는 파일이 디스크에 생기지 않는다. AES 256비트에 파일 이름까지 가린다(5-2절)
    assert args[0] == os.environ["SEVEN_ZIP"] and args[1] == "a"
    assert {"-t7z", "-mhe=on", f"-p{out['password']}"} <= set(args) and any(x.startswith("-si") for x in args)
    assert archive(args).parent == folder and alumni.NAME.fullmatch(archive(args).name)
    assert [p.name for p in folder.iterdir()] == [out["name"]] == [archive(args).name]
    assert len(out["password"]) == 12 and out["password"].isalnum()
    assert table(data) == [
        ["김선배", DEPT, "15", "재직 중", "IT·플랫폼", "기획·데이터", "4~7년 차", PREV["industry"], "마케팅", E1],
        # 엑셀이 수식으로 읽지 않게 '를 붙인다(S13에서 넘김). '기타'는 적은 글이다
        ["'=HYPERLINK(\"x\")", DEPT, "09", "창업 또는 프리랜서", "'+농업", "'@운영·개발", "", "", "", E2],
    ]
    # 사람별 제공 기록과 묶음 기록을 받는 주소(소문자)와 함께 남긴다
    now = fake_clock.now
    assert given(conn, a, b, pending) == [(a, DEPT, TO, "김선배", "15", now), (b, DEPT, TO, "=HYPERLINK(\"x\")", "09", now)]
    batch = conn.execute(select(alumni_provision_batches).join(alumni_provisions).where(alumni_provisions.c.user_id == a)).one()
    assert (batch.department, batch.sent_to, batch.provided_at, batch.fields) == (DEPT, TO, now, HEADER)
    assert batch.count == out["count"] >= 2  # 개발 DB의 다른 사람도 센다
    # 한 번 쓰는 링크
    assert download(client, out["token"]).content == SEVEN_Z
    assert list(folder.iterdir()) == []


def test_cell_blocks_formula_starts():
    # OWASP CSV Injection 목록: 줄바꿈과, 일부 지역 설정에서 수식이 되는 전각 ＝＋－＠도 막는다
    starts = ("=1", "+1", "-1", "@1", "\t1", "\r1", "\n1", "＝1", "＋1", "－1", "＠1")
    assert [alumni._cell(x) for x in starts] == ["'" + x for x in starts]
    assert [alumni._cell(x) for x in ("김=1", "", None, 15)] == ["김=1", "", "", "15"]


@pytest.mark.parametrize(("department", "to", "error"), [
    (DEPT, "russia@gmail.com", "bad_to"),
    (DEPT, "russia@kookmin.ac.kr.example.com", "bad_to"),
    (DEPT, "russia+x@kookmin.ac.kr", "bad_to"),  # 제공 기록의 CHECK가 받지 않는 글자
    ("없는학과", TO, "bad_department"),
])
def test_export_refused(conn, folder, seven_zip, fake_clock, department, to, error):
    a = alum(conn, E1)
    with pytest.raises(alumni.ExportRefused, match=error):
        alumni.export(conn, department, to)
    assert (seven_zip, list(folder.iterdir()), given(conn, a)) == ([], [], [])


def test_export_without_anyone_makes_nothing(conn, folder, seven_zip, fake_clock):
    # 동의한 사람이 없으면 파일도 기록도 만들지 않는다
    a = alum(conn, E1, share=False)
    assert alumni.export(conn, DEPT, TO) is None
    assert (seven_zip, list(folder.iterdir()), given(conn, a)) == ([], [], [])


def test_failed_7zip_leaves_no_file(conn, folder, seven_zip, fake_clock, monkeypatch):
    alum(conn, E1)

    def broken(args, **kw):
        archive(args).write_bytes(b"half")
        raise subprocess.CalledProcessError(2, args)

    monkeypatch.setattr(subprocess, "run", broken)
    with pytest.raises(RuntimeError, match="7-Zip") as e:
        alumni.export(conn, DEPT, TO)
    assert list(folder.iterdir()) == []
    assert "-p" not in str(e.value) and e.value.__cause__ is None  # 암호가 든 명령 줄을 오류 글에 남기지 않는다


def test_export_locks_before_reading_consent(conn, folder, seven_zip, fake_clock):
    # 잠근 뒤 새 문장으로 동의를 읽는다. 잠금을 기다린 사이 확정된 거두기를 보게 한다(S33 리뷰)
    alum(conn, E1)
    sqls = []
    event.listen(conn, "before_cursor_execute", lambda _c, _cur, sql, *_: sqls.append(sql))
    alumni.export(conn, DEPT, TO)
    first = next(sql for sql in sqls if "FROM users" in sql or "FROM consents" in sql)
    assert "FROM users" in first and "FOR SHARE" in first


# 받기 전 파일 지우기(10/22 사용자 정함, S35 보안 재리뷰). 그 학과로 파기 요청이 생기거나 학과를 고치면 같은 거래에서 지운다
DROPPED = "(받기 전 동문 파일을 지웠다. 다시 내보낸다)"


def two_files(conn):
    """이 학과와 다른 학과에 내보낸 받기 전 파일. 첫 사람의 번호와 두 결과."""
    uid = alum(conn, E1)
    alum(conn, E2, department=OTHER_DEPT)
    return uid, alumni.export(conn, DEPT, TO), alumni.export(conn, OTHER_DEPT, "public@kookmin.ac.kr")


def test_withdrawing_share_drops_pending_file(conn, client, folder, seven_zip, fake_clock, alerts):
    uid, mine, other = two_files(conn)
    assert put_share(client, conn, uid, False).status_code == 200
    assert (live(conn, mine["token"]), live(conn, other["token"])) == (0, 1)
    assert [p.name for p in folder.iterdir()] == [other["name"]]
    [(_, body)] = alerts
    assert body.endswith(DROPPED)  # 운영팀이 다시 내보낸다


def test_withdrawal_drops_pending_file(conn, folder, seven_zip, fake_clock):
    uid, mine, other = two_files(conn)
    rows, _ = delete.delete_user(conn, uid, reason="탈퇴", delete_reviews=False)
    assert [(r["department"], r["file_dropped"]) for r in rows] == [(DEPT, True)]
    assert (live(conn, mine["token"]), live(conn, other["token"])) == (0, 1)
    assert [p.name for p in folder.iterdir()] == [other["name"]]


def test_fix_department_drops_pending_file(conn, folder, seven_zip, fake_clock, monkeypatch):
    monkeypatch.setattr(mail, "send_department", lambda to, subject, body: None)
    _, mine, other = two_files(conn)
    ops.fix_department(conn, E1, {"department": "경제학과"})
    assert (live(conn, mine["token"]), live(conn, other["token"])) == (0, 1)
    assert [p.name for p in folder.iterdir()] == [other["name"]]


def test_drop_pending_without_folder_setting_drops_link(conn, folder, seven_zip, fake_clock, monkeypatch):
    # 운영 파일에 ALUMNI_FILE_DIR이 없어도 링크는 지운다. 남은 파일은 drop_expired가 수정 시각으로 7일에 지운다
    uid, mine, _ = two_files(conn)
    monkeypatch.delenv("ALUMNI_FILE_DIR")
    delete.delete_user(conn, uid, reason="탈퇴", delete_reviews=False)
    assert live(conn, mine["token"]) == 0 and (folder / mine["name"]).exists()
