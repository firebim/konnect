import json
from collections import Counter
from pathlib import Path

from konnect.extract.notice_info import add, count_post, tally

FIXTURES = Path(__file__).parent / "fixtures"


def read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_count_post_by_engine():
    # 기대값은 fixtures를 열어 확인한 값이다.
    gds = count_post(read("board-v2/detail-G-gds-4317.html"), "boardv2", "https://gds.kookmin.ac.kr/notice/4317")
    assert (gds["body"].strip(), gds["images"], gds["files"]) == ("", 2, ["이미지", "이미지"])
    biz = count_post(read("board-v2/detail-A-biz-5725.html"), "boardv2", "https://biz.kookmin.ac.kr/community/notice/5725")
    assert biz["files"] == ["pdf"]
    cms = count_post(
        read("cms/detail-software-5940038.html"),
        "kmucms",
        "https://software.kookmin.ac.kr/software/bulletin/notice.do?mode=view&articleNo=5940038",
    )
    assert (cms["files"], cms["posted"]) == (["기타", "기타"], "2026-09-07")  # xls, pptx
    www = count_post(read("syworks/detail-11-12453.html"), "syworks", "https://www.kookmin.ac.kr/user/kmuNews/notice/11/12453/view.do")
    assert www["files"] is None  # 본교 첨부는 모른다


def test_add_rules():
    c = Counter()
    post = {"title": "", "body": "짧음"}
    add(c, {**post, "images": 1, "files": []})  # 사진만
    add(c, {**post, "images": 0, "files": ["hwp"]})  # 첨부만
    add(c, {**post, "images": 1, "files": None})  # 첨부를 몰라 사진만인지 모른다
    add(c, {"title": "모집 (~10/20까지)", "body": "가" * 60, "images": 1, "files": []})  # 본문 있음
    assert (c["글"], c["본문60자미만"], c["이미지첨부의존"], c["사진만"], c["첨부만"]) == (4, 3, 3, 1, 1)
    assert (c["첨부미확인"], c["hwp"], c["마감낱말"]) == (1, 1, 1)


def test_tally_splits_pinned_and_drops_posts(tmp_path):
    html = '<div id="view-detail-data">본문</div>'
    for no, meta in {
        "1": {"pinned": False, "rss_posted": "2026-09-01T10:00:00+09:00"},
        "2": {"pinned": True, "list_date": "2025-09-15"},  # 추출 시험 기간 글
        "3": {"pinned": True, "list_date": "2025-03-02"},
        "4": {"pinned": True, "list_date": None},  # 게시일 모름
        "5": {"pinned": False, "mirror_of": "12453"},  # cms 미러 글처럼 상세 원본이 없다
    }.items():
        folder = tmp_path / "biz-notice" / no
        folder.mkdir(parents=True)
        if "mirror_of" not in meta:
            (folder / "detail.html").write_text(html, encoding="utf-8")
        (folder / "meta.json").write_text(json.dumps({"url": f"https://biz.kookmin.ac.kr/n/{no}", **meta}), encoding="utf-8")
    table, dropped = tally(tmp_path, {"biz-notice": "boardv2"})
    assert {k: c["글"] for k, c in table.items()} == {("biz-notice", "일반"): 1, ("biz-notice", "고정"): 1}
    assert dropped == {"시험 기간 글": 1, "날짜 모름": 1, "상세 없음": 1}


def test_tally_counts_unknown_template_as_read_failure(tmp_path):
    # 처음 보는 템플릿(collect.md 9번)은 상세 읽기가 오류 대신 template_unknown을 돌려준다. 전처럼 '읽기 실패'로 센다.
    folder = tmp_path / "www-notice-7" / "1"
    folder.mkdir(parents=True)
    (folder / "detail.html").write_text("<html><body><p>본문</p></body></html>", encoding="utf-8")
    meta = {"url": "https://www.kookmin.ac.kr/user/kmuNews/notice/7/1/view.do", "pinned": False, "list_date": "2026-10-01"}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    table, dropped = tally(tmp_path, {"www-notice-7": "syworks"})
    assert table == {} and dropped == {"읽기 실패": 1}
