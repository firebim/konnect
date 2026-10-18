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
COUNTS = ("read", "empty", "failed", "given_up", "left")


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
    """subprocess.run 대신. texts: 이미지 이름 → 글자(None이면 오류 줄). stop: 이만큼 돌려준 뒤 how로 끝난다
    (time: read.py가 시간이 모자라 새 장을 시작하지 않고 끝남, timeout: 제한 시간에 걸림, crash: 오류로 끝남).
    ready: 모델을 올린 뒤 쓰는 {"ready": true} 줄을 쓰는가(False면 모델을 올리기 전에 끝난다)."""

    def __init__(self, texts=None, stop=None, how="time", ready=True):
        self.texts, self.stop, self.how, self.ready, self.calls = texts or {}, stop, how, ready, []

    def __call__(self, args, input, timeout, **kwargs):
        paths = input.splitlines()
        self.calls.append({"args": args, "paths": paths, "timeout": timeout, **kwargs})
        lines = [
            {"path": p, "text": t} if (t := self.texts.get(Path(p).name, POSTER)) is not None else {"path": p, "error": "가짜 오류"}
            for p in paths
        ]
        lines = [{"ready": True}, *lines[:self.stop]] if self.ready else []
        out = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
        if self.stop is not None and self.how == "timeout":  # Linux의 subprocess.run은 받은 출력을 바이트로 준다.
            raise subprocess.TimeoutExpired(args, timeout, output=out.encode())
        return subprocess.CompletedProcess(args, 1 if self.stop is not None and self.how == "crash" else 0, stdout=out)


@pytest.fixture
def fake(monkeypatch):
    fake = FakeOCR()
    monkeypatch.setattr(ocr.subprocess, "run", fake)
    return fake


def image(n, **fields):
    """meta.json files의 받은 이미지 한 줄(collect.md 16번 모양)."""
    url = f"https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo={n:032x}"
    return {"url": url, "kind": "image", "status": "받음", "file": f"image-{n}", "size": 9, "type": "image/png", **fields}


def attachment(no, ext, **fields):
    """meta.json files의 받은 cms 첨부 한 줄(collect.md 17번 모양). 디스크 이름은 file-<attachNo>.<확장자>다."""
    url = f"https://software.kookmin.ac.kr/software/bulletin/notice.do?mode=download&articleNo=1001&attachNo={no}"
    return {"url": url, "kind": "file", "name": f"포스터.{ext}", "status": "받음", "file": f"file-{no}.{ext}", "size": 9,
            "type": "application/octet-stream", **fields}


def post(data, no, *files, posted="2026.10.02", title="제목", **meta):
    """본교 글 하나를 raw/에 두고, 받은 줄의 이미지 파일을 files/에 만든다. 그 글의 files 폴더를 돌려준다."""
    raw(data, "www-notice-11", no, SY.format(no), sy_page(title=title, posted=posted), files=list(files), **meta)
    folder = data / "raw/www-notice-11" / no / "files"
    folder.mkdir()
    for f in files:
        if "file" in f:
            (folder / f["file"]).write_bytes(b"\x89PNG fake")
    return folder


def start():
    """run --step process를 돌린다. (돌려준 값, 실행 기록)"""
    code = run.main(["--step", "process", "--boards", "www-notice-11"], now=lambda: NOW)
    logs = sorted((Path(os.environ["KONNECT_DATA_DIR"]) / "logs").glob("*.json"))
    return code, json.loads(logs[-1].read_text(encoding="utf-8"))


def counts(log):
    return {k: log["ocr"][k] for k in COUNTS}


def zero(**changed):
    return {**dict.fromkeys(COUNTS, 0), **changed}


def meta_files(folder):
    return json.loads((folder.parent / "meta.json").read_text(encoding="utf-8"))["files"]


def processed(data, no):
    return json.loads((data / "processed/www-notice-11" / f"{no}.json").read_text(encoding="utf-8"))


