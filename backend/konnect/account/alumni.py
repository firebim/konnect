"""동문 정보 파일(account 명세 5-2·6-12절, server.md S35). export가 만들고(운영 명령 alumni-export, S35 ③), 학과가 한 번 쓰는 링크로 받는다.
교수님 서버에서만 쓴다. Vercel에는 alumni_files 줄이 없어 내려받기가 늘 404다."""

import csv
import hashlib
import io
import logging
import os
import re
import secrets
import subprocess
from datetime import timedelta
from pathlib import Path

from sqlalchemy import exists, select

from konnect.account import profile
from konnect.core import clock
from konnect.core.tables.account import (
    alumni_files,
    alumni_provision_batches,
    alumni_provisions,
    destruction_requests,
    users,
)

log = logging.getLogger(__name__)
f = alumni_files.c
KEEP = timedelta(days=7)  # 내려받지 않아도 만든 지 7일이 지나면 지운다(4-10절 DIFF-205)
# alumni-export가 만드는 이름 모양(secrets.token_hex(16)). 폴더 밖(../, 절대 경로, \\공유)과 장치 이름(CON.7z)을 가리키지 못한다
NAME = re.compile(r"[0-9a-f]{32}\.7z")
TO = re.compile(r"[a-z0-9._-]+@kookmin\.ac\.kr")  # 제공 기록의 sent_to CHECK와 같다
# 4-10절 항목. 묶음 기록의 '준 항목'에도 그대로 적는다
HEADER = ["이름", "학과", "학번", "지금 상태", "업종", "직무", "연차", "이전 업종", "이전 직무", "구글 이메일"]
# 암호는 전화로도 알린다(5-2절). 헷갈리는 0·O·1·l·I는 뺐다
LETTERS = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class ExportRefused(Exception):
    """내보내지 않는다. 글은 영문 코드(bad_to, bad_department)뿐이다."""


def file_dir():
    """파일 폴더. ALUMNI_FILE_DIR은 웹 폴더 밖이다(5-2절). photo_dir처럼 비었거나 상대 경로거나 없는 폴더면 멈춘다."""
    folder = Path(os.environ.get("ALUMNI_FILE_DIR", ""))
    if not folder.is_absolute() or not folder.is_dir():
        raise RuntimeError("ALUMNI_FILE_DIR이 비었거나, 절대 경로가 아니거나, 없는 폴더다. .env.example의 ALUMNI_FILE_DIR 줄을 본다.")
    return folder


def _file(name):
    """줄의 path(폴더 안 파일 이름)를 폴더에 붙인다. 이름 모양이 아니면 읽지도 지우지도 않는다.
    줄을 잘못 넣어도 로그인 없는 경로가 서비스 .env 같은 폴더 밖 파일을 내주지 않게 한다(S35 보안 리뷰)."""
    if not NAME.fullmatch(name):
        raise ValueError("alumni_files.path가 폴더 안 .7z 파일 이름이 아니다")
    return file_dir() / name


def token_hash(token):
    """링크 토큰은 해시만 둔다(7절). 무작위 토큰이라 세션(session.py)처럼 소금 없는 SHA-256이다."""
    return hashlib.sha256(token.encode()).hexdigest()


def seven_zip():
    """7-Zip 실행 파일. 상대 이름이면 Windows가 지금 폴더를 먼저 찾으므로 절대 경로만 받는다."""
    exe = Path(os.environ.get("SEVEN_ZIP", ""))
    if not exe.is_absolute() or not exe.is_file():
        raise RuntimeError("SEVEN_ZIP이 비었거나, 절대 경로가 아니거나, 없는 파일이다. .env.example의 SEVEN_ZIP 줄을 본다.")
    return str(exe)


