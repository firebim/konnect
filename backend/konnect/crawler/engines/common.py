"""여러 엔진의 읽기 코드가 같이 쓰는 처리."""

import unicodedata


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
