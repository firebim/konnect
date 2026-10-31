"""② 글자 뽑기(④ 가리기 포함). 크롤러가 넘긴 새 글(과 못 읽은 파일이 남은 글)마다 본문·포스터·첨부 글자를 꺼내 가린 뒤 pipeline/<게시판>/<글>.json에 저장한다.

    새 글마다: 상세 읽기 → 안 읽은 포스터·첨부를 OCR 환경(ocr/read.py)에서 읽기 → 가리기·연락처 모으기 → 저장

포스터·첨부 글자는 가린 뒤에만 files/<파일>.txt에 쓴다(가리기 전 글자는 디스크에 쓰지 않는다). 다음 단계(중복 제거·AI·
사람 확인)는 pipeline/ 파일만 읽는다. 담당 부서·담당자 이름은 버리고 연락처(전화·메일)만 contacts로 남긴다.
"""

import json
import os
import re
import subprocess
from datetime import date, datetime
from pathlib import Path

from konnect.pipeline import sites
from konnect.pipeline.common import REPO, load_boards, roster, roster_body, rule_category, swap_in
from konnect.pipeline.mask import mask_post

OUT = "pipeline"
READABLE = re.compile(r"image-[0-9]+|file-[0-9]+\.(?:png|jpg|jpeg|gif|webp|pdf|hwp|hwpx)")
SECONDS = 1800  # 한 실행에서 글자 읽기에 쓰는 시간 상한
OCR_DIR = REPO / "ocr"
OCR_PYTHON = OCR_DIR / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
# OCR 하위 프로세스에 넘기는 환경 변수. .env의 키·DB 주소는 넘기지 않는다
ENV_KEEP = ("SYSTEMROOT", "PATH", "TEMP", "TMP", "USERPROFILE", "HOME", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
            "SSL_CERT_FILE", "OMP_NUM_THREADS")
SHORT = 60  # 읽은 글자(read_chars)가 이보다 적으면 사실상 읽은 내용이 없다
FILES_UNKNOWN = {"syworks"}  # 첨부 칸을 읽지 못하는 엔진