def test_poster_text_is_masked_into_txt_and_processed(data, fake):
    folder = post(data, "1001", image(1))

    code, log = start()

    assert code == 0 and log["status"] == "ok" and counts(log) == zero(read=1) and log["ocr"]["error"] is None
    # uv run을 거치지 않고 환경의 python을 바로 부른다. uv run은 제한 시간에 걸려도 손자 python이 남아 끝까지 기다린다.
    # read.py에 남은 초에서 30초를 뺀 값을 넘겨 다음 장을 마칠 여유가 없으면 새 장을 시작하지 않게 한다. 제한 시간(남은
    # 초)은 마지막 안전장치다.
    python, script, seconds = fake.calls[0]["args"]
    assert (python, script) == (str(ocr.OCR_DIR / ocr.VENV_PYTHON), str(ocr.OCR_DIR / "read.py"))
    assert 0 < int(seconds) == fake.calls[0]["timeout"] - 30 and fake.calls[0]["timeout"] <= run.PROCESS_SECONDS
    assert fake.calls[0]["paths"] == [str(folder / "image-1")]
    assert (fake.calls[0]["encoding"], fake.calls[0]["errors"]) == ("utf-8", "replace")  # Windows 기본 cp949가 아니다
    # 이번 PR에서는 이미지를 지우지 않는다. 읽음 표시는 meta의 text다(10/18 사용자 정함, P8 채점 뒤 지우기).
    assert (folder / "image-1").exists() and meta_files(folder) == [image(1, text="image-1.txt")]
    text = (folder / "image-1.txt").read_text(encoding="utf-8")
    assert text == "가짜 장학금 신청\n마감 2026년 10월 31일\n문의 [전화] [이름]"
    assert processed(data, "1001")["ocr"] == [text]
    # 가리기 전 글자는 원본 폴더 어디에도(.txt, meta.json, processed/, 실행 기록, 이름 목록) 쓰지 않는다.
    left = [p for p in data.rglob("*") if p.is_file() and any(
        fake_value.encode() in p.read_bytes() for fake_value in ("02-000-0000", "김가명"))]
    assert left == []


def test_names_found_in_a_new_poster_mask_the_other_posters_and_the_title(data, fake):
    # 한 글에서 새로 읽은 포스터 글자는 그 글의 제목·본문·이미 읽은 글자와 함께 mask_post 한 번으로 가린다. 한 포스터에서
    # 강한 근거로 찾은 이름(담당: 김가명 교수)이 다른 포스터(연사 김가명)와 제목에도 쓰인다(10/18 사용자 정함).
    folder = post(data, "1001", image(1), image(2), image(3, text="image-3.txt"), title="김가명 특강 안내")
    (folder / "image-3.txt").write_text("앞 실행에서 읽은 강연 김가명", encoding="utf-8")
    fake.texts = {"image-1": "가짜 특강\n연사 김가명", "image-2": "담당: 김가명 교수 (02-000-0000)"}

    code, _ = start()

    assert code == 0
    assert (folder / "image-1.txt").read_text(encoding="utf-8") == "가짜 특강\n연사 [이름]"
    assert (folder / "image-2.txt").read_text(encoding="utf-8") == "담당: [이름] 교수 ([전화])"
    # 앞 실행에서 읽은 글자도 한 번에 가린 결과로 다시 쓴다(두 번 가려도 같다, 10/18 리뷰).
    assert (folder / "image-3.txt").read_text(encoding="utf-8") == "앞 실행에서 읽은 강연 [이름]"
    saved = processed(data, "1001")
    assert saved["title"] == "[이름] 특강 안내"
    assert saved["ocr"] == ["가짜 특강\n연사 [이름]", "담당: [이름] 교수 ([전화])", "앞 실행에서 읽은 강연 [이름]"]


def test_poster_names_keep_masking_the_post_on_later_runs(data, fake):
    # 새 포스터에서 강한 근거로 찾은 이름은 그 글의 raw meta.json(ocr_names)에 남긴다. 그래서 새 포스터가 없는 다음 실행도
    # 제목을 가린다. 이름은 그 글에만 쓰고 실행 기록·processed/에는 쓰지 않는다(10/18 사용자 정함).
    folder = post(data, "1001", image(1), title="김가명 특강 안내")
    post(data, "1002", title="김가명 특강 안내")
    fake.texts = {"image-1": "담당: 김가명 교수 (02-000-0000)"}

    for _ in range(2):
        code, log = start()
        assert code == 0 and processed(data, "1001")["title"] == "[이름] 특강 안내"

    assert len(fake.calls) == 1 and json.loads((folder.parent / "meta.json").read_text(encoding="utf-8"))["ocr_names"] == ["김가명"]
    assert processed(data, "1002")["title"] == "김가명 특강 안내"  # 다른 글에는 쓰지 않는다
    assert "김가명" not in json.dumps(processed(data, "1001"), ensure_ascii=False)
    assert "김가명" not in json.dumps(log, ensure_ascii=False)


