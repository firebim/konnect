"""새 파이프라인 단계들이 같이 쓰는 작은 도구: 시간대, 파일 바꿔 쓰기, 실행 잠금, 원본 위치 검사, 게시판 목록, 카테고리 규칙."""

import os
import re
from datetime import timedelta, timezone
from pathlib import Path

import yaml

KST = timezone(timedelta(hours=9))  # 한국은 서머타임이 없다
REPO = Path(__file__).resolve().parents[3]
BOARDS_YAML = Path(__file__).with_name("boards.yaml")
CATEGORIES = ("장학", "취업·인턴", "국제교류", "교내활동", "학사·전공")  # 규칙이 줄 수 있는 카테고리
HEAD = re.compile(r"\s*\[([^\[\]]+)\]")  # 제목 앞 말머리 '[장학]'
ROSTER = ("결과발표", "합격자", "명단")  # 명단 글 낱말. 이런 글·첨부는 실명 목록이라 받지도, AI로 보내지도 않는다


def load_boards():
    """boards.yaml의 게시판 목록(끈 것 포함). key가 겹치거나 목록 주소가 학교 https가 아니면 ValueError."""
    boards = yaml.safe_load(BOARDS_YAML.read_text(encoding="utf-8"))["boards"]
    keys = set()
    for b in boards:
        if b["key"] in keys or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", b["key"]):
            raise ValueError(f"boards.yaml: key가 겹치거나 모양이 틀림: {b['key']}")
        if not b["list_url"].startswith(f"https://{b['site']}/") or not b["site"].endswith(".kookmin.ac.kr"):
            raise ValueError(f"boards.yaml {b['key']}: list_url은 site의 https 주소여야 한다")
        keys.add(b["key"])
    return boards


CONTEST = re.compile(r"공모전|경진대회|콘테스트|해커톤|아이디어\s*대회")
STUDY_FAIR = re.compile(r"유학\s*박람회")


def rule_category(board, label, title):
    """게시판 전체("*") → 목록 라벨 → 첫 말머리 순으로 category_codes에서 카테고리를 찾는다. 말머리가 서로 다른
    카테고리를 가리키거나 못 찾으면 None(AI가 정한다). '취업' 말머리가 붙은 공모전은 교내활동, 유학박람회는 국제교류다
    (10/26 데이터 대조: 경영대 취업 말머리 공모전 5건이 취업·인턴으로 갔다)."""
    code = _rule_category(board, label, title)
    if code == "취업·인턴" and CONTEST.search(title or ""):
        return "교내활동"
    if code == "취업·인턴" and STUDY_FAIR.search(title or ""):
        return "국제교류"
    return code


def _rule_category(board, label, title):
    codes = board["category_codes"]
    if "*" in codes:
        return codes["*"]
    if label in codes:
        return codes[label]
    names, end = [], 0
    while head := HEAD.match(title or "", end):
        names.append(head[1].strip())
        end = head.end()
    if not names or names[0] not in codes:
        return None
    found = {codes[n] for n in names if n in codes}
    return found.pop() if len(found) == 1 else None


DATE_PAREN = re.compile(r"\((?=[^()]*(?:\d{1,2}\s*[./]\s*\d{1,2}|\d{1,2}\s*월\s*\d{1,2}\s*일|까지|마감))[^()]{0,25}\)")  # (10/19) (접수:10/29) (~10.12 18시 마감!)
TAG_DROP = re.compile(r"~|\d{1,2}\s*[./]\s*\d{1,2}|까지|마감|모집|홍보|공지|커리어|CAREER|취업데이|이름|장학|사업단|지원센터|상담센터|팀$"
                      r"|지원단|교양대학|국제교육원|캠퍼스타운|공학인증|협력교육|학생기자단")


def screen_title(title):
    """화면에 보일 제목. 날짜 괄호·말머리·꺾쇠·끝의 '안내'를 뺀다. 회사·기관 말머리 '[동원그룹]'은 괄호만 벗긴다.
    AI를 쓰지 않아 원래 제목에 없는 글자가 생기지 않는다(10/25 사용자)."""
    t = DATE_PAREN.sub("", re.sub(r"\([월화수목금토일]\)", "", title or ""))
    if m := re.match(r"\s*\[([^\]]*)\]\s*", t):
        # '[11.07. / 현대자동차]'처럼 '/'로 나뉜 말머리는 날짜·학교 부서 조각만 빼고 회사 이름은 남긴다.
        keep = [p.strip() for p in m[1].split("/") if not TAG_DROP.search(p)] if TAG_DROP.search(m[1]) else [m[1].strip()]
        t = "".join(p + " " for p in keep if p) + t[m.end():]
    t = re.sub(r"[「」『』《》]", " ", t)
    t = re.sub(r"\s*\[[^\[\]]*(?:\d{1,2}\s*[./]\s*\d{1,2}|까지|마감)[^\[\]]*\]\s*$", "", t)  # 끝의 대괄호 날짜 '[11/1]'(10/26 사용자)
    t = re.sub(r"\s*\([^()]*우대[^()]*\)\s*$", "", t)  # 끝의 우대 조건 괄호 '(…수상자 우대)'(10/26 사용자)
    t = re.sub(r"\s*(?:관련\s*)?(?:개최\s*)?(?:안내|공고문?|알림)\s*$", "", t)
    return re.sub(r"\s+", " ", t).strip(" ,-") or title


def shown_title(rec):
    """검토표와 화면의 제목. 사람이 검토표에서 고친 제목은 그대로 쓴다."""
    return rec["title"] if "title" in rec.get("edited", ()) else screen_title(rec["title"])


def roster(text):
    """명단 글 낱말이 빈칸을 지운 text에 있는가('결과 발표'도 잡는다)."""
    return any(w in "".join((text or "").split()) for w in ROSTER)


ROSTER_LINE = re.compile(r"[가-힣][O○*][가-힣]?\s+20[0-9]{6}(?![0-9])")


def roster_body(body):
    """본문에 '강O준 20262272'처럼 일부 가린 이름과 학번이 이어진 줄이 3줄 넘게 있는가(10/26: 제목이 '선발 안내'인 명단 글 979)."""
    return sum(bool(ROSTER_LINE.search(line)) for line in (body or "").splitlines()) >= 3


def folder(no):
    """글번호의 폴더 이름. Windows는 대소문자를 가리지 않아 rise 글번호의 대문자는 '_'+소문자로 바꾼다."""
    return re.sub("[A-Z]", lambda m: "_" + m[0].lower(), no)


def check_data_dir(data_dir):
    """원본(담당자 실명이 든 HTML)이 git·클라우드로 나가지 않게, 저장소 안이나 OneDrive면 ValueError."""
    path = Path(data_dir).resolve()
    if path.is_relative_to(REPO) or "onedrive" in str(path).lower():
        raise ValueError(f"KONNECT_DATA_DIR가 저장소 안이거나 OneDrive다: {path}")


def swap_in(path, text):
    """임시 파일에 쓴 뒤 바꿔 끼운다. 쓰다 끊겨도 반쯤 쓴 파일이 남지 않는다."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def lock(path):
    """(잠근 파일, None) 또는 (None, 이유). 운영체제 잠금이라 강제 종료돼도 남지 않는다. 파일을 닫으면 풀린다."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    f = path.open("a")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None, f"다른 실행이 돌고 있다({path})"
    return f, None
