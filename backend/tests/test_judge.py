# 채점 묶음(collect 명세 7절, 작업 P7 ②) 시험. 가공 결과(processed/) 모양의 가짜 글만 쓰고 AI를 부르지 않는다.
import json
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from konnect.extract import judge

FACTS = {
    "summary": "가짜 장학금 신청 안내", "info": "10명 · 100만 원", "fields": [["대상", "재학생"]],
    "tasks": [{"ord": 1, "date": "2026-10-28", "text": "신청서 제출"}],
    "conds": [{"type": "grade", "text": "2~3학년", "value": {"min": 2, "max": 3}}],
    "nationality": "any", "notice_type": "모집", "program_name": "가짜장학금", "not_for_students": False,
}


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data/state").mkdir(parents=True)
    (tmp_path / "data/state/names.txt").write_text("김나명\n", encoding="utf-8")
    return tmp_path / "data"


def done(data, folder, root="processed", **over):
    """AI 추출(P6)까지 끝난 가공 결과 글 하나를 둔다. over로 칸을 바꾸고, 값이 None인 facts·extract는 뺀다."""
    post = {
        "title": "가짜 장학금 모집", "posted": "2026-10-02", "dept": "학생지원팀", "label": None,
        "body": "신청 10. 28.까지\n문의 [이름] [전화]", "images": [], "files": [{"name": "신청서.hwp", "url": None}],
        "links": [], "url": f"https://www.kookmin.ac.kr/user/kmuNews/notice/11/{folder}/view.do", "template_unknown": False,
        "key": "www-notice-11", "folder": folder, "no": folder, "pinned": False, "test_data": False, "ocr": [],
        "category": "장학", "info_location": "본문", "facts": FACTS,
        "extract": {"prompt": "facts-v1", "apply_start": None, "apply_end": "2026-10-28", "net": True},
        **over,
    }
    post = {k: v for k, v in post.items() if not (k in ("facts", "extract") and v is None)}
    path = data / root / "www-notice-11" / f"{folder}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(post, ensure_ascii=False), encoding="utf-8")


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


def test_tuning_batch_leaves_out_test_data_unknown_dates_and_posts_without_facts(data, tmp_path):
    done(data, "1001")
    done(data, "1002", test_data=True)  # 지금도 고정된 시험 기간 글(DEC-1007)
    done(data, "1003", posted=None)  # 게시일을 끝내 모르는 글(DEC-1012)
    done(data, "1004", facts=None, extract=None, unmasked=True)  # 가리기가 놓친 글, 아직 추출하지 않은 글
    done(data, "1005", title="2026 가짜장학금 합격자 명단")  # 명단 글은 심판에게도 보내지 않는다(DEC-1094)
    done(data, "1006", body="문의 김나명 [전화]")  # 이름 목록의 이름이 남은 글

    judge.main(["--out", str(tmp_path / "r1")])

    assert [i["answer"]["apply_end"] for i in items(tmp_path / "r1")] == ["2026-10-28"]
    assert "김나명" not in "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "r1/batches").glob("*"))


def test_test_data_batch_is_made_from_test_processed_with_every_post(data, tmp_path):
    done(data, "1001", root="test-processed", test_data=True, posted=None)
    done(data, "1002")  # 평소 결과는 섞지 않는다

    judge.main(["--out", str(tmp_path / "t1"), "--test-data"])

    assert len(items(tmp_path / "t1")) == 1


def test_batches_are_split(data, tmp_path, monkeypatch):
    monkeypatch.setattr(judge, "BATCH", 2)
    for no in range(1001, 1006):
        done(data, str(no))

    judge.main(["--out", str(tmp_path / "r1")])

    assert sorted(p.name for p in (tmp_path / "r1/batches").glob("*")) == ["001.json", "002.json", "003.json"]
    assert len(items(tmp_path / "r1")) == 5


def test_folder_gets_the_judge_prompt_and_settings_that_block_the_data_folder(data, tmp_path):
    done(data, "1001")

    judge.main(["--out", str(tmp_path / "r1")])

    prompt = (Path(judge.__file__).parent / "prompts" / f"{judge.PROMPT}.md").read_text(encoding="utf-8")
    assert (tmp_path / "r1/CLAUDE.md").read_text(encoding="utf-8") == prompt
    settings = json.loads((tmp_path / "r1/.claude/settings.json").read_text(encoding="utf-8"))
    perms = settings["permissions"]
    assert perms["defaultMode"] == "dontAsk" and perms["allow"] == ["Edit(/answers/**)"]
    for tool in ("Bash", "PowerShell", "Monitor", "WebFetch", "WebSearch", "Agent", "mcp__*"):
        assert tool in perms["deny"]
    [rule] = [r for r in perms["deny"] if r.startswith("Read(")]
    assert rule.startswith("Read(//") and rule.endswith("/data/**)")  # 원본 폴더 전체(raw/, test-raw/, state/)
    assert settings["autoMemoryEnabled"] is False and settings["disableAllHooks"] is True


def test_drive_path_becomes_the_rule_shape():
    assert judge.rule_path(PureWindowsPath(r"C:\konnect-data")) == "//c/konnect-data/**"
    assert judge.rule_path(PurePosixPath("/srv/konnect-data")) == "//srv/konnect-data/**"


@pytest.mark.parametrize("where", ["inside data", "holds data", "inside repo", "not empty"])
def test_folder_must_be_outside_the_data_folder_and_the_repo_and_empty(data, tmp_path, where):
    done(data, "1001")
    out = {
        "inside data": data / "judge", "holds data": tmp_path, "inside repo": judge.REPO / "judge-out",
        "not empty": tmp_path / "old",
    }[where]
    if where == "not empty":
        (out / "answers").mkdir(parents=True)

    assert judge.main(["--out", str(out)]) == 1
    assert not (out / "batches").exists()
