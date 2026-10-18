# 받을 포스터·첨부 주소 검사(collect 명세 4-3절) 시험. 주소는 모두 시험용으로 만든 것이다.
import json
import math
from pathlib import Path

import httpx
import pytest

from konnect.crawler import files
from konnect.crawler.fetch import Fetcher
from konnect.crawler.files import download_images, file_ok, image_ok

FIXTURES = Path(__file__).parent / "fixtures"
WWW = {"engine": "syworks", "site": "www.kookmin.ac.kr", "list_url": "https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do", "enabled": True}
KEP = "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do"
FILE_NO = "0123456789abcdef" * 2  # 첫 수집 본교 포스터 216건의 fileNo는 모두 소문자 16진수 32자였다
POSTER = KEP + "?fileNo=" + FILE_NO


def test_www_image_kep_poster():
    assert image_ok(WWW, POSTER)
    assert image_ok(WWW, "https://KEP.kookmin.ac.kr:443/com/cmsv/FileCtr/findUploadImg.do?fileNo=" + FILE_NO + "#x")  # httpx가 같게 푼다


@pytest.mark.parametrize(
    "url",
    [
        "http://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=1",  # http
        "https://evil.example.com/com/cmsv/FileCtr/findUploadImg.do?fileNo=1",  # 학교 밖
        "https://kep.kookmin.ac.kr.evil.example.com/com/cmsv/FileCtr/findUploadImg.do",
        "https://kep.kookmin.ac.kr\\@evil.example.com/com/cmsv/FileCtr/findUploadImg.do",  # httpx는 호스트를 evil로 본다
        "https://10.0.0.1/com/cmsv/FileCtr/findUploadImg.do",  # 사설망·IP 주소
        "https://192.168.0.1/com/cmsv/FileCtr/findUploadImg.do",
        "https://127.0.0.1/com/cmsv/FileCtr/findUploadImg.do",
        "https://[::1]/com/cmsv/FileCtr/findUploadImg.do",
        "https://localhost/com/cmsv/FileCtr/findUploadImg.do",
        "https://kitri.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do",  # 학교 도메인이어도 kep가 아니면
        "https://www.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do",
        "https://cms.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png",  # 다른 출처의 받는 모양
        "https://rise.kookmin.ac.kr/r/AbCdEf123456",
        "https://kep.kookmin.ac.kr:8443/com/cmsv/FileCtr/findUploadImg.do",  # 기본 포트가 아님
        "https://user:pw@kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do",  # 계정 정보
        "https://kep.kookmin.ac.kr./com/cmsv/FileCtr/findUploadImg.do",  # 끝에 점
        "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/other.do",  # 다른 경로
        "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do/x",
        "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do;x",
        "https://kep.kookmin.ac.kr//com/cmsv/FileCtr/findUploadImg.do",
        "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do/../../../../security/warning.do",  # httpx가 정리한다
        "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/%2e%2e/findUploadImg.do",  # 서버가 풀 수 있다
        "https://kep.kookmin.ac.kr/com/cmsv/FileCtr\\findUploadImg.do",  # 역슬래시
        "https://kep.kookmin.ac.kr/security/warning.do",  # 차단 안내
        # 경로가 맞아도 차단 안내 글자가 있으면 Fetcher가 전체 수집을 멈춘다(6번 보안 재리뷰).
        POSTER + "&next=/security/warning.do",
        # 공격 문자열 모양의 요청이 팀 User-Agent로 나가면 학교 보안 장치가 차단 안내로 답할 수 있다(15번 보안 리뷰).
        KEP,  # 쿼리 없음
        KEP + "?fileNo=",
        KEP + "?fileNo=1' OR '1'='1",
        KEP + "?fileNo=<script>alert(1)</script>",
        KEP + "?fileNo=../../etc/passwd",
        POSTER + "&next=%2Fsecurity%2Fwarning.do",  # 인코딩된 차단 안내는 Fetcher도 못 잡는다
        POSTER + "&fileNo=" + FILE_NO,
        KEP + "?fileNo=" + FILE_NO[:31],  # 길이가 다름
        POSTER + "0",
        KEP + "?fileNo=" + FILE_NO.upper(),
        "https://www.kookmin.ac.kr/security/warning.do",
        "data:image/png;base64,AAAA",
        "javascript:alert(1)",
        "https://[::1",  # 풀 수 없는 주소
        "",
    ],
)
def test_www_image_rejected(url):
    assert not image_ok(WWW, url)


LAW = {"engine": "kmucms", "site": "law.kookmin.ac.kr", "list_url": "https://law.kookmin.ac.kr/law/etc-board/notice01.do", "enabled": True}
EDITOR = "https://law.kookmin.ac.kr/_attach/kookmin/editor-image/"


def test_cms_image_same_host_editor_image():
    assert image_ok(LAW, EDITOR + "2026/09/a1B2c3.png")
    assert image_ok(LAW, EDITOR + "2026/09/x/../a1B2c3.png")  # httpx가 정리한 모양이 editor-image 안이다
    # 표준 이미지 형식은 첫 수집에 없었어도 받고 대소문자를 가리지 않는다.
    for name in ("a.jpg", "a.jpeg", "a.GIF", "a.webp", "a.PNG", "a.Jpeg"):
        assert image_ok(LAW, EDITOR + "2026/09/" + name), name


@pytest.mark.parametrize(
    "url",
    [
        "http://law.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png",  # http
        "https://cms.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png",  # 다른 cms 사이트
        "https://humanities.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png",
        "https://evil.example.com/_attach/kookmin/editor-image/2026/09/a.png",  # 학교 밖
        "https://10.0.0.1/_attach/kookmin/editor-image/2026/09/a.png",  # IP 주소
        "https://law.kookmin.ac.kr:8080/_attach/kookmin/editor-image/2026/09/a.png",
        POSTER,  # 본교 포스터 모양이어도 cms 글에서는 받지 않는다
        "https://law.kookmin.ac.kr/_attach/kookmin/other/a.png",  # 다른 경로
        "https://law.kookmin.ac.kr/_attach/kookmin/editor-image",
        "https://law.kookmin.ac.kr/_attach/kookmin/editor-image/",
        "https://law.kookmin.ac.kr/_attach/kookmin/editor-imageX/a.png",
        "https://law.kookmin.ac.kr/law/etc-board/notice01.do?mode=download&articleNo=1&attachNo=2",  # 첨부 모양
        EDITOR + "../../../a.png",  # httpx가 정리하면 editor-image 밖
        EDITOR + "2026/09/security/warning.do",  # 차단 안내 글자
        EDITOR + "../../../security/warning.do",
        EDITOR + "%2e%2e/%2e%2e/%2e%2e/a.png",  # 서버가 풀 수 있는 우회
        EDITOR + "%2E%2E/a.png",
        EDITOR + ".%2e/a.png",
        EDITOR + "..%2fa.png",
        EDITOR + "a%5c..%5c..%5ca.png",
        EDITOR + "a\\..\\..\\a.png",  # 역슬래시(IIS는 /로 본다)
        EDITOR + "..;/..;/a.png",  # Tomcat은 ..;를 ..로 본다
        EDITOR + "2026//a.png",  # 빈 칸
        EDITOR + "2026/09/%ED%95%9C.png",  # %가 든 칸은 받지 않는다(첫 수집 cms 이미지에는 없었다)
        EDITOR + "1'or'1'='1",  # 경로 칸은 A-Za-z0-9._~-만
        EDITOR + "2026/09/a.png::$DATA",
        EDITOR + "2026/09/a<b>.png",
        EDITOR + "2026/09",  # 폴더 모양. 마지막 칸이 이미지 확장자로 끝나야 한다
        EDITOR + "2026/09/a.do",
        EDITOR + "2026/09/a.svg",  # 스크립트를 담을 수 있다
        EDITOR + "2026/09/a.SVG",
        EDITOR + "2026/09/a.bmp",
        EDITOR + "2026/09/a.png.php",  # 이중 확장자
        EDITOR + "2026/09/a.jpeg.PHP",
        EDITOR + "2026/09/a.png?x=1",  # 쿼리
        EDITOR + "2026/09/a.png?next=%2Fsecurity%2Fwarning.do",
    ],
)
def test_cms_image_rejected(url):
    assert not image_ok(LAW, url)


