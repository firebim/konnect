"""⑤ AI 추출. pipeline/ 기록(가린 글)을 llm-x(Qwen3)에 보내 facts·apply_start·apply_end(DB notice_facts 모양)를 더한다.

부르는 글: 중복 묶음의 대표이고 명단 글이 아니며, 아직 정제하지 않았거나 보낼 글이 바뀐 글. AI 원답은 replies/<게시판>/<글>.txt에
따로 남겨 거름만 바뀌면 AI를 다시 부르지 않고 다시 읽을 수 있게 한다.

이미 정제한 글은 다시 정제하지 않는다(10/31 사용자: 정리가 끝난 공지는 그대로 두고 새 내용만 반영한다).
- 지시문 판이 바뀌어도 보낼 글이 같으면 그대로 쓴다. 새 판은 새 글에만 쓴다.
- 보낼 글이 바뀌었으면(같은 공지의 새 글이 묶임, 학교가 고친 글, 다시 읽은 포스터) 앞서 정제할 때 보낸 글(extract.text)에 없던
  줄만 골라, 지금 정리 결과와 함께 보내 바뀐 칸만 고친다(prompts/facts-patch-p1.md). 새 줄이 없으면 AI를 부르지 않는다.
  고친 칸은 patched에 적고, 적재는 그 칸에 사람이 고친 값(overrides)보다 새 값을 쓴다.
"""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from konnect.pipeline import dedup, facts
from konnect.pipeline.load import source_hash
from konnect.pipeline.common import KST, load_boards, swap_in
from konnect.pipeline.extract import OUT
from konnect.pipeline.llm import LLM, LLMError, StopLLM, Unmasked

REPLIES = "replies"
SECONDS = 3600


def run(data_dir, seconds=SECONDS, prompt=facts.PROMPT, only=None):
    """{called, reused, skipped, failed, stopped, notes, patched: [(글, 바뀐 칸)]}. prompt는 지시문 판(평가 score.py가 지난 판을 돌릴 때 바꾼다).
    only는 이 글들("게시판/글")만 늘 다시 정제한다(카테고리별 검토용, 10/26)."""
    data_dir = Path(data_dir)
    got = {"called": 0, "reused": 0, "skipped": 0, "failed": 0, "stopped": None, "notes": [], "patched": []}
    if not (os.environ.get("LLM_API_KEY", "").strip() and os.environ.get("LLM_BASE_URL", "").strip()):
        got["stopped"] = "LLM_API_KEY·LLM_BASE_URL이 없어 부르지 않았다"
        return got
    boards = {b["key"]: b["name"] for b in load_boards()}
    todo = []
    paths = sorted((data_dir / OUT).glob("*/*.json"))
    recs = {f"{r['key']}/{r['folder']}": r for r in (json.loads(p.read_text(encoding="utf-8")) for p in paths)}
    groups = dedup.members(recs)
    for path in paths:
        rec = recs[f"{path.parent.name}/{path.stem}"]
        rid = f"{rec['key']}/{rec['folder']}"
        if rec.get("rep", rid) != rid or rec.get("roster") or only is not None and rid not in only:
            got["skipped"] += 1
            continue
        ask = rec.get("category") is None
        others = [(boards[m["key"]], m) for m in dedup.adds(rec, groups.get(rid, []))]  # 합집합(10/25 사용자)
        text = facts.user_text(rec, boards[rec["key"]], ask, others)
        old = rec.get("extract") or {}
        if only is None and "facts" in rec and old.get("hash") == _hash(text):
            got["reused"] += 1
            if "text" not in old:  # 10/31 전에 정제한 글: 다음에 새 줄을 가려낼 수 있게 보낸 글을 적어 둔다
                _keep(path, rec, text)
            continue
        if only is None and "facts" in rec and old:
            if "text" not in old:  # 보낸 글이 바뀌었는데 견줄 옛 글이 없다(10/31 전 정제). 지금 결과를 두고 지금 글을 기준으로 삼는다
                got["notes"].append(f"{rid}: 보낸 글이 바뀌었으나 견줄 옛 글이 없어 그대로 둠")
                _keep(path, rec, text)
                got["reused"] += 1
                continue
            if not (lines := new_lines(old["text"], text)):
                _keep(path, rec, text)
                got["reused"] += 1
                continue
            todo.append((path, rec, ask, text, lines))
            continue
        todo.append((path, rec, ask, text, None))
    if not todo:
        return got
    system, llm = facts.system(prompt), LLM(seconds)
    patch_system = facts.system(prompt) + "\n\n" + facts.system(facts.PATCH_PROMPT)
    with llm.client:
        for path, rec, ask, text, lines in todo:
            if lines is not None:
                if not _patch(llm, patch_system, data_dir, path, rec, ask, text, lines, got):
                    break
                continue
            try:
                messages = [{"role": "system", "content": system}, {"role": "user", "content": text}]
                reply, model = llm.chat(messages)
                try:
                    answer = facts.read_reply(reply, ask, rec, text)
                except ValueError:  # 답에서 JSON을 읽지 못하면 한 번만 다시 묻는다(10/25: 판마다 1건씩 생김)
                    reply, model = llm.chat(messages)
                    answer = facts.read_reply(reply, ask, rec, text)
                if facts.FOREIGN_NOTE in answer["notes"]:  # 원문에 없는 한자·일본어가 섞이면 한 번 다시 묻고, 섞이지 않은 답만 쓴다(10/25: 판마다 1건)
                    again, model2 = llm.chat(messages)
                    try:
                        second = facts.read_reply(again, ask, rec, text)
                    except ValueError:
                        second = None
                    if second and facts.FOREIGN_NOTE not in second["notes"]:
                        reply, model, answer = again, model2, second
            except Unmasked:
                got["failed"] += 1
                got["notes"].append(f"{rec['key']} {rec['folder']}: 보낼 글에 개인정보 모양이 남아 보내지 않았다")
                continue
            except StopLLM as e:
                got["stopped"] = str(e)
                break
            except (LLMError, ValueError) as e:
                got["failed"] += 1
                got["notes"].append(f"{rec['key']} {rec['folder']}: {e}")
                continue
            got["called"] += 1
            swap_in(data_dir / REPLIES / rec["key"] / f"{rec['folder']}.txt", reply)
            rec |= {
                "facts": facts.mask_facts(answer["facts"]),
                "apply_start": answer["apply_start"], "apply_end": answer["apply_end"],
                "extract": {"prompt": prompt, "model": model, "hash": _hash(text), "notes": answer["notes"],
                            "extracted_at": datetime.now(KST).isoformat(timespec="seconds"), "text": text,
                            "source": source_hash(rec)},
            }
            swap_in(path, json.dumps(rec, ensure_ascii=False, indent=2))
    return got


