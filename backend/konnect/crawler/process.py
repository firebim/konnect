"""원본 폴더의 글을 엔진의 상세 읽기로 읽는다(collect 명세 2, 6-1절, 작업 목록 collect-process.md P1).

학교 사이트에 요청하지 않고 `<KONNECT_DATA_DIR>/raw/`와 `lists/`를 읽고, 글이 `test-raw/`에도 있는지 본다.
읽기 결과는 파일로 쓰지 않는다.
담당자 이름이 든 본문이 가리기 전에 저장되지 않도록, 가린 결과를 쓰는 일은 개인정보 가리기(P2)가 한다.
"""

import json
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from konnect.crawler.boards import rule_category
from konnect.crawler.collect import ENGINES, POST_NO, TEST_DATA, _folder
from konnect.crawler.engines import boardv2
from konnect.crawler.files import _files_list
from konnect.extract.notice_info import FILES_UNKNOWN, SHORT, WFILE

EXCLUDED = {"before_start": "시작일 전", "test_period": "시험 기간"}  # 뺀 글 표시(8-3절)


def process(boards, data_dir, start, test_data=False):
    """boards의 원본 글을 읽어 (게시판별 결과 목록, 읽은 글 목록)을 돌려준다.

    start는 첫 수집 범위의 시작일이다. 고정글이 아니면서 게시일이 이날 전인 글은 날짜를 모르는 글을 받을 때 섞인 옛 글이라
    뺀다(2026-10-15-collect-unknown-date-and-names.md). 수집이 목록·RSS 날짜로 범위 안 글이라 받은 글은 빼지 않는다.
    시험 데이터 기간(DEC-021)이거나 test-raw/에도 있는 글은 지금도 고정이거나 수집이 목록·RSS 날짜로 범위 안 글이라 받은
    글이면 화면에 남기고 test_data 표시를 붙이며, 아니면 뺀다(2026-10-17-pinned-test-period-notices-shown.md).
    게시일과 제목은 상세 → RSS → 목록 순으로 쓴다.
    게시일을 끝내 모르는 글은 시험 기간 글인지 알 수 없지만 공지가 숨지 않게(ETL-084) 남긴다. 표시가 붙은 글과 게시일이
    빈 글은 추출 지시문을 다듬을 때 뺀다(작업 목록 P7).
    게시판별 결과는 {key, read(읽은 글 수. 처음 보는 템플릿·날짜 모름·시험 데이터 고정글도 센다), template_unknown(처음
    보는 템플릿이라 상세를 읽지 못한 글번호 목록), date_unknown, test_data, unreadable(meta.json이나 detail.html을 열거나
    풀지 못했거나 meta.json의 칸이 틀린 글 폴더와 오류 종류), skipped(상세를 받지 않은 글 수), mirrors(cms 미러 글 수),
    test_period·before_start(뺀 글 수), notes}다. 읽은 글은 6-1절의 칸에 key, folder(raw/의 글 폴더 이름), pinned, links,
    template_unknown, test_data, category, info_location, ocr, ocr_names를 더한 dict다. ocr은 포스터 글자 읽기(P8)가
    files/에 쓴 가린 글자 목록이다(ocr_texts). 다만 read_posters가 새로 읽은 글은 write_processed가 다시 쓰기 전까지 가리기
    전 새 글자가 메모리에 들어 있으므로, 밖으로 보내는 쪽은 processed/ 파일만 읽는다. ocr_names는 그 글의 포스터에서 강한
    근거로 찾은 이름(meta.json)이고 가리기가 그 글에만 쓴다(processed/에는 쓰지 않는다). category는 분류 라벨·제목으로 규칙이 정한
    카테고리이고, 못 정하면 None이라 P6의 AI가 정한다(6-5절). info_location은 정보 위치('본문'·'이미지만'·'첨부만'·
    '링크만'·'원문 확인 필요', _info_location)다. cms 미러 글은 상세가 없어 {key, folder, no, mirror_of(본교 글번호)}만
    넘긴다. 본교 글과 묶는 일은 적재가 한다(6-4절). 뺀 글(시험 기간·시작일 전) 가운데 processed/에 옛 파일이 있는 글은 고정이
    풀린 글이라 {key, folder, no, excluded('시험 기간'·'시작일 전')}만 넘긴다. 가리기는 옛 파일을 이것으로 바꿔 쓰고, 적재는
    이미 넣은 공지의 고정만 끈다(8-3절).
    test_data면 시험 데이터 가공(작업 목록 P7)이라 test-raw/·test-lists/를 읽고 start는 None이다. 모든 글이 시험 글이라
    test_data 표시를 붙이고 시험 기간·시작일로 빼지 않는다.
    """
    results, posts = [], []
    for board in boards:
        result = {
            "key": board["key"], "read": 0, "template_unknown": [], "date_unknown": 0, "test_data": 0, "unreadable": [],
            "test_data_failed": 0, "skipped": 0, "mirrors": 0, "test_period": 0, "before_start": 0, "notes": [],
        }
        results.append(result)
        posts += _read_board(board, Path(data_dir), start, result, "test-" if test_data else "")
    return results, posts


