"""개인정보 가리기(collect 명세 5, 6-2절, 작업 목록 collect-process.md P2).

읽은 글의 제목·작성 부서·분류 라벨·본문·첨부 파일명에서 전화·이메일·이름을 `[전화]`·`[이메일]`·`[이름]`으로 바꾸고,
링크·이미지·첨부 주소에 개인정보가 있으면 그 주소를 None으로 바꾼다. 가린 결과만 `processed/<key>/<글 폴더>.json`에 쓴다.
이름은 두 곳에서 얻는다. 원본 HTML의 작성자·담당자 칸에서 모은 이름 목록(원본 폴더의 `state/names.txt`에만 둔다)과,
글마다 "담당·문의" 줄과 연락처가 있는 줄에서 찾은 이름이다. 찾은 이름은 찾은 자리에서 가리고, 강한 근거로 찾은 이름은
그 글의 모든 칸에서도 가린다.
저장소·로그·실행 기록에는 이름을 남기지 않는다. 찾기는 가리기용 사본(보이지 않는 글자를 지우고 NFKC를 한 것)에서
하고, 바꾸기는 원문의 같은 자리에서 한다. 원문에 NFKC를 하면 '㈜'가 '(주)'로 바뀐다.
"""

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from bs4 import BeautifulSoup

from konnect.crawler.boards import load_boards
from konnect.crawler.collect import check_data_dir
from konnect.crawler.engines.common import clean
from konnect.crawler.fetch import StopCrawl

NAMES_FILE = "names.txt"
# NFKC가 지우지 못하는 빈칸 모양 글자: 결합 문자 U+034F, 한글 채움 문자(U+115F, U+1160, U+3164, U+FFA0), 점자 빈칸 U+2800
BLANKS = "\u034f\u115f\u1160\u2800\u3164\uffa0"

# 전화. 번호 사이 글자는 하이픈 모양(NFKC는 비분리 하이픈 U+2011을 U+2010으로 바꾼다), 점, 가운뎃점(NFKC는
# 한글 아래아 U+318D를 U+119E로 바꾼다), 빈칸이다.
SEP = r"[-\u2010-\u2015\u2212.\u00b7\u119e\u30fb ]{0,3}"
AREA = rf"\+82{SEP}0?[0-9]{{1,2}}|\(?0[0-9]{{1,2}}\)|0[0-9]{{1,2}}"  # 02, (02), 02), +82-2
NUMBER = rf"(?:{AREA}){SEP}[0-9]{{3,4}}{SEP}[0-9]{{4}}|910{SEP}[0-9]{{4}}|(?:내선(?:번호)?|☎) ?:? ?[0-9]{{3,4}}"
NOT_DATE = r"(?![0-9]|[년월일]|[-./~:][0-9])"  # 뒤가 날짜(2026년, 2026.10.5)인 숫자는 내선이 아니다
NOT_YEAR = r"(?!(?:19|20)[0-9]{2})"  # 연도(2026. 10. 5.(일), 2026학년도, 2026 하반기)는 내선이 아니다
EXT = rf"(?: ?~ ?[0-9]{{1,4}}{NOT_DATE}| ?[,/] ?{NOT_YEAR}[0-9]{{4}}{NOT_DATE})*"  # 번호 뒤 내선: ~3, 0000
PHONE = re.compile(rf"(?<![0-9])(?:{NUMBER}){EXT}(?![0-9])")
# 괄호 라벨이 붙은 내선: 0000(국가), 0000 (논문), 0000(근로,대출). 라벨은 남긴다. 라벨이 방·건물·금액·인원(대강당, 본관,
# 세미나실, 만원)이면 내선이 아니다. 그룹 1은 괄호까지다(이어진 내선을 볼 때 쓴다).
LABELED = re.compile(
    rf"(?<![0-9]){NOT_YEAR}[0-9]{{4}}(?= ?(\([가-힣]{{2,8}}(?:[,/ ][가-힣]{{2,8}})*(?<![실관홀호층원명])(?<!강당)\)))"
)
GAP = re.compile(r"\s*[,/]?\s*")  # 이어진 라벨 내선 사이: 0000 (논문) / 0000 (수업)
URL_PHONE = re.compile(rf"(?<![0-9A-Za-z])(?:{NUMBER})(?![0-9A-Za-z])")  # 주소의 영숫자 id 속 숫자는 번호로 보지 않는다
# 앞 글자를 보는 것은 긴 영숫자 덩어리에서 시작 자리마다 끝까지 훑지 않게 하려는 것이다.
EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+ ?@ ?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")

