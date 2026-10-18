"""수집할 게시판 목록 `boards.yaml`을 읽고, 그 분류 표로 글의 카테고리를 정한다(collect 명세 3절, 6-5절)."""

import re
from pathlib import Path
from urllib.parse import urlsplit

import yaml

BOARDS_YAML = Path(__file__).with_name("boards.yaml")
TEXT_FIELDS = ("key", "name", "site", "engine", "template", "list_url")
FIELDS = (*TEXT_FIELDS, "enabled", "files", "category_codes")  # files: 포스터·첨부 받기 켜짐(3절, 11절)
# 규칙이 줄 수 있는 카테고리. 화면 카테고리 6개(6-5절)에서 한국어·문화를 뺐다. 한국어·문화는 유학생에게만 보여(PLAN-111)
# 게시판째 주면 대부분의 사용자에게서 숨으므로 AI만 준다. "화면에서 뺌"도 주지 않는다(ETL-084).
# AI 답 검사에 쓰지 않는다(한국어·문화 답을 거부하게 된다).
RULE_CATEGORIES = ("장학", "취업·인턴", "국제교류", "교내활동", "학사·전공")
HEAD = re.compile(r"\s*\[([^\[\]]+)\]")  # 제목 앞 말머리 '[장학]'
# 엔진마다 쓸 수 있는 템플릿 값(boards.yaml 머리말)
TEMPLATES = {
    "syworks": {"syworks", "specbbs"},
    "boardv2": set("ABCDEFG") | {"unknown"},
    "kmucms": {"kmucms"},
    "lincrise": {"lincrise"},
}


class _Loader(yaml.SafeLoader):
    """같은 키가 두 번 나오면 ValueError. 기본 로더는 뒤 값만 남겨 앞 값을 고쳐도 효과가 없다."""

    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep)
        seen = set()
        for k, _ in node.value:
            key = self.construct_object(k, deep=deep)
            if key in seen:  # 고칠 줄을 찾게 두 번째로 나온 키의 줄 번호를 낸다.
                raise ValueError(f"boards.yaml {k.start_mark.line + 1}줄: 같은 키 {key!r}가 두 번 나온다")
            seen.add(key)
        return mapping


def load_boards(path=BOARDS_YAML):
    """끈 게시판까지 모두 dict 목록으로 돌려준다. 칸이 빠졌거나 값이 잘못됐거나 key·주소가 겹치면 ValueError."""
    boards = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_Loader)["boards"]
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
        if not (isinstance(b["enabled"], bool) and isinstance(b["files"], bool)):
            raise ValueError(f"boards.yaml {name}: enabled·files는 true나 false여야 한다")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", b["key"]):
            raise ValueError(f"boards.yaml {name}: key는 영어 소문자·숫자·하이픈만 쓴다(폴더 이름이 된다)")
        codes = b["category_codes"]
        if not isinstance(codes, dict) or not all(
            isinstance(k, str) and k and k == k.strip() and v in RULE_CATEGORIES for k, v in codes.items()
        ):
            raise ValueError(
                f"boards.yaml {name}: category_codes는 {{분류 이름: 카테고리}}이고 카테고리는 {RULE_CATEGORIES} 중 하나다"
            )
        if "*" in codes and len(codes) > 1:  # 다른 키는 쓰이지 않으므로 고쳐도 조용히 무시된다.
            raise ValueError(f'boards.yaml {name}: category_codes에 "*"(게시판 전체)가 있으면 다른 키를 두지 않는다')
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


def rule_category(board, label, title):
    """게시판 분류 코드 → 목록 라벨 → 제목 말머리 순서로 board의 category_codes에서 카테고리를 찾는다(6-5절).

    "*"는 게시판 전체가 한 분류인 곳(본교 장학 notice/7 등)이다. 분류 코드(경영대 sc=297 등)는 글에 남지 않는다.
    목록에 분류 라벨이 붙는 곳(docs/recon/categories.csv '첫 페이지 분류 라벨': 본교 장학·공모·행사, board-v2 경영대·
    경상대 2개·생활관·공학교육혁신센터·창업, cms SW중심대학사업단. 첫 수집에서 행정학과도)만 그 이름('취업')으로 찾는다.
    그 밖(SW 학사·취업 등)은 분류 탭이 있어도 목록에 라벨이 없어 제목 말머리로만 맞는다.
    라벨이 표에 있으면 말머리는 보지 않는다. 말머리는 첫 말머리가 표에 있을 때만 쓴다(부서 이름 같은 첫 말머리는 다른 부서
    글이 섞인 표시다). 그 뒤에 이어 붙은 말머리 가운데 표에 있는 것이 다른 카테고리를 가리키면 확실하지 않으므로 정하지
    않는다(2026-10-17-category-rule-only-when-certain.md).
    못 찾거나 정하지 않으면 None이고, 그 글은 P6의 AI가 정한다.
    """
    codes = board["category_codes"]
    if "*" in codes:
        return codes["*"]
    if label in codes:
        return codes[label]
    names, title, end = [], title or "", 0
    while head := HEAD.match(title, end):
        names.append(head[1].strip())
        end = head.end()
    if not names or names[0] not in codes:
        return None
    found = {codes[n] for n in names if n in codes}
    return found.pop() if len(found) == 1 else None
