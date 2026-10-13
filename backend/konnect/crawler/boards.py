"""수집할 게시판 목록 `boards.yaml`을 읽는다(collect 명세 3절)."""

import re
from pathlib import Path
from urllib.parse import urlsplit

import yaml

BOARDS_YAML = Path(__file__).with_name("boards.yaml")
TEXT_FIELDS = ("key", "name", "site", "engine", "template", "list_url")
FIELDS = (*TEXT_FIELDS, "enabled")
# 엔진마다 쓸 수 있는 템플릿 값(boards.yaml 머리말)
TEMPLATES = {
    "syworks": {"syworks", "specbbs"},
    "boardv2": set("ABCDEFG") | {"unknown"},
    "kmucms": {"kmucms"},
    "lincrise": {"lincrise"},
}


def load_boards(path=BOARDS_YAML):
    """끈 게시판까지 모두 dict 목록으로 돌려준다. 칸이 빠졌거나 값이 잘못됐거나 key·주소가 겹치면 ValueError."""
    boards = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["boards"]
    keys, urls = set(), set()
    for b in boards:
        name = b.get("key", b)
        # 사람이 고치는 파일이라 오타를 조용히 넘기지 않는다(예: `enable: false`는 끈 것이 아니다).
        if set(b) != set(FIELDS):
            raise ValueError(
                f"boards.yaml {name}: 빠진 칸 {sorted(set(FIELDS) - set(b))}, 모르는 칸 {sorted(set(b) - set(FIELDS))}"
            )
        # YAML은 `off`·`no`를 false로 읽으므로 글자 칸은 글자인지 본다. 앞뒤 공백도 받지 않는다.
        if not all(isinstance(b[f], str) and b[f] and b[f] == b[f].strip() for f in TEXT_FIELDS):
            raise ValueError(f"boards.yaml {name}: 빈 칸이나 앞뒤 공백이 있다")
        if not isinstance(b["enabled"], bool):
            raise ValueError(f"boards.yaml {name}: enabled는 true나 false여야 한다")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", b["key"]):
            raise ValueError(f"boards.yaml {name}: key는 영어 소문자·숫자·하이픈만 쓴다(폴더 이름이 된다)")
        if b["template"] not in TEMPLATES.get(b["engine"], ()):
            raise ValueError(f"boards.yaml {name}: 모르는 엔진이나 템플릿 {b['engine']}/{b['template']}")
        url = urlsplit(b["list_url"])
        if url.scheme != "https" or url.hostname != b["site"] or not url.hostname.endswith(".kookmin.ac.kr"):
            raise ValueError(f"boards.yaml {name}: list_url은 site 호스트의 https 주소여야 한다")
        # 주소가 같은 줄이 둘이면 원본 폴더가 갈려 같은 글을 두 번 요청한다(4-1절).
        if b["key"] in keys or b["list_url"] in urls:
            raise ValueError(f"boards.yaml {name}: key나 list_url이 겹친다")
        keys.add(b["key"])
        urls.add(b["list_url"])
    return boards
