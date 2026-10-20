"""지금 시각(server.md S1). '오늘'·'올해'는 한국 시간이다(account 4-6절, programs 4-2절).

시험이 바꿔 끼우므로 `from konnect.core import clock` 뒤 `clock.now()`로 부른다.
"""

from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))  # 한국은 서머타임이 없어 고정 +9시간이다.
NOV6 = date(2026, 11, 6)  # '2026-11-06부터' 켜는 기능은 since(NOV6)으로만 가른다(base 5-2절)


def now():
    return datetime.now(KST)


def today():
    return now().date()


def since(day):
    """한국 날짜로 오늘이 day이거나 그 뒤인지."""
    return today() >= day
