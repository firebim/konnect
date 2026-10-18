"""포스터 글자 읽기(collect 명세 6-3절, 작업 목록 collect-process.md P8).

`run --step process`가 읽기·거르기와 가리기 뒤에 부른다. 남은 글 가운데 시험 데이터(DEC-021)·cms 미러가 아닌 글의, 받았지만
(collect.md 16·17번) 글자를 아직 읽지 않은 이미지를 모아 저장소 ocr/ 환경(Python 3.13, PaddleOCR)의 read.py 하위 프로세스
하나로 읽는다(2026-10-16-local-ocr-paddleocr.md). 받은 글자는 메모리에서 가린 뒤에만 files/<파일>.txt에 쓰고, meta.json의
그 줄에 "text"를 더한 뒤 이미지를 지운다(4-3절). 가리기 전 글자는 디스크와 실행 기록에 쓰지 않는다.
"""

import json
import os
import subprocess
import time
from pathlib import Path

from konnect.crawler.files import _files_list
from konnect.crawler.mask import _names, _swap_in, mask_post
from konnect.crawler.process import ocr_texts

OCR_DIR = Path(__file__).resolve().parents[3] / "ocr"  # 저장소의 ocr/(따로 만든 uv 프로젝트)
# uv run을 거치지 않고 환경의 python을 바로 부른다. uv run은 제한 시간에 걸려 끊어도 그 아래 python이 남아 subprocess.run이
# 모든 이미지를 다 읽을 때까지 돌아오지 않는다(10/18 이 PC에서 확인). uv run은 환경을 맞추느라 내려받기도 한다.
VENV_PYTHON = Path(".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
# 남은 시간이 이보다 적으면 부르지 않는다. 모델 올리기와 큰 포스터 한 장(결정 기록: 이 PC에서 53초)이 들어가게 둔다.
MIN_SECONDS = 120
# 이만큼의 실행에서 읽지 못한 이미지는 더 읽지 않는다(files.py의 FAIL_TRIES처럼). 실패한 이미지는 다음 실행에서 맨 뒤로
# 보내므로 한 장이 실행마다 시간을 먹지 않는다. 이미지는 지우지 않고 남겨 사람이 보거나 API로 읽게 한다(6-3절).
FAIL_TRIES = 3


def read_posters(data_dir, posts, deadline):
    """posts(process가 읽은 글, 가리기 전)의 안 읽은 이미지를 deadline(time.monotonic 값)까지 읽는다.

    ({read, failed, left, note}, 글자를 새로 넣은 글 목록)을 돌려준다. 새로 넣은 글은 ocr 칸을 meta.json files 순서로 다시
    채웠으므로 부르는 쪽이 processed/에 다시 쓴다. 오류 줄과, 제한 시간에 걸리거나 하위 프로세스가 끝났을 때 읽던 이미지(처음
    돌려받지 못한 것)는 실패로 세고 그 줄의 ocr_tries를 올린다. 그 뒤 이미지와 시간이 모자라 부르지 않은 이미지는 left로
    세고 다음 실행이 읽는다. ocr/.venv가 없으면 설치하지 않고(수백 MB) note만 남긴다.
    """
    data_dir = Path(data_dir)
    result = {"read": 0, "failed": 0, "left": 0, "note": None}
    todo = []  # (글, meta.json 경로, meta, files 줄, 이미지 경로)
    for post in posts:
        if "mirror_of" in post or post["test_data"]:
            continue
        path = data_dir / "raw" / post["key"] / post["folder"] / "meta.json"
        meta = json.loads(path.read_text(encoding="utf-8-sig"))
        for entry in _files_list(meta) or []:
            # 손으로 고친 meta.json이 files/ 밖(../detail.html)을 가리키면 지우지 않게 이름 한 칸만 받는다.
            if _unread(entry) and Path(entry["file"]).name == entry["file"]:
                if (image := path.parent / "files" / entry["file"]).is_file():
                    todo.append((post, path, meta, entry, image))
    python = OCR_DIR / VENV_PYTHON
    if todo and not python.is_file():
        result.update(left=len(todo), note=f"OCR 환경(ocr/.venv)이 없어 이미지 {len(todo)}장을 읽지 않았다(docs/repo-structure.md의 ocr/)")
        return result, []
    seconds = deadline - time.monotonic()
    if not todo or seconds < MIN_SECONDS:
        result["left"] = len(todo)
        return result, []
    todo.sort(key=lambda t: _tries(t[3]))  # 앞 실행에서 실패한 이미지는 맨 뒤로
    names = _names(data_dir)[0]  # write_processed가 이 실행의 머리 칸 이름까지 더해 둔 목록
    got, why = _run(python, [str(t[4]) for t in todo], seconds)
    changed, stopped = {}, False
    for post, path, meta, entry, image in todo:
        line = got.get(str(image))
        if line is None and stopped:
            result["left"] += 1
            continue
        if line is None:  # 하위 프로세스가 끝났을 때 읽던 이미지
            stopped, line = True, {"error": why}
        if isinstance(line.get("text"), str):
            # 이름 목록과 그 글의 다른 칸·이 글자에서 찾은 이름으로 가린다(write_processed와 같은 가리기).
            text = mask_post({**post, "ocr": [line["text"]]}, names)["ocr"][0]
            entry["text"] = entry["file"] + ".txt"
            (image.parent / entry["text"]).write_text(text, encoding="utf-8")
            result["read"] += 1
        else:
            entry.update(ocr_tries=_tries(entry) + 1, ocr_reason=str(line.get("error")))
            result["failed"] += 1
        _swap_in(path, json.dumps(meta, ensure_ascii=False, indent=2))  # 글자 → meta.json → 이미지 지우기 순서
        if "text" in entry:
            image.unlink()
            post["ocr"] = ocr_texts(path.parent, meta)
            changed[path] = post
    return result, list(changed.values())


def _unread(entry):
    """받은 이미지(16번 kind image, 17번 첨부 중 type image/…)인데 글자를 아직 읽지 않았고 FAIL_TRIES번 실패하지 않은 줄."""
    kind = entry.get("kind")
    image = kind == "image" or (kind == "file" and str(entry.get("type")).lower().startswith("image/"))
    return image and entry.get("status") == "받음" and "file" in entry and "text" not in entry and _tries(entry) < FAIL_TRIES


def _tries(entry):
    """앞 실행까지 읽지 못한 횟수. 사람이 고쳐 숫자가 아니면 0."""
    return entry["ocr_tries"] if isinstance(entry.get("ocr_tries"), int) else 0


def _run(python, paths, seconds):
    """read.py에 paths를 넘겨 ({경로: 돌려받은 줄}, 끝까지 돌려받지 못했을 때의 이유)를 돌려준다. 제한 시간은 seconds초다.
    표준 오류(라이브러리 안내)는 받지 않고 화면에 둔다."""
    try:
        done = subprocess.run(
            [str(python), str(OCR_DIR / "read.py")], input="\n".join(paths), stdout=subprocess.PIPE, encoding="utf-8",
            timeout=seconds,
        )
        out, why = done.stdout, f"하위 프로세스가 끝났다(코드 {done.returncode})"
    except subprocess.TimeoutExpired as e:  # 끊기 전에 받은 줄은 쓴다. Linux에서는 바이트로 온다.
        out, why = e.stdout or "", f"제한 시간({seconds:.0f}초)에 걸렸다"
        out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
    got = {}
    for line in out.splitlines():
        try:
            line = json.loads(line)
        except ValueError:  # 끊겨 반쯤 쓴 줄
            continue
        if isinstance(line, dict) and isinstance(line.get("path"), str):
            got[line["path"]] = line
    return got, why
