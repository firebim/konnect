"""받을 포스터·첨부 주소가 출처마다 받기로 한 곳(collect 명세 4-3절 표)인지 보고, 통과한 이미지·첨부를 받아 저장한다(5절).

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
    HOST_GAP, MAX_REDIRECTS, REQUEST_SECONDS, ROBOTS_BLOCKED, TIMEOUT, WARNING_PATH, SkipHost, StopCrawl, TooLarge,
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
DOWNLOAD = re.compile(rf"mode=download&articleNo=(?P<article>{NUMBER.pattern})&attachNo=(?P<attach>{NUMBER.pattern})")
# 받는 첨부 형식. 링크 글자의 확장자로 보고(대소문자 무관), 나머지는 요청하지 않는다(10/18 사용자 정함).
# 디스크 이름에는 이 소문자 값만 붙인다.
FILE_TYPES = ("pdf", "hwp", "hwpx", "png", "jpg", "jpeg", "gif", "webp")
# 받은 뒤 Content-Type이 이것이면 압축 파일로 보고 저장하지 않는다(4-3절, ETL-016). hwpx의 application/hwp+zip은 넣지 않고,
# 링크 글자가 hwpx면 application/zip도 받는다(_fetch).
ARCHIVES = {
    "application/zip", "application/x-zip", "application/x-zip-compressed", "application/x-7z-compressed",
    "application/vnd.rar", "application/x-rar", "application/x-rar-compressed", "application/gzip", "application/x-gzip",
    "application/x-tar", "application/x-bzip2", "application/x-xz", "application/zstd", "application/x-alz-compressed",
}
WFILE = "wfile.kookmin.ac.kr"  # board-v2 파일 서버. robots.txt가 막아 허가 전까지 받지 않는다(ETL-059).
# 이미지 하나가 쓸 수 있는 가장 많은 요청 수: robots.txt와 이미지가 각각 5번 이동하고 그때마다 한 번 다시 보낸다.
# 남은 요청 수가 이보다 적으면 받지 않고 다음 실행에 넘긴다. 이미지 때문에 요청 수 상한 멈춤이 나지 않게 한다(10/18 사용자 정함).
RESERVE = 2 * 2 * (MAX_REDIRECTS + 1)
# 같은 이유로 남은 실행 시간이 그 요청들이 모두 시간 상한까지 걸릴 때보다 짧으면 넘긴다(24건 × 83초, 약 33분).
TIME_RESERVE = RESERVE * (REQUEST_SECONDS + TIMEOUT + HOST_GAP)
# 명단 글(제목에 이 말이 든 글, ETL-060)은 첨부(4-3절)처럼 본문 이미지도 받지 않는다. 개인정보를 쌓지 않으려는 것이라
# 이미지도 같다(2026-10-09-poster-attachment-scope.md, 10/18 사용자 정함). 17번 첨부도 이것을 쓴다.
ROSTER = ("결과발표", "합격자", "명단")
FAIL_TRIES = 3  # 연결 오류·5xx·시간 초과가 이만큼의 실행에서 이어지면 건너뜀으로 굳힌다(collect의 RESUME_TRIES처럼).
COUNTS = {"받음": "got", "건너뜀": "skipped", "허가 필요": "permission", "받지 않는 위치": "rejected", "실패": "failed"}


class NotImage(Exception):
    """이미지가 아닌 응답(오류·점검 쪽 HTML, 빈 본문). 점검이 끝나면 받을 수 있어 연결 오류처럼 실패로 센다."""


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
    상세의 첨부(files)도 같은 고리에서 같은 규칙으로 받고(17번) kind: file, name(링크 글자, 표시만)으로 남긴다.
    첨부는 file_ok를 통과하고 그 글의 글번호(articleNo)인 것 가운데 링크 글자의 확장자가 FILE_TYPES인 것만 받아
    files/file-<attachNo>.<확장자>에 쓴다. 다른 형식, 링크 글자에 명단 낱말(ROSTER)이 든 것, 받은 뒤 Content-Type이
    압축(ARCHIVES)인 것은 건너뜀이다. 첨부가 아닌 응답(HTML 등)은 실패 횟수만 세고 연달아 실패에는 넣지 않는다.

    상세를 다시 요청하지 않는다(2026-10-16-no-crawl-notice.md). image_ok를 통과한 주소만 받아 그 글의 files/image-<n>에
    쓰고(디스크 이름은 주소로 만들지 않는다), 주소마다 결과를 그 글 meta.json의 "files"에 {url, kind, status, ...}로 남긴다.
    status는 받음(file·size·type, 옮겨 갔으면 final_url), 건너뜀(reason: 명단 글, 크기 상한, 4xx, 리다이렉트 고리,
    FAIL_TRIES번째 실행에서도 실패), 허가 필요(wfile), 받지 않는 위치(학교 주소인데 image_ok가 거부, 다른 출처로 이동),
    실패(tries·reason. 연결 오류·5xx·시간 초과·이미지가 아닌 응답이라 다음 실행이 다시 받는다)다. 실패 말고는 다시 요청하지
    않는다. 그 실행에서 robots.txt를 읽지 못한 출처(호스트가 내려감)는 횟수를 올리지 않고 실패로만 두고, 그 출처의 남은
    이미지는 요청하지 않는다. 학교 밖 주소(outside)와 robots.txt 금지(robots)는 남기지 않고 실행마다 센다. 403으로 멈춘
    호스트·내려간 출처의 이미지와, 남은 요청 수·실행 시간이 RESERVE·TIME_RESERVE보다 적을 때는 받지 않고 left로 센다.
    (결과 {got, skipped, permission, rejected, outside, robots, failed, left, notes, error}, 멈춘 이유 또는 None)을
    돌려준다. 남기는 것의 수는 이번 실행에 처음 남긴 것만 센다. 전체 멈춤(StopCrawl)이나 원본 폴더 쓰기 오류면 거기서 끝낸다.
    """
    result = {
        "got": 0, "skipped": 0, "permission": 0, "rejected": 0, "outside": 0, "robots": 0, "failed": 0, "left": 0,
        "notes": [], "error": None,
    }
    failed = halted = False  # 바로 앞 이미지가 실패였나, 연달아 실패해 이번 실행은 그만 받나
    down = set()  # 이번 실행에서 robots.txt를 읽지 못한 출처
    try:
        for board in boards:
            parse = getattr(ENGINES[board["engine"]], "parse_detail", None)  # board-v2 상세 읽기는 collect.md 9·10번
            if not (board["enabled"] and board["files"]) or parse is None:
                continue  # 끈 게시판은 주소를 보기 전에 건너뛴다. 거부 수는 주소 모양이 바뀐 것을 알아채려고 센다.
            # 실행마다 모든 상세를 다시 읽는다(가공처럼). 느려지면 이미지를 다 정한 글을 meta.json에 표시해 건너뛴다.
            for path in sorted((Path(data_dir) / "raw" / board["key"]).glob("*/meta.json")):
                try:
                    meta = json.loads(path.read_text(encoding="utf-8-sig"))
                    post = parse((path.parent / "detail.html").read_bytes(), meta["url"])
                except (OSError, ValueError, KeyError, TypeError, RecursionError):  # RecursionError: 깊게 겹친 JSON
                    continue  # 상세가 없는 글(skipped, cms 미러)이나 글 주소가 아닌 원본.
                if post.get("template_unknown"):
                    continue  # 처음 보는 템플릿은 본문 영역이 페이지 전체일 수 있어 이미지를 받지 않는다. 알리는 일은 가공(P1)이 한다.
                entries = _files_list(meta)
                if entries is None:  # 사람이 고친 meta.json 하나 때문에 실행 전체가 멈추지 않게 그 글만 건너뛴다.
                    result["notes"].append(
                        f"{board['key']} {path.parent.name}번 글: meta.json의 files 모양이 달라 이미지·첨부를 보지 않았다"
                    )
                    continue
                roster = _roster(post["title"])
                # 첨부(17번)는 이미지 뒤에 같은 규칙으로 본다. 본교·linc/rise 상세의 files는 늘 빈 목록이다.
                items = [("image", url, None) for url in post["images"]]
                items += [("file", f["url"], f["name"]) for f in post["files"]]
                for kind, url, name in items:
                    old = next((e for e in entries if e["url"] == url and e.get("kind") == kind), None)
                    if old and old.get("status") != "실패":
                        continue  # 정한 주소는 다시 요청하지 않는다. 받은 이미지는 글자를 뽑고 지운 뒤에도(4-3절, P8) 그렇다.
                    entry = _judge(board, kind, url, name, post["no"], roster, fetcher, halted, down)
                    if entry is None:
                        what, folder = "이미지" if kind == "image" else "첨부", path.parent / "files"
                        # 첨부의 디스크 이름도 링크 글자로 만들지 않는다. 글자에 ..\ 나 :가 들 수 있다(12번 보안 리뷰).
                        disk = _new_name(folder, entries) if kind == "image" else f"file-{_numbers(url)[1]}.{_ext(name)}"
                        try:
                            entry = _fetch(fetcher, url, folder, disk, what)
                            failed = False
                        except SkipHost:  # 403으로 멈춘 호스트. 실행 기록의 skipped_hosts·stop_403으로 알린다.
                            entry = "left"
                        except (httpx.HTTPError, NotImage) as e:
                            result["notes"].append(f"{board['key']} {path.parent.name}번 글 {what}를 받지 못했다: {e}")
                            origin = _origin(url)
                            if origin not in fetcher.robots or origin in fetcher.robots_down:
                                # robots.txt를 읽지 못했다(호스트가 내려감). 이미지의 잘못이 아니라 횟수를 올리지 않고, 연달아 실패
                                # 판단에도 넣지 않는다(한 호스트 때문에 다른 호스트의 이미지까지 막지 않게). 그 출처는 이번에 그만 받는다.
                                down.add(origin)
                                entry = {"status": "실패", "tries": _tries(old), "reason": str(e)}
                            else:
                                # 연달아 두 번이면 서버가 힘든 것으로 보고 이번 실행은 그만 받는다(collect의 상세와 같다).
                                # 첨부의 HTML 응답(로그인·안내 쪽 등)은 그 첨부의 일이라 넣지 않고 실패 횟수만 센다(10/18 사용자 정함).
                                if not (kind == "file" and isinstance(e, NotImage)):
                                    if failed:
                                        halted = True
                                        result["error"] = "이미지·첨부를 연달아 받지 못해 이번 실행은 그만 받았다(notes)"
                                    failed = True
                                entry = _failure(e, old)
                    if isinstance(entry, str):  # 남기지 않고 센다
                        result[entry] += 1
                        continue
                    result[COUNTS[entry["status"]]] += 1
                    entry = {"url": url, "kind": kind, **({"name": name} if kind == "file" else {}), **entry}
                    if old:
                        entries[entries.index(old)] = entry
                    else:
                        entries.append(entry)
                    tmp = path.with_name("meta.json.tmp")  # 다 쓴 뒤 바꿔 넣는다(collect._save_post와 같다).
                    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                    tmp.replace(path)
    except (StopCrawl, OSError) as e:
        return result, str(e) if isinstance(e, StopCrawl) else f"원본 폴더에 쓰지 못했다: {e}"
    if down:  # 멈추지는 않지만 실행이 1을 돌려주게 알린다. 서버 밖으로 보낼 때도 되게 출처 이름만 쓴다.
        why = f"robots.txt를 받지 못한 이미지 호스트: {', '.join(sorted(down))}"
        result["error"] = f"{result['error']}; {why}" if result["error"] else why
    return result, None


