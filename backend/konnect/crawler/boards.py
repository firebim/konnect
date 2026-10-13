"""수집할 게시판 목록 `boards.yaml`을 읽는다(collect 명세 3절)."""

import re
from pathlib import Path

import yaml

BOARDS_YAML = Path(__file__).with_name("boards.yaml")
FIELDS = ("key", "name", "site", "engine", "template", "list_url", "enabled")
ENGINES = {"syworks", "boardv2", "kmucms", "lincrise"}


def load_boards(path=BOARDS_YAML):
    """게시판 목록을 dict 목록으로 돌려준다. 칸이 빠졌거나 값이 잘못됐거나 key가 겹치면 ValueError."""
    boards = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["boards"]
    keys = set()
    for b in boards:
        missing = [f for f in FIELDS if b.get(f) in (None, "")]
        if missing:
            raise ValueError(f"boards.yaml {b.get('key', b)}: 빠진 칸 {missing}")
        if not (isinstance(b["key"], str) and re.fullmatch(r"[a-z0-9-]+", b["key"])):
            raise ValueError(f"boards.yaml {b['key']!r}: key는 영어 소문자·숫자·하이픈만 쓴다(폴더 이름이 된다)")
        if b["engine"] not in ENGINES:
            raise ValueError(f"boards.yaml {b['key']}: 모르는 엔진 {b['engine']!r}")
        # 사람이 고치는 파일이라 `enabled: 끔`처럼 쓰면 켜진 것으로 읽힌다. true/false만 받는다.
        if not isinstance(b["enabled"], bool):
            raise ValueError(f"boards.yaml {b['key']}: enabled는 true나 false여야 한다")
        if b["key"] in keys:
            raise ValueError(f"boards.yaml {b['key']}: key가 겹친다")
        keys.add(b["key"])
    return boards
