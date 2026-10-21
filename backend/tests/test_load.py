# 적재(collect 명세 8절, 작업 P9 ①) 시험. 임시 원본 폴더를 가공(run --step process)한 뒤 run --step load로 개발 DB에 넣는다.
# 시험마다 되돌린다(conftest의 conn). 개발 DB에 적재한 실제 공지가 있어도 깨지지 않게 이 시험이 넣은 글만 읽는다.
import json
from datetime import datetime

import pytest
from sqlalchemy import func, select

from konnect.core.tables.notices import boards, crawl_runs, notice_facts, notice_files, notices
from konnect.crawler import run
from konnect.crawler.fetch import KST
from test_files import KEP, POSTER
from test_mask import cms_page
from test_process import CMS, SY, raw, sy_page

KEY, CMS_KEY = "www-notice-11", "software-notice"
# 정기 실행(7·12·17·22시)과 겹치지 않는 시각이라 개발 DB의 실제 실행 기록과 started_at이 겹치지 않는다.
PROCESS = datetime(2026, 10, 17, 3, 33, 1, tzinfo=KST)
LOAD = datetime(2026, 10, 17, 3, 33, 2, tzinfo=KST)
FACTS = {
    "summary": "가짜 장학금 안내", "info": None, "fields": [], "tasks": [], "conds": [], "nationality": "any",
    "notice_type": "모집", "program_name": None, "not_for_students": False, "category": "장학",
}
EXTRACT = {
    "prompt": "facts-v1", "model": "llm-x qwen3-27b", "reply_model": "llm-x qwen3-27b-0901", "hash": "0" * 64,
    "extracted_at": "2026-10-17T03:00:00+09:00", "apply_start": None, "apply_end": "2026-10-28T18:00", "notes": [],
    "net": True,
}


@pytest.fixture
def data(tmp_path, monkeypatch, conn):  # conn: 적재가 여는 거래를 시험의 바깥 거래 안에 둔다
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path))
    (tmp_path / "state").mkdir()
    (tmp_path / "state/start-date.txt").write_text("2026-08-17\n", encoding="utf-8")
    return tmp_path


def step(name, keys=KEY, now=PROCESS):
    return run.main(["--step", name, "--boards", keys], now=lambda: now)


def edit(data, no, key=KEY, **fields):
    """가공 결과(processed/)의 칸을 바꿔 가공·추출이 쓴 모양을 흉내 낸다."""
    path = data / f"processed/{key}/{no}.json"
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | fields, ensure_ascii=False), encoding="utf-8")


def saved(data, no, key=KEY):
    return json.loads((data / f"processed/{key}/{no}.json").read_text(encoding="utf-8"))


def notice(conn, no, key=KEY):
    return conn.execute(select(notices).where(notices.c.board_key == key, notices.c.post_no == no)).mappings().one_or_none()


def rows(conn, table, nid):
    return [dict(r) for r in conn.execute(select(table).where(table.c.notice_id == nid)).mappings()]


def load_log(data):
    return json.loads((data / f"logs/{LOAD:%Y%m%d-%H%M%S}.json").read_text(encoding="utf-8"))


