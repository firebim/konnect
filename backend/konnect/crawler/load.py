"""가공 결과를 공지 테이블 다섯에 넣는다(collect 명세 8절, 작업 목록 collect-process.md P9). `run --step load`가 부른다.

같은 글은 (게시판 key, 글번호)로 찾아 덮어써 notices.id가 바뀌지 않는다(8-1절). processed/를 폴더째 읽지 않고 이번 실행의
글 목록(process가 읽은 것)만 본다. 10/27 DB는 서버 밖(Supabase)이라 가린 칸만 넣고, 원본 본문과 파일 주소는 넣지 않는다.
넣는 칸(제목·부서·라벨·첨부 이름·추출 결과의 글자)은 AI로 보내기 직전과 같은 검사(text_ok)로 지금의 이름 목록과 한 번 더
본다. 보내지 않는 글(명단 글 등)은 그 검사를 거치지 않았고, 이름 목록은 가공 뒤에도 는다(P6 '남은 것' (3)).
"""

import json
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from konnect.core.tables import notices as t
from konnect.crawler.fetch import StopCrawl
from konnect.crawler.files import COUNTS, _files_list, _roster
from konnect.crawler.mask import NAMES_FILE, ai_names, clean_names, text_ok
from konnect.crawler.process import _in_test_period, _posted

MAIN = "www-notice-"  # cms 미러 글의 본교 글이 있는 게시판들(6-4절)
HIDDEN = "화면에서 뺌"
BOARD_COLUMNS = ("name", "site", "engine", "template", "list_url", "enabled", "files")
# 실행 기록의 문장 → crawl_runs.errors의 종류(8-2절). 문장에는 목록 링크 원문(mailto: 메일일 수 있음)이 들 수 있어 종류만 넣는다.
BOARD_ERRORS = (("쪽 목록을 받지 못", "list"), ("건을 받지 못했다", "detail"), ("쪽 수 상한", "page_limit"), ("이어 보기를", "resume_expired"))
STOPS = (  # 앞에서부터 본다. AI 추출 멈춤 문장 뒤에는 다른 종류의 낱말(실행 시간 상한, names.txt)이 붙는다.
    ("AI 추출을 멈췄다", "llm"), ("stop-429", "stop_429"), ("stop-many-403", "stop_many_403"),
    ("stop-warning", "stop_warning"), ("요청 수 상한", "request_limit"), ("실행 시간 상한", "time_limit"),
    ("앞 실행이 아직", "locked"), ("KONNECT_DATA_DIR", "data_dir"), ("폴더에 쓰지 못", "data_dir"), (NAMES_FILE, "names"),
    ("ai-names", "names"), ("AI 이름 파일", "names"),
)


