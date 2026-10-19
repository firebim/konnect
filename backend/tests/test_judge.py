# 채점 묶음(collect 명세 7절, 작업 P7 ②) 시험. 가공 결과(processed/) 모양의 가짜 글만 쓰고 AI를 부르지 않는다.
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from konnect.crawler.boards import load_boards
from konnect.extract import facts, judge

FACTS = {
    "summary": "가짜 장학금 신청 안내", "info": "10명 · 100만 원", "fields": [["대상", "재학생"]],
    "tasks": [{"ord": 1, "date": "2026-10-28", "text": "신청서 제출"}],
    "conds": [{"type": "grade", "text": "2~3학년", "value": {"min": 2, "max": 3}}],
    "nationality": "any", "notice_type": "모집", "program_name": "가짜장학금", "not_for_students": False,
}
BOARD = {b["key"]: b["name"] for b in load_boards()}["www-notice-11"]


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data/state").mkdir(parents=True)
    (tmp_path / "data/test-raw").mkdir()
    (tmp_path / "data/state/names.txt").write_text("김나명\n", encoding="utf-8")
    return tmp_path / "data"


def done(data, folder, root="processed", sent=None, ocr_names=(), **over):
    """AI 추출(P6)까지 끝난 가공 결과 글 하나와 그 원본 meta.json을 둔다. over로 칸을 바꾸고, 값이 None인 facts·extract는
    뺀다. 해시는 지금 글로 추출이 보낸 글이고, sent를 주면 그 글을 보낸 옛 결과다."""
    post = {
        "title": "가짜 장학금 모집", "posted": "2026-10-02", "dept": "학생지원팀", "label": None,
        "body": "신청 10. 28.까지\n문의 [이름] [전화]", "images": [], "files": [{"name": "신청서.hwp", "url": None}],
        "links": [], "url": f"https://www.kookmin.ac.kr/user/kmuNews/notice/11/{folder}/view.do", "template_unknown": False,
        "key": "www-notice-11", "folder": folder, "no": folder, "pinned": False, "test_data": False, "ocr": [],
        "category": "장학", "info_location": "본문", "facts": FACTS, **over,
    }
    text = sent or facts.user_text(post, BOARD, post["category"] is None)[0]
    post.setdefault("extract", {
        "prompt": "facts-v1", "model": "llm-x qwen3-27b", "reply_model": "llm-x qwen3-27b",
        "hash": hashlib.sha256(text.encode()).hexdigest(), "apply_start": None, "apply_end": "2026-10-28", "net": True,
    })
    post = {k: v for k, v in post.items() if not (k in ("facts", "extract") and v is None)}
    path = data / root / "www-notice-11" / f"{folder}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(post, ensure_ascii=False), encoding="utf-8")
    meta = data / root.replace("processed", "raw") / "www-notice-11" / folder / "meta.json"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps({"no": folder, "ocr_names": list(ocr_names)}, ensure_ascii=False), encoding="utf-8")


def items(out):
    return [i for path in sorted((out / "batches").glob("*.json")) for i in json.loads(path.read_text(encoding="utf-8"))["items"]]


def test_batch_has_the_masked_text_and_the_answer_with_the_rule_category(data, tmp_path):
    done(data, "1001")
    done(data, "1002", category=None, facts={**FACTS, "category": "교내활동"}, info_location="이미지만")

    assert judge.main(["--out", str(tmp_path / "r1")]) == 0

    one, two = sorted(items(tmp_path / "r1"), key=lambda i: "카테고리 정하기: 예" in i["text"])
    assert "[전화]" in one["text"] and "가짜 장학금 모집" in one["text"] and "신청서.hwp" in one["text"]
    assert one["answer"] == {
        "apply_start": None, "apply_end": "2026-10-28", "category": "장학", "category_by": "규칙", **FACTS,
    }
    assert one["info_location"] == "본문" and two["info_location"] == "이미지만"
    assert two["answer"]["category"] == "교내활동" and two["answer"]["category_by"] == "AI"
    assert sorted(i["id"] for i in (one, two)) == ["0001", "0002"]  # 글번호는 넣지 않는다(DEC-021)
    assert "1001" not in json.dumps([one, two])
    made = json.loads((tmp_path / "r1/made.json").read_text(encoding="utf-8"))
    assert made["facts"] == "facts-v1" and made["judge"] == "judge-v1" and made["test_data"] is False
    assert made["items"] == 2 and made["models"] == {"llm-x qwen3-27b": 2}


def test_tuning_batch_leaves_out_test_data_unknown_dates_and_posts_without_facts(data, tmp_path):
    done(data, "1001")
    done(data, "1002", test_data=True)  # 지금도 고정된 시험 기간 글(DEC-1007)
    done(data, "1003", posted=None)  # 게시일을 끝내 모르는 글(DEC-1012)
    done(data, "1004", facts=None, extract=None, unmasked=True)  # 가리기가 놓친 글, 아직 추출하지 않은 글
    done(data, "1005", title="2026 가짜장학금 합격자 명단", sent="명단")  # 명단 글은 심판에게도 보내지 않는다(DEC-1094)
    done(data, "1006", body="문의 김나명 [전화]")  # 이름 목록의 이름이 남은 글
    done(data, "1007", body="포스터 문의 박가명 조교", ocr_names=["박가명"])  # 그 글의 포스터 이름이 남은 글
    done(data, "1008")
    (data / "test-raw/www-notice-11/1008").mkdir(parents=True)  # 표시 없이 남은 옛 결과지만 시험 데이터에도 있는 글
    (data / "test-raw/www-notice-11/1008/meta.json").write_text("{}", encoding="utf-8")

    judge.main(["--out", str(tmp_path / "r1")])

    assert [i["answer"]["apply_end"] for i in items(tmp_path / "r1")] == ["2026-10-28"]
    batches = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "r1/batches").glob("*"))
    assert "김나명" not in batches and "박가명" not in batches
    left = json.loads((tmp_path / "r1/made.json").read_text(encoding="utf-8"))["left"]
    assert left == {"no_facts": 1, "old_extract": 0, "roster": 1, "test_data": 2, "date_unknown": 1, "unmasked": 2}


