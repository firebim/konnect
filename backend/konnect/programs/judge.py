"""지원 판정(programs 명세 4-3절). DB를 읽지 않는 함수만 둔다.

조건은 collect가 준 `{"type", "text", "value"}`, 내 정보는 account `GET /api/me`(account 6-5절) 모양이다.
조건 하나의 상태는 "pass"(충족)·"fail"(미충족)·"missing"(정보 없음)·"unknown"(확인 필요)·"self"(학생이 직접 확인,
판정을 막지 않음)이다.
"""

import re

from konnect.core import clock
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
# 칩의 색(4-3절 표의 `tone`). 표에 없는 종류와 덧붙는 조건은 "any"다.
TONES = {"gpa": "gpa", "credits": "gpa", "semesters": "sem", "grade": "sem", "admission_year": "sem"}
TONES |= {"major": "major", "lang": "lang", "topik": "lang"}
UNKNOWN_TIP = "내 정보로는 판단할 수 없어 직접 확인이 필요해요"
SELF_TIP = "본인이 해당하는지 직접 확인해 주세요"
STUDENT_TIP = "국민대 학부 재학생은 해당돼요"  # always와 과정 '학부'의 충족 설명
NO_CONDS = "지원 자격 확인 필요"
# 원문 문구가 빈 조건(가리기에 걸린 것 등)의 칩 글자. 확인 필요 칩은 NO_CONDS다(2026-10-19 사용자 정함).
NAMES = {"semesters": "이수 학기", "grade": "학년", "status": "학적", "major": "전공", "income": "소득분위"}
NAMES |= {"credits": "이수 학점", "admission_year": "입학년도", "none": "누구나", "graduation": "졸업 시기"}
NAMES |= {"self": "직접 확인할 자격", "always": "재학생", "course": "대상 과정"}
# 정보 없음일 때 묻는 칸(`GET /api/me` 칸 이름)과 질문 문장(4-3절 표). 어학 문장은 요구 시험으로 만든다.
ASKS = {
    "major": ("department", "학과 정보를 입력해 주시면 확인할 수 있어요"),
    "admission_year": ("adm_year", "입학년도를 알려주시면 판단할 수 있어요"),
    "gpa": ("gpa", "평균 학점을 알려주시면 판단할 수 있어요"),
    "credits": ("credits", "직전 학기 이수학점을 알려주시면 판단할 수 있어요"),
    "lang": ("langs", None),
    "topik": ("topik", "TOPIK 성적 갖고 계신가요?"),
    "income": ("income", "소득분위를 알려주시면 판단할 수 있어요"),
}


def needs_original(info_location, files):
    """원문 확인 필요(4-3절). `files`는 그 공지의 `notice_files` 줄(`status`, `has_text`)이다."""
    return info_location in ("이미지만", "첨부만") and not any(f["status"] == "받음" and f["has_text"] for f in files)


def original_blocked(info_location, files):
    """원문 확인 필요의 까닭이 학교 파일 서버의 robots.txt(collect 4-3절 '허가 필요')인지. 화면이 '학교 정책상'이라고 쓴다."""
    return needs_original(info_location, files) and any(f["status"] == "허가 필요" for f in files)