RISE = {"engine": "lincrise", "site": "rise.kookmin.ac.kr", "list_url": "https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO", "enabled": True}
LINC = {"engine": "lincrise", "site": "linc.kookmin.ac.kr", "list_url": "https://linc.kookmin.ac.kr/main/menu?gc=605XOAS", "enabled": True}
R = "https://rise.kookmin.ac.kr/r/"


def test_rise_image_one_segment_after_r():
    # 쿼리 없이 /r/ 뒤 한 칸, 칸은 영문·숫자·. _ ~ -만(10/18 사용자가 좁힘).
    assert image_ok(RISE, R + "AbCdEf123456")
    assert image_ok(RISE, R + "a-b_c.d~e")


@pytest.mark.parametrize(
    "url",
    [
        "http://rise.kookmin.ac.kr/r/AbCdEf123456",  # http
        "https://linc.kookmin.ac.kr/r/AbCdEf123456",  # 다른 호스트
        "https://rise.kookmin.ac.kr.evil.example.com/r/AbCdEf123456",
        "https://172.16.0.1/r/AbCdEf123456",  # 사설망
        "https://rise.kookmin.ac.kr:8443/r/AbCdEf123456",
        "https://user@rise.kookmin.ac.kr/r/AbCdEf123456",
        "https://rise.kookmin.ac.kr/R/AbCdEf123456",  # 다른 경로
        "https://rise.kookmin.ac.kr/x/r/AbCdEf123456",
        "https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO",
        R,  # 빈 칸
        "https://rise.kookmin.ac.kr/r",
        R + "a/b",  # 칸이 둘
        R + "AbCdEf123456/",
        R + "..",  # 13번 보안 리뷰: 앞부분만 보면 통과한다
        R + ".",
        R + "../security/warning.do",
        R + "..%2fsecurity%2fwarning.do",
        R + "%2e%2e",  # % 든 칸
        R + "a%2fb",
        R + "%ED%95%9C",
        R + "한",  # httpx가 %로 바꿔 보낸다
        R + "a\\b",  # 역슬래시
        R + "..\\security\\warning.do",
        R + "..;",  # ;
        R + "AbCdEf123456?next=/security/warning.do",  # 차단 안내 글자
        R + "AbCdEf123456?next=%2Fsecurity%2Fwarning.do",  # 쿼리는 비어 있어야 한다(10/18)
        R + "AbCdEf123456?w=300",
        R + "x?y=1",
        R + "1'or'1'='1",  # 칸은 영문·숫자·. _ ~ -만(10/18)
        R + "a:b",
        R + "a<b>",
        R + "a$b",
        R + "a!b",
    ],
)
def test_rise_image_rejected(url):
    assert not image_ok(RISE, url)


def test_other_boards_get_no_images():
    # linc는 4-3절 표에 없고, board-v2(wfile)는 허가 전까지 받지 않는다(ETL-059).
    assert not image_ok(LINC, R + "AbCdEf123456")
    assert not image_ok(LINC, "https://linc.kookmin.ac.kr/r/AbCdEf123456")
    v2 = {"engine": "boardv2", "site": "biz.kookmin.ac.kr", "list_url": "https://biz.kookmin.ac.kr/community/notice/", "enabled": True}
    assert not image_ok(v2, "https://wfile.kookmin.ac.kr/files-v2/a/b.png")
    assert not image_ok(v2, POSTER)
    assert not image_ok(v2, "https://biz.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png")


DOWN = "https://law.kookmin.ac.kr/law/etc-board/notice01.do?mode=download&articleNo={}&attachNo={}"


def test_cms_file_same_board_download():
    assert file_ok(LAW, DOWN.format("1234567", "89"))


@pytest.mark.parametrize(
    "url",
    [
        DOWN.replace("https", "http").format(1, 2),  # http
        DOWN.replace("law.kookmin", "humanities.kookmin").format(1, 2),  # 다른 사이트
        DOWN.replace("law.kookmin.ac.kr", "10.0.0.1").format(1, 2),
        DOWN.replace("notice01", "notice02").format(1, 2),  # 같은 사이트의 다른 게시판
        DOWN.replace("etc-board/", "etc-board/%2e%2e/etc-board/").format(1, 2),
        DOWN.replace("mode=download", "mode=view").format(1, 2),
        "https://law.kookmin.ac.kr/law/etc-board/notice01.do?mode=download&articleNo=1",
        "https://law.kookmin.ac.kr/law/etc-board/notice01.do?mode=download&attachNo=2",
        "https://law.kookmin.ac.kr/law/etc-board/notice01.do?articleNo=1&attachNo=2&mode=download",
        DOWN.format(1, 2) + "&attachNo=3",
        DOWN.format(1, 2) + "&next=/security/warning.do",
        # attachNo는 17번에서 디스크 이름이 된다. 폴더를 벗어나거나 드라이브를 가리키는 글자를 막는다(12번 보안 리뷰).
        DOWN.format(1, "..%5C..%5Cx"),
        DOWN.format(1, "..\\..\\x"),
        DOWN.format(1, "../x"),
        DOWN.format(1, "C:"),
        DOWN.format(1, "1:2"),
        DOWN.format("..", 2),
        DOWN.format(1, "１"),  # 전각 숫자
        DOWN.format(1, ""),
        DOWN.format(1, "01"),  # 읽기 코드(kmucms.NUMBER)와 같게 0으로 시작하지 않는 1~9자리
        DOWN.format("0", 2),
        DOWN.format(1, "1234567890"),
        pytest.param(DOWN.format(1, "9" * 5000), id="attachNo-5000자리"),
        EDITOR + "2026/09/a.png",  # 이미지 모양은 첨부로 받지 않는다
    ],
)
def test_cms_file_rejected(url):
    assert not file_ok(LAW, url)


