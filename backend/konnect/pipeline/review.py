"""⑥ 사람 확인(HITL). 승인한 공지만 화면에 나간다.

    실행마다: 지난 검토표 반영(승인 O만, 고친 값으로) → 걸리지 않은 새 글은 자동 승인 → 걸린 글로 새 검토표
    review/<날짜-시각>.csv → 실행 결과와 메일에 보류 목록

걸린 글만 사람이 본다(10/31 사용자, 피드백: 자동 검사로 거르고 사람은 위험한 것만). 걸리는 것은 판정·마감이 틀릴 수 있는
글이다(hold): 조건 문구가 원문과 다름, '중 하나' 묶음 조건, AI 답의 칸 빠짐, 원문에 없는 외국 글자. 포스터를 못 받은 글(화면이
'원문 확인 필요'를 붙인다)과 중복 의심 글은 걸지 않는다. 10/31 기록 253건에 대면 13건이 걸린다.

검토표는 엑셀로 연다(UTF-8 BOM). '승인' 칸에 O(공개)·X(빼기)를 적고, 고칠 수 있는 칸(제목·카테고리·모집 기간·요약·
인원·혜택·담당자 연락처)은 바로 고친다. 비워 두면 다음 검토표에 다시 올라온다. 반영한 표는 review/done/으로 옮긴다.
메일에는 화면에 나갈 내용과 원문 링크만 넣는다(원문 글은 담당자 이름이 있어 넣지 않는다).

backend 폴더에서 `uv run --env-file ../.env python -m konnect.pipeline.review [--approve-all]`: 저장한 검토표를 반영하고 승인된 공지를 DB에 넣는다.
(--approve-all: 처음 채운 글을 한꺼번에 승인한다. 그 뒤로는 실행마다 검토표로 본다.)
"""

import csv
import html
import json
import os
import smtplib
import sys
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from konnect.pipeline.common import KST, shown_title, swap_in
from konnect.pipeline.extract import OUT
from konnect.pipeline.facts import CATEGORIES, WHEN

DIR = "review"
COLUMNS = ["번호", "승인", "원문 링크", "제목", "카테고리", "모집 시작", "마감", "한 줄 요약", "인원·혜택", "지원 조건",
           "준비할 일", "담당자 연락처", "원문 확인 필요", "중복 의심", "보류 까닭"]
EDITABLE = {"제목": "title", "카테고리": "category", "모집 시작": "apply_start", "마감": "apply_end",
            "한 줄 요약": "summary", "인원·혜택": "info", "담당자 연락처": "contacts"}