def test_load_fills_the_tables_and_loading_again_keeps_ids(data, conn):
    leak = POSTER + "&tel=010-0000-0000"  # 주소 검사에 걸리는 이미지는 가린 글에서 주소가 지워진다
    blank = KEP + "?fileNo=" + "f" * 32  # 글자를 읽었지만 글자가 없는 포스터
    images = "".join(f'<img src="{u}">' for u in (POSTER, leak, blank))
    raw(data, KEY, "1001", SY.format(1001), sy_page(title="가짜 장학금 모집", body=images), files=[
        {"url": POSTER, "kind": "image", "status": "받음", "file": "image-1", "size": 10, "type": "image/png",
         "text": "image-1.txt"},
        {"url": leak, "kind": "image", "status": "받지 않는 위치"},
        {"url": blank, "kind": "image", "status": "받음", "file": "image-2", "size": 20, "type": "image/png",
         "text": "image-2.txt"},
    ])
    (data / f"raw/{KEY}/1001/files").mkdir()
    (data / f"raw/{KEY}/1001/files/image-1.txt").write_text("포스터 글자", encoding="utf-8")
    (data / f"raw/{KEY}/1001/files/image-2.txt").write_text(" \n", encoding="utf-8")
    raw(data, KEY, "1002", SY.format(1002), sy_page(title="가짜 행사 안내", body="짧다"))
    assert step("process") == 0
    edit(data, "1001", facts=FACTS, extract=EXTRACT)
    edit(data, "1002", facts=FACTS | {"category": "교내활동"}, extract=EXTRACT)
    raw(data, KEY, "1003", SY.format(1003), sy_page(title="가짜 공지 1003"))  # 가공 뒤에 받은 글

    assert step("load", now=LOAD) == 0
    assert notice(conn, "1003") is None and load_log(data)["load"]["unprocessed"] == 1

    first, second = notice(conn, "1001"), notice(conn, "1002")
    assert first["rep_id"] == first["id"] and first["series_key"] is None
    assert {k: first[k] for k in ("title", "dept", "url", "raw_path", "is_pinned", "template_unknown", "test_data")} == {
        "title": "가짜 장학금 모집", "dept": "본교 교외채용", "url": SY.format(1001), "raw_path": f"raw/{KEY}/1001",
        "is_pinned": False, "template_unknown": False, "test_data": False,
    }  # 부서가 빈 글은 게시판 이름으로 채운다
    assert str(first["posted_at"]) == "2026-10-02" and first["fetched_at"] == datetime(2026, 10, 15, 22, tzinfo=KST)
    assert first["info_location"] == saved(data, "1001")["info_location"]
    assert second["category"] == "교내활동"  # 규칙이 못 정하면 AI 값
    # 주소 검사에 걸린 줄(ord 1)은 넣지 않는다. 빈 글자 파일은 글자가 없는 것이다(programs의 원문 확인 칩).
    assert [(f["ord"], f["status"], f["has_text"]) for f in rows(conn, notice_files, first["id"])] == [
        (0, "받음", True), (2, "받음", False),
    ]
    assert rows(conn, notice_files, first["id"])[0] == {
        "notice_id": first["id"], "ord": 0, "kind": "image", "name": None, "type": "image/png", "size": 10,
        "status": "받음", "has_text": True,
    }
    [got] = rows(conn, notice_facts, first["id"])
    assert {k: got[k] for k in ("apply_start", "apply_end", "facts", "model", "prompt_version")} == {
        "apply_start": None, "apply_end": "2026-10-28T18:00", "facts": FACTS, "model": "llm-x qwen3-27b-0901",
        "prompt_version": "facts-v1",
    }  # model은 응답이 알려 준 모델이다
    board = conn.execute(select(boards).where(boards.c.key == KEY)).mappings().one()
    assert board["name"] == "본교 교외채용" and board["engine"] == "syworks" and board["enabled"]
    run_row = conn.execute(select(crawl_runs).where(crawl_runs.c.started_at == PROCESS)).mappings().one()
    assert run_row["step"] == "process" and run_row["status"] == "ok"

    def counts():
        ids = select(notices.c.id).where(notices.c.board_key == KEY, notices.c.post_no.in_(["1001", "1002"]))
        return [conn.scalar(select(func.count()).select_from(t).where(t.c[c].in_(ids)))
                for t, c in ((notices, "id"), (notice_files, "notice_id"), (notice_facts, "notice_id"))]

    before = counts()
    assert step("load", now=LOAD) == 0
    assert counts() == before == [2, 2, 2]
    assert notice(conn, "1001")["id"] == first["id"]  # 다시 적재해도 id가 바뀌지 않는다


def test_attachments_go_in_with_masked_names_only(data, conn):
    down = CMS.format(1001).replace("mode=view", "mode=download") + "&attachNo=1"
    raw(data, CMS_KEY, "1001", CMS.format(1001), cms_page(writer="홍길동", file="신청서_홍길동.hwp"), files=[
        {"url": down, "kind": "file", "status": "받음", "file": "file-1", "size": 30, "type": "application/x-hwp"},
    ])
    assert step("process", CMS_KEY) == 0

    assert step("load", CMS_KEY, now=LOAD) == 0
    got = notice(conn, "1001", CMS_KEY)
    assert rows(conn, notice_files, got["id"]) == [{
        "notice_id": got["id"], "ord": 0, "kind": "file", "name": "신청서_[이름].hwp", "type": "application/x-hwp",
        "size": 30, "status": "받음", "has_text": False,
    }]  # 작성자 칸 이름으로 가린 이름이다

    edit(data, "1001", CMS_KEY, files=[{"name": "신청서_[이름].hwp", "url": None}])  # 가리기가 주소를 지운 첨부
    assert step("load", CMS_KEY, now=LOAD) == 0
    assert rows(conn, notice_files, got["id"]) == []