def test_other_boards_get_no_files():
    # 본교 첨부는 portal API에서만 나와 받지 않고(ETL-056), board-v2(wfile)는 허가 전까지 받지 않는다(ETL-059).
    assert not file_ok(WWW, POSTER)
    v2 = {"engine": "boardv2", "site": "biz.kookmin.ac.kr", "list_url": "https://biz.kookmin.ac.kr/community/notice/", "enabled": True}
    assert not file_ok(v2, "https://wfile.kookmin.ac.kr/files-v2/a/b.pdf")
    assert not file_ok(RISE, R + "AbCdEf123456")


def test_disabled_board_gets_nothing():
    # 학교가 멈춰 달라고 하면 게시판을 끈다(명세 11절, 2026-10-16-no-crawl-notice.md). 저장된 원본에서 받아도 요청하지 않는다.
    assert not image_ok({**WWW, "enabled": False}, POSTER)
    assert not image_ok({**LAW, "enabled": False}, EDITOR + "2026/09/a.png")
    assert not image_ok({**RISE, "enabled": False}, R + "AbCdEf123456")
    assert not file_ok({**LAW, "enabled": False}, DOWN.format(1, 2))


# ---- 이미지 받기와 저장(16번). 학교 사이트에 요청하지 않고 가짜 응답·가짜 시계·임시 폴더로 시험한다. ----
WWW_BOARD = {**WWW, "key": "www-notice-7", "files": True}
LAW_BOARD = {**LAW, "key": "law-notice", "files": True}
P2 = KEP + "?fileNo=" + "f" * 32
P3 = KEP + "?fileNo=" + "e" * 32
OUTSIDE = "https://evil.example.com/a.png"  # 학교 밖
OTHER = "https://cms.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png"  # 다른 출처의 학교 이미지
WFILE = "https://wfile.kookmin.ac.kr/files-v2/a/b.png"  # board-v2 파일 서버
KEP_ROBOTS = "https://kep.kookmin.ac.kr/robots.txt"


class Images:
    """가짜 학교 사이트. pages: 주소 → 상태 코드, httpx.Response, 낼 예외. robots.txt는 404(제한 없음), 나머지는 200 그림."""

    def __init__(self, pages=None):
        self.pages, self.sent = pages or {}, []

    def __call__(self, request):
        url = str(request.url)
        self.sent.append(url)
        page = self.pages.get(url, 404 if url.endswith("/robots.txt") else None)
        if isinstance(page, Exception):
            raise page
        if isinstance(page, httpx.Response):
            return page
        if page:
            return httpx.Response(page, text="")
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=b"img:" + url.encode())


def make_fetcher(data, site, limit=500, max_seconds=math.inf):
    t = [0.0]  # 가짜 시계. 간격을 기다리는 동안 시각만 앞으로 간다.
    return Fetcher(
        "team@example.com", data / "state", limit=limit, transport=httpx.MockTransport(site),
        clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s), max_seconds=max_seconds,
    )


def save_post(data, key, no, html, url):
    """collect가 저장한 모양의 글 폴더(raw/<key>/<글번호>/detail.html, meta.json). 내용은 가짜다."""
    folder = data / "raw" / key / str(no)
    folder.mkdir(parents=True)
    if html is not None:
        (folder / "detail.html").write_text(html, encoding="utf-8")
    meta = {
        "no": str(no), "url": url, "fetched_at": "2026-10-15T22:00:00+09:00", "pinned": False, "label": None,
        "list_date": None,
    }
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return folder


def sy_detail(*images, title="가짜 공지"):
    """본교 상세 한 쪽(가짜). 본문에 images를 넣는다."""
    imgs = "".join(f'<img src="{u}">' for u in images)
    return (
        f'<div class="view_top"><p class="view_tit">{title}</p></div>'
        f'<div class="view_cont"><div class="view_inner"><p>본문</p>{imgs}</div></div>'
    )


def www_post(data, no, *images, key="www-notice-7", title="가짜 공지"):
    url = f"https://www.kookmin.ac.kr/user/kmuNews/notice/7/{no}/view.do"
    return save_post(data, key, no, sy_detail(*images, title=title), url)


# 이미지 받기 결과에서 아무것도 없을 때
ZERO = {
    "got": 0, "skipped": 0, "permission": 0, "rejected": 0, "outside": 0, "robots": 0, "failed": 0, "left": 0,
    "notes": [], "error": None,
}


def set_files(folder, files_value):
    """사람이 meta.json의 files를 고친 것처럼 쓴다."""
    meta = meta_of(folder)
    meta["files"] = files_value
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def law_post(data, no, *images):
    imgs = "".join(f'<img src="{u}">' for u in images)
    html = f'<div class="b-title-box"><span class="b-title">가짜 공지</span></div><div class="b-content-box">{imgs}</div>'
    return save_post(data, "law-notice", no, html, f"{LAW['list_url']}?mode=view&articleNo={no}")


def meta_of(folder):
    return json.loads((folder / "meta.json").read_text(encoding="utf-8"))


def test_images_are_saved_and_recorded_in_meta(tmp_path):
    post = www_post(tmp_path, 100, POSTER, OUTSIDE, OTHER, WFILE, P2)
    site = Images()

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None
    assert result == {**ZERO, "got": 2, "permission": 1, "rejected": 1, "outside": 1}
    assert site.sent == [KEP_ROBOTS, POSTER, P2]
    # 디스크 이름은 주소나 링크 글자로 만들지 않는다(Windows 파일 이름 문제, 15번).
    assert (post / "files/image-1").read_bytes() == b"img:" + POSTER.encode()
    assert (post / "files/image-2").read_bytes() == b"img:" + P2.encode()
    meta = meta_of(post)
    assert meta["no"] == "100" and meta["url"].endswith("/100/view.do")  # collect가 쓴 칸은 그대로 둔다
    size = len(b"img:" + POSTER.encode())
    assert meta["files"] == [
        {"url": POSTER, "kind": "image", "status": "받음", "file": "image-1", "size": size, "type": "image/png"},
        {"url": OTHER, "kind": "image", "status": "받지 않는 위치"},  # 학교 밖 OUTSIDE는 남기지 않는다
        {"url": WFILE, "kind": "image", "status": "허가 필요"},  # 거부 수에 넣지 않는다
        {"url": P2, "kind": "image", "status": "받음", "file": "image-2", "size": size, "type": "image/png"},
    ]
    assert not list(tmp_path.rglob("*.tmp"))


def test_images_already_recorded_are_not_requested_again(tmp_path):
    post = www_post(tmp_path, 100, POSTER, OTHER)
    download_images([WWW_BOARD], make_fetcher(tmp_path, Images()), tmp_path)
    # 글자를 뽑고 이미지를 지운 뒤(4-3절, P8)에도 받은 것으로 본다.
    (post / "files/image-1").unlink()
    (post / "files/image-1.txt").write_text("뽑은 글자", encoding="utf-8")
    site = Images()

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == []
    assert result["got"] == result["rejected"] == 0  # 거부 수는 처음 본 주소만 센다
    assert len(meta_of(post)["files"]) == 2


