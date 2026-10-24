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
        "prompt": "facts-v7", "model": "llm-x qwen3-27b", "reply_model": "llm-x qwen3-27b",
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
    assert made["facts"] == "facts-v7" and made["judge"] == "judge-v2" and made["test_data"] is False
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


# 심판 답 모으기(작업 P7 ③). 답은 가짜 심판 답이다.
OK = {"verdict": "맞음", "evidence": ""}
FIELDS = ("apply_start", "apply_end", "category", "summary", "info", "fields", "tasks", "conds_missing", "nationality",
          "notice_type", "program_name", "not_for_students")  # 지시문 '답 파일'의 칸(conds 밖)


def judged(out, pick=lambda item: {}, only=None):
    """묶음마다 모든 칸이 맞음인 가짜 심판 답을 answers/에 쓴다. pick(글)이 바꿀 칸을 주고, only면 그 묶음만 쓴다."""
    for path in sorted((out / "batches").glob("*.json"))[:only]:
        batch = json.loads(path.read_text(encoding="utf-8"))["items"]
        got = [{"id": i["id"], **dict.fromkeys(FIELDS, OK), "conds": [OK] * len(i["answer"]["conds"]), **pick(i)} for i in batch]
        (out / "answers" / path.name).write_text(json.dumps({"prompt": "judge-v2", "items": got}, ensure_ascii=False), encoding="utf-8")


def scores(data):
    return [json.loads(p.read_text(encoding="utf-8")) for p in (data / "scores").glob("*.json")]


def test_score_counts_verdicts_unknowns_and_wrongly_hidden_posts(data, tmp_path, capsys):
    gpa = {"type": "gpa", "text": "성적 우수자", "value": "모름"}
    done(data, "1001")
    done(data, "1002", info_location="이미지만", facts={**FACTS, "summary": "둘", "nationality": "모름", "conds": [gpa]})
    done(data, "1003", info_location="첨부만", facts={**FACTS, "summary": "셋"})
    judge.main(["--out", str(tmp_path / "r1")])
    wrong = {"verdict": "틀림", "evidence": "가짜 근거 문장"}
    judged(tmp_path / "r1", lambda i: {
        FACTS["summary"]: {"apply_end": {**wrong, "narrower": True}},  # 마감이 공지보다 이르다
        "둘": {"conds": [{**wrong, "narrower": False}], "category": {"verdict": "판단 불가", "evidence": ""}},  # 넓게 틀림
        "셋": {"nationality": {**wrong, "narrower": True}, "conds": [{**wrong, "narrower": True}]},  # 한 글에 둘이어도 1건
    }[i["answer"]["summary"]])
    capsys.readouterr()

    assert judge.main(["--score", str(tmp_path / "r1")]) == 0

    [got] = scores(data)
    assert got["batches"] == 1 and got["scored_batches"] == 1 and got["items"] == 3
    assert got["hidden"] == 2 and got["not_body"] == 2 and got["hidden_not_body"] == 1
    assert got["verdicts"]["apply_end"] == {"맞음": 2, "틀림": 1}
    assert got["verdicts"]["category"] == {"맞음": 2, "판단 불가": 1}
    assert got["verdicts"]["conds"] == {"맞음": 1, "틀림": 2}  # 조건 하나씩
    assert got["verdicts"]["not_for_students"] == {"맞음": 3}
    assert got["unknown"] == {"nationality": [1, 3], "notice_type": [0, 3], "conds": [1, 3]}  # 후보 답의 "모름"
    assert "가짜 근거 문장" in json.dumps(got["answers"], ensure_ascii=False)  # 근거 문장은 원본 폴더 결과 파일에만
    assert got["made"]["judge"] == "judge-v2"
    out = capsys.readouterr().out
    assert "잘못 숨긴 공지 2건" in out and "가짜 근거 문장" not in out and "둘" not in out