def load(conn, boards, data_dir, posts):
    """boards(key → boards.yaml 한 줄, 끈 게시판 포함)와 logs/의 실행 기록, posts(이번 실행의 글)를 넣고 실행 기록에 남길
    dict를 돌려준다. 거래는 부르는 쪽이 확정한다.

    넣지 않는 글: 가리기가 놓친 표시(unmasked), 로그인·오류 화면 원본(final_url이 있고 템플릿 모름, screens), 가공 결과가
    아직 없는 글(unprocessed), 제목이나 원문 주소를 모르는 글(untitled), 넣을 칸이 검사에 걸린 글(leaked), 본교 글을 아직
    못 찾은 미러 글(notes). 이미 넣은 공지가 unmasked·screens·untitled·leaked가 되면 숨긴다(_hide). 글 하나의 파일이 깨졌거나
    DB가 그 줄을 받지 않으면 그 글만 되돌리고 failed에 남긴다. 시험 데이터 글은 글번호 없이 test_data_failed로 센다(DEC-021).
    템플릿 모름 글은 AI 이름 그물이 그 글에서 돌기 전(extract.net이 True가 아님)에는 추출 결과와 AI 카테고리를 넣지 않는다
    (10/18·10/20 사용자 정함). 끝으로 이미 넣은 공지 전부를 지금의 이름 목록으로 다시 본다(_sweep). 이름 목록을 읽지 못하면
    넣기 전에 StopCrawl을 낸다.
    """
    data_dir = Path(data_dir)
    try:  # 이름 목록 없이 검사하면 덜 가린 칸이 서버 밖 DB로 간다
        names = clean_names((data_dir / "state" / NAMES_FILE).read_text(encoding="utf-8-sig").splitlines())
    except (OSError, UnicodeDecodeError) as e:
        raise StopCrawl(
            f"state/{NAMES_FILE}를 읽지 못해 적재를 멈췄다. 가공(--step process)을 먼저 돌리거나 UTF-8로 다시 저장한다"
            f"({type(e).__name__})"
        ) from None
    log = {"notices": 0, "files": 0, "facts": 0, "hidden": 0, "unmasked": 0, "screens": 0, "unprocessed": 0,
           "untitled": [], "leaked": [], "failed": [], "test_data_failed": 0, "notes": []}
    _boards(conn, boards.values())
    _runs(conn, data_dir, log)
    # 미러 글은 같은 실행의 본교 글을 넣은 뒤에 본다.
    for post in sorted(posts, key=lambda p: "mirror_of" in p):
        try:
            with conn.begin_nested():  # 글 하나가 실패해도 다른 글은 넣는다. 안 그러면 고칠 때까지 실행마다 아무것도 못 넣는다.
                _post(conn, log, boards, data_dir, names, post)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, SQLAlchemyError) as e:  # 오류 문장에는 값이 들 수 있어 종류만
            if conn.invalidated:  # DB 연결이 끊겼다. 남은 글을 모두 '그 글의 파일을 보라'는 실패로 적지 않고 멈춘다.
                raise
            _bad(log, data_dir, post, "failed", f"({type(e).__name__})")
    _sweep(conn, data_dir, names, log)
    return log


