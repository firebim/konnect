"""가공 결과를 공지 테이블 다섯에 넣는다(collect 명세 8절, 작업 목록 collect-process.md P9). `run --step load`가 부른다.

같은 글은 (게시판 key, 글번호)로 찾아 덮어써 notices.id가 바뀌지 않는다(8-1절). processed/를 폴더째 읽지 않고 이번 실행의
글 목록(process가 읽은 것)만 본다. 10/27 DB는 서버 밖(Supabase)이라 가린 칸만 넣고, 원본 본문과 파일 주소는 넣지 않는다.
넣는 칸(제목·부서·라벨·첨부 이름)은 AI로 보내기 직전과 같은 검사(text_ok)로 한 번 더 본다. 보내지 않는 글(명단 글 등)은
그 검사를 거치지 않았다(P6 '남은 것' (3)).
"""

import json
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from konnect.core.tables import notices as t
from konnect.crawler.fetch import StopCrawl
from konnect.crawler.files import COUNTS, _files_list
from konnect.crawler.mask import NAMES_FILE, ai_names, clean_names, text_ok

MAIN = "www-notice-"  # cms 미러 글의 본교 글이 있는 게시판들(6-4절)
BOARD_COLUMNS = ("name", "site", "engine", "template", "list_url", "enabled", "files")
# 실행 기록의 문장 → crawl_runs.errors의 종류(8-2절). 문장에는 목록 링크 원문(mailto: 메일일 수 있음)이 들 수 있어 종류만 넣는다.
BOARD_ERRORS = (("쪽 목록을 받지 못", "list"), ("건을 받지 못했다", "detail"), ("쪽 수 상한", "page_limit"), ("이어 보기를", "resume_expired"))
STOPS = (
    ("stop-429", "stop_429"), ("stop-many-403", "stop_many_403"), ("stop-warning", "stop_warning"),
    ("요청 수 상한", "request_limit"), ("실행 시간 상한", "time_limit"), ("앞 실행이 아직", "locked"),
    ("KONNECT_DATA_DIR", "data_dir"), ("폴더에 쓰지 못", "data_dir"), (NAMES_FILE, "names"), ("ai-names", "names"),
    ("AI 추출을 멈췄다", "llm"),
)


