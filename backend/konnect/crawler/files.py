"""받을 포스터·첨부 주소가 출처마다 받기로 한 곳(collect 명세 4-3절 표)인지 보고, 통과한 이미지를 받아 저장한다(5절).

받기 코드는 `Fetcher.get`을 부르기 전에 이 검사를 한다. 상세 읽기의 `images`에는 학교 밖·사설망 주소도 남아 있고
(이미지만 있는 글 판단, 6-7절), `Fetcher`는 학교 도메인이면 어느 호스트든 요청한다. 또 주소에 차단 안내
(`security/warning.do`)가 들어 있으면 `Fetcher`가 전체 수집을 멈추므로, 본문에 그런 이미지를 넣은 글 하나로 수집이 멈춘다.
"""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from konnect.crawler.collect import ENGINES
from konnect.crawler.engines.kmucms import NUMBER
from konnect.crawler.fetch import (
    HOST_GAP, MAX_REDIRECTS, REQUEST_SECONDS, TIMEOUT, WARNING_PATH, SkipHost, StopCrawl, TooLarge,
)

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
WFILE = "wfile.kookmin.ac.kr"  # board-v2 파일 서버. robots.txt가 막아 허가 전까지 받지 않는다(ETL-059).
# 이미지 하나가 쓸 수 있는 가장 많은 요청 수: robots.txt와 이미지가 각각 5번 이동하고 그때마다 한 번 다시 보낸다.
# 남은 요청 수가 이보다 적으면 받지 않고 다음 실행에 넘긴다. 이미지 때문에 요청 수 상한 멈춤이 나지 않게 한다(10/18 사용자 정함).
RESERVE = 2 * 2 * (MAX_REDIRECTS + 1)
# 같은 이유로 남은 실행 시간이 그 요청들이 모두 시간 상한까지 걸릴 때보다 짧으면 넘긴다(24건 × 83초, 약 33분).
TIME_RESERVE = RESERVE * (REQUEST_SECONDS + TIMEOUT + HOST_GAP)
COUNTS = {"받음": "got", "건너뜀": "skipped", "허가 필요": "permission", "받지 않는 위치": "rejected"}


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


