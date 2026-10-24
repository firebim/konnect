"""새 파이프라인 ③ 글자 뽑기. 크롤러가 넘긴 새 글마다 본문·포스터·첨부 글자를 꺼내 가린 뒤 한 파일로 저장한다.

    새 글마다: 상세 읽기 → 안 읽은 포스터·첨부를 OCR 환경에서 읽기 → 가리기 → pipeline/<게시판>/<글>.json

재료는 기존 것을 그대로 쓴다: 사이트 읽기(engines), 게시일(process._posted), 정보 위치(process._info_location), 명단 글
낱말(files._roster), 카테고리 규칙(boards.rule_category), 가리기와 이름 목록(mask), OCR 하위 프로세스(extract.ocr._run).
첨부(PDF·HWP·HWPX)는 OCR 환경의 read.py가 읽는다(2026-10-25-attachment-text-libraries.md). 가리기 전 글자는 디스크에
쓰지 않는다. 다음 단계(중복 제거·Qwen·HITL)는 pipeline/ 파일만 읽는다.
"""

import json
import re
import time
from pathlib import Path

from konnect.crawler.boards import load_boards, rule_category
from konnect.crawler.collect import ENGINES
from konnect.crawler.files import _files_list, _roster
from konnect.crawler.mask import _names, _swap_in, mask_post
from konnect.crawler.process import _info_location, _posted, _text
from konnect.extract import ocr

OUT = "pipeline"  # 원본 폴더 안 출력 폴더
# 읽는 파일의 디스크 이름. 포스터는 image-<n>, cms 첨부는 file-<n>.<확장자>(그림·PDF·HWP·HWPX)다.
READABLE = re.compile(r"image-[0-9]+|file-[0-9]+\.(?:png|jpg|jpeg|gif|webp|pdf|hwp|hwpx)")
SECONDS = 1800  # 한 실행에서 글자 읽기에 쓰는 시간 상한. 평일 실행 한 번의 새 글은 10건 안팎이다


def extract(data_dir, new_posts, seconds=SECONDS):
    """new_posts([(게시판 key, 글 폴더)])의 글자를 꺼내 저장하고 {read, skipped, texts, failed, notes}를 돌려준다.
    notes에는 게시판 key·글 폴더·파일 이름과 이유만 쓴다(글자는 쓰지 않는다)."""
    data_dir = Path(data_dir)
    boards = {b["key"]: b for b in load_boards()}
    got = {"read": 0, "skipped": 0, "texts": 0, "failed": 0, "notes": []}
    todo = []  # (key, 글 폴더 경로, meta, 읽은 글, 읽을 줄 목록)
    for key, name in new_posts:
        folder = data_dir / "raw" / key / name
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
        if "skipped" in meta or meta.get("mirror_of") or not (folder / "detail.html").exists():
            got["skipped"] += 1  # 상세가 없는 글(요청하지 않는 주소, cms 미러)
            continue
        try:
            post = ENGINES[boards[key]["engine"]].parse_detail((folder / "detail.html").read_bytes(), meta["url"])
            post.setdefault("template_unknown", False)
        except ValueError:  # 글 주소가 아니거나 읽지 못한 원본. 처음 보는 템플릿은 엔진이 표시해 돌려준다
            post = {"title": None, "posted": None, "dept": None, "label": None, "body": None,
                    "images": [], "files": [], "links": [], "template_unknown": True}
        entries = [e for e in _files_list(meta) or [] if e.get("status") == "받음" and READABLE.fullmatch(e.get("file", ""))]
        todo.append((key, folder, meta, post, entries))
    paths = [str(f / "files" / e["file"]) for _, f, _, _, es in todo for e in es if "text" not in e]
    read = _read_files(paths, seconds) if paths else {}
    names = _names(data_dir)[0] if todo else set()
    for key, folder, meta, post, entries in todo:
        texts = []  # (줄, 글자, 새로 읽었나)
        for e in entries:
            if "text" in e:
                texts.append((e, _text(folder / "files", e["text"]), False))
            elif isinstance((line := read.get(str(folder / "files" / e["file"]), {})).get("text"), str):
                texts.append((e, line["text"], True))
            elif line:
                got["failed"] += 1
                got["notes"].append(f"{key} {folder.name}번 글 {e['file']}: {line.get('error')}")
        masked = mask_post({**post, "ocr": [t for _, t, _ in texts], "ocr_names": []}, names)
        for (e, _, new), text in zip(texts, masked["ocr"]):
            if new:  # 가린 글자만 디스크에 쓴다
                (folder / "files" / f"{e['file']}.txt").write_text(text, encoding="utf-8")
                e["text"] = f"{e['file']}.txt"
                got["texts"] += 1
        _swap_in(folder / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
        label = meta.get("label") or post.get("label")
        posted = _posted(post["posted"], meta)
        record = {
            "key": key, "folder": folder.name, "no": meta["no"], "url": meta["url"], "pinned": meta.get("pinned", False),
            "fetched_at": meta.get("fetched_at"), "posted": str(posted) if posted else None,
            "title": masked["title"], "dept": masked["dept"], "label": masked["label"], "body": masked["body"],
            "texts": [{"file": e["file"], "kind": e["kind"], "text": t} for (e, _, _), t in zip(texts, masked["ocr"])],
            "info_location": _info_location(post, boards[key]["engine"]), "template_unknown": post["template_unknown"],
            "roster": _roster(post["title"] or "") or any(_roster(f.get("name") or "") for f in post["files"]),
            "category": rule_category(boards[key], label, post["title"]),
        }
        _swap_in(data_dir / OUT / key / f"{folder.name}.json", json.dumps(record, ensure_ascii=False, indent=2))
        got["read"] += 1
    return got


def _read_files(paths, seconds):
    """OCR 환경의 read.py로 paths를 읽어 {경로: {"path", "text" 또는 "error"}}를 돌려준다. 환경이 없거나 모델을 올리지
    못하면 빈 dict다(읽지 않은 파일은 다음 실행이 다시 읽는다)."""
    python = ocr.OCR_DIR / ocr.VENV_PYTHON
    if not python.is_file():
        return {}
    got, _, ready = ocr._run(python, paths, seconds)
    return got if ready else {}


if __name__ == "__main__":  # 시험용: 원본 폴더의 글 하나를 다시 뽑는다
    import os
    import sys

    key, folder = sys.argv[1], sys.argv[2]
    started = time.monotonic()
    print(extract(os.environ["KONNECT_DATA_DIR"], [(key, folder)]), f"{time.monotonic() - started:.0f}초")
