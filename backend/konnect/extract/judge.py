"""추출 시험 채점 묶음과 심판 답 모으기(collect 명세 7절, 작업 목록 collect-process.md P7 ②·③).

`python -m konnect.extract.judge --out <폴더>`가 가린 가공 결과(processed/)로 심판에게 줄 묶음을 <폴더>/batches/에 쓴다.
`--test-data`면 시험 데이터(test-processed/)로 만든다. 심판은 개발 담당의 Claude Code 구독이고 API를 부르지 않는다(DEC-918).
심판 지시문을 <폴더>/CLAUDE.md로, Claude Code 설정을 <폴더>/.claude/settings.json으로, 무엇으로 만들었는지를 made.json으로
둔다. 사람은 그 폴더에서 RUN 명령으로 심판을 돌린다. --restricted는 사용자·프로젝트 설정 파일을 무시하고(--settings만 쓴다)
명령 실행 도구를 없애고 파일 도구를 그 폴더 안에 묶으며, --strict-mcp-config는 MCP 도구를 뺀다. 설정은 원본 폴더 읽기도
막고 answers/ 쓰기만 허용한다(DEC-942). -p와 --no-session-persistence라 화면에는 심판의 마지막 글(건수)만 나오고 세션
기록이 남지 않는다. 심판을 돌린 뒤 `--score <폴더>`가 답을 모아 숫자를 낸다(score).
"""

import argparse
import hashlib
import json
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path

from konnect.crawler.boards import load_boards
from konnect.crawler.collect import REPO, check_data_dir
from konnect.crawler.fetch import StopCrawl
from konnect.crawler.files import _roster
from konnect.crawler.mask import NAMES_FILE, ai_names, clean_names, text_ok
from konnect.extract import facts
from konnect.programs.judge import DEPARTMENT_NAMES, STATUSES, _score

