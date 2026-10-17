# 받을 포스터·첨부 주소 검사(collect 명세 4-3절) 시험. 주소는 모두 시험용으로 만든 것이다.
import pytest

from konnect.crawler.files import file_ok, image_ok

WWW = {"engine": "syworks", "site": "www.kookmin.ac.kr", "list_url": "https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do"}
KEP = "https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do"


def test_www_image_kep_poster():
    assert image_ok(WWW, KEP + "?fileNo=a1b2c3")
    assert image_ok(WWW, "https://KEP.kookmin.ac.kr:443/com/cmsv/FileCtr/findUploadImg.do?fileNo=1#x")  # httpx가 같게 푼다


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
        KEP + "?fileNo=1&next=/security/warning.do",
        "https://www.kookmin.ac.kr/security/warning.do",
        "data:image/png;base64,AAAA",
        "javascript:alert(1)",
        "https://[::1",  # 풀 수 없는 주소
        "",
    ],
)
def test_www_image_rejected(url):
    assert not image_ok(WWW, url)


LAW = {"engine": "kmucms", "site": "law.kookmin.ac.kr", "list_url": "https://law.kookmin.ac.kr/law/etc-board/notice01.do"}
EDITOR = "https://law.kookmin.ac.kr/_attach/kookmin/editor-image/"


def test_cms_image_same_host_editor_image():
    assert image_ok(LAW, EDITOR + "2026/09/a1B2c3.png")
    assert image_ok(LAW, EDITOR + "2026/09/x/../a1B2c3.png")  # httpx가 정리한 모양이 editor-image 안이다


@pytest.mark.parametrize(
    "url",
    [
        "http://law.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png",  # http
        "https://cms.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png",  # 다른 cms 사이트
        "https://humanities.kookmin.ac.kr/_attach/kookmin/editor-image/2026/09/a.png",
        "https://evil.example.com/_attach/kookmin/editor-image/2026/09/a.png",  # 학교 밖
        "https://10.0.0.1/_attach/kookmin/editor-image/2026/09/a.png",  # IP 주소
        "https://law.kookmin.ac.kr:8080/_attach/kookmin/editor-image/2026/09/a.png",
        KEP + "?fileNo=1",  # 본교 포스터 모양이어도 cms 글에서는 받지 않는다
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
    ],
)
def test_cms_image_rejected(url):
    assert not image_ok(LAW, url)


RISE = {"engine": "lincrise", "site": "rise.kookmin.ac.kr", "list_url": "https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO"}
LINC = {"engine": "lincrise", "site": "linc.kookmin.ac.kr", "list_url": "https://linc.kookmin.ac.kr/main/menu?gc=605XOAS"}
R = "https://rise.kookmin.ac.kr/r/"


def test_rise_image_one_segment_after_r():
    # <id>의 글자 모양은 짐작하지 않는다(10/17 사용자 결정). /r/ 뒤 한 칸이면 받는다.
    assert image_ok(RISE, R + "AbCdEf123456")
    assert image_ok(RISE, R + "a-b_c.d~e")
    assert image_ok(RISE, R + "AbCdEf123456?w=300")  # 쿼리는 경로를 바꾸지 않는다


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
    ],
)
def test_rise_image_rejected(url):
    assert not image_ok(RISE, url)


def test_other_boards_get_no_images():
    # linc는 4-3절 표에 없고, board-v2(wfile)는 허가 전까지 받지 않는다(ETL-059).
    assert not image_ok(LINC, R + "AbCdEf123456")
    assert not image_ok(LINC, "https://linc.kookmin.ac.kr/r/AbCdEf123456")
    v2 = {"engine": "boardv2", "site": "biz.kookmin.ac.kr", "list_url": "https://biz.kookmin.ac.kr/community/notice/"}
    assert not image_ok(v2, "https://wfile.kookmin.ac.kr/files-v2/a/b.png")
    assert not image_ok(v2, KEP + "?fileNo=1")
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
        EDITOR + "2026/09/a.png",  # 이미지 모양은 첨부로 받지 않는다
    ],
)
def test_cms_file_rejected(url):
    assert not file_ok(LAW, url)


def test_other_boards_get_no_files():
    # 본교 첨부는 portal API에서만 나와 받지 않고(ETL-056), board-v2(wfile)는 허가 전까지 받지 않는다(ETL-059).
    assert not file_ok(WWW, KEP + "?fileNo=1")
    v2 = {"engine": "boardv2", "site": "biz.kookmin.ac.kr", "list_url": "https://biz.kookmin.ac.kr/community/notice/"}
    assert not file_ok(v2, "https://wfile.kookmin.ac.kr/files-v2/a/b.pdf")
    assert not file_ok(RISE, R + "AbCdEf123456")
