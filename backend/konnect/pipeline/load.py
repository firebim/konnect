"""⑦ DB 적재. 사람이 승인한 공지를 백엔드가 읽는 표 넷(boards, notices, notice_facts, notice_files)에 넣는다.

(게시판, 글번호)로 찾아 덮어써 공지 id가 바뀌지 않는다(담기·리뷰가 id를 가리킨다). 중복 묶음의 다른 글은 rep_id로 대표를
가리키게 넣어 화면에는 대표만 보인다. 빼기(X)로 정한 글이 이미 있으면 지우지 않고 '화면에서 뺌'으로 숨긴다. 담당 부서 칸은
비울 수 없어 게시판 이름을 넣고, 연락처는 공지 요약 표 끝에 '연락처' 줄로 붙인다. 요약 표는 5항목을 늘 같은 순서로 보인다.
제목·원문 주소가 없는 글(목록 API가 500을 낸다)과 로그인·오류 화면이 저장된 글은 넣지 않는다(옛 적재에서 가져옴).
"""

import hashlib
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from konnect.core.tables.notices import boards as t_boards
from konnect.core.tables.notices import notice_facts, notice_files, notices
from konnect.pipeline import dedup
from konnect.pipeline.crawler import WINDOW_DAYS
from konnect.pipeline.common import load_boards, shown_title
from konnect.pipeline.extract import OUT
from konnect.pipeline.facts import FIELDS, LIMIT, full_text, move_tasks
from konnect.pipeline.mask import mask_line


def load(data_dir, database_url):
    """{loaded, facts, hidden, skipped: ["게시판/글: 이유"], fixed, stale_fixes}."""
    data_dir, got = Path(data_dir), {"loaded": 0, "facts": 0, "hidden": 0, "skipped": [], "fixed": 0, "stale_fixes": []}
    fixes = _fixes(data_dir)
    recs = {}
    for path in (data_dir / OUT).glob("*/*.json"):
        rec = json.loads(path.read_text(encoding="utf-8"))
        recs[f"{rec['key']}/{rec['folder']}"] = rec
    decision = {rid: (r.get("review") or {}).get("decision") for rid, r in recs.items()}
    unfit = set()
    for rid, r in recs.items():
        if why := _unfit(r, data_dir / "raw" / r["key"] / r["folder"]):
            decision[rid] = None
            unfit.add(rid)
            got["skipped"].append(f"{rid}: {why}")
    reps = [rid for rid, r in recs.items() if r.get("rep", rid) == rid and decision[rid] == "approved"]
    # 묶음의 다른 글도 넣으면 안 되는 글(30일 넘음 등)은 뺀다. 대표만 걸러 지운 글이 실행마다 다시 들어왔다(10/26)
    members = [rid for rid, r in recs.items() if r.get("rep", rid) != rid and r.get("rep") in reps and rid not in unfit]
    rejected = [rid for rid in recs if decision[rid] == "rejected"]
    names = {b["key"]: b for b in load_boards()}
    groups = dedup.members(recs)
    engine = sa.create_engine(database_url)
    with engine.begin() as conn:
        for b in names.values():
            row = {k: b[k] for k in ("key", "name", "site", "engine", "template", "list_url", "enabled", "files")}
            conn.execute(insert(t_boards).values(row).on_conflict_do_update(index_elements=["key"], set_=row))
        ids = {}
        for rid in reps + members:
            rec = recs[rid]
            fix, patched = fixes.get(rid), rec.get("patched") or {}
            if fix and fix.get("source") != source_hash(rec) and fix.get("source") not in patched.get("from", []):
                got["stale_fixes"].append(rid)  # 원문이 바뀌었으면 고친 값을 쓰지 않고 다시 확인한다
                fix = None
            if fix and patched:  # 새 내용으로 바뀐 칸은 새 값이 이긴다. 바뀌지 않은 칸은 고친 값을 그대로 쓴다(10/31 사용자)
                fix = _without(fix, patched["keys"])
            if fix and ("category" in fix or "title" in fix):
                rec = {**rec, **{k: fix[k] for k in ("category", "title") if k in fix},
                       "edited": [*rec.get("edited", ()), *(["title"] if "title" in fix else [])]}
            ids[rid] = _notice(conn, rec, names[rec["key"]]["name"], ids.get(rec.get("rep")))
            _files(conn, ids[rid], data_dir / "raw" / rec["key"] / rec["folder"])
            got["loaded"] += 1
            if rid in reps and "facts" in rec:
                group = groups.get(rid, [])  # 합집합: 묶음의 다른 글(10/25 사용자)
                others = [(names[m["key"]]["name"], m) for m in dedup.adds(rec, group)]
                _facts(conn, ids[rid], rec, names[rec["key"]]["name"], others, [c for m in group for c in m.get("contacts") or []], fix)
                got["fixed"] += bool(fix)
                got["facts"] += 1
            else:  # 추출 결과가 없는 글(명단 글·묶음의 다른 글)에 옛 적재의 결과가 남지 않게 한다
                conn.execute(notice_facts.delete().where(notice_facts.c.notice_id == ids[rid]))
        for rid in rejected:
            rec = recs[rid]
            got["hidden"] += conn.execute(
                notices.update().where(notices.c.board_key == rec["key"], notices.c.post_no == rec["no"])
                .values(category="화면에서 뺌")).rowcount
    return got