def _read_board(board, data_dir, start, result, pre):
    key, notes = board["key"], result["notes"]
    lists, test_raw = data_dir / f"{pre}lists" / key, data_dir / "test-raw" / key
    metas = {}
    for path in sorted((data_dir / f"{pre}raw" / key).glob("*/meta.json")):
        try:  # 사람이 고친 파일 하나 때문에 다른 글과 게시판을 멈추지 않는다(10/16 생활관 meta.json을 손으로 고쳤다).
            meta = json.loads(path.read_text(encoding="utf-8-sig"))  # 메모장이 붙이는 BOM도 읽는다
            if not _meta_ok(meta, path.parent.name, board["site"]):
                raise ValueError("meta.json 모양이 다르다")
            metas[path.parent] = meta
        except (OSError, ValueError, RecursionError) as e:  # RecursionError: 깊게 겹친 JSON
            # 시험 데이터에도 있는 글이면 글번호를 화면에 내지 않고 수만 센다(DEC-021). 고정인지 알 수 없어 화면에 남길
            # 글일 수 있으므로 실패로 알린다.
            if (test_raw / path.parent.name / "meta.json").exists():
                result["test_data_failed"] += 1
            else:
                result["unreadable"].append(f"{path.parent.name}({type(e).__name__})")
    if not metas:
        return []
    parse = ENGINES[board["engine"]].parse_detail
    pinned_nos, labels = _page1(board, lists, metas.values(), notes)
    posts, untitled = [], {}
    for folder, meta in metas.items():
        # 수집이 목록·RSS 날짜로 시험 데이터에 넣은 글이다. 상세 날짜가 다르거나 없어도 시험 데이터다(DEC-021).
        in_test = (test_raw / folder.name / "meta.json").exists()
        try:
            kind, post = _read_post(key, folder, meta, parse, pinned_nos, labels, start, in_test)
            stamp = _stamp(meta) if kind == "read" and not post["title"] else None
        except (OSError, KeyError, TypeError, ValueError) as e:  # detail.html을 못 열었거나 meta.json의 칸이 틀렸다.
            if in_test:  # 시험 데이터 글번호는 화면·기록에 내지 않고 수만 세어 실패로 알린다(DEC-021).
                result["test_data_failed"] += 1
            else:
                result["unreadable"].append(f"{folder.name}({type(e).__name__})")
            continue
        result[kind] += 1
        if kind in EXCLUDED and (data_dir / f"{pre}processed" / key / f"{folder.name}.json").exists():
            posts.append({"key": key, "folder": folder.name, "no": meta["no"], "excluded": EXCLUDED[kind]})
        if post is None:
            continue
        posts.append(post)
        if kind == "mirrors":
            continue
        result["date_unknown"] += post["posted"] is None
        result["test_data"] += post["test_data"]
        if post["template_unknown"] and post["test_data"]:
            # 글번호를 "템플릿을 고친다"와 함께 내면 사람이 시험 글을 연다(DEC-021). 수만 세어 실패로 알린다. 폴더를 지우라고도
            # 하지 않는다. 시험 데이터에 있는 글은 수집이 다시 받지 않아 공지가 사라진다.
            result["test_data_failed"] += 1
        elif post["template_unknown"]:
            result["template_unknown"].append(post["no"])
            if meta.get("final_url"):  # 원본을 다시 받지 않으므로(DEC-097) 템플릿을 고쳐도 풀리지 않는다.
                notes.append(
                    f"{post['no']}번은 다른 주소로 이동해 받은 원본이다. 다시 받으려면 그 글 폴더를 지운다(collect.md 8번). "
                    '다시 받아도 같은 화면이면 그 글의 meta.json에 "skipped"를 적어 건너뛴다'
                )
        if stamp:
            untitled[post["no"]] = stamp
    if untitled:
        titles = _list_titles(board, lists, untitled)
        for p in posts:
            if p["no"] in untitled:
                p["title"] = titles.get(p["no"])
    for p in posts:  # 목록·RSS에서 찾은 제목까지 정해진 뒤에 정한다.
        if not ("mirror_of" in p or "excluded" in p):  # 미러 글은 제목·라벨이 없고 본교 글이 대표다(6-4절).
            p["category"] = rule_category(board, p["label"], p["title"])
            p["info_location"] = _info_location(p, board["engine"])
            p.pop("inline_images", None)  # 정보 위치에만 쓰고 가공 결과(processed/)에는 남기지 않는다.
    return posts