def test_old_text_that_cannot_be_rewritten_is_only_noted(data, fake):
    # 앞 실행 글자를 다시 쓰지 못하면 메모만 남기고 실패로 세지 않는다. 새 글자는 그대로 쓴다.
    folder = post(data, "1001", image(1), image(2, text="image-2.txt"))
    (folder / "image-2.txt").mkdir()  # 글자 파일 자리를 쓸 수 없다

    code, log = start()

    assert code == 0 and counts(log) == zero(read=1) and (folder / "image-1.txt").exists()
    assert len(log["ocr"]["notes"]) == 1 and log["ocr"]["notes"][0].startswith("www-notice-11 1001번 글 image-2: ")


def test_read_images_are_not_read_again(data, fake):
    folder = post(data, "1001", image(1), image(2, text="image-2.txt"))
    (folder / "image-2.txt").write_text("앞 실행에서 읽은 글자", encoding="utf-8")

    start()
    code, log = start()

    assert [c["paths"] for c in fake.calls] == [[str(folder / "image-1")]]  # 두 번째 실행은 부르지 않는다
    assert code == 0 and counts(log) == zero()


def test_ocr_keeps_meta_files_order(data, fake):
    # 가공 결과의 ocr 칸은 meta.json files 순서다. 이번에 읽은 둘째 이미지 글자가 첫째와 셋째 사이에 들어간다.
    folder = post(data, "1001", image(1, text="image-1.txt"), image(2), {"url": "https://x.example/a.png", "kind": "image",
                                                                       "status": "받지 않는 위치"}, image(3, text="image-3.txt"))
    (folder / "image-1.txt").write_text("첫째", encoding="utf-8")
    (folder / "image-3.txt").write_text("셋째", encoding="utf-8")
    fake.texts = {"image-2": "둘째"}

    start()

    assert processed(data, "1001")["ocr"] == ["첫째", "둘째", "셋째"]


def test_only_received_images_named_by_the_crawler_are_read(data, fake):
    # 이미지(16번)는 image-<n>, cms 첨부(17번)는 디스크 이름의 확장자가 그림인 file-<attachNo>.<확장자>만 읽는다. 첨부는
    # octet-stream으로 올 수 있어 Content-Type이 아니라 이름으로 고른다. 받지 못한 줄, 파일이 없는 줄도 읽지 않는다.
    files = [
        image(1), attachment(7, "jpg"), attachment(8, "pdf"), attachment(9, "png", status="건너뜀"),
        image(2, file="poster.png"), image(3, kind="file"), image(4),
        {"url": "https://x.example/b.png", "kind": "image", "status": "실패", "tries": 1, "reason": "응답 500"},
    ]
    folder = post(data, "1001", *files)
    (folder / "image-4").unlink()
    raw(data, "www-notice-11", "1002", SY.format(1002), sy_page(), files={"file": "image-1"})  # 손으로 고친 모양

    code, log = start()

    assert fake.calls[0]["paths"] == [str(folder / "image-1"), str(folder / "file-7.jpg")]
    assert code == 0 and counts(log) == zero(read=2) and (folder / "file-7.jpg.txt").exists()
    assert log["ocr"]["notes"] == ["www-notice-11 1002번 글: meta.json의 files 모양이 달라 포스터를 보지 않았다"]


def test_test_data_and_mirror_posts_are_not_read(data, fake):
    # 시험 기간 고정글은 화면에 남지만(test_data) 이미지는 읽지 않는다(DEC-021). 미러 글은 상세가 없다.
    folder = post(data, "2001", image(1), posted="2025.09.15", pinned=True)
    mirror = {"key": "www-notice-11", "folder": "2001", "no": "2001", "mirror_of": "12482"}

    code, log = start()
    result, again = ocr.read_posters(data, [mirror], deadline=float("inf"))

    assert processed(data, "2001")["test_data"] is True and not (folder / "image-1.txt").exists()
    assert fake.calls == [] and counts(log) == zero()
    assert (result["read"], again, fake.calls) == (0, [], [])