def test_posts_that_must_not_reach_the_db_are_left_out_or_hidden(data, conn):
    nos = ("1001", "1002", "1003", "1004", "1005", "1006", "1007")
    for no in nos:
        raw(data, KEY, no, SY.format(no), sy_page(title=f"가짜 공지 {no}"),
            **({"final_url": "https://www.kookmin.ac.kr/login.do"} if no == "1002" else {}))
    assert step("process") == 0
    for no in nos:
        edit(data, no, facts=FACTS, extract=EXTRACT)
    edit(data, "1005", unmasked=True)  # 처음부터 가리기가 놓친 글
    assert step("load", now=LOAD) == 0
    assert notice(conn, "1005") is None and notice(conn, "1001")["title"] == "가짜 공지 1001"

    edit(data, "1001", unmasked=True)  # AI 추출이 가리기가 놓친 모양을 찾았다
    edit(data, "1002", template_unknown=True)  # 로그인 화면으로 이동해 받은 원본
    edit(data, "1003", title=None)  # 템플릿 모름이고 목록에도 제목이 없다
    edit(data, "1004", title="가짜 공지 문의 02-000-0000")  # 보내지 않은 글의 칸에 가리기가 놓친 모양
    edit(data, "1006", facts=FACTS | {"summary": "김가명 조교 안내"})
    edit(data, "1007", url=None)
    with (data / "state/names.txt").open("a", encoding="utf-8") as f:  # 가공 뒤 다른 글에서 찾은 이름
        f.write("김가명\n")

    assert step("load", now=LOAD) == 1

    # 이미 넣은 공지는 줄과 id를 남기고 숨긴다. 글자 칸과 파일·추출 결과는 비운다.
    for no in ("1001", "1002", "1003", "1004", "1006", "1007"):
        hidden = notice(conn, no)
        assert [hidden[k] for k in ("category", "title", "board_label", "dept")] == ["화면에서 뺌", None, None, "본교 교외채용"]
        assert rows(conn, notice_facts, hidden["id"]) == rows(conn, notice_files, hidden["id"]) == []
    assert notice(conn, "1005") is None
    done = load_log(data)["load"]
    assert done["unmasked"] == 2 and done["screens"] == 1 and done["hidden"] == 6
    assert done["untitled"] == [f"{KEY} 1003", f"{KEY} 1007"] and done["leaked"] == [f"{KEY} 1004", f"{KEY} 1006"]

    edit(data, "1001", unmasked=False)  # 다음 가공에서 검사를 지났다
    assert step("load", now=LOAD) == 1
    assert [notice(conn, "1001")[k] for k in ("category", "title")] == ["장학", "가짜 공지 1001"]
    assert load_log(data)["load"]["hidden"] == 0  # 이미 숨긴 공지는 다시 세지 않는다


def test_names_found_later_hide_notices_outside_this_run(data, conn):
    for no in ("1001", "1002"):
        raw(data, KEY, no, SY.format(no), sy_page(title=f"가짜 공지 {no}"))
    assert step("process") == 0
    edit(data, "1001", facts=FACTS | {"summary": "김가명 조교 안내"}, extract=EXTRACT)
    assert step("load", now=LOAD) == 0
    # 다른 게시판 가공에서 찾은 이름. 세 글자 이름은 낱말 속에서도 맞아 게시판 이름('본교 교외채용')에 걸린다.
    with (data / "state/names.txt").open("a", encoding="utf-8") as f:
        f.write("김가명\n교외채\n")

    assert step("load", CMS_KEY, now=LOAD) == 1  # 이번 목록에 없는 글도 지금 이름 목록으로 다시 보고 알린다

    got = notice(conn, "1001")
    assert [got["category"], got["title"]] == ["화면에서 뺌", None] and rows(conn, notice_facts, got["id"]) == []
    # 부서가 빈 글에 채운 게시판 이름은 가린 칸이 아니라 보지 않는다
    assert notice(conn, "1002")["title"] == "가짜 공지 1002"
    done = load_log(data)["load"]
    assert done["hidden"] == 1 and done["leaked"] == [f"{KEY} 1001"]


def test_roster_posts_get_no_facts(data, conn):
    raw(data, KEY, "1001", SY.format(1001), sy_page(title="가짜 장학생 선발 명단"))
    assert step("process") == 0
    edit(data, "1001", facts=FACTS, extract=EXTRACT)  # 명단 낱말을 늘리기 전에 뽑아 이어 쓴 옛 추출 결과

    assert step("load", now=LOAD) == 0

    got = notice(conn, "1001")
    assert rows(conn, notice_facts, got["id"]) == [] and got["category"] is None