def _unfit(rec, folder):
    """넣으면 안 되는 글의 이유. 넣어도 되면 None."""
    if not (rec.get("title") or "").strip() or not rec.get("url"):
        return "제목이나 원문 주소를 모름"
    if rec.get("roster"):
        return "명단 글(학생 실명 목록)"
    posted, fetched = (rec.get("posted") or "")[:10], (rec.get("fetched_at") or "")[:10]
    if posted and fetched and date.fromisoformat(posted) < date.fromisoformat(fetched) - timedelta(days=WINDOW_DAYS):
        return f"받은 날보다 {WINDOW_DAYS}일 넘게 앞서 게시된 글(고정글 포함, 10/25 사용자)"
    if fetched and _stale(rec, date.fromisoformat(fetched) - timedelta(days=WINDOW_DAYS)):
        return f"내용의 날짜가 모두 받은 날보다 {WINDOW_DAYS}일 넘게 지난 결과·안내 글"
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
    if rec.get("template_unknown") and meta.get("final_url"):
        return "로그인·오류 화면으로 옮겨 간 원본"
    return None


def _notice(conn, rec, board_name, rep_id):
    f = rec.get("facts") or {}
    row = {
        "title": shown_title(rec), "posted_at": rec["posted"], "dept": board_name, "board_label": rec.get("label"),
        "url": rec["url"], "raw_path": f"raw/{rec['key']}/{rec['folder']}", "is_pinned": rec.get("pinned", False),
        "category": rec.get("category") or f.get("category"), "info_location": rec.get("info_location"),
        "template_unknown": rec.get("template_unknown", False), "test_data": False,
        "fetched_at": datetime.fromisoformat(rec["fetched_at"]),
    }
    nid = conn.scalar(sa.select(notices.c.id).where(notices.c.board_key == rec["key"], notices.c.post_no == rec["no"]))
    if nid is None:
        nid = conn.scalar(sa.select(sa.func.nextval(sa.func.pg_get_serial_sequence("notices", "id"))))
        conn.execute(notices.insert().values(id=nid, rep_id=rep_id or nid, board_key=rec["key"], post_no=rec["no"], **row))
    else:
        conn.execute(notices.update().where(notices.c.id == nid).values(rep_id=rep_id or nid, **row))
    return nid