# "담당·문의" 줄(ETL-072)
KEYWORD = re.compile(
    r"(?:담당(?:자|직원|교수|조교|교직원)?|문의(?:처|사항|전화|하실 ?곳|할 ?곳)?|연락처?|작성자|글쓴이|등록자|게시자)"
    r"(?:은|는|이)?(?![가-힣])"
)
WRITER_WORDS = ("작성자", "글쓴이", "등록자", "게시자")  # 바로 뒤 낱말은 강한 근거다
TITLES = (
    "선생님|교수님|연구교수|교수|조교|주무관|팀장|과장|실장|차장|부장|계장|주임|대리|직원|강사|박사|대표|매니저|행정원|"
    "선생|연구원|간사|님|씨"
)
PARTICLES = "께서|께|에게|은|는|이|의"
TITLE_SET = frozenset(TITLES.split("|"))
TO_PERSON = TITLE_SET | {"께서", "께", "에게"}  # 붙여 쓰면 강한 근거인 끝(김가명님께, 김가명에게)
LONG_TITLES = tuple(t for t in TITLE_SET if len(t) > 1)
RUN = re.compile(r"(?<![0-9가-힣])[가-힣]+")  # 숫자에 붙은 낱말(5일까지)은 이름이 아니다
LONG_RUN = 12  # 이보다 긴 한글 덩어리는 이름 후보가 아니다. 직함을 하나씩 떼는 시간이 길이의 제곱으로 는다.
STRIP = re.compile(rf"(?:{TITLES}|{PARTICLES})$")  # 붙여 쓴 직함·조사(김가명조교, 김가명님께)
TITLE_END = re.compile(rf"(?:{TITLES})$")
LEAD = rf" ?(?:(?:{TITLES})(?:{PARTICLES})?)? ?"  # 떨어져 쓴 직함(김가명 선생님께)
AFTER_TITLE = re.compile(LEAD)
LINK = re.compile(rf"{LEAD}(?:[,/\u00b7\u119e\u30fb]|및|또는|혹은|과|와) ?")  # 이름을 잇는 글자(김가명, 이가명)
LINK_WORDS = frozenset(("또는", "혹은"))
EOL = re.compile(rf"{LEAD}(?:\([^()]*\) ?)?$")  # 이름 뒤 괄호(교학팀, 02-…)까지는 줄 끝으로 본다
COLON = re.compile(" ?:")
CONTACT_WORD = re.compile(r"☎|전화|연락처|내선|이메일|메일|tel|e-?mail|fax|팩스", re.I)
HANGUL = re.compile("[가-힣]")
# 흔한 성씨(상위 30개쯤). 쌍점 없는 칸에서 연락처 앞 낱말은 이것으로 시작할 때만 이름이다(10/18 사용자 정함 (나)).
SURNAMES = frozenset("김이박최정강조윤장임한오서신권황안송전홍유류고문양손배백허남심노")
MAX_FOUND = 200  # 한 글에서 강한 근거로 찾은 이름이 이보다 많으면 정규식이 커져 느려지므로 찾은 자리만 가린다.
CELL_TAIL = re.compile(rf"(?: ?(?:\([^()]*\)|(?:{TITLES})))+$")  # 작성자 칸 끝의 직함·괄호(홍길동 교수, 김가명(교학팀))