def test_unreadable_ai_names_of_test_data_stop_without_the_post_number(data, conn):
    for root in ("raw", "test-raw"):  # 고정이라 화면에 남긴 시험 데이터 글
        raw(data, KEY, "1002", SY.format(1002), sy_page(title="가짜 공지 1002"), root=root, pinned=True)
    assert step("process") == 0
    (data / f"state/ai-names/{KEY}").mkdir(parents=True)
    (data / f"state/ai-names/{KEY}/1002.txt").write_bytes("김가명\n".encode("cp949"))  # 메모장 ANSI로 저장

    assert step("load", now=LOAD) == 1

    reason = load_log(data)["reason"]
    assert "적재를 멈췄다" in reason and "1002" not in reason and notice(conn, "1002") is None


def test_one_broken_post_does_not_stop_the_others(data, conn):
    for no in ("1001", "1002", "1003"):
        raw(data, KEY, no, SY.format(no), sy_page(title=f"가짜 공지 {no}"))
    assert step("process") == 0
    (data / f"processed/{KEY}/1002.json").write_text("{", encoding="utf-8")  # 쓰다 끊긴 파일
    edit(data, "1003", facts=FACTS | {"summary": "가짜\x00안내"}, extract=EXTRACT)  # DB가 받지 않는 글자

    assert step("load", now=LOAD) == 1

    assert notice(conn, "1001") is not None and notice(conn, "1002") is None and notice(conn, "1003") is None
    failed = load_log(data)["load"]["failed"]
    assert failed[0] == f"{KEY} 1002(JSONDecodeError)" and failed[1].startswith(f"{KEY} 1003(") and len(failed) == 2


def test_unknown_template_waits_for_the_name_net(data, conn):
    raw(data, KEY, "1001", SY.format(1001), sy_page(title="가짜 장학금 모집"))
    assert step("process") == 0
    location = saved(data, "1001")["info_location"]
    no_net = {k: v for k, v in EXTRACT.items() if k != "net"}
    edit(data, "1001", template_unknown=True, facts=FACTS, extract=no_net)

    assert step("load", now=LOAD) == 0
    got = notice(conn, "1001")
    # 정보 위치는 그대로 둔다('원문 확인 필요'로 덮으면 programs가 원문 확인 칩을 끈다). AI 값은 그물 뒤에 넣는다.
    assert [got["info_location"], got["category"]] == [location, None] and rows(conn, notice_facts, got["id"]) == []

    edit(data, "1001", extract=EXTRACT)  # 그물이 그 글에서 돌았다
    assert step("load", now=LOAD) == 0
    assert notice(conn, "1001")["category"] == "장학" and len(rows(conn, notice_facts, got["id"])) == 1


def test_cms_mirror_points_to_the_main_post(data, conn):
    raw(data, KEY, "1001", SY.format(1001), sy_page(title="가짜 장학금 모집"))
    raw(data, CMS_KEY, "5", None, mirror_of="1001", label="가짜 분류 02-000-0000")  # 미러 라벨은 가리지 않은 원본이다
    raw(data, CMS_KEY, "6", None, mirror_of="1999")  # 본교 글을 아직 받지 않았다
    for root in ("raw", "test-raw"):  # 고정이라 화면에 남긴 시험 데이터 미러 글
        raw(data, CMS_KEY, "7", None, root=root, mirror_of="1998", pinned=True)
    # 시험 기간 글이지만 test-raw/에는 없다(시험 데이터가 없는 PC). 고정이라 가공을 지난다.
    raw(data, CMS_KEY, "8", None, mirror_of="1997", pinned=True, list_date="2025-09-15")
    keys = f"{KEY},{CMS_KEY}"
    assert step("process", keys) == 0

    assert step("load", keys, now=LOAD) == 0  # 본교 글을 못 찾은 미러는 메모만 남긴다

    main, mirror = notice(conn, "1001"), notice(conn, "5", CMS_KEY)
    assert mirror["rep_id"] == main["id"] != mirror["id"]
    assert [mirror[k] for k in ("title", "url", "info_location", "category", "board_label", "dept")] == [None] * 5 + [
        "SW중심대학사업단"
    ]
    assert notice(conn, "6", CMS_KEY) is None
    notes = load_log(data)["load"]["notes"]
    # 본교 글번호는 시험 기간 글일 수 있어 내지 않는다(DEC-021). 시험 데이터 미러는 자기 글번호도 내지 않는다.
    assert any(note.startswith(f"{CMS_KEY} 6:") for note in notes) and not any("1999" in n or "1998" in n for n in notes)
    assert notes.count(f"{CMS_KEY}: 시험 데이터 미러 글 하나는 본교 글이 아직 없어 넣지 않았다") == 2  # 7번과 8번
    assert not any(note.startswith(f"{CMS_KEY} 8:") for note in notes)

    assert step("load", keys, now=LOAD) == 0  # 이미 넣은 미러 줄은 덮어쓴다
    assert [notice(conn, "5", CMS_KEY)[k] for k in ("id", "rep_id")] == [mirror["id"], main["id"]]