def _files_list(meta):
    """meta.json의 "files" 목록(없으면 만든다). 목록이 아니거나, 글자 url이 없거나 file이 글자가 아닌 줄이 있으면
    None(process의 _meta_ok처럼)."""
    entries = meta.setdefault("files", [])
    ok = isinstance(entries, list) and all(
        isinstance(e, dict) and isinstance(e.get("url"), str) and isinstance(e.get("file", ""), str) for e in entries
    )
    return entries if ok else None


def _judge(board, kind, url, name, no, roster, fetcher, halted, down):
    """받기 전에 주소 하나를 정한다. None이면 받는다. dict는 meta.json에 남길 칸, 글자는 남기지 않고 셀 결과 칸이다.
    kind는 image나 file(첨부. name은 링크 글자, no는 그 글의 글번호)이다.
    halted(연달아 실패)이거나 출처가 down(이번 실행에서 내려감)에 있으면 받을 주소를 left로 센다."""
    host = urlsplit(url).hostname
    # 첨부는 15번 검사가 같은 게시판인지만 보므로 글번호도 맞춰 본다. 다른 글의 명단 첨부가 섞이지 않게(15번 보안 리뷰).
    ok = image_ok(board, url) if kind == "image" else (file_ok(board, url) and _numbers(url)[0] == no)
    if host != WFILE and not ok:
        # 학교 밖 주소는 남기지 않고 센다. notice_files는 서버 밖 DB(10/27 Supabase)에도 들어간다(P9).
        return {"status": "받지 않는 위치"} if _school(fetcher, url) else "outside"
    if roster or (kind == "file" and _roster(name)):  # 첨부는 링크 글자도 본다('선발 명단(학번).pdf', 10/18 사용자 정함)
        return {"status": "건너뜀", "reason": "명단 글"}
    if host == WFILE:
        return {"status": "허가 필요"}  # 4-3절. 거부 수에 넣지 않는다.
    if kind == "file" and _ext(name) is None:
        return {"status": "건너뜀", "reason": "받지 않는 형식"}  # 10/18 사용자 정함. zip 같은 압축 파일도 여기서 걸린다.
    # 출처는 image_ok·file_ok를 통과한 뒤에 본다. httpx가 풀지 못하는 주소(글자 포트, 아랍 숫자 호스트)는 위에서 걸러진다.
    if halted or _origin(url) in down or fetcher.limit - fetcher.count < RESERVE or (
        fetcher.deadline - fetcher.clock() < TIME_RESERVE
    ):
        return "left"  # 다음 실행이 이어 받는다.
    return None