# 이름이 아닌 낱말. 실명이 아니라 저장소에 둔다. 이름 목록을 모을 때와 쓸 때, 줄 규칙에서 모두 뺀다.
ORG_WORDS = frozenset(
    "대학원 학생회 총학생회 도서관 박물관 연구소 위원회 산학협력 학생지원 교학 행정실 사무실 교무실 연구실 사무국 "
    "본관 별관 학생처 교학처 행정 학사 교무 장학 취업 국제 입학 홍보 기획 총무 전산".split()
)
NOT_NAMES = ORG_WORDS | TITLE_SET | frozenset(
    "학생 관리자 운영자 담당 담당자 담당부서 담당직원 문의 문의처 연락 연락처 작성자 글쓴이 등록자 게시자 "
    "전화 이메일 메일 내선 번호 부서 팩스 대표번호 대표전화 휴대폰 핸드폰 재학생 졸업생 교직원 신입생 학부생 대학원생 "
    "동문 고객 회원 선배 후배 여러분 지도 담임 전공 상담 안내 변경 확인 업무 사항 환영 요망 필수 참고 신청 접수 "
    "제출 방법 바람 부탁 가능 예정 공지 일정 결과 발표 모집 선발 대상 기간 장소 시간 내용 홈페이지 게시판 평일 "
    "주말 오전 오후 이상 이하 이내 이후 이전 미만 초과 기타 교육 마감 미정 기재 "
    # 전화 앞에 자주 오는 행사·돈 낱말("특강 (02-…)"), 표 머리글("글쓴이 | 작성일"), 서류
    "특강 행사 강연 강의 세미나 설명회 대회 축제 공모전 캠프 장학금 등록금 지원금 장학생 사업 과제 "
    "작성일 등록일 게시일 날짜 제목 조회 조회수 첨부 신청서 지원서 서류 양식".split()
)
# 이름이 아닌 끝: 부서·기관·직위(교학팀, 국제처, 사업단, 학과장 …), 번호·파일 낱말(내선번호, 한글파일)과
# 맺음말·이음말(바랍니다, 주세요, 작성하여 …)
NAME_ENDS = ("팀", "처", "단", "센터", "과", "부", "학교", "대학", "장", "담당", "번호", "파일")
ENDINGS = ("니다", "세요", "시오", "바람", "하여", "하고", "해서", "하면", "으로", "에서", "까지", "부터")
# 상세 머리의 작성자·담당자 칸과 칸 이름(docs/recon/detail-structure.md 2절). 칸 이름이 있는 칸(본교 담당자)에는 사람
# 이름만 들어간다. 없는 칸(cms·linc/rise·board-v2 작성자)에는 부서명·"관리자"가 섞여 있어, 끝의 직함·괄호를 뗀 칸 글
# 전체가 이름 같은 한 낱말일 때만 받는다. 상세 읽기가 있는 엔진은 모두 여기에 있어야 한다(시험이 지킨다).
WRITERS = {
    "syworks": ("div.view_top div.board_etc > span", "담당자"),  # "담당자 <이름> ☎ <전화>"
    "kmucms": ("li.b-writer-box span", None),
    "lincrise": (".tit_wrap .name > span:first-child", None),  # 표본은 모두 "관리자"
    # board-v2 상세(2-2절): A·D형 "작성자" 옆 span, B형 머리 표 "작성자" 옆 칸, C형 .view-info 첫 칸, E형 "작성자" 옆 p.
    # 엔진(parse_detail)은 작성자 칸을 읽지 않으므로 형을 가르지 않고 다섯 형의 칸을 한 번에 찾는다.
    "boardv2": (
        ":is(ul.view-info, .view-head) li > strong:-soup-contains('작성자') + span, "
        "table.article-info-type th:-soup-contains('작성자') + td, "
        ".view-header .view-info > span:first-child, "
        ".board-info li > p.board-info-name:-soup-contains('작성자') + p",
        None,
    ),
}