def _info_location(post, engine):
    """정보가 어디 있는지(6-7절). programs는 '이미지만'·'첨부만'인 글에 "원문 확인 필요"를 단다(DEC-053).

    본문을 아예 못 읽은 글(가공의 ValueError 갈래라 본문이 None)은 '원문 확인 필요'다. 공백을 뺀 본문이 SHORT 이상이면
    '본문'이고, 짧으면 이미지(본문에 붙여 넣은 data: 이미지 포함) → 첨부(본문 링크의 board-v2 wfile 첨부 포함) → 링크 순으로
    처음 있는 곳이다. 받지 못하는 board-v2 wfile 이미지·첨부와 템플릿 모름 글의 이미지(포스터 받기가 받지 않는다)도 센다.
    이미지·첨부·링크가 없는 짧은 글은 첨부를 읽지 못하는 엔진(FILES_UNKNOWN)이나 템플릿 모름 글이면 첨부에 기댈 수 있어
    '첨부만'이고(10/18 사용자 정함), 아니면 정보가 그 짧은 본문에 있어 '본문'이다.
    """
    if post["body"] is None:
        return "원문 확인 필요"
    if len(re.sub(r"\s", "", post["body"])) >= SHORT:
        return "본문"
    if post["images"] or post.get("inline_images"):
        return "이미지만"
    # 가리기(P2)가 지운 주소 자리(None)도 센다. None은 wfile 첨부가 아니다.
    if post["files"] or any(u and u.split("://", 1)[-1].startswith(WFILE) for u in post["links"]):
        return "첨부만"
    if post["links"]:
        return "링크만"
    return "첨부만" if engine in FILES_UNKNOWN or post["template_unknown"] else "본문"


def _meta_ok(meta, folder, site):
    """사람이 고칠 수 있는 meta.json이 collect가 쓰는 모양인지 본다(10/16 생활관 meta.json을 손으로 고쳤다).

    글번호는 기록·화면에 글자로 쓰고, 폴더 이름과 맞아야 한다. 다른 글의 meta.json을 복사했거나 '../'가 든 글번호면 같은
    공지가 두 번 나오거나 가공 결과 경로가 폴더 밖이 된다. 글자 "false"는 참으로 읽혀 옛 일반글이 남는다. 원문 주소는 화면에
    나가므로 그 게시판 사이트의 https 주소여야 한다(계정 자리·포트 없이). 엔진이 정리한 주소는 ASCII이고 따옴표·꺾쇠·
    공백이 없다. 템플릿을 모르는 글은 엔진의 주소 검사를 거치지 않고 이 주소를 그대로 쓴다. 미러 글은 주소 없이 본교
    글번호만 있다.
    """
    if not (isinstance(meta, dict) and isinstance(meta.get("no"), str) and isinstance(meta.get("pinned"), bool)):
        return False
    if _folder(meta["no"]) != folder or not isinstance(meta.get("label"), str | None):
        return False
    try:  # 받은 시각은 게시일 상한과 제목 찾기에 쓴다. 앞 10자만 맞고 시각이 틀린 값도 여기서 거른다.
        datetime.fromisoformat(meta.get("fetched_at"))
    except (TypeError, ValueError):
        return False
    url, mirror = meta.get("url"), meta.get("mirror_of")
    if mirror is not None:
        return url is None and isinstance(mirror, str) and POST_NO.fullmatch(mirror) is not None
    if not isinstance(url, str) or not url.isascii() or any(c.isspace() or c in "\"'<>\\`" for c in url):
        return False
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.netloc == site


