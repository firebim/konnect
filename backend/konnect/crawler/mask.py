"""개인정보 가리기(collect 명세 5, 6-2절, 작업 목록 collect-process.md P2).

읽은 글의 제목·작성 부서·분류 라벨·본문·첨부 파일명·포스터 글자(P8)에서 전화·이메일·이름을 `[전화]`·`[이메일]`·`[이름]`으로 바꾸고,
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
from bisect import bisect_left, bisect_right
from pathlib import Path
from urllib.parse import unquote

from bs4 import BeautifulSoup

from konnect.crawler.boards import load_boards
from konnect.crawler.collect import check_data_dir
from konnect.crawler.engines.common import clean
from konnect.crawler.fetch import StopCrawl

NAMES_FILE = "names.txt"
AI_NAMES = "ai-names"  # state/ai-names/<key>/<글 폴더>.txt: AI 이름 그물(P6)이 그 글에서 찾은 이름. 그 글에만 쓴다.
PLAIN = re.compile(r"[\n\x20-\x7e가-힣]+")  # NFKC를 해도 그대로이고 지울 것도 없는 글자(_plain이 묶음째 옮긴다)
# NFKC가 지우지 못하는 빈칸 모양 글자: 결합 문자 U+034F, 한글 채움 문자(U+115F, U+1160, U+3164, U+FFA0), 점자 빈칸 U+2800
BLANKS = "\u034f\u115f\u1160\u2800\u3164\uffa0"

# 전화. 숫자 묶음 사이는 숫자·영문·한글·줄바꿈이 아닌 글자 0~3개다(하이픈·점·빈칸·/·~·─·ㅡ·_·• 등. 리뷰마다 새 모양이
# 나와 넓게 받는다). 지역번호는 쓰이는 것만 받는다(02, 031~064, 010·011·016~019, 050x·060·070·080). 012로 시작하는
# 계좌번호(012-3456-7890)를 전화로 보지 않으려는 것이다. 국제 번호는 +82(+82 (2), +82-(0)2), +가 없으면 하이픈을 붙인
# 82-10, 다른 나라는 하이픈·점으로 나눈 것(+1-212-000-0000)만 받는다(합계 82 31 120 1500, +5 10 100 1000은 번호가 아니다).
# 뒤에 시각 범위가 오는 02(10.02 1400~1700, 2026. 10. 02 / 1400 ~ 1700)는 지역번호가 아니다(번호 목록 10. 02-…는 번호다).
# 연락처 낱말이 있는 줄에서는 빈칸·괄호로 나눈 + 국제 번호(+1 212 000 0000)도 받는다(INTL_SPACED).
NOT_WORD = r"[^0-9A-Za-z가-힣\n]"
SEP = rf"{NOT_WORD}{{0,3}}"
KR = r"(?:2|[3-6][1-5]|1[016-9]|[5-8]0[0-9]?)"  # 앞의 0을 뗀 지역·휴대폰 번호
DASH = r" ?[-.] ?"


def _area_number(sep):
    """지역번호·휴대폰 번호(+82 포함) 모양 정규식. sep은 숫자 묶음 사이 글자다. 끝 묶음 5자리는 내선이 붙은 번호(02-000-00001)다."""
    area = rf"\+82{sep}(?:0{sep})?{KR}|82-(?:0{sep})?{KR}|0(?!2{sep}[0-2][0-9][0-5][0-9] ?~){KR}"
    return rf"(?:{area}){sep}[0-9]{{3,4}}{sep}[0-9]{{4,5}}"


def _number(sep):
    """전화 모양 정규식. sep은 숫자 묶음 사이 글자다."""
    return (
        rf"{_area_number(sep)}|\+[0-9]{{1,3}}{DASH}[0-9]{{1,4}}{DASH}[0-9]{{3,4}}{DASH}[0-9]{{4}}"
        rf"|910{sep}[0-9]{{4}}|(?:내선(?:번호)?|☎) ?:? ?[0-9]{{3,4}}"
    )


# 뒤가 날짜(2026년, 2026.10.5)·인원(1500명)·금액(3000원)인 숫자는 내선이 아니다
NOT_DATE = r"(?![0-9]|[년월일명원]|[-./~:][0-9])"
NOT_YEAR = r"(?!(?:19|20)[0-9]{2})"  # 연도(2026. 10. 5.(일), 2026학년도, 2026 하반기)는 내선이 아니다
EXT = rf"(?: ?~ ?[0-9]{{1,4}}{NOT_DATE}| ?[,/] ?{NOT_YEAR}[0-9]{{4}}{NOT_DATE})*"  # 번호 뒤 내선: ~3, 0000
PHONE = re.compile(rf"(?<![0-9])(?:{_number(SEP)}){EXT}(?![0-9])")
INTL_SPACED = re.compile(r"(?<![0-9])\+[0-9]{1,3} ?\(?[0-9]{1,4}\)? ?[0-9]{3,4}[ -][0-9]{4}(?![0-9])")
# 괄호 라벨이 붙은 내선: 0000(국가), 0000 (논문), 0000(근로,대출). 라벨은 남긴다. 라벨이 방·건물·금액·인원(대강당, 본관,
# 세미나실, 만원)이면 내선이 아니다('대학원'은 내선 라벨이다). 그룹 1은 괄호까지다(이어진 내선을 볼 때 쓴다).
LABELED = re.compile(
    rf"(?<![0-9]){NOT_YEAR}[0-9]{{4}}"
    rf"(?= ?(\([가-힣]{{2,8}}(?:[,/ ][가-힣]{{2,8}})*(?<![실관홀호층명])(?<!강당)(?<![만천]원)\)))"
)
GAP = re.compile(r"\s*[,/]?\s*")  # 이어진 라벨 내선 사이: 0000 (논문) / 0000 (수업)
# 주소의 숫자는 묶음 사이에 글자가 있을 때만 전화로 본다(fileNo=0212345678, articleNo=9101234는 id다). 영숫자 id 속 숫자도 아니다.
URL_PHONE = re.compile(rf"(?<![0-9A-Za-z])(?:{_number(f'{NOT_WORD}{{1,3}}')})(?![0-9A-Za-z])")
# 조건 칸 값이 구분 글자 없는 휴대폰 번호(=01012345678)이거나 칸 이름에 tel·phone·hp가 든 값(phone_no=…)도 번호다.
URL_QUERY_PHONE = re.compile(
    r"=01[016-9][0-9]{7,8}(?![0-9A-Za-z])|[?&;][A-Za-z_]*(?:tel|phone|hp)[A-Za-z_]*=\+?[0-9]{7,}", re.I
)
# 메일. @ 대신 (at)·[at], 도메인 점 앞뒤 빈칸과 점 대신 。도 받는다. 끝(최상위 도메인)은 영문 2자 이상이고, 레티나 이미지
# 이름(logo@2x.png, icon@1.5x.png)은 메일이 아니다. 앞 글자를 보는 것은 긴 영숫자 덩어리에서 시작 자리마다 끝까지 훑지
# 않게 하려는 것이다.
def _email(end):
    """메일 모양 정규식. end는 끝(최상위 도메인) 모양이다."""
    return (
        r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+ ?(?:@|\(at\)|\[at\]) ?(?![0-9.]+x[.。])"
        rf"(?:[A-Za-z0-9-]+ ?[.。] ?)+{end}(?![A-Za-z0-9-])"
    )


EMAIL = re.compile(_email("[A-Za-z]{2,}"))
# 주민등록번호(뒤 첫 자리 1~4)는 늘 가린다. 학번은 날짜(20261018)와 헷갈리므로 '학번' 바로 뒤 숫자만(10/18 사용자 정함 (라)).
# 바로 뒤는 괄호·쌍점·빈칸·조사·'/성명:' 같은 짧은 글자를 넘는다(학번(20260001), 학번은 20260001, 학번/성명: 20260001).
RRN = re.compile(rf"(?<![0-9])[0-9]{{6}}{NOT_WORD}{{1,3}}[1-4][0-9]{{6}}(?![0-9])")
STUDENT_NO = re.compile(r"(?<=학번)(?:[^0-9가-힣\n]|[은는이가을를]|성명){0,6}([0-9]{5,})(?![0-9])")
# 아래는 AI로 보내기 직전 검사(text_ok)만 쓴다. _mask는 이 모양을 가리지 않는다(10/18 사용자 정함).
SPOTS = re.compile(r"\[(?:전화|이메일|이름|주민번호|학번)\]")  # P2 자리 표시. '[이메일]'의 '메일'은 연락처 낱말이 아니다.
# 빈칸 여러 개와 줄바꿈을 빈칸 하나로 줄인 사본에서 보는 번호·메일(02\n000\n0000, 02 -  000 - 0000, user  @  example.com).
# 번호는 지역번호·휴대폰 모양만 본다. 내선(내선번호\n2022 …)·교내 번호까지 보면 다음 줄의 연도를 번호로 본다.
SPACES = re.compile(r"\s+")
AREA_PHONE = re.compile(rf"(?<![0-9])(?:{_area_number(SEP)})(?![0-9])")
# 이 사본의 메일과 아래 WIDE_EMAIL은 끝이 메일에 쓰는 최상위 도메인일 때만 본다(*.ac.kr 등은 kr). 줄을 이으면
# 'Instagram\n@kookmin.univ'가, 한글을 받으면 '보고서@최종.hwp'가 메일 모양이 된다(10/18 사용자 정함).
MAIL_END = r"(?i:com|net|org|edu|gov|kr)"
SPLIT_EMAIL = re.compile(_email(MAIL_END))
# 한글이나 유니코드 하이픈이 든 메일(김가명@example.com, user@국민대.kr). @ 앞에 빈칸이 없어야 하고(인스타그램 @kmu.sw),
# 레티나 이미지 이름(logo@2x.png)은 메일이 아니다(EMAIL과 같다).
WIDE_EMAIL = re.compile(
    rf"(?<![\w.%+-])[\w.%+-]+@(?![0-9.]+x\.)(?:[\w\u2010-\u2015\u2212-]+\.)+{MAIL_END}(?![A-Za-z0-9-])"
)

# "담당·문의" 줄(ETL-072)
KEYWORD = re.compile(
    r"(?:담당(?:자|직원|교수|조교|교직원)?|문의(?:처|사항|전화|하실 ?곳|할 ?곳)?|연락처?|작성자|글쓴이|등록자|게시자)"
    r"(?:은|는|이)?(?![가-힣])"
)
WRITER_WORDS = ("작성자", "글쓴이", "등록자", "게시자")  # 바로 뒤 낱말은 강한 근거다
TITLES = (
    "선생님|교수님|연구교수|교수|조교|주무관|팀장|과장|실장|차장|부장|계장|주임|대리|직원|강사|박사|대표|매니저|행정원|"
    "사무관|행정관|센터장|학과장|학장|위원|코디네이터|사서|상담사|TA|선생|연구원|간사|님|씨"
)
# 조사. 낱말에서 떼어 이름 후보를 만들고, 뗀 앞이 이름 아닌 낱말이면(이메일로, 학생에게) 이름이 아니다.
PARTICLES = "께서|께|에게|에서|으로|은|는|이|의|을|를|로|에|가|도|와|과"
TITLE_SET = frozenset(TITLES.split("|"))
TO_PERSON = TITLE_SET | {"께서", "께", "에게"}  # 붙여 쓰면 강한 근거인 끝(김가명님께, 김가명에게)
LONG_TITLES = tuple(t for t in TITLE_SET if len(t) > 1)
RUN = re.compile(r"(?<![0-9가-힣])[가-힣]+")  # 숫자에 붙은 낱말(5일까지)은 이름이 아니다
LONG_RUN = 12  # 이보다 긴 한글 덩어리는 이름 후보가 아니다. 직함을 하나씩 떼는 시간이 길이의 제곱으로 는다.
GLUED = re.compile("[가-힣]+")  # 전화·메일 바로 뒤에 붙은 한글 덩어리(_glued)
# 붙은 덩어리 가운데 이름이 아닌 '이'+어미(02-000-0000이므로, user@example.com이라고). 두 글자(이며, 이나)는 직함이 없으면
# 이름으로 보지 않으므로 세 글자부터다. 끝에 붙은 '입니다'·'드림'(김가명입니다)은 떼고 앞부분을 본다(10/18 리뷰).
COPULA = re.compile("이(?:므로|라고|라도|라서|라면|지만|었|였|어야|어서|거나|니까|든지|면서|에요|예요|오니|고요|며요|기에)")
GLUED_TAIL = re.compile("(?:입니다|드림)$")
# 가린 자리([전화] 등)의 낱말. 가린 글을 다시 가려도 같게 이름 후보로 보지 않는다(포스터 글자는 실행마다 다시 가린다, P8).
PLACEHOLDERS = frozenset(("전화", "이메일", "이름", "주민번호", "학번"))
STRIP = re.compile(rf"(?:{TITLES}|{PARTICLES})$")  # 붙여 쓴 직함·조사(김가명조교, 김가명님께)
TITLE_END = re.compile(rf"(?:{TITLES})$")
# 떨어져 쓴 직함(김가명 선생님께, 진가명 팀장님께서는). 직함 뒤에 님·조사 말고 한글이 이어지면(위원회, 학장실, 센터장실)
# 직함이 아니다.
TITLE_AFTER = rf"(?:{TITLES})(?:님)?(?:{PARTICLES})*(?![가-힣])"
# AI 이름(그 글에만) 바로 뒤에 붙어도 되는 끝: 직함·조사와 흔한 맺음(김가명학생, 김가명입니다). 아무 한글이나 받으면 낱말
# 조각(가명장학금의 '가명장')이 이름이 된다. 그물(facts.read_reply)이 받는 자리와 가리는 자리(_with_words)가 같아야
# 받은 이름이 남지 않는다.
NAME_END = rf"(?:{TITLE_AFTER}|(?:학생|입니다|이다|이며|이고|드림|씨)?(?:{PARTICLES})*(?![가-힣]))"
TITLE_LIKE = re.compile(rf"(?:{TITLES})(?:{TITLES}|{PARTICLES}|실|회)*")  # 직함만으로 된 낱말(교수님, 학장실, 위원회)
LEAD = rf" ?(?:{TITLE_AFTER})? ?"
AFTER_TITLE = re.compile(LEAD)
LINK = re.compile(rf" ?(?:(?:{TITLES})(?:님)? ?)?(?:[,/\u00b7\u119e\u30fb]|및|또는|혹은|과|와) ?")  # 이름을 잇는 글자(김가명, 이가명 / 김가명 팀장님과 이가명)
LINK_WORDS = frozenset(("또는", "혹은"))
EOL = re.compile(rf"{LEAD}(?:\([^()]*\) ?)?$")  # 이름 뒤 괄호(교학팀, 02-…)까지는 줄 끝으로 본다
COLON = re.compile(" ?:")
CONTACT_WORD = re.compile(r"☎|전화|연락처|내선|이메일|메일|tel|e-?mail|fax|팩스", re.I)
HANGUL = re.compile("[가-힣]")
# 흔한 성씨(상위 30개쯤). 키워드+쌍점 칸과 연락처 가까이에서는 이것으로 시작하는 낱말을 이름으로 보고(10/18 사용자 정함
# (다)), 쌍점 없는 칸에서 연락처 앞 낱말은 이것으로 시작할 때만 이름이다((나)). 칸 이름 없는 작성자 칸도 이것으로 거른다.
SURNAMES = frozenset("김이박최정강조윤장임한오서신권황안송전홍유류고문양손배백허남심노")
# 연락처 가까이: 전화·메일 앞뒤 NEAR_WORDS 낱말까지. 낱말은 한글·숫자 덩어리이고(TEL., H.P 같은 영문은 세지 않는다),
# 부서·업무·직함·이름 아닌 낱말(교학팀, 장학, 담당, 조교)은 세지 않고 건너뛴다. 쉼표·괄호·/·|·-는 넘고 문장 끝(바랍니다.
# 다음)은 넘지 않는다((다) 보충). 연락처 밖에 문장 끝 부호(. ! ? 。)가 없는 SHORT_LINE자 안의 줄(표 행)은 줄 전체다(보충 2).
NEAR_WORDS = 2
NEAR_STEPS = 6  # 한쪽으로 건너뛰며 보는 낱말 수의 상한(건너뛰는 낱말이 수만 개인 줄에서도 시간이 줄 길이에 비례하게)
SHORT_LINE = 80
WORD = re.compile(r"[0-9]+|[가-힣]+")
SENTENCE_END = re.compile(r"(?<=[가-힣])[.!?。]|[!?。]")
MAX_FOUND = 200  # 한 글에서 강한 근거로 찾은 이름이 이보다 많으면 정규식이 커져 느려지므로 찾은 자리만 가린다.
CELL_TAIL = re.compile(rf"(?: ?(?:\([^()]*\)|(?:{TITLES})))+$")  # 작성자 칸 끝의 직함·괄호(홍길동 교수, 김가명(교학팀))
# 이보다 긴 머리 칸 글은 보지 않는다. 머리 칸이 본문을 삼킨 페이지(닫지 않은 span)에서 본문 낱말이 이름 목록에 들어가지
# 않게 하고, 글자마다 도는 clean·_plain과 길이의 제곱으로 느려지는 CELL_TAIL을 거치지 않게 한다. 칸 이름이 있는 본교
# 담당자 칸은 사람 이름만 들어가 두 배(80자)까지 본다.
CELL_MAX = 40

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
    "주말 오전 오후 이상 이하 이내 이후 이전 미만 초과 기타 교육 마감 미정 기재 방문 책임 선임 수석 "
    "박사후 강사진 강사료 조교수 "  # 직함으로 시작하는 낱말
    # 전화 앞에 자주 오는 행사·돈 낱말("특강 (02-…)"), 표 머리글("글쓴이 | 작성일"), 서류
    "특강 행사 강연 강의 세미나 설명회 대회 축제 공모전 캠프 장학금 등록금 지원금 장학생 사업 과제 "
    "작성일 등록일 게시일 날짜 제목 조회 조회수 첨부 신청서 지원서 서류 양식 이전글 다음글".split()
)
# 이름이 아닌 끝: 부서·기관·직위(교학팀, 국제처, 사업단, 학과장 …), 번호·파일 낱말(내선번호, 한글파일)과
# 맺음말·이음말(바랍니다, 주세요, 작성하여 …)
NAME_ENDS = ("팀", "처", "단", "센터", "과", "부", "학교", "대학", "장", "담당", "번호", "파일")
ENDINGS = ("니다", "세요", "시오", "바람", "하여", "하고", "해서", "하면", "으로", "에서", "까지", "부터")
# 상세 머리의 작성자·담당자 칸과 칸 이름(docs/recon/detail-structure.md 2절). 칸 이름이 있는 칸(본교 담당자)에는 사람
# 이름만 들어간다. 없는 칸(cms·linc/rise·board-v2 작성자)에는 부서명·"관리자"가 섞여 있어, 끝의 직함·괄호를 뗀 칸 글
# 전체가 흔한 성씨로 시작하는 이름 같은 한 낱말일 때만 받는다. 상세 읽기가 있는 엔진은 모두 여기에 있어야 한다(시험이
# 지킨다). 값은 [(머리 칸, 머리 칸 안의 작성자 칸, 칸 이름)]이다. 엔진처럼 머리 칸을 먼저 찾고 그 안에서만 찾는다. 페이지
# 전체에서 자손 선택자로 찾으면 겹겹이 싸인 HTML에서 시간이 길이의 제곱으로 는다.
WRITERS = {
    "syworks": [("div.view_top", "div.board_etc > span", "담당자")],  # "담당자 <이름> ☎ <전화>"
    "kmucms": [("li.b-writer-box", "span", None)],
    "lincrise": [(".tit_wrap", ".name > span:first-child", None)],  # 표본은 모두 "관리자"
    # board-v2 상세(2-2절). 엔진(parse_detail)은 작성자 칸을 읽지 않으므로 형을 가르지 않고 모든 형의 칸을 찾는다.
    "boardv2": [
        (":is(ul.view-info, .view-head)", "li > strong:-soup-contains-own('작성자') + span", None),  # A·D형
        ("table.article-info-type", "th:-soup-contains-own('작성자') + td", None),  # B형
        (".view-header", ".view-info > span:first-child", None),  # C형
        (".board-info", "li > p.board-info-name:-soup-contains-own('작성자') + p", None),  # E형
    ],
}


def write_processed(data_dir, posts, test_data=False):
    """process가 읽은 글(posts)을 가려 processed/<key>/<글 폴더>.json에 쓰고, 실행 기록에 남길 수를 돌려준다. 옛 파일에 AI
    추출(P6)이 쓴 칸이 있으면 이어 쓴다(facts.carry). test_data면 시험 데이터 가공(P7)이라 test-processed/에 쓴다.

    돌려주는 값은 {"names_added": 이름 목록에 새로 더한 이름 수, "posts_with_many_names": 찾은 이름이 MAX_FOUND개를 넘어
    찾은 자리만 가린 글 수}다. 실행 기록에는 이름을 쓰지 않는다. 원본 폴더가 저장소 안이거나 OneDrive면 받기와 같은
    검사(check_data_dir)가 StopCrawl을 내고 아무것도 쓰지 않는다. 이름 목록이나 글별 AI 이름(ai_names)을 UTF-8로 읽지
    못해도 StopCrawl이다.
    """
    from konnect.extract.facts import carry  # facts가 이 파일을 가져오므로 위에서 가져오지 못한다

    data_dir = Path(data_dir)
    check_data_dir(data_dir)
    names, added = _names(data_dir, test_data)
    # 쓰기 전에 다 읽는다(못 읽으면 아무것도 쓰지 않는다). 뺀 글 표시는 이름을 쓰지 않으므로 읽지 않는다.
    own = [set() if "excluded" in p else ai_names(data_dir, p) for p in posts]
    many = 0
    for post, ai in zip(posts, own):
        masked, too_many = _mask_post(post, names | ai, ai)
        many += too_many
        path = data_dir / f"{'test-' if test_data else ''}processed" / post["key"] / f"{post['folder']}.json"
        if not ("mirror_of" in post or "excluded" in post):  # AI 추출이 쓴 칸은 이어 쓰고, facts는 늘었을 수 있는 이름 목록으로 다시 가린다.
            masked |= carry(path, names | ai | clean_names(post.get("ocr_names") or ()), ai)
        text = json.dumps(masked, ensure_ascii=False, indent=2, default=str)  # 게시일은 YYYY-MM-DD
        _swap_in(path, text)
    return {"names_added": added, "posts_with_many_names": many}


def ai_names(data_dir, post):
    """AI 이름 그물(P6)이 그 글에서 찾은 이름(state/ai-names/<key>/<글 폴더>.txt, 한 줄에 하나). 그 글에만 쓴다(10/18
    사용자 정함). 이름 목록처럼도, 그물이 받은 낱말 경계(NAME_END)로도 가린다(words). 파일이 없으면 빈 집합이다. 잘못 든
    낱말은 사람이 그 줄을 지우면 그 글만 풀린다. UTF-8로 읽지 못하면 덜 가린 채 쓰지 않게 StopCrawl이다."""
    path = _ai_file(data_dir, post)
    try:
        return clean_names(path.read_text(encoding="utf-8-sig").splitlines())
    except FileNotFoundError:
        return set()
    except UnicodeDecodeError:
        raise StopCrawl(f"{path.relative_to(data_dir).as_posix()}를 읽지 못해 가공을 멈췄다. 메모장에서 인코딩을 UTF-8로 다시 저장한다") from None


def add_ai_names(data_dir, post, new):
    """그 글의 AI 이름 파일에 new를 더한다. 쓰다 끊겨도 반쯤 쓴 파일이 남지 않는다."""
    _swap_in(_ai_file(data_dir, post), "".join(f"{n}\n" for n in sorted(ai_names(data_dir, post) | new)))


def _ai_file(data_dir, post):
    return Path(data_dir) / "state" / AI_NAMES / post["key"] / f"{post['folder']}.txt"


def mask_post(post, names, words=()):
    """읽은 글 하나를 가린 새 dict. 미러 글과 뺀 글 표시(excluded)는 글이 없어 그대로 돌려준다.

    칸마다 줄 규칙으로 찾은 이름은 그 자리에서 가린다. 강한 근거로 찾은 이름은 이름 목록에 더해 정규식을 한 번 만들고,
    모든 칸과 주소 검사에 같이 쓴다. 주소에 개인정보가 있으면 첨부·이미지·링크 모두 자리를 남기고 주소만 None으로 둔다.
    정보 위치(P3)가 첨부·이미지·링크 수를 센다. 글의 ocr_names(앞 실행 포스터에서 강한 근거로 찾은 이름, P8)는 그 글에만
    이름 목록처럼 더해 쓰고, 가린 글에는 남기지 않는다. words(그 글의 AI 이름)는 낱말 경계(NAME_END)로도 가린다.
    """
    return _mask_post(post, names, words)[0]


def _mask_post(post, names, words=()):
    """(가린 글, 강한 근거 이름이 너무 많아 찾은 자리만 가렸는지)."""
    if "mirror_of" in post or "excluded" in post:
        return post, False
    keys = ("title", "dept", "label", "body")
    found = {k: _contact_names(post[k], k == "body") for k in keys}
    in_files = [_contact_names(f["name"], False) for f in post["files"]]
    in_ocr = [_contact_names(text, True) for text in post["ocr"]]  # 포스터 글자(P8)는 본문처럼 본다
    names = set(names) | clean_names(post.get("ocr_names") or ())  # 그 글에만(10/18 사용자 정함)
    rx, many = _post_re(names, [*found.values(), *in_files, *in_ocr], words)

    def checked(url):
        return None if _url_hit(url, rx) else url

    return {
        **{k: v for k, v in post.items() if k != "ocr_names"},  # 이름은 processed/에 쓰지 않는다
        **{k: _mask(post[k], rx, found[k]) for k in keys},
        "files": [
            {**f, "name": _mask(f["name"], rx, spots), "url": checked(f["url"])}
            for f, spots in zip(post["files"], in_files)
        ],
        "images": [checked(u) for u in post["images"]],
        "links": [checked(u) for u in post["links"]],
        "ocr": [_mask(text, rx, spots) for text, spots in zip(post["ocr"], in_ocr)],
    }, many


def mask_text(text, names, words=()):
    """본문 하나를 가린다. 전화·이메일과, names의 이름과 줄 규칙으로 찾은 이름을 가리고 나머지 원문은 그대로 둔다.
    words(그 글의 AI 이름)는 낱말 경계로도 가린다."""
    found = _contact_names(text, True)
    return _mask(text, _post_re(names, [found], words)[0], found)


def strong_names(text):
    """text(새로 읽은 포스터 글자)에서 강한 근거로 찾은 이름. 포스터 글자 읽기(P8)가 그 글의 meta.json(ocr_names)에 남겨
    다음 실행에도 그 글에만 쓴다."""
    return {n for _, _, names, strong in _contact_names(text, True) if strong for n in names}


def text_ok(text, names):
    """글에 _mask가 가리는 전화·이메일·주민등록번호·학번 모양, _mask가 놓치는 좁은 모양(줄 사본의 번호·메일·주민등록번호·
    학번, WIDE_EMAIL), names의 이름이 없으면 True. AI로 보내기 직전 검사(llm._check)가 쓴다. 줄 규칙으로 찾는 이름은 보지
    않는다. 찾기는 _mask와 같은 가리기용 사본에서 하되 P2 자리 표시는 빈칸으로 바꿔 본다. names는 clean_names를 거친
    것이어야 한다."""
    plain, rx = SPOTS.sub(" ", _plain(text)[0]), _name_re(names)
    squeezed = SPACES.sub(" ", plain)  # 줄을 이은 사본. 주민등록번호·학번은 이 사본에서만 봐도 한 줄 검사를 다 잡는다.
    return not (
        PHONE.search(plain) or AREA_PHONE.search(squeezed) or _extensions(plain) or _spaced_intl(plain)
        or EMAIL.search(plain) or SPLIT_EMAIL.search(squeezed) or WIDE_EMAIL.search(plain)
        or RRN.search(squeezed) or STUDENT_NO.search(squeezed) or (rx and rx.search(plain))
    )


def clean_names(names):
    """이름마다 가리기용 사본(_plain)의 앞뒤 빈칸을 떼고 두 글자 이상만 남긴 집합. 한 글자는 모든 글을 지운다.
    이름 목록 읽기(_names)와 AI로 보내기 직전 검사(llm.LLM)가 같이 쓴다."""
    return {p for p in (_plain(n)[0].strip() for n in names) if len(p) >= 2}


def _post_re(names, found, words=()):
    """(이름 정규식, 강한 근거 이름이 MAX_FOUND개를 넘는지). found는 칸마다 _contact_names가 돌려준 목록이다.

    강한 근거로 찾은 이름은 글 전체에 쓴다. MAX_FOUND개를 넘으면 정규식에 넣지 않는다(찾은 자리는 _mask가 가린다).
    """
    strong = {n for spots in found for _, _, ns, is_strong in spots if is_strong for n in ns}
    many = len(strong) > MAX_FOUND
    return _with_words(_name_re(set(names) | (set() if many else strong)), words), many


def _with_words(rx, words):
    """이름 정규식 rx에 words(그 글의 AI 이름)를 길이와 관계없이 그물이 받은 낱말 경계(앞에 한글이 없고 뒤가 NAME_END)로
    더한다. 이름 목록 규칙만으로는 두 글자 이름과 '학생'이 붙은 네 글자 이름이 남는다."""
    words = sorted({w for w in words if len(w) >= 2 and w not in NOT_NAMES}, key=len, reverse=True)
    if not words:
        return rx
    part = rf"(?<![가-힣])(?:{'|'.join(map(re.escape, words))})(?={NAME_END})"
    return re.compile(f"{part}|{rx.pattern}" if rx else part)


def url_ok(url, names):
    """주소 전체(호스트, 계정 자리, 경로, 조건 칸)에 전화·이메일·이름이 없으면 True. 학교 주소도 검사한다."""
    return not _url_hit(url, _name_re(names))


def _mask(text, rx, found=()):
    """전화·이메일·주민등록번호·학번, rx의 이름, found(그 칸에서 찾은 이름 자리)를 가린다."""
    if not text:
        return text
    plain, where = _plain(text)
    spots = [(m.start(), m.end(), "[전화]") for m in PHONE.finditer(plain)]
    spots += [(a, b, "[전화]") for a, b in _extensions(plain) + _spaced_intl(plain)]
    spots += [(m.start(), m.end(), "[이메일]") for m in EMAIL.finditer(plain)]
    spots += [(m.start(), m.end(), "[주민번호]") for m in RRN.finditer(plain)]
    spots += [(m.start(1), m.end(1), "[학번]") for m in STUDENT_NO.finditer(plain)]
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


def _spaced_intl(plain):
    """빈칸·괄호로 나눈 + 국제 번호(+1 212 000 0000)의 [(시작, 끝)]. 연락처 낱말(전화·tel·☎·연락처·문의)이나 전화·메일이
    있는 줄에서만 받는다(가산점 +3 (100) 2000 30000은 번호가 아니다). 전화·메일 줄도 보는 것은 가린 뒤 자리 표시만 남은
    줄을 보내기 직전 검사(text_ok)가 연락처 줄로 보지 않아서다(10/18 사용자 정함)."""
    spots, pos = [], 0
    for line in plain.split("\n"):
        if "+" in line and (CONTACT_WORD.search(line) or "문의" in line or PHONE.search(line) or EMAIL.search(line)):
            spots += [(pos + m.start(), pos + m.end()) for m in INTL_SPACED.finditer(line)]
        pos += len(line) + 1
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
        if PHONE.search(line) or EMAIL.search(line):  # 키워드가 없어도 연락처가 있는 줄(※ 교학팀 김가명 ☎ …)
            spots += _line_names(line, 0, len(line), eol=False, near=_near(line)) + _glued(line)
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


def _line_names(line, start, end, eol, kw=None, body=True, near=None):
    """line[start:end]에서 찾은 이름 [(시작, 끝, 이름들, 강한 근거인가)]. kw는 이 칸의 "담당·문의" 키워드다.

    강한 근거(글 전체에 쓴다): 뒤에 직함·에게·께가 옴, 키워드+쌍점 칸에서 줄 끝이나 연락처 앞 낱말, 작성자·글쓴이·
    등록자·게시자 바로 뒤 낱말, 강한 이름과 쉼표·'/'·'·'·및·과·와·또는·혹은으로 이어진 낱말.
    약한 근거(찾은 자리만 가린다): 쌍점 없는 칸의 줄 끝 낱말, 키워드 다음 줄, 쌍점 없는 칸에서 연락처(전화·메일·연락 칸
    이름) 앞 낱말, 약한 이름과 이어진 낱말. 연락처 앞 낱말은 흔한 성씨로 시작할 때만 친다(10/18 사용자 정함 (나)).
    넓게 잡기(키워드+쌍점 칸과 near(_near가 돌려준 연락처 가까이) 안): 흔한 성씨로 시작하는 이름 같은 낱말은 직함·괄호·
    구분 글자·번호 위치와 관계없이 이름이다((다)). 이름 아닌 낱말을 잘못 잡을 수 있어 약한 근거로 두고, 이름 아닌 낱말에
    조사가 붙은 것(전화로)은 넓게 잡지 않는다. 직함으로 시작하는 낱말(박사라)은 직함 신호로 찾지 않고 약한 근거로만 둔다.
    """
    runs = _runs(line, start, end)
    lead = line[start:runs[0][0]] if runs else ""
    colon = kw is not None and ":" in lead
    writer = kw is not None and kw[0].startswith(WRITER_WORDS) and not lead.strip(" :")
    eol = eol and (body or colon)
    first = []  # 키워드 뒤 첫 낱말과, 그와 이어진 낱말
    for i, (a, _, names, *_) in enumerate(runs):
        first.append(bool(names) and (i == 0 or (first[-1] and _linked(line, runs[i - 1][1], a))))
    found, nxt = [], None  # nxt: 뒤 낱말이 이름이면 그 근거가 강한지
    for i in reversed(range(len(runs))):  # 뒤 낱말이 이름이면 그와 이어진 앞 낱말도 이름이다.
        a, b, names, titled, noun, head = runs[i]
        linked = nxt is not None and _linked(line, b, runs[i + 1][0])
        title, contact = _signal(line, b, titled)
        last = eol and first[i] and EOL.match(line, b, end) is not None
        strong = (title and not head) or (writer and i == 0) or (colon and (contact or last)) or (linked and nxt)
        wide = not noun and (colon or (near is not None and _inside(near, a)))
        nxt = None
        if names and (strong or last or linked or ((wide or contact) and line[a] in SURNAMES)):
            found.append((a, a + max(map(len, names)), names, strong and not head))
            nxt = strong and not head
    return found


def _near(line):
    """line에서 전화·메일 가까이의 자리를 합친 ([시작들], [끝들]).

    연락처 밖에 문장 끝 부호와 숫자가 없는 SHORT_LINE자 안의 줄(표 행)은 줄 전체다. 그 밖에는 연락처 앞뒤로 낱말을 NEAR_WORDS개
    셀 때까지(부서·업무·직함 낱말은 세지 않고 건너뛰고, 한쪽에 NEAR_STEPS개까지) 넓히되 문장 끝은 넘지 않는다.
    """
    contacts = sorted(m.span() for pattern in (PHONE, EMAIL) for m in pattern.finditer(line))
    if not contacts:
        return [], []
    bare = "".join(line[a:b] for a, b in zip([0] + [e for _, e in contacts], [s for s, _ in contacts] + [len(line)]))
    # 연락처 밖에 숫자가 있는 줄(02707 서울특별시 성북구 정릉로 77 국민대학교 TEL 02-…)은 주소 줄일 수 있어 줄 전체로 보지 않는다.
    # 영문 뒤 점(TEL., 신청서.hwp)은 문장 끝이 아니다.
    if len(line) <= SHORT_LINE and not SENTENCE_END.search(bare) and not re.search("[0-9]", bare):
        return [0], [len(line)]
    ends = [m.start() for m in SENTENCE_END.finditer(line)]  # 문장 끝 자리는 한 번만 구해 bisect로 본다

    def crosses(a, b):
        k = bisect_left(ends, a)
        return k < len(ends) and ends[k] < b

    words = [m.span() for m in WORD.finditer(line)]
    starts = [a for a, _ in words]
    spans = []
    for cs, ce in contacts:
        lo, hi = cs, ce
        i, n, steps = bisect_left(starts, cs) - 1, 0, 0  # 연락처 앞 낱말부터 거꾸로
        while i >= 0 and n < NEAR_WORDS and steps < NEAR_STEPS and not crosses(words[i][1], lo):
            lo, n, i, steps = words[i][0], n + _counted(line[slice(*words[i])]), i - 1, steps + 1
        j, n, steps = bisect_left(starts, ce), 0, 0  # 연락처 뒤 낱말
        while j < len(words) and n < NEAR_WORDS and steps < NEAR_STEPS and not crosses(hi, words[j][0]):
            hi, n, j, steps = words[j][1], n + _counted(line[slice(*words[j])]), j + 1, steps + 1
        if spans and lo <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], hi))
        else:
            spans.append((lo, hi))
    return [a for a, _ in spans], [b for _, b in spans]


def _counted(word):
    """연락처 가까이를 셀 때 세는 낱말인가. 부서·업무·직함·이름 아닌 낱말(교학팀, 장학, 담당, 조교)은 세지 않는다.
    학교·대학으로 끝나는 기관 이름은 센다(주소 줄 '… 정릉로 77 국민대학교 TEL. 02-…'의 정릉로까지 넓히지 않게)."""
    dept = word.endswith(("팀", "처", "단", "센터", "과", "부", "장", "담당"))
    return not (len(word) < 2 or word in NOT_NAMES or dept or TITLE_LIKE.fullmatch(word))


def _inside(near, pos):
    i = bisect_right(near[0], pos) - 1
    return i >= 0 and pos < near[1][i]


def _runs(line, start, end):
    """line[start:end]의 이름 후보 낱말 [(시작, 끝, 이름들, 직함·에게·께를 뗐는지, 이름 아닌 낱말+조사인지, 직함으로 시작하는지)].

    부서·직함·이음 낱말(또는·혹은)과 LONG_RUN보다 긴 덩어리는 뺀다. 붙여 쓴 직함(김가명차장)은 부서 끝 글자('장')를
    보기 전에 뗀다. 끝에 붙은 '과·와'(김가명과 이가명)는 이음 글자로 떼되, 학과(경영학과)와 흔한 성씨로 시작하지 않는
    낱말(시설과)은 떼지 않는다.
    """
    runs = []
    for m in RUN.finditer(line, start, end):
        word = m[0]
        if len(word) > LONG_RUN or word in LINK_WORDS:
            continue
        if _placeholder(line, m):  # 이름이 아닌 낱말로 자리를 남긴다. 빼면 그 뒤 낱말이 '키워드 뒤 첫 낱말'이 된다.
            runs.append((m.start(), m.end(), set(), False, False, False))
            continue
        if word[-1] in "과와" and word[0] in SURNAMES and not word.endswith("학과") and _name_like(word[:-1]):
            word = word[:-1]
        if not _skip(TITLE_END.sub("", word)):
            runs.append((m.start(), m.start() + len(word), *_variants(word), word.startswith(LONG_TITLES)))
    return runs


def _placeholder(line, m):
    """RUN의 낱말 m이 가린 자리([이름] 등) 안의 낱말인가."""
    return m[0] in PLACEHOLDERS and line[m.start() - 1:m.start()] == "[" and line[m.end():m.end() + 1] == "]"


def _glued(line):
    """전화·메일 바로 뒤에 붙은 이름 [(시작, 끝, 이름들, 강한 근거인가)]. OCR은 빈칸을 자주 뺀다('02-000-0000김가명', P8).
    흔한 성씨로 시작하는 한글 덩어리에서 붙은 직함·조사(와 GLUED_TAIL)를 뗀 2~4자 이름만 보고, 찾은 자리만 가린다(약한
    근거, 10/18 사용자 정함). 두 글자는 뒤에 직함·에게·께가 붙을 때만이고(_name_re의 (가)와 같다), '이'+어미(COPULA)는
    이름이 아니다. 숫자에 붙은 다른 낱말(5일까지)은 RUN이 그렇듯 이름이 아니다."""
    found = []
    for m in (*PHONE.finditer(line), *EMAIL.finditer(line)):
        run = GLUED.match(line, m.end())
        if not run or run[0][0] not in SURNAMES or len(run[0]) > LONG_RUN or COPULA.match(run[0]):
            continue
        names, titled, _ = _variants(GLUED_TAIL.sub("", run[0]))
        names = {n for n in names if len(n) > 2 or _signal(line, run.end(), titled)[0]}
        if names:
            found.append((m.end(), m.end() + max(map(len, names)), names, False))
    return found


def _variants(word):
    """(낱말과, 끝에 붙여 쓴 직함·조사를 하나씩 뗀 것 가운데 이름 같은 것들, 직함·에게·께를 뗐는지, 이름 아닌 낱말+조사인지).

    뗀 앞이 이름 아닌 낱말일 때, 낱말이 네 글자 이상이거나 뗀 것이 두 글자 이상이면(이메일로, 학생에게, 교학팀으로) 이름이
    없다. 세 글자에 한 글자 조사면(이하은, 이상은, 공지은, 전화로) 이름일 수 있어 남긴다. 그 조사가 이름 끝에 드문
    것(은·이·도 밖, 전화로·서류는)이면 셋째 값을 참으로 둔다. 은·이·도(이하은, 이전도)는 이름 끝에 흔하다.
    """
    names, titled, whole = set(), False, len(word)
    while len(word) >= 2:
        if _name_like(word):
            names.add(word)
        m = STRIP.search(word)
        if not m:
            break
        titled |= m[0] in TO_PERSON
        word = word[:m.start()]
        if len(word) >= 2 and (word in NOT_NAMES or _skip(word)):
            if whole > 3 or len(m[0]) > 1:
                return set(), titled, False
            return names, titled, m[0] not in "은이도"
    return names, titled, False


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
    # 직함으로 시작하는 낱말(선생님께, 박사과정, 학장실)은 뺀다. 세 글자는 직함 뒤가 조사·직함·실·회일 때만 뺀다(박사라,
    # 강사랑, 차장미는 이름일 수 있다).
    titled = word.startswith(LONG_TITLES) and (len(word) != 3 or TITLE_LIKE.fullmatch(word) is not None)
    return len(word) < 2 or word in ORG_WORDS or titled or word.endswith(NAME_ENDS)


def _name_like(word):
    return (
        re.fullmatch("[가-힣]{2,4}", word) is not None and word not in NOT_NAMES and not _skip(word)
        and not word.endswith((*TITLE_SET, *ENDINGS))
        and not (len(word) == 4 and word[:2] in NOT_NAMES and word[2:] in NOT_NAMES)  # 이름 아닌 낱말 둘(방문접수)
    )


def _name_re(names):
    """이름 정규식. 두 글자 이름은 앞에 한글이 붙지 않고 뒤에 직함이나 에게·께·께서가 올 때만 맞는다(10/18 사용자 정함
    (가). 이수증, 모집 정원 30명, 정원은 20명, 이수 학점을 깨지 않는다). 네 글자 이상 이름은 앞에 한글이 붙지 않고 뒤에
    한글이 오면 조사·직함일 때만 맞는다(목록에 든 창업지원이 창업지원단을 깨지 않는다). 세 글자 이름은 어디서나 맞는다."""
    names = {n for n in names if len(n) >= 2 and n not in NOT_NAMES}
    if not names:
        return None
    parts = [re.escape(n) for n in sorted(n for n in names if len(n) == 3)]
    if long := sorted((n for n in names if len(n) > 3), key=len, reverse=True):
        parts.insert(0, rf"(?<![가-힣])(?:{'|'.join(map(re.escape, long))})(?=(?:{PARTICLES}|{TITLES})|(?![가-힣]))")
    if short := sorted(n for n in names if len(n) == 2):
        parts.append(rf"(?<![가-힣])(?:{'|'.join(map(re.escape, short))})(?= ?{TITLE_AFTER}|에게|께)")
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
        if URL_PHONE.search(plain) or URL_QUERY_PHONE.search(plain) or EMAIL.search(plain) or (rx and rx.search(plain)):
            return True
    return False


def _plain(text):
    """(가리기용 사본, 사본 글자마다 원문의 (시작, 끝) 자리).

    글자 묶음(바탕 글자와 뒤에 붙는 결합 글자·한글 중성·종성 자모)마다 NFKC를 해서, 자모를 풀어 쓴 이름(NFD)도 모아
    읽는다. 서식·제어 글자(Cc·Cf, 줄바꿈은 둔다), 결합 문자(Mn), 빈칸 모양 글자·변형 선택자는 빈칸으로 바꾸지 않고
    지운다. 빈칸으로 바꾸면 '홍<U+200B>길동'이 '홍 길동'이 되어 이름 목록과 맞지 않는다. NFKC를 해도 그대로인 글자
    (ASCII, 완성형 한글)는 묶음째 옮긴다(긴 본문이 빨라진다).
    """
    plain, where, start, n = [], [], 0, len(text)
    while start < n:
        m = PLAIN.match(text, start)
        end = m.end() if m else start
        if end < n and _joins(text[end]):  # 뒤 결합 글자와 묶을 마지막 글자는 아래에서 묶음으로 본다
            end -= 1
        if end > start:
            plain.append(text[start:end])
            where += zip(range(start, end), range(start + 1, end + 1))
            start = end
            continue
        end = start + 1
        while end < n and _joins(text[end]):
            end += 1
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
        or (c != "\n" and unicodedata.category(c) in ("Cc", "Cf", "Mn"))
    )


def _names(data_dir, test_data=False):
    """(가리기에 쓸 이름 집합, 새로 더한 이름 수). state/names.txt에 boards.yaml 모든 게시판 원본 머리 칸의 이름을 더해 쓴다.

    이번 실행의 --boards 밖 게시판의 이름도 다른 글을 가린다. 사람이 넣은 줄도 남긴다. 시험 데이터 가공(test_data)은
    test-raw/의 머리 칸도 본다(작업 목록 P7). UTF-8로 읽지 못하면 이름을 덜 가린 채 쓰지 않게 멈춘다.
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
        roots = ("raw", "test-raw") if test_data else ("raw",)
        for page in [p for root in roots for p in sorted((data_dir / root / board["key"]).glob("*/detail.html"))]:
            try:
                soup = BeautifulSoup(page.read_bytes(), "html.parser")
            except OSError:  # 읽기(process)가 읽지 못한 원본으로 알린다.
                continue
            # 머리 칸은 앞 5개까지 본다(본문에 붙여 넣은 머리도 이름이다). 칸도 머리마다 5개까지다.
            for head_css, cell_css, label in WRITERS[board["engine"]]:
                for head in soup.select(head_css, limit=5):
                    for cell in head.select(cell_css, limit=5):
                        limit = CELL_MAX if label is None else 2 * CELL_MAX
                        raw = cell.get_text()  # 본문을 삼킨 칸은 글자마다 도는 clean 전에도 거른다
                        text = clean(raw) if len(raw) <= 5 * limit else ""
                        if len(text) <= limit:
                            found |= _cell_names(_plain(text)[0], label)
    _swap_in(path, "".join(f"{n}\n" for n in sorted(kept | found)))
    return clean_names(kept | found), len(found - kept)


def _cell_names(text, label):
    """머리 칸 글 하나에서 이름. 칸 이름이 있는 칸(본교 담당자)은 칸 이름 뒤 낱말에서 붙여 쓴 직함(김가명주무관)을 떼고
    부서 낱말을 뺀다. 없는 칸은 끝의 직함·괄호를 뗀 칸 글 전체가 흔한 성씨로 시작하는 이름 같은 한 낱말일 때만이다."""
    if label is None:
        name = CELL_TAIL.sub("", text)
        return {name} if name[:1] in SURNAMES and _name_like(name) else set()
    if not text.startswith(label):
        return set()
    words = (TITLE_END.sub("", w) for w in RUN.findall(text, len(label)))
    return {w for w in words if 2 <= len(w) <= 4 and w not in NOT_NAMES and not _skip(w)}


def _swap_in(path, text):
    """임시 파일에 쓴 뒤 바꿔 끼운다. 쓰다 끊겨도 반쯤 쓴 파일이 남지 않는다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