def test_unpinned_old_posts_keep_their_rows_with_pinned_off(data, conn):
    # 고정 덕에 넣은 시작일 전 글(3001)과 시험 기간 글(3002). 3003은 가공한 적 없는 시작일 전 일반글이다.
    raw(data, KEY, "3001", SY.format(3001), sy_page(title="가짜 공지 3001", posted="2026.08.01"), pinned=True)
    for root in ("raw", "test-raw"):
        raw(data, KEY, "3002", SY.format(3002), sy_page(title="가짜 공지 3002", posted="2025.09.15"), root=root, pinned=True)
    raw(data, KEY, "3003", SY.format(3003), sy_page(title="가짜 공지 3003", posted="2026.08.01"))
    assert step("process") == 0
    edit(data, "3001", facts=FACTS, extract=EXTRACT)
    assert step("load", now=LOAD) == 0
    first = notice(conn, "3001")
    assert first["is_pinned"] and notice(conn, "3002")["is_pinned"]

    def pin(no, pinned):
        path = data / f"raw/{KEY}/{no}/meta.json"
        path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | {"pinned": pinned}), encoding="utf-8")

    for no in ("3001", "3002"):
        pin(no, False)
    (data / f"state/ai-names/{KEY}").mkdir(parents=True)  # 빠진 글의 AI 이름은 쓰지 않으므로 읽지 않는다
    (data / f"state/ai-names/{KEY}/3002.txt").write_bytes("김가명\n".encode("cp949"))
    assert step("process") == 0
    # 옛 가린 글은 없애고 표시만 남긴다. 가공한 적 없는 글은 쓰지 않는다.
    assert saved(data, "3001") == {"key": KEY, "folder": "3001", "no": "3001", "excluded": "시작일 전"}
    assert saved(data, "3002")["excluded"] == "시험 기간"
    assert not (data / f"processed/{KEY}/3003.json").exists()

    assert step("load", now=LOAD) == 0
    # 줄과 id는 이용자 기록이 가리켜 남기고 고정만 끈다(8-3절). 넣은 적 없는 글은 넣지 않는다.
    got = notice(conn, "3001")
    assert [got["id"], got["is_pinned"], got["title"]] == [first["id"], False, "가짜 공지 3001"]
    assert len(rows(conn, notice_facts, got["id"])) == 1
    assert notice(conn, "3002")["is_pinned"] is False and notice(conn, "3003") is None

    pin("3001", True)  # 가공 뒤에 다시 고정됐다. 표시를 가린 글로 읽지 않고 다음 가공을 기다린다.
    assert step("load", now=LOAD) == 0
    assert load_log(data)["load"]["unprocessed"] == 1 and notice(conn, "3001")["is_pinned"] is False


