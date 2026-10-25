# 게시일로 다듬기·시험 폴더를 떼어 만드는 도구(결정 기록 2026-10-24-extraction-test-by-post-date.md) 시험.
# 학교 사이트와 llm-x에 요청하지 않고 test_process의 가짜 원본 폴더 도구를 쓴다.
from datetime import date

from test_process import SY, listing, raw, sy_page

from konnect.extract import subset

KEY = "www-notice-11"  # 본교 게시판(syworks 엔진)


def data_dir(tmp_path):
    """게시일이 10/2·10/3·10/16·10/17인 글 넷과 날짜를 모르는 글 하나가 있는 원본 폴더."""
    data = tmp_path / "data"
    for no, posted in (("1", "2026.10.02"), ("2", "2026.10.03"), ("3", "2026.10.16"), ("4", "2026.10.17"), ("5", None)):
        # 받은 시각보다 뒤인 게시일은 가공이 믿지 않으므로 10/24에 받은 것으로 둔다.
        raw(data, KEY, no, SY.format(no), sy_page(title=f"글 {no}", posted=posted), fetched_at="2026-10-24T07:00:00+09:00")
    (data / "raw" / KEY / "2" / "files").mkdir()
    (data / "raw" / KEY / "2" / "files" / "image-1.txt").write_text("포스터 글자", encoding="utf-8")
    listing(data, KEY, "20261024-070000-p1.html", "<html></html>")
    state = data / "state"
    (state / "ai-names" / KEY).mkdir(parents=True)
    (state / "ai-names" / KEY / "2.txt").write_text("", encoding="utf-8")
    (state / "names.txt").write_text("홍길동\n", encoding="utf-8")
    (state / "start-date.txt").write_text("2026-08-25\n", encoding="utf-8")
    (state / "run.lock").write_text("", encoding="utf-8")
    return data


def test_copies_only_posts_whose_read_date_is_in_range(tmp_path):
    data, out = data_dir(tmp_path), tmp_path / "practice"

    got = subset.make(data, out, date(2026, 10, 3), date(2026, 10, 16))

    assert got == {"copied": 2, "date_unknown": 1}
    assert sorted(p.name for p in (out / "raw" / KEY).iterdir()) == ["2", "3"]
    assert (out / "raw" / KEY / "2" / "files" / "image-1.txt").read_text(encoding="utf-8") == "포스터 글자"


def test_copies_lists_and_state_but_not_the_lock_and_marks_no_test_raw(tmp_path):
    data, out = data_dir(tmp_path), tmp_path / "practice"

    subset.make(data, out, date(2026, 10, 3), date(2026, 10, 16))

    assert (out / "lists" / KEY / "20261024-070000-p1.html").exists()
    assert (out / "state" / "names.txt").read_text(encoding="utf-8") == "홍길동\n"
    assert (out / "state" / "start-date.txt").exists()
    assert (out / "state" / "ai-names" / KEY / "2.txt").exists()
    assert not (out / "state" / "run.lock").exists()
    # 작년 시험 데이터는 지워졌다. 빈 test-raw/가 있어야 judge --out이 다듬기 묶음을 만든다.
    assert (out / "test-raw").is_dir() and not any((out / "test-raw").iterdir())


def test_open_end_takes_everything_from_since(tmp_path):
    data, out = data_dir(tmp_path), tmp_path / "test-set"

    got = subset.make(data, out, date(2026, 10, 17), None)

    assert got["copied"] == 1
    assert [p.name for p in (out / "raw" / KEY).iterdir()] == ["4"]


def test_refuses_a_folder_that_is_not_empty_or_inside_the_data_folder(tmp_path):
    data = data_dir(tmp_path)
    full = tmp_path / "full"
    full.mkdir()
    (full / "x").write_text("", encoding="utf-8")

    for out in (full, data / "practice"):
        try:
            subset.make(data, out, date(2026, 10, 3), date(2026, 10, 16))
        except ValueError:
            continue
        raise AssertionError(f"{out}를 받았다")
    assert not (data / "practice").exists()
