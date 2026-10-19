"""지원 판정(programs 명세 4-3절). DB를 읽지 않는 함수만 둔다.

조건은 collect가 준 `{"type", "text", "value"}`, 내 정보는 account `GET /api/me`(account 6-5절) 모양이다.
조건 하나의 상태는 "pass"(충족)·"fail"(미충족)·"missing"(정보 없음)·"unknown"(확인 필요)이다.
"""

import re

from konnect.core.departments import DEPARTMENTS

DEPARTMENT_NAMES = {name for names in DEPARTMENTS.values() for name in names}
STATUSES = {"재학", "휴학", "졸업예정"}
OPIC = ["NL", "NM", "NH", "IL", "IM1", "IM2", "IM3", "IH", "AL"]
INT_TESTS = {"TOEIC", "TOEFL iBT", "TOEIC Speaking"}
# [선택] 지원 조건 판단용 정보(account 4-6절의 `opt_info` 칸) 가운데 판정에 쓰는 칸을 빈 값으로 본 모양과,
# 그 칸을 쓰는 조건 종류(DIFF-259). 기존 수혜 장학금은 쓰는 조건이 없어 뺀다(12절 질문 3).
OPT_BLANK = {"gpa": None, "credits": None, "langs": {}, "topik": None, "income": None}
OPT_TYPES = {"gpa", "credits", "lang", "topik", "income"}
VERDICTS = [("fail", "no"), ("missing", "need_info"), ("unknown", "check")]


def needs_original(info_location, files):
    """원문 확인 필요(4-3절). `files`는 그 공지의 `notice_files` 줄(`status`, `has_text`)이다."""
    return info_location in ("이미지만", "첨부만") and not any(f["status"] == "받음" and f["has_text"] for f in files)


def judge(facts, me, original):
    """판정("ok"·"no"·"need_info"·"check")과 줄 [(조건, 상태)]. `facts`는 `notice_facts.facts`(줄이 없으면 None),
    `original`은 `needs_original`의 값이다.

    줄 순서는 자동 유학생 여부(`nationality`) → collect가 준 조건 → 덧붙는 '원문 확인 필요'(`needs_original`)·
    '지원 자격 확인 필요'(`no_conds`)다. 줄의 상태는 동의 규칙의 빈 값을 쓴 것이고, 판정만 동의 규칙을 더 쓴다.
    """
    agreed = me["consents"]["opt_info"]
    if not agreed:
        me = {**me, "student": {**me["student"], **OPT_BLANK}}  # 값과 관계없이 빈 값으로 본다
    rows = []
    if facts is not None:  # facts가 없으면 국적 조건을 두지 않는다(2026-10-19 사용자 정함)
        nationality = facts.get("nationality")
        rows.append(({"type": "nationality", "value": nationality}, nationality_state(nationality, me)))
    conds = (facts or {}).get("conds") or []
    rows += [(c, cond_state(c, me)) for c in conds]
    if original:
        rows.append(({"type": "needs_original"}, "unknown"))  # unresolved가 있어도 더한다(DIFF-252)
    if not conds:
        rows.append(({"type": "no_conds"}, "unknown"))  # DIFF-253
    # 내 칸을 실제로 쓰는 조건만 빈 값에서 missing이 된다. 유학생 어학 같은 것은 그 앞에서 unknown이다.
    if not agreed and any(s == "missing" and c["type"] in OPT_TYPES for c, s in rows):
        return "need_info", rows  # 다른 조건이 미충족이어도(DIFF-259)
    states = {s for _, s in rows}
    return next((v for s, v in VERDICTS if s in states), "ok"), rows


def nationality_state(nationality, me):
    """자동 유학생 여부 조건의 상태. `nationality`는 공지의 `facts.nationality`다."""
    if nationality not in ("any", "intl_only", "local_only"):
        return "unknown"  # "모름"과 모양이 아닌 값
    intl = me["student"]["is_intl"]
    if (nationality == "intl_only" and not intl) or (nationality == "local_only" and intl):
        return "fail"
    return "pass"