@pytest.mark.parametrize("off", [{"enabled": False}, {"files": False}])
def test_switched_off_board_is_skipped_before_checks(tmp_path, off):
    post = www_post(tmp_path, 100, POSTER, OUTSIDE)
    site = Images()

    result, stop = download_images([{**WWW_BOARD, **off}], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == []
    assert result["rejected"] == 0 and "files" not in meta_of(post)


def test_board_removed_from_yaml_is_not_visited(tmp_path):
    # boards.yaml에서 줄을 지운 게시판의 원본 폴더는 기본값을 넣어 돌지 않는다(15번 보안 재리뷰).
    post = www_post(tmp_path, 100, POSTER, key="gone-board")
    site = Images()

    download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert site.sent == [] and "files" not in meta_of(post)


def test_posts_without_readable_detail_are_passed_over(tmp_path):
    save_post(tmp_path, "www-notice-7", 100, None, None)  # 상세 없이 meta.json만 남긴 글(skipped, cms 미러)
    save_post(
        tmp_path, "www-notice-7", 101, "<html>처음 보는 모양</html>",
        "https://www.kookmin.ac.kr/user/kmuNews/notice/7/101/view.do",
    )
    # A~C형 머리가 없는 board-v2 상세(D~G형·처음 보는 템플릿)는 parse_detail이 template_unknown으로 돌려주고, 이미지를
    # 받지 않고 넘어간다(collect.md 9번).
    v2 = {
        "key": "biz-notice", "engine": "boardv2", "site": "biz.kookmin.ac.kr",
        "list_url": "https://biz.kookmin.ac.kr/community/notice/", "enabled": True, "files": True,
    }
    save_post(tmp_path, "biz-notice", 7, f'<img src="{WFILE}">', "https://biz.kookmin.ac.kr/community/notice/7")
    site = Images()

    result, stop = download_images([WWW_BOARD, v2], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == []
    assert result == ZERO


def test_board_v2_wfile_image_is_left_as_needing_permission(tmp_path):
    # board-v2 파일 서버(wfile)는 robots.txt가 막아 허가 전까지 받지 않는다(4-3절, ETL-059). 요청 없이 '허가 필요'로 남긴다.
    dorm = {
        "key": "dormitory-notice", "engine": "boardv2", "site": "dormitory.kookmin.ac.kr",
        "list_url": "https://dormitory.kookmin.ac.kr/notice/notice/", "enabled": True, "files": True,
    }
    html = (FIXTURES / "board-v2/detail-C-dormitory-690.html").read_bytes().decode("utf-8")  # 본문이 포스터 한 장
    post = save_post(tmp_path, "dormitory-notice", 690, html, "https://dormitory.kookmin.ac.kr/notice/notice/690")
    site = Images()

    result, stop = download_images([dorm], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == [] and result == {**ZERO, "permission": 1}
    poster = "https://wfile.kookmin.ac.kr/files-v2/입실%20택배001.jpg?type=image&id=ad5453b54138805a2d1b979e7c9c4bdd"
    assert meta_of(post)["files"] == [{"url": poster, "kind": "image", "status": "허가 필요"}]


@pytest.mark.parametrize(
    "response, reason",
    [
        (httpx.Response(200, content=b"x" * 11), "상한"),  # 14번 TooLarge(아래에서 상한을 10바이트로 줄임)
        (httpx.Response(404, text=""), "응답 404"),  # 다시 해도 같으므로 실행마다 요청하지 않게 남긴다
    ],
)
def test_too_large_or_missing_image_is_recorded_as_skipped(tmp_path, monkeypatch, response, reason):
    monkeypatch.setattr("konnect.crawler.fetch.MAX_BYTES", 10)
    post = www_post(tmp_path, 100, POSTER)

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, Images({POSTER: response})), tmp_path)

    assert stop is None and result["skipped"] == 1 and result["got"] == 0
    [entry] = meta_of(post)["files"]
    assert entry["status"] == "건너뜀" and reason in entry["reason"]
    assert not (post / "files/image-1").exists()
    site = Images()
    download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)
    assert site.sent == []


def test_image_redirect_to_warning_stops_all(tmp_path):
    # 이미지 요청이 차단 안내로 옮겨 가면 전체를 멈춘다(4-2절, 15번 보안 재확인).
    www_post(tmp_path, 100, POSTER, P2)
    site = Images({POSTER: httpx.Response(302, headers={"Location": "https://www.kookmin.ac.kr/security/warning.do"})})

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop and "차단 안내" in stop
    assert (tmp_path / "state/stop-warning.txt").exists()
    assert P2 not in site.sent


@pytest.mark.parametrize(
    "location",
    [
        "https://www.kookmin.ac.kr/poster.png",  # 다른 호스트(학교 도메인이어도)
        "http://kep.kookmin.ac.kr/poster.png",  # http
        "https://kep.kookmin.ac.kr:8443/poster.png",  # 다른 포트
    ],
)
def test_image_redirect_to_other_origin_is_not_followed(tmp_path, location):
    post = www_post(tmp_path, 100, POSTER)
    site = Images({POSTER: httpx.Response(302, headers={"Location": location})})
    fetcher = make_fetcher(tmp_path, site)

    result, stop = download_images([WWW_BOARD], fetcher, tmp_path)

    assert stop is None and site.sent == [KEP_ROBOTS, POSTER]
    assert len(fetcher.refused) == 1 and fetcher.refused[0].endswith(location)  # 첫 실행 기록에서 이동 위치를 본다
    assert meta_of(post)["files"] == [{"url": POSTER, "kind": "image", "status": "받지 않는 위치"}]
    assert result["rejected"] == 1


def test_image_403_stops_that_host_like_any_request(tmp_path):
    # 10/18 사용자 정함: 이미지라고 예외를 두지 않는다(4-2절). 다른 호스트의 이미지는 계속 받는다.
    www_post(tmp_path, 100, POSTER, P2)
    cms = law_post(tmp_path, 200, EDITOR + "2026/09/a.png")
    site = Images({POSTER: 403})
    fetcher = make_fetcher(tmp_path, site)

    result, stop = download_images([WWW_BOARD, LAW_BOARD], fetcher, tmp_path)

    assert stop is None
    assert (tmp_path / "state/stop-403-kep.kookmin.ac.kr.txt").exists() and "kep.kookmin.ac.kr" in fetcher.skipped
    assert P2 not in site.sent  # 멈춘 호스트에는 더 요청하지 않는다
    assert result["left"] == 2 and result["got"] == 1  # 사람이 상태 파일을 지운 뒤 받는다
    assert (cms / "files/image-1").exists()


def test_image_403_counts_toward_three_403_hosts(tmp_path):
    www_post(tmp_path, 100, POSTER)
    fetcher = make_fetcher(tmp_path, Images({POSTER: 403}))
    fetcher.hosts_403 = 2  # 이 실행에서 이미 다른 두 호스트가 403이었다

    result, stop = download_images([WWW_BOARD], fetcher, tmp_path)

    assert stop and "403 호스트가 3개" in stop
    assert (tmp_path / "state/stop-many-403.txt").exists()