def load(conn, boards, data_dir, posts):
    """boards(key → boards.yaml 한 줄, 끈 게시판 포함)와 logs/의 실행 기록, posts(이번 실행의 글)를 넣고 실행 기록에 남길
    dict를 돌려준다. 거래는 부르는 쪽이 확정한다.

    넣지 않는 글: 가리기가 놓친 표시(unmasked), 로그인·오류 화면 원본(final_url이 있고 템플릿 모름, screens), 가공 결과가
    아직 없는 글(unprocessed), 제목이나 원문 주소를 모르는 글(untitled), 넣을 칸이 검사에 걸린 글(leaked), 본교 글을 아직
    못 찾은 미러 글(notes). untitled·leaked의 시험 데이터 글은 글번호 없이 test_data_failed로 센다(DEC-021).
    템플릿 모름 글은 AI 이름 그물이 그 글에서 돌기 전(extract.net이 True가 아님)에는 '원문 확인 필요'로 두고 추출 결과를
    넣지 않는다(10/18 사용자 정함). 이름 목록을 읽지 못하면 넣기 전에 StopCrawl을 낸다.
    """
    data_dir = Path(data_dir)
    try:  # 이름 목록 없이 검사하면 덜 가린 칸이 서버 밖 DB로 간다
        names = clean_names((data_dir / "state" / NAMES_FILE).read_text(encoding="utf-8-sig").splitlines())
    except (OSError, UnicodeDecodeError) as e:
        raise StopCrawl(
            f"state/{NAMES_FILE}를 읽지 못해 적재를 멈췄다. 가공(--step process)을 먼저 돌리거나 UTF-8로 다시 저장한다"
            f"({type(e).__name__})"
        ) from None
    log = {"notices": 0, "files": 0, "facts": 0, "unmasked": 0, "screens": 0, "unprocessed": 0, "untitled": [],
           "leaked": [], "test_data_failed": 0, "notes": []}
    _boards(conn, boards.values())
    _runs(conn, data_dir, log)
    # 미러 글은 같은 실행의 본교 글을 넣은 뒤에 본다.
    for post in sorted(posts, key=lambda p: "mirror_of" in p):
        folder = data_dir / "raw" / post["key"] / post["folder"]
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))  # process가 방금 읽은 파일이다
        if "mirror_of" in post:
            _mirror(conn, log, boards[post["key"]], post, meta)
            continue
        try:
            saved = json.loads((data_dir / "processed" / post["key"] / f"{post['folder']}.json").read_text(encoding="utf-8"))
        except FileNotFoundError:  # 가공 뒤에 받은 글
            log["unprocessed"] += 1
            continue
        if saved.get("unmasked"):  # 가공이 이미 실패로 알렸다
            log["unmasked"] += 1
            continue
        if saved["template_unknown"] and meta.get("final_url"):
            log["screens"] += 1
            continue
        files = _files(saved, meta, folder / "files")
        own = names | clean_names(post["ocr_names"]) | ai_names(data_dir, post)
        texts = [saved["title"], saved["dept"], saved["label"], *(f["name"] for f in files)]
        bad = "untitled" if not (saved["title"] and saved["url"]) else None
        bad = bad or (None if text_ok("\n".join(x for x in texts if x), own) else "leaked")
        if bad:
            if saved["test_data"]:
                log["test_data_failed"] += 1
            else:
                log[bad].append(f"{post['key']} {post['no']}")
            continue
        extract = saved.get("extract") or {}
        early = saved["template_unknown"] and extract.get("net") is not True  # 그물이 돌기 전
        nid = _notice(conn, post, {
            "title": saved["title"], "posted_at": saved["posted"] and date.fromisoformat(saved["posted"]),
            "dept": saved["dept"] or boards[post["key"]]["name"],  # board-v2·cms는 늘 비어 있다(10/18 사용자 정함)
            "board_label": saved["label"], "url": saved["url"], "raw_path": f"raw/{post['key']}/{post['folder']}",
            "is_pinned": saved["pinned"], "category": saved["category"] or (saved.get("facts") or {}).get("category"),
            "info_location": "원문 확인 필요" if early else saved["info_location"],
            "template_unknown": saved["template_unknown"], "test_data": saved["test_data"],
            "fetched_at": datetime.fromisoformat(meta["fetched_at"]),
        })
        log["notices"] += 1
        conn.execute(t.notice_files.delete().where(t.notice_files.c.notice_id == nid))  # 다른 표가 가리키지 않는다(8-2절)
        if files:
            conn.execute(t.notice_files.insert(), [{"notice_id": nid, **f} for f in files])
            log["files"] += len(files)
        if "facts" in saved and not early:
            row = {
                "apply_start": extract["apply_start"], "apply_end": extract["apply_end"], "facts": saved["facts"],
                "model": extract["reply_model"], "prompt_version": extract["prompt"],
                "extracted_at": datetime.fromisoformat(extract["extracted_at"]),
            }
            stmt = insert(t.notice_facts).values(notice_id=nid, **row)
            conn.execute(stmt.on_conflict_do_update(index_elements=[t.notice_facts.c.notice_id], set_=row))
            log["facts"] += 1
        else:  # 추출 결과가 없어졌다(명단 글이 됨, 그물이 다시 돌아야 함 등)
            conn.execute(t.notice_facts.delete().where(t.notice_facts.c.notice_id == nid))
    return log


