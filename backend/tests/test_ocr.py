# 포스터 글자 읽기(collect 명세 6-3절, 작업 목록 collect-process.md P8) 시험. PaddleOCR은 부르지 않는다. 하위 프로세스
# 부르기(subprocess.run)를 가짜로 바꿔 크롤러와의 경계만 본다. 가짜 이름·번호(fixtures README)만 쓴다.
import json
import os
import subprocess
from pathlib import Path

import pytest

from konnect.crawler import run
from konnect.extract import ocr
from test_process import NOW, SY, raw, sy_page

POSTER = "가짜 장학금 신청\n마감 2026년 10월 31일\n문의 02-000-0000 김가명"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data/state").mkdir(parents=True)
    (tmp_path / "data/state/start-date.txt").write_text("2026-08-17\n", encoding="utf-8")
    python = tmp_path / "ocr" / ocr.VENV_PYTHON  # 시험은 진짜 OCR 환경(저장소 ocr/.venv)을 보지 않는다
    python.parent.mkdir(parents=True)
    python.touch()
    monkeypatch.setattr(ocr, "OCR_DIR", tmp_path / "ocr")
    return tmp_path / "data"


class FakeOCR:
    """subprocess.run 대신. texts: 이미지 이름 → 글자(None이면 오류 줄). stop: 이만큼 돌려준 뒤 제한 시간에 걸린다."""

    def __init__(self, texts=None, stop=None):
        self.texts, self.stop, self.calls = texts or {}, stop, []

    def __call__(self, args, input, timeout, **kwargs):
        paths = input.splitlines()
        self.calls.append({"args": args, "paths": paths, "timeout": timeout, **kwargs})
        lines = [
            {"path": p, "text": t} if (t := self.texts.get(Path(p).name, POSTER)) is not None else {"path": p, "error": "가짜 오류"}
            for p in paths
        ]
        out = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines[:self.stop])
        if self.stop is not None:  # Linux의 subprocess.run은 제한 시간에 걸리면 받은 출력을 바이트로 준다.
            raise subprocess.TimeoutExpired(args, timeout, output=out.encode())
        return subprocess.CompletedProcess(args, 0, stdout=out)


@pytest.fixture
def fake(monkeypatch):
    fake = FakeOCR()
    monkeypatch.setattr(ocr.subprocess, "run", fake)
    return fake


def image(n, **fields):
    """meta.json files의 받은 이미지 한 줄(collect.md 16번 모양)."""
    url = f"https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo={n:032x}"
    return {"url": url, "kind": "image", "status": "받음", "file": f"image-{n}", "size": 9, "type": "image/png", **fields}


def post(data, no, *files, posted="2026.10.02", **meta):
    """본교 글 하나를 raw/에 두고, 받은 줄의 이미지 파일을 files/에 만든다. 그 글의 files 폴더를 돌려준다."""
    raw(data, "www-notice-11", no, SY.format(no), sy_page(posted=posted), files=list(files), **meta)
    folder = data / "raw/www-notice-11" / no / "files"
    folder.mkdir()
    for f in files:
        if "file" in f:
            (folder / f["file"]).write_bytes(b"\x89PNG fake")
    return folder


def start():
    """run --step process를 돌린다. (돌려준 값, 실행 기록)"""
    code = run.main(["--step", "process", "--boards", "www-notice-11"], now=lambda: NOW)
    log = next((Path(os.environ["KONNECT_DATA_DIR"]) / "logs").glob("*.json"))
    return code, json.loads(log.read_text(encoding="utf-8"))


def meta_files(folder):
    return json.loads((folder.parent / "meta.json").read_text(encoding="utf-8"))["files"]


def processed(data, no):
    return json.loads((data / "processed/www-notice-11" / f"{no}.json").read_text(encoding="utf-8"))


def test_poster_text_is_masked_into_txt_and_processed_and_image_is_deleted(data, fake):
    folder = post(data, "1001", image(1))

    code, log = start()

    assert code == 0 and log["status"] == "ok" and log["ocr"] == {"read": 1, "failed": 0, "left": 0, "note": None}
    # uv run을 거치지 않고 환경의 python을 바로 부른다. uv run은 제한 시간에 걸려도 손자 python이 남아 끝까지 기다린다.
    assert fake.calls[0]["args"] == [str(ocr.OCR_DIR / ocr.VENV_PYTHON), str(ocr.OCR_DIR / "read.py")]
    assert fake.calls[0]["paths"] == [str(folder / "image-1")] and 0 < fake.calls[0]["timeout"] <= run.PROCESS_SECONDS
    assert fake.calls[0]["encoding"] == "utf-8"  # Windows 기본 cp949가 아니다
    assert not (folder / "image-1").exists()  # 글자를 뽑은 이미지는 지운다(4-3절)
    assert meta_files(folder) == [image(1, text="image-1.txt")]
    text = (folder / "image-1.txt").read_text(encoding="utf-8")
    assert text.startswith("가짜 장학금 신청\n마감 2026년 10월 31일\n문의 [전화] [이름]")
    saved = processed(data, "1001")
    assert len(saved["ocr"]) == 1 and saved["ocr"][0].startswith("가짜 장학금 신청") and "[전화]" in saved["ocr"][0]
    # 가리기 전 글자는 원본 폴더 어디에도(.txt, meta.json, processed/, 실행 기록, 이름 목록) 쓰지 않는다.
    left = [p for p in data.rglob("*") if p.is_file() and any(
        fake_value.encode() in p.read_bytes() for fake_value in ("02-000-0000", "김가명"))]
    assert left == []


