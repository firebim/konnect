"""개인정보 가리기. 학생에게 담당자 이름·부서는 필요 없고 연락처만 있으면 된다(10/25 사용자).

1. 연락처 줄(전화·메일이 있는 줄, '담당·문의·연락처'가 든 짧은 줄)은 글에서 통째로 뺀다. 그 줄의 사무실 전화와 메일만
   contacts로 따로 모아 화면에 '담당자 연락처'로 보인다(공용 휴대폰도 있어 휴대폰도 넣는다, 10/25 사용자).
2. 남은 글에서 전화·메일·주민등록번호·학번 모양과, 이름 목록(state/names.txt, 원본 작성자 칸에서 모음)·그 글의 AI 이름·
   직함(선생님·교수·조교…) 바로 앞 낱말을 [전화]·[이메일]·[주민번호]·[학번]·[이름]으로 바꾼다.
AI로 보내기 직전에는 text_ok로 한 번 더 본다. 이름은 저장소·로그에 남기지 않는다.
"""

import re
import unicodedata

NAMES_FILE = "names.txt"
AI_NAMES = "ai-names"  # state/ai-names/<게시판>/<글>.txt: AI가 그 글에서 찾은 이름(그 글에만 쓴다)
SEP = r"[^0-9A-Za-z가-힣\n]{0,3}"
AREA = r"(?:\+82" + SEP + r"(?:0" + SEP + r")?|0)(?:2|[3-6][1-5]|1[016-9]|[5-8]0[0-9]?)"
PHONE = re.compile(
    rf"(?<![0-9])(?:{AREA}{SEP}[0-9]{{3,4}}{SEP}[0-9]{{4,5}}|\+[0-9]{{1,3}}[ .-][0-9]{{1,4}}[ .-][0-9]{{3,4}}[ .-][0-9]{{4}}"
    rf"|910{SEP}[0-9]{{4}}|(?:내선(?:번호)?|☎|tel\.?)\s*:?\s*[0-9]{{3,4}})(?![0-9])", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+ ?(?:@|\(at\)|\[at\]) ?(?![0-9.]+x\.)(?:[A-Za-z0-9-]+ ?[.。] ?)+[A-Za-z]{2,}(?![A-Za-z0-9-])")
WIDE_EMAIL = re.compile(r"[\w.%+-]+@(?:[\w-]+\.)+(?:com|net|org|edu|gov|kr)(?![A-Za-z0-9-])", re.I)
RRN = re.compile(r"(?<![0-9])[0-9]{6}[^0-9A-Za-z가-힣\n]{1,3}[1-4][0-9]{6}(?![0-9])")
STUDENT_NO = re.compile(r"(?<=학번)(?:[^0-9가-힣\n]|[은는이가을를]|성명){0,6}([0-9]{5,})(?![0-9])")
CONTACT = re.compile(r"담당|문의|연락처|작성자|글쓴이|☎|전화|이메일|e-?mail|tel\b|fax|팩스", re.I)
SHORT = 60  # 연락처 낱말만 있고 전화·메일이 없는 줄은 이보다 짧을 때만 연락처 줄로 본다(긴 줄은 신청 방법 같은 본문이다)
TITLES = ("선생님|교수님|연구교수|교수|조교|주무관|팀장|과장|실장|차장|부장|계장|주임|대리|강사|매니저|행정원|사무관|"
          "센터장|학과장|학장|코디네이터|사서|상담사|연구원|간사|선생|님")
PARTICLES = "께서|께|에게|에서|으로|은|는|이|의|을|를|로|에|가|도|와|과"
TITLED = re.compile(rf"(?<![가-힣])([가-힣]{{2,4}}) ?(?={TITLES})")
NOT_NAMES = set("학생 담당 담당자 학과 학부 대학 대학원 센터 교내 외부 초청 특별 현직 지도 전임 객원 명예 담임 외국인 "
                "원어민 전문 신임 연구 행정 교육 상담 진로 취업 해당 각 우리 모든 학과장 전공 강의 담당교".split())


def plain(text):
    """폭 없는 글자를 지우고 NFKC로 맞춘 사본(가리기 정규식을 비껴가는 글자를 없앤다)."""
    return unicodedata.normalize("NFKC", "".join(c for c in text if unicodedata.category(c) != "Cf"))


def clean_names(names):
    return {p for p in (plain(n).strip() for n in names) if len(p) >= 2}


def split_contacts(text):
    """(연락처 줄을 뺀 글, [전화·메일]). 연락처 줄은 전화·메일이 있거나 연락처 낱말이 든 짧은 줄이다."""
    if not text:
        return text, []
    kept, contacts = [], []
    for line in plain(text).split("\n"):
        phones, mails = PHONE.findall(line), EMAIL.findall(line) + WIDE_EMAIL.findall(line)
        if phones or mails or (CONTACT.search(line) and len(line) < SHORT):
            contacts += [p.strip() for p in phones] + [m.replace(" ", "") for m in mails]
        else:
            kept.append(line)
    return "\n".join(kept), contacts


def mask_text(text, names, words=()):
    """연락처 줄을 뺀 글에서 남은 전화·메일·주민번호·학번과 이름(names·words·직함 앞 낱말)을 가린다."""
    return mask_line(split_contacts(text)[0], names, words) if text else text


def mask_line(text, names, words=()):
    """줄을 빼지 않고 전화·메일·주민번호·학번과 이름만 가린다(AI 결과의 한 줄 칸에 쓴다)."""
    if not text:
        return text
    text = plain(text)
    for rx, label in ((PHONE, "[전화]"), (EMAIL, "[이메일]"), (WIDE_EMAIL, "[이메일]"), (RRN, "[주민번호]")):
        text = rx.sub(label, text)
    text = STUDENT_NO.sub(lambda m: m[0].replace(m[1], "[학번]"), text)
    titled = {m[1] for m in TITLED.finditer(text) if m[1] not in NOT_NAMES}
    every = sorted(clean_names(names) | clean_names(words) | titled, key=len, reverse=True)
    if every:
        alt = "|".join(map(re.escape, every))
        text = re.sub(rf"(?<![가-힣])(?:{alt})(?=$|[^가-힣]|(?:{TITLES}|{PARTICLES}))", "[이름]", text)
    return text


def mask_post(post, names, words=()):
    """글 하나(제목·부서·라벨·본문·포스터·첨부 글자)를 가린 새 dict와 모은 연락처(contacts). 부서는 버린다."""
    texts = [post.get("body"), *post.get("ocr", [])]
    contacts = list(dict.fromkeys(c for t in texts for c in split_contacts(t)[1]))
    return {**post, "title": mask_text(post.get("title"), names, words), "dept": None,
            "label": mask_text(post.get("label"), names, words), "body": mask_text(post.get("body"), names, words),
            "ocr": [mask_text(t, names, words) for t in post.get("ocr", [])], "contacts": contacts}


def text_ok(text, names):
    """AI로 보내기 직전 검사: 전화·메일·주민번호·학번 모양이나 names의 이름이 남았으면 False."""
    p = plain(text)
    squeezed = re.sub(r"\s+", " ", p)
    if PHONE.search(squeezed) or EMAIL.search(p) or WIDE_EMAIL.search(p) or RRN.search(squeezed) \
            or STUDENT_NO.search(squeezed):
        return False
    names = sorted(clean_names(names), key=len, reverse=True)
    return not (names and re.search(rf"(?<![가-힣])(?:{'|'.join(map(re.escape, names))})(?![가-힣])", p))
