"""여러 엔진의 읽기 코드가 같이 쓰는 처리."""

import unicodedata
from urllib.parse import quote, urldefrag, urljoin, urlsplit


def text_of(tag, css):
    """css로 찾은 첫 태그의 글자(clean을 거친 것). 없거나 비었으면 None."""
    found = tag.select_one(css)
    return (clean(found.get_text()) or None) if found else None


def clean(text):
    """서식·제어 글자(폭 없는 글자, 방향 표시, 소프트 하이픈, NUL 등)를 빼고 공백을 하나로 접는다.

    이런 글자는 개인정보 가리기 정규식을 비껴가고, NUL은 PostgreSQL이 받지 않는다.
    """
    kept = (c for c in text if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf"))
    return " ".join("".join(kept).split())


def links(body, url):
    """본문 링크의 절대 주소(web_url). 글 자신을 가리키는 링크('#', '#top')는 빼고, 같은 주소는 한 번만 둔다.

    다른 곳의 '#' 뒤는 남긴다. 해시 주소를 쓰는 사이트(학교 도서관 등)는 '#' 뒤가 화면 경로라서, 떼면 신청 링크가 첫
    화면이 된다. 정보 위치 "링크만"(6-7절) 판정과 신청 링크에 쓴다.
    """
    found = {}  # 넣은 차례를 지키는 집합. 링크가 수만 개인 글에서도 시간이 링크 수에 비례한다.
    for a in body.select("a[href]"):
        if (href := web_url(a["href"], url)) and urldefrag(href).url != url:
            found[href] = None
    return list(found)


def web_url(href, base):
    """본문의 링크·이미지 주소를 base 기준 절대 주소로 바꾼다. 화면에 내거나 받을 수 없는 주소면 None.

    http·https만 남긴다(javascript:·mailto: 금지). 호스트가 없거나, 호스트에 %xx나 보이지 않는 글자가 있거나, 계정
    자리가 있는 주소(`http://user@example.com`, `http:user@example.com`, `https:user@example.com`,
    `https://user%40example.com/`)는 담당자 메일을 잘못 쓴 것이라 뺀다(board-v2 E형 fixture). 앞의 제어 글자와 중간의 탭·줄바꿈은 브라우저처럼 떼고 본
    주소를 돌려준다. 'https://[::1' 같은 깨진 주소도 None이다. 링크·이미지 하나 때문에 글을 못 읽으면 안 된다.
    """
    try:
        href = href.strip()
        # 'https:user@example.com'은 글 주소와 같은 https라 상대 주소로 풀려 메일이 경로에 남으므로 합치기 전에 본다.
        written = urlsplit(href)
        parts = urlsplit(urljoin(base, href))
    except ValueError:
        return None
    if written.scheme in ("http", "https") and not written.netloc and "@" in written.path:
        return None  # 'https:/upload/a.png'처럼 메일 모양이 아니면 브라우저처럼 같은 사이트 주소로 둔다.
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        return None
    # 호스트에 %xx, 바꿀 글자(폭 없는 글자 등), 브라우저가 지우거나 바꿔 읽는 글자(결합 글자, 전각 영문, 。)가 있으면
    # 브라우저와 Python이 보는 호스트가 갈린다.
    host = parts.hostname
    if any(c == "%" or _escape(c) != c for c in parts.netloc) or unicodedata.normalize("NFKC", host) != host:
        return None
    if not all(c.isalnum() or c in "-.:" for c in host):
        return None
    return "".join(map(_escape, parts.geturl()))


def _escape(c):
    """화면이 주소로 속성을 깨거나(따옴표·꺾쇠·공백) 주소를 속이는(제어·방향 바꿈·폭 없는 글자) 글자만 %xx로 바꾼다.

    한글·전각 글자·원래 있던 %xx는 그대로 둔다. 개인정보 가리기(P2)가 이 글자로 메일·이름을 찾는다.
    """
    return quote(c) if c.isspace() or c in "\"'<>\\`" or unicodedata.category(c) in ("Cc", "Cf") else c