def test_answer_made_from_another_text_or_prompt_is_left_out(data, tmp_path, monkeypatch):
    done(data, "1001", sent="옛 본문으로 보낸 글")  # 다시 부르지 못해 옛 결과가 남은 글
    done(data, "1002")
    done(data, "1003")
    monkeypatch.setattr(facts, "PROMPT", "facts-v2")  # 지시문을 올린 뒤 아직 다시 추출하지 않았다

    judge.main(["--out", str(tmp_path / "r1")])

    assert items(tmp_path / "r1") == []
    assert json.loads((tmp_path / "r1/made.json").read_text(encoding="utf-8"))["left"]["old_extract"] == 3


def test_answer_text_is_masked_again_with_the_post_names(data, tmp_path):
    done(data, "1001", facts={**FACTS, "summary": "가짜 장학금 김나명 조교 안내"})

    judge.main(["--out", str(tmp_path / "r1")])

    [item] = items(tmp_path / "r1")
    assert item["answer"]["summary"] == "가짜 장학금 조교 안내"


def test_tuning_batch_needs_test_raw(data, tmp_path):
    done(data, "1001")
    (data / "test-raw").rmdir()  # 없으면 가공이 시험 데이터에도 있는 글을 표시하지 못했다(P1 리뷰)

    assert judge.main(["--out", str(tmp_path / "r1")]) == 1
    assert not (tmp_path / "r1").exists()


def test_test_data_batch_is_made_from_test_processed_with_every_post(data, tmp_path):
    done(data, "1001", root="test-processed", test_data=True, posted=None)
    done(data, "1002")  # 평소 결과는 섞지 않는다

    judge.main(["--out", str(tmp_path / "t1"), "--test-data"])

    assert len(items(tmp_path / "t1")) == 1


def test_batches_are_split_by_count_and_by_length(data, tmp_path, monkeypatch):
    monkeypatch.setattr(judge, "BATCH", 2)
    monkeypatch.setattr(judge, "CHARS", 5000)
    for no in range(1001, 1006):
        done(data, str(no))
    for no, ch in (("1006", "가"), ("1007", "나"), ("1008", "다")):
        done(data, no, body=ch * 3000)  # 둘이면 상한을 넘는다

    judge.main(["--out", str(tmp_path / "r1")])

    got = [json.loads(p.read_text(encoding="utf-8"))["items"] for p in sorted((tmp_path / "r1/batches").glob("*"))]
    assert sum(map(len, got)) == 8 and max(map(len, got)) == 2
    for batch in got:
        assert len(batch) == 1 or sum(len(json.dumps(i, ensure_ascii=False)) for i in batch) <= 5000
    assert len(got) >= 5  # 긴 글 셋은 혼자, 짧은 글 다섯은 둘씩


def test_folder_gets_the_judge_prompt_and_settings_that_block_the_data_folder(data, tmp_path):
    done(data, "1001")

    judge.main(["--out", str(tmp_path / "r1")])

    prompt = (Path(judge.__file__).parent / "prompts" / f"{judge.PROMPT}.md").read_text(encoding="utf-8")
    assert (tmp_path / "r1/CLAUDE.md").read_text(encoding="utf-8") == prompt
    settings = json.loads((tmp_path / "r1/.claude/settings.json").read_text(encoding="utf-8"))
    perms = settings["permissions"]
    assert perms["defaultMode"] == "dontAsk" and perms["allow"] == ["Edit(./answers/**)"]
    for rule in ("Bash", "PowerShell", "Monitor", "WebFetch", "WebSearch", "Agent", "mcp__*", "Edit(./CLAUDE.md)",
                 "Edit(./.claude/**)", "Edit(./batches/**)"):
        assert rule in perms["deny"]
    [rule] = [r for r in perms["deny"] if r.startswith("Read(")]
    assert rule.startswith("Read(//") and rule.endswith("/data/**)")  # 원본 폴더 전체(raw/, test-raw/, state/)
    assert settings["autoMemoryEnabled"] is False and settings["disableAllHooks"] is True


def test_drive_path_becomes_the_rule_shape():
    assert judge.rule_path(PureWindowsPath(r"C:\konnect-data")) == "//c/konnect-data/**"
    assert judge.rule_path(PurePosixPath("/srv/konnect-data")) == "//srv/konnect-data/**"


@pytest.mark.parametrize("where", ["inside data", "holds data", "inside repo", "inside another repo", "not empty"])
def test_folder_must_be_outside_the_data_folder_and_repos_and_empty(data, tmp_path, where):
    done(data, "1001")
    out = {
        "inside data": data / "judge", "holds data": tmp_path, "inside repo": judge.REPO / "judge-out",
        "inside another repo": tmp_path / "clone/judge", "not empty": tmp_path / "old",
    }[where]
    if where == "inside another repo":
        (tmp_path / "clone").mkdir()
        (tmp_path / "clone/.git").write_text("gitdir: x", encoding="utf-8")  # worktree는 .git이 파일이다
    if where == "not empty":
        (out / "answers").mkdir(parents=True)

    assert judge.main(["--out", str(out)]) == 1
    assert not (out / "batches").exists()