def cond_state(cond, me):
    """조건 하나의 상태. 4-3절 순서대로 1 확인 필요(모름·모양 아님) → 2 유학생·내국인 → 3 정보 없음 → 4 충족·미충족."""
    if not isinstance(cond, dict):
        return "unknown"
    kind, v, s = cond.get("type"), cond.get("value"), me["student"]
    if kind == "none":
        return "pass"
    if not isinstance(v, dict):
        return "unknown"  # "모름"과, 값을 쓰지 않는 history·unresolved·course
    match kind:
        case "gpa" if _num(v.get("min")) and v.get("scope") == "cumulative":  # scope "last"는 아래 _로 확인 필요
            if s["is_intl"] and v["min"] >= 3.0:
                return "unknown"  # PLAN-408. 3.0 미만은 평균 학점으로 판정한다
            # DB numeric 칸은 Decimal로 온다. Decimal("2.70") >= 2.7은 거짓이라 float로 바꿔 비교한다.
            return _compare(s["gpa"], lambda x: float(x) >= v["min"])
        case "semesters" if _bounds(v):
            return _compare(s["semesters_done"], lambda x: _within(x, v))
        case "grade" if _bounds(v):
            return _compare(s["grade"], lambda x: _within(x, v))  # 학년은 account가 계산한 값을 쓴다
        case "admission_year" if _bounds(v):
            return _compare(s["adm_year"], lambda x: _within(x, v))
        case "status" if _names(v.get("allowed"), STATUSES):
            ok = v["allowed"]
            return _compare(s["academic_status"], lambda x: x in ok or (x == "졸업예정" and "재학" in ok))
        case "major" if _names(v.get("majors"), DEPARTMENT_NAMES):  # 학과 목록 밖 이름이 있으면 확인 필요(DIFF-256)
            return _compare(me["department"], lambda x: x in v["majors"])
        case "income" if _num(v.get("max")):
            return _compare(s["income"], lambda x: x <= v["max"])
        case "credits" if _num(v.get("min")):
            return _compare(s["credits"], lambda x: x >= v["min"])
        case "topik" if _num(v.get("min")):
            if not s["is_intl"]:
                return "unknown"  # DIFF-255
            return _compare(s["topik"] or None, lambda x: x >= v["min"])  # 0('아직 없어요')도 정보 없음
        case "lang" if isinstance(v.get("tests"), dict) and v["tests"]:
            return _lang(v["tests"], s)
        case _:
            return "unknown"


def _lang(tests, s):
    need = {t: _score(t, x) for t, x in tests.items()}
    if None in need.values():
        return "unknown"  # 기준 값을 읽지 못함
    if s["is_intl"]:
        return "unknown"  # PLAN-408
    if not s["langs"]:
        return "missing"
    # 읽지 못하는 내 점수는 가지지 않은 것으로 본다.
    have = {t: score for t in need if t in s["langs"] and (score := _score(t, s["langs"][t])) is not None}
    if not have:
        return "unknown"
    return "pass" if any(have[t] >= need[t] for t in have) else "fail"


def _score(test, x):
    """어학 점수 글자나 기준 값을 비교할 수 있는 값으로 읽는다. 읽지 못하면 None(4-3절 '어학 비교')."""
    if isinstance(x, float) and x.is_integer():
        x = int(x)  # 기준 값 700.0은 700으로 읽는다
    s = str(x).strip()
    if test == "OPIc":
        return OPIC.index(s) if s in OPIC else None
    if test == "IELTS":
        return float(s) if re.fullmatch(r"[0-9]+(\.[0-9]+)?", s) else None
    if test in INT_TESTS:
        return int(s) if re.fullmatch(r"[0-9]+", s) else None
    return None


def _compare(mine, passes):
    if mine is None:
        return "missing"
    return "pass" if passes(mine) else "fail"


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _bounds(v):
    """`min`·`max` 가운데 하나 이상이 있고 모두 숫자이며 `min` ≤ `max`다. 없는 쪽은 끝이 없다."""
    ends = [v[k] for k in ("min", "max") if v.get(k) is not None]
    return bool(ends) and all(map(_num, ends)) and ends == sorted(ends)


def _within(x, v):
    return (v.get("min") is None or x >= v["min"]) and (v.get("max") is None or x <= v["max"])


def _names(xs, allowed):
    return isinstance(xs, list) and bool(xs) and all(isinstance(x, str) and x in allowed for x in xs)
