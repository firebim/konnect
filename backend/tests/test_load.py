# 적재(collect 명세 8절, 작업 P9 ①) 시험. 임시 원본 폴더를 가공(run --step process)한 뒤 run --step load로 개발 DB에 넣는다.
# 시험마다 되돌린다(conftest의 conn). 개발 DB에 적재한 실제 공지가 있어도 깨지지 않게 이 시험이 넣은 글만 읽는다.
import json
from datetime import datetime

import pytest
from sqlalchemy import func, select

from konnect.core.tables.notices import boards, crawl_runs, notice_facts, notice_files, notices
from konnect.crawler import run
from konnect.crawler.fetch import KST
from test_files import POSTER
from test_process import SY, raw, sy_page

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
    raw(data, KEY, "1001", SY.format(1001), sy_page(title="가짜 장학금 모집", body=f'<img src="{POSTER}"><img src="{leak}">'),
        files=[
            {"url": POSTER, "kind": "image", "status": "받음", "file": "image-1", "size": 10, "type": "image/png",
             "text": "image-1.txt"},
            {"url": leak, "kind": "image", "status": "받지 않는 위치"},
        ])
    (data / f"raw/{KEY}/1001/files").mkdir()
    (data / f"raw/{KEY}/1001/files/image-1.txt").write_text("포스터 글자", encoding="utf-8")
    raw(data, KEY, "1002", SY.format(1002), sy_page(title="가짜 행사 안내", body="짧다"))
    assert step("process") == 0
    edit(data, "1001", facts=FACTS, extract=EXTRACT)
    edit(data, "1002", facts=FACTS | {"category": "교내활동"}, extract=EXTRACT)

    assert step("load", now=LOAD) == 0

    first, second = notice(conn, "1001"), notice(conn, "1002")
    assert first["rep_id"] == first["id"] and first["series_key"] is None
    assert {k: first[k] for k in ("title", "dept", "url", "raw_path", "is_pinned", "template_unknown", "test_data")} == {
        "title": "가짜 장학금 모집", "dept": "본교 교외채용", "url": SY.format(1001), "raw_path": f"raw/{KEY}/1001",
        "is_pinned": False, "template_unknown": False, "test_data": False,
    }  # 부서가 빈 글은 게시판 이름으로 채운다
    assert str(first["posted_at"]) == "2026-10-02" and first["fetched_at"] == datetime(2026, 10, 15, 22, tzinfo=KST)
    assert first["info_location"] == saved(data, "1001")["info_location"]
    assert second["category"] == "교내활동"  # 규칙이 못 정하면 AI 값
    assert rows(conn, notice_files, first["id"]) == [{
        "notice_id": first["id"], "ord": 0, "kind": "image", "name": None, "type": "image/png", "size": 10,
        "status": "받음", "has_text": True,
    }]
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
    assert counts() == before == [2, 1, 2]
    assert notice(conn, "1001")["id"] == first["id"]  # 다시 적재해도 id가 바뀌지 않는다


def test_posts_that_must_not_reach_the_db_are_left_out(data, conn):
    for no in ("1001", "1002", "1003", "1004"):
        raw(data, KEY, no, SY.format(no), sy_page(title=f"가짜 공지 {no}"),
            **({"final_url": "https://www.kookmin.ac.kr/login.do"} if no == "1002" else {}))
    assert step("process") == 0
    edit(data, "1001", unmasked=True)  # AI 추출이 가리기가 놓친 모양을 찾았다
    edit(data, "1002", template_unknown=True)  # 로그인 화면으로 이동해 받은 원본
    edit(data, "1003", title=None)  # 템플릿 모름이고 목록에도 제목이 없다
    edit(data, "1004", title="가짜 공지 문의 02-000-0000")  # 보내지 않은 글의 칸에 가리기가 놓친 모양

    assert step("load", now=LOAD) == 1

    assert [notice(conn, no) for no in ("1001", "1002", "1003", "1004")] == [None] * 4
    done = load_log(data)["load"]
    assert done["unmasked"] == 1 and done["screens"] == 1
    assert done["untitled"] == [f"{KEY} 1003"] and done["leaked"] == [f"{KEY} 1004"]