def export(conn, department, to):
    """alumni-export(5-2절). 한 거래에서 그 학과로 동의한 졸업생의 4-10절 항목을 AES 256비트 .7z로 만들고, 사람별 제공 기록·
    묶음 기록·한 번 쓰는 링크 줄을 남긴다. {token, password, count, name}을 돌려주고, 보낼 사람이 없으면 아무것도 만들지 않고 None.
    파일은 맨 끝에 만든다. 부른 쪽이 확정하지 못하면 file_dir() / name을 바로 지운다(줄 없는 파일은 7일 뒤에야 지워진다)."""
    to = to.strip().lower()
    if not TO.fullmatch(to):  # 학과 공식 주소인지는 운영자가 누리집에서 본다(10/22 사용자 정함)
        raise ExportRefused("bad_to")
    if department not in profile.DEPARTMENT_NAMES:
        raise ExportRefused("bad_department")
    folder, exe = file_dir(), seven_zip()
    u, d = users.c, destruction_requests.c
    # users 줄을 먼저 잠근 뒤 새 문장으로 동의를 읽는다. 동의를 읽은 뒤 확정된 거두기는 제공 기록을 보지 못해 거둔 사람의 정보가
    # 파기 요청 없이 학과에 남는다(S33 리뷰). 거두기·탈퇴·학과 고치기는 users 줄을 FOR UPDATE로 잠근다
    locked = conn.execute(
        select(u.id, u.email).where(u.role == "alumni", u.department == department).order_by(u.id).with_for_update(read=True)
    ).all()
    # 처리 전 파기 요청 줄이 있는 사람은 그 줄이 처리된 뒤 내보낸다(10/21 사용자 정함, S33 DB 재리뷰)
    pending = set(conn.scalars(select(d.user_id).where(d.department == department, d.user_id.in_([x.id for x in locked]))))
    people = []
    for uid, email in locked:
        me = profile.read_me(conn, uid)  # 동의하지 않은 경력 칸은 비어 있다
        # 이름·입학년도가 없으면 파기를 요청할 길이 없다(S33 보안 재리뷰)
        if uid not in pending and me["consents"]["alumni_share"] and me["onboarded"] and me["name"] and me["alumni"]["adm_year"]:
            people.append((uid, f"{me['alumni']['adm_year'] % 100:02d}", me, email))
    if not people:
        return None
    buf = io.StringIO()
    out = csv.writer(buf)
    out.writerow(HEADER)
    out.writerows(_row(no, me, email) for _, no, me, email in people)
    now = clock.now()
    b = alumni_provision_batches
    batch = conn.scalar(b.insert().values(
        department=department, sent_to=to, provided_at=now, count=len(people), fields=HEADER,
    ).returning(b.c.id))
    conn.execute(alumni_provisions.insert(), [
        {"user_id": uid, "department": department, "sent_to": to, "provided_at": now, "batch_id": batch, "name": me["name"],
         "student_no": no}
        for uid, no, me, _ in people
    ])
    token = secrets.token_urlsafe(32)  # 128비트 이상(S35 ①에서 넘김)
    password = "".join(secrets.choice(LETTERS) for _ in range(12))
    name = secrets.token_hex(16) + ".7z"  # NAME 모양
    conn.execute(alumni_files.insert().values(token_hash=token_hash(token), path=name, department=department, created_at=now))
    path = folder / name
    # CSV는 표준 입력으로만 넘겨 암호 없는 파일이 디스크에 생기지 않는다. -mhe=on은 안의 파일 이름도 가린다(5-2절)
    args = [exe, "a", str(path), "-t7z", "-mhe=on", f"-p{password}", f"-si{department}.csv"]
    # 도는 동안 그 학과 졸업생의 탈퇴·거두기가 users 잠금을 기다린다. 몇 KB라 1초 안에 끝난다(S35 리뷰)
    try:
        subprocess.run(args, input=("\ufeff" + buf.getvalue()).encode(), check=True, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        path.unlink(missing_ok=True)
        # 원래 예외는 암호가 든 명령 줄을 담아 잇지 않는다
        raise RuntimeError(f"7-Zip이 파일을 만들지 못했다({type(e).__name__}). SEVEN_ZIP과 ALUMNI_FILE_DIR을 본다.") from None
    return {"token": token, "password": password, "count": len(people), "name": name}


def _row(no, me, email):
    career = me["alumni"]["career"] or {}
    cells = [me["name"], me["department"], no, career.get("status"), *_part(career), career.get("years"),
             *_part(career.get("prev")), email]
    return [_cell(x) for x in cells]


def _part(part):
    """업종과 직무. '기타'는 적은 글이다(public_profile의 경력 한 줄과 같다)."""
    if not part:
        return None, None
    industry = part["industry_etc"] if part["industry"] == "기타" else part["industry"]
    return industry, "·".join(part["job_etc"] if j == "기타" else j for j in part["jobs"])


FORMULA = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")  # OWASP CSV Injection 목록(전각은 일부 지역 설정에서 수식)


def _cell(value):
    """학과 직원이 엑셀로 열 때 수식으로 실행되지 않게 FORMULA로 시작하면 '를 붙인다(S13에서 넘김)."""
    value = "" if value is None else str(value)
    return "'" + value if value.startswith(FORMULA) else value


def drop_pending(conn, departments):
    """그 학과들의 받기 전 파일과 링크를 지우고 지운 학과를 돌려준다. 파기 요청(request_destruction)과 학과 고치기가 같은 거래에서
    부른다. 동의가 없어졌거나 파기 메일이 먼저 나간 정보를 학과가 나중에 받지 않게 한다(5-2절, 10/22 사용자 정함).
    묶음 번호가 없어 그 학과의 받기 전 파일을 모두 지우고 운영팀이 다시 내보낸다. 줄을 지우면 링크는 바로 404다.
    shortcut: 거래가 되돌려지면 줄만 돌아오고 파일은 없어 그 링크는 500이다. 실패한 일을 다시 한 뒤 다시 내보내면 된다."""
    gone = conn.execute(alumni_files.delete().where(f.department.in_(departments)).returning(f.department, f.path)).all()
    # 운영 파일에 ALUMNI_FILE_DIR이 없거나 지우지 못한 파일은 drop_expired가 줄 없는 파일로 보고 만든 지 7일에 지운다
    if os.environ.get("ALUMNI_FILE_DIR"):
        for _, name in gone:
            if NAME.fullmatch(name):  # 폴더 밖 이름은 줄만 지운다(drop_expired와 같다)
                _remove(file_dir() / name)
    return {dept for dept, _ in gone}


def _live(token):
    return (f.token_hash == token_hash(token)) & (f.created_at > clock.now() - KEEP)


def is_live(conn, token):
    """링크를 아직 쓸 수 있는가. 내려받기 쪽을 보여 줄 때(GET) 쓰고 링크를 쓰지 않는다."""
    drop_expired(conn)
    return conn.scalar(select(exists().where(_live(token))))


def take(conn, token):
    """한 번 쓰는 링크의 파일 내용을 돌려주고 줄과 파일을 지운다. 없거나 7일이 지났으면 None(6-12절).
    파일은 확정 전에 지운다. 확정이 실패하면 줄만 남아 404이고 drop_expired가 거둔다. 줄 없는 파일은 아무도 찾지 못한다."""
    drop_expired(conn)
    # 지우지 못해 남은 7일 지난 줄은 내주지 않는다. 같은 링크를 함께 열면 뒤 요청은 줄 잠금을 기다린 뒤 None이다
    name = conn.scalar(alumni_files.delete().where(_live(token)).returning(f.path))
    if name is None:
        return None
    path = _file(name)
    # 통째로 읽고 바로 닫는다(Windows는 열린 파일을 지우지 못한다). 파일이 없으면(운영 파일과 서비스의 ALUMNI_FILE_DIR이 다름)
    # 500으로 되돌려 링크를 남긴다. 설정을 고치면 학과가 같은 링크로 받는다(S35 재리뷰)
    data = path.read_bytes()
    path.unlink()
    return data


def drop_expired(conn):
    """7일 지난 파일과 그 줄을 지운다(5-2절). 교수님 서버의 1분 반복 작업(notify push.tick), 내려받기 요청,
    destruction-list(S34 ②)가 부른다. 지우지 못한 파일은 줄을 남겨 기록한다. 다른 요청이 잠근 줄은 기다리지 않는다."""
    if not os.environ.get("ALUMNI_FILE_DIR"):  # Vercel·개발 PC에는 파일이 없다. 교수님 서버는 켤 때 이 값을 본다(api/main.py)
        return
    cutoff = clock.now() - KEEP
    old = select(f.token_hash, f.path).where(f.created_at <= cutoff).with_for_update(skip_locked=True)
    for h, name in conn.execute(old).all():
        try:
            gone = _remove(_file(name))
        except ValueError:  # 줄만 지운다. 남기면 1분마다 같은 기록이 쌓인다(S35 재리뷰)
            log.error("alumni_files.path %r이 폴더 안 .7z 이름이 아니라 파일은 두고 줄만 지웠다", name)
            gone = True
        if gone:
            conn.execute(alumni_files.delete().where(f.token_hash == h))
    # 운영 명령이 파일을 만든 뒤 확정 전에 죽으면 줄 없는 파일이 남는다. 줄이 있는 파일은 위에서 줄의 created_at으로 본다
    rows = set(conn.scalars(select(f.path)))
    for path in file_dir().glob("*.7z"):
        if path.name in rows or not NAME.fullmatch(path.name):
            continue
        try:
            expired = path.stat().st_mtime <= cutoff.timestamp()
        except FileNotFoundError:
            continue  # 그 사이 지워졌다
        if expired:
            _remove(path)


def _remove(path):
    """파일을 지운다. 지우지 못하면 기록하고 False(줄을 남겨 다음에 다시 지운다)."""
    try:
        path.unlink()
    except FileNotFoundError:
        log.error("동문 정보 파일 %r이 폴더에 없다. 운영 파일과 서비스의 ALUMNI_FILE_DIR이 같은지 본다", path.name)
    except OSError as e:
        log.error("동문 정보 파일 %r을 지우지 못했다: %r", path.name, e)
        return False
    return True