def screen_facts(rec, board_name, others=(), contacts=()):
    """DB notice_facts.facts에 넣는(화면이 읽는) 모양. 평가(score.py)도 이 함수로 판정을 계산한다."""
    # read_all: AI가 글 전체를 읽었다. programs가 '공지에 지원 조건 없음'을 가를 때 쓴다(결정 2026-10-24-fewer-check-verdicts 2번)
    facts = dict(rec["facts"], read_all=len(full_text(rec, board_name, rec.get("category") is None, others)) <= LIMIT)
    if facts.get("fields"):  # 5항목을 늘 같은 순서로 보이고, 값이 없는 칸은 비운다(10/25 사용자). 표가 빈 글은 화면이 안내 문구를 보인다
        got = {k: "" if FILLER.search(v) else v for k, v in facts["fields"]}  # "공지에 명시되지 않음" 같은 채움말은 빈칸
        if STEPS.search(got.get("일시", "")) and not re.search(r"\d\s*[./월-]\s*\d", got["일시"]):  # 날짜 없는 전형 절차를 일시에 넣은 것(10/26 취업 검토)
            got["선발 절차"], got["일시"] = got.get("선발 절차") or got["일시"], ""
        # 신청 기간·지급일·지원 학기는 일시가 아니다(10/26 장학 검토: 지시문을 자주 어김). 그 부분만 빼고 행사 날짜는 남긴다
        # (10/26 사용자: '접수 …, 결과발표 12/7, 시상식 12/17'이 통째로 지워졌다)
        got["일시"] = _when_only(got.get("일시", ""))
        if not got.get("선발 절차") and (steps := _results(facts.get("tasks") or [])):
            got["선발 절차"] = steps  # 발표 날짜를 준비할 일에만 넣고 선발 절차를 비우는 답이 많다(10/26 교내활동 검토)
        if not got.get("장소") and (how := got.get("신청 방법", "")):  # 장소가 따로 없으면 신청 방법으로(10/26 사용자)
            got["장소"] = "온라인 지원" if ONLINE.search(how) else "방문·우편 접수" if re.search("방문|우편|등기", how) else ""
        facts["fields"] = [[name, got.get(name, "")] for name in FIELDS]
    found = list(dict.fromkeys([*(rec.get("contacts") or []), *contacts]))  # 묶음 전체의 연락처. 왼쪽 칸(80px)에 맞게 짧은 이름
    if found or facts.get("fields"):  # 표가 있으면 연락처 칸도 늘 보인다(10/26 사용자: 빈 칸도 이름은 보이게)
        facts["fields"] = [*facts.get("fields", []), ["연락처", ", ".join(found)]]
    return facts


OVERRIDES = "overrides.json"  # state/에 둔 원문과 대조해 고친 값(10/26 사용자: 오류 0 데이터). 다시 정제해도 이 값이 이긴다


def _fixes(data_dir):
    """{"게시판/글": {"source": 원문 지문, "why": 까닭, 고친 칸...}}. 칸은 apply_fix가 읽는다."""
    path = data_dir / "state" / OVERRIDES
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def source_hash(rec):
    """고친 값이 기준으로 삼은 원문(제목·본문·포스터·첨부 글자)의 지문."""
    text = "\n".join([rec.get("title") or "", rec.get("body") or "", *(t.get("text") or "" for t in rec.get("texts") or [])])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _without(fix, keys):
    """고친 값에서 바뀐 칸(ai.py patched.keys, 요약 표는 "fields:항목")을 뺀다. 마감 셋(apply_start·apply_end·deadlines)은 함께 뺀다."""
    keys = set(keys)
    if keys & {"apply_start", "apply_end", "deadlines"}:
        keys |= {"apply_start", "apply_end", "deadlines"}
    out = {k: v for k, v in fix.items() if k not in keys}
    if "fields" in out:
        out["fields"] = {n: v for n, v in out["fields"].items() if f"fields:{n}" not in keys}
    return out


