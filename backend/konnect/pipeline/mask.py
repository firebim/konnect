"""개인정보 가리기. 학생에게 담당자 이름·부서는 필요 없고 연락처만 있으면 된다(10/25 사용자).

1. 연락처 줄(전화·메일이 있는 줄, '담당·문의·연락처'가 든 짧은 줄)은 글에서 통째로 뺀다. 그 줄의 사무실 전화와 메일만
   contacts로 따로 모아 화면에 '담당자 연락처'로 보인다(공용 휴대폰도 있어 휴대폰도 넣는다, 10/25 사용자).
   다만 공지 요약을 채울 정보는 살린다(10/31 사용자): 전화·메일·깨진 연락처가 없는 우편 주소와 안내 문장은 남기고,
   '/'·'★'로 이어 쓴 줄은 연락처·문의 조각만 뺀다. OCR로 깨진 연락처('02)91-6477')가 든 줄은 문장이어도 뺀다.
2. 남은 글에서 전화·메일·주민등록번호·학번 모양을 [전화]·[이메일]·[주민번호]·[학번]으로 바꾼다.
사람 이름은 가리지 않는다(10/25 사용자: 필요 없음. llm-x는 학교 연구실 컴퓨터에서 직접 돌린다).
AI로 보내기 직전에는 text_ok로 한 번 더 본다.
"""

import re
import unicodedata

