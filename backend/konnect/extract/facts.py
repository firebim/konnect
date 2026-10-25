"""AI 추출(collect 명세 6-6, 6-7절, 작업 목록 collect-process.md P6). 가공(`run --step process`)이 extract를 부른다.

보낼 글은 가린 글(processed/)로 만든다. 답의 JSON은 칸마다 검사해, 모양이 틀리거나 빠진 칸은 "모름"이나 빈 값으로 두고
메모(칸 이름만)를 남긴다. 추측으로 "대상 아님"을 만들지 않게(ETL-084) 읽지 못한 조건은 버리지 않고 '해석 못 함'으로 둔다.
결과는 processed/<key>/<글 폴더>.json의 KEPT 칸에 쓴다. facts(6-7절의 키), extract(지시문 버전, 요청한 모델, 응답이 알려 준
모델, 보낸 글의 해시, 추출한 시각, 모집 시작·마감, 메모, 이름 그물을 돌렸다는 net), extract_failures(실패 횟수),
unmasked(가리기가 놓친 글)다. 같은 호출에서 받은 남은 이름(AI 이름 그물)은 state/ai-names/에 그 글의 것으로만 둔다.
"""

import hashlib
import json
import os
import re
import time
from datetime import date, datetime
from pathlib import Path

from konnect.crawler.boards import RULE_CATEGORIES
from konnect.crawler.files import _roster
from konnect.crawler.mask import (
    NAME_END, NAMES_FILE, NOT_NAMES, PLACEHOLDERS, SPOTS, _plain, _swap_in, add_ai_names, ai_names, clean_names,
    mask_post, mask_text, text_ok,
)
from konnect.extract.llm import LLM, TIMEOUT, LLMError, StopLLM, Unmasked