def write_processed(data_dir, posts):
    """process가 읽은 글(posts)을 가려 processed/<key>/<글 폴더>.json에 쓰고, 실행 기록에 남길 수를 돌려준다.

    돌려주는 값은 {"names_added": 이름 목록에 새로 더한 이름 수, "posts_with_many_names": 찾은 이름이 MAX_FOUND개를 넘어
    찾은 자리만 가린 글 수}다. 실행 기록에는 이름을 쓰지 않는다. 원본 폴더가 저장소 안이거나 OneDrive면 받기와 같은
    검사(check_data_dir)가 StopCrawl을 내고 아무것도 쓰지 않는다. 이름 목록을 UTF-8로 읽지 못해도 StopCrawl이다.
    """
    data_dir = Path(data_dir)
    check_data_dir(data_dir)
    names, added = _names(data_dir)
    many = 0
    for post in posts:
        masked, too_many = _mask_post(post, names)
        many += too_many
        text = json.dumps(masked, ensure_ascii=False, indent=2, default=str)  # 게시일은 YYYY-MM-DD
        _swap_in(data_dir / "processed" / post["key"] / f"{post['folder']}.json", text)
    return {"names_added": added, "posts_with_many_names": many}


def mask_post(post, names):
    """읽은 글 하나를 가린 새 dict. 미러 글은 글이 없어 그대로 돌려준다.

    칸마다 줄 규칙으로 찾은 이름은 그 자리에서 가린다. 강한 근거로 찾은 이름은 이름 목록에 더해 정규식을 한 번 만들고,
    모든 칸과 주소 검사에 같이 쓴다. 주소에 개인정보가 있으면 첨부·이미지·링크 모두 자리를 남기고 주소만 None으로 둔다.
    정보 위치(P3)가 첨부·이미지·링크 수를 센다.
    """
    return _mask_post(post, names)[0]


def _mask_post(post, names):
    """(가린 글, 강한 근거 이름이 너무 많아 찾은 자리만 가렸는지)."""
    if "mirror_of" in post:
        return post, False
    keys = ("title", "dept", "label", "body")
    found = {k: _contact_names(post[k], k == "body") for k in keys}
    in_files = [_contact_names(f["name"], False) for f in post["files"]]
    rx, many = _post_re(names, [*found.values(), *in_files])

    def checked(url):
        return None if _url_hit(url, rx) else url

    return {
        **post,
        **{k: _mask(post[k], rx, found[k]) for k in keys},
        "files": [
            {**f, "name": _mask(f["name"], rx, spots), "url": checked(f["url"])}
            for f, spots in zip(post["files"], in_files)
        ],
        "images": [checked(u) for u in post["images"]],
        "links": [checked(u) for u in post["links"]],
    }, many


def mask_text(text, names):
    """본문 하나를 가린다. 전화·이메일과, names의 이름과 줄 규칙으로 찾은 이름을 가리고 나머지 원문은 그대로 둔다."""
    found = _contact_names(text, True)
    return _mask(text, _post_re(names, [found])[0], found)


def _post_re(names, found):
    """(이름 정규식, 강한 근거 이름이 MAX_FOUND개를 넘는지). found는 칸마다 _contact_names가 돌려준 목록이다.

    강한 근거로 찾은 이름은 글 전체에 쓴다. MAX_FOUND개를 넘으면 정규식에 넣지 않는다(찾은 자리는 _mask가 가린다).
    """
    strong = {n for spots in found for _, _, ns, is_strong in spots if is_strong for n in ns}
    many = len(strong) > MAX_FOUND
    return _name_re(set(names) | (set() if many else strong)), many


def url_ok(url, names):
    """주소 전체(호스트, 계정 자리, 경로, 조건 칸)에 전화·이메일·이름이 없으면 True. 학교 주소도 검사한다."""
    return not _url_hit(url, _name_re(names))


def _mask(text, rx, found=()):
    """전화·이메일, rx의 이름, found(그 칸에서 찾은 이름 자리)를 가린다."""
    if not text:
        return text
    plain, where = _plain(text)
    spots = [(m.start(), m.end(), "[전화]") for m in PHONE.finditer(plain)]
    spots += [(a, b, "[전화]") for a, b in _extensions(plain)]
    spots += [(m.start(), m.end(), "[이메일]") for m in EMAIL.finditer(plain)]
    spots += [(m.start(), m.end(), "[이름]") for m in rx.finditer(plain)] if rx else []
    spots += [(a, b, "[이름]") for a, b, _, _ in found]
    out, last = [], 0
    for a, b, label in sorted(spots):  # 겹치는 자리는 앞 자리에 합친다.
        start, end = where[a][0], where[b - 1][1]
        if start >= last:
            out += [text[last:start], label]
        last = max(last, end)
    return "".join(out) + text[last:]


