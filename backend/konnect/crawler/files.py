"""받을 포스터·첨부 주소가 출처마다 받기로 한 곳(collect 명세 4-3절 표)인지 본다.

받기 코드는 `Fetcher.get`을 부르기 전에 이 검사를 한다. 상세 읽기의 `images`에는 학교 밖·사설망 주소도 남아 있고
(이미지만 있는 글 판단, 6-7절), `Fetcher`는 학교 도메인이면 어느 호스트든 요청한다. 또 주소에 차단 안내
(`security/warning.do`)가 들어 있으면 `Fetcher`가 전체 수집을 멈추므로, 본문에 그런 이미지를 넣은 글 하나로 수집이 멈춘다.
"""

import re
from urllib.parse import urlsplit

import httpx

from konnect.crawler.engines.kmucms import NUMBER
from konnect.crawler.fetch import WARNING_PATH

KEP = ("https://kep.kookmin.ac.kr", "/com/cmsv/FileCtr/findUploadImg.do")  # 본교 포스터(ETL-055)
# 쿼리 모양은 첫 수집 본교 포스터 216건에서 정했다(모두 소문자 16진수 32자). 공격 문자열 모양의 요청이 팀 User-Agent로
# 나가면 학교 보안 장치가 차단 안내로 답해 전체 수집이 멈출 수 있다(15번 보안 리뷰).
KEP_QUERY = re.compile(r"fileNo=[0-9a-f]{32}")
# 경로 한 칸에 받는 글자. httpx가 정리하지 않고 서버가 풀 수 있는 것(`%2e%2e`·`%2f`, IIS가 `/`로 보는 역슬래시,
# Tomcat이 `..`로 보는 `..;`)과 공격 문자열 모양(따옴표, NTFS의 `::$DATA` 등)을 막는다.
SEGMENT = r"[A-Za-z0-9._~-]+"
EDITOR_IMAGE = "/_attach/kookmin/editor-image/"  # cms 본문 이미지. 게시판과 같은 호스트만(ETL-057)
# editor-image 뒤 경로. 폴더 모양 주소를 막으려고 마지막 칸은 표준 이미지 확장자로 끝나야 한다(대소문자 무관).
# 스크립트를 담을 수 있는 svg와, `.png.php`처럼 끝이 이미지가 아닌 이름은 받지 않는다. 첫 수집 68건은 png·jpg였다.
EDITOR_TAIL = re.compile(rf"({SEGMENT}/)*{SEGMENT}\.(?i:png|jpe?g|gif|webp)")
RISE = "rise.kookmin.ac.kr"  # rise 본문 이미지 /r/<id>(ETL-058). linc는 4-3절 표에 없어 받지 않는다.
# cms 첨부. kmucms 상세 읽기가 이 순서로, 같은 번호 기준(NUMBER)으로 다시 만든다.
DOWNLOAD = re.compile(rf"mode=download&articleNo={NUMBER.pattern}&attachNo={NUMBER.pattern}")


def image_ok(board, url):
    """board(boards.yaml 한 줄)의 상세에서 읽은 이미지 url을 받아도 되는지. 끈 게시판은 받지 않는다."""
    if not board["enabled"]:  # 학교가 멈춰 달라고 하면 게시판을 끈다(11절). 저장된 원본에서 받을 때도 지킨다.
        return False
    parts = _split(url)
    if parts is None:
        return False
    origin, path, query = parts
    if board["engine"] == "syworks":
        return (origin, path) == KEP and KEP_QUERY.fullmatch(query) is not None
    if board["engine"] == "kmucms":
        tail = path.removeprefix(EDITOR_IMAGE)
        return (
            origin == f"https://{board['site']}"
            and tail != path
            and not query
            and EDITOR_TAIL.fullmatch(tail) is not None
            and all(map(_segment_ok, tail.split("/")))  # EDITOR_TAIL은 . 이나 .. 칸도 받는다
        )
    if board["site"] == RISE:
        # 쿼리 없이 /r/ 뒤 한 칸, 칸은 영문·숫자·. _ ~ -만(10/18 사용자가 좁힘). rise 상세 표본이 없어 길이는 정하지 않는다.
        return (
            origin == f"https://{RISE}" and path.startswith("/r/") and not query and _segment_ok(path.removeprefix("/r/"))
        )
    return False


def file_ok(board, url):
    """board의 상세에서 읽은 첨부 url을 받아도 되는지. cms의 같은 게시판 내려받기 주소만 받는다(ETL-057).
    본교 첨부(portal API)와 board-v2(wfile)는 받지 않는다(ETL-056, ETL-059).
    두 번호는 읽기 코드와 같은 모양만 받는다. attachNo는 첨부 받기(17번)에서 디스크 이름이 된다. 끈 게시판은 받지 않는다."""
    if not board["enabled"]:
        return False
    parts = _split(url)
    if parts is None or board["engine"] != "kmucms":
        return False
    origin, path, query = parts
    home = (f"https://{board['site']}", urlsplit(board["list_url"]).path)
    return (origin, path) == home and DOWNLOAD.fullmatch(query) is not None


def _segment_ok(seg):
    """경로 한 칸이 SEGMENT 글자로만 되어 있고 `.`·`..`(경로 정리)가 아닌지. `/`가 있으면 칸이 둘 이상이다."""
    return re.fullmatch(SEGMENT, seg) is not None and seg not in (".", "..")


def _split(url):
    """url을 Fetcher와 같게 풀어 (출처, 경로, 쿼리)를 돌려준다. 경로·쿼리는 퍼센트 인코딩을 풀지 않은 그대로다.

    httpx가 `..`를 정리한 뒤 보내므로 정리한 모양을 본다. `%2e%2e`·역슬래시는 httpx가 남겨 두고 서버가 풀 수 있어
    인코딩된 그대로 본다(httpx.URL.path는 인코딩을 풀어 보여 준다). 풀 수 없거나, 계정 정보가 있거나,
    차단 안내 주소가 들어 있으면 None.
    """
    try:
        u = httpx.URL(url).copy_with(fragment=None)
    except (httpx.InvalidURL, UnicodeError):
        return None
    if u.userinfo or WARNING_PATH in str(u):
        return None
    path, _, query = u.raw_path.decode("ascii").partition("?")
    return f"{u.scheme}://{u.netloc.decode('ascii')}", path, query
