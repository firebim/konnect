"""개인정보 가리기(collect 명세 5, 6-2절, 작업 목록 collect-process.md P2).

읽은 글의 제목·작성 부서·분류 라벨·본문·첨부 파일명에서 전화·이메일·이름을 `[전화]`·`[이메일]`·`[이름]`으로 바꾸고,
링크·이미지·첨부 주소에 개인정보가 있으면 뺀다. 가린 결과만 `processed/<key>/<글 폴더>.json`에 쓴다.
이름 목록은 원본 HTML의 작성자·담당자 칸에서 모아 원본 폴더의 `state/names.txt`에만 둔다. 저장소·로그·실행 기록에는
이름을 남기지 않는다. 찾기는 가리기용 사본(보이지 않는 글자를 지우고 NFKC를 한 것)에서 하고, 바꾸기는 원문의 같은
자리에서 한다. 원문에 NFKC를 하면 '㈜'가 '(주)'로 바뀐다.
"""

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from bs4 import BeautifulSoup

from konnect.crawler.collect import check_data_dir
from konnect.crawler.engines.common import clean

NAMES_FILE = "names.txt"
# NFKC가 지우지 못하는 빈칸 모양 글자: 결합 문자 U+034F, 한글 채움 문자(U+115F, U+1160, U+3164, U+FFA0), 점자 빈칸 U+2800
BLANKS = "\u034f\u115f\u1160\u2800\u3164\uffa0"
SEP = r"[-\u2010-\u2015\u2212. ]{0,3}"  # 번호 사이 글자. NFKC는 비분리 하이픈 U+2011을 U+2010으로 바꾼다.
NUMBER = (
    rf"(?:\+82{SEP}0?[0-9]{{1,2}}|\(0[0-9]{{1,2}}\)|0[0-9]{{1,2}}){SEP}[0-9]{{3,4}}{SEP}[0-9]{{4}}"  # 02-000-0000, (02)…
    rf"|910{SEP}[0-9]{{4}}|(?:내선|☎) ?[0-9]{{3,4}}"
)
EXT = r"(?: ?~ ?[0-9]{1,4}| ?[,/] ?[0-9]{4})*"  # 번호 뒤 내선: ~3, 0000
PHONE = re.compile(rf"(?<![0-9])(?:{NUMBER}){EXT}(?![0-9])")
URL_PHONE = re.compile(rf"(?<![0-9A-Za-z])(?:{NUMBER})(?![0-9A-Za-z])")  # 주소의 영숫자 id 속 숫자는 번호로 보지 않는다
# 앞 글자를 보는 것은 긴 영숫자 덩어리에서 시작 자리마다 끝까지 훑지 않게 하려는 것이다.
EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+ ?@ ?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# "담당·문의" 줄(ETL-072): 이름 목록에 없는 이름도 가린다. 이름 뒤에는 직함, 괄호, 쉼표, 번호, 연락 칸 이름이 온다.
CONTACT = re.compile(r"(?:담당(?:자|교수|조교)?|문의처?|연락처|작성자)(?![가-힣])([^\n]*)")
WORD = re.compile(r"(?<![가-힣])[가-힣]{2,4}(?![가-힣])")
TITLES = "선생님|교수님|교수|조교|주무관|팀장|과장|실장|선생|연구원|간사|님"
AFTER = re.compile(rf" ?(?:{TITLES})? ?(?:[(\[,/|☎0-9]|전화|연락처|내선|이메일|메일|tel|e-?mail|fax|팩스)", re.I)
END = re.compile(rf" ?(?:{TITLES})? ?$", re.M)
NOT_NAMES = {
    *TITLES.split("|"), "담당", "담당자", "담당부서", "문의", "문의처", "연락처", "작성자", "관리자", "운영자", "글쓴이",
    "전화", "이메일", "메일", "내선", "번호", "부서",
}
# 이름이 아닌 끝: 부서·기관(교학팀, 국제처, 행정실, 사업단 …)과 맺음말(바랍니다, 주세요 …)
NOT_NAME_ENDS = ("팀", "처", "실", "단", "센터", "과", "부", "학교", "대학", "니다", "세요", "시오", "바람")
# 상세 머리의 작성자·담당자 칸과, 그 칸 글이 시작하는 글자(docs/recon/detail-structure.md 2절).
# board-v2는 상세 읽기(collect.md 9·10번) 뒤에 붙인다.
WRITERS = {
    "syworks": ("div.view_top div.board_etc > span", "담당자"),  # "담당자 <이름> ☎ <전화>"
    "kmucms": ("li.b-writer-box span", ""),  # 이름, "관리자", 부서명이 섞여 있다
    "lincrise": (".tit_wrap .name > span:first-child", ""),  # 표본은 모두 "관리자"
}


