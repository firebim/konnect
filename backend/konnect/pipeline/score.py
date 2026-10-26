"""정제 성능 재기. 고정 표본 40건(eval/sample.json)과 정답지(eval/gold.json)로 지시문 한 판의 성능을 센다(README '평가').

backend 폴더에서 `uv run --env-file ../.env python -m konnect.pipeline.score <판> [--score-only]`
    1. 표본 원본을 <KONNECT_DATA_DIR>/eval/work/에 새로 복사하고 글자 뽑기를 한다(받아 둔 OCR 글자를 쓰고 학교 사이트에 요청하지 않는다)
    2. 그 판의 지시문으로 AI를 부른다(약 6분). --score-only면 부르지 않고 work/의 지금 결과를 센다
    3. 1층(정답과 맞나)·2층(지어내지 않았나)·3층(읽기 좋나)을 출력하고 <KONNECT_DATA_DIR>/eval/scores/<판>-<시각>.json에 남긴다
원본 폴더의 pipeline/(정기 실행·적재가 쓰는 기록)은 건드리지 않는다.
"""

import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

from konnect.pipeline import ai, dedup, extract, facts
from konnect.pipeline.common import KST, load_boards
from konnect.pipeline.load import screen_facts
from konnect.pipeline.mask import plain
from konnect.programs import judge

EVAL = Path(__file__).with_name("eval")
BASE = {"is_intl": False, "academic_status": "재학", "semesters_done": 3, "grade": 2, "adm_year": 2025, "gpa": 3.52,
        "credits": 18, "langs": {"TOEIC": "850"}, "topik": None, "income": 3}
STUDENTS = {  # 기준 학생(모두 경영정보학부·내국인). 판정 시험(test_programs_judge.me)과 같은 모양이다
    "A": {**BASE},  # 2학년 재학
    "B": {**BASE, "grade": 4, "semesters_done": 7, "adm_year": 2023},  # 4학년 재학
    "C": {**BASE, "academic_status": "휴학"},  # 2학년 휴학
}
FULL_DAY = re.compile(r"'?(?:\d{4}|\d{2})\s*(?:[./-]|년)\s*(\d{1,2})\s*(?:[./-]|월)\s*(\d{1,2})")  # 2026-10-18, 2026. 08.01, '26년10월14일
DAY = re.compile(r"(\d{1,2})\s*[./월-]\s*(\d{1,2})")
WORD = re.compile(r"[가-힣A-Za-z0-9]{2,}")
STOP = {"모집", "안내", "합니다", "모집합니다", "안내합니다", "대상", "학생", "재학생", "학부", "신청", "참가자", "프로그램"}
LONG_CHIP = 12  # 보이는 칩 글자가 이보다 길면 '긴 칩'


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print(__doc__)
        return 1
    prompt, data = args[0], Path(os.environ["KONNECT_DATA_DIR"])
    work = data / "eval" / "work"
    sample = [s["id"] for s in json.loads((EVAL / "sample.json").read_text(encoding="utf-8"))]
    if "--score-only" not in args:
        prepare(data, work, sample)
        got = ai.run(work, prompt=prompt)
        print("AI", {k: got[k] for k in ("called", "reused", "failed", "stopped")}, got["notes"][:5])
    result = score(work, sample, json.loads((EVAL / "gold.json").read_text(encoding="utf-8")))
    result["prompt"] = prompt
    out = data / "eval" / "scores" / f"{prompt}-{datetime.now(KST):%m%d-%H%M}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    report(result)
    print(f"\n자세한 결과: {out}")
    return 0