def _boards(conn, boards):
    """boards.yaml로 덮어쓴다. 파일에서 지운 게시판은 공지가 가리키므로 지우지 않고 끈다(8-2절)."""
    rows = [{"key": b["key"], **{c: b[c] for c in BOARD_COLUMNS}} for b in boards]
    stmt = insert(t.boards)
    conn.execute(stmt.on_conflict_do_update(index_elements=[t.boards.c.key], set_={c: stmt.excluded[c] for c in BOARD_COLUMNS}), rows)
    conn.execute(t.boards.update().where(t.boards.c.key.not_in([r["key"] for r in rows])).values(enabled=False))


def _runs(conn, data_dir, log):
    """logs/의 실행 기록 가운데 아직 넣지 않은 것을 넣는다. 읽지 못한 기록은 메모를 남기고 건너뛴다(실행마다 알린다)."""
    rows = []
    for path in sorted((data_dir / "logs").glob("*.json")):
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
            rows.append({
                "started_at": datetime.fromisoformat(run["started_at"]),
                "finished_at": run.get("finished_at") and datetime.fromisoformat(run["finished_at"]),
                "step": run["step"], "status": run["status"],
                "new_posts": {b["key"]: b["new"] for b in run.get("boards") or [] if "new" in b},
                "requests": run.get("requests", 0), "errors": _errors(run),
            })
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            log["notes"].append(f"logs/{path.name}을 읽지 못해 crawl_runs에 넣지 않았다({type(e).__name__})")
    if rows:
        conn.execute(insert(t.crawl_runs).on_conflict_do_nothing(), rows)  # 이미 넣은 실행은 다시 넣지 않는다


def _errors(run):
    """실행 기록 → {"boards": {게시판 key: [종류, …]}, "stop": 멈춘 이유의 종류 또는 None}. 맞는 종류가 없으면 other다."""
    found = {}

    def add(key, kind):
        found.setdefault(key, {})[kind] = None  # 순서를 지키며 겹치지 않게

    for b in run.get("boards") or []:
        if b.get("error"):
            add(b["key"], next((k for word, k in BOARD_ERRORS if word in b["error"]), "other"))
        for kind in ("template_unknown", "unreadable", "test_data_failed"):
            if b.get(kind):
                add(b["key"], kind)
    facts, images, done = run.get("facts") or {}, run.get("images") or {}, run.get("load") or {}
    for where in facts.get("unmasked", []) + done.get("leaked", []):
        add(where.split()[0], "unmasked")
    for where in facts.get("failed", []):
        add(where.split()[0], "other")
    for where in done.get("untitled", []):
        add(where.split()[0], "template_unknown")
    if images.get("error"):  # 이미지 오류는 게시판별이 아니라서, 받지 못한 글의 메모("<key> <글 폴더>번 글 …")로 게시판을 찾는다
        keys = {b["key"] for b in run.get("boards") or []}
        for note in images.get("notes", []):
            if note.split()[0] in keys:
                add(note.split()[0], "images")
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
        kind, url, text = e.get("kind"), e["url"], e.get("text")
        if e.get("status") not in COUNTS or not ((kind == "image" and url in images) or (kind == "file" and url in names)):
            continue
        rows.append({
            "ord": ord_, "kind": kind, "name": names.get(url) if kind == "file" else None, "type": e.get("type"),
            "size": e.get("size"), "status": e["status"],
            "has_text": isinstance(text, str) and Path(text).name == text and (folder / text).is_file(),
        })
    return rows


def _mirror(conn, log, board, post, meta):
    """cms 미러 글은 본교 글(www-notice-* 게시판의 그 글번호)을 대표로 둔다. 미러와 본교 글이 1건으로 센다(6-4절)."""
    rep = conn.scalar(
        select(t.notices.c.rep_id)
        .where(t.notices.c.board_key.startswith(MAIN), t.notices.c.post_no == post["mirror_of"])
        .order_by(t.notices.c.id).limit(1)
    )
    if rep is None:
        log["notes"].append(f"{post['key']} {post['no']}: 본교 글 {post['mirror_of']}번이 아직 없어 넣지 않았다")
        return
    _notice(conn, post, {
        "title": None, "posted_at": None, "dept": board["name"], "board_label": meta.get("label"), "url": None,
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