def download_images(boards, fetcher, data_dir):
    """boards의 저장된 상세 원본(raw/<key>/<글>/detail.html)에서 이미지 주소를 읽어 받는다(4-3, 5절).

    상세를 다시 요청하지 않는다(2026-10-16-no-crawl-notice.md). image_ok를 통과한 주소만 받아 그 글의 files/image-<n>에
    쓰고(디스크 이름은 주소로 만들지 않는다), 주소마다 결과를 그 글 meta.json의 "files"에 {url, kind, status, ...}로 남긴다.
    status는 받음(file·size·type, 옮겨 갔으면 final_url), 건너뜀(reason: 크기 상한·4xx), 허가 필요(wfile), 받지 않는 위치
    (image_ok 거부, robots.txt 금지나 다른 출처로 이동)다. 남긴 주소는 다시 요청하지 않는다. 연결 오류·5xx와 403으로 멈춘
    호스트는 남기지 않아 다음 실행이 다시 받는다. 남은 요청 수·실행 시간이 RESERVE·TIME_RESERVE보다 적으면 받지 않고
    left로 센다(실패가 아니다). (결과 {got, skipped, permission, rejected, left, notes, error}, 멈춘 이유 또는 None)을
    돌려준다. 수는 이번 실행에 처음 남긴 것만 센다. 전체 멈춤(StopCrawl)이나 원본 폴더 쓰기 오류면 거기서 끝낸다.
    """
    result = {"got": 0, "skipped": 0, "permission": 0, "rejected": 0, "left": 0, "notes": [], "error": None}
    failed = halted = False  # 바로 앞 이미지가 연결 오류·5xx였나, 연달아 실패해 이번 실행은 그만 받나
    try:
        for board in boards:
            parse = getattr(ENGINES[board["engine"]], "parse_detail", None)  # board-v2 상세 읽기는 collect.md 9·10번
            if not (board["enabled"] and board["files"]) or parse is None:
                continue  # 끈 게시판은 주소를 보기 전에 건너뛴다. 거부 수는 주소 모양이 바뀐 것을 알아채려고 센다.
            # 실행마다 모든 상세를 다시 읽는다(가공처럼). 느려지면 이미지를 다 정한 글을 meta.json에 표시해 건너뛴다.
            for path in sorted((Path(data_dir) / "raw" / board["key"]).glob("*/meta.json")):
                try:
                    meta = json.loads(path.read_text(encoding="utf-8-sig"))
                    urls = parse((path.parent / "detail.html").read_bytes(), meta["url"])["images"]
                except (OSError, ValueError, KeyError, TypeError, RecursionError):  # RecursionError: 깊게 겹친 JSON
                    continue  # 상세가 없는 글(skipped, cms 미러)이나 처음 보는 템플릿. 알리는 일은 가공(P1)이 한다.
                entries = meta.setdefault("files", [])
                for url in urls:
                    if any(e["url"] == url for e in entries):
                        continue  # 글자를 뽑고 이미지를 지운 뒤에도(4-3절, P8) 다시 받지 않는다.
                    if urlsplit(url).hostname == WFILE:
                        entry = {"status": "허가 필요"}  # 4-3절. 거부 수에 넣지 않는다.
                    elif not image_ok(board, url):
                        entry = {"status": "받지 않는 위치"}
                    elif halted or fetcher.limit - fetcher.count < RESERVE or (
                        fetcher.deadline - fetcher.clock() < TIME_RESERVE
                    ):
                        result["left"] += 1  # 다음 실행이 이어 받는다.
                        continue
                    else:
                        try:
                            n = 1 + sum("file" in e for e in entries)
                            entry = _fetch_image(fetcher, url, path.parent / "files", f"image-{n}")
                            failed = False
                        except SkipHost:  # 403으로 멈춘 호스트. 실행 기록의 skipped_hosts·stop_403으로 알린다.
                            result["left"] += 1
                            continue
                        except httpx.HTTPError as e:
                            result["notes"].append(f"{board['key']} {path.parent.name}번 글 이미지를 받지 못했다: {e}")
                            # 연달아 두 번이면 서버가 힘든 것으로 보고 이번 실행은 그만 받는다(collect의 상세와 같다).
                            if failed:
                                halted = True
                                result["error"] = "이미지를 연달아 받지 못해 이번 실행은 그만 받았다(notes)"
                            failed = True
                            continue
                    entries.append({"url": url, "kind": "image", **entry})
                    result[COUNTS[entry["status"]]] += 1
                    tmp = path.with_name("meta.json.tmp")  # 다 쓴 뒤 바꿔 넣는다(collect._save_post와 같다).
                    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                    tmp.replace(path)
    except (StopCrawl, OSError) as e:
        return result, str(e) if isinstance(e, StopCrawl) else f"원본 폴더에 쓰지 못했다: {e}"
    return result, None


def _fetch_image(fetcher, url, folder, name):
    """url을 받아 folder/name에 쓰고 meta.json에 남길 칸을 돌려준다. 연결 오류·5xx는 httpx.HTTPError로 낸다."""
    try:
        r = fetcher.get(url, same_origin=True)
    except TooLarge as e:
        return {"status": "건너뜀", "reason": str(e)}  # 20MB 넘음(4-3절)
    if r is None:  # robots.txt 금지, 다른 출처로 이동 등. 이유는 실행 기록의 refused에 있다.
        return {"status": "받지 않는 위치"}
    if r.status_code >= 500:
        raise httpx.HTTPStatusError(f"응답 {r.status_code}: {url}", request=r.request, response=r)
    if r.status_code != 200:  # 지운 이미지 등. 다시 해도 같아 실행마다 요청하지 않게 남긴다.
        return {"status": "건너뜀", "reason": f"응답 {r.status_code}"}
    folder.mkdir(exist_ok=True)
    (folder / name).write_bytes(r.content)
    # type은 notice_files의 형식(8절)과 OCR(P8)에 쓴다. 본교 포스터 주소에는 확장자가 없다.
    entry = {"status": "받음", "file": name, "size": len(r.content), "type": r.headers.get("content-type")}
    if r.url != httpx.URL(url):
        entry["final_url"] = str(r.url)
    return entry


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
