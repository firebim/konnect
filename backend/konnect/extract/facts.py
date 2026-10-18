"""AI 추출의 보낼 글과 답 읽기(collect 명세 6-6, 6-7절, 작업 목록 collect-process.md P6). AI를 부르지 않는다.

보낼 글은 가린 글(processed/)로 만든다. 답의 JSON은 칸마다 검사해, 모양이 틀리거나 빠진 칸은 "모름"이나 빈 값으로 두고
메모(칸 이름만)를 남긴다. 추측으로 "대상 아님"을 만들지 않게(ETL-084) 읽지 못한 조건은 버리지 않고 '해석 못 함'으로 둔다.
"""

import json
import re
from datetime import date, datetime
from pathlib import Path

from konnect.crawler.boards import RULE_CATEGORIES
from konnect.crawler.files import _roster
from konnect.crawler.mask import NOT_NAMES, PARTICLES, PLACEHOLDERS, SPOTS, TITLE_AFTER

PROMPT = "facts-v1"  # 지시문 버전 = prompts/ 파일 이름. 지시문을 고치면 새 파일을 만든다(ETL-086).
LIMIT = 8000  # 보내는 글자 수 상한(P5 리뷰). 본문 중앙값은 267자다. 넘으면 앞만 보낸다(10/18 사용자 정함).
KEYS = ("summary", "info", "fields", "tasks", "conds", "nationality", "notice_type", "program_name", "not_for_students")
CATEGORIES = (*RULE_CATEGORIES, "한국어·문화", "화면에서 뺌")
NATIONALITY = ("any", "intl_only", "local_only", "모름")
NOTICE_TYPES = ("모집", "안내", "결과", "모름")
STATUSES = ("재학", "휴학", "졸업예정")
LANG_TESTS = {"TOEIC": 990, "TOEFL iBT": 120, "IELTS": 9, "TOEIC Speaking": 200, "OPIc": 0}  # 시험 → 점수 상한
GRADES = {"TOEIC Speaking", "OPIc"}  # 글자 등급('Lv.6', 'IM2')도 받는 시험
# user_text가 붙이는 틀 줄의 낱말. 이름으로 받으면 ③의 보내기 직전 검사에서 틀 줄이 늘 걸려 그 글이 숨는다.
FRAME = "게시판 제목 게시일 부서 분류 첨부 카테고리 정하기 예 아니오 본문 포스터 글자 모름"
# 이름 바로 뒤에 붙어도 되는 끝: 직함·조사(mask와 같다)와 흔한 맺음(김가명학생, 김가명입니다). 아무 한글이나 받으면
# 낱말 조각(가명장학금의 '가명장')이 이름이 된다.
NAME_END = rf"(?:{TITLE_AFTER}|(?:학생|입니다|이다|이며|이고|드림|씨)?(?:{PARTICLES})*(?![가-힣]))"
NO_VALUE = {"course", "history", "unresolved", "none"}  # 값을 쓰지 않는 종류
WHEN = re.compile(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")  # date.fromisoformat은 주 날짜(2026-W44-2)도 받는다
NAME = re.compile("[가-힣]{2,4}")
THINK = re.compile(r"<think>.*?</think>", re.S)
EMPTY_PARENS = re.compile(r"\(\W*\)")  # 자리 표시를 뺀 뒤 남은 '()', '(, )'


def system():
    return (Path(__file__).parent / "prompts" / f"{PROMPT}.md").read_text(encoding="utf-8")


def user_text(post, board, ask_category):
    """가린 글(post) 하나로 (보낼 글, 잘랐는지)를 만든다. board는 게시판 이름이다(경영대 기본값, ETL-088).
    게시일은 연도 없는 날짜를 읽는 데 쓴다. 틀 줄은 '본문:' 앞에만 둔다(지시문이 그 뒤를 모두 공지 글로 본다).
    명단 글은 본문의 학생 이름·학번 표를 가리지 못해 보내지 않는다(2026-10-18-roster-body-not-to-ai.md). 부르는 쪽이 먼저
    거르므로, 들어오면 '답 못 읽음'(ValueError)과 섞이지 않게 RuntimeError다."""
    if _roster(post["title"]):
        raise RuntimeError("명단 글은 AI로 보내지 않는다(부르기 전에 거른다)")
    lines = [
        f"게시판: {board}", f"제목: {post['title'] or ''}", f"게시일: {post['posted'] or '모름'}",
        f"부서: {post['dept'] or ''}", f"분류: {post['label'] or ''}",
        f"첨부: {', '.join(f['name'] for f in post['files'] if f['name'])}",
        f"카테고리 정하기: {'예' if ask_category else '아니오'}", "본문:", post["body"] or "",
    ]
    for i, text in enumerate(post["ocr"], 1):
        if text:
            lines += [f"포스터 {i} 글자:", text]
    text = "\n".join(lines)
    return text[:LIMIT], len(text) > LIMIT


def read_reply(text, ask_category, post, board):
    """답 글자를 ({apply_start, apply_end, facts, notes}, 남은 이름 집합)으로 읽는다. JSON 객체가 없으면 ValueError다.

    facts에는 KEYS가 늘 있고, 카테고리를 물은 글(ask_category)에만 category가 더 있다(6-7절). 글자 칸은 자리 표시만 뺐고
    가리지 않았다(쓰는 쪽이 가린다). 이름은 보낸 글(post)의 칸(제목·부서·라벨·첨부 이름·본문·OCR 글자)에 앞뒤가 끊긴
    낱말로 있는 한글 2~4자 가운데 이름이 아닌 낱말과 틀 줄·게시판 이름(board)의 낱말을 뺀 것만 받는다(그 글에만 쓴다,
    10/18 사용자 정함).
    """
    text = THINK.sub("", text)
    try:  # NaN·Infinity는 표준 JSON이 아니라 jsonb에 못 넣는다. 빈 값으로 읽어 칸 검사가 거른다.
        got = json.loads(text[text.index("{"):text.rindex("}") + 1], parse_constant=lambda _: None)
    except (ValueError, RecursionError):  # 괄호가 없으면 index도 ValueError다
        got = None
    if not isinstance(got, dict):
        raise ValueError("답에서 JSON 객체를 읽지 못함")
    notes = []

    def take(key, check, default):
        if key not in got:
            notes.append(f"{key} 없음")
            return default
        value = check(got[key])
        if value is _BAD:
            notes.append(f"{key} 모양이 틀림")
            return default
        return value

    facts = {
        "summary": take("summary", _line, None),
        "info": take("info", _line, None),
        "fields": take("fields", lambda v: _rows(v, notes), []),
        "tasks": take("tasks", lambda v: _tasks(v, notes), []),
        "conds": take("conds", lambda v: _conds(v, notes), []),
        "nationality": take("nationality", lambda v: v if v in NATIONALITY else _BAD, "모름"),
        "notice_type": take("notice_type", lambda v: v if v in NOTICE_TYPES else _BAD, "모름"),
        "program_name": take("program_name", _line, None),
        "not_for_students": take("not_for_students", lambda v: v if v is None or isinstance(v, bool) else _BAD, None),
    }
    if ask_category:
        facts["category"] = take("category", lambda v: v if v is None or v in CATEGORIES else _BAD, None)
    names = take("names", lambda v: v if isinstance(v, list) else _BAD, [])
    result = {"apply_start": take("apply_start", _when, None), "apply_end": take("apply_end", _when, None)}
    fields = [post["title"], post["dept"], post["label"], *(f["name"] for f in post["files"]), post["body"], *post["ocr"]]
    words, frame = "\n".join(f for f in fields if f), f"{FRAME} {board}"
    names = {
        n for n in names
        if isinstance(n, str) and NAME.fullmatch(n) and n not in NOT_NAMES and n not in PLACEHOLDERS
        # 앞뒤가 끊긴 낱말만. 조각(학생지원팀의 '생지원', 가명장학금의 '가명장')을 받으면 다시 가릴 때 다른 낱말이 깨진다.
        and _word(n, words) and not _word(n, frame)
    }
    return {**result, "facts": facts, "notes": notes}, names


def _word(name, text):
    return re.search(rf"(?<![가-힣]){name}{NAME_END}", text)


_BAD = object()  # 모양이 틀린 값


def _line(value):
    """한 줄 글. 가린 자리 표시를 빼고(6-7절) 빈칸을 줄인다. 남는 것이 없으면 None."""
    if value is None:
        return None
    if not isinstance(value, str):
        return _BAD
    return " ".join(EMPTY_PARENS.sub("", SPOTS.sub("", value)).split()) or None


def _when(value):
    if value is None:
        return None
    try:
        ok = isinstance(value, str) and WHEN.fullmatch(value) and datetime.fromisoformat(value)
    except ValueError:  # 2026-02-30
        ok = False
    return value if ok else _BAD


def _rows(value, notes):
    """요약 표. 자리 표시를 빼고 항목이나 내용이 빈 줄(연락처만 있던 줄)은 뺀다."""
    if not isinstance(value, list):
        return _BAD
    rows = []
    for i, row in enumerate(value):
        if not (isinstance(row, list) and len(row) == 2 and all(isinstance(c, str) for c in row)):
            notes.append(f"fields[{i}] 모양이 틀림")
        elif all(cells := [_line(c) for c in row]):
            rows.append(cells)
    return rows


def _tasks(value, notes):
    """준비할 일. ord는 받은 순서로 1부터 다시 매긴다. 날짜가 틀리면 빈 값이다."""
    if not isinstance(value, list):
        return _BAD
    tasks = []
    for i, task in enumerate(value):
        text = _line(task.get("text")) if isinstance(task, dict) else _BAD
        if text is _BAD:
            notes.append(f"tasks[{i}] 모양이 틀림")
            continue
        day = task.get("date")
        if day is not None and _day(day) is None:
            notes.append(f"tasks[{i}].date 모양이 틀림")
            day = None
        if text:
            tasks.append({"ord": len(tasks) + 1, "date": day, "text": text})
    return tasks


def _day(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) and DAY.fullmatch(value) else None
    except ValueError:
        return None


def _conds(value, notes):
    """지원 조건. 모르는 종류나 모양이 틀린 조건은 버리면 판정에서 조건이 빠져 지원 가능으로 보이므로 '해석 못 함'으로
    둔다. 값이 틀리면 "모름"이다(6-7절)."""
    if not isinstance(value, list):
        return _BAD
    conds = []
    for i, cond in enumerate(value):
        kind = cond.get("type") if isinstance(cond, dict) else None
        kind = kind if isinstance(kind, str) else None  # 목록·dict는 표에서 찾을 때 TypeError다
        text = cond.get("text") if isinstance(cond, dict) else cond
        text = text if isinstance(text, str) else None
        if kind not in CHECKS and kind not in NO_VALUE:
            notes.append(f"conds[{i}] 종류가 틀림")
            conds.append({"type": "unresolved", "text": text, "value": None})
            continue
        got = None if kind in NO_VALUE else cond.get("value")
        if kind in CHECKS and got != "모름":
            got = CHECKS[kind](got)
            if got is None:
                notes.append(f"conds[{i}].value 모양이 틀림")
                got = "모름"
        conds.append({"type": kind, "text": text, "value": got})
    return conds


def _int(value, low, high):
    return type(value) is int and low <= value <= high  # bool은 int지만 숫자가 아니다


def _range(low, high):
    def check(v):
        if isinstance(v, dict) and all(x is None or _int(x, low, high) for x in (v.get("min"), v.get("max"))):
            a, b = v.get("min"), v.get("max")
            if (a, b) != (None, None) and (a is None or b is None or a <= b):
                return {"min": a, "max": b}
        return None
    return check


def _one(key, low, high):
    return lambda v: {key: v[key]} if isinstance(v, dict) and _int(v.get(key), low, high) else None


def _majors(v):
    majors = v.get("majors") if isinstance(v, dict) else None
    ok = isinstance(majors, list) and majors and all(isinstance(m, str) and m.strip() for m in majors)
    return {"majors": [m.strip() for m in majors]} if ok else None


def _status(v):
    allowed = v.get("allowed") if isinstance(v, dict) else None
    ok = isinstance(allowed, list) and allowed and all(s in STATUSES for s in allowed)
    return {"allowed": list(dict.fromkeys(allowed))} if ok else None


def _gpa(v):
    if isinstance(v, dict) and type(v.get("min")) in (int, float) and 0 < v["min"] <= 4.5:
        if v.get("scope") in ("cumulative", "last"):
            return {"min": v["min"], "scope": v["scope"]}
    return None


def _lang(v):
    tests = v.get("tests") if isinstance(v, dict) else None
    # 범위 밖 점수(IELTS 65)를 받으면 모든 학생이 미충족이 된다(ETL-084).
    ok = isinstance(tests, dict) and tests and all(
        name in LANG_TESTS and (
            type(score) in (int, float) and 0 < score <= LANG_TESTS[name]
            or name in GRADES and isinstance(score, str) and score.strip()
        )
        for name, score in tests.items()
    )
    return {"tests": tests} if ok else None


CHECKS = {
    "major": _majors, "grade": _range(1, 6), "semesters": _range(0, 16), "status": _status, "gpa": _gpa,
    "credits": _one("min", 1, 30), "admission_year": _range(1990, 2100), "income": _one("max", 0, 10),
    "lang": _lang, "topik": _one("min", 1, 6),
}