def apply_fix(facts, rec, fix):
    """screen_facts 뒤에 고친 값을 덮어쓴다. fields는 {칸 이름: 값}으로 그 칸만, 나머지 칸은 통째로 바꾼다.
    apply_start·apply_end·deadlines는 마감 고르기(next_deadline)가 rec에서 읽는다."""
    facts = dict(facts)
    if "fields" in fix:
        got = dict(facts.get("fields") or [])
        got.update(fix["fields"])
        facts["fields"] = [[n, got.get(n, "")] for n in FIELDS] + [r for r in facts.get("fields") or [] if r[0] == "연락처"]
    for key in ("summary", "info", "tasks", "conds", "nationality", "notice_type", "deadlines", "until_filled"):
        if key in fix:
            facts[key] = fix[key]
    dates = {k: fix[k] for k in ("apply_start", "apply_end") if k in fix}
    return facts, {**rec, **dates, "facts": {**rec["facts"], "deadlines": facts.get("deadlines") or []}}


def _facts(conn, nid, rec, board_name, others=(), contacts=(), fix=None):
    facts = screen_facts(rec, board_name, others, contacts)
    if fix:
        facts, rec = apply_fix(facts, rec, fix)
    if patched := rec.get("patched"):  # 마감이 바뀌면 사람이 고친 할 일도 날짜를 옮기고, 새 할 일을 붙인다(10/31)
        facts["tasks"] = move_tasks(facts.get("tasks"), patched.get("moved", {}), patched.get("tasks", []))
    end = next_deadline(rec, date.today())
    blocked = conn.scalar(sa.select(sa.func.count()).where(notice_files.c.notice_id == nid, notice_files.c.status == "허가 필요"))
    facts = {**_recruit_when(facts, rec.get("apply_start"), end), "left_out": (["policy"] if blocked else []) + _left_out(rec)}
    ex = rec.get("extract") or {}
    row = {"apply_start": rec.get("apply_start"), "apply_end": end, "facts": facts,
           "model": ex.get("model") or "사람 확인", "prompt_version": ex.get("prompt") or "사람 확인",
           "extracted_at": datetime.fromisoformat(ex["extracted_at"]) if ex.get("extracted_at") else datetime.now().astimezone()}
    conn.execute(insert(notice_facts).values(notice_id=nid, **row).on_conflict_do_update(index_elements=["notice_id"], set_=row))


def _recruit_when(facts, start, end):
    """행사 날짜가 없는 모집 공지는 요약 표 '일시'에 모집 기간을 보인다(10/26 사용자: 준비할 것에는 마감이 있는데 일시가 비었다)."""
    got = dict(facts.get("fields") or [])
    if "일시" not in got or got["일시"].strip() or facts.get("notice_type") != "모집" or not (start or end):
        return facts
    when = f"모집 {(start or '')[:10]} ~ {(end or '')[:10]}".replace("  ", " ").strip()
    return {**facts, "fields": [[k, when if k == "일시" else v] for k, v in facts["fields"]]}


ATTACH_WORD = re.compile(r"첨부|붙임")


def _left_out(rec):
    """학교 정책(robots.txt, _facts가 notice_files의 '허가 필요'로 policy를 붙인다) 말고 가져오지 않은 것. 화면이 빈 칸의 까닭을 한 줄로 보인다(10/26 사용자).
    portal: 본교 글의 첨부(로그인이 필요한 학교 시스템. 본문이 첨부·붙임을 말할 때만), link: 학교 밖 사이트 링크."""
    body = rec.get("body") or ""
    out = []
    if rec["key"].startswith("www-") and ATTACH_WORD.search(body):
        out.append("portal")
    if any("kookmin.ac.kr" not in u for u in re.findall(r"https?://[^\s)\]>]+", body)):
        out.append("link")
    return out