SEP = r"[^0-9A-Za-z가-힣\n]{0,3}"
AREA = r"(?:\+82" + SEP + r"(?:0" + SEP + r")?|0)(?:2|[3-6][1-5]|1[016-9]|[5-8]0[0-9]?)"
PHONE = re.compile(
    rf"(?<![0-9])(?:{AREA}{SEP}[0-9]{{3,4}}{SEP}[0-9]{{4,5}}|\+[0-9]{{1,3}}[ .-][0-9]{{1,4}}[ .-][0-9]{{3,4}}[ .-][0-9]{{4}}"
    # ☎·내선 뒤 3~4자리는 번호가 더 이어지지 않을 때만(10/26: '☎ 031-789-7621'이 '☎ 031'로 잡혀 뒤 번호가 남았다)
    rf"|1[5-8][0-9]{{2}}-[0-9]{{4}}(?!년)"  # 대표번호(1588-9090). 하이픈으로 이은 것만(1500~2000명·1600-2000년 같은 수는 아님)
    rf"|910{SEP}[0-9]{{4}}|(?:내선(?:번호)?|☎|tel\.?)\s*:?\s*[0-9]{{3,4}}(?![-.\s]?[0-9]))(?![0-9])", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+ ?(?:@|\(at\)|\[at\]) ?(?![0-9.]+x\.)(?:[A-Za-z0-9-]+ ?[.。] ?)+[A-Za-z]{2,}(?![A-Za-z0-9-])")
WIDE_EMAIL = re.compile(r"[\w.%+-]+@(?:[\w-]+\.)+(?:com|net|org|edu|gov|kr)(?![A-Za-z0-9-])", re.I)
RRN = re.compile(r"(?<![0-9])[0-9]{6}[^0-9A-Za-z가-힣\n]{1,3}[1-4][0-9]{6}(?![0-9])")
STUDENT_NO = re.compile(r"(?<=학번)(?:[^0-9가-힣\n]|[은는이가을를]|성명){0,6}([0-9]{5,})(?![0-9])")
ROSTER_NO = re.compile(r"(?<=[가-힣][O○*][가-힣]\s)20[0-9]{6}(?![0-9])|(?<=[가-힣][O○*]\s)20[0-9]{6}(?![0-9])")  # 일부 가린 이름 뒤 8자리 학번(10/26: 979 선발 명단)
CONTACT = re.compile(r"담당|문의|연락처|작성자|글쓴이|☎|전화|이메일|e-?mail|tel\b|fax|팩스", re.I)
INQUIRY = re.compile(r"문의|연락처|담당자|담당부서|담당\s*[:：]|작성자|글쓴이|☎|tel\b|fax|팩스|contacts?\b", re.I)  # 문의처 줄
HOW = re.compile(r"제출|접수|신청|지원|보내|발송|송부|응모|방문|우편|수령|전달")  # 신청·제출 방법 줄
SHORT = 60  # 연락처 낱말만 있고 전화·메일이 없는 줄은 이보다 짧을 때만 연락처 줄로 본다(긴 줄은 신청 방법 같은 본문이다)
# 연락처 줄에서도 살리는 것(10/31 사용자: 공지 요약을 채울 정보가 연락처와 같은 줄이라 함께 지워지지 않게)
POSTAL = re.compile(r"\(\d{5}\)|[가-힣]+[시구]\s+[가-힣0-9]+(?:로|길)\s*\d")  # 우편 접수 주소(기관 주소)
SENTENCE = re.compile(r"(?:다|요|가능|바람|것|됨|함)[.)\]]*\s*$")  # 안내 문장('…담당자에게 확인 받은 후 이용 가능')
GARBLED = re.compile(r"\d{2,4}\s*[)\-.]\s*\d{2,4}\s*[-.]\s*\d{3,4}|\d{3,4}\s*[-.]\s*\d{4}|[A-Za-z0-9]\.(?:ac\.kr|co\.kr|com|net|kr)\b|@")  # OCR로 깨진 연락처
PIECES = re.compile(r"\s+/\s+|\s*[★☆■□▶▷●○◆◇※]\s*")  # 한 줄에 여러 내용을 이어 쓸 때의 나눔 표


def plain(text):
    """폭 없는 글자를 지우고 NFKC로 맞춘 사본(가리기 정규식을 비껴가는 글자를 없앤다)."""
    return unicodedata.normalize("NFKC", "".join(c for c in text if unicodedata.category(c) != "Cf"))


def split_contacts(text):
    """(연락처 줄을 뺀 글, [전화·메일]). 연락처 줄은 전화·메일이 있거나 연락처 낱말이 든 짧은 줄이다."""
    if not text:
        return text, []
    kept, contacts = [], []
    for line in plain(text).split("\n"):
        phones, mails = PHONE.findall(line), EMAIL.findall(line) + WIDE_EMAIL.findall(line)
        if phones or mails or (CONTACT.search(line) and len(line) < SHORT):
            contacts += [p.strip() for p in phones] + [m.replace(" ", "") for m in mails]
            # 문의처가 아닌 신청·제출 줄('포트폴리오를 이메일로 제출')과 '담당 교수 추천' 같은 줄은 남긴다. 번호·주소는 mask_line이 가린다
            # (10/26: 연락처 줄로 잘린 뜻 있는 줄 22개)
            if not INQUIRY.search(line) and (HOW.search(line) or not (phones or mails)):
                kept.append(line)
            elif not (phones or mails or GARBLED.search(line)) and (POSTAL.search(line) or SENTENCE.search(line)):
                kept.append(line)  # 전화·메일이 없는 우편 주소와 안내 문장
            elif len(pieces := [p for p in PIECES.split(line) if p.strip()]) > 1 and (rest := [
                    p.strip() for p in pieces if re.search(r"[가-힣A-Za-z]{2}", p) and not _contact_piece(p)]):
                kept.append(" / ".join(rest))  # '★ 비교과시간인정: 1시간 이내 / ★ 문의: ☎ …'에서 앞 조각
        else:
            kept.append(line)
    return "\n".join(kept), contacts


def _contact_piece(piece):
    return bool(PHONE.search(piece) or EMAIL.search(piece) or WIDE_EMAIL.search(piece) or GARBLED.search(piece)
                or INQUIRY.search(piece) or CONTACT.search(piece))


def mask_text(text):
    """연락처 줄을 뺀 글에서 남은 전화·메일·주민번호·학번을 가린다."""
    return mask_line(split_contacts(text)[0]) if text else text


def mask_line(text):
    """줄을 빼지 않고 전화·메일·주민번호·학번만 가린다(AI 결과의 한 줄 칸에 쓴다)."""
    if not text:
        return text
    text = plain(text)
    for rx, label in ((PHONE, "[전화]"), (EMAIL, "[이메일]"), (WIDE_EMAIL, "[이메일]"), (RRN, "[주민번호]")):
        text = rx.sub(label, text)
    text = ROSTER_NO.sub("[학번]", text)
    return STUDENT_NO.sub(lambda m: m[0].replace(m[1], "[학번]"), text)


def mask_post(post):
    """글 하나(제목·부서·라벨·본문·포스터·첨부 글자)를 가린 새 dict와 모은 연락처(contacts). 부서는 버린다."""
    texts = [post.get("body"), *post.get("ocr", [])]
    heads = "\n".join(post.get("head_contacts") or [])  # 본교 글 머리의 ☎ 전화(sites.sy_detail)
    contacts = list(dict.fromkeys(c for t in [*texts, heads] for c in split_contacts(t)[1]))
    # 제목·라벨은 한 줄이라 연락처 줄 빼기를 하지 않는다('…담당자 참석) 안내' 같은 제목이 통째로 지워졌다, 10/25)
    return {**post, "title": mask_line(post.get("title")), "dept": None, "label": mask_line(post.get("label")),
            "body": mask_text(post.get("body")), "ocr": [mask_text(t) for t in post.get("ocr", [])], "contacts": contacts}


def text_ok(text):
    """AI로 보내기 직전 검사: 전화·메일·주민번호·학번 모양이 남았으면 False."""
    p = plain(text)
    squeezed = re.sub(r"\s+", " ", p)
    return not (PHONE.search(squeezed) or EMAIL.search(p) or WIDE_EMAIL.search(p) or RRN.search(squeezed)
                or STUDENT_NO.search(squeezed) or ROSTER_NO.search(p))