def new_lines(old, text):
    """text 가운데 old에 없던 줄(빈칸·기호는 보지 않고, old가 여러 줄로 나눠 쓴 것도 있는 것으로 본다)."""
    seen = "|".join(dedup._line_key(x) for x in old.split("\n"))
    return [x for x in text.split("\n") if (k := dedup._line_key(x)) and k not in seen]


def _patch(llm, system, data_dir, path, rec, ask, text, lines, got):
    """바뀐 칸만 고친다. 멈춰야 하면 거짓."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": facts.patch_text(text, rec, lines)}]
    try:
        reply, model = llm.chat(messages)
        try:
            answer = facts.read_patch(reply, ask, rec, text)
        except ValueError:
            reply, model = llm.chat(messages)
            answer = facts.read_patch(reply, ask, rec, text)
    except Unmasked:
        got["failed"] += 1
        got["notes"].append(f"{rec['key']} {rec['folder']}: 보낼 글에 개인정보 모양이 남아 보내지 않았다")
        return True
    except StopLLM as e:
        got["stopped"] = str(e)
        return False
    except (LLMError, ValueError) as e:
        got["failed"] += 1
        got["notes"].append(f"{rec['key']} {rec['folder']}: {e}")
        return True
    got["called"] += 1
    now = datetime.now(KST).isoformat(timespec="seconds")
    swap_in(data_dir / REPLIES / rec["key"] / f"{rec['folder']}.patch-{now[:16].replace(':', '')}.txt", reply)
    old = rec["extract"]
    if answer["keys"] or answer["added"]:
        # 준비할 일은 AI가 다시 쓰지 않는다: 옛 마감 날의 할 일을 새 마감 날로 옮기고 새 할 일만 붙인다. 적재가 사람이 고친 할 일에도 한다
        was = rec.get("patched") or {}
        moved = facts.moved_days(facts.ends(rec["facts"], rec.get("apply_end")), facts.ends(answer["facts"], answer["apply_end"]))
        moved = {k: moved.get(v, v) for k, v in was.get("moved", {}).items()} | moved  # 두 번 연장되면 처음 날도 마지막 날로
        answer["facts"]["tasks"] = facts.move_tasks(answer["facts"].get("tasks"), moved, answer["added"])
        rec |= {"facts": facts.mask_facts(answer["facts"]), "apply_start": answer["apply_start"], "apply_end": answer["apply_end"],
                "patched": {"keys": sorted({*was.get("keys", []), *answer["keys"]}), "at": now, "moved": moved,
                            "tasks": [*was.get("tasks", []), *answer["added"]],
                            "from": sorted({*was.get("from", []), *([old["source"]] if old.get("source") else [])})}}
        got["patched"].append((f"{rec['key']}/{rec['folder']}", answer["keys"] + (["tasks+"] if answer["added"] else [])))
    elif old.get("source") and old["source"] != source_hash(rec):
        # 바뀐 칸이 없어도 옛 원문을 적어 둔다. 없으면 적재가 사람이 고친 값을 옛 원문 것으로 보고 버린다(11/5: 12554·856)
        was = rec.get("patched") or {}
        rec["patched"] = {"keys": [], "moved": {}, "tasks": [], **was, "from": sorted({*was.get("from", []), old["source"]})}
    rec["extract"] = old | {"hash": _hash(text), "text": text, "source": source_hash(rec), "patched_at": now,
                            "notes": [*old.get("notes", []), *answer["notes"]]}
    swap_in(path, json.dumps(rec, ensure_ascii=False, indent=2))
    return True


def _keep(path, rec, text):
    """다시 정제하지 않은 글의 지금 보낸 글과 원문 지문을 적어 둔다."""
    rec["extract"] = rec.get("extract", {}) | {"hash": _hash(text), "text": text, "source": rec.get("extract", {}).get("source") or source_hash(rec)}
    swap_in(path, json.dumps(rec, ensure_ascii=False, indent=2))


def _hash(text):
    return hashlib.sha256(text.encode()).hexdigest()