PROMPT = "judge-v2"  # 심판 지시문 버전 = prompts/ 파일 이름. 고치면 새 파일을 만든다.
BATCH = 10  # 묶음 하나의 글 수. 구독 사용량 한도에 걸려도 묶음 단위로 이어 한다(DEC-938).
CHARS = 15000  # 묶음 하나의 글자 수 상한(글 JSON). Claude Code Read 한 번은 25,000토큰까지 읽는다. 넘는 글 하나는 혼자 둔다.
# 심판 세션에서 막는 도구와 쓰기. --restricted가 이미 빼는 셸·WebFetch도, 플래그 없이 연 세션을 위해 적는다. 웹·MCP는
# 글을 밖으로 보내고, Grep은 Read 규칙을 최선을 다해서만 따른다(Claude Code 권한 문서). 묶음 목록은 Glob으로 본다.
DENY = [
    "Bash", "PowerShell", "Monitor", "WebFetch", "WebSearch", "Agent", "Grep", "mcp__*",
    "Edit(./CLAUDE.md)", "Edit(./.claude/**)", "Edit(./batches/**)",
]
RUN = (
    'claude -p --model opus --restricted --strict-mcp-config --no-session-persistence --settings .claude/settings.json '
    '--append-system-prompt-file CLAUDE.md "채점 시작"'
)
VERDICTS = ("맞음", "틀림", "판단 불가")
# 심판 답의 칸(지시문 '답 파일'). conds는 후보 조건마다 판정한 목록이라 따로 본다.
FIELDS = (
    "apply_start", "apply_end", "category", "summary", "info", "fields", "tasks", "conds_missing", "nationality",
    "notice_type", "program_name", "not_for_students",
)
HIDES = ("category", "apply_end", "nationality")  # 틀리면 narrower(숨기는 쪽인가)를 답하는 칸. 조건 하나하나도 그렇다(7절)
# programs가 지원 불가로 판정하지 않는 조건 종류(4-3절: 늘 확인 필요, none은 조건 없음). 좁게 틀려도 공지가 숨지 않는다.
NO_FAIL = ("course", "history", "unresolved", "none")
LEFT = {  # 묶음에서 뺀 글(items)의 까닭
    "no_facts": "추출 결과 없음", "old_extract": "다시 추출 필요(지시문 버전이나 보낸 글이 다름)", "roster": "명단",
    "test_data": "시험 데이터", "date_unknown": "게시일 모름", "unmasked": "가리기 검사",
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m konnect.extract.judge", description="추출 시험 채점 묶음을 만들고 답을 모은다.")
    todo = parser.add_mutually_exclusive_group(required=True)
    todo.add_argument("--out", help="묶음을 쓸 빈 폴더. 원본 폴더와 저장소 밖이어야 한다")
    todo.add_argument("--score", help="심판 답을 모아 숫자를 낼 채점 폴더(--out으로 만든 폴더)")
    parser.add_argument("--test-data", action="store_true", help="시험 데이터(test-processed/)로 만든다")
    parser.add_argument("--changed-from", help="--out과 함께. 이 채점 폴더의 묶음과 보낸 글·후보 답이 같은 글은 뺀다")
    args = parser.parse_args(argv)
    if not os.environ.get("KONNECT_DATA_DIR"):
        print("KONNECT_DATA_DIR가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.")
        return 1
    data = Path(os.environ["KONNECT_DATA_DIR"]).resolve()
    if args.score:
        return score(Path(args.score).resolve(), data)
    out = Path(args.out).resolve()
    # 원본 폴더 안이면 설정이 묶음 읽기까지 막고, 원본 폴더를 품으면 심판이 작업 폴더로 원본을 읽는다. 저장소(다른 클론·
    # worktree 포함) 안이면 그 저장소의 지시문이 섞이고 묶음이 커밋될 수 있다.
    try:
        check_data_dir(out)
        inside = out.is_relative_to(data) or data.is_relative_to(out)
    except StopCrawl:
        inside = True
    if inside:
        print(f"--out은 원본 폴더({data})와 저장소 밖이고 OneDrive가 아니어야 한다: {out}")
        return 1
    if out.exists() and any(out.iterdir()):  # 옛 답(answers/)이 새 묶음과 섞이지 않게
        print(f"--out 폴더가 비어 있지 않다. 채점마다 새 폴더를 쓴다: {out}")
        return 1
    if not args.test_data and not (data / "test-raw").is_dir():
        # 없을 때 가공한 결과는 시험 데이터에도 있는 글에 test_data 표시가 없다(작업 목록 P7, P1 리뷰).
        print("test-raw/가 없는 원본 폴더라 다듬기 묶음을 만들지 않는다. test-raw/가 있는 원본 폴더의 가공 결과로 만든다")
        return 1
    changed = None
    if args.changed_from:
        prev = Path(args.changed_from).resolve()
        if not (prev / "made.json").is_file():
            print(f"--changed-from은 --out으로 만든 채점 폴더여야 한다: {prev}")
            return 1
    found, left, models = items(data, args.test_data)
    if args.changed_from:
        found, models, changed = _changed(found, models, prev)
    batches, size = [[]], 0
    for item in found:
        n = len(json.dumps(item, ensure_ascii=False))
        if batches[-1] and (len(batches[-1]) == BATCH or size + n > CHARS):
            batches, size = [*batches, []], 0
        batches[-1].append(item)
        size += n
    batches = [b for b in batches if b]
    for n, batch in enumerate(batches, 1):
        _write(out / "batches" / f"{n:03}.json", {"items": batch})
    _write(out / ".claude" / "settings.json", settings(data))
    (out / "CLAUDE.md").write_text(
        (Path(__file__).parent / "prompts" / f"{PROMPT}.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (out / "answers").mkdir()
    _write(out / "made.json", {
        "facts": facts.PROMPT, "judge": PROMPT, "test_data": args.test_data, "items": len(found), "batches": len(batches),
        "models": dict(Counter(models)), "left": left, **({"changed_from": changed} if changed else {}),
    })
    print(
        f"묶음 {len(batches)}개(글 {len(found)}건). 뺀 글: {_left(left)}\n"
        "먼저 claude.ai/settings/data-privacy-controls에서 모델 개선에 쓰기를 꺼 둔다(DEC-918). "
        f"그다음 {out}에서 아래 명령을 남은 묶음이 없을 때까지 되풀이한다.\n{RUN}"
    )
    return 0


def items(data, test_data):
    """(묶음에 넣을 글 목록, 뺀 글 수, 넣은 글의 응답 모델 목록). 글은 {id, info_location, text(추출에 보낸 글), answer(후보
    답)}다.

    AI 추출 결과(facts)가 없는 글(미러, 명단, 제목·본문 없음, 로그인 화면, 가리기가 놓침, 추출 실패·아직 안 함)은 뺀다.
    지시문 버전이나 보낸 글(해시)이 지금과 다른 옛 결과도 뺀다(다시 부르지 못했거나, 그물이 이름을 더 가렸거나, 지시문을
    올린 뒤 아직 다 다시 부르지 못한 글). 섞으면 어느 지시문을 채점했는지 흐려진다. 명단 글은 심판에게도 보내지 않는다
    (DEC-1094). 추출이 지운 결과지만 제목으로 한 번 더 본다. 다듬기 묶음(processed/)은 test_data 글, test-raw/에도 있는 글,
    게시일을 끝내 모르는 글을 뺀다(DEC-1007, DEC-1012). 보낼 글은 추출 앞 검사처럼 이름 목록, 그 글의 포스터 이름과 AI
    이름으로 다시 보고(DEC-024), 답의 글자 칸은 그 이름으로 다시 가린다. 이름 목록을 손으로 늘렸을 수 있다. id는 섞은 뒤의
    차례이고 글번호는 넣지 않는다(DEC-021). 섞어서 다듬기 묶음의 앞 몇 개만 채점해도 여러 게시판 글이 들어간다.
    """
    names = clean_names((data / "state" / NAMES_FILE).read_text(encoding="utf-8").splitlines())
    pre = "test-" if test_data else ""
    left = dict.fromkeys(("no_facts", "old_extract", "roster", "test_data", "date_unknown", "unmasked"), 0)
    found, models = [], []
    for board in load_boards():
        for path in sorted((data / f"{pre}processed" / board["key"]).glob("*.json")):
            post = json.loads(path.read_text(encoding="utf-8"))
            if "facts" not in post or _roster(post["title"]):  # 명단 글은 보낼 글을 만들지 않는다(user_text)
                left["roster" if "facts" in post else "no_facts"] += 1
                continue
            ext, rule = post["extract"], post["category"]
            text = facts.user_text(post, board["name"], rule is None)[0]  # 추출(P6)이 보낸 글
            raw = data / f"{pre}raw" / board["key"] / path.stem
            if [ext.get("prompt"), ext.get("hash")] != [facts.PROMPT, hashlib.sha256(text.encode()).hexdigest()]:
                why = "old_extract"
            elif not test_data and (post["test_data"] or (data / "test-raw" / board["key"] / path.stem / "meta.json").exists()):
                why = "test_data"
            elif not test_data and post["posted"] is None:
                why = "date_unknown"
            else:
                meta = json.loads((raw / "meta.json").read_text(encoding="utf-8-sig"))
                ocr = meta.get("ocr_names")  # process처럼, 손으로 고쳐 모양이 다르면 버린다
                own = names | clean_names(n for n in ocr if isinstance(n, str)) if isinstance(ocr, list) else names
                ai = ai_names(data, post)
                why = None if text_ok("\n".join(facts._fields(post)), own | ai) else "unmasked"
            if why:
                left[why] += 1
                continue
            got = facts.mask_facts(post["facts"], own | ai, ai)
            models.append(ext.get("reply_model"))
            found.append({
                "info_location": post["info_location"],
                "text": text,
                "answer": {
                    "apply_start": ext["apply_start"], "apply_end": ext["apply_end"],
                    "category": rule or got.get("category"), "category_by": "AI" if rule is None else "규칙",
                    **{k: got[k] for k in facts.KEYS},
                },
            })
    random.Random(0).shuffle(found)
    return [{"id": f"{n:04}", **item} for n, item in enumerate(found, 1)], left, models


def _changed(found, models, prev):
    """(앞 채점 폴더 prev의 묶음과 보낸 글·후보 답이 다른 글, 그 응답 모델, {folder, unchanged})를 돌려준다.
    unchanged는 같은 글의 prev 쪽 id다. 그 글의 판정은 prev의 답을 그대로 쓴다. 남은 글의 id는 1부터 다시 매긴다."""
    def key(item):
        return json.dumps([item["text"], item["answer"]], ensure_ascii=False, sort_keys=True)

    before = {}
    for path in sorted((prev / "batches").glob("*.json")):
        for item in json.loads(path.read_text(encoding="utf-8"))["items"]:
            before[key(item)] = item["id"]
    kept, kept_models, unchanged = [], [], []
    for item, model in zip(found, models):
        if key(item) in before:
            unchanged.append(before[key(item)])
        else:
            kept.append(item)
            kept_models.append(model)
    kept = [{**item, "id": f"{n:04}"} for n, item in enumerate(kept, 1)]
    return kept, kept_models, {"folder": str(prev), "unchanged": sorted(unchanged)}


def score(folder, data):
    """채점 폴더의 심판 답을 모아 칸별 판정 수(맞음 비율), "모름" 비율, 잘못 숨긴 공지 수를 낸다(7절, ETL-092).

    답이 있는 묶음만 센다(다듬기는 앞 묶음 몇 개만 채점한다). "모름" 비율은 후보 답이 "모름"으로 둔 값(국적, 공지 유형,
    조건 값)의 비율이다. 잘못 숨긴 공지는 HIDES 칸이 틀림이고 narrower이거나, programs가 지원 불가로 판정할 수 있는
    조건(_can_fail) 하나가 그런 글이다. 나머지 조건만 좁게 틀린 글은 늘 확인 필요로 보여 숨지 않으므로 narrow_unknown으로
    따로 센다. 이미지·첨부에 기대는 글
    (정보 위치가 '본문'이 아닌 글)은 심판이 그 내용을 판단 불가로 두므로 따로 센다. 답이 지시문 모양과 다르면 아무것도 쓰지
    않는다. 결과(근거 문장 포함)는 원본 폴더 scores/에 쓰고, 화면에는 숫자만 낸다(시험 글을 보지 않는다).
    """
    try:
        check_data_dir(data)  # 가린 시험 글의 근거 문장을 쓰므로 원본처럼 저장소·OneDrive 밖이어야 한다(5절)
    except StopCrawl as e:
        print(e)
        return 1
    made = json.loads((folder / "made.json").read_text(encoding="utf-8"))
    paths = sorted((folder / "batches").glob("*.json"))
    verdicts = {k: Counter() for k in (*FIELDS, "conds")}
    unknown, answers = Counter(), []
    hidden = not_body = hidden_not_body = narrow_unknown = conds = scored = 0
    for path in paths:
        if not (folder / "answers" / path.name).exists():
            continue
        batch = json.loads(path.read_text(encoding="utf-8"))["items"]
        try:
            got = json.loads((folder / "answers" / path.name).read_text(encoding="utf-8-sig"))["items"]
            _check(batch, got)
        except (ValueError, KeyError, TypeError, AttributeError) as e:  # 판정 글은 내지 않는다
            print(f"answers/{path.name}이 지시문의 답 모양과 다르다({type(e).__name__}: {e}). 그 파일을 지우고 심판을 다시 돌린다")
            return 1
        scored += 1
        answers += got
        for item, a in zip(batch, got):
            cand = item["answer"]
            for k in FIELDS:
                verdicts[k][a[k]["verdict"]] += 1
            verdicts["conds"].update(c["verdict"] for c in a["conds"])
            unknown.update(k for k in ("nationality", "notice_type") if cand[k] == "모름")
            unknown["conds"] += sum(c.get("value") == "모름" for c in cand["conds"])
            conds += len(cand["conds"])
            hides = any(_narrower(a[k]) for k in HIDES) or any(
                _narrower(v) and _can_fail(c) for c, v in zip(cand["conds"], a["conds"])
            )
            away = item["info_location"] != "본문"
            hidden += hides
            narrow_unknown += not hides and any(_narrower(v) for v in a["conds"])
            not_body += away
            hidden_not_body += hides and away
    if not scored:
        print(f"답이 있는 묶음이 없다: {folder / 'answers'}")
        return 1
    n = len(answers)
    result = {
        "batches": len(paths), "scored_batches": scored, "items": n,
        "hidden": hidden, "not_body": not_body, "hidden_not_body": hidden_not_body, "narrow_unknown": narrow_unknown,
        "verdicts": {k: dict(c) for k, c in verdicts.items()},
        "unknown": {"nationality": [unknown["nationality"], n], "notice_type": [unknown["notice_type"], n],
                    "conds": [unknown["conds"], conds]},
        "folder": str(folder), "made": made, "answers": answers,
    }
    out = data / "scores" / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    _write(out, result)
    pct = lambda a, b: f"{a / b:.0%}" if b else "-"  # noqa: E731
    print(
        f"채점한 묶음 {scored}/{len(paths)}개, 글 {n}건. 잘못 숨긴 공지 {hidden}건"
        f"(정보 위치가 본문이 아닌 글 {not_body}건 중 {hidden_not_body}건), "
        f"조건을 좁게 뽑았지만 확인 필요로 보여 숨지 않는 글 {narrow_unknown}건\n"
        "칸별 맞음 비율(맞음/틀림/판단 불가): " + ", ".join(
            f"{k} {pct(c['맞음'], c.total())} ({c['맞음']}/{c['틀림']}/{c['판단 불가']})" for k, c in verdicts.items()
        ) + "\n"
        "후보 답의 \"모름\" 비율: " + ", ".join(f"{k} {pct(*v)} ({v[0]}/{v[1]})" for k, v in result["unknown"].items())
        + f"\n묶음에서 뺀 글: {_left(made['left'])}\n결과(근거 문장 포함): {out}"
    )
    # 심판이 보지 않은 시험 글이 있으면 0건 판정에 쓰지 않는다. no_facts(추출 실패)는 미러·로그인 화면과 한 수라 가려내지
    # 못한다. 가공 실행 기록의 test_data_failed를 따로 본다(④).
    if made["test_data"] and (scored < len(paths) or made["left"]["old_extract"] or made["left"]["unmasked"]):
        print("시험 데이터인데 답이 없는 묶음이나 다시 추출·가리기 검사로 뺀 글이 있어 이 숫자로 잘못 숨긴 공지 0건을 판정하지 않는다")
    return 0


def _narrower(v):
    return v["verdict"] == "틀림" and v["narrower"]


def _can_fail(cond):
    """후보 조건이 programs에서 누군가에게 지원 불가가 될 수 있는가(4-3절, programs.judge.cond_state). 값이 "모름"이거나
    직전 학기 평점, 학과 목록 밖 이름이 든 학과(DIFF-256), 기준 값을 읽지 못하는 어학은 늘 확인 필요다. 학적은 판정받는
    학적(재학·휴학·졸업예정, 졸업생은 판정하지 않는다 PLAN-402) 가운데 떨어지는 것이 있어야 한다."""
    kind, value = cond["type"], cond.get("value")
    if kind in NO_FAIL or not isinstance(value, dict):  # 값이 "모름"인 조건
        return False
    match kind:
        case "gpa":
            return value.get("scope") != "last"
        case "major":
            return all(m in DEPARTMENT_NAMES for m in value["majors"])
        case "lang":
            return all(_score(t, x) is not None for t, x in value["tests"].items())
        case "status":
            ok = value["allowed"]
            return any(s not in ok and not (s == "졸업예정" and "재학" in ok) for s in STATUSES)
    return True


def _left(left):
    return ", ".join(f"{LEFT[k]} {n}건" for k, n in left.items())


def _check(batch, got):
    """심판 답이 지시문 '답 파일' 모양인지 본다. 틀리면 ValueError. 틀린 HIDES 칸·조건에 narrower가 없으면 숨기는지 셀 수 없다."""
    if [a["id"] for a in got] != [item["id"] for item in batch]:
        raise ValueError("글 id나 차례가 묶음과 다르다")
    for item, a in zip(batch, got):
        if not isinstance(a["conds"], list) or len(a["conds"]) != len(item["answer"]["conds"]):
            raise ValueError(f"{a['id']}: conds 판정 수가 후보 조건 수와 다르다")
        for k, v in [*((k, a[k]) for k in FIELDS), *(("conds", c) for c in a["conds"])]:
            if v["verdict"] not in VERDICTS or not isinstance(v.get("evidence"), str):
                raise ValueError(f"{a['id']}: {k}의 verdict가 맞음·틀림·판단 불가가 아니거나 evidence가 없다")
            if v["verdict"] == "틀림" and k in (*HIDES, "conds") and not isinstance(v.get("narrower"), bool):
                raise ValueError(f"{a['id']}: 틀린 {k}에 narrower가 없다")


def settings(data):
    return {
        "permissions": {
            "defaultMode": "dontAsk",  # 허용 규칙에 없는 도구는 묻지 않고 거부한다
            "allow": ["Edit(./answers/**)"],  # 작업 폴더 기준 경로. Edit 규칙이 Write도 덮는다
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