def _extensions(plain):
    """괄호 라벨 내선(0000(국가))의 [(시작, 끝)]. 전화·연락처·"담당·문의" 키워드가 있는 줄이거나, 다른 라벨 내선과
    이어질 때(0000 (논문) / 0000 (수업), 다음 줄에 이어진 것도)만 받는다. 정원 1500(학부생) 모집은 내선이 아니다."""
    found = list(LABELED.finditer(plain))
    near = [False] * len(found)
    for i in range(1, len(found)):
        if GAP.fullmatch(plain, found[i - 1].end(1), found[i].start()):
            near[i - 1] = near[i] = True
    spots, end, contact = [], -1, False
    for m, joined in zip(found, near):
        if m.start() > end:  # 줄마다 한 번만 본다. 내선이 수만 개인 줄에서도 시간이 줄 길이에 비례한다.
            start, end = plain.rfind("\n", 0, m.start()) + 1, plain.find("\n", m.start())
            end = len(plain) if end < 0 else end
            line = plain[start:end]
            contact = bool(PHONE.search(line) or CONTACT_WORD.search(line) or KEYWORD.search(line))
        if contact or joined:
            spots.append((m.start(), m.end()))
    return spots


def _contact_names(text, body):
    """"담당·문의" 줄과 전화·메일이 있는 줄에서 찾은 이름 [(시작, 끝, 이름들, 강한 근거인가)](ETL-072).

    자리는 가리기용 사본(_plain)의 자리다. 키워드마다 다음 키워드 앞까지를 한 칸으로 본다. 본문이 아니면(제목 "담당자
    변경 안내") 쌍점 없는 칸의 줄 끝 낱말은 보지 않는다. 키워드만 있는 줄(<p>문의</p>) 다음 줄은 키워드 뒤처럼 본다.
    근거의 세기는 _line_names에 있다.
    """
    found, carry, pos = [], False, 0
    for line in _plain(text)[0].split("\n") if text else []:
        spots = []
        if PHONE.search(line) or EMAIL.search(line):  # 키워드가 없어도 이름 뒤에 연락처가 오는 줄(※ 교학팀 김가명 ☎ …)
            spots += _line_names(line, 0, len(line), eol=False)
        if carry:
            spots += _line_names(line, 0, len(line), eol=True)
        keywords = list(KEYWORD.finditer(line))
        # 키워드마다 다음 키워드 앞까지만 본다. 키워드가 수만 개인 줄에서도 시간이 줄 길이에 비례한다. 다음 키워드가
        # "문의:"처럼 새 칸일 때만 그 앞을 줄 끝처럼 본다("문의사항은 학과 사무실로 연락 주세요"의 '연락'은 아니다).
        for kw, nxt in zip(keywords, [*keywords[1:], None]):
            field_end = nxt is None or COLON.match(line, nxt.end()) is not None
            spots += _line_names(line, kw.end(), nxt.start() if nxt else len(line), field_end, kw, body)
        # 다음 줄 규칙은 키워드가 줄에 혼자일 때만 쓴다("…교학팀으로 문의" 다음 줄 "붙임"은 이름이 아니다).
        carry = len(keywords) == 1 and not HANGUL.search(line[:keywords[0].start()] + line[keywords[0].end():])
        found += [(a + pos, b + pos, names, strong) for a, b, names, strong in spots]
        pos += len(line) + 1
    return found