def judge(facts, me, original, info_location=None):
    """판정("ok"·"no"·"need_info"·"check"·"no_conds"·"guide"·"applies")과 줄 [(조건, 상태)]. `facts`는 `notice_facts.facts`(줄이 없으면
    None), `original`은 `needs_original`의 값, `info_location`은 `notices.info_location`이다.

    결정 2026-10-24-fewer-check-verdicts: '안내' 공지는 판정하지 않고("guide", 줄 없음), 본문을 AI가 다 읽었는데 조건이 없는
    공지는 '공지에 지원 조건 없음'("no_conds")이다. 조건이 아닌 문장(`not_cond`)은 줄로 두지 않는다.
    결정 2026-10-25-guide-notice-not-eligible: 다만 '안내' 공지가 정한 대상이 아닌 학생에게는 "no"와 걸린(미충족) 줄만 돌려준다.
    조건을 모두 충족하면 '나에게 해당'("applies")이다(10/25 사용자).

    줄 순서는 자동 유학생 여부(`nationality`) → collect가 준 조건 → 덧붙는 '원문 확인 필요'(`needs_original`)·
    '지원 자격 확인 필요'(`no_conds`)다. 줄의 상태는 동의 규칙의 빈 값을 쓴 것이고, 판정만 동의 규칙을 더 쓴다.
    """
    guide = facts is not None and facts.get("notice_type") == "안내"
    agreed = me["consents"]["opt_info"]
    if not agreed:
        me = {**me, "student": {**me["student"], **OPT_BLANK}}  # 값과 관계없이 빈 값으로 본다
    rows = []
    if facts is not None:  # facts가 없으면 국적 조건을 두지 않는다(2026-10-19 사용자 정함)
        nationality = facts.get("nationality")
        rows.append(({"type": "nationality", "value": nationality}, nationality_state(nationality, me)))
    conds = [c for c in (facts or {}).get("conds") or [] if not (isinstance(c, dict) and c.get("type") == "not_cond")]
    rows += [(c, cond_state(c, me)) for c in conds]
    if original:
        rows.append(({"type": "needs_original"}, "unknown"))  # unresolved가 있어도 더한다(DIFF-252)
    # 본문을 다 읽었는데 조건이 없으면 '공지에 지원 조건 없음'. 이미지·첨부에 기대거나 다 읽지 못한 글은 지금처럼(DIFF-253)
    read_all = facts is not None and info_location == "본문" and facts.get("read_all") is True and not original
    if not conds and not read_all:
        rows.append(({"type": "no_conds"}, "unknown"))  # DIFF-253
    if guide:  # 안내 공지: 대상이 아니면 걸린 조건만, 조건을 모두 충족하면 '나에게 해당', 아니면 판정 줄이 없다
        fails = [(c, s) for c, s in rows if s == "fail"]
        if fails:
            return "no", fails
        return ("applies", rows) if conds and all(s == "pass" for _, s in rows) else ("guide", [])
    # 내 칸을 실제로 쓰는 조건만 빈 값에서 missing이 된다. 유학생 어학 같은 것은 그 앞에서 unknown이다.
    if not agreed and any(s == "missing" and c["type"] in OPT_TYPES for c, s in rows):
        return "need_info", rows  # 다른 조건이 미충족이어도(DIFF-259)
    states = {s for _, s in rows}
    verdict = next((v for s, v in VERDICTS if s in states), "ok")
    return ("no_conds" if verdict == "ok" and not conds else verdict), rows


def explain(verdict, rows, me):
    """`judge()`의 판정과 줄로 6-3절의 `reason`·`conds`(칩)·`asks`(질문 문장)를 만든다(4-3절 '칩 설명과 질문 문장').

    `me`는 judge()에 넘긴 그대로다. 동의하지 않아 빈 값으로 본 칸은 줄의 상태가 이미 정보 없음이라 값을 읽지 않는다.
    """
    conds = [chip for c, s in rows if (chip := _chip(c, s, me))]
    reason = next((c["tip"] for c in conds if c["state"] == "fail"), None) if verdict == "no" else None
    asks = {}
    for c, s in rows:
        if s == "missing" and c["type"] in ASKS:  # 이수 학기·학년·학적은 재학생 필수 칸이라 표에 없다
            field, text = ASKS[c["type"]]
            asks.setdefault(field, text or f"{'이나 '.join(list(c['value']['tests'])[:2])} 성적 갖고 계신가요?")
    return {"reason": reason, "conds": conds, "asks": [{"field": f, "text": t} for f, t in asks.items()]}


def alt(program, verdict, judged):
    """이 프로그램(`program`)의 대신 지원할 프로그램(4-6절). `judged`는 4-2절로 보이는 프로그램마다 (프로그램, 판정, 줄)이고
    프로그램은 6-2절 줄처럼 `id`·`category`·`apply_end`·`closed`를 가진다. 지원 불가가 아니거나 고를 것이 없으면 None이다."""
    if verdict != "no":
        return None
    # 마감이 지난 것(6-2절 목록에는 담은 것이 섞인다)과 이 프로그램(따로 판정했을 수 있다, 4-4절)은 뺀다
    ok = [(p, rows) for p, v, rows in judged if v == "ok" and not p["closed"] and p["id"] != program["id"]]
    category = program["category"]
    # 카테고리를 못 정한 것(None)끼리는 같은 카테고리로 보지 않는다(AI가 정함)
    same = [p for p, _ in ok if category is not None and p["category"] == category]
    # 기본 조건 하나만: 자동 유학생 여부를 빼고 status나 none 하나(DIFF-292). 지원 가능이면 덧붙는 조건이 없다
    basic = [p for p, rows in ok if [c["type"] for c, _ in rows if c["type"] != "nationality"] in (["status"], ["none"])]
    return min(same or basic, key=_deadline, default=None)


