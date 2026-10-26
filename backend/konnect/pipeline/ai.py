"""⑤ AI 추출. pipeline/ 기록(가린 글)을 llm-x(Qwen3)에 보내 facts·apply_start·apply_end(DB notice_facts 모양)를 더한다.

부르는 글: 중복 묶음의 대표이고 명단 글이 아니며, 지시문 판이나 보낸 글이 바뀐 글. AI 원답은 replies/<게시판>/<글>.txt에
따로 남겨 거름만 바뀌면 AI를 다시 부르지 않고 다시 읽을 수 있게 한다.
"""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from konnect.pipeline import dedup, facts
from konnect.pipeline.common import KST, load_boards, swap_in
from konnect.pipeline.extract import OUT
from konnect.pipeline.llm import LLM, LLMError, StopLLM, Unmasked

REPLIES = "replies"
SECONDS = 3600


def run(data_dir, seconds=SECONDS, prompt=facts.PROMPT, only=None):
    """{called, reused, skipped, failed, stopped, notes}. prompt는 지시문 판(평가 score.py가 지난 판을 돌릴 때 바꾼다).
    only는 이 글들("게시판/글")만 늘 다시 정제한다(카테고리별 검토용, 10/26)."""
    data_dir = Path(data_dir)
    got = {"called": 0, "reused": 0, "skipped": 0, "failed": 0, "stopped": None, "notes": []}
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
        if only is None and (rec.get("extract") or {}).get("prompt") == prompt and rec["extract"].get("hash") == _hash(text):
            got["reused"] += 1
            continue
        todo.append((path, rec, ask, text))
    if not todo:
        return got
    system, llm = facts.system(prompt), LLM(seconds)
    with llm.client:
        for path, rec, ask, text in todo:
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
                            "extracted_at": datetime.now(KST).isoformat(timespec="seconds")},
            }
            swap_in(path, json.dumps(rec, ensure_ascii=False, indent=2))
    return got


def _hash(text):
    return hashlib.sha256(text.encode()).hexdigest()