def test_score_counts_only_batches_with_answers(data, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(judge, "BATCH", 1)
    done(data, "1001")
    done(data, "1002")
    judge.main(["--out", str(tmp_path / "r1")])
    judged(tmp_path / "r1", only=1)  # 다듬기는 앞 묶음 몇 개만 채점한다

    assert judge.main(["--score", str(tmp_path / "r1")]) == 0

    [got] = scores(data)
    assert got["batches"] == 2 and got["scored_batches"] == 1 and got["items"] == 1
    assert "채점한 묶음 1/2개" in capsys.readouterr().out


@pytest.mark.parametrize(
    "bad", ["not json", "other id", "no verdict", "odd verdict", "no evidence", "conds count", "no narrower"]
)
def test_score_refuses_answers_not_in_the_prompt_shape(data, tmp_path, bad):
    done(data, "1001")
    judge.main(["--out", str(tmp_path / "r1")])
    judged(tmp_path / "r1", lambda i: {
        "not json": {}, "other id": {"id": "9999"}, "no verdict": {"summary": {"evidence": ""}},
        "odd verdict": {"info": {"verdict": "아마 맞음", "evidence": ""}}, "no evidence": {"tasks": {"verdict": "맞음"}},
        "conds count": {"conds": []},
        "no narrower": {"category": {"verdict": "틀림", "evidence": ""}},  # 숨기는지 모르면 셀 수 없다
    }[bad])
    if bad == "not json":
        (tmp_path / "r1/answers/001.json").write_text("판정을 다 했습니다", encoding="utf-8")

    assert judge.main(["--score", str(tmp_path / "r1")]) == 1
    assert not (data / "scores").exists()


@pytest.mark.parametrize("field", ["category", "apply_end", "nationality", "conds", "summary", "conds_missing"])
@pytest.mark.parametrize("narrower", [True, False])
def test_each_field_that_can_hide_a_post_is_counted_alone(data, tmp_path, field, narrower):
    done(data, "1001")
    judge.main(["--out", str(tmp_path / "r1")])
    wrong = {"verdict": "틀림", "evidence": "", "narrower": narrower}
    judged(tmp_path / "r1", lambda i: {field: [wrong] if field == "conds" else wrong})

    judge.main(["--score", str(tmp_path / "r1")])

    # 요약이 틀리거나 조건을 빠뜨린 것은 공지를 숨기지 않는다(7절)
    assert scores(data)[0]["hidden"] == (narrower and field not in ("summary", "conds_missing"))


@pytest.mark.parametrize("cond, hides", [
    ({"type": "grade", "text": "2~3학년", "value": {"min": 2, "max": 3}}, True),
    ({"type": "course", "text": "학부생", "value": None}, False),
    ({"type": "history", "text": "수혜자 제외", "value": None}, False),
    ({"type": "unresolved", "text": "졸업자", "value": None}, False),
    ({"type": "grade", "text": "저학년", "value": "모름"}, False),
    ({"type": "gpa", "text": "직전학기 3.0 이상", "value": {"min": 3.0, "scope": "last"}}, False),
    ({"type": "gpa", "text": "평균 3.0 이상", "value": {"min": 3.0, "scope": "cumulative"}}, True),
    ({"type": "major", "text": "경영정보학부", "value": {"majors": ["경영정보학부"]}}, True),
    ({"type": "major", "text": "참여학과", "value": {"majors": ["경영정보학부", "가짜학과"]}}, False),  # 목록 밖 이름(DIFF-256)
    ({"type": "lang", "text": "TOEIC 700점", "value": {"tests": {"TOEIC": 700}}}, True),
    ({"type": "lang", "text": "토익스피킹 Lv.6", "value": {"tests": {"TOEIC Speaking": "Lv.6"}}}, False),  # 기준을 못 읽음
    ({"type": "status", "text": "재학생", "value": {"allowed": ["재학"]}}, True),  # 휴학생이 떨어진다
    ({"type": "status", "text": "재학·휴학생", "value": {"allowed": ["재학", "휴학"]}}, False),  # 졸업생은 판정하지 않는다
])
def test_narrower_cond_hides_only_when_programs_can_say_not_eligible(data, tmp_path, capsys, cond, hides):
    # programs 4-3절: 판정할 수 없는 종류와 값 "모름"은 늘 확인 필요라 지원 불가가 되지 않는다(10/19 사용자 정함)
    done(data, "1001", facts={**FACTS, "conds": [cond]})
    judge.main(["--out", str(tmp_path / "r1")])
    judged(tmp_path / "r1", lambda i: {"conds": [{"verdict": "틀림", "evidence": "", "narrower": True}]})
    capsys.readouterr()

    judge.main(["--score", str(tmp_path / "r1")])

    [got] = scores(data)
    assert got["hidden"] == hides and got["narrow_unknown"] == (not hides)
    assert f"확인 필요로 보여 숨지 않는 글 {int(not hides)}건" in capsys.readouterr().out


def test_score_refuses_a_data_folder_inside_a_repo(data, tmp_path):
    done(data, "1001")
    judge.main(["--out", str(tmp_path / "r1")])
    judged(tmp_path / "r1")
    (data / ".git").write_text("gitdir: x", encoding="utf-8")  # 근거 문장(가린 시험 글)이 커밋될 수 있다(5절)

    assert judge.main(["--score", str(tmp_path / "r1")]) == 1
    assert not (data / "scores").exists()


def test_test_data_score_warns_when_some_batches_are_not_judged(data, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(judge, "BATCH", 1)
    done(data, "1001", root="test-processed", test_data=True)
    done(data, "1002", root="test-processed", test_data=True)
    judge.main(["--out", str(tmp_path / "t1"), "--test-data"])
    judged(tmp_path / "t1", only=1)
    capsys.readouterr()

    judge.main(["--score", str(tmp_path / "t1")])

    out = capsys.readouterr().out
    assert "잘못 숨긴 공지 0건을 판정하지 않는다" in out  # 채점하지 않은 묶음의 글은 0건에 들지 않았다
    assert "묶음에서 뺀 글: 추출 결과 없음 0건" in out


def test_test_data_score_warns_when_some_posts_were_left_out_of_the_batches(data, tmp_path, capsys):
    done(data, "1001", root="test-processed", test_data=True)
    done(data, "1002", root="test-processed", test_data=True, sent="옛 본문으로 보낸 글")  # 다시 추출이 덜 됐다
    judge.main(["--out", str(tmp_path / "t1"), "--test-data"])
    judged(tmp_path / "t1")
    capsys.readouterr()

    judge.main(["--score", str(tmp_path / "t1")])

    assert "잘못 숨긴 공지 0건을 판정하지 않는다" in capsys.readouterr().out  # 심판이 보지 않은 시험 글이 있다


def test_changed_from_keeps_only_posts_whose_sent_text_or_answer_changed(data, tmp_path):
    # 다듬기 2바퀴부터는 AI 답이 앞 바퀴와 달라진 글만 다시 채점한다(2026-10-24-extraction-test-by-post-date.md).
    done(data, "1001")
    done(data, "1002", title="다른 가짜 모집")
    assert judge.main(["--out", str(tmp_path / "r1")]) == 0
    same = next(i["id"] for i in items(tmp_path / "r1") if "다른 가짜 모집" not in i["text"])
    wider = {**FACTS, "conds": [{"type": "grade", "text": "2~3학년", "value": {"min": 1, "max": 3}}]}
    done(data, "1002", title="다른 가짜 모집", facts=wider)

    assert judge.main(["--out", str(tmp_path / "r2"), "--changed-from", str(tmp_path / "r1")]) == 0

    again = items(tmp_path / "r2")
    assert [(i["id"], i["answer"]["conds"][0]["value"]) for i in again] == [("0001", {"min": 1, "max": 3})]
    made = json.loads((tmp_path / "r2/made.json").read_text(encoding="utf-8"))
    assert made["items"] == 1
    assert made["changed_from"] == {"folder": str((tmp_path / "r1").resolve()), "unchanged": [same]}

def test_changed_from_needs_a_folder_made_by_out(data, tmp_path):
    done(data, "1001")

    assert judge.main(["--out", str(tmp_path / "r2"), "--changed-from", str(tmp_path / "없음")]) == 1
    assert not (tmp_path / "r2").exists()