def _deadline(program):
    """마감순 열쇠. 시각이 없는 마감은 그날 끝, 마감을 모르는 것은 가장 늦다(DIFF-261).
    마감이 같으면 식별자 순이라 목록 순서와 관계없이 같은 것을 고른다."""
    end = program["apply_end"]
    return ("~" if end is None else end if "T" in end else end + "T24:00"), program["id"]


def gain(judged):
    """입력하면 판정되는 건수(4-7절) `{"by_field", "unknown_total"}`. `judged`는 alt()와 같다.

    미충족은 줄의 상태로 본다. 줄은 동의 규칙의 판정(정보 입력 필요)을 쓰기 전이고 빈 값으로 본 칸은 정보 없음이다.
    유학생의 학점 3.0 이상·어학과 내국인의 TOPIK은 줄에서 이미 확인 필요라 세지 않는다.
    """
    by_field = {field: 0 for field, _ in ASKS.values()}
    total = 0
    for p, _, rows in judged:
        if p["closed"] or any(s == "fail" for _, s in rows):
            continue  # 마감이 지난 것(4-2절)과 다른 조건으로 이미 지원 불가인 것(DIFF-293)
        fields = {ASKS[c["type"]][0] for c, s in rows if s == "missing" and c["type"] in ASKS}
        for field in fields:
            by_field[field] += 1
        total += bool(fields & OPT_BLANK.keys())  # [선택] 지원 조건 판단용 정보 다섯 칸
    return {"by_field": by_field, "unknown_total": total}


def _chip(cond, state, me):
    """조건 하나의 칩. 칩 글자는 4-3절 표에 따로 적은 것(값을 읽은 학점·어학·TOPIK, 국적, 덧붙는 조건) 말고는
    원문 문구다. 칩을 두지 않는 자동 유학생 여부 충족은 None이다."""
    c, s = cond if isinstance(cond, dict) else {}, me["student"]
    kind, v, text = c.get("type"), c.get("value"), c.get("text")
    # AI가 준 칩용 짧은 말(collect `label`)이 있으면 그것을 쓰고 원문 문구는 설명에 남긴다(10/25 사용자: 칩이 너무 길다)
    short = c.get("label").strip() if isinstance(c.get("label"), str) and c.get("label").strip() else None
    label = short or text or (NO_CONDS if state == "unknown" else NAMES.get(kind))
    tip = {"missing": "입력하지 않음", "unknown": UNKNOWN_TIP, "self": SELF_TIP}.get(state)
    match kind:
        case "nationality" if state == "fail":
            label = "내국인 재학생 대상" if s["is_intl"] else "외국인 유학생 대상"
            tip = f"{'유학생' if s['is_intl'] else '내국인'} · {label}"
        case "nationality" if state == "unknown":
            label = "유학생 지원 여부 확인 필요"  # DIFF-254
        case "nationality" if s["is_intl"] and v == "intl_only":
            label, tip = "유학생 지원 가능", "유학생"
        case "nationality":
            return None  # 그 밖의 충족은 칩을 두지 않는다
        case "status" if state == "unknown" and isinstance(v, dict) and "휴학" in (v.get("ask") or []):
            tip = "휴학생도 지원할 수 있는지 공지에 없어요. 담당자에게 문의해 주세요"  # 10/26 사용자
        case "needs_original":
            label, tip = "원문 확인 필요", "포스터나 첨부에만 있어 읽지 못했어요. 공지 원문에서 확인해 주세요"
        case "no_conds":
            label = NO_CONDS
        case "gpa" if isinstance(v, dict) and _num(v.get("min")) and v.get("scope") == "cumulative":
            m = v["min"]
            label = f"학점 {m:.1f} 이상" if m % 1 == 0 else f"학점 {m} 이상"
            if state == "unknown":
                tip = "유학생 학점 기준은 별도 확인이 필요해요"  # 3.0 이상 기준(PLAN-408)
        case "topik" if isinstance(v, dict) and _num(v.get("min")):
            label = f"TOPIK {v['min']}급 이상"
        case "lang" if isinstance(v, dict) and isinstance(v.get("tests"), dict) and v["tests"] and all(
            _score(t, x) is not None for t, x in v["tests"].items()
        ):
            label, tip = _lang_chip(v["tests"], state, s)
    if tip is None:  # 충족·미충족. 미충족 설명에는 원문 문구가 이미 들어 있다
        tip = _tip(kind, v, text, state, me)
    elif short and label == short and text:  # 고정 설명(확인 필요·직접 확인·입력하지 않음) 앞에 원문 문구
        tip = f"{text} · {tip}"
    return {"label": label, "state": state, "tone": TONES.get(kind, "any"), "tip": tip}


