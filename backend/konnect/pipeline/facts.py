"""AI 추출의 보낼 글 만들기와 답 읽기. 답은 DB notice_facts 모양(facts·apply_start·apply_end)으로 검사해 돌려준다.

틀린 칸은 버리지 않고 '모름'·빈 값으로 둔다. 모르는 조건 종류는 '해석 못 함'(unresolved)으로 둬 지원 가능으로 보이지 않게
한다. AI가 자주 좁게 읽는 조건(_too_narrow)도 '해석 못 함'으로 돌린다(다듬기 채점에서 공지를 숨긴 모양).
"""

import json
import re
from datetime import date, datetime
from pathlib import Path

from konnect.core.departments import DEPARTMENTS
from konnect.pipeline.common import CATEGORIES as RULE_CATEGORIES
from konnect.pipeline.mask import mask_line, text_ok

PROMPT = "facts-p12"  # 지시문 = prompts/<판>.md. 고치면 새 파일을 만든다. 새 판은 새 글에만 쓴다(10/31 사용자, ai.py)
PATCH_PROMPT = "facts-patch-p1"  # 이미 정리한 공지에 새 줄이 들어오면 바뀐 칸만 고친다(10/31 사용자). 정제 지시문 뒤에 붙인다
PATCH_KEYS = ("apply_start", "apply_end", "deadlines", "until_filled", "summary", "info", "fields", "conds",
              "nationality", "notice_type", "category")  # tasks는 AI가 다시 쓰지 않는다(10/31: 고친 할 일 문구가 바뀌고 빠졌다)
FIELDS = ("내용", "일시", "장소", "신청 방법", "선발 절차")  # 공지 요약 표 항목과 순서. 모집 분야·기타는 뺌(10/26 사용자)
# '다음 중 하나에 해당하는 자'처럼 목록을 여는 말. 뒤가 '해당·충족' 등으로 그 줄에서 끝나야 한다(11/5: '1개 이상의 학기를 이수',
# '가·나 중 하나를 선택하여 지원'이 묶음으로 잡혀 함께 꼭 맞아야 하는 조건이 확인 필요가 됐다: 12449·12524)
EITHER = re.compile(r"(?:(?:중|어느)\s*(?:하나|1\s*개)|(?:하나|1\s*개)\s*이상|하나\s*에\s*해당)"
                    r"(?=\s*(?:이상)?\s*(?:에|이|만)?\s*(?:해당|충족|만족)[^\n]{0,30}$|\s*[:：]?\s*$)", re.M)