def _read_post(key, folder, meta, parse, pinned_nos, labels, start, in_test):
    """글 하나를 읽어 (결과에서 셀 칸 이름, 넘길 글 또는 None)을 돌려준다. in_test는 test-raw/에도 있는 글인지다.

    detail.html을 못 열면 OSError, meta.json의 칸이 빠졌거나 모양이 틀리면 KeyError·TypeError·ValueError를 낸다.
    결과를 고치기 전에 내므로, 부르는 쪽은 그 글을 읽지 못한 원본으로만 센다.
    """
    no = meta["no"]  # 폴더 이름은 rise 글번호의 대문자를 바꾼 것이라 쓰지 않는다.
    if "skipped" in meta:  # 요청하지 않는 주소라 상세가 없다.
        return "skipped", None
    pinned = meta["pinned"] if pinned_nos is None else no in pinned_nos
    # 시험 데이터에도 있는 일반글은 상세를 읽기 전에 센다. 시험 데이터를 받은 뒤 끌어올려져 평소 수집이 받은 글은 지금 목록에
    # 걸린 공지라 남긴다. 날짜 칸이 깨져 끌어올린 글인지 모르면 부르는 쪽이 글번호 없이 실패로 센다(DEC-021).
    if in_test and not pinned and not _listed_since(meta, start):
        return "test_period", None
    if meta.get("mirror_of"):
        # 본교 글이 고정이 풀린 시험 기간 글이거나 시작일 전 글이면 빠진다. 그 미러를 넘기면 적재가 본교 글을 못 찾았다는
        # 메모를 실행마다 남기고, 시험 기간이면 그 메모에 시험 글번호가 나온다(DEC-021).
        day = None if pinned or start is None else _posted(None, meta)  # 시험 데이터 가공은 거르지 않는다
        if _in_test_period(day):
            return "test_period", None
        if day and day < start:
            return "before_start", None
        return "mirrors", {"key": key, "folder": folder.name, "no": no, "mirror_of": meta["mirror_of"]}
    try:
        html = (folder / "detail.html").read_bytes()
    except OSError as error:
        # 읽지 못한 원본으로 알리면 글번호가 화면에 나온다. 시험 기간 글이면 수만 센다(DEC-021). 남길 글이었으면 실패로 센다.
        # 날짜 칸까지 깨져 시험 기간 글인지 모르면 글번호를 내지 않는 쪽으로 실패로 센다.
        try:
            if not (in_test or _in_test_period(_posted(None, meta))):
                raise error
            return ("test_data_failed" if pinned or _listed_since(meta, start) else "test_period"), None
        except (KeyError, TypeError, ValueError):
            return "test_data_failed", None
    try:
        post = parse(html, meta["url"])
        post.setdefault("template_unknown", False)
    except ValueError:
        # 엔진이 읽지 못한 원본이다(글 주소가 아니거나 cms 미러 글). 처음 보는 템플릿은 엔진이 본문 영역을 통째로 읽어
        # template_unknown을 붙여 돌려준다(collect.md 9번). 어느 쪽이든 멈추지 않고 이어 간다(6-1절).
        post = {
            "title": None, "posted": None, "dept": None, "label": None, "body": None,
            "images": [], "files": [], "links": [], "url": meta["url"], "template_unknown": True,
        }
    posted = _posted(post["posted"], meta)
    test = in_test or _in_test_period(posted)
    # 수집이 목록·RSS 날짜(시작일 뒤)를 보고 받은 글(끌어올린 글)은 상세에 처음 작성일이 보여도 섞인 옛 글이 아니다. 지금
    # 목록에 걸린 공지라 고정글처럼 남긴다(ETL-084). 시험 기간 글이면 test_data 표시를 붙인다. 목록 날짜는 빼는지 정할 때만
    # 읽는다. 손으로 잘못 고친 칸이면 시험 글은 글번호 없이 실패로 세고, 다른 글은 읽지 못한 원본으로 알린다.
    try:
        kept = pinned or ((test or (posted is not None and posted < start)) and _listed_since(meta, start))
    except (KeyError, TypeError, ValueError):
        if test:
            return "test_data_failed", None
        raise
    # 뺀 글은 처음 보는 템플릿이어도 알리지 않는다. 시험 기간 글번호를 보고 사람이 그 글을 열지 않게 한다(DEC-021).
    if test and not kept:
        return "test_period", None
    if not kept and posted and posted < start:
        return "before_start", None
    label = labels.get(no) or meta.get("label") or post["label"]
    names = meta.get("ocr_names")  # 손으로 고쳐 모양이 다르면 버린다(글은 읽는다)
    post.update(
        key=key, folder=folder.name, no=no, posted=posted, pinned=pinned, test_data=test, label=label,
        ocr=ocr_texts(folder, meta), ocr_names=[n for n in names if isinstance(n, str)] if isinstance(names, list) else [],
    )
    return "read", post