def _line_names(line, start, end, eol, kw=None, body=True):
    """line[start:end]에서 찾은 이름 [(시작, 끝, 이름들, 강한 근거인가)]. kw는 이 칸의 "담당·문의" 키워드다.

    강한 근거(글 전체에 쓴다): 뒤에 직함·에게·께가 옴, 키워드+쌍점 칸에서 줄 끝이나 연락처 앞 낱말, 작성자·글쓴이·
    등록자·게시자 바로 뒤 낱말, 강한 이름과 쉼표·'/'·'·'·및·과·와·또는·혹은으로 이어진 낱말.
    약한 근거(찾은 자리만 가린다): 쌍점 없는 칸의 줄 끝 낱말, 키워드 다음 줄, 쌍점 없는 칸에서 연락처(전화·메일·연락 칸
    이름) 앞 낱말, 약한 이름과 이어진 낱말. 연락처 앞 낱말은 흔한 성씨로 시작할 때만 친다(10/18 사용자 정함 (나)).
    """
    runs = _runs(line, start, end)
    lead = line[start:runs[0][0]] if runs else ""
    colon = kw is not None and ":" in lead
    writer = kw is not None and kw[0].startswith(WRITER_WORDS) and not lead.strip(" :")
    eol = eol and (body or colon)
    first = []  # 키워드 뒤 첫 낱말과, 그와 이어진 낱말
    for i, (a, _, names, _) in enumerate(runs):
        first.append(bool(names) and (i == 0 or (first[-1] and _linked(line, runs[i - 1][1], a))))
    found, nxt = [], None  # nxt: 뒤 낱말이 이름이면 그 근거가 강한지
    for i in reversed(range(len(runs))):  # 뒤 낱말이 이름이면 그와 이어진 앞 낱말도 이름이다.
        a, b, names, titled = runs[i]
        linked = nxt is not None and _linked(line, b, runs[i + 1][0])
        title, contact = _signal(line, b, titled)
        last = eol and first[i] and EOL.match(line, b, end) is not None
        strong = title or (writer and i == 0) or (colon and (contact or last)) or (linked and nxt)
        nxt = None
        if names and (strong or last or linked or (contact and line[a] in SURNAMES)):
            found.append((a, a + max(map(len, names)), names, strong))
            nxt = strong
    return found


def _runs(line, start, end):
    """line[start:end]의 이름 후보 낱말 [(시작, 끝, 이름들, 직함·에게·께를 뗐는지)].

    부서·직함·이음 낱말(또는·혹은)과 LONG_RUN보다 긴 덩어리는 뺀다. 붙여 쓴 직함(김가명차장)은 부서 끝 글자('장')를
    보기 전에 뗀다. 끝에 붙은 '과·와'(김가명과 이가명)는 이음 글자로 떼되, 학과(경영학과)와 흔한 성씨로 시작하지 않는
    낱말(시설과)은 떼지 않는다.
    """
    runs = []
    for m in RUN.finditer(line, start, end):
        word = m[0]
        if len(word) > LONG_RUN or word in LINK_WORDS:
            continue
        if word[-1] in "과와" and word[0] in SURNAMES and not word.endswith("학과") and _name_like(word[:-1]):
            word = word[:-1]
        if not _skip(TITLE_END.sub("", word)):
            runs.append((m.start(), m.start() + len(word), *_variants(word)))
    return runs


def _variants(word):
    """(낱말과, 끝에 붙여 쓴 직함·조사를 하나씩 뗀 것 가운데 이름 같은 것들, 직함·에게·께를 뗐는지)."""
    names, titled = set(), False
    while len(word) >= 2:
        if _name_like(word):
            names.add(word)
        m = STRIP.search(word)
        if not m:
            break
        titled |= m[0] in TO_PERSON
        word = word[:m.start()]
    return names, titled


def _signal(line, end, titled):
    """낱말 뒤에 (직함이 오는가, 연락처가 오는가). 연락처는 전화·메일·연락 칸 이름이다(괄호 안 포함). 숫자는 전화 모양일
    때만 친다(문의: 본관 3층)."""
    lead = AFTER_TITLE.match(line, end)
    pos = lead.end() + line.startswith("(", lead.end())
    contact = bool(CONTACT_WORD.match(line, pos) or PHONE.match(line, pos) or EMAIL.match(line, pos))
    return titled or bool(lead[0].strip()), contact


def _linked(line, end, start):
    """line[end:start]가 이름을 잇는 글자인가."""
    link = LINK.match(line, end)
    return link is not None and link.end() == start