def prepare(data, work, sample):
    """표본 원본을 work/raw/로 새로 복사하고 글자 뽑기를 한다."""
    shutil.rmtree(work, ignore_errors=True)
    posts = []
    for rid in sample:
        key, folder = rid.split("/")
        shutil.copytree(data / "raw" / key / folder, work / "raw" / key / folder)
        posts.append((key, folder))
    got = extract.extract(work, posts)
    print("글자 뽑기", {k: got[k] for k in ("read", "skipped", "texts", "failed")})
    # 표본 안의 중복 공지도 정기 실행처럼 묶어 합집합으로 정제한다(10/25: 12515와 5941546). 정기 실행의 AI 답을 다시 쓴다
    asked = data / "state" / dedup.ASKED
    if asked.exists():
        (work / "state").mkdir(parents=True, exist_ok=True)
        shutil.copy(asked, work / "state" / dedup.ASKED)
    got = dedup.dedup(work, posts)
    print("중복 제거", {k: got[k] for k in ("grouped", "suspects", "ai_asked", "ai_same", "ai_failed")})


def score(work, sample, gold):
    boards = {b["key"]: b["name"] for b in load_boards()}
    rows, items = [], []
    for rid in sample:
        key, folder = rid.split("/")
        rec = json.loads((work / extract.OUT / key / f"{folder}.json").read_text(encoding="utf-8"))
        if rec.get("rep", rid) != rid:  # 묶음의 다른 글이면 화면처럼 대표의 정제 결과로 잰다
            rk, rf = rec["rep"].split("/")
            rec = json.loads((work / extract.OUT / rk / f"{rf}.json").read_text(encoding="utf-8"))
            key, folder = rk, rf
        meta = json.loads((work / "raw" / key / folder / "meta.json").read_text(encoding="utf-8-sig"))
        files = [{"status": e["status"], "has_text": bool(e.get("text"))} for e in meta.get("files") or []]
        f = screen_facts(rec, boards[key]) if rec.get("facts") else None
        source = plain(facts.full_text(rec, boards[key], rec.get("category") is None))
        g = gold[rid]
        original = judge.needs_original(rec.get("info_location"), files)
        verdicts, chips = {}, []
        for who, student in STUDENTS.items():
            me = {"department": "경영정보학부", "consents": {"opt_info": True}, "student": student}
            v, judged = judge.judge(f, me, original, rec.get("info_location"))
            verdicts[who] = v
            chips += [c["label"] for c in judge.explain(v, judged, me)["conds"] if c["state"] != "pass"]
        tasks = (f or {}).get("tasks") or []
        item = {
            "id": rid, "title": rec.get("title"), "failed": f is None,
            "type": (f or {}).get("notice_type"), "cat": rec.get("category") or (f or {}).get("category"),
            "end": (rec.get("apply_end") or "")[:10] or None, "verdicts": verdicts, "chips": chips,
            "task_days": sorted({t["date"] for t in tasks if t.get("date")}), "tasks": len(tasks),
            "summary": (f or {}).get("summary"), "labels": [c.get("label") for c in (f or {}).get("conds") or []],
            "filled": sum(1 for _, v in (f or {}).get("fields") or [] if v), "notes": (rec.get("extract") or {}).get("notes", []),
            "days_in_source": sorted(_days(source)), "source_words": _words(source),
        }
        item["gold"] = g
        items.append(item)
    return {"layer1": _layer1(items), "layer2": _layer2(items), "layer3": _layer3(items),
            "items": [{k: v for k, v in it.items() if k not in ("source_words", "days_in_source")} for it in items]}


