# 받을 포스터·첨부 주소 검사(collect 명세 4-3절) 시험. 주소는 모두 시험용으로 만든 것이다.
import pytest

from konnect.crawler.files import file_ok, image_ok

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