def test_run_logs_go_in_as_kinds_and_removed_boards_are_turned_off(data, conn):
    conn.execute(boards.insert().values(
        key="p9-gone", name="없어진 게시판", site="gone.kookmin.ac.kr", engine="syworks", template="syworks",
        list_url="https://gone.kookmin.ac.kr/", enabled=True, files=False,
    ))
    (data / "state/names.txt").write_text("", encoding="utf-8")  # 가공이 쓴다. 없으면 적재가 멈춘다
    (data / "logs").mkdir()
    collect_at, process_at = datetime(2026, 10, 17, 3, 0, 1, tzinfo=KST), datetime(2026, 10, 17, 3, 10, 1, tzinfo=KST)
    (data / "logs/20261017-030001.json").write_text(json.dumps({
        "started_at": collect_at.isoformat(), "finished_at": "2026-10-17T03:09:00+09:00", "step": "collect",
        "status": "stopped", "reason": r"429: https://www.kookmin.ac.kr/x (상태 파일 C:\d\state\stop-429-2026-10-17.txt)",
        "boards": [
            {"key": KEY, "new": 3, "error": "상세 2건을 받지 못했다(notes). 이 게시판을 다시 돌린다",
             "notes": ["이어 보기를 12번 해도 끝나지 않아 지웠다"]},  # 뒤 오류가 error를 덮어도 notes에 남는다
            {"key": CMS_KEY, "new": 0, "notes": [], "error": "1쪽 목록을 받지 못해 다음 실행에서 이어 본다: mailto:kim@example.com"},
        ],
        "requests": 41, "skipped_hosts": {}, "refused": [], "stop_403": [],
    }), encoding="utf-8")
    (data / "logs/20261017-031001.json").write_text(json.dumps({
        "started_at": process_at.isoformat(), "finished_at": "2026-10-17T03:20:00+09:00", "step": "process",
        "status": "stopped", "reason": "AI 추출을 멈췄다: 실행 시간 상한에 닿음",  # 뒤의 낱말이 아니라 AI 멈춤이다
        "boards": [{"key": KEY, "read": 2, "template_unknown": ["1003"], "unreadable": [], "test_data_failed": 0}],
        "facts": {"failed": [], "unmasked": [f"{CMS_KEY} 7"]},
        "ocr": {"read": 0, "failed": 1, "error": None, "notes": [f"{KEY} 1001번 글 image-1: 시간 초과"]},
    }), encoding="utf-8")
    (data / "logs/20261017-032001.json").write_text("{", encoding="utf-8")  # 쓰다 끊긴 기록
    for at, fields in (  # 손으로 고친 기록. DB가 받지 않는 값은 넣기 전에 거른다.
        ("032501", {"step": None, "facts": {"unmasked": [""]}}),
        ("032601", {"finished_at": ""}),
        ("032701", {"requests": 2**31}),
    ):
        (data / f"logs/20261017-{at}.json").write_text(json.dumps({
            "started_at": f"2026-10-17T{at[:2]}:{at[2:4]}:{at[4:]}+09:00", "step": "collect", "status": "ok", **fields,
        }), encoding="utf-8")

    assert step("load", now=LOAD) == 0

    got = {r["started_at"]: r for r in conn.execute(
        select(crawl_runs).where(crawl_runs.c.started_at.in_([collect_at, process_at]))
    ).mappings()}
    assert [got[collect_at][k] for k in ("step", "status", "new_posts", "requests", "errors")] == [
        "collect", "stopped", {KEY: 3, CMS_KEY: 0}, 41,
        {"boards": {KEY: ["detail", "resume_expired"], CMS_KEY: ["list"]}, "stop": "stop_429"},
    ]  # 오류 글(mailto: 메일일 수 있음)은 넣지 않고 종류만 넣는다
    assert [got[process_at][k] for k in ("new_posts", "requests", "errors")] == [
        {}, 0, {"boards": {KEY: ["template_unknown", "other"], CMS_KEY: ["unmasked"]}, "stop": "llm"},
    ]  # 포스터 글자 읽기 실패는 other다
    assert conn.scalar(select(boards.c.enabled).where(boards.c.key == "p9-gone")) is False
    notes = load_log(data)["load"]["notes"]
    assert [n.split("을")[0] for n in notes] == [f"logs/20261017-{at}.json" for at in ("032001", "032501", "032601", "032701")]


def test_a_run_log_the_db_rejects_does_not_stop_the_notices(data, conn):
    raw(data, KEY, "1001", SY.format(1001), sy_page(title="가짜 공지 1001"))
    assert step("process") == 0
    (data / "logs/20261017-032501.json").write_text(  # 손으로 고친 기록. 파이썬은 NaN을 읽지만 jsonb는 받지 않는다.
        '{"started_at": "2026-10-17T03:25:01+09:00", "step": "collect", "status": "ok", "boards": [{"key": "a", "new": NaN}]}',
        encoding="utf-8",
    )

    assert step("load", now=LOAD) == 0

    assert notice(conn, "1001") is not None
    assert any(n.startswith("logs/의 실행 기록을 crawl_runs에 넣지 못했다") for n in load_log(data)["load"]["notes"])


def test_test_data_is_not_loaded(data):
    with pytest.raises(SystemExit):
        run.main(["--step", "load", "--test-data", "--boards", KEY])