def test_unknown_template_waits_for_the_name_net(data, conn):
    raw(data, KEY, "1001", SY.format(1001), sy_page(title="가짜 장학금 모집"))
    assert step("process") == 0
    location = saved(data, "1001")["info_location"]
    no_net = {k: v for k, v in EXTRACT.items() if k != "net"}
    edit(data, "1001", template_unknown=True, facts=FACTS, extract=no_net)

    assert step("load", now=LOAD) == 0
    nid = notice(conn, "1001")["id"]
    assert notice(conn, "1001")["info_location"] == "원문 확인 필요" and rows(conn, notice_facts, nid) == []

    edit(data, "1001", extract=EXTRACT)  # 그물이 그 글에서 돌았다
    assert step("load", now=LOAD) == 0
    assert notice(conn, "1001")["info_location"] == location and len(rows(conn, notice_facts, nid)) == 1


def test_cms_mirror_points_to_the_main_post(data, conn):
    raw(data, KEY, "1001", SY.format(1001), sy_page(title="가짜 장학금 모집"))
    raw(data, CMS_KEY, "5", None, mirror_of="1001")
    raw(data, CMS_KEY, "6", None, mirror_of="1999")  # 본교 글을 아직 받지 않았다
    keys = f"{KEY},{CMS_KEY}"
    assert step("process", keys) == 0

    assert step("load", keys, now=LOAD) == 0  # 본교 글을 못 찾은 미러는 메모만 남긴다

    main, mirror = notice(conn, "1001"), notice(conn, "5", CMS_KEY)
    assert mirror["rep_id"] == main["id"] != mirror["id"]
    assert [mirror[k] for k in ("title", "url", "info_location", "category", "dept")] == [None] * 4 + ["SW중심대학사업단"]
    assert notice(conn, "6", CMS_KEY) is None
    assert any("1999" in note for note in load_log(data)["load"]["notes"])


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
            {"key": KEY, "new": 3, "notes": [], "error": None},
            {"key": CMS_KEY, "new": 0, "notes": [], "error": "1쪽 목록을 받지 못해 다음 실행에서 이어 본다: mailto:kim@example.com"},
        ],
        "requests": 41, "skipped_hosts": {}, "refused": [], "stop_403": [],
    }), encoding="utf-8")
    (data / "logs/20261017-031001.json").write_text(json.dumps({
        "started_at": process_at.isoformat(), "finished_at": "2026-10-17T03:20:00+09:00", "step": "process",
        "status": "failed", "reason": None,
        "boards": [{"key": KEY, "read": 2, "template_unknown": ["1003"], "unreadable": [], "test_data_failed": 0}],
        "facts": {"failed": [], "unmasked": [f"{CMS_KEY} 7"]},
    }), encoding="utf-8")
    (data / "logs/20261017-032001.json").write_text("{", encoding="utf-8")  # 쓰다 끊긴 기록

    assert step("load", now=LOAD) == 0

    got = {r["started_at"]: r for r in conn.execute(
        select(crawl_runs).where(crawl_runs.c.started_at.in_([collect_at, process_at]))
    ).mappings()}
    assert [got[collect_at][k] for k in ("step", "status", "new_posts", "requests", "errors")] == [
        "collect", "stopped", {KEY: 3, CMS_KEY: 0}, 41, {"boards": {CMS_KEY: ["list"]}, "stop": "stop_429"},
    ]  # 오류 글(mailto: 메일일 수 있음)은 넣지 않고 종류만 넣는다
    assert [got[process_at][k] for k in ("new_posts", "requests", "errors")] == [
        {}, 0, {"boards": {KEY: ["template_unknown"], CMS_KEY: ["unmasked"]}, "stop": None},
    ]
    assert conn.scalar(select(boards.c.enabled).where(boards.c.key == "p9-gone")) is False
    assert any("20261017-032001.json" in note for note in load_log(data)["load"]["notes"])


def test_test_data_is_not_loaded(data):
    with pytest.raises(SystemExit):
        run.main(["--step", "load", "--test-data", "--boards", KEY])