def next_deadline(rec, today):
    """화면의 마감. 마감이 여럿이면 아직 지나지 않은 가장 빠른 것, 모두 지났으면 마지막 것(10/25 사용자: 서약서 10/25와
    지급요청서 1/3이 있는 장학 OT). 적재가 실행마다 다시 고른다. 날이 같으면 AI가 준 마감의 시각을 남긴다."""
    end, days = rec.get("apply_end"), (rec.get("facts") or {}).get("deadlines") or []
    if not days:
        return end
    left = [d for d in days if d >= today.isoformat()]
    pick = min(left) if left else max(days)
    return end if end and end[:10] == pick else pick


FILLER = re.compile(r"명시되지\s*않|기재되지\s*않|알\s*수\s*없|정보\s*없음|^\s*모름\s*$|^\s*첨부\S*\s*참고\s*$")
STEPS = re.compile(r"전형|→|>")  # 전형 절차 모양
EVENT = re.compile(r"면접|수여식|OT|오리엔테이션|교육|행사|설명회|근무|활동|연수|캠프|발표회|특강|대회")  # 일시에 남길 일
ONLINE = re.compile(r"온라인|홈페이지|누리집|포털|ON국민|구글|폼|앱|이메일|메일|사이트|링크|http|e-?mail", re.I)  # 온라인 신청


def _results(tasks):
    """준비할 일 가운데 결과·합격자 발표('결과 발표 확인' 12/4)를 '결과 발표 12/4'로 잇는다. 없으면 ""."""
    out = []
    for t in tasks:
        if re.search("발표|결과|합격|선정", t["text"]) and not re.search("보고서|제출", t["text"]):
            name = re.sub(r"\s*(을|를)?\s*확인$", "", t["text"]).strip()
            out.append(f"{name} {int(t['date'][5:7])}/{int(t['date'][8:10])}" if t.get("date") else name)
    return " · ".join(out)


def _not_when(text):
    """요약 표 '일시'가 행사·면접 날이 아니라 신청·공고 기간·지급일·발표일·심사·선발·기준 시점·지원 학기인가."""
    return bool(text) and not EVENT.search(text) and bool(re.search(r"신청|접수|모집|지급|서류\s*제출|발표|심사|선발|공고|시점|학기", text))


def _when_only(text):
    """일시에서 _not_when인 부분(; · 줄바꿈 · ' / ' · 글자가 이어지는 쉼표로 나눈 조각)만 뺀다."""
    parts = [p.strip() for p in re.split(r"\s*[;\n]\s*|\s+/\s+|,\s*(?=[^\d\s])", text or "") if p.strip()]
    keep = [p for p in parts if not _not_when(p)]
    return text if len(keep) == len(parts) else ", ".join(keep)  # 뺀 것이 없으면 원래 글 그대로


FULL_DATE = re.compile(r"(20\d\d)\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})")


def _stale(rec, since):
    """마감 없는 결과·안내 공지인데 연도까지 적힌 날짜가 모두 since보다 앞서면 참(10/25 사용자: 4~6월 공모전 결과를 9/30에 올린 글).
    연도 없는 날짜는 내년 날짜일 수 있어 보지 않는다."""
    f = rec.get("facts") or {}
    if f.get("notice_type") not in ("결과", "안내") or rec.get("apply_end") or f.get("deadlines"):
        return False
    text = "\n".join([rec.get("title") or "", rec.get("body") or "", *(t.get("text") or "" for t in rec.get("texts") or [])])
    days = []
    for y, m, d in FULL_DATE.findall(text):
        try:
            days.append(date(int(y), int(m), int(d)))
        except ValueError:
            pass
    return bool(days) and max(days) < since


def _files(conn, nid, folder):
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
    conn.execute(notice_files.delete().where(notice_files.c.notice_id == nid))
    for i, e in enumerate(meta.get("files") or []):
        text = folder / "files" / e["text"] if e.get("text") else None
        conn.execute(notice_files.insert().values(
            notice_id=nid, ord=i, kind=e.get("kind", "image"), name=mask_line(e.get("name")), type=e.get("type"), size=e.get("size"),
            status=e["status"], has_text=bool(text and text.exists() and text.read_text(encoding="utf-8").strip())))
