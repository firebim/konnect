"""AI 추출. pipeline/ 기록(가린 글)을 llm-x(Qwen3)에 보내 facts·apply_start·apply_end(DB notice_facts 모양)를 더한다.

부르는 글: 중복 묶음의 대표이고 명단 글이 아니며, 지시문 판이나 보낸 글이 바뀐 글. AI 원답은 replies/<게시판>/<글>.txt에
따로 남겨 거름만 바뀌면 AI를 다시 부르지 않고 다시 읽을 수 있게 한다. AI가 가리기가 놓친 이름을 알려 주면 그 기록과 결과를
그 이름으로 가리고 state/ai-names/에 남긴다. 가린 글로 다시 부르지는 않는다.
"""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from konnect.pipeline import facts
from konnect.pipeline.common import KST, load_boards, swap_in
from konnect.pipeline.extract import OUT
from konnect.pipeline.llm import LLM, LLMError, StopLLM, Unmasked
from konnect.pipeline.mask import AI_NAMES, NAMES_FILE, clean_names, mask_line

REPLIES = "replies"
SECONDS = 3600


def run(data_dir, seconds=SECONDS):
    """{called, reused, skipped, failed, names_found, stopped, notes}."""
    data_dir = Path(data_dir)
    got = {"called": 0, "reused": 0, "skipped": 0, "failed": 0, "names_found": 0, "stopped": None, "notes": []}
    if not (os.environ.get("LLM_API_KEY", "").strip() and os.environ.get("LLM_BASE_URL", "").strip()):
        got["stopped"] = "LLM_API_KEY·LLM_BASE_URL이 없어 부르지 않았다"
        return got
    boards = {b["key"]: b["name"] for b in load_boards()}
    names = _names(data_dir / "state" / NAMES_FILE)
    todo = []
    for path in sorted((data_dir / OUT).glob("*/*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        rid = f"{rec['key']}/{rec['folder']}"
        if rec.get("rep", rid) != rid or rec.get("roster"):
            got["skipped"] += 1
            continue
        ask = rec.get("category") is None
        text = facts.user_text(rec, boards[rec["key"]], ask)
        if (rec.get("extract") or {}).get("prompt") == facts.PROMPT and rec["extract"].get("hash") == _hash(text):
            got["reused"] += 1
            continue
        todo.append((path, rec, ask, text))
    if not todo:
        return got
    system, llm = facts.system(), LLM(seconds, names)
    with llm.client:
        for path, rec, ask, text in todo:
            try:
                reply, model = llm.chat([{"role": "system", "content": system}, {"role": "user", "content": text}])
                answer, found = facts.read_reply(reply, ask, rec, text)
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
            ai_file = data_dir / "state" / AI_NAMES / rec["key"] / f"{rec['folder']}.txt"
            words = _names(ai_file)
            if new := found - words:  # 가리기가 놓친 이름: 기록과 결과를 가리고 남긴다
                words |= new
                swap_in(ai_file, "".join(f"{n}\n" for n in sorted(words)))
                got["names_found"] += 1
                for k in ("title", "label", "body"):
                    rec[k] = mask_line(rec[k], names, words)
                rec["texts"] = [t | {"text": mask_line(t["text"], names, words)} for t in rec["texts"]]
                text = facts.user_text(rec, boards[rec["key"]], ask)  # 다음 실행이 다시 부르지 않게 가린 글의 지문
            rec |= {
                "facts": facts.mask_facts(answer["facts"], names, words),
                "apply_start": answer["apply_start"], "apply_end": answer["apply_end"],
                "extract": {"prompt": facts.PROMPT, "model": model, "hash": _hash(text), "notes": answer["notes"],
                            "extracted_at": datetime.now(KST).isoformat(timespec="seconds")},
            }
            swap_in(path, json.dumps(rec, ensure_ascii=False, indent=2))
    return got


def _names(path):
    try:
        return clean_names(Path(path).read_text(encoding="utf-8-sig").splitlines())
    except FileNotFoundError:
        return set()


def _hash(text):
    return hashlib.sha256(text.encode()).hexdigest()
