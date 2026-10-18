"""포스터 글자 읽기(collect 명세 6-3절, 작업 목록 collect-process.md P8).

`run --step process`가 읽기·거르기와 가리기 뒤에 부른다. 남은 글 가운데 시험 데이터(DEC-021)·cms 미러가 아닌 글의, 받았지만
(collect.md 16·17번) 글자를 아직 읽지 않은 이미지를 모아 저장소 ocr/ 환경(Python 3.13, PaddleOCR)의 read.py 하위 프로세스
하나로 읽는다(2026-10-16-local-ocr-paddleocr.md). 받은 글자는 메모리에서 가린 뒤에만 files/<파일>.txt에 쓰고 meta.json의
그 줄에 "text"를 더한다. 가리기 전 글자는 디스크와 실행 기록에 쓰지 않는다. 이미지는 P8 채점이 끝날 때까지 지우지 않는다
(10/18 사용자 정함, 4-3절의 '처리 뒤 지움'은 그때 넣는다).
"""

import json
import os
import re
import subprocess
import time
from pathlib import Path

from konnect.crawler.files import _files_list
from konnect.crawler.mask import _names, _swap_in, mask_post, strong_names
from konnect.crawler.process import ocr_texts

OCR_DIR = Path(__file__).resolve().parents[3] / "ocr"  # 저장소의 ocr/(따로 만든 uv 프로젝트)
# uv run을 거치지 않고 환경의 python을 바로 부른다. uv run은 제한 시간에 걸려 끊어도 그 아래 python이 남아 subprocess.run이
# 모든 이미지를 다 읽을 때까지 돌아오지 않는다(10/18 이 PC에서 확인). uv run은 환경을 맞추느라 내려받기도 한다.
VENV_PYTHON = Path(".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
# 하위 프로세스에 넘기는 환경 변수(대소문자 무관). .env의 키·DB 주소·연락 메일은 넘기지 않는다. 실행에 필요한 것, 모델을
# 처음 받을 때의 프록시·인증서 설정, CPU 스레드 수와 PADDLE_*(모델 받을 곳 등)만이다.
ENV_KEEP = {
    "SYSTEMROOT", "PATH", "TEMP", "TMP", "USERPROFILE", "HOME", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE",
    "REQUESTS_CA_BUNDLE", "OMP_NUM_THREADS",
}
# read.py에는 남은 시간에서 이만큼 뺀 초를 넘긴다. 마지막 장을 마치고 끝날 여유다. 제한 시간(남은 시간)은 마지막 안전장치다.
SLACK_SECONDS = 30
# 읽는 줄의 디스크 이름. 이미지(16번)는 image-<n>, cms 첨부(17번)는 file-<attachNo>.<소문자 확장자> 가운데 그림인 것이다.
# 첨부는 octet-stream으로 오기도 해서 Content-Type이 아니라 이름으로 고른다. 이름 한 칸이라 files/ 밖을 가리키지 않는다.
NAMES = {"image": re.compile(r"image-[0-9]+"), "file": re.compile(r"file-[0-9]+\.(?:png|jpg|jpeg|gif|webp)")}
# 남은 시간이 이보다 적으면 부르지 않는다. 모델 올리기와 큰 포스터 한 장(결정 기록: 이 PC에서 53초)이 들어가게 둔다.
MIN_SECONDS = 120
# 이만큼의 실행에서 읽지 못한 이미지는 더 읽지 않는다(files.py의 FAIL_TRIES처럼). 실패한 이미지는 다음 실행에서 맨 뒤로
# 보내므로 한 장이 실행마다 시간을 먹지 않는다. 이미지는 남겨 사람이 보거나 API로 읽게 한다(6-3절).
FAIL_TRIES = 3


def read_posters(data_dir, posts, deadline):
    """posts(process가 읽은 글, 가리기 전)의 안 읽은 이미지를 deadline(time.monotonic 값)까지 읽는다.

    ({read, empty(글자 없음), failed, given_up(이번에 FAIL_TRIES에 닿음), left, notes, error}, 글자를 새로 넣은 글 목록)을
    돌려준다. 새로 넣은 글은 ocr 칸에 이미 읽은 글자(가린 .txt)와 새 글자(가리기 전, 메모리에만)를 meta.json files 순서로
    넣어 두었으므로, 부르는 쪽이 write_processed로 다시 쓴다. 새 글자에서 강한 근거로 찾은 이름은 그 글의 meta.json
    ocr_names에 더해 다음 실행에도 그 글에만 쓴다. read.py가 시간이 모자라 시작하지 않은 장과 끊긴 뒤의 장은 left다. 오류
    줄, 글자를 쓰지 못한 장, 제한 시간에 걸리거나 오류로 끝났을 때 읽던 장은 실패로 세고 ocr_tries를 올린다. 모델을 올렸다는
    줄(ready) 없이 끝나면 환경 문제로 보고 횟수를 올리지 않고 모두 left로 세고 error를 남긴다. ocr/.venv가 없으면 설치하지
    않고(수백 MB) notes에만 남긴다. notes·error에는 글자와 이름을 쓰지 않는다.
    """
    data_dir = Path(data_dir)
    result = {"read": 0, "empty": 0, "failed": 0, "given_up": 0, "left": 0, "notes": [], "error": None}
    todo = []  # (글, meta.json 경로, meta, files 줄, 이미지 경로)
    for post in posts:
        if "mirror_of" in post or post["test_data"]:
            continue
        path = data_dir / "raw" / post["key"] / post["folder"] / "meta.json"
        meta = json.loads(path.read_text(encoding="utf-8-sig"))  # process가 방금 읽은 파일이다
        entries = _files_list(meta)
        if entries is None:  # 사람이 고친 meta.json 하나 때문에 실행 전체가 멈추지 않게 그 글만 건너뛴다.
            result["notes"].append(f"{post['key']} {post['folder']}번 글: meta.json의 files 모양이 달라 포스터를 보지 않았다")
            continue
        for entry in entries:
            if _unread(entry) and (image := path.parent / "files" / entry["file"]).is_file():
                todo.append((post, path, meta, entry, image))
    python = OCR_DIR / VENV_PYTHON
    if todo and not python.is_file():
        result["left"] = len(todo)
        result["notes"].append(f"OCR 환경(ocr/.venv)이 없어 이미지 {len(todo)}장을 읽지 않았다(docs/repo-structure.md의 ocr/)")
        return result, []
    seconds = deadline - time.monotonic()
    if not todo or seconds < MIN_SECONDS:
        result["left"] = len(todo)
        return result, []
    todo.sort(key=lambda t: _tries(t[3]))  # 앞 실행에서 실패한 이미지는 맨 뒤로
    got, why, ready = _run(python, [str(t[4]) for t in todo], seconds)
    if not ready:
        why = why or "코드 0으로 끝났다"
        result.update(left=len(todo), error=f"OCR 하위 프로세스가 모델을 올리기 전에 {why}. 환경을 확인한다")
        return result, []
    reads, stopped = {}, False  # meta.json 경로 → (글, meta, {id(줄): 읽은 글자})
    for post, path, meta, entry, image in todo:
        line = got.get(str(image))
        if line is None and (stopped or why is None):  # read.py가 시간이 모자라 시작하지 않았거나, 끊긴 뒤의 장
            result["left"] += 1
            continue
        if line is None:  # 제한 시간에 걸리거나 오류로 끝났을 때 읽던 장
            stopped, line = True, {"error": why}
        if isinstance(line.get("text"), str):
            reads.setdefault(path, (post, meta, {}))[2][id(entry)] = line["text"]
        else:
            _fail(result, post, entry, str(line.get("error")))
            _swap_in(path, json.dumps(meta, ensure_ascii=False, indent=2))
    names = _names(data_dir)[0] if reads else set()  # write_processed가 이 실행의 머리 칸 이름까지 더해 둔 목록
    for path, (post, meta, new) in reads.items():
        # 새 글자를 그 글의 제목·본문·이미 읽은 글자와 함께 한 번에 가린다. 한 포스터에서 찾은 강한 근거 이름이 다른
        # 포스터와 제목에도 쓰인다(write_processed가 같은 글을 같은 방법으로 가려 processed/에 쓴다). 그 이름은 meta.json에
        # 글별로 남겨 다음 실행에도 쓴다(그 글에만, 10/18 사용자 정함).
        if found := set().union(*map(strong_names, new.values())) - set(post.get("ocr_names", ())):
            post["ocr_names"] = meta["ocr_names"] = sorted({*post.get("ocr_names", ()), *found})
        order = [e for e in meta["files"] if id(e) in new or isinstance(e.get("text"), str)]
        old = iter(ocr_texts(path.parent, meta))
        texts = [new[id(e)] if id(e) in new else next(old) for e in order]
        # 앞 실행 글자도 이번에 가린 결과로 다시 쓴다(가린 글을 다시 가려도 같다). 손으로 고친 줄의 글자 파일은 두고,
        # 다시 쓰지 못한 앞 실행 글자는 메모만 남긴다(가공 결과는 다시 가린다).
        for entry, text in zip(order, mask_post({**post, "ocr": texts}, names)["ocr"]):
            name = _txt(entry)
            if id(entry) not in new and (entry["text"] != name or not _readable(path.parent / "files" / name)):
                continue  # 읽지 못한 앞 실행 글자는 다시 쓰지 않는다(빈 글자로 덮지 않는다)
            try:
                (path.parent / "files" / name).write_text(text, encoding="utf-8")
            except OSError as e:
                if id(entry) in new:
                    _fail(result, post, entry, f"글자를 쓰지 못했다: {e}")
                else:
                    result["notes"].append(f"{post['key']} {post['folder']}번 글 {entry['file']}: 앞 실행 글자를 다시 쓰지 못했다: {e}")
                continue
            if id(entry) in new:
                entry["text"] = name
                result["read" if text.strip() else "empty"] += 1
        _swap_in(path, json.dumps(meta, ensure_ascii=False, indent=2))
        post["ocr"] = [t for e, t in zip(order, texts) if "text" in e]
    return result, [post for post, _, _ in reads.values()]


def _unread(entry):
    """크롤러가 받은 이미지(NAMES의 이름)인데 글자를 아직 읽지 않았고 FAIL_TRIES번 실패하지 않은 줄."""
    return _txt(entry) is not None and entry.get("status") == "받음" and "text" not in entry and _tries(entry) < FAIL_TRIES


def _readable(path):
    try:
        path.read_text(encoding="utf-8")
    except ValueError:  # UTF-8이 아니다. 읽기 오류(OSError)는 쓰기에서 메모로 남는다.
        return False
    except OSError:
        pass
    return True


def _txt(entry):
    """크롤러가 받은 이미지(NAMES의 이름)인 줄의 글자 파일 이름(<파일>.txt). 아니면 None."""
    name, file = NAMES.get(entry.get("kind")), entry.get("file")
    return f"{file}.txt" if name and isinstance(file, str) and name.fullmatch(file) else None


def _tries(entry):
    """앞 실행까지 읽지 못한 횟수. 사람이 고쳐 숫자가 아니면 0."""
    return entry["ocr_tries"] if isinstance(entry.get("ocr_tries"), int) else 0


def _fail(result, post, entry, reason):
    """읽지 못한 장을 세고 그 줄의 횟수를 올린다. 메모에는 게시판 key·글 폴더·파일 이름과 이유만 쓴다(글자는 쓰지 않는다)."""
    entry.update(ocr_tries=_tries(entry) + 1, ocr_reason=reason)
    result["failed"] += 1
    result["given_up"] += entry["ocr_tries"] == FAIL_TRIES
    result["notes"].append(f"{post['key']} {post['folder']}번 글 {entry['file']}: {reason}")


def _run(python, paths, seconds):
    """read.py에 paths와 남은 초(SLACK_SECONDS를 뺀 값)를 넘겨 ({경로: 돌려받은 줄}, 끝까지 돌려받지 못했을 때의 이유,
    모델을 올렸다는 줄(ready)을 받았나)를 돌려준다. read.py는 다음 장을 마칠 여유가 없으면 새 장을 시작하지 않고 정상으로
    끝난다(이유 None). 제한 시간(남은 초)은 마지막 안전장치다. 표준 오류(라이브러리 안내)는 받지 않고 화면에 둔다."""
    env = {k: v for k, v in os.environ.items() if k.upper() in ENV_KEEP or k.upper().startswith("PADDLE_")}
    try:
        done = subprocess.run(
            [str(python), str(OCR_DIR / "read.py"), str(round(seconds) - SLACK_SECONDS)], input="\n".join(paths),
            stdout=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=round(seconds), env=env,
        )
        out, why = done.stdout, done.returncode and f"코드 {done.returncode}로 끝났다"
    except subprocess.TimeoutExpired as e:  # 끊기 전에 받은 줄은 쓴다. Linux에서는 바이트로 온다.
        out, why = e.stdout or "", f"제한 시간({round(seconds)}초)에 걸렸다"
        out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
    got, ready = {}, False
    for line in out.splitlines():
        try:
            line = json.loads(line)
        except ValueError:  # 끊겨 반쯤 쓴 줄
            continue
        if line == {"ready": True}:
            ready = True
        elif isinstance(line, dict) and isinstance(line.get("path"), str):
            got[line["path"]] = line
    return got, why or None, ready