def write_processed(boards, data_dir, posts):
    """process가 읽은 글(posts)을 가려 processed/<key>/<글 폴더>.json에 쓴다.

    원본 폴더가 저장소 안이거나 OneDrive면 받기와 같은 검사(check_data_dir)가 StopCrawl을 내고 아무것도 쓰지 않는다.
    이름 목록은 boards의 원본 머리 칸에서 모아 state/names.txt에 더한 뒤 쓴다. 사람이 넣은 줄도 남긴다.
    """
    data_dir = Path(data_dir)
    check_data_dir(data_dir)
    names = _names(boards, data_dir)
    for post in posts:
        path = data_dir / "processed" / post["key"] / f"{post['folder']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(mask_post(post, names), ensure_ascii=False, indent=2, default=str)  # 게시일은 YYYY-MM-DD
        path.write_text(text, encoding="utf-8")


def mask_post(post, names):
    """읽은 글 하나를 가린 새 dict. 첨부는 이름을 가려 남기고, 주소에 개인정보가 있으면 주소만 None으로 둔다.

    첨부가 있다는 사실은 정보 위치(P3)에 쓴다. 링크·이미지는 주소뿐이라 뺀다. 미러 글은 글이 없어 그대로 돌려준다.
    """
    if "mirror_of" in post:
        return post
    rx = _name_re(names)
    return {
        **post,
        **{k: _mask(post[k], rx) for k in ("title", "dept", "label", "body")},
        "files": [{**f, "name": _mask(f["name"], rx), "url": None if _url_hit(f["url"], rx) else f["url"]}
                  for f in post["files"]],
        "images": [u for u in post["images"] if not _url_hit(u, rx)],
        "links": [u for u in post["links"] if not _url_hit(u, rx)],
    }


def mask_text(text, names):
    """text의 전화·이메일·이름(names의 이름과 "담당·문의" 줄의 이름)을 가린다. 나머지 원문은 그대로 둔다."""
    return _mask(text, _name_re(names))


def url_ok(url, names):
    """주소 전체(호스트, 계정 자리, 경로, 조건 칸)에 전화·이메일·이름이 없으면 True. 학교 주소도 검사한다."""
    return not _url_hit(url, _name_re(names))


def _mask(text, rx):
    if not text:
        return text
    plain, where = _plain(text)
    spots = [(m.start(), m.end(), "[전화]") for m in PHONE.finditer(plain)]
    spots += [(m.start(), m.end(), "[이메일]") for m in EMAIL.finditer(plain)]
    spots += [(m.start(), m.end(), "[이름]") for m in rx.finditer(plain)] if rx else []
    for line in CONTACT.finditer(plain):
        words = [w for w in WORD.finditer(plain, *line.span(1)) if _name_like(w[0])]
        spots += [
            (w.start(), w.end(), "[이름]") for i, w in enumerate(words)
            # 줄 끝 낱말은 "담당: 김가명"처럼 쌍점 뒤 첫 낱말만 이름으로 본다. 제목 "… 문의 안내"를 가리지 않는다.
            if AFTER.match(plain, w.end())
            or (i == 0 and ":" in plain[line.start(1):w.start()] and END.match(plain, w.end()))
        ]
    out, last = [], 0
    for a, b, label in sorted(spots):  # 겹치는 자리는 앞 자리에 합친다.
        start, end = where[a][0], where[b - 1][1]
        if start >= last:
            out += [text[last:start], label]
        last = max(last, end)
    return "".join(out) + text[last:]


