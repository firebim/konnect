"""추출 시험 채점 묶음(collect 명세 7절, 작업 목록 collect-process.md P7 ②).

`python -m konnect.extract.judge --out <폴더>`가 가린 가공 결과(processed/)로 심판에게 줄 묶음을 <폴더>/batches/에 쓴다.
`--test-data`면 시험 데이터(test-processed/)로 만든다. 심판은 개발 담당의 Claude Code 구독이고 API를 부르지 않는다(DEC-918).
심판 지시문을 <폴더>/CLAUDE.md로, Claude Code 설정을 <폴더>/.claude/settings.json으로 둔다. 설정은 원본 폴더 읽기, 셸 명령,
웹, 서브에이전트, MCP 도구를 막고 answers/ 쓰기만 허용한다(DEC-942). 사람은 그 폴더에서만 Claude Code를 연다.
"""

import argparse
import json
import os
import random
import sys
from pathlib import Path

from konnect.crawler.boards import load_boards
from konnect.crawler.collect import REPO
from konnect.crawler.files import _roster
from konnect.crawler.mask import NAMES_FILE, ai_names, clean_names, text_ok
from konnect.extract.facts import KEYS, _fields, user_text

PROMPT = "judge-v1"  # 심판 지시문 버전 = prompts/ 파일 이름. 고치면 새 파일을 만든다.
BATCH = 10  # 묶음 하나의 글 수. 구독 사용량 한도에 걸려도 묶음 단위로 이어 한다(DEC-938).
# 심판 세션에서 막는 도구. 셸(Bash·PowerShell·Monitor)은 Read 규칙을 거치지 않고 파일을 읽고, 웹·MCP는 글을 밖으로 보낸다.
# Grep은 Read 규칙을 최선을 다해서만 따른다(Claude Code 권한 문서). 묶음 목록은 Glob으로 본다.
DENY = ["Bash", "PowerShell", "Monitor", "WebFetch", "WebSearch", "Agent", "Grep", "mcp__*"]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m konnect.extract.judge", description="추출 시험 채점 묶음을 만든다.")
    parser.add_argument("--out", required=True, help="묶음을 쓸 빈 폴더. 원본 폴더와 저장소 밖이어야 한다")
    parser.add_argument("--test-data", action="store_true", help="시험 데이터(test-processed/)로 만든다")
    args = parser.parse_args(argv)
    if not os.environ.get("KONNECT_DATA_DIR"):
        print("KONNECT_DATA_DIR가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.")
        return 1
    data, out = Path(os.environ["KONNECT_DATA_DIR"]).resolve(), Path(args.out).resolve()
    # 원본 폴더 안이면 설정이 묶음 읽기까지 막고, 원본 폴더를 품으면 Claude Code가 작업 폴더로 원본을 읽는다.
    if out.is_relative_to(data) or data.is_relative_to(out) or out.is_relative_to(REPO) or "onedrive" in str(out).lower():
        print(f"--out은 원본 폴더({data})와 저장소 밖이고 OneDrive가 아니어야 한다: {out}")
        return 1
    if out.exists() and any(out.iterdir()):  # 옛 답(answers/)이 새 묶음과 섞이지 않게
        print(f"--out 폴더가 비어 있지 않다. 채점마다 새 폴더를 쓴다: {out}")
        return 1
    batch, left = items(data, args.test_data)
    for n in range(0, len(batch), BATCH):
        _write(out / "batches" / f"{n // BATCH + 1:03}.json", {"items": batch[n:n + BATCH]})
    _write(out / ".claude" / "settings.json", settings(data))
    (out / "CLAUDE.md").write_text(
        (Path(__file__).parent / "prompts" / f"{PROMPT}.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (out / "answers").mkdir()
    print(
        f"묶음 {-(-len(batch) // BATCH)}개(글 {len(batch)}건). 뺀 글: 추출 결과 없음 {left['no_facts']}건, 명단 "
        f"{left['roster']}건, 시험 데이터 표시 {left['test_data']}건, 게시일 모름 {left['date_unknown']}건, 가리기 검사 "
        f"{left['unmasked']}건\n{out}에서만 Claude Code를 열고, 폴더를 믿는지 묻는 창에서 믿는다고 답한 뒤(answers/ 쓰기 "
        "허용은 그때부터 적용된다) '채점 시작'이라고 쓴다. 먼저 claude.ai/settings/data-privacy-controls에서 모델 개선에 "
        "쓰기를 꺼 둔다(DEC-918)."
    )
    return 0


def items(data, test_data):
    """(묶음에 넣을 글 목록, 뺀 글 수). 글은 {id, info_location, text(추출에 보낸 글), answer(후보 답)}다.

    AI 추출 결과(facts)가 없는 글(미러, 명단, 제목·본문 없음, 로그인 화면, 가리기가 놓침, 추출 실패·아직 안 함)은 뺀다.
    명단 글은 심판에게도 보내지 않는다(DEC-1094). 추출이 지운 결과지만 제목으로 한 번 더 본다. 다듬기 묶음(processed/)은
    test_data 글과 게시일을 끝내 모르는 글을 뺀다(DEC-1007, DEC-1012). 보낼 글은 추출 앞 검사처럼 이름 목록과 그 글의 AI
    이름으로 다시 본다(DEC-024). 이름 목록을 손으로 늘렸을 수 있다. id는 섞은 뒤의 차례이고 글번호는 넣지 않는다(DEC-021).
    섞어서 다듬기 묶음의 앞 몇 개만 채점해도 여러 게시판 글이 들어간다.
    """
    names = clean_names((data / "state" / NAMES_FILE).read_text(encoding="utf-8").splitlines())
    left, batch = dict.fromkeys(("no_facts", "roster", "test_data", "date_unknown", "unmasked"), 0), []
    for board in load_boards():
        for path in sorted((data / f"{'test-' if test_data else ''}processed" / board["key"]).glob("*.json")):
            post = json.loads(path.read_text(encoding="utf-8"))
            why = (
                "no_facts" if "facts" not in post else "roster" if _roster(post["title"])
                else "test_data" if not test_data and post["test_data"]
                else "date_unknown" if not test_data and post["posted"] is None
                else "unmasked" if not text_ok("\n".join(_fields(post)), names | ai_names(data, post)) else None
            )
            if why:
                left[why] += 1
                continue
            facts, ext, rule = post["facts"], post["extract"], post["category"]
            batch.append({
                "info_location": post["info_location"],
                "text": user_text(post, board["name"], rule is None)[0],  # 추출(P6)이 보낸 글 그대로
                "answer": {
                    "apply_start": ext["apply_start"], "apply_end": ext["apply_end"],
                    "category": rule or facts.get("category"), "category_by": "AI" if rule is None else "규칙",
                    **{k: facts[k] for k in KEYS},
                },
            })
    random.Random(0).shuffle(batch)
    return [{"id": f"{n:04}", **item} for n, item in enumerate(batch, 1)], left


def settings(data):
    return {
        "permissions": {
            "defaultMode": "dontAsk",  # 허용 규칙에 없는 도구는 묻지 않고 거부한다
            "allow": ["Edit(/answers/**)"],  # 설정 파일 기준 경로. Edit 규칙이 Write도 덮는다
            "deny": [*DENY, f"Read({rule_path(data)})"],  # 사용자 설정의 allow보다 먼저다
        },
        "autoMemoryEnabled": False,  # 시험 글을 메모리에 남기지 않는다
        "disableAllHooks": True,  # 사용자 훅이 심판 지시문에 다른 지시를 섞지 않게
    }


def rule_path(path):
    """원본 폴더 전체를 가리키는 Claude Code 경로 규칙. Windows 경로는 C:\\x → //c/x/** 모양이다(권한 문서)."""
    drive = [path.drive.rstrip(":").lower()] if path.drive else []
    return "//" + "/".join([*drive, *path.parts[1:]]) + "/**"


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