PROMPT = "facts-v8"  # 지시문 버전 = prompts/ 파일 이름. 지시문을 고치면 새 파일을 만든다(ETL-086).
KEPT = ("facts", "extract", "extract_failures", "unmasked")  # P6이 쓰는 칸. 가리기가 원본에서 새로 쓸 때 이어 쓴다.
LIMIT = 8000  # 보내는 글자 수 상한(P5 리뷰). 본문 중앙값은 267자다. 넘으면 앞만 보낸다(10/18 사용자 정함).
KEYS = ("summary", "info", "fields", "tasks", "conds", "nationality", "notice_type", "program_name", "not_for_students")
CATEGORIES = (*RULE_CATEGORIES, "한국어·문화", "화면에서 뺌")
NATIONALITY = ("any", "intl_only", "local_only", "모름")
NOTICE_TYPES = ("모집", "안내", "결과", "모름")
STATUSES = ("재학", "휴학", "졸업예정")
LANG_TESTS = {"TOEIC": 990, "TOEFL iBT": 120, "IELTS": 9, "TOEIC Speaking": 200, "OPIc": 0}  # 시험 → 점수 상한
GRADES = {"TOEIC Speaking", "OPIc"}  # 글자 등급('Lv.6', 'IM2')도 받는 시험
# 글자 등급의 모양(OPIc NL~AL, TOEIC Speaking Lv.1~8). 글자 값은 가리지 않으므로 아무 글자나 받으면 번호·이름이 남는다.
GRADE = re.compile(r"(?i:N[LMH]|I[LH]|IM[1-3]?|A[LMH]|Lv\.? ?[1-8])")
# user_text가 붙이는 틀 줄의 낱말. 이름으로 받으면 ③의 보내기 직전 검사에서 틀 줄이 늘 걸려 그 글이 숨는다.
FRAME = "게시판 제목 게시일 부서 분류 첨부 카테고리 정하기 예 아니오 본문 포스터 글자 모름"
# 값을 쓰지 않는 종류. self(학생이 스스로 확인)·always(국민대 학부 재학생이면 늘 맞음)·not_cond(조건이 아님, 버림)는
# facts-v8부터다(2026-10-24-fewer-check-verdicts.md).
NO_VALUE = {"course", "history", "unresolved", "none", "self", "always", "not_cond"}
WHEN = re.compile(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")  # date.fromisoformat은 주 날짜(2026-W44-2)도 받는다
NAME = re.compile("[가-힣]{2,4}")
THINK = re.compile(r"<think>.*?</think>", re.S)
EMPTY_PARENS = re.compile(r"\(\W*\)")  # 자리 표시를 뺀 뒤 남은 '()', '(, )'


def system():
    return (Path(__file__).parent / "prompts" / f"{PROMPT}.md").read_text(encoding="utf-8")


def extract(data_dir, boards, posts, deadline, now, test_data=False):
    """이번 실행의 글(posts, process가 읽은 것)을 가린 글(processed/)로 AI에 보내 결과를 쓰고, 실행 기록에 남길 dict를 돌려준다.

    processed/를 폴더째 읽지 않는다(빠진 옛 글을 지우지 않는다). 지시문 버전, 요청한 모델(LLM.model), 보낸 글의 해시가 같은
    글은 다시 부르지 않는다. 다만 이번 실행에서 응답이 알려 준 모델이 저장된 값과 다르면 다시 부른다(model_changed). 실패한
    글은 횟수를 남겨 다음 실행에서 맨 뒤로 보내고, 옛 결과가 있으면 남긴다(10/18 사용자 정함). 미러 글, 제목·본문이 없는 글,
    명단 글(2026-10-18-roster-body-not-to-ai.md), 로그인·오류 화면 원본(final_url이 있고 템플릿 모름)은 보내지 않는다(skipped).
    deadline(time.monotonic 값)까지 새 호출을 마칠 여유(TIMEOUT)가 없으면 남은 글은 다음 실행에 넘긴다(left, 실패 아님).
    보낼 글에 가리기가 놓친 모양이 있는 글은 부르지 않는 실행에서도 실행마다 unmasked 표시를 붙인다(적재가 거른다).
    돌려주는 dict의 failed·unmasked에는 "게시판 key 글번호"와 오류 문장만 쓰고, 시험 데이터 글(DEC-021)은 test_data_failed·
    test_data_unmasked로 수만 센다. stopped는 AI 추출을 멈춘 이유(StopLLM, 설정·지시문 문제)다. LLM_API_KEY·LLM_BASE_URL이
    둘 다 없으면 부르지 않고 note만 남긴다(10/18 사용자 정함).
    AI 이름 그물: 답의 남은 이름 가운데 새 이름은 그 글의 state/ai-names/ 파일에 더하고, 그 글을 원본(posts)에서 바로 다시
    가려 쓴다. 보낸 글이 바뀌므로 그 글은 다음 실행에 가린 글로 한 번 더 불린다. names_found는 새 이름을 찾은 글 수다(이름은
    쓰지 않는다). extract.net은 그물이 글 전체를 봤으면 True, 앞 LIMIT자만 봤으면 False다(P9는 True일 때만 템플릿 모름 글의
    본문을 적재한다). 답에 names 목록이 없어 그물이 돌지 않았거나 ② 때 추출해 net 칸이 없는 결과는 다시 부른다.
    test_data면 시험 데이터 가공(P7)이라 test-processed/와 test-raw/를 읽는다.
    """
    log = {"called": 0, "reused": 0, "model_changed": 0, "skipped": 0, "left": 0, "failed": [], "unmasked": [],
           "test_data_failed": 0, "test_data_unmasked": 0, "names_found": 0, "stopped": None, "note": None}
    data_dir = Path(data_dir)
    names = clean_names((data_dir / "state" / NAMES_FILE).read_text(encoding="utf-8").splitlines())  # 가리기가 방금 썼다
    board_names, pre = {b["key"]: b["name"] for b in boards}, "test-" if test_data else ""
    todo = []  # (글, processed/ 경로, 가린 글, 그 글의 이름 목록, 게시판 이름, 카테고리를 묻는지, 보낼 글, 잘랐는지, 해시)
    for post in posts:
        if "mirror_of" in post:
            continue
        path = data_dir / f"{pre}processed" / post["key"] / f"{post['folder']}.json"
        saved = json.loads(path.read_text(encoding="utf-8"))
        meta = data_dir / f"{pre}raw" / post["key"] / post["folder"] / "meta.json"  # process가 방금 읽은 파일이다
        if not (saved["title"] or saved["body"]) or _roster(saved["title"]) or (
            saved["template_unknown"] and json.loads(meta.read_text(encoding="utf-8-sig")).get("final_url")
        ):
            if KEPT & saved.keys():
                _write(path, _without(saved))
            log["skipped"] += 1
            continue
        board, ask = board_names[post["key"]], saved["category"] is None  # 규칙이 못 정한 글만 카테고리를 묻는다
        # 그 글의 포스터 이름과 AI 이름도 더한다(10/18 사용자 정함). 보내기 직전 검사(LLM)에는 넘기지 않는다(틀 줄이 걸린다).
        ai = ai_names(data_dir, post)
        own = names | clean_names(post["ocr_names"]) | ai
        text, cut = user_text(saved, board, ask)
        # 적재(P9)가 이 표시로 거르므로 부르지 않는 글(설정 없음, 시간 남김, 그대로 둘 글)도 실행마다 본다. 자르기 전
        # 글의 칸 전체를 보고 틀 줄은 보지 않는다(가리기가 틀 줄의 게시판 이름을 가리지 않아 그 글이 늘 숨는다).
        if not text_ok("\n".join(_fields(saved)), own):
            _unmasked(log, path, saved, post)
            continue
        digest, old = hashlib.sha256(text.encode()).hexdigest(), saved.get("extract")
        # 그물이 보지 않은 글이 됐다. 다시 부르지 못해도(실패, 설정 없음, 시간 남김) P9가 본문을 적재하지 않게 표시를 뗀다.
        if isinstance(old, dict) and "net" in old and old.get("hash") != digest:
            saved = {**saved, "extract": {k: v for k, v in old.items() if k != "net"}}
            _write(path, saved)
        todo.append((post, path, saved, own, ai, board, ask, text, cut, digest))
    if not (os.environ.get("LLM_API_KEY", "").strip() or os.environ.get("LLM_BASE_URL", "").strip()):
        log["note"] = "LLM_API_KEY·LLM_BASE_URL이 없어 AI 추출을 건너뛰었다"
        return log
    prompt = system()
    # 이름 목록에 잘못 든 낱말이 지시문에 있으면 모든 글이 Unmasked로 숨는다. 글을 보내기 전에 멈춘다.
    if not text_ok(prompt, names):
        log["stopped"] = f"지시문에 state/{NAMES_FILE}의 낱말이나 개인정보 모양이 있다. 이름 목록에서 잘못 든 낱말을 지운다"
        return log
    try:
        llm = LLM(deadline - time.monotonic(), names)
    except ValueError as e:  # 키·주소가 틀렸거나 이름 목록에 빈칸이 든 줄이 있다. 오류 문장에 값은 없다.
        log["stopped"] = str(e)
        return log
    # 부를 글을 먼저, 그 안에서 실패한 글을 뒤로. 같으면 읽은 순서다.
    todo.sort(key=lambda t: (_fresh(t[2], llm.model, t[-1]), t[2].get("extract_failures", 0)))
    seen = None  # 이번 실행에서 응답이 알려 준 모델
    with llm.client:
        for i, (post, path, saved, own, ai, board, ask, text, cut, digest) in enumerate(todo):
            fresh = _fresh(saved, llm.model, digest)
            if fresh and (seen is None or saved["extract"].get("reply_model") == seen):
                log["reused"] += 1
                continue
            if time.monotonic() > deadline - TIMEOUT:
                _leave(log, todo[i:], llm.model)
                break
            log["model_changed"] += fresh
            failed = {**saved, "extract_failures": saved.get("extract_failures", 0) + 1}  # 옛 결과는 남긴다
            messages = [{"role": "system", "content": prompt}, {"role": "user", "content": text}]
            try:
                reply = llm.chat(messages, PROMPT)
                got, found = read_reply(reply.text, ask, saved, board)
            except Unmasked:
                _unmasked(log, path, saved, post)
                continue
            except StopLLM as e:  # 이 실행에서는 더 부르지 않는다. 오류 문장만 남긴다(예외 객체에 요청과 키가 있다).
                _write(path, failed)
                _failed(log, post, e)
                log["stopped"] = str(e)
                _leave(log, todo[i + 1:], llm.model)
                break
            except (LLMError, ValueError) as e:  # 이 글만 실패했다. ValueError는 답을 읽지 못한 것이다.
                _write(path, failed)
                _failed(log, post, e)
                continue
            seen = reply.model
            log["called"] += 1
            # 이름 목록에 있어도 두 글자 이름은 직함 앞에서만 가려지므로 그 글의 AI 이름에 없으면 새 이름이다. 이름 파일을
            # 먼저 쓴다. 다음 가리기가 원본에서 새로 쓸 때도 이 이름을 쓴다.
            if new := found - ai:
                add_ai_names(data_dir, post, new)
                ai, own = ai | new, own | new
                saved = mask_post(post, own, ai)  # 주소 검사까지 다시 한다
                log["names_found"] += 1
            _write(path, {
                **_without(saved),
                "facts": mask_facts(got["facts"], own, ai),
                "extract": {
                    "prompt": PROMPT, "model": llm.model, "reply_model": reply.model, "hash": digest,
                    "extracted_at": now().isoformat(timespec="seconds"), "apply_start": got["apply_start"],
                    "apply_end": got["apply_end"], "notes": got["notes"] + ([f"앞 {LIMIT:,}자만 보냄"] if cut else []),
                    **({"net": not cut} if got["net"] else {}),
                },
            })
    return log


def _fresh(saved, model, digest):
    """지시문 버전, 요청한 모델, 보낸 글의 해시가 저장된 결과와 같고 이름 그물을 돌렸는가(다시 부르지 않는다). 앞 LIMIT자만
    본 그물(net False)도 다시 불러 봐야 같으므로 돌린 것으로 본다."""
    old = saved.get("extract")
    return "facts" in saved and isinstance(old, dict) and isinstance(old.get("net"), bool) and (
        [old.get("prompt"), old.get("model"), old.get("hash")] == [PROMPT, model, digest]
    )


def _leave(log, rest, model):
    """멈춘 뒤 남은 글(rest)을 센다. 다시 부르지 않을 글은 그대로 둔 글이다."""
    fresh = sum(_fresh(t[2], model, t[-1]) for t in rest)
    log["reused"] += fresh
    log["left"] = len(rest) - fresh


def _unmasked(log, path, saved, post):
    """가리기(P2)가 놓친 것이라 다시 불러도 같다. 적재(P9)가 건너뛰게 표시하고 옛 결과는 지운다."""
    _write(path, {**_without(saved), "unmasked": True})
    if post["test_data"]:  # 시험 글번호는 기록에 내지 않는다(DEC-021)
        log["test_data_unmasked"] += 1
    else:
        log["unmasked"].append(f"{post['key']} {post['no']}")


def _failed(log, post, error):
    if post["test_data"]:
        log["test_data_failed"] += 1
    else:
        log["failed"].append(f"{post['key']} {post['no']}: {error}")


def _without(saved):
    return {k: v for k, v in saved.items() if k not in KEPT}


def _write(path, saved):
    _swap_in(path, json.dumps(saved, ensure_ascii=False, indent=2, default=str))  # 다시 가린 원본 글의 게시일은 date다


def carry(path, names, words=()):
    """옛 processed/ 파일(path)의 KEPT 칸. facts의 글자 칸은 names(이름 목록이 늘었을 수 있다)와 words(그 글의 AI 이름)로
    다시 가린다. 파일이 없거나 모양이 틀리면 빈 dict라 다음 추출이 다시 부른다. 가리기(write_processed)가 원본에서 새로 쓸 때
    부른다."""
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
        kept = {k: old[k] for k in KEPT if k in old}
        if "facts" in kept:
            kept["facts"] = mask_facts(kept["facts"], names, words)
        return kept
    except (OSError, ValueError, RecursionError, KeyError, TypeError, AttributeError):  # 반쯤 쓴 파일, 손으로 고친 파일
        return {}


def mask_facts(facts, names, words=()):
    """facts의 글자 칸을 전화·이메일·주민등록번호·학번과 names(그 글의 이름 목록)·words(그 글의 AI 이름, 낱말 경계로도)로
    가린 새 dict. AI가 숫자를 다시 써서 만든 번호 모양도 가린다. 요약·인원·요약 표·준비할 일·프로그램명은 read_reply처럼
    자리 표시를 빼고, 빈 요약 표 줄과 준비할 일은 뺀다(6-7절). 조건 문구와 학과 이름은 원문 문구라 가리기만 한다. 가린 뒤에도
    보내기 직전 검사(text_ok)에 걸리는 글자(가리기가 놓치는 줄로 나뉜 번호, 한글 메일)는 비운다."""
    def ok(text):
        return text if text is None or text_ok(text, names) else None

    def line(text):
        return ok(_line(mask_text(text, names, words))) if text else text

    def masked(text):
        return ok(mask_text(text, names, words)) if text else text

    tasks = [{**t, "text": line(t["text"])} for t in facts["tasks"]]
    conds = [{**c, "text": masked(c["text"])} for c in facts["conds"]]
    for c in conds:
        if isinstance(c["value"], dict) and "majors" in c["value"]:
            majors = [m for m in map(masked, c["value"]["majors"]) if m]
            c["value"] = {"majors": majors} if majors else "모름"
    return {
        **facts,
        **{k: line(facts[k]) for k in ("summary", "info", "program_name")},
        "fields": [cells for cells in ([line(c) for c in row] for row in facts["fields"]) if all(cells)],
        "tasks": [{**t, "ord": n} for n, t in enumerate((t for t in tasks if t["text"]), 1)],
        "conds": conds,
    }


def user_text(post, board, ask_category):
    """가린 글(post) 하나로 (보낼 글, 잘랐는지)를 만든다. board는 게시판 이름이다(경영대 기본값, ETL-088).
    게시일은 연도 없는 날짜를 읽는 데 쓴다. 틀 줄은 '본문:' 앞에만 둔다(지시문이 그 뒤를 모두 공지 글로 본다).
    명단 글은 본문의 학생 이름·학번 표를 가리지 못해 보내지 않는다(2026-10-18-roster-body-not-to-ai.md). 부르는 쪽이 먼저
    거르므로, 들어오면 '답 못 읽음'(ValueError)과 섞이지 않게 RuntimeError다."""
    if _roster(post["title"]):
        raise RuntimeError("명단 글은 AI로 보내지 않는다(부르기 전에 거른다)")
    lines = [
        f"게시판: {board}", f"제목: {post['title'] or ''}", f"게시일: {post['posted'] or '모름'}",
        f"부서: {post['dept'] or ''}", f"분류: {post['label'] or ''}",
        f"첨부: {', '.join(f['name'] for f in post['files'] if f['name'])}",
        f"카테고리 정하기: {'예' if ask_category else '아니오'}", "본문:", post["body"] or "",
    ]
    for i, text in enumerate(post["ocr"], 1):
        if text:
            lines += [f"포스터 {i} 글자:", text]
    text = "\n".join(lines)
    return text[:LIMIT], len(text) > LIMIT


def read_reply(text, ask_category, post, board):
    """답 글자를 ({apply_start, apply_end, facts, notes, net}, 남은 이름 집합)으로 읽는다. JSON 객체가 없으면 ValueError다.
    net은 답에 names 목록이 있었는가(그물이 돌았는가)다.

    facts에는 KEYS가 늘 있고, 카테고리를 물은 글(ask_category)에만 category가 더 있다(6-7절). 글자 칸은 자리 표시만 뺐고
    가리지 않았다(쓰는 쪽이 가린다). 이름은 보낸 글(post)의 칸(제목·부서·라벨·첨부 이름·본문·OCR 글자)에 앞뒤가 끊긴
    낱말로 있는 한글 2~4자 가운데 이름이 아닌 낱말과 틀 줄·게시판 이름(board)의 낱말을 뺀 것만 받는다(그 글에만 쓴다,
    10/18 사용자 정함).
    """
    text = THINK.sub("", text)
    try:  # NaN·Infinity는 표준 JSON이 아니라 jsonb에 못 넣는다. 빈 값으로 읽어 칸 검사가 거른다.
        got = json.loads(text[text.index("{"):text.rindex("}") + 1], parse_constant=lambda _: None)
    except (ValueError, RecursionError):  # 괄호가 없으면 index도 ValueError다
        got = None
    if not isinstance(got, dict):
        raise ValueError("답에서 JSON 객체를 읽지 못함")
    try:  # 짝 없는 대리 글자(\ud800)는 processed/에 쓸 때 실행 전체를 멈춘다
        json.dumps(got, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("답에 UTF-8로 쓸 수 없는 글자가 있음") from None
    notes = []

    def take(key, check, default):
        if key not in got:
            notes.append(f"{key} 없음")
            return default
        value = check(got[key])
        if value is _BAD:
            notes.append(f"{key} 모양이 틀림")
            return default
        return value

    facts = {
        "summary": take("summary", _line, None),
        "info": take("info", _line, None),
        "fields": take("fields", lambda v: _rows(v, notes), []),
        "tasks": take("tasks", lambda v: _tasks(v, notes), []),
        "conds": take("conds", lambda v: _conds(v, notes), []),
        "nationality": take("nationality", lambda v: v if v in NATIONALITY else _BAD, "모름"),
        "notice_type": take("notice_type", lambda v: v if v in NOTICE_TYPES else _BAD, "모름"),
        "program_name": take("program_name", _line, None),
        "not_for_students": take("not_for_students", lambda v: v if v is None or isinstance(v, bool) else _BAD, None),
    }
    if facts["nationality"] in ("local_only", "intl_only") and not any(
        w in "\n".join(_fields(post)) for w in ("외국", "국적", "내국", "유학생")
    ):  # 국적 말이 없는 글을 국적으로 한정하면 공지가 숨는다(facts-v6 다듬기 1바퀴)
        notes.append("nationality 글에 국적 말이 없어 모름으로 바꿈")
        facts["nationality"] = "모름"
    if ask_category:
        facts["category"] = take("category", lambda v: v if v is None or v in CATEGORIES else _BAD, None)
        if facts["category"] == "화면에서 뺌" and post.get("info_location", "본문") != "본문":
            # 이미지·첨부 속 내용을 못 본 채 화면에서 빼면 모집 글이 숨는다(P7 ④ 채점). 빈 값은 빠지지 않는다(6-5절).
            notes.append("category 이미지·첨부 글을 화면에서 뺌으로 둠, 빈 값으로 바꿈")
            facts["category"] = None
    names = take("names", lambda v: v if isinstance(v, list) else _BAD, None)
    result = {"apply_start": take("apply_start", _when, None), "apply_end": take("apply_end", _when, None),
              "net": names is not None}
    # 가리기와 같은 가리기용 사본에서 본다. 원문에서 보면 보이지 않는 글자(U+200B) 너머 한글을 낱말 끝으로 잘못 본다.
    words, frame = _plain("\n".join(_fields(post)))[0], f"{FRAME} {board}"
    names = {
        n for n in names or ()
        if isinstance(n, str) and NAME.fullmatch(n) and n not in NOT_NAMES and n not in PLACEHOLDERS
        # 앞뒤가 끊긴 낱말만. 조각(학생지원팀의 '생지원', 가명장학금의 '가명장')을 받으면 다시 가릴 때 다른 낱말이 깨진다.
        and _word(n, words) and not _word(n, frame)
    }
    return {**result, "facts": facts, "notes": notes}, names


def _fields(post):
    """보낼 글에 넣는 글의 칸(제목·부서·라벨·첨부 이름·본문·포스터 글자) 가운데 빈 것을 뺀 목록. 틀 줄은 없다."""
    fields = [post["title"], post["dept"], post["label"], *(f["name"] for f in post["files"]), post["body"], *post["ocr"]]
    return [f for f in fields if f]


def _word(name, text):
    return re.search(rf"(?<![가-힣]){name}{NAME_END}", text)


_BAD = object()  # 모양이 틀린 값


def _line(value):
    """한 줄 글. 가린 자리 표시를 빼고(6-7절) 빈칸을 줄인다. 남는 것이 없으면 None."""
    if value is None:
        return None
    if not isinstance(value, str):
        return _BAD
    return " ".join(EMPTY_PARENS.sub("", SPOTS.sub("", value)).split()) or None


def _when(value):
    if value is None:
        return None
    try:
        ok = isinstance(value, str) and WHEN.fullmatch(value) and datetime.fromisoformat(value)
    except ValueError:  # 2026-02-30
        ok = False
    return value if ok else _BAD


def _rows(value, notes):
    """요약 표. 자리 표시를 빼고 항목이나 내용이 빈 줄(연락처만 있던 줄)은 뺀다."""
    if not isinstance(value, list):
        return _BAD
    rows = []
    for i, row in enumerate(value):
        if not (isinstance(row, list) and len(row) == 2 and all(isinstance(c, str) for c in row)):
            notes.append(f"fields[{i}] 모양이 틀림")
        elif all(cells := [_line(c) for c in row]):
            rows.append(cells)
    return rows


def _tasks(value, notes):
    """준비할 일. ord는 받은 순서로 1부터 다시 매긴다. 날짜가 틀리면 빈 값이다."""
    if not isinstance(value, list):
        return _BAD
    tasks = []
    for i, task in enumerate(value):
        text = _line(task.get("text")) if isinstance(task, dict) else _BAD
        if text is _BAD:
            notes.append(f"tasks[{i}] 모양이 틀림")
            continue
        day = task.get("date")
        if day is not None and _day(day) is None:
            notes.append(f"tasks[{i}].date 모양이 틀림")
            day = None
        if text:
            tasks.append({"ord": len(tasks) + 1, "date": day, "text": text})
    return tasks


def _day(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) and DAY.fullmatch(value) else None
    except ValueError:
        return None


def _conds(value, notes):
    """지원 조건. 모르는 종류나 모양이 틀린 조건은 버리면 판정에서 조건이 빠져 지원 가능으로 보이므로 '해석 못 함'으로
    둔다. 값이 틀리면 "모름"이다(6-7절)."""
    if not isinstance(value, list):
        return _BAD
    conds = []
    for i, cond in enumerate(value):
        kind = cond.get("type") if isinstance(cond, dict) else None
        kind = kind if isinstance(kind, str) else None  # 목록·dict는 표에서 찾을 때 TypeError다
        text = cond.get("text") if isinstance(cond, dict) else cond
        text = text if isinstance(text, str) else None
        if kind not in CHECKS and kind not in NO_VALUE:
            notes.append(f"conds[{i}] 종류가 틀림")
            conds.append({"type": "unresolved", "text": text, "value": None})
            continue
        if kind == "not_cond":  # 선발 방식·인원·제출 규칙처럼 지원 자격이 아닌 문장
            continue
        got = None if kind in NO_VALUE else cond.get("value")
        if kind in CHECKS and got != "모름":
            got = CHECKS[kind](got)
            if got is None:
                notes.append(f"conds[{i}].value 모양이 틀림")
                got = "모름"
        if _too_narrow(kind, text or "", got):
            notes.append(f"conds[{i}] 좁게 읽기 쉬운 조건이라 해석 못 함으로 둠")
            kind, got = "unresolved", None
        conds.append({"type": kind, "text": text, "value": got})
    return conds


def _too_narrow(kind, text, value):
    """지시문이 일러도 모델이 좁게 읽어 공지를 숨긴 모양(P7 ④ 다듬기 채점). '해석 못 함'은 늘 확인 필요라 숨지 않는다."""
    return (
        kind == "admission_year" and "졸업" in text and not any(w in text for w in ("입학", "학번"))  # 졸업 시기를 입학년도로
        or kind == "major" and isinstance(value, dict) and any("무관" in m for m in value["majors"])  # '전공 무관'을 학과로
        # 졸업자도 받는 공지를 졸업예정만으로 뽑은 모양(심판이 좁다고 봄). programs는 졸업생을 판정하지 않아(PLAN-402)
        # 숨기지는 않고 재학·휴학의 지원 불가를 확인 필요로 바꿀 뿐이다. facts-v4 결과에 들어 있어 둔다(P7 ④ 리뷰, 작업 목록)
        or kind == "status" and "졸업자" in text
        # 점수(160점)를 등급(Lv.6)으로 바꾸다 한 단계 높게 잡는다
        or kind == "lang" and isinstance(value, dict) and isinstance(value["tests"].get("TOEIC Speaking"), str) and "점" in text
        # 아래는 facts-v6 다듬기 1바퀴(10/24)에서 공지를 숨긴 모양이다. 지시문에도 같은 줄을 넣었다.
        or kind == "grade" and any(w in text for w in ("되는", "예정", "기준"))  # 다음 학기 기준 학년을 지금 학년으로
        or kind in ("grade", "major") and any(w in text for w in ("관심", "추천", "권장", "환영"))  # 권하는 문장을 조건으로
        or kind == "major" and any(w in text for w in ("별도", "제외"))  # 빼는 학과를 대상 학과로
        or kind == "status" and "제외" in text  # 빼는 학적만 쓴 글을 '재학만'으로
        # 아래는 facts-v7 다듬기 2바퀴(10/24)에서 공지를 숨긴 모양이다. 지시문 줄은 v6에 이미 있다.
        or kind == "gpa" and isinstance(value, dict) and value["scope"] == "cumulative"
        and re.search(r"\d{4}\s*년\s*\d\s*학기|직전|최근|지난\s*학기", text)  # 한 학기 평점을 누적 평점으로
        or kind == "status" and "졸업(예정)" in text  # 졸업자도 받는 글을 졸업예정만으로
        or kind == "status" and "선발 후" in text  # 선발된 뒤 지킬 일을 학적 조건으로
        # facts-v8: 졸업(졸업자·졸업예정·대졸)을 말하는 문구는 재학생에게 늘 맞지 않으므로 '늘 충족'으로 받지 않는다
        or kind == "always" and ("졸업" in text or "대졸" in text)
    )


def _int(value, low, high):
    return type(value) is int and low <= value <= high  # bool은 int지만 숫자가 아니다


def _range(low, high):
    def check(v):
        if isinstance(v, dict) and all(x is None or _int(x, low, high) for x in (v.get("min"), v.get("max"))):
            a, b = v.get("min"), v.get("max")
            if (a, b) != (None, None) and (a is None or b is None or a <= b):
                return {"min": a, "max": b}
        return None
    return check


def _one(key, low, high):
    return lambda v: {key: v[key]} if isinstance(v, dict) and _int(v.get(key), low, high) else None


def _majors(v):
    majors = v.get("majors") if isinstance(v, dict) else None
    ok = isinstance(majors, list) and majors and all(isinstance(m, str) and m.strip() for m in majors)
    return {"majors": [m.strip() for m in majors]} if ok else None


def _status(v):
    allowed = v.get("allowed") if isinstance(v, dict) else None
    ok = isinstance(allowed, list) and allowed and all(s in STATUSES for s in allowed)
    return {"allowed": list(dict.fromkeys(allowed))} if ok else None


def _gpa(v):
    if isinstance(v, dict) and type(v.get("min")) in (int, float) and 0 < v["min"] <= 4.5:
        if v.get("scope") in ("cumulative", "last"):
            return {"min": v["min"], "scope": v["scope"]}
    return None


def _lang(v):
    tests = v.get("tests") if isinstance(v, dict) else None
    # 범위 밖 점수(IELTS 65)를 받으면 모든 학생이 미충족이 된다(ETL-084).
    ok = isinstance(tests, dict) and tests and all(
        name in LANG_TESTS and (
            type(score) in (int, float) and 0 < score <= LANG_TESTS[name]
            or name in GRADES and isinstance(score, str) and GRADE.fullmatch(score.strip())
        )
        for name, score in tests.items()
    )
    return {"tests": tests} if ok else None


CHECKS = {
    "major": _majors, "grade": _range(1, 6), "semesters": _range(0, 16), "status": _status, "gpa": _gpa,
    "credits": _one("min", 1, 30), "admission_year": _range(1990, 2100), "income": _one("max", 0, 10),
    "lang": _lang, "topik": _one("min", 1, 6),
}
