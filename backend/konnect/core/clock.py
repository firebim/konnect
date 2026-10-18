"""지금 시각(server.md S1). '오늘'·'올해'는 한국 시간이다(account 4-6절, programs 4-2절).

시험이 바꿔 끼우므로 `from konnect.core import clock` 뒤 `clock.now()`로 부른다.
"""

from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))  # 한국은 서머타임이 없어 고정 +9시간이다.


def now():
    return datetime.now(KST)