def _layer1(items):
    """정답과 맞나. 판정은 기준 학생 셋마다 센다."""
    out = {"판정 맞음": 0, "판정 수": 0, "잘못 숨김": [], "잘못 보임": [], "판정 사라짐": [],
           "종류 맞음": 0, "카테고리 맞음": 0, "마감 맞음": 0, "틀린 마감": [], "빠진 마감": [], "할 일 날짜 찾음": 0, "할 일 날짜 정답": 0,
           "종류 수": 0, "카테고리 수": 0, "마감 수": 0, "못 읽는 칸": []}
    for it in items:
        g = it["gold"]
        # 서비스가 읽을 수 없는 곳(학교 파일 서버가 막은 이미지, 학교 밖 구글폼)에만 정답이 있는 칸은 세지 않고 따로 적는다(10/25 사용자)
        skip = set(g.get("unreadable") or ())
        if skip:
            out["못 읽는 칸"].append(f"{it['id']} {'·'.join(sorted(skip))}")
        for who, pred in it["verdicts"].items() if "v" not in skip else ():
            ok = g["v"][who]
            out["판정 수"] += 1
            out["판정 맞음"] += pred in ok
            if pred == "no" and "no" not in ok:
                out["잘못 숨김"].append(f"{it['id']} {who}")  # 지원할 수 있는데 지원 불가로 보임(가장 나쁨)
            elif pred in ("ok", "no_conds") and ok[0] == "no" and pred not in ok:
                out["잘못 보임"].append(f"{it['id']} {who}")
            elif pred == "guide" and "guide" not in ok:
                out["판정 사라짐"].append(f"{it['id']} {who}")
        if "type" not in skip:
            out["종류 수"] += 1
            out["종류 맞음"] += it["type"] in g["type"]
        if "cat" not in skip:
            out["카테고리 수"] += 1
            out["카테고리 맞음"] += it["cat"] in g["cat"]
        if "end" not in skip:
            out["마감 수"] += 1
            if it["end"] in g["end"]:
                out["마감 맞음"] += 1
            elif it["end"] is None:
                out["빠진 마감"].append(it["id"])
            else:
                out["틀린 마감"].append(f"{it['id']} {it['end']}(정답 {g['end'][0]})")  # 모름보다 나쁘다
        days = set(g["tasks"]) if "tasks" not in skip else set()
        out["할 일 날짜 정답"] += len(days)
        out["할 일 날짜 찾음"] += len(days & set(it["task_days"]))
    return out


def _layer2(items):
    """지어내지 않았나: 원문에 없는 날짜·낱말·조건 문구."""
    out = {"원문에 없는 날짜": [], "원문에 없는 칩 낱말": [], "요약 낱말 중 원문에 없음": [0, 0],
           "조건 문구가 원문과 다름": 0, "외국 글자": 0}
    for it in items:
        known = set(it["days_in_source"])
        for day in [it["end"], *it["task_days"]]:
            if day and _md(day) not in known:
                out["원문에 없는 날짜"].append(f"{it['id']} {day}")
        for label in filter(None, it["labels"]):
            if extra := [w for w in WORD.findall(label) if not _seen(w, it["source_words"])]:
                out["원문에 없는 칩 낱말"].append(f"{it['id']} {label} ({', '.join(extra)})")
        words = WORD.findall(it["summary"] or "")
        out["요약 낱말 중 원문에 없음"][0] += sum(not _seen(w, it["source_words"]) for w in words)
        out["요약 낱말 중 원문에 없음"][1] += len(words)
        out["조건 문구가 원문과 다름"] += sum(n.startswith("조건 문구") for n in it["notes"])
        out["외국 글자"] += sum(n.startswith("원문에 없는 한자") for n in it["notes"])
    return out


def _layer3(items):
    """읽기 좋나: 카드 설명, 보이는 칩, 준비할 일, 요약 표."""
    chips = [c for it in items for c in it["chips"]]
    recruit = [it for it in items if it["gold"]["type"][0] == "모집"]
    return {
        "카드 설명이 제목 되풀이": [it["id"] for it in items if it["summary"] and _repeats(it["summary"], it["title"])],
        "카드 설명 없음": sum(not it["summary"] for it in items if not it["failed"]),
        "보이는 칩": len(chips), "긴 칩": [c for c in chips if len(c) > LONG_CHIP],
        "모집 공지 중 할 일 없음": [it["id"] for it in recruit if not it["tasks"]],
        "할 일 수": sum(it["tasks"] for it in items), "날짜 있는 할 일 날짜 수": sum(len(it["task_days"]) for it in items),
        "요약 표 채운 칸 평균": round(sum(it["filled"] for it in items) / len(items), 2),
        "AI 실패": [it["id"] for it in items if it["failed"]],
    }