def test_images_are_left_when_process_time_is_nearly_up(data, fake, monkeypatch):
    monkeypatch.setattr(run, "PROCESS_SECONDS", ocr.MIN_SECONDS - 1)
    post(data, "1001", image(1), image(2))

    code, log = start()

    assert fake.calls == [] and code == 0 and counts(log) == zero(left=2)


def test_images_read_py_did_not_start_for_lack_of_time_are_left_without_failure(data, fake):
    # read.py가 다음 장을 마칠 여유가 없어 멈추면(정상 끝) 남은 장은 다음 실행에 넘기고 실패로 세지 않는다.
    folder = post(data, "1001", image(1), image(2), image(3))
    fake.stop = 1

    code, log = start()

    assert [f.get("ocr_tries") for f in meta_files(folder)] == [None, None, None]
    assert code == 0 and counts(log) == zero(read=1, left=2)


def test_safety_time_limit_fails_only_the_image_being_read(data, fake):
    # 마지막 안전장치(제한 시간)에 걸리면 돌려받은 글자는 쓰고, 읽던 장(처음 못 받은 것)은 실패 한 번, 나머지는 남긴다.
    folder = post(data, "1001", image(1), image(2), image(3))
    fake.stop, fake.how = 1, "timeout"

    code, log = start()

    assert (folder / "image-1.txt").exists() and [f.get("ocr_tries") for f in meta_files(folder)] == [None, 1, None]
    assert code == 1 and log["status"] == "failed" and counts(log) == zero(read=1, failed=1, left=1)
    assert len(log["ocr"]["notes"]) == 1 and log["ocr"]["notes"][0].startswith("www-notice-11 1001번 글 image-2: ")


@pytest.mark.parametrize("how", ["crash", "timeout"])
def test_subprocess_ending_before_the_model_is_ready_is_an_environment_problem(data, fake, capsys, how):
    # 모델을 올렸다는 줄(ready) 없이 끝나면 이미지 탓이 아니다. 횟수를 올리지 않고 모두 남기고 실행은 실패로 알린다.
    folder = post(data, "1001", image(1), image(2))
    fake.stop, fake.how, fake.ready = 0, how, False

    code, log = start()

    assert [f.get("ocr_tries") for f in meta_files(folder)] == [None, None]
    assert code == 1 and log["status"] == "failed" and counts(log) == zero(left=2)
    assert log["ocr"]["error"] and log["ocr"]["error"] in capsys.readouterr().out


def test_subprocess_ending_after_ready_without_a_line_fails_the_first_image(data, fake):
    # 모델을 올린 뒤 첫 장에서 오류로 끝나면 그 장 탓으로 보고 실패로 센다. 나머지는 다음 실행에 넘긴다.
    folder = post(data, "1001", image(1), image(2))
    fake.stop, fake.how = 0, "crash"

    code, log = start()

    assert [f.get("ocr_tries") for f in meta_files(folder)] == [1, None]
    assert code == 1 and counts(log) == zero(failed=1, left=1) and log["ocr"]["error"] is None


def test_empty_text_is_kept_and_counted_apart(data, fake):
    # 글자가 없는 장도 빈 .txt와 text를 남겨 다시 읽지 않는다. 실행 기록에는 '글자 없음'으로 따로 센다.
    folder = post(data, "1001", image(1))
    fake.texts = {"image-1": ""}

    code, log = start()

    assert (folder / "image-1.txt").read_text(encoding="utf-8") == "" and meta_files(folder)[0]["text"] == "image-1.txt"
    assert code == 0 and counts(log) == zero(empty=1) and processed(data, "1001")["ocr"] == [""]