def _skip(word):
    return len(word) < 2 or word in ORG_WORDS or word.startswith(LONG_TITLES) or word.endswith(NAME_ENDS)


def _name_like(word):
    return (
        re.fullmatch("[가-힣]{2,4}", word) is not None and word not in NOT_NAMES and not _skip(word)
        and not word.endswith((*TITLE_SET, *ENDINGS))
    )


def _name_re(names):
    """이름 정규식. 두 글자 이름은 앞에 한글이 붙지 않고 뒤에 직함이나 에게·께·께서가 올 때만 맞는다(10/18 사용자 정함
    (가). 이수증, 모집 정원 30명, 정원은 20명, 이수 학점을 깨지 않는다)."""
    names = {n for n in names if len(n) >= 2 and n not in NOT_NAMES}
    if not names:
        return None
    parts = [re.escape(n) for n in sorted((n for n in names if len(n) > 2), key=len, reverse=True)]
    if short := sorted(n for n in names if len(n) == 2):
        parts.append(rf"(?<![가-힣])(?:{'|'.join(map(re.escape, short))})(?= ?(?:{TITLES})|에게|께)")
    return re.compile("|".join(parts))


def _url_hit(url, rx):
    """주소에 개인정보가 있는가. %xx를 바뀌지 않을 때까지 푼다(원문 링크에 %40, 두 번 바꾼 %2540이 있다).

    5번 풀어도 아직 바뀌면 걸린 것으로 본다. 옛 한국어 사이트의 EUC-KR %xx도 푼다. 브라우저처럼 줄바꿈·탭은 뗀다.
    """
    for encoding in ("utf-8", "cp949"):
        text = url
        for _ in range(5):
            text, before = unquote(text, encoding=encoding), text
            if text == before:
                break
        else:
            return True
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


def _names(data_dir):
    """(가리기에 쓸 이름 집합, 새로 더한 이름 수). state/names.txt에 boards.yaml 모든 게시판 원본 머리 칸의 이름을 더해 쓴다.

    이번 실행의 --boards 밖 게시판의 이름도 다른 글을 가린다. 사람이 넣은 줄도 남긴다. 시험 데이터 가공(test-raw/)의
    머리 칸 이름은 작업 목록 P7에서 더한다. UTF-8로 읽지 못하면 이름을 덜 가린 채 쓰지 않게 멈춘다.
    쓰다 끊겨도 목록이 비지 않게 바꿔 끼운다.
    """
    path = data_dir / "state" / NAMES_FILE
    try:
        kept = {n.strip() for n in path.read_text(encoding="utf-8-sig").splitlines()} - {""}  # 메모장 BOM도 읽는다
    except FileNotFoundError:
        kept = set()
    except UnicodeDecodeError:
        raise StopCrawl(f"state/{NAMES_FILE}를 읽지 못해 가공을 멈췄다. 메모장에서 인코딩을 UTF-8로 다시 저장한다") from None
    found = set()
    for board in load_boards():
        if board["engine"] not in WRITERS:
            continue
        css, label = WRITERS[board["engine"]]
        for page in sorted((data_dir / "raw" / board["key"]).glob("*/detail.html")):
            try:
                tags = BeautifulSoup(page.read_bytes(), "html.parser").select(css)
            except OSError:  # 읽기(process)가 읽지 못한 원본으로 알린다.
                continue
            for text in (_plain(clean(t.get_text()))[0] for t in tags):
                if label is None and _name_like(name := CELL_TAIL.sub("", text)):
                    found.add(name)
                elif label and text.startswith(label):
                    found.update(
                        w for w in RUN.findall(text, len(label)) if 2 <= len(w) <= 4 and w not in NOT_NAMES and not _skip(w)
                    )
    _swap_in(path, "".join(f"{n}\n" for n in sorted(kept | found)))
    return {p for p in (_plain(n)[0] for n in kept | found) if len(p) >= 2}, len(found - kept)  # 한 글자는 모든 글을 지운다.


def _swap_in(path, text):
    """임시 파일에 쓴 뒤 바꿔 끼운다. 쓰다 끊겨도 반쯤 쓴 파일이 남지 않는다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