EITHER_WINDOW = 300  # 묶음은 여는 말 뒤 이만큼(_bare 글자)까지
ITEM = re.compile(r"\s*(\([가-하]\)|\(\d{1,2}\)|[①-⑳]|[가-하][.)]|\d{1,2}[.)])")  # 줄 앞 항목 번호(가. 1) (1) ①)
LABEL_MAX = 15  # 칩용 짧은 말(label)의 글자 수 상한. 넘으면 버리고 화면은 원문 문구를 쓴다
FOREIGN = re.compile(r"[぀-ヿ一-鿿Ͱ-Ͽ]")  # AI가 섞는 일본어·한자·그리스 글자
FOREIGN_NOTE = "원문에 없는 한자·일본어 글자가 섞임"
LIMIT = 8000  # 보내는 글자 수 상한(본문 중앙값은 267자)
CATEGORIES = (*RULE_CATEGORIES, "한국어·문화", "화면에서 뺌")
NATIONALITY = ("any", "intl_only", "local_only", "모름")
NOTICE_TYPES = ("모집", "안내", "결과", "모름")
STATUSES = ("재학", "휴학", "졸업예정")
LANG_TESTS = {"TOEIC": 990, "TOEFL iBT": 120, "IELTS": 9, "TOEIC Speaking": 200, "OPIc": 0}
GRADE = re.compile(r"(?i:N[LMH]|I[LH]|IM[1-3]?|A[LMH]|Lv\.? ?[1-8])")  # OPIc·TOEIC Speaking 등급
NO_VALUE = {"course", "history", "unresolved", "none", "self", "always", "not_cond"}
WHEN = re.compile(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?")
SELF_WORDS = re.compile(r"거주|주소|연고|주민등록|가족|자녀|한부모|선원|북한\s*이탈|수급|차상위|가계\s*곤란|경제적|돌봄")  # 학생이 스스로 확인할 사정
OTHER_SCHOOLS = re.compile(r"원격대|사이버대|방송통신|학점은행|사관학교|경찰대|대학원대학|외국대학|전문학교")  # 국민대 학부생이 아닌 학교
SPOTS = re.compile(r"\[(?:전화|이메일|주민번호|학번)\]|\(\W*\)")  # 자리 표시와 그것을 뺀 뒤 남은 빈 괄호


def system(prompt=PROMPT):
    return (Path(__file__).with_name("prompts") / f"{prompt}.md").read_text(encoding="utf-8")


def user_text(rec, board, ask_category, others=()):
    """pipeline/ 기록 하나로 보낼 글. 틀 줄은 '본문:' 앞에만 둔다. others는 같은 공지로 묶인 다른 글 [(게시판 이름, 기록)]."""
    return full_text(rec, board, ask_category, others)[:LIMIT]


def full_text(rec, board, ask_category, others=()):
    """LIMIT로 자르기 전의 보낼 글. 이 길이가 LIMIT 안이면 AI가 글 전체를 읽었다. 묶음의 다른 글은 대표 글 뒤에 붙인다
    (10/25 사용자: 중복 공지는 합집합으로 보인다)."""
    lines =[f"게시판: {board}", f"제목: {rec['title'] or ''}", f"게시일: {rec['posted'] or '모름'}",
             f"분류: {rec['label'] or ''}", f"카테고리 정하기: {'예' if ask_category else '아니오'}", "본문:", rec["body"] or ""]
    for i, t in enumerate(rec["texts"], 1):
        if t["text"]:
            lines += [f"{'포스터' if t['kind'] == 'image' else '첨부'} {i} 글자:", t["text"]]
    for name, other in others:
        lines += [f"같은 공지를 함께 올린 다른 게시판 글({name}, 제목: {other['title'] or ''}):", other["body"] or ""]
        lines += [t["text"] for t in other["texts"] if t["text"]]
    return "\n".join(lines)


def read_reply(text, ask_category, rec, sent):
    """답 글자 → {facts, apply_start, apply_end, notes}. JSON이 없으면 ValueError."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    try:
        # 첫 JSON 객체만 읽는다(같은 답을 두 번 이어 쓰는 일이 있다)
        got = json.JSONDecoder(parse_constant=lambda _: None).raw_decode(text[text.index("{"):])[0]
    except (ValueError, RecursionError):
        got = None
    if not isinstance(got, dict):
        raise ValueError("답에서 JSON 객체를 읽지 못함")
    notes = []

    def take(key, check, default):
        value = check(got.get(key)) if key in got else _BAD
        if value is _BAD:
            notes.append(f"{key} 없음·모양 틀림")
            return default
        return value

    facts = {
        "summary": take("summary", _line, None), "info": take("info", _line, None),
        "fields": take("fields", _rows, []), "tasks": take("tasks", _tasks, []), "conds": take("conds", _conds, []),
        "nationality": take("nationality", lambda v: v if v in NATIONALITY else _BAD, "모름"),
        "notice_type": take("notice_type", lambda v: v if v in NOTICE_TYPES else _BAD, "모름"),
        # 마감 여럿(적재가 날마다 아직 안 지난 가장 빠른 것을 마감으로 쓴다)과 '채용 시 마감'(10/25 사용자). 옛 판 답에는 없다
        "deadlines": take("deadlines", _days, []) if "deadlines" in got else [],
        "until_filled": take("until_filled", lambda v: v if isinstance(v, bool) else _BAD, False) if "until_filled" in got else False,
    }
    if facts["nationality"] in ("local_only", "intl_only") and not re.search("외국|국적|내국|유학생", sent):
        facts["nationality"] = "모름"  # 국적 말이 없는 글을 국적으로 한정하면 공지가 숨는다
    if ask_category:
        facts["category"] = take("category", lambda v: v if v is None or v in CATEGORIES else _BAD, None)
        if facts["category"] == "화면에서 뺌" and rec.get("info_location") != "본문":
            facts["category"] = None  # 이미지·첨부를 못 본 채 화면에서 빼면 모집 글이 숨는다
    for c in list(facts["conds"]):
        if extra := _settle(c, rec.get("posted")):
            facts["conds"].append(extra)
    facts["conds"] = [c for c in facts["conds"] if c["type"] != "not_cond" and not (
        facts["nationality"] in ("local_only", "intl_only") and c["type"] == "unresolved"
        and re.search("국적|한국인|내국인|외국인|유학생", f"{c['label']} {c['text']}"))]  # 국적은 nationality 한 곳에(10/26: 184)
    if facts["notice_type"] == "안내" and facts["conds"] and any(re.search("신청|지원|접수", t["text"]) for t in facts["tasks"]):
        facts["notice_type"] = "모집"  # 제목의 '안내'만 보고 신청 공지를 안내로 둔다(10/26: 1099 현장실습)
    source, groups = _bare(sent), _either_groups(sent)
    for c in facts["conds"]:  # 지우면 조건이 사라져 지원 가능으로 보이니, 사람 확인으로 넘긴다
        if c["text"] and _bare(c["text"]) not in source:
            notes.append(f"조건 문구가 원문과 다름: {c['text'][:60]}")
        elif c["type"] in CHECKS and c["text"] and _in_either_group(c["text"], source, groups):
            # '아래 중 하나'로 묶인 조건을 AI가 나눠 뽑으면 하나만 맞는 학생이 숨는다(10/25 평가: 같은 판에서도 4번에 2번)
            notes.append(f"'중 하나' 묶음의 조건이라 확인 필요로 돌림: {c['text'][:60]}")
            c["type"], c["value"] = "unresolved", None
    if FOREIGN.search(json.dumps(facts, ensure_ascii=False)) and not FOREIGN.search(sent):
        notes.append(FOREIGN_NOTE)
    return {"facts": facts, "apply_start": take("apply_start", _when, None),
            "apply_end": take("apply_end", _when, None), "notes": notes}


def patch_text(sent, rec, new_lines):
    """바뀐 칸만 고칠 때 보내는 글: 지금 공지 글 전체, 지금 정리 결과, 앞서 정리할 때 없던 줄."""
    shown = {**rec["facts"], "apply_start": rec.get("apply_start"), "apply_end": rec.get("apply_end")}
    return "\n".join(["공지 글:", sent, "", "지금 정리 결과:", json.dumps(shown, ensure_ascii=False), "", "새로 생긴 줄:", *new_lines])


def read_patch(text, ask_category, rec, sent):
    """바뀐 칸만 쓴 답 → {facts, apply_start, apply_end, notes, keys, added}. keys는 바뀐 칸(요약 표는 "fields:항목")이고 없으면 [].
    added는 새로 생긴 할 일(new_tasks). 답의 칸은 read_reply와 같은 검사를 거친다. JSON이 없으면 ValueError."""
    clean = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    try:
        got = json.JSONDecoder(parse_constant=lambda _: None).raw_decode(clean[clean.index("{"):])[0]
    except (ValueError, RecursionError):
        got = None
    if not isinstance(got, dict):
        raise ValueError("답에서 JSON 객체를 읽지 못함")
    old, keys = rec["facts"], [k for k in PATCH_KEYS if k in got and (k != "category" or ask_category)]
    added = _tasks(got.get("new_tasks")) if "new_tasks" in got else []
    added = [] if added is _BAD else [t for t in added if t["text"] not in {x["text"] for x in old.get("tasks") or []}]
    out = {"facts": old, "apply_start": rec.get("apply_start"), "apply_end": rec.get("apply_end"), "notes": [], "keys": [],
           "added": added}
    if not keys:
        return out
    # 검사가 함께 보는 국적·종류·할 일은 바꾸지 않았으면 지금 값을 넣어 둔다(조건은 다시 넣으면 _settle이 겹쳐 더한다)
    keep = {k: old.get(k) for k in ("nationality", "notice_type", "tasks") if k not in keys}
    answer = read_reply(json.dumps(keep | {k: got[k] for k in keys}, ensure_ascii=False), ask_category, rec, sent)
    facts, changed = dict(old), []
    for k in keys:
        if k == "fields":
            rows = dict(answer["facts"]["fields"])
            facts["fields"] = [[n, rows.get(n, v)] for n, v in old.get("fields") or []] + [
                [n, rows[n]] for n in FIELDS if n in rows and n not in dict(old.get("fields") or [])]
            facts["fields"] = sorted(facts["fields"], key=lambda r: FIELDS.index(r[0]) if r[0] in FIELDS else len(FIELDS))
            changed += [f"fields:{n}" for n in rows]
        elif k in answer["facts"]:
            facts[k] = answer["facts"][k]
            changed.append(k)
        elif k in ("apply_start", "apply_end"):
            out[k] = answer[k]
            changed.append(k)
    # 글자 칸은 새로 쓴 낱말이 원문에 있을 때만 받는다(10/31: 메리츠증권 카드 설명에 원문에 없는 '5개'를 넣고 말만 바꿈)
    dropped, before = [], dict(old.get("fields") or [])
    for k in ("summary", "info"):
        if k in changed and not _grounded(facts[k], old.get(k), sent):
            facts[k] = old.get(k)
            changed.remove(k)
            dropped.append(k)
    for n, v in list(facts.get("fields") or []):
        if f"fields:{n}" in changed and not _grounded(v, before.get(n), sent):
            # 있던 칸이면 옛 값으로 되돌리고, 새로 채운 칸이면 뺀다
            facts["fields"] = [[m, before[m] if m == n else w] for m, w in facts["fields"] if m != n or n in before]
            changed.remove(f"fields:{n}")
            dropped.append(f"fields:{n}")
    notes = [n for n in answer["notes"] if not re.match(r"(\w+) 없음·모양 틀림", n) or n.split(" ")[0] in keys]
    out |= {"facts": facts, "keys": changed,
            "notes": notes + ([f"원문에 없는 말을 쓴 고침은 버림: {', '.join(dropped)}"] if dropped else [])}
    return out


JOSA = "을를이가은는의에와과도로만"
# 지시문이 쓰게 하는 말(장소 대신 쓰는 말, 카드 설명의 명사형 끝말)은 원문에 없어도 된다
STOCK = {"온라인", "지원", "방문", "우편", "접수", "지급", "제공", "선발", "진행", "모집", "운영", "채용", "신청", "안내", "참가", "대상"}


def _grounded(new, old, sent):
    """new에서 old에 없던 낱말이 모두 원문(sent)에 있는가. 한글 낱말은 끝의 조사 한 글자를 떼고도 본다."""
    source, had = _bare(sent), set(re.findall(r"[가-힣A-Za-z0-9]+", old or "")) | STOCK
    for w in re.findall(r"[가-힣A-Za-z0-9]+", new or ""):
        if w in had or w in source or (len(w) >= 3 and re.fullmatch(r"[가-힣]+", w) and w[-1] in JOSA and w[:-1] in source):
            continue
        return False
    return True


def ends(facts, apply_end):
    """마감 날짜들: deadlines와 apply_end의 날."""
    return {*(facts.get("deadlines") or []), *([apply_end[:10]] if apply_end else [])}


def moved_days(old, new):
    """마감이 바뀌었을 때 {옛 마감 날: 새 마감 날}. 수가 같으면 차례대로, 다르면 가장 늦은 날끼리."""
    gone, came = sorted(set(old) - set(new)), sorted(set(new) - set(old))
    if not gone or not came:
        return {}
    return dict(zip(gone, came)) if len(gone) == len(came) else {gone[-1]: came[-1]}


def move_tasks(tasks, moved, added=()):
    """준비할 일 가운데 옛 마감 날의 날짜를 새 마감 날로 옮기고, 새로 생긴 할 일(added)을 끝에 붙여 차례를 다시 매긴다."""
    tasks = [t | {"date": moved.get(t.get("date"), t.get("date"))} for t in tasks or []]
    tasks += [t for t in added if t["text"] not in {x["text"] for x in tasks}]
    return [t | {"ord": n} for n, t in enumerate(tasks, 1)]


def mask_facts(facts):
    """facts의 글자 칸을 가린다. 가린 뒤에도 보내기 직전 검사에 걸리는 글자는 비운다."""
    def line(t):
        t = _line(mask_line(t)) if t else t
        return t if t is None or text_ok(t) else None

    conds = [{**c, "text": line(c["text"]), "label": line(c.get("label"))} for c in facts["conds"]]
    for c in conds:
        if isinstance(c["value"], dict) and "majors" in c["value"]:
            majors = [m for m in map(line, c["value"]["majors"]) if m]
            c["value"] = {"majors": majors} if majors else "모름"
    tasks = [t | {"text": line(t["text"])} for t in facts["tasks"]]
    return facts | {k: line(facts[k]) for k in ("summary", "info")} | {
        "fields": [r for r in ([line(c) for c in row] for row in facts["fields"]) if all(r)],
        "tasks": [t | {"ord": n} for n, t in enumerate((t for t in tasks if t["text"]), 1)], "conds": conds}


_BAD = object()


def _line(v):
    if v is None:
        return None
    if not isinstance(v, str):
        return _BAD
    return " ".join(SPOTS.sub("", v).split()) or None


def _when(v):
    if isinstance(v, str) and v.endswith("T24:00"):
        v = v[:-5] + "23:59"  # '11/2 24시 마감'은 그날 끝이다(10/26: 다음 날 0시로 읽힘)
    try:
        return v if v is None or (isinstance(v, str) and WHEN.fullmatch(v) and datetime.fromisoformat(v)) else _BAD
    except ValueError:
        return _BAD


def _rows(v):
    if not isinstance(v, list):
        return _BAD
    # [["내용", 값, "일시", 값]]처럼 한 줄로 이어 쓴 답도 둘씩 짝짓는다(10/26: p11 답 2건)
    pairs = [row[i:i + 2] for row in v if isinstance(row, list) and len(row) % 2 == 0 for i in range(0, len(row), 2)]
    rows = [[_line(c) for c in row] for row in pairs if all(isinstance(c, str) for c in row)]
    names = {n.replace(" ", ""): n for n in FIELDS}  # '신청방법'도 '신청 방법'으로
    kept = {}
    for name, value in (r for r in rows if all(r)):
        name = names.get(name.replace(" ", ""))
        if name and name not in kept:  # 다섯 밖의 항목(대상·마감·주최 등)은 화면의 다른 칸과 겹쳐 버린다
            kept[name] = value
    return [[n, kept[n]] for n in FIELDS if n in kept]


def _in_either_group(text, source, groups):
    """조건 문구가 '중 하나에 해당하는 자' 같은 묶음 안(_either_groups)에서 시작하는가. source는 _bare를 거친 원문이다.
    '또는'만으로는 보지 않는다('재학생 또는 휴학생'처럼 한 조건 안에 흔하다)."""
    at = source.find(_bare(text))
    return at >= 0 and any(start <= at < end for start, end in groups)


def _either_groups(sent):
    """묶음마다 (시작, 끝)을 _bare 글자 위치로. 여는 말 뒤부터 EITHER_WINDOW자까지인데, 여는 줄이 '가.'처럼 항목 번호로
    시작하면 같은 모양의 다음 항목('나.')에서 끝난다(11/5: 12549 '가. … 중 하나' 아래 '나. 대상 학과'가 묶음으로 잡혔다)."""
    lines, groups = sent.split("\n"), []
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(_bare(line)))
    for i, line in enumerate(lines):
        if not (m := EITHER.search(line)):
            continue
        start = offsets[i] + len(_bare(line[:m.end()]))
        end, kind = start + EITHER_WINDOW, _item_kind(line)
        if kind:
            end = min(end, next((offsets[j] for j in range(i + 1, len(lines)) if _item_kind(lines[j]) == kind), end))
        groups.append((start, end))
    return groups


def _item_kind(line):
    """줄 앞 항목 번호의 모양('가.'·'나.'는 같은 '가.', '1)'·'2)'는 '1)'). 번호가 없으면 None."""
    m = ITEM.match(line)
    return m and re.sub(r"\d{1,2}", "1", re.sub("[가-하]", "가", m.group(1)))


def _bare(text):
    """글자와 숫자만 남긴다. 조건 문구가 원문을 옮긴 것인지 볼 때 띄어쓰기·문장부호·가린 자리 차이는 보지 않는다."""
    return re.sub(r"[\W_]+", "", SPOTS.sub("", text or ""))


def _days(v):
    """["YYYY-MM-DD", ...]. 날짜가 아닌 것은 버리고, 겹치지 않게 순서대로."""
    if not isinstance(v, list):
        return _BAD
    out = set()
    for d in v:
        try:
            if isinstance(d, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and date.fromisoformat(d):
                out.add(d)
        except ValueError:
            pass
    return sorted(out)


def _tasks(v):
    if not isinstance(v, list):
        return _BAD
    out = []
    for t in v:
        text = _line(t.get("text")) if isinstance(t, dict) else None
        if text and text is not _BAD:
            day = t.get("date")
            try:
                day = day if isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and date.fromisoformat(day) else None
            except ValueError:
                day = None
            out.append({"ord": len(out) + 1, "date": day, "text": text})
    return out


def _range(low, high):
    def check(v):
        if isinstance(v, dict):
            a, b = v.get("min"), v.get("max")
            if all(x is None or (type(x) is int and low <= x <= high) for x in (a, b)) and (a, b) != (None, None) \
                    and (a is None or b is None or a <= b):
                return {"min": a, "max": b}
        return None
    return check


def _one(key, low, high):
    return lambda v: {key: v[key]} if isinstance(v, dict) and type(v.get(key)) is int and low <= v[key] <= high else None


CHECKS = {
    "grade": _range(1, 6), "semesters": _range(0, 16), "admission_year": _range(1990, 2100),
    "credits": _one("min", 1, 30), "income": _one("max", 0, 10), "topik": _one("min", 1, 6),
    "major": lambda v: {"majors": [m.strip() for m in v["majors"]]} if isinstance(v, dict) and isinstance(
        v.get("majors"), list) and v["majors"] and all(isinstance(m, str) and m.strip() for m in v["majors"]) else None,
    # exclude: 원문이 분명히 뺀 학적(10/26: '졸업심사대상자 신청 불가'). 판정이 졸업예정을 재학으로 넘기지 않게 한다
    "status": lambda v: {"allowed": list(dict.fromkeys(v["allowed"])),
                         **({"exclude": ["졸업예정"]} if "졸업예정" in (v.get("exclude") or []) else {}),
                         **({"ask": ["휴학"]} if "휴학" in (v.get("ask") or []) else {})} if isinstance(v, dict) and isinstance(
        v.get("allowed"), list) and v["allowed"] and all(s in STATUSES for s in v["allowed"]) else None,
    "gpa": lambda v: {"min": v["min"], "scope": v["scope"]} if isinstance(v, dict) and type(v.get("min")) in (int, float)
    and 0 < v["min"] <= 4.5 and v.get("scope") in ("cumulative", "last") else None,
    "graduation": lambda v: {"by": v["by"]} if isinstance(v, dict) and "by" in v and (
        v["by"] is None or isinstance(v["by"], str) and re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", v["by"])) else None,
    "lang": lambda v: {"tests": v["tests"]} if isinstance(v, dict) and isinstance(v.get("tests"), dict) and v["tests"]
    and all(n in LANG_TESTS and (type(s) in (int, float) and 0 < s <= LANG_TESTS[n] or n in ("TOEIC Speaking", "OPIc")
            and isinstance(s, str) and GRADE.fullmatch(s.strip())) for n, s in v["tests"].items()) else None,
}


def _conds(v):
    if not isinstance(v, list):
        return _BAD
    out = []
    for c in v:
        kind = c.get("type") if isinstance(c, dict) else None
        text = c.get("text") if isinstance(c, dict) and isinstance(c.get("text"), str) else None
        if kind == "not_cond":
            continue  # 선발 방식·인원·제출 규칙처럼 지원 자격이 아닌 문장
        if kind not in CHECKS and kind not in NO_VALUE:
            kind = "unresolved"
        value = None if kind in NO_VALUE else c.get("value")
        if kind in CHECKS and value != "모름":
            value = CHECKS[kind](value) or "모름"
        if _too_narrow(kind, text or "", value):
            kind, value = "unresolved", None
        label = _line(c.get("label")) if isinstance(c.get("label"), str) else None
        if not label or len(label) > LABEL_MAX:
            # 짧은 말이 없거나 길면 원문 문구의 괄호 앞을 쓰고, 그것도 길면 잘라 '…'을 붙인다. 원문 문구는 칩을 누르면 보인다
            # (10/25: 짧은 말이 빠진 조건이 100자 넘는 칩으로 보였음)
            head = (text or "").split("(")[0].strip(" ,.·:") or None
            label = head if not head or len(head) <= LABEL_MAX else head[:LABEL_MAX - 1].rstrip() + "…"
        out.append({"type": kind, "text": text, "label": label, "value": value})
    return out


def _too_narrow(kind, text, value):
    """AI가 지시문을 어기고 좁게 읽어 공지를 숨긴 모양(다듬기 채점에서 찾음). '해석 못 함'은 늘 확인 필요라 숨지 않는다."""
    return (
        kind == "admission_year" and "졸업" in text and not re.search("입학|학번", text)  # 졸업 시기를 입학년도로
        or kind == "major" and isinstance(value, dict) and any("무관" in m for m in value["majors"])  # '전공 무관'
        or kind == "major" and re.search("별도|제외", text)  # 빼는 학과를 대상 학과로
        or kind == "status" and re.search(r"졸업자|졸업\(예정\)|제외|선발 후", text)  # 졸업자도 받음·빼는 학적·선발 뒤 의무
        or kind == "lang" and isinstance(value, dict) and isinstance(value["tests"].get("TOEIC Speaking"), str) and "점" in text
        or kind == "grade" and re.search("되는|예정|기준", text)  # 다음 학기 기준 학년(가을 글의 다음 해 1학기 기준은 _settle이 바로잡는다)
        or kind in ("grade", "major") and re.search("관심|추천|권장|환영", text)  # 권하는 문장
        or kind == "gpa" and isinstance(value, dict) and value["scope"] == "cumulative"
        and re.search(r"\d{4}\s*년\s*\d\s*학기|직전|최근|지난\s*학기", text) and not re.search(r"누계|전체\s*학기|총\s*평", text)  # 한 학기 평점을 누적으로
        or kind == "always" and re.search("졸업|대졸", text)  # 졸업 조건은 재학생에게 늘 맞지 않는다
    )


def _settle(c, posted):
    """AI가 p11 규칙을 자주 놓치는 모양을 규칙으로 바로잡는다(10/26 장학·취업 검토). 조건이 아닌 문장은 not_cond로 바꿔 뺀다."""
    text = c["text"] or ""
    if re.search(r"환영|우대|관심\s*(있|이\s*있)", text):
        c["type"] = "not_cond"  # 권하는 문장은 자격이 아니다('휴학생·졸업(예정)생 환영'이 학적 조건이 되면 재학생이 숨는다)
    elif c["type"] == "lang" and c["value"] == "모름":
        c["type"], c["value"] = "self", None  # 점수 없는 어학('영어로 활동')은 스스로 확인한다(10/26: 184 글로벌 버디)
    elif c["type"] in ("status", "unresolved") and re.search("재학", text) and re.search("휴학", text) \
            and re.search(r"졸업\s*(생|자)", text) and not re.search("제외|불가", text):
        c["type"] = "not_cond"  # '재학생, 휴학생, 졸업생'은 판정받는 학적을 모두 받는다
    elif c["type"] in ("grade", "unresolved") and (grade := _next_year(text, posted)):
        c["type"], c["value"] = "grade", grade
    elif c["type"] in ("grade", "unresolved") and (m := re.search(r"([1-9])\s*[~-]\s*([1-9])\s*차", text)):
        c["type"], c["value"] = "semesters", {"min": int(m[1]) - 1, "max": int(m[2]) - 1}  # '3~7차 학기'는 마친 학기 2~6(10/26: 22)
    elif c["type"] in ("grade", "unresolved") and (m := re.search(r"([1-9])\s*차\s*학기\s*이상", text)):
        c["type"], c["value"] = "semesters", {"min": int(m[1]) - 1, "max": None}
    elif c["type"] in ("grade", "unresolved") and (m := re.search(r"([1-6])\s*학년\s*([12])\s*학기\s*이상", text)):
        c["type"], c["value"] = "semesters", {"min": 2 * (int(m[1]) - 1) + int(m[2]) - 1, "max": None}  # 마친 학기
    elif c["type"] in ("self", "unresolved") and re.search(r"재학생[^./]{0,10}(제외|불가)", text) and not re.search(r"휴학생[^./]{0,10}(제외|불가)", text):
        # 나이와 '재학생 제외'를 한 직접 확인으로 묶으면 재학생에게 지원 가능으로 보인다. 학적 조건을 따로 더한다(10/26: 1051)
        return {"type": "status", "text": text, "label": "재학생 제외", "value": {"allowed": ["휴학"]}}
    elif c["type"] == "unresolved" and (re.search(r"수료|졸업\s*유예|졸업\s*심사|초과\s*학기", text) and not re.search("재학|휴학", text)
                                        or re.search(r"군\s*휴학", text)):
        c["type"] = "self"  # 수료·졸업유예·초과학기생을 빼는 조건은 재학생에게 해당하지 않아 스스로 확인한다(10/26: 1099)
    elif c["type"] == "unresolved" and (SELF_WORDS.search(text) or re.search(r"재학\s*예정", text)):  # 거주지·가족·경제 사정, 다음 학기 재학 예정은 직접 확인
        c["type"] = "self"
    elif c["type"] == "unresolved" and re.search(r"활용|능력|역량|경험|정년", text):
        c["type"] = "self"  # 능력·경험·정년은 학생이 스스로 안다
    elif c["type"] == "unresolved" and re.search(r"(국민대(학교)?|본교)\s*(학부\s*)?(재학생|학생|학부생)", text) \
            and not re.search(r"국민대(학교)?\s*외|제외|불가|\d\s*학년|학기|학과|전공|평점|성적", text):
        c["type"] = "always"  # '국민대학교 재학생·교직원·동문'(10/26: 183)
    elif c["type"] == "unresolved" and re.search(r"대학생|대학\s*재학생|대학\(원\)생", text) \
            and not re.search(r"졸업|외국|유학|\d\s*학년|학과|전공|제외|불가|거주|컨소시엄|참여\s*(대학|학과)", text):
        c["type"] = "always"  # '청소년, 대학생'처럼 대학생 누구나(10/26: 185)
    elif c["type"] == "unresolved" and re.search("불가|제외", text) \
            and not re.search(r"재학|휴학|졸업|학년|학기|학과|학부|전공|대학|국적|외국인|유학생", text):
        c["type"] = "self"  # '경진대회 참가 팀 학생은 지원 불가'처럼 본인 이력으로 빼는 조건(10/26: 1072)
    elif c["type"] == "unresolved" and OTHER_SCHOOLS.search(text) and not re.search("휴학|졸업|초과|재학", text):
        c["type"] = "always"  # '원격대학·학점은행제 제외'는 국민대 학부생에게 늘 맞는다
    elif c["type"] == "course" and not re.search("대학원|학부|학사", text):
        # '대학 재학생'은 과정 한정이 아니다. 다만 '공과대학 소속 재학생'은 학과 조건이다(10/26: 1072)
        names = [n for n in [*DEPARTMENTS, *(d for ds in DEPARTMENTS.values() for d in ds)] if n in text]
        c["type"], c["value"] = ("major", {"majors": names}) if names else ("always", None)


def _next_year(text, posted):
    """2학기(8월~다음 2월)에 올라온 '2027년 1학기 기준 2·3·4학년'·'3학년 1학기에 등록예정'의 지금 학년. 아니면 None."""
    month = int(posted[5:7]) if posted else 0
    if not (month >= 8 or 1 <= month <= 2) or not re.search(r"1\s*학기", text) \
            or not re.search(r"기준|되는|진학\s*예정|등록\s*예정", text):
        return None
    span = "".join(re.findall(r"[1-6](?:\s*[·,~-]\s*[1-6])*\s*학년", text))
    nums = [int(n) for n in re.findall("[1-6]", span)]
    if not nums or min(nums) < 2:
        return None
    return {"min": None if re.search(r"학년\s*이하", text) else min(nums) - 1,
            "max": None if re.search(r"학년\s*이상", text) else max(nums) - 1}