def test_text_that_cannot_be_written_fails_only_that_image(data, fake):
    folder = post(data, "1001", image(1), image(2))
    (folder / "image-1.txt").mkdir()  # 글자 파일 자리를 쓸 수 없다

    code, log = start()

    files = meta_files(folder)
    assert "text" not in files[0] and files[0]["ocr_tries"] == 1 and files[1]["text"] == "image-2.txt"
    assert code == 1 and counts(log) == zero(read=1, failed=1)
    assert processed(data, "1001")["ocr"] == [(folder / "image-2.txt").read_text(encoding="utf-8")]


def test_failing_image_is_given_up_after_fail_tries_and_goes_last(data, fake):
    folder = post(data, "1001", image(1), image(2))
    fake.texts = {"image-1": None}

    for n in range(ocr.FAIL_TRIES):
        code, log = start()
        assert code == 1 and log["ocr"]["failed"] == 1 and log["ocr"]["given_up"] == (n == ocr.FAIL_TRIES - 1)
        # 실행 기록에는 게시판 key·글 폴더·파일 이름과 이유만 남긴다.
        assert log["ocr"]["notes"] == ["www-notice-11 1001번 글 image-1: 가짜 오류"]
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


def test_only_needed_environment_goes_to_the_subprocess(data, fake, monkeypatch):
    # .env의 키·DB 주소·연락 메일은 OCR 하위 프로세스에 넘기지 않는다. PaddleOCR 설정(PADDLE_PDX_*)과 실행에 필요한 것만 넘긴다.
    for name, value in [("LLM_API_KEY", "fake-key-0000"), ("DATABASE_URL", "postgresql://user:pass@127.0.0.1/x"),
                        ("CRAWLER_CONTACT", "team@example.com"), ("PADDLE_PDX_MODEL_SOURCE", "bos"),
                        ("https_proxy", "http://proxy.example:8080"), ("NO_PROXY", "localhost"),
                        ("SSL_CERT_FILE", "ca.pem"), ("REQUESTS_CA_BUNDLE", "ca.pem"), ("OMP_NUM_THREADS", "4")]:
        monkeypatch.setenv(name, value)
    post(data, "1001", image(1))

    start()

    env = fake.calls[0]["env"]
    assert not {"LLM_API_KEY", "DATABASE_URL", "CRAWLER_CONTACT", "KONNECT_DATA_DIR"} & set(env)
    assert env["PADDLE_PDX_MODEL_SOURCE"] == "bos" and env["PATH"] == os.environ["PATH"]
    # 모델을 처음 받을 때의 프록시·인증서 설정과 CPU 스레드 수는 넘긴다(대소문자 둘 다).
    kept = {k.upper(): v for k, v in env.items()}
    assert (kept["HTTPS_PROXY"], kept["NO_PROXY"], kept["OMP_NUM_THREADS"]) == ("http://proxy.example:8080", "localhost", "4")
    assert kept["SSL_CERT_FILE"] == kept["REQUESTS_CA_BUNDLE"] == "ca.pem"


def test_missing_ocr_environment_skips_with_a_note(data, fake, monkeypatch, capsys):
    # ocr/.venv가 없으면 설치하지 않고(수백 MB) 건너뛴다. 실패로 보지 않고 메모만 남긴다.
    monkeypatch.setattr(ocr, "OCR_DIR", data.parent / "no-ocr")
    folder = post(data, "1001", image(1))

    code, log = start()

    assert fake.calls == [] and not (folder / "image-1.txt").exists() and code == 0 and log["status"] == "ok"
    assert counts(log) == zero(left=1) and "ocr/.venv" in log["ocr"]["notes"][0]
    assert "ocr/.venv" in capsys.readouterr().out


def test_old_text_that_cannot_be_read_is_not_overwritten(data, fake):
    # UTF-8이 아닌 앞 실행 글자 파일은 다시 쓰지 않는다(빈 글자로 덮지 않는다). 가공 결과의 글자도 비지 않는다.
    folder = post(data, "1001", image(1), image(2, text="image-2.txt"))
    old = "앞 실행 글자 문의".encode("cp949")
    (folder / "image-2.txt").write_bytes(old)

    code, _ = start()

    assert code == 0 and (folder / "image-2.txt").read_bytes() == old
    assert processed(data, "1001")["ocr"][1] != "" and processed(data, "1001")["ocr"][0] != ""