def test_images_are_fetched_only_within_remaining_requests(tmp_path):
    # 10/18 사용자 정함: 게시판 수집이 끝난 뒤 남은 요청 수 안에서만 받고, 못 받은 것은 다음 실행이 이어 받는다.
    post = www_post(tmp_path, 100, POSTER, P2, P3)
    site = Images()
    fetcher = make_fetcher(tmp_path, site, limit=files.RESERVE + 1)

    result, stop = download_images([WWW_BOARD], fetcher, tmp_path)

    # 요청 수 상한 멈춤(StopCrawl)이 나지 않고 실패도 아니다. 남은 장수만 남긴다.
    assert stop is None and result["error"] is None
    assert result["got"] == 1 and result["left"] == 2
    assert site.sent == [KEP_ROBOTS, POSTER] and fetcher.count < fetcher.limit
    site = Images()

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert site.sent == [KEP_ROBOTS, P2, P3] and result["got"] == 2 and result["left"] == 0
    assert [f["file"] for f in meta_of(post)["files"]] == ["image-1", "image-2", "image-3"]


def test_images_are_left_when_run_time_is_nearly_up(tmp_path):
    www_post(tmp_path, 100, POSTER)
    site = Images()
    fetcher = make_fetcher(tmp_path, site, max_seconds=files.TIME_RESERVE - 1)

    result, stop = download_images([WWW_BOARD], fetcher, tmp_path)

    assert stop is None and site.sent == [] and result["left"] == 1 and result["error"] is None


def test_two_image_failures_in_a_row_stop_images_for_this_run(tmp_path):
    # 서버가 힘든 것으로 보고 그만 받는다(collect의 상세와 같다). 받지 못한 이미지는 실패 횟수만 남겨 다음 실행이 다시 받는다.
    post = www_post(tmp_path, 100, POSTER, P2, P3)
    site = Images({POSTER: 500, P2: 500})

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and result["error"] and result["left"] == 1 and result["failed"] == 2
    assert P3 not in site.sent and len(result["notes"]) == 2
    assert [(f["status"], f["tries"]) for f in meta_of(post)["files"]] == [("실패", 1), ("실패", 1)]


def test_always_failing_images_are_settled_and_do_not_block_later_images(tmp_path):
    # 늘 5xx인 이미지 두 장이 앞에 있어도 뒤 이미지를 영영 못 받는 일이 없게, 3번째 실행에서도 실패하면 건너뜀으로 굳힌다.
    post = www_post(tmp_path, 100, POSTER, P2, P3)
    for n in range(1, 5):  # 3번째 실행에서 굳고 4번째 실행이 뒤 이미지를 받는다
        site = Images({POSTER: 500, P2: 500})
        download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)
        entries = {f["url"]: f for f in meta_of(post)["files"]}
        if n < 3:
            assert entries[POSTER]["status"] == "실패" and entries[POSTER]["tries"] == n
    assert entries[POSTER]["status"] == entries[P2]["status"] == "건너뜀"
    assert "3번" in entries[POSTER]["reason"] and "500" in entries[POSTER]["reason"]
    assert entries[P3]["status"] == "받음" and POSTER not in site.sent


def test_redirect_loop_image_is_skipped_at_once(tmp_path):
    # 리다이렉트 고리는 다시 해도 같아 바로 건너뜀이다.
    post = www_post(tmp_path, 100, POSTER)
    site = Images({POSTER: httpx.Response(302, headers={"Location": POSTER})})

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and result["skipped"] == 1 and result["error"] is None
    [entry] = meta_of(post)["files"]
    assert entry["status"] == "건너뜀" and "리다이렉트" in entry["reason"]


@pytest.mark.parametrize(
    "title",
    [
        "2026 가짜 장학생 합격자 안내", "가짜 공모전 결과발표", "가짜 근로장학생 명단",
        "가짜 장학생 선발 결과 발표",  # 빈칸을 지우고 찾는다
    ],
)
def test_roster_post_images_are_not_requested(tmp_path, title):
    # 10/18 사용자 정함: 명단 글(ETL-060)의 본문 이미지도 첨부처럼 받지 않는다. 개인정보를 쌓지 않으려는 것이라
    # (2026-10-09-poster-attachment-scope.md) 이미지도 같다.
    post = www_post(tmp_path, 100, POSTER, title=title)
    site = Images()

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == [] and result == {**ZERO, "skipped": 1}
    assert meta_of(post)["files"] == [{"url": POSTER, "kind": "image", "status": "건너뜀", "reason": "명단 글"}]


def test_redownload_after_lines_removed_does_not_overwrite_other_files(tmp_path):
    post = www_post(tmp_path, 100, POSTER, P2, P3)
    download_images([WWW_BOARD], make_fetcher(tmp_path, Images()), tmp_path)  # image-1, image-2, image-3
    (post / "files/image-2").unlink()  # P8이 글자를 뽑고 이미지를 지웠다
    (post / "files/image-2.txt").write_text("뽑은 글자", encoding="utf-8")
    set_files(post, [f for f in meta_of(post)["files"] if f["url"] == P3])  # 사람이 다시 받으려고 두 줄을 지웠다

    download_images([WWW_BOARD], make_fetcher(tmp_path, Images()), tmp_path)

    names = [f["file"] for f in meta_of(post)["files"]]
    assert len(names) == 3 and names[0] == "image-3"
    assert not {"image-1", "image-2", "image-3"} & set(names[1:])  # 디스크의 image-1, 글자 파일 image-2.txt와도 겹치지 않는다
    assert (post / "files/image-3").read_bytes() == b"img:" + P3.encode()
    assert (post / "files/image-2.txt").read_text(encoding="utf-8") == "뽑은 글자"


@pytest.mark.parametrize(
    "files_value",
    [
        "글자", {"url": POSTER}, [{"status": "받음"}], [{"url": 1}], ["x"], [None],
        [{"url": "https://www.kookmin.ac.kr/x.png", "status": "받음", "file": ["x"]}],  # file이 글자가 아님
    ],
)
def test_hand_edited_files_skips_only_that_post(tmp_path, files_value):
    # 사람이 고친 meta.json 하나 때문에 실행 전체가 '뜻밖의 오류'가 되지 않게 한다(process의 _meta_ok처럼).
    bad = www_post(tmp_path, 100, POSTER)
    set_files(bad, files_value)
    good = www_post(tmp_path, 101, P2)

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, Images()), tmp_path)

    assert stop is None and result["got"] == 1 and (good / "files/image-1").exists()
    assert len(result["notes"]) == 1 and "100" in result["notes"][0]
    assert meta_of(bad)["files"] == files_value  # 고치지 않는다