def extract(data_dir, new_posts, seconds=SECONDS):
    """new_posts([(게시판 key, 글 폴더)])를 뽑고 {read, skipped, texts, failed, notes}를 돌려준다."""
    data_dir = Path(data_dir)
    boards = {b["key"]: b for b in load_boards()}
    got = {"read": 0, "skipped": 0, "texts": 0, "failed": 0, "notes": []}
    todo = []
    for key, name in new_posts:
        path = data_dir / "raw" / key / name
        meta = json.loads((path / "meta.json").read_text(encoding="utf-8-sig"))
        if not (path / "detail.html").exists():
            got["skipped"] += 1
            continue
        post = sites.DETAIL[boards[key]["engine"]]((path / "detail.html").read_bytes(), meta["url"])
        entries = [e for e in meta.get("files") or [] if e.get("status") == "받음" and READABLE.fullmatch(e.get("file", ""))]
        todo.append((key, path, meta, post, entries))
    paths = [str(p / "files" / e["file"]) for _, p, _, _, es in todo for e in es if "text" not in e]
    read = _ocr(paths, seconds) if paths else {}
    for key, path, meta, post, entries in todo:
        texts = []  # (줄, 글자, 새로 읽었나)
        for e in entries:
            if "text" in e:
                texts.append((e, (path / "files" / e["text"]).read_text(encoding="utf-8", errors="replace"), False))
            elif isinstance((line := read.get(str(path / "files" / e["file"]), {})).get("text"), str):
                texts.append((e, line["text"], True))
            elif line:
                got["failed"] += 1
                got["notes"].append(f"{key} {path.name} {e['file']}: {line.get('error')}")
        masked = mask_post({**post, "ocr": [t for _, t, _ in texts]})
        for (e, _, new), text in zip(texts, masked["ocr"]):
            if new:
                (path / "files" / f"{e['file']}.txt").write_text(text, encoding="utf-8")
                e["text"] = f"{e['file']}.txt"
                got["texts"] += 1
        swap_in(path / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
        label = meta.get("label") or post["label"]
        record = {
            "key": key, "folder": path.name, "no": meta["no"], "url": meta["url"], "pinned": meta.get("pinned", False),
            "fetched_at": meta["fetched_at"], "posted": _posted(post["posted"], meta),
            "title": masked["title"], "label": masked["label"], "body": masked["body"],
            "texts": [{"file": e["file"], "kind": e["kind"], "text": t} for (e, _, _), t in zip(texts, masked["ocr"])],
            "contacts": masked["contacts"], "info_location": _info_location(post, boards[key]["engine"], read_chars(masked["title"], masked["body"], masked["ocr"])),
            "template_unknown": post["template_unknown"],
            "roster": roster(post["title"]) or any(roster(f["name"]) for f in post["files"]) or roster_body(post["body"]),
            "category": rule_category(boards[key], label, post["title"]),
        }
        dest = data_dir / OUT / key / f"{path.name}.json"  # 다시 읽은 글은 정제 결과·승인·묶음 칸을 남기고 이 칸들만 바꾼다
        old = json.loads(dest.read_text(encoding="utf-8-sig")) if dest.exists() else {}
        kept = {k: old[k] for k in old.get("edited", []) if k in old}  # 검토표에서 사람이 고친 칸(10/31: 카테고리가 지워졌다)
        swap_in(dest, json.dumps({**old, **record, **kept}, ensure_ascii=False, indent=2))
        got["read"] += 1
    return got


def _posted(detail, meta):
    """게시일(YYYY-MM-DD). 상세 → RSS → 목록 날짜 순으로 2000-01-01부터 받은 날 사이의 첫 값. 모르면 None."""
    fetched = date.fromisoformat(meta["fetched_at"][:10])
    for d in (detail, meta.get("rss_posted"), meta.get("list_date")):
        if isinstance(d, datetime):
            d = d.date()
        elif isinstance(d, str):
            d = date.fromisoformat(d[:10])
        if d and date(2000, 1, 1) <= d <= fetched:
            return str(d)
    return None


def read_chars(title, body, texts):
    """읽은 글자 수: 본문과 포스터·첨부 글자(가린 뒤라 연락처는 빠짐)에서 링크 주소·제목·빈칸을 뺀 것(10/26 사용자:
    본문·이미지·첨부가 모두 글자가 되니 위치가 아니라 읽은 양으로 본다. 제목 + 링크 한 줄인 글이 '본문'이 되던 것을 막는다)."""
    text = re.sub(r"https?://\S+", "", " ".join([body or "", *(t or "" for t in texts)]))
    return len(re.sub(r"\s", "", text.replace(title or "", "")))


def _info_location(post, engine, read):
    """읽은 글자(read_chars)가 SHORT 이상이면 '본문'. 적으면 읽지 못한 조각이 어디 있는지('이미지만'·'첨부만'·'링크만')다.
    화면은 '이미지만'·'첨부만'이고 그 파일을 읽지 못한 글에 '원문 확인 필요'를 단다."""
    if post["body"] is None:
        return "원문 확인 필요"
    if read >= SHORT:
        return "본문"
    if post["images"] or post.get("inline_images"):
        return "이미지만"
    if post["files"] or any(u.split("://", 1)[-1].startswith("wfile.kookmin.ac.kr/files-v2/") for u in post["links"]):
        return "첨부만"
    if post["links"]:
        return "링크만"
    return "첨부만" if engine in FILES_UNKNOWN or post["template_unknown"] else "본문"


def _ocr(paths, seconds):
    """OCR 환경의 read.py로 paths를 읽어 {경로: {"path", "text" 또는 "error"}}. 환경이 없거나 모델을 못 올리면 빈 dict."""
    if not OCR_PYTHON.is_file():
        return {}
    env = {k: v for k, v in os.environ.items() if k.upper() in ENV_KEEP or k.upper().startswith("PADDLE_")}
    try:
        out = subprocess.run([str(OCR_PYTHON), str(OCR_DIR / "read.py"), str(seconds - 30)], input="\n".join(paths),
                             stdout=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=seconds, env=env).stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
    got, ready = {}, False
    for line in out.splitlines():
        try:
            line = json.loads(line)
        except ValueError:
            continue
        ready |= line == {"ready": True}
        if isinstance(line, dict) and isinstance(line.get("path"), str):
            got[line["path"]] = line
    return got if ready else {}