def _tip(kind, v, text, state, me):
    """충족은 내 값, 미충족은 '{내 값} · {모자란 것}'(4-3절 '설명')."""
    s = me["student"]
    target = f"{text} 대상" if text else "대상이 아니에요"  # 원문 문구가 비면(2026-10-19 사용자 정함)
    match kind:
        case "none":
            return "누구나 지원할 수 있어요"
        case "always" | "course":  # 충족만 있다
            return STUDENT_TIP
        case "semesters":
            x = s["semesters_done"]
            have = f"나의 이수 학기 {x}학기"
            # 위 한도를 넘으면 '{원문 문구} 대상'(DIFF-294)
            gap = f"{v['min'] - x}학기 부족" if v.get("min") is not None and x < v["min"] else target
        case "gpa":
            x = float(s["gpa"])  # DB 학점은 Decimal이다(S18)
            have, gap = f"내 학점 {x:.2f}", f"{v['min'] - x:.2f} 부족"
        case "grade":
            have, gap = f"나의 학년 {s['grade']}학년", target
        case "status":
            have, gap = f"학적 {s['academic_status']}", target
        case "major":
            have, gap = f"나의 학과 {me['department']}", "대상 학과가 아니에요"
        case "income":
            have, gap = f"소득 {s['income']}분위", target
        case "credits":
            have, gap = f"직전 학기 {s['credits']}학점", f"{v['min'] - s['credits']}학점 부족"
        case "admission_year":
            have, gap = f"{s['adm_year']}학년도 입학", target
        case "topik":
            have, gap = f"내 TOPIK {s['topik']}급", f"TOPIK {v['min']}급 이상 필요"
        case "graduation":
            y, m = divmod(_graduate_month(s) - 1, 12)
            have, gap = f"나의 졸업 예정 {y}년 {m + 1}월({GRADUATE_AFTER}학기 기준)", target
    return have if state == "pass" else f"{have} · {gap}"


def _lang_chip(tests, state, s):
    """어학 칩 글자와 설명. 기준 값은 모두 읽을 수 있다."""
    need = {t: f"{t} {_shown(t, x)} 이상" for t, x in tests.items()}
    first = next(iter(need.values()))
    # 가진 요구 시험(읽을 수 있는 점수만), 요구 순서대로
    mine = {t: x for t in tests if t in s["langs"] and (x := _score(t, s["langs"][t])) is not None}
    if state == "pass":
        t = next(t for t in mine if mine[t] >= _score(t, tests[t]))
        return need[t], f"내 {t} {s['langs'][t]}"
    if state == "fail":
        t = next(iter(mine))  # 가진 요구 시험 가운데 첫 것(2026-10-19 사용자 정함, 시안은 요구 시험 목록)
        return first, f"내 {t} {s['langs'][t]} · {need[t]} 필요"
    if state == "missing":
        return first, "입력하지 않음"
    if s["is_intl"]:
        return first, "유학생 어학 기준은 별도 확인이 필요해요"  # PLAN-408
    return first, " / ".join(need.values())  # 가진 요구 시험이 없는 확인 필요