def test_robots_blocked_image_is_counted_but_not_recorded(tmp_path):
    # robots.txt가 잠깐 이상해도 이미지 216장이 '받지 않는 위치'로 굳지 않게 그 실행에서 세기만 한다.
    post = www_post(tmp_path, 100, POSTER)
    blocked = Images({KEP_ROBOTS: httpx.Response(200, text="User-agent: *\nDisallow: /com/\n")})

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, blocked), tmp_path)

    assert stop is None and result == {**ZERO, "robots": 1}
    assert blocked.sent == [KEP_ROBOTS] and "files" not in meta_of(post)
    site = Images()
    download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)
    assert POSTER in site.sent


def test_robots_server_error_on_one_host_does_not_block_other_hosts(tmp_path):
    # robots.txt가 5xx인 출처는 그 실행 동안 '내려감'으로 보고 남은 이미지를 요청 없이 left로 센다. 이미지의 잘못이 아니라
    # 실패 횟수를 올리지 않고, '연달아 실패해 그만 받기'에도 넣지 않아 같은 실행에서 cms 이미지는 받는다.
    post = www_post(tmp_path, 100, POSTER, P2, P3)
    cms = law_post(tmp_path, 200, EDITOR + "2026/09/a.png")
    site = Images({KEP_ROBOTS: 503})

    result, stop = download_images([WWW_BOARD, LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    # 멈추지는 않지만 내려간 출처 이름을 error에 남겨 실행이 1을 돌려준다(10/18 좁은 재리뷰).
    assert stop is None and result["error"] == "robots.txt를 받지 못한 이미지 호스트: https://kep.kookmin.ac.kr"
    assert result["failed"] == 1 and result["left"] == 2 and result["got"] == 1
    assert POSTER not in site.sent and (cms / "files/image-1").exists()
    [entry] = meta_of(post)["files"]
    assert entry["status"] == "실패" and entry["tries"] == 0


def test_host_down_runs_do_not_settle_images(tmp_path):
    # 호스트 전체가 연결 오류인 실행이 이어져도 그 이미지는 굳지 않고, 호스트가 살아나면 받는다.
    post = www_post(tmp_path, 100, POSTER)
    for _ in range(3):
        site = Images({KEP_ROBOTS: httpx.ConnectError("연결 안 됨")})
        result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)
        assert stop is None and "https://kep.kookmin.ac.kr" in result["error"]  # 실행은 1을 돌려준다
        [entry] = meta_of(post)["files"]
        assert entry["status"] == "실패" and entry["tries"] == 0
    site = Images()

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert POSTER in site.sent and meta_of(post)["files"][0]["status"] == "받음"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, headers={"Content-Type": "text/html; charset=UTF-8"}, content="<html>오류 쪽</html>".encode()),
        httpx.Response(200, headers={"Content-Type": "TEXT/plain"}, content=b"x"),
        httpx.Response(200, headers={"Content-Type": "image/png"}, content=b""),  # 0바이트
        # 형식이 octet-stream이거나 없이 온 HTML. 앞 공백을 뗀 첫 바이트가 <다.
        httpx.Response(200, headers={"Content-Type": "application/octet-stream"}, content=b" \r\n<html>maintenance</html>"),
        httpx.Response(200, content=b"<!DOCTYPE html><html></html>"),
        httpx.Response(200, headers={"Content-Type": "application/octet-stream"}, content=b"\xef\xbb\xbf <html></html>"),  # BOM
    ],
)
def test_non_image_response_is_a_failure_not_saved(tmp_path, response):
    # 오류·점검 쪽 HTML(담당자 이름이 있을 수 있다)을 이미지로 저장하지 않는다. 점검이 끝나면 받을 수 있으므로 굳히지 않고
    # 실패로 센다(3번째 실행에서도 그러면 건너뜀). image/*로 좁히는 일은 첫 실행 기록을 본 뒤에 한다.
    post = www_post(tmp_path, 100, POSTER)

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, Images({POSTER: response})), tmp_path)

    assert stop is None and result["failed"] == 1 and result["got"] == result["skipped"] == 0
    [entry] = meta_of(post)["files"]
    assert entry["status"] == "실패" and entry["tries"] == 1 and "이미지가 아닌 응답" in entry["reason"]
    assert not (post / "files").exists()
    download_images([WWW_BOARD], make_fetcher(tmp_path, Images()), tmp_path)  # 점검이 끝났다
    assert meta_of(post)["files"][0]["status"] == "받음"


def test_non_image_responses_count_toward_failures_in_a_row(tmp_path):
    www_post(tmp_path, 100, POSTER, P2, P3)
    page = httpx.Response(200, headers={"Content-Type": "text/html"}, content=b"<html></html>")
    site = Images({POSTER: page, P2: page})

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert result["error"] and result["left"] == 1 and P3 not in site.sent


@pytest.mark.parametrize("url", [OUTSIDE, "https://10.0.0.1/a.png", "https://kookmin.ac.kr.evil.example.com/a.png"])
def test_outside_school_images_are_counted_not_recorded(tmp_path, url):
    # notice_files는 서버 밖 DB(10/27 Supabase)에도 들어가므로 학교 밖 주소는 남기지 않고 개수만 센다(P9).
    post = www_post(tmp_path, 100, url, OTHER)

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, Images()), tmp_path)

    assert stop is None and result["outside"] == 1 and result["rejected"] == 1
    assert [f["url"] for f in meta_of(post)["files"]] == [OTHER]


@pytest.mark.parametrize("broken", ["https://a.example:abc/a.png", "https://١1.com/a.png"])  # 글자 포트, 아랍 숫자 호스트
def test_url_httpx_cannot_parse_does_not_break_image_step(tmp_path, broken):
    # httpx가 풀지 못하는 학교 밖 주소 하나 때문에 이미지 받기 전체가 실행마다 같은 자리에서 죽지 않는다.
    post = www_post(tmp_path, 100, broken, POSTER)

    result, stop = download_images([WWW_BOARD], make_fetcher(tmp_path, Images()), tmp_path)

    assert stop is None and result["outside"] == 1 and result["got"] == 1
    assert [f["url"] for f in meta_of(post)["files"]] == [POSTER]


# ---- cms 첨부 받기(17번). 링크 글자와 번호는 모두 가짜다. 받는 흐름은 16번 이미지 받기와 같다. ----
LAW_ROBOTS = "https://law.kookmin.ac.kr/robots.txt"
PDF = {"Content-Type": "application/pdf"}


def cms_post(data, no, *links, title="가짜 공지"):
    """첨부 칸이 있는 cms 상세(가짜). links는 (링크 글자, 주소)다."""
    items = "".join(f'<li><a href="{href}">{name}</a></li>' for name, href in links)
    html = (
        f'<div class="b-title-box"><span class="b-title">{title}</span></div>'
        f'<div class="b-file-box"><div class="b-popup-file-box"><ul>{items}</ul></div></div>'
        '<div class="b-content-box"><p>본문</p></div>'
    )
    return save_post(data, "law-notice", no, html, f"{LAW['list_url']}?mode=view&articleNo={no}")