def _fetch(fetcher, url, folder, name, what):
    """url(what은 이미지나 첨부)을 받아 folder/name에 쓰고 meta.json에 남길 칸을 돌려준다. robots.txt로 막혔으면
    "robots"(세기만 한다). 연결 오류·5xx·시간 초과는 httpx.HTTPError, 이미지·첨부가 아닌 응답은 NotImage를 낸다(둘 다 실패로 센다)."""
    try:
        r = fetcher.get(url, same_origin=True)
    except (TooLarge, httpx.TooManyRedirects) as e:  # 20MB 넘음(4-3절), 리다이렉트 고리. 다시 해도 같다.
        return {"status": "건너뜀", "reason": str(e)}
    if r is None:
        # robots.txt 금지는 잠깐일 수 있어 굳히지 않는다. 다른 출처로 옮겨 간 것 등은 남긴다. 이유는 실행 기록의 refused에 있다.
        return "robots" if fetcher.refused[-1].startswith(ROBOTS_BLOCKED) else {"status": "받지 않는 위치"}
    if r.status_code >= 500:
        raise httpx.HTTPStatusError(f"응답 {r.status_code}: {url}", request=r.request, response=r)
    if r.status_code != 200:  # 지운 이미지 등. 다시 해도 같아 실행마다 요청하지 않게 남긴다.
        return {"status": "건너뜀", "reason": f"응답 {r.status_code}"}
    # notice_files의 형식(8절)과 OCR(P8)에 쓴다. 본교 포스터 주소에는 확장자가 없다. 형식만 남기고 ; 뒤(name="파일 이름"
    # 등)는 버린다(17번 리뷰). 빈 값이면 None.
    ctype = (r.headers.get("content-type") or "").partition(";")[0].strip().lower() or None
    # 압축 파일은 받지 않는다(4-3절). 다시 해도 같다. hwpx는 원래 zip 묶음이라 zip 형식으로 와도 받는다(17번 리뷰).
    if ctype in ARCHIVES and not (name.endswith(".hwpx") and ctype == "application/zip"):
        return {"status": "건너뜀", "reason": f"압축 파일({ctype})"}
    # 오류·점검 쪽 HTML(담당자 이름이 있을 수 있다)을 저장하지 않는다. octet-stream이나 형식 없이 온 HTML도 UTF-8 BOM과 앞
    # 공백을 뗀 첫 바이트(<)로 잡는다. 점검이 끝나면 받을 수 있어 굳히지 않는다. image/*로 좁히는 일은 첫 실행 기록을 본 뒤에 한다.
    head = r.content.removeprefix(b"\xef\xbb\xbf").lstrip()[:1]
    if not r.content or (ctype or "").startswith("text/") or head == b"<":
        raise NotImage(f"{what}가 아닌 응답({ctype}, {len(r.content)}바이트): {url}")
    folder.mkdir(exist_ok=True)
    (folder / name).write_bytes(r.content)
    entry = {"status": "받음", "file": name, "size": len(r.content), "type": ctype}
    if r.url != httpx.URL(url):
        entry["final_url"] = str(r.url)
    return entry