def _post(conn, log, boards, data_dir, names, post):
    if "excluded" in post:  # 고정이 풀려 가공에서 빠졌다. 줄과 id는 이용자 기록이 가리켜 남기고 고정만 끈다(8-3절).
        conn.execute(t.notices.update().where(
            t.notices.c.board_key == post["key"], t.notices.c.post_no == post["no"]
        ).values(is_pinned=False))
        return
    folder = data_dir / "raw" / post["key"] / post["folder"]
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))  # process가 방금 읽은 파일이다
    if "mirror_of" in post:
        _mirror(conn, log, boards, data_dir, post, meta)
        return
    try:
        saved = json.loads((data_dir / "processed" / post["key"] / f"{post['folder']}.json").read_text(encoding="utf-8"))
    except FileNotFoundError:  # 가공 뒤에 받은 글
        saved = None
    if saved is None or "excluded" in saved:  # 가공 뒤에 받았거나 다시 고정된 글. 다음 가공이 가린 글을 쓴다.
        log["unprocessed"] += 1
        return
    extract, board = saved.get("extract") or {}, boards[post["key"]]
    # 칸 모양을 보기 전에 가른다. 손으로 고친 파일이 _files에서 깨져도 가리기가 놓친 글의 옛 줄은 숨는다.
    why = (
        "unmasked" if saved.get("unmasked")  # 가공이 이미 실패로 알렸다
        else "screens" if saved["template_unknown"] and meta.get("final_url")
        else "untitled" if not (saved["title"] and saved["url"])  # 대표 공지는 둘 다 빈 값이 아니다(8-1절)
        else None
    )
    facts, files = None, []
    if not why:
        early = saved["template_unknown"] and extract.get("net") is not True  # AI 이름 그물이 그 글에서 돌기 전
        # 명단 글은 추출 결과가 없다(8-3절). 명단 낱말을 늘린 뒤의 가공이 추출 전에 멈추면 옛 결과가 이어 써져 남는다.
        facts = None if early or _roster(saved["title"]) else saved.get("facts")
        files = _files(saved, meta, folder / "files")
        texts = [saved["title"], saved["dept"], saved["label"], *(f["name"] for f in files), *(_fact_texts(facts) if facts else [])]
        if not text_ok("\n".join(x for x in texts if x), names | clean_names(post["ocr_names"]) | _ai_names(data_dir, post)):
            why = "leaked"
    if why:
        log["hidden"] += _hide(conn, (t.notices.c.board_key == post["key"]) & (t.notices.c.post_no == post["no"]))
        if why in ("unmasked", "screens"):
            log[why] += 1
        else:
            _bad(log, data_dir, post, why)
        return
    nid = _notice(conn, post, {
        "title": saved["title"], "posted_at": saved["posted"] and date.fromisoformat(saved["posted"]),
        "dept": saved["dept"] or board["name"],  # board-v2·cms는 늘 비어 있다(10/18 사용자 정함)
        "board_label": saved["label"], "url": saved["url"], "raw_path": f"raw/{post['key']}/{post['folder']}",
        "is_pinned": saved["pinned"], "category": saved["category"] or (facts or {}).get("category"),
        # 그물 전에도 가공 값을 둔다. '원문 확인 필요'로 덮으면 programs가 원문 확인 칩을 끈다(10/20 사용자 정함).
        "info_location": saved["info_location"],
        "template_unknown": saved["template_unknown"], "test_data": saved["test_data"],
        "fetched_at": datetime.fromisoformat(meta["fetched_at"]),
    })
    conn.execute(t.notice_files.delete().where(t.notice_files.c.notice_id == nid))  # 다른 표가 가리키지 않는다(8-2절)
    if files:
        conn.execute(t.notice_files.insert(), [{"notice_id": nid, **f} for f in files])
    if facts:
        row = {
            "apply_start": extract["apply_start"], "apply_end": extract["apply_end"], "facts": facts,
            "model": extract["reply_model"], "prompt_version": extract["prompt"],
            "extracted_at": datetime.fromisoformat(extract["extracted_at"]),
        }
        stmt = insert(t.notice_facts).values(notice_id=nid, **row)
        conn.execute(stmt.on_conflict_do_update(index_elements=[t.notice_facts.c.notice_id], set_=row))
    else:  # 추출 결과가 없어졌다(명단 글이 됨, 그물이 다시 돌아야 함 등)
        conn.execute(t.notice_facts.delete().where(t.notice_facts.c.notice_id == nid))
    log["notices"] += 1
    log["files"] += len(files)
    log["facts"] += bool(facts)


def _test_data(data_dir, post):
    return (data_dir / "test-raw" / post["key"] / post["folder"] / "meta.json").exists() or post.get("test_data")


def _bad(log, data_dir, post, kind, why=""):
    """넣지 못한 글을 kind 목록에 "게시판 key 글번호"로 남긴다. 시험 데이터 글이면 글번호 없이 센다(DEC-021)."""
    if _test_data(data_dir, post):
        log["test_data_failed"] += 1
    else:
        log[kind].append(f"{post['key']} {post['no']}{why}")


def _ai_names(data_dir, post):
    """mask.ai_names. 읽지 못하면 적재를 멈춘다. 그 문장에 글 폴더가 들므로 시험 데이터 글이면 내지 않는다(DEC-021)."""
    try:
        return ai_names(data_dir, post)
    except StopCrawl:
        where = "시험 데이터 글 하나" if _test_data(data_dir, post) else f"state/ai-names/{post['key']}/{post['folder']}.txt"
        raise StopCrawl(f"AI 이름 파일({where})을 읽지 못해 적재를 멈췄다. 메모장에서 인코딩을 UTF-8로 다시 저장한다") from None


def _hide(conn, where):
    """이미 넣은 공지가 넣으면 안 되는 상태가 됐으면 숨기고 글자 칸을 비운다. 줄과 id는 이용자 기록이 가리켜 남긴다. programs는
    '화면에서 뺌'을 목록·상세에서 뺀다. 다음 가공에서 검사를 지나면 덮어써 다시 보인다(10/20 사용자 정함). 새로 숨겼으면 1이다."""
    row = conn.execute(
        select(t.notices.c.id, t.notices.c.category, t.notices.c.title, t.boards.c.name)
        .join(t.boards, t.boards.c.key == t.notices.c.board_key).where(where)
    ).one_or_none()
    if row is None:
        return 0
    conn.execute(t.notices.update().where(t.notices.c.id == row.id).values(
        category=HIDDEN, title=None, board_label=None, dept=row.name,
    ))
    conn.execute(t.notice_files.delete().where(t.notice_files.c.notice_id == row.id))
    conn.execute(t.notice_facts.delete().where(t.notice_facts.c.notice_id == row.id))
    return int((row.category, row.title) != (HIDDEN, None))