def test_only_allowed_attachment_types_are_fetched_and_named_by_attach_no(tmp_path):
    # 10/18 사용자 정함: 링크 글자의 확장자가 pdf·hwp·hwpx·이미지인 첨부만 받는다(대소문자 무관). 나머지는 요청 없이 건너뜀.
    got = [("안내문.PDF", 7), ("신청서.hwp", 8), ("양식.HwpX", 9), ("포스터.jpeg", 10)]
    others = [("목록.xlsx", 11), ("양식.docx", 12), ("발표.pptx", 13), ("자료.zip", 14), ("확장자 없음", 15), ("a.pdf.exe", 16)]
    post = cms_post(tmp_path, 100, *[(n, DOWN.format(100, a)) for n, a in got + others])
    site = Images({DOWN.format(100, 7): httpx.Response(200, headers=PDF, content=b"%PDF-1.7 fake")})

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and result == {**ZERO, "got": 4, "skipped": 6}
    assert site.sent == [LAW_ROBOTS, *(DOWN.format(100, a) for _, a in got)]
    # 디스크 이름은 attachNo와 허용 목록의 소문자 확장자로 만든다. 이미지의 image-<n>과 겹치지 않는다.
    assert sorted(p.name for p in (post / "files").iterdir()) == ["file-10.jpeg", "file-7.pdf", "file-8.hwp", "file-9.hwpx"]
    lines = meta_of(post)["files"]
    assert lines[0] == {
        "url": DOWN.format(100, 7), "kind": "file", "name": "안내문.PDF", "status": "받음", "file": "file-7.pdf",
        "size": len(b"%PDF-1.7 fake"), "type": "application/pdf",
    }
    assert [(f["file"], f["type"]) for f in lines[1:4]] == [
        ("file-8.hwp", "image/png"), ("file-9.hwpx", "image/png"), ("file-10.jpeg", "image/png"),  # 가짜 응답의 형식
    ]
    assert lines[4:] == [
        {"url": DOWN.format(100, a), "kind": "file", "name": n, "status": "건너뜀", "reason": "받지 않는 형식"} for n, a in others
    ]


@pytest.mark.parametrize("name", ["..\\..\\..\\evil.pdf", "C:\\Windows\\evil.pdf", "a:b.pdf", "../../x.pdf", "CON.pdf", "image-1.pdf"])
def test_attachment_disk_name_is_attach_no_not_link_text(tmp_path, name):
    # 12번 보안 리뷰: 링크 글자는 표시에만 쓴다. 역슬래시나 :가 든 이름이 폴더를 벗어나지 못한다.
    post = cms_post(tmp_path, 100, (name, DOWN.format(100, 7)))

    download_images([LAW_BOARD], make_fetcher(tmp_path, Images()), tmp_path)

    [line] = meta_of(post)["files"]
    assert line["status"] == "받음" and line["file"] == "file-7.pdf" and line["name"] == name
    written = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert {p for p in written if not p.startswith("state/")} == {
        "raw/law-notice/100/detail.html", "raw/law-notice/100/meta.json", "raw/law-notice/100/files/file-7.pdf",
    }


@pytest.mark.parametrize(
    "kind",
    ["application/zip", "application/x-zip-compressed", "application/x-7z-compressed", "application/vnd.rar", "APPLICATION/ZIP; name=a.pdf"],
)
def test_archive_content_type_attachment_is_skipped_not_saved(tmp_path, kind):
    # 4-3절: 압축 파일은 확장자와 Content-Type으로 판단한다. 받은 뒤 압축이면 저장하지 않는다(10/18 사용자 정함).
    post = cms_post(tmp_path, 100, ("안내문.pdf", DOWN.format(100, 7)))
    site = Images({DOWN.format(100, 7): httpx.Response(200, headers={"Content-Type": kind}, content=b"PK\x03\x04")})

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and result == {**ZERO, "skipped": 1}
    [line] = meta_of(post)["files"]
    assert line["status"] == "건너뜀" and "압축" in line["reason"]
    assert not (post / "files").exists()
    site = Images()
    download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)
    assert site.sent == []


def test_attachment_over_size_limit_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr("konnect.crawler.fetch.MAX_BYTES", 10)  # 14번 TooLarge(20MB)를 10바이트로 줄여 본다
    post = cms_post(tmp_path, 100, ("안내문.pdf", DOWN.format(100, 7)))
    site = Images({DOWN.format(100, 7): httpx.Response(200, headers=PDF, content=b"x" * 11)})

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and result == {**ZERO, "skipped": 1}
    [line] = meta_of(post)["files"]
    assert line["status"] == "건너뜀" and "상한" in line["reason"]
    assert not (post / "files").exists()


def test_roster_post_attachments_are_not_requested(tmp_path):
    # 명단 글(ETL-060)의 첨부는 받지 않는다(4-3절). 16번 이미지와 같은 판단(files.ROSTER)이다.
    post = cms_post(tmp_path, 100, ("가짜.pdf", DOWN.format(100, 7)), title="가짜 장학생 선발 결과 발표")
    site = Images()

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == [] and result == {**ZERO, "skipped": 1}
    assert meta_of(post)["files"] == [
        {"url": DOWN.format(100, 7), "kind": "file", "name": "가짜.pdf", "status": "건너뜀", "reason": "명단 글"},
    ]


def test_attachment_of_another_article_is_not_requested(tmp_path):
    # 15번 보안 리뷰: 15번 검사는 같은 게시판인지만 본다. 다른 글의 명단 첨부가 섞이지 않게 글번호를 맞춰 본다.
    post = cms_post(tmp_path, 100, ("가.pdf", DOWN.format(101, 7)), ("나.pdf", DOWN.format(100, 8)))
    site = Images()

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == [LAW_ROBOTS, DOWN.format(100, 8)]
    assert result == {**ZERO, "got": 1, "rejected": 1}
    assert meta_of(post)["files"][0] == {"url": DOWN.format(101, 7), "kind": "file", "name": "가.pdf", "status": "받지 않는 위치"}


def test_attachment_redirect_records_final_url(tmp_path):
    final = "https://law.kookmin.ac.kr/_attach/kookmin/file/2026/10/a1b2.pdf"  # 다운로드 주소가 실제 파일 위치로 옮겨 간다
    post = cms_post(tmp_path, 100, ("안내문.pdf", DOWN.format(100, 7)))
    site = Images({
        DOWN.format(100, 7): httpx.Response(302, headers={"Location": final}),
        final: httpx.Response(200, headers=PDF, content=b"%PDF"),
    })

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and result == {**ZERO, "got": 1}
    [line] = meta_of(post)["files"]
    assert (line["status"], line["file"], line["final_url"]) == ("받음", "file-7.pdf", final)