def ocr_texts(folder, meta):
    """meta.json "files" 순서대로, 포스터 글자 읽기(P8)가 쓴 줄(text)의 files/<text> 글자 목록. 글자 파일을 읽지 못하거나
    files/ 밖을 가리키는 이름(손으로 고친 meta.json)이면 ""이다. files 모양이 다르면 빈 목록이다(글은 읽는다)."""
    return [_text(folder / "files", e["text"]) for e in _files_list(meta) or [] if isinstance(e.get("text"), str)]


def _text(folder, name):
    try:
        return (folder / name).read_text(encoding="utf-8", errors="replace") if Path(name).name == name else ""
    except OSError:  # UTF-8이 아닌 글자는 깨진 글자로 읽는다(비우면 다시 쓸 때 원래 글자를 잃는다)
        return ""


def _page1(board, lists, metas, notes):
    """가장 최근 목록 1쪽에서 (고정글 번호 집합, 글번호 → 분류 라벨)을 읽는다(4-1절). 1쪽의 고정글이 아니면 고정이 아니다.

    1쪽 원본이 없거나 열거나 읽지 못하면 집합 자리가 None이고, 부르는 쪽은 meta.json 값을 쓴다. 1쪽의 고정글이 0건인데
    meta.json에는 고정글이 있어도 None이다. 목록 모양이 바뀌어 고정 상자를 못 읽었을 수 있다(collect.md 첫 수집 뒤 확인 (2)).
    """
    page = max(lists.glob("*-p1.html"), default=None)  # 이름이 받은 시각으로 시작한다.
    if page is None:
        notes.append("목록 1쪽 원본이 없어 고정 여부와 분류 라벨은 meta.json 값을 쓴다")
        return None, {}
    try:
        found = ENGINES[board["engine"]].parse_list(page.read_bytes(), board["list_url"])
    except (OSError, ValueError):  # 오류 글에는 목록 링크 원문(mailto: 메일 주소 등)이 들어갈 수 있어 기록에 넣지 않는다.
        notes.append(f"{page.name}을 읽지 못해 고정 여부와 분류 라벨은 meta.json 값을 쓴다. 목록 모양이 바뀌었는지 본다")
        return None, {}
    pinned, labels = set(), {}
    for p in found:  # 본교는 같은 글이 고정 행과 일반 행에 함께 나오고, 분류는 일반 행에만 있다.
        if p["pinned"]:
            pinned.add(p["no"])
        labels[p["no"]] = labels.get(p["no"]) or p["label"]
    if not pinned and any(m.get("pinned") is True for m in metas):
        notes.append(f"{page.name}에 고정글이 없는데 meta.json에는 있어 고정 여부는 meta.json 값을 쓴다. 목록 모양이 바뀌었는지 본다")
        return None, labels
    return pinned, labels