def report(r):
    one, two, three = r["layer1"], r["layer2"], r["layer3"]
    n = len(r["items"])
    print(f"\n[{r['prompt']}] 표본 {n}건")
    print("1층 정답과 맞나")
    print(f"  잘못 숨김 {len(one['잘못 숨김'])} | 잘못 보임 {len(one['잘못 보임'])} | 판정 사라짐 {len(one['판정 사라짐'])} | "
          f"판정 맞음 {one['판정 맞음']}/{one['판정 수']}")
    print(f"  틀린 마감 {len(one['틀린 마감'])} | 빠진 마감 {len(one['빠진 마감'])} | 마감 맞음 {one['마감 맞음']}/{one['마감 수']}")
    print(f"  종류 맞음 {one['종류 맞음']}/{one['종류 수']} | 카테고리 맞음 {one['카테고리 맞음']}/{one['카테고리 수']} | "
          f"할 일 날짜 찾음 {one['할 일 날짜 찾음']}/{one['할 일 날짜 정답']} | 못 읽어 뺀 공지 {len(one['못 읽는 칸'])}")
    for k in ("잘못 숨김", "잘못 보임", "판정 사라짐", "틀린 마감", "못 읽는 칸"):
        if one[k]:
            print(f"    {k}: {', '.join(one[k])}")
    s = two["요약 낱말 중 원문에 없음"]
    print("2층 지어내지 않았나")
    print(f"  원문에 없는 날짜 {len(two['원문에 없는 날짜'])} | 원문에 없는 칩 낱말 {len(two['원문에 없는 칩 낱말'])} | "
          f"요약 낱말 중 원문에 없음 {s[0]}/{s[1]} | 조건 문구가 원문과 다름 {two['조건 문구가 원문과 다름']} | 외국 글자 {two['외국 글자']}")
    for k in ("원문에 없는 날짜", "원문에 없는 칩 낱말"):
        if two[k]:
            print(f"    {k}: {'; '.join(two[k][:8])}")
    print("3층 읽기 좋나")
    print(f"  카드 설명 제목 되풀이 {len(three['카드 설명이 제목 되풀이'])}/{n} | 카드 설명 없음 {three['카드 설명 없음']} | "
          f"긴 칩 {len(three['긴 칩'])}/{three['보이는 칩']} | 모집 공지 중 할 일 없음 {len(three['모집 공지 중 할 일 없음'])} | "
          f"할 일 {three['할 일 수']}개(날짜 {three['날짜 있는 할 일 날짜 수']}) | 요약 표 채운 칸 {three['요약 표 채운 칸 평균']} | AI 실패 {len(three['AI 실패'])}")


def _days(text):
    """원문의 (월, 일). 연도가 붙은 날짜를 먼저 찾고 지운 뒤 월·일만 쓴 날짜를 찾는다('2026-10-18'의 '26-10'을 날짜로 읽지 않게)."""
    found = FULL_DAY.findall(text)
    found += DAY.findall(FULL_DAY.sub(" ", text))
    return {(int(m), int(d)) for m, d in found if 1 <= int(m) <= 12 and 1 <= int(d) <= 31}


def _md(day):
    return int(day[5:7]), int(day[8:10])


def _words(text):
    return re.sub(r"\s", "", text)


def _seen(word, source):
    """낱말이 원문에 있나. 조사·어미가 붙어 달라지는 끝 한 글자는 봐준다."""
    return word in source or (len(word) > 2 and word[:-1] in source)


def _repeats(summary, title):
    words = set(WORD.findall(summary)) - STOP
    return bool(words) and len(words & set(WORD.findall(title or ""))) / len(words) >= 0.5


if __name__ == "__main__":
    sys.exit(main())
