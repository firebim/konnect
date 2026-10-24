# 새 파이프라인 ③ 글자 뽑기 시험. 학교 사이트·OCR 환경을 부르지 않고 가짜 원본과 가짜 글자 읽기를 쓴다.
import json

import pytest
from test_process import SY, raw, sy_page

from konnect.pipeline import extract

KEY = "www-notice-11"  # 본교 교외채용(boards.yaml)


@pytest.fixture
def sent():
    return []  # read.py로 보낸 경로


@pytest.fixture
def data(tmp_path, monkeypatch, sent):
    (tmp_path / "state").mkdir()

    def fake_read(paths, seconds):  # read.py 대신. 받은 경로를 남기고 경로마다 가짜 글자를 준다
        sent.extend(paths)
        return {p: {"path": p, "text": "포스터 글자 문의 010-1234-5678"} for p in paths}

    monkeypatch.setattr(extract, "_read_files", fake_read)
    return tmp_path


def record(data, folder):
    return json.loads((data / "pipeline" / KEY / f"{folder}.json").read_text(encoding="utf-8"))


def test_body_is_masked_and_saved_with_fields(data):
    body = "신청 기간 10. 28.까지<br>문의 kim@kookmin.ac.kr 010-1234-5678" + "<br>모집 안내" * 20
    raw(data, KEY, "1001", SY.format(1001), sy_page("가명장학금 모집", body), label="장학", pinned=True)
    got = extract.extract(data, [(KEY, "1001")])
    assert got["read"] == 1
    r = record(data, "1001")
    assert r["title"] == "가명장학금 모집" and r["posted"] == "2026-10-02" and r["pinned"] is True
    assert "kim@kookmin.ac.kr" not in r["body"] and "010-1234-5678" not in r["body"]  # 가린 글만 남는다
    assert r["info_location"] == "본문" and r["roster"] is False and r["texts"] == []
    assert r["url"] == SY.format(1001)


def test_images_and_attachments_are_read_masked_and_kept(data, sent):
    files = [
        {"url": "https://www.kookmin.ac.kr/a.png", "kind": "image", "status": "받음", "file": "image-1"},
        {"url": "https://software.kookmin.ac.kr/f", "kind": "file", "status": "받음", "file": "file-5.pdf", "name": "안내.pdf"},
        {"url": "https://x.kookmin.ac.kr/w", "kind": "file", "status": "허가 필요"},  # 받지 못한 것은 읽지 않는다
    ]
    raw(data, KEY, "1002", SY.format(1002), sy_page("포스터 공지", "포스터 참고"), files=files)
    for name in ("image-1", "file-5.pdf"):
        (data / "raw" / KEY / "1002" / "files").mkdir(exist_ok=True)
        (data / "raw" / KEY / "1002" / "files" / name).write_bytes(b"x")
    extract.extract(data, [(KEY, "1002")])
    assert [p.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for p in sent] == ["image-1", "file-5.pdf"]
    r = record(data, "1002")
    assert [t["file"] for t in r["texts"]] == ["image-1", "file-5.pdf"]
    assert all("010-1234-5678" not in t["text"] for t in r["texts"])
    saved = (data / "raw" / KEY / "1002" / "files" / "image-1.txt").read_text(encoding="utf-8")
    assert "010-1234-5678" not in saved  # 디스크에는 가린 글자만 쓴다
    meta = json.loads((data / "raw" / KEY / "1002" / "meta.json").read_text(encoding="utf-8"))
    assert meta["files"][0]["text"] == "image-1.txt"
    sent.clear()
    extract.extract(data, [(KEY, "1002")])
    assert sent == []  # 이미 읽은 파일은 다시 읽지 않는다
    assert [t["file"] for t in record(data, "1002")["texts"]] == ["image-1", "file-5.pdf"]


def test_roster_post_is_marked(data):
    raw(data, KEY, "1003", SY.format(1003), sy_page("2026 장학생 선발 결과 발표", "명단 참고"))
    extract.extract(data, [(KEY, "1003")])
    assert record(data, "1003")["roster"] is True  # 명단 글은 AI로 보내지 않는다(다음 단계가 이 표시를 본다)


def test_post_without_detail_is_skipped(data):
    raw(data, KEY, "1004", SY.format(1004), None, skipped="요청하지 않는 주소")
    got = extract.extract(data, [(KEY, "1004")])
    assert got["skipped"] == 1 and not (data / "pipeline" / KEY / "1004.json").exists()