def _url_hit(url, rx):
    """주소에 개인정보가 있는가. %xx를 바뀌지 않을 때까지(5번까지) 푼다. 원문 링크에 %40(@), 두 번 바꾼 %2540이 있다.

    옛 한국어 사이트의 EUC-KR %xx도 푼다. 브라우저처럼 줄바꿈·탭은 뗀다.
    """
    for encoding in ("utf-8", "cp949"):
        text = url
        for _ in range(5):
            text, before = unquote(text, encoding=encoding), text
            if text == before:
                break
        plain = _plain(text)[0].replace("\n", "")
        if URL_PHONE.search(plain) or EMAIL.search(plain) or (rx and rx.search(plain)):
            return True
    return False


def _plain(text):
    """(가리기용 사본, 사본 글자마다 원문의 (시작, 끝) 자리).

    글자 묶음(바탕 글자와 뒤에 붙는 결합 글자·한글 중성·종성 자모)마다 NFKC를 해서, 자모를 풀어 쓴 이름(NFD)도 모아
    읽는다. 서식·제어 글자(Cc·Cf, 줄바꿈은 둔다)와 빈칸 모양 글자·변형 선택자는 빈칸으로 바꾸지 않고 지운다.
    빈칸으로 바꾸면 '홍<U+200B>길동'이 '홍 길동'이 되어 이름 목록과 맞지 않는다.
    """
    plain, where, start = [], [], 0
    for end in range(1, len(text) + 1):
        if end < len(text) and _joins(text[end]):
            continue
        for c in unicodedata.normalize("NFKC", text[start:end]):
            if not _hidden(c):
                plain.append(c)
                where.append((start, end))
        start = end
    return "".join(plain), where


def _joins(c):
    return unicodedata.combining(c) or "\u1160" <= c <= "\u11ff" or "\ud7b0" <= c <= "\ud7ff"


def _hidden(c):
    return (
        c in BLANKS or "\ufe00" <= c <= "\ufe0f" or "\U000e0100" <= c <= "\U000e01ef"
        or (c != "\n" and unicodedata.category(c) in ("Cc", "Cf"))
    )


def _name_like(word):
    return re.fullmatch("[가-힣]{2,4}", word) and word not in NOT_NAMES and not word.endswith(NOT_NAME_ENDS)


def _name_re(names):
    return re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True)))) if names else None


def _names(boards, data_dir):
    """state/names.txt의 이름에 boards 원본 머리 칸의 이름을 더해 쓰고, 가리기에 쓸 이름(두 글자 이상) 집합을 돌려준다.

    시험 데이터를 가공할 때(작업 목록 P7)는 test-raw/의 머리 칸에서도 모은다. 이름 목록을 읽지 못하면(사람이 다른
    인코딩으로 저장 등) 오류를 내서 이름을 덜 가린 채 쓰지 않게 한다. 쓰다 끊겨도 목록이 비지 않게 바꿔 끼운다.
    """
    path = data_dir / "state" / NAMES_FILE
    try:
        names = set(path.read_text(encoding="utf-8-sig").splitlines())  # 메모장이 붙이는 BOM도 읽는다
    except FileNotFoundError:
        names = set()
    for board in boards:
        if board["engine"] not in WRITERS:
            continue
        css, starts = WRITERS[board["engine"]]
        for page in sorted((data_dir / "raw" / board["key"]).glob("*/detail.html")):
            try:
                tags = BeautifulSoup(page.read_bytes(), "html.parser").select(css)
            except OSError:  # 읽기(process)가 읽지 못한 원본으로 알린다.
                continue
            for text in (clean(t.get_text()) for t in tags):
                if text.startswith(starts):
                    names.update(w for w in re.findall("[가-힣]+", _plain(text)[0]) if _name_like(w))
    names = {n.strip() for n in names} - {""}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(NAMES_FILE + ".tmp")
    tmp.write_text("".join(f"{n}\n" for n in sorted(names)), encoding="utf-8")
    tmp.replace(path)
    return {p for p in (_plain(n)[0] for n in names) if len(p) >= 2}  # 한 글자는 모든 글을 지운다.