def pending(data_dir):
    """사람이 아직 정하지 않은 대표 글(AI 추출이 끝난 글, 명단 글은 빼고) [(경로, 기록)]."""
    out = []
    for path in sorted((Path(data_dir) / OUT).glob("*/*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        rid = f"{rec['key']}/{rec['folder']}"
        if rec.get("rep", rid) == rid and "review" not in rec and "facts" in rec and not rec.get("roster"):
            out.append((path, rec))
    return out


HOLD = {"조건 문구": "조건 문구가 원문과 다름", "'중 하나'": "'중 하나' 묶음 조건", "없음·모양 틀림": "AI 답에 칸이 빠짐",
        "한자·일본어": "원문에 없는 외국 글자"}  # 정제 검토 메모의 낱말 → 보류 까닭


def hold(rec):
    """이 글을 사람이 봐야 하는 까닭들. 없으면 []."""
    notes = (rec.get("extract") or {}).get("notes", [])
    return [why for word, why in HOLD.items() if any(word in n for n in notes)]


def auto_approve(data_dir):
    """걸리지 않은 새 글을 승인한다. {approved, held: [(글, 까닭들)]}."""
    got = {"approved": 0, "held": []}
    for path, rec in pending(data_dir):
        if why := hold(rec):
            got["held"].append((f"{rec['key']}/{rec['folder']}", why))
            continue
        rec["review"] = {"decision": "approved", "at": datetime.now(KST).isoformat(timespec="seconds"), "sheet": "auto"}
        swap_in(path, json.dumps(rec, ensure_ascii=False, indent=2))
        got["approved"] += 1
    return got


def row(rec):
    f = rec.get("facts") or {}
    conds = " / ".join(f"{c['text'] or c['type']}" for c in f.get("conds") or [])
    odd = [n for n in (rec.get("extract") or {}).get("notes", []) if n.startswith(("조건 문구", "원문에 없는"))]
    return {
        "번호": f"{rec['key']}/{rec['folder']}", "승인": "", "원문 링크": rec["url"], "제목": shown_title(rec) or "",
        "카테고리": rec.get("category") or f.get("category") or "", "모집 시작": rec.get("apply_start") or "",
        "마감": rec.get("apply_end") or "", "한 줄 요약": f.get("summary") or "", "인원·혜택": f.get("info") or "",
        "지원 조건": conds, "준비할 일": " / ".join(t["text"] for t in f.get("tasks") or []),
        "담당자 연락처": ", ".join(rec.get("contacts") or []),
        "원문 확인 필요": " / ".join((["예"] if rec.get("info_location") in ("이미지만", "첨부만", "원문 확인 필요") else []) + odd),
        "중복 의심": ", ".join(rec.get("dup_suspects") or []),
        "보류 까닭": " / ".join(hold(rec)),
    }


def make(data_dir, now=None):
    """새 검토표를 쓰고 (경로, 줄 목록)을 돌려준다. 정할 글이 없으면 (None, [])."""
    rows = [row(rec) for _, rec in pending(data_dir)]
    if not rows:
        return None, []
    path = Path(data_dir) / DIR / f"{(now or datetime.now(KST)):%Y%m%d-%H%M}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return path, rows


def apply(data_dir):
    """review/의 검토표를 읽어 승인(O)·빼기(X)를 기록에 적고 고친 칸을 반영한다. {approved, rejected, notes}."""
    data_dir, got = Path(data_dir), {"approved": 0, "rejected": 0, "notes": []}
    for sheet in sorted((data_dir / DIR).glob("*.csv")):
        with sheet.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                mark = (r.get("승인") or "").strip().upper()
                path = data_dir / OUT / f"{r['번호']}.json"
                if mark not in ("O", "X") or not path.exists():
                    continue
                rec = json.loads(path.read_text(encoding="utf-8"))
                if "review" in rec:
                    continue  # 앞 표에서 이미 정했다
                if mark == "O":
                    for col, key in EDITABLE.items():
                        if (v := (r.get(col) or "").strip()) != row(rec)[col]:
                            _edit(rec, key, v, got["notes"], r["번호"])
                rec["review"] = {"decision": "approved" if mark == "O" else "rejected",
                                 "at": datetime.now(KST).isoformat(timespec="seconds"), "sheet": sheet.name}
                got["approved" if mark == "O" else "rejected"] += 1
                swap_in(path, json.dumps(rec, ensure_ascii=False, indent=2))
        done = data_dir / DIR / "done"
        done.mkdir(exist_ok=True)
        sheet.replace(done / sheet.name)
    return got


def _edit(rec, key, v, notes, rid):
    f = rec.setdefault("facts", {})
    if key == "category":
        if v and v not in CATEGORIES:
            notes.append(f"{rid}: 카테고리 '{v}'는 쓸 수 없다({', '.join(CATEGORIES)})")
            return
        rec["category"] = f["category"] = v or None
    elif key in ("apply_start", "apply_end"):
        if v and not WHEN.fullmatch(v):
            notes.append(f"{rid}: {key}는 2026-10-30 또는 2026-10-30T18:00 모양이어야 한다")
            return
        rec[key] = v or None
    elif key == "contacts":
        rec["contacts"] = [c.strip() for c in v.split(",") if c.strip()]
    elif key == "title":
        rec["title"] = v
    else:
        f[key] = v or None
    rec.setdefault("edited", []).append(key)


def approve_all(data_dir):
    """정하지 않은 글을 모두 승인한다(처음 채운 데이터용)."""
    n = 0
    for path, rec in pending(data_dir):
        rec["review"] = {"decision": "approved", "at": datetime.now(KST).isoformat(timespec="seconds"), "sheet": "approve-all"}
        swap_in(path, json.dumps(rec, ensure_ascii=False, indent=2))
        n += 1
    return n


def mail(summary, path=None, rows=()):
    """실행 결과 메일(검토표가 있으면 그 표, 없으면 문제만)을 보낸다. SMTP 설정이 없으면 보내지 않고 이유를 돌려준다."""
    host, user, password = (os.environ.get(k, "").strip() for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))
    to = os.environ.get("TEAM_GMAIL", "").strip()
    if not (host and user and password and to):
        return "SMTP_HOST·SMTP_USER·SMTP_PASSWORD·TEAM_GMAIL이 없어 메일을 보내지 않았다"
    msg = EmailMessage()
    msg["Subject"] = f"[Konnect] 공지 확인 {len(rows)}건 ({path.stem})" if path else "[Konnect] 정기 실행 문제"
    msg["From"], msg["To"] = os.environ.get("MAIL_FROM", user).strip() or user, to
    text = summary + (f"\n\n검토표: {path}\n'승인' 칸에 O(공개)·X(빼기)를 적고 저장하면 다음 실행에서 반영합니다.\n" if path else "\n")
    msg.set_content(text)
    cells = ["보류 까닭", "제목", "카테고리", "모집 시작", "마감", "한 줄 요약", "지원 조건", "담당자 연락처", "원문 확인 필요", "중복 의심"]
    body = "".join(
        f"<tr><td><a href='{html.escape(r['원문 링크'])}'>원문</a></td>"
        + "".join(f"<td>{html.escape(r[c])}</td>" for c in cells) + "</tr>" for r in rows)
    head = "".join(f"<th>{c}</th>" for c in ["원문", *cells])
    msg.add_alternative(f"<p>{html.escape(text).replace(chr(10), '<br>')}</p><table border='1' cellpadding='4' "
                        f"style='border-collapse:collapse;font-size:13px'><tr>{head}</tr>{body}</table>", subtype="html")
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=30) as s:
        s.starttls()
        s.login(user, password)
        s.send_message(msg)
    return None


if __name__ == "__main__":  # 검토를 마치면 바로 반영하고 승인된 공지를 DB에 넣는다
    from konnect.pipeline.load import load

    data = os.environ["KONNECT_DATA_DIR"]
    print(f"승인 {approve_all(data)}건" if "--approve-all" in sys.argv else apply(data))
    if os.environ.get("PILOT_DATABASE_URL"):
        print(load(data, os.environ["PILOT_DATABASE_URL"]))
    print(f"아직 정하지 않은 글 {len(pending(data))}건")