def _sweep(conn, data_dir, names, log):
    """이미 넣은 공지 전부의 글자 칸을 지금의 이름 목록으로 다시 보고 걸린 것을 숨긴다. 이번 목록에 없거나(다른 게시판·읽지
    못한 원본) 이번에 실패한 글의 옛 줄도 이름 목록이 늘면 덜 가린 채 남기 때문이다(① 보안 리뷰, 10/21 사용자 정함). 글별
    포스터·AI 이름은 그 글을 다시 가공할 때만 늘어 그때 _post가 본다. 걸린 글은 leaked로 알린다(9절 '가리기가 놓친 글')."""
    posts, texts = {}, {}
    for r in conn.execute(select(
        t.notices.c["id", "board_key", "post_no", "raw_path", "test_data", "title", "dept", "board_label"], t.boards.c.name,
    ).join(t.boards, t.boards.c.key == t.notices.c.board_key)):
        posts[r.id] = {"key": r.board_key, "no": r.post_no, "folder": r.raw_path.rsplit("/", 1)[-1], "test_data": r.test_data}
        # 부서가 빈 글에 채운 게시판 이름은 가린 칸이 아니다. _post도 보지 않는다. 세 글자 이름이 그 속에서 맞으면 게시판 글이 다 숨는다.
        texts[r.id] = [r.title, r.dept if r.dept != r.name else None, r.board_label]
    for r in conn.execute(select(t.notice_files.c.notice_id, t.notice_files.c.name).where(t.notice_files.c.name.is_not(None))):
        texts[r.notice_id].append(r.name)
    for r in conn.execute(select(t.notice_facts.c.notice_id, t.notice_facts.c.facts)):
        texts[r.notice_id] += _fact_texts(r.facts)
    for nid, found in texts.items():
        if not text_ok("\n".join(x for x in found if x), names):
            log["hidden"] += _hide(conn, t.notices.c.id == nid)
            _bad(log, data_dir, posts[nid], "leaked")


def _fact_texts(facts):
    """추출 결과의 글자 칸(facts.mask_facts가 가리는 칸)."""
    majors = [m for c in facts["conds"] if isinstance(c["value"], dict) for m in c["value"].get("majors", [])]
    return [
        facts["summary"], facts["info"], facts["program_name"], *(cell for row in facts["fields"] for cell in row),
        *(task["text"] for task in facts["tasks"]), *(c["text"] for c in facts["conds"]), *majors,
    ]


def _boards(conn, boards):
    """boards.yaml로 덮어쓴다. 파일에서 지운 게시판은 공지가 가리키므로 지우지 않고 끈다(8-2절)."""
    rows = [{"key": b["key"], **{c: b[c] for c in BOARD_COLUMNS}} for b in boards]
    stmt = insert(t.boards)
    conn.execute(stmt.on_conflict_do_update(index_elements=[t.boards.c.key], set_={c: stmt.excluded[c] for c in BOARD_COLUMNS}), rows)
    conn.execute(t.boards.update().where(t.boards.c.key.not_in([r["key"] for r in rows])).values(enabled=False))


