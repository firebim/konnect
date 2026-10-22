"""동문 정보 파일(account 명세 5-2·6-12절, server.md S35). 운영 명령 alumni-export(S35 ②)가 만들고, 학과가 한 번 쓰는 링크로 받는다.
교수님 서버에서만 쓴다. Vercel에는 alumni_files 줄이 없어 내려받기가 늘 404다."""

import hashlib
import logging
import os
import re
from datetime import timedelta
from pathlib import Path

from sqlalchemy import exists, select

from konnect.core import clock
from konnect.core.tables.account import alumni_files

log = logging.getLogger(__name__)
f = alumni_files.c
KEEP = timedelta(days=7)  # 내려받지 않아도 만든 지 7일이 지나면 지운다(4-10절 DIFF-205)
# alumni-export가 만드는 이름 모양(secrets.token_hex(16)). 폴더 밖(../, 절대 경로, \\공유)과 장치 이름(CON.7z)을 가리키지 못한다
NAME = re.compile(r"[0-9a-f]{32}\.7z")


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