def test_read_images_are_not_read_again(data, fake):
    folder = post(data, "1001", image(1), image(2, text="image-2.txt"))
    (folder / "image-2.txt").write_text("앞 실행에서 읽은 글자", encoding="utf-8")

    start()
    code, log = start()

    assert [c["paths"] for c in fake.calls] == [[str(folder / "image-1")]]  # 두 번째 실행은 부르지 않는다
    assert code == 0 and log["ocr"] == {"read": 0, "failed": 0, "left": 0, "note": None}


def test_ocr_keeps_meta_files_order(data, fake):
    # 가공 결과의 ocr 칸은 meta.json files 순서다. 이번에 읽은 둘째 이미지 글자가 첫째와 셋째 사이에 들어간다.
    folder = post(data, "1001", image(1, text="image-1.txt"), image(2), {"url": "https://x.example/a.png", "kind": "image",
                                                                       "status": "받지 않는 위치"}, image(3, text="image-3.txt"))
    (folder / "image-1.txt").write_text("첫째", encoding="utf-8")
    (folder / "image-3.txt").write_text("셋째", encoding="utf-8")
    fake.texts = {"image-2": "둘째"}

    start()

    assert processed(data, "1001")["ocr"] == ["첫째", "둘째", "셋째"]


def test_only_received_unread_images_are_read(data, fake):
    # 17번 cms 첨부 이미지(kind file, type image/…)도 읽는다. 받지 못한 줄, 파일이 없는 줄, 이미지가 아닌 첨부는 읽지 않는다.
    files = [
        image(1), image(2, kind="file", type="image/jpeg"), image(3, kind="file", type="application/pdf"),
        {"url": "https://x.example/b.png", "kind": "image", "status": "실패", "tries": 1, "reason": "응답 500"},
        image(4),
    ]
    folder = post(data, "1001", *files)
    (folder / "image-4").unlink()

    code, log = start()

    assert fake.calls[0]["paths"] == [str(folder / "image-1"), str(folder / "image-2")]
    assert code == 0 and log["ocr"]["read"] == 2 and (folder / "image-3").exists()


def test_test_data_and_mirror_posts_are_not_read(data, fake):
    # 시험 기간 고정글은 화면에 남지만(test_data) 이미지는 읽지 않는다(DEC-021). 미러 글은 상세가 없다.
    folder = post(data, "2001", image(1), posted="2025.09.15", pinned=True)
    mirror = {"key": "www-notice-11", "folder": "2001", "no": "2001", "mirror_of": "12482"}

    code, log = start()
    result, again = ocr.read_posters(data, [mirror], deadline=float("inf"))

    assert processed(data, "2001")["test_data"] is True and (folder / "image-1").exists()
    assert fake.calls == [] and log["ocr"] == {"read": 0, "failed": 0, "left": 0, "note": None}
    assert (result["read"], again, fake.calls) == (0, [], [])


def test_images_are_left_when_process_time_is_nearly_up(data, fake, monkeypatch):
    monkeypatch.setattr(run, "PROCESS_SECONDS", ocr.MIN_SECONDS - 1)
    folder = post(data, "1001", image(1), image(2))

    code, log = start()

    assert fake.calls == [] and (folder / "image-1").exists()
    assert code == 0 and log["ocr"] == {"read": 0, "failed": 0, "left": 2, "note": None}


def test_time_limit_keeps_what_was_read_and_leaves_the_rest(data, fake):
    # 제한 시간에 걸리면 돌려받은 글자는 쓰고, 읽던 이미지(처음 못 받은 것)는 실패 한 번, 나머지는 다음 실행에 넘긴다.
    folder = post(data, "1001", image(1), image(2), image(3))
    fake.stop = 1

    code, log = start()

    assert (folder / "image-1.txt").exists() and not (folder / "image-1").exists()
    assert [f.get("ocr_tries") for f in meta_files(folder)] == [None, 1, None]
    assert code == 1 and log["status"] == "failed" and log["ocr"] == {"read": 1, "failed": 1, "left": 1, "note": None}


def test_failing_image_is_given_up_after_fail_tries_and_goes_last(data, fake):
    folder = post(data, "1001", image(1), image(2))
    fake.texts = {"image-1": None}

    for n in range(ocr.FAIL_TRIES):
        code, log = start()
        assert code == 1 and log["ocr"]["failed"] == 1
        if n == 0:  # 첫 실행 뒤에 새로 받은 이미지
            meta = json.loads((folder.parent / "meta.json").read_text(encoding="utf-8"))
            meta["files"].append(image(3))
            (folder.parent / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            (folder / "image-3").write_bytes(b"\x89PNG fake")

    # 실패한 이미지는 다음 실행에서 맨 뒤로 보내고, FAIL_TRIES번 실패하면 더 읽지 않는다. 이미지는 남겨 둔다.
    paths = {n: str(folder / f"image-{n}") for n in (1, 2, 3)}
    assert [c["paths"] for c in fake.calls] == [[paths[1], paths[2]], [paths[3], paths[1]], [paths[1]]]
    code, log = start()
    assert len(fake.calls) == ocr.FAIL_TRIES and code == 0 and (folder / "image-1").exists()
    assert meta_files(folder)[0]["ocr_tries"] == ocr.FAIL_TRIES and "text" not in meta_files(folder)[0]


def test_missing_ocr_environment_skips_with_a_note(data, fake, monkeypatch, capsys):
    # ocr/.venv가 없으면 설치하지 않고(수백 MB) 건너뛴다. 실패로 보지 않고 메모만 남긴다.
    monkeypatch.setattr(ocr, "OCR_DIR", data.parent / "no-ocr")
    folder = post(data, "1001", image(1))

    code, log = start()

    assert fake.calls == [] and (folder / "image-1").exists() and code == 0 and log["status"] == "ok"
    assert log["ocr"]["left"] == 1 and "ocr/.venv" in log["ocr"]["note"] and "ocr/.venv" in capsys.readouterr().out