def _runs(conn, data_dir, log):
    """logs/의 실행 기록 가운데 아직 넣지 않은 것을 넣는다. 읽지 못한 기록은 메모를 남기고 건너뛴다(실행마다 알린다).
    shortcut: 실행마다 logs/ 전체를 보낸다(1년 약 1,500줄). 느려지면 DB의 started_at을 먼저 읽어 뺀다."""
    rows = []
    for path in sorted((data_dir / "logs").glob("*.json")):
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
            row = {
                "started_at": datetime.fromisoformat(run["started_at"]),
                "finished_at": None if run.get("finished_at") is None else datetime.fromisoformat(run["finished_at"]),
                "step": run["step"], "status": run["status"], "requests": run.get("requests") or 0,
                "new_posts": {b["key"]: b["new"] for b in run.get("boards") or [] if "new" in b}, "errors": _errors(run),
            }
            # 한 문장으로 넣으므로 줄 하나가 NOT NULL·자료형·범위에 걸리면 모두 들어가지 않는다. 미리 거른다.
            if not (isinstance(row["step"], str) and isinstance(row["status"], str) and type(row["requests"]) is int
                    and 0 <= row["requests"] < 2**31):
                raise TypeError("step·status·requests 모양이 다르다")
            rows.append(row)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            log["notes"].append(f"logs/{path.name}을 읽지 못해 crawl_runs에 넣지 않았다({type(e).__name__})")
    if rows:
        try:
            with conn.begin_nested():  # 그래도 DB가 받지 않는 값(손으로 넣은 NaN·NUL 등)이 있으면 공지는 넣고 알린다
                conn.execute(insert(t.crawl_runs).on_conflict_do_nothing(), rows)  # 이미 넣은 실행은 다시 넣지 않는다
        except SQLAlchemyError as e:
            if conn.invalidated:
                raise
            log["notes"].append(f"logs/의 실행 기록을 crawl_runs에 넣지 못했다({type(e).__name__}). 손으로 고친 기록을 고치거나 지운다")


def _errors(run):
    """실행 기록 → {"boards": {게시판 key: [종류, …]}, "stop": 멈춘 이유의 종류 또는 None}. 맞는 종류가 없으면 other다."""
    found = {}

    def add(key, kind):
        found.setdefault(key, {})[kind] = None  # 순서를 지키며 겹치지 않게

    for b in run.get("boards") or []:
        if b.get("error"):
            add(b["key"], next((k for word, k in BOARD_ERRORS if word in b["error"]), "other"))
        if any("이어 보기를" in note for note in b.get("notes") or []):  # 같은 실행의 뒤 오류가 error를 덮어도 notes에 남는다
            add(b["key"], "resume_expired")
        for kind in ("template_unknown", "unreadable", "test_data_failed"):
            if b.get(kind):
                add(b["key"], kind)
    facts, images, done, ocr = (run.get(k) or {} for k in ("facts", "images", "load", "ocr"))
    for where in facts.get("unmasked", []) + done.get("leaked", []):
        add(where.split()[0], "unmasked")
    for where in facts.get("failed", []) + done.get("failed", []):
        add(where.split()[0], "other")
    for where in done.get("untitled", []):
        add(where.split()[0], "template_unknown")
    # 이미지·포스터 글자 오류는 게시판별이 아니라서, 받지·읽지 못한 글의 메모("<key> <글 폴더>번 글 …")로 게시판을 찾는다
    keys = {b["key"] for b in run.get("boards") or []}
    for part, kind, bad in ((images, "images", images.get("error")), (ocr, "other", ocr.get("failed") or ocr.get("error"))):
        for note in part.get("notes", []) if bad else []:
            if note.split()[0] in keys:
                add(note.split()[0], kind)
    reason, skipped = run.get("reason"), (run.get("skipped_hosts") or {}).values()
    stop = next((k for word, k in STOPS if word in reason), "other") if reason else (
        "stop_403" if run.get("stop_403") else "tls" if any("TLS" in s for s in skipped) else None
    )
    return {"boards": {key: list(kinds) for key, kinds in found.items()}, "stop": stop}