def _list_titles(board, lists, untitled):
    """상세에서 제목을 읽지 못한 글의 제목을 저장된 RSS·목록 원본에서 찾는다. untitled는 {글번호: 받은 시각}이다.

    RSS를 목록보다 먼저 본다. RSS 제목은 '...'로 잘리기도 하고(boardv2.py), 목록 제목은 원문이 '<'를 이스케이프하지 않으면
    잘린다(collect.md 11번 리뷰). 같은 종류에서는 그 글을 받은 실행의 원본부터 거꾸로 보고, 없으면 그 뒤 원본을 차례로 본다.
    받은 실행의 목록에는 그 글이 있으므로 목록 원본이 하루 4번씩 쌓여도 보통 한두 개만 읽는다.
    """
    parse_list = ENGINES[board["engine"]].parse_list
    kinds = [
        (sorted(lists.glob("*-rss.xml")), lambda b: boardv2.parse_rss(b, board["list_url"] + "rss")),  # board-v2에만 있다.
        (sorted(lists.glob("*-p*.html")), lambda b: parse_list(b, board["list_url"])),  # 2쪽부터의 글 주소도 1쪽 주소로 풀린다.
    ]
    seen = {}  # 원본 → {글번호: 제목}. 같은 원본은 한 번만 읽는다.

    def titles_in(path, read):
        if path not in seen:
            try:
                seen[path] = {p["no"]: p["title"] for p in read(path.read_bytes()) if p["title"]}
            except (OSError, ValueError):  # 열 수 없거나 모양이 다른 원본은 넘어간다.
                seen[path] = {}
        return seen[path]

    titles = {}
    for no, stamp in untitled.items():
        for files, read in kinds:
            before = [f for f in files if f.name[:15] <= stamp]  # 이름이 받은 시각(20261016-120000)으로 시작한다.
            for path in [*reversed(before), *files[len(before):]]:
                if title := titles_in(path, read).get(no):
                    titles[no] = title
                    break
            if no in titles:
                break
    return titles


def _stamp(meta):
    """받은 시각을 목록 원본 이름의 앞부분 모양(20261016-120000)으로 바꾼다."""
    return datetime.fromisoformat(meta["fetched_at"]).strftime("%Y%m%d-%H%M%S")


def _posted(detail, meta):
    """게시일. 상세 → RSS(한국 시간) → 목록 날짜 순으로, 2000-01-01부터 받은 날 사이인 첫 값이다.

    0001-01-01이나 9999-12-31처럼 잘못 쓴 날짜는 모름으로 본다. 받은 날보다 늦게 게시된 글은 없다. 다 모르면 None.
    앞에서 정해지면 뒤 칸은 읽지 않는다. 그래서 손으로 잘못 고친 목록 날짜가 있어도 상세 날짜가 있으면 읽힌다.
    """
    fetched = date.fromisoformat(meta["fetched_at"][:10])
    for d in _dates(detail, meta):
        if date(2000, 1, 1) <= d <= fetched:
            return d
    return None


def _dates(detail, meta):
    if detail:
        # 날짜+시각이면 날짜만 쓴다. date와 datetime을 비교하면 TypeError가 나서 모든 글이 읽지 못한 원본이 된다.
        yield detail.date() if isinstance(detail, datetime) else detail
    if meta.get("rss_posted"):
        yield date.fromisoformat(meta["rss_posted"][:10])
    if meta.get("list_date"):
        yield date.fromisoformat(meta["list_date"])


def _listed_since(meta, start):
    """수집이 목록·RSS 날짜로 시작일 뒤 글이라 보고 받은 글(끌어올린 글)인가. 날짜 칸이 깨졌으면 ValueError 등을 낸다.

    모른다고 보고 빼면 지금 목록에 걸린 공지가 조용히 숨으므로, 부르는 쪽이 실패로 알린다. start가 None이면(시험 데이터
    가공) 거르지 않으므로 참이다.
    """
    if start is None:
        return True
    listed = _posted(None, meta)
    return listed is not None and listed >= start


def _in_test_period(posted):
    return posted is not None and TEST_DATA[0] <= posted <= TEST_DATA[1]