def test_attachments_are_fetched_within_remaining_requests_and_not_again(tmp_path):
    post = cms_post(
        tmp_path, 100, ("가.pdf", DOWN.format(100, 7)), ("나.hwp", DOWN.format(100, 8)), ("다.xlsx", DOWN.format(100, 9)),
    )
    site = Images()

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site, limit=files.RESERVE + 1), tmp_path)

    # 요청 여유가 모자라면 받지 않고 다음 실행에 넘긴다(16번과 같다). 받지 않는 형식은 요청 없이 정한다.
    assert stop is None and result == {**ZERO, "got": 1, "skipped": 1, "left": 1}
    assert site.sent == [LAW_ROBOTS, DOWN.format(100, 7)]
    site = Images()

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert site.sent == [LAW_ROBOTS, DOWN.format(100, 8)] and result == {**ZERO, "got": 1}
    assert [f["file"] for f in meta_of(post)["files"] if f["status"] == "받음"] == ["file-7.pdf", "file-8.hwp"]
    site = Images()
    download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)
    assert site.sent == []  # 정한 첨부는 다시 요청하지 않는다


def test_board_v2_wfile_attachment_is_left_as_needing_permission(tmp_path):
    # board-v2 첨부(wfile)는 허가 전까지 받지 않는다(4-3절, ETL-059). 16번 이미지처럼 요청 없이 '허가 필요'로 남긴다.
    biz = {
        "key": "biz-notice", "engine": "boardv2", "site": "biz.kookmin.ac.kr",
        "list_url": "https://biz.kookmin.ac.kr/community/notice/", "enabled": True, "files": True,
    }
    html = (FIXTURES / "board-v2/detail-A-biz-5725.html").read_bytes().decode("utf-8")  # 포스터 한 장, 첨부 하나
    post = save_post(tmp_path, "biz-notice", 5725, html, "https://biz.kookmin.ac.kr/community/notice/5725")
    site = Images()

    result, stop = download_images([biz], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == [] and result == {**ZERO, "permission": 2}
    lines = meta_of(post)["files"]
    assert [(f["kind"], f["status"]) for f in lines] == [("image", "허가 필요"), ("file", "허가 필요")]
    assert lines[1]["name"].endswith("(1).pdf")


@pytest.mark.parametrize("name", ["선발 명단(학번).pdf", "최종합격자.hwp", "결과 발표.pdf"])
def test_roster_named_attachment_is_not_requested(tmp_path, name):
    # 10/18 사용자 정함: 같은 세 낱말(files.ROSTER)을 빈칸을 지운 첨부 링크 글자에도 본다. 제목이 명단 글이 아니어도 받지 않는다.
    post = cms_post(tmp_path, 100, (name, DOWN.format(100, 7)), ("안내문.pdf", DOWN.format(100, 8)), title="교내장학생 선발 결과 안내")
    site = Images()

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == [LAW_ROBOTS, DOWN.format(100, 8)]
    assert result == {**ZERO, "got": 1, "skipped": 1}
    assert meta_of(post)["files"][0] == {
        "url": DOWN.format(100, 7), "kind": "file", "name": name, "status": "건너뜀", "reason": "명단 글",
    }


def test_attachment_html_responses_are_not_failures_in_a_row(tmp_path):
    # 10/18 사용자 정함: 첨부의 HTML 응답(로그인·안내 쪽 등)은 연달아 실패에 넣지 않고 실패 횟수만 센다. 3번째 실행이면 건너뜀.
    post = cms_post(tmp_path, 100, ("가.pdf", DOWN.format(100, 7)), ("나.pdf", DOWN.format(100, 8)), ("다.pdf", DOWN.format(100, 9)))
    page = httpx.Response(200, headers={"Content-Type": "text/html"}, content=b"<html></html>")
    for n in range(1, 4):
        site = Images({DOWN.format(100, 7): page, DOWN.format(100, 8): page})

        result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

        assert stop is None and result["error"] is None and result["left"] == 0
        lines = meta_of(post)["files"]
        if n < 3:
            assert [(f["status"], f.get("tries")) for f in lines[:2]] == [("실패", n), ("실패", n)]
            assert "첨부가 아닌 응답" in lines[0]["reason"]
    assert [f["status"] for f in lines] == ["건너뜀", "건너뜀", "받음"]
    assert DOWN.format(100, 9) not in site.sent  # 첫 실행에 받았다


def test_attachment_server_errors_still_count_as_failures_in_a_row(tmp_path):
    cms_post(tmp_path, 100, ("가.pdf", DOWN.format(100, 7)), ("나.pdf", DOWN.format(100, 8)), ("다.pdf", DOWN.format(100, 9)))
    site = Images({DOWN.format(100, 7): 500, DOWN.format(100, 8): 500})

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert result["error"] and result["left"] == 1 and DOWN.format(100, 9) not in site.sent


@pytest.mark.parametrize("kind", ["application/zip", "application/hwp+zip"])
def test_hwpx_sent_as_zip_is_not_an_archive(tmp_path, kind):
    # hwpx는 원래 zip 묶음이다. 링크 글자가 hwpx면 zip 형식으로 와도 받는다(17번 리뷰).
    post = cms_post(tmp_path, 100, ("양식.hwpx", DOWN.format(100, 7)))
    site = Images({DOWN.format(100, 7): httpx.Response(200, headers={"Content-Type": kind}, content=b"PK\x03\x04")})

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and result == {**ZERO, "got": 1}
    [line] = meta_of(post)["files"]
    assert (line["status"], line["file"], line["type"]) == ("받음", "file-7.hwpx", kind)


def test_content_type_parameters_are_not_kept(tmp_path):
    # Content-Type의 ; 뒤(name="파일 이름" 등)는 버리고 형식만 meta·실행 기록에 남긴다(17번 리뷰).
    def page(kind, body):  # 서버는 헤더에 UTF-8 글자를 그대로 보낼 수 있다
        return httpx.Response(200, headers=[(b"Content-Type", f'{kind}; name="가짜 비밀 이름.pdf"'.encode())], content=body)

    post = cms_post(tmp_path, 100, ("가.pdf", DOWN.format(100, 7)), ("나.pdf", DOWN.format(100, 8)), ("다.pdf", DOWN.format(100, 9)))
    site = Images({
        DOWN.format(100, 7): page(" Application/PDF ", b"%PDF"),
        DOWN.format(100, 8): page("application/zip", b"PK"),
        DOWN.format(100, 9): page("text/html", b"<html>"),
    })

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    lines = meta_of(post)["files"]
    assert [f["status"] for f in lines] == ["받음", "건너뜀", "실패"]
    assert lines[0]["type"] == "application/pdf" and "application/zip" in lines[1]["reason"]
    assert "비밀" not in (post / "meta.json").read_text(encoding="utf-8") and "비밀" not in str(result)


def test_attachment_blocked_by_query_rule_is_counted_as_robots(tmp_path):
    # robots.txt의 '?' 없는 쿼리 규칙(`/*attachNo=`)도 지킨다(fetch.py, 10/18 사용자 정함). 잠깐일 수 있어 굳히지 않는다.
    post = cms_post(tmp_path, 100, ("가.pdf", DOWN.format(100, 7)))
    site = Images({LAW_ROBOTS: httpx.Response(200, text="User-agent: *\nDisallow: /*attachNo=\n")})

    result, stop = download_images([LAW_BOARD], make_fetcher(tmp_path, site), tmp_path)

    assert stop is None and site.sent == [LAW_ROBOTS] and result == {**ZERO, "robots": 1}
    assert "files" not in meta_of(post)