def _new_name(folder, entries):
    """files/ 안의 새 디스크 이름. 목록의 file, 디스크의 image-<n>·image-<n>.txt 어느 것과도 겹치지 않는다.
    사람이 meta.json 줄을 지워 다시 받게 해도 다른 이미지나 뽑은 글자를 덮어쓰지 않는다."""
    used = {e.get("file") for e in entries}
    n = 1
    while f"image-{n}" in used or (folder / f"image-{n}").exists() or (folder / f"image-{n}.txt").exists():
        n += 1
    return f"image-{n}"


def _roster(text):
    """명단 글 낱말(ROSTER)이 빈칸을 지운 text(제목, 첨부 링크 글자)에 있는가. '결과 발표'도 잡는다."""
    return any(word in "".join((text or "").split()) for word in ROSTER)


def _numbers(url):
    """file_ok를 통과한 첨부 주소의 (articleNo, attachNo)."""
    return DOWNLOAD.fullmatch(_split(url)[2]).group("article", "attach")


def _ext(name):
    """링크 글자 name의 확장자가 받는 형식(FILE_TYPES)이면 그 소문자 값, 아니면 None."""
    _, dot, ext = name.rpartition(".")
    return ext.lower() if dot and ext.lower() in FILE_TYPES else None


def _failure(e, old):
    """연결 오류·5xx·시간 초과·이미지가 아닌 응답으로 못 받은 이미지의 줄. FAIL_TRIES번째 실행에서도 실패하면 건너뜀으로 굳힌다."""
    tries = 1 + _tries(old)
    if tries < FAIL_TRIES:
        return {"status": "실패", "tries": tries, "reason": str(e)}
    return {"status": "건너뜀", "reason": f"{tries}번 실행에서 받지 못함: {e}"}


def _tries(old):
    """앞 실행까지의 실패 횟수. 사람이 고쳐 숫자가 아니면 0."""
    return old["tries"] if old and isinstance(old.get("tries"), int) else 0


def _school(fetcher, url):
    """Fetcher가 요청하는 학교 도메인의 주소인가(2026-10-15-crawler-school-hosts-only.md)."""
    try:
        return fetcher.school_host.fullmatch(httpx.URL(url).host) is not None
    except (httpx.InvalidURL, UnicodeError):
        return False


def _origin(url):
    """Fetcher가 robots.txt를 묶는 출처 모양(https://호스트)."""
    u = httpx.URL(url)
    return f"{u.scheme}://{u.netloc.decode()}"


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