def _shown(test, x):
    """기준 값을 칩에 적는 모양. IELTS는 소수 한 자리, OPIc은 등급 이름, 그 밖은 정수."""
    n = _score(test, x)
    return f"{n:.1f}" if test == "IELTS" else OPIC[n] if test == "OPIc" else str(n)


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
    if kind in ("none", "always"):
        return "pass"  # always: 국민대 학부 재학생이면 늘 맞음
    if kind == "self":
        return "self"
    if kind == "course":  # 재학생은 모두 학부생이다. 대학원만 받는 공지는 AI가 잘못 읽어도 숨지 않게 확인 필요
        # '대학원생 신청불가'처럼 대학원생을 빼는 말은 대학원 과정 조건이 아니다(11/5: 12574)
        text = re.sub(r"대학원생?\s*(?:은|는)?\s*(?:신청|지원|참여)?\s*(?:불가능?|제외)", "", cond.get("text") or "")
        return "pass" if re.search("학부|학사", text) and "대학원" not in text else "unknown"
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
            ok, out = v["allowed"], v.get("exclude") or []  # exclude: 원문이 분명히 뺀 학적(10/26 사용자: '졸업심사대상자 신청 불가')
            if s["academic_status"] in (v.get("ask") or []):
                return "unknown"  # ask: 원문이 받는지 빼는지 말하지 않은 학적. '재학생'만 쓴 공지의 휴학생은 담당자 문의(10/26 사용자)
            return _compare(s["academic_status"], lambda x: x not in out and (x in ok or (x == "졸업예정" and "재학" in ok)))
        # 단과대학 이름('경영대학', 'KIBS')은 소속 학과 전체로 본다(10/26 사용자). 학과 목록 밖 이름이 있으면 확인 필요(DIFF-256)
        case "major" if _names(majors := _departments(v.get("majors")), DEPARTMENT_NAMES):
            return _compare(me["department"], lambda x: x in majors)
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
        case "graduation" if v.get("by") is None or re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", str(v["by"])):
            return _graduation(v["by"], s)
        case _:
            return "unknown"


GRADUATE_AFTER = 8  # 졸업 시기 조건은 8학기에 졸업한다고 본다(10/25 사용자)


def _graduation(by, s):
    """졸업 시기 조건(10/25 사용자). by는 "YYYY-MM"(그 달까지 졸업·졸업예정) 또는 None(날짜 없는 '대졸'·'학사 졸업자').
    졸업 예정 달이 by 안이면 충족, 6개월 넘게 늦으면 미충족, 그 사이는 조기졸업이 있을 수 있어 확인 필요다."""
    if (graduate := _graduate_month(s)) is None:
        return "unknown"
    limit = _term_end() if by is None else int(by[:4]) * 12 + int(by[5:])
    if graduate <= limit:
        return "pass" if by else "unknown"  # 날짜 없는 '대졸'은 이번 학기에 졸업해도 받는지 공지마다 달라 직접 확인
    return "unknown" if graduate - limit <= 6 else "fail"


def _term_end():
    """이번 학기가 끝나는 달(연도×12+달). 3~8월은 1학기(8월에 끝남), 9~2월은 2학기(2월에 끝남)."""
    today = clock.today()
    year = today.year - (today.month <= 2)
    return year * 12 + 8 if 3 <= today.month <= 8 else (year + 1) * 12 + 2


def _graduate_month(s):
    """8학기에 졸업한다고 본 졸업 예정 달(연도×12+달). 휴학이면 다음 학기부터 다닌다. 마친 학기를 모르면 None."""
    done = s["semesters_done"]
    if not isinstance(done, int):
        return None
    end = _term_end() + (6 if s["academic_status"] == "휴학" else 0)
    left = 0 if s["academic_status"] == "졸업예정" else max(0, GRADUATE_AFTER - (done + 1))
    return end + 6 * left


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


def _departments(xs):
    """학과 이름 목록에서 단과대학 이름을 그 소속 학과들로 바꾼다. 목록이 아니면 그대로 둔다."""
    if not isinstance(xs, list):
        return xs
    return [d for x in xs for d in (DEPARTMENTS[x] if isinstance(x, str) and x in DEPARTMENTS else [x])]


def _names(xs, allowed):
    return isinstance(xs, list) and bool(xs) and all(isinstance(x, str) and x in allowed for x in xs)