def _files(saved, meta, folder):
    """meta.json의 files(받지 않은 것 포함) 가운데 가린 글(processed/)에 주소가 남은 줄만, 첨부 이름은 가린 값으로 돌려준다.
    가리기가 주소를 지운 줄(주소 검사에 걸림)은 넣지 않는다. 손으로 고쳐 상태 값이 틀린 줄도 넣지 않는다."""
    images = {u for u in saved["images"] if u}
    names = {f["url"]: f["name"] for f in saved["files"] if f["url"]}
    rows = []
    for ord_, e in enumerate(_files_list(meta) or []):
        kind, url = e.get("kind"), e["url"]
        if e.get("status") not in COUNTS or not ((kind == "image" and url in images) or (kind == "file" and url in names)):
            continue
        rows.append({
            "ord": ord_, "kind": kind, "name": names.get(url) if kind == "file" else None, "type": e.get("type"),
            "size": e.get("size"), "status": e["status"], "has_text": _has_text(folder, e.get("text")),
        })
    return rows


def _has_text(folder, name):
    """뽑은 글자가 있는가. 포스터 글자 읽기(P8)는 글자가 없는 장에도 빈 .txt를 남긴다. programs는 이 값으로 원문 확인 칩을
    끄므로(needs_original) 빈 파일은 거짓이다. files/ 밖을 가리키는 이름(손으로 고친 meta.json)도 거짓이다."""
    if not (isinstance(name, str) and Path(name).name == name):
        return False
    try:
        return bool((folder / name).read_text(encoding="utf-8", errors="replace").strip())
    except OSError:
        return False


def _mirror(conn, log, boards, data_dir, post, meta):
    """cms 미러 글은 본교 글(www-notice-* 게시판의 그 글번호)을 대표로 둔다. 미러와 본교 글이 1건으로 센다(6-4절).
    미러 글은 가린 글(processed/)이 없어 글자 칸을 넣지 않는다(라벨도 비운다). 화면에는 대표인 본교 글이 보인다."""
    mains = [key for key in boards if key.startswith(MAIN)]
    rep = conn.scalar(
        select(t.notices.c.rep_id)
        .where(t.notices.c.board_key.in_(mains), t.notices.c.post_no == post["mirror_of"])
        .order_by(t.notices.c.id).limit(1)
    )
    if rep is None:  # 본교 글은 시험 기간 글이라 빠졌을 수 있어 그 글번호는 내지 않는다(DEC-021)
        # 고정 미러는 가공이 날짜를 보지 않고 넘긴다. test-raw/가 없는 PC에서도 시험 기간 글이면 글번호를 내지 않는다.
        test = _test_data(data_dir, post) or _in_test_period(_posted(None, meta))
        log["notes"].append(
            f"{post['key']}: 시험 데이터 미러 글 하나는 본교 글이 아직 없어 넣지 않았다" if test
            else f"{post['key']} {post['no']}: 본교 글이 아직 없어 넣지 않았다(본교 글번호는 그 글 meta.json의 mirror_of)"
        )
        return
    _notice(conn, post, {
        "title": None, "posted_at": None, "dept": boards[post["key"]]["name"], "board_label": None, "url": None,
        "raw_path": f"raw/{post['key']}/{post['folder']}", "is_pinned": meta["pinned"], "category": None,
        "info_location": None, "template_unknown": False, "test_data": False,
        "fetched_at": datetime.fromisoformat(meta["fetched_at"]),
    }, rep)
    log["notices"] += 1


def _notice(conn, post, values, rep=None):
    """(게시판 key, 글번호)로 찾아 덮어쓰고 id를 돌려준다. 새 공지는 번호를 먼저 받아 id와 rep_id에 같이 넣는다(자기가 대표).
    rep이 None이면 이미 있는 공지의 rep_id는 그대로 둔다(묶음은 다른 일이 바꾼다)."""
    nid = conn.scalar(select(t.notices.c.id).where(t.notices.c.board_key == post["key"], t.notices.c.post_no == post["no"]))
    if nid is None:
        nid = conn.scalar(select(func.nextval(func.pg_get_serial_sequence("notices", "id"))))
        conn.execute(t.notices.insert().values(id=nid, rep_id=rep or nid, board_key=post["key"], post_no=post["no"], **values))
    else:
        conn.execute(t.notices.update().where(t.notices.c.id == nid).values(**values, **({"rep_id": rep} if rep else {})))
    return nid
