"""programs 테이블 셋(programs 명세 7절, server.md S22). 사용자가 프로그램에 남긴 기록이다.

program_id는 그때의 프로그램 식별자(notices.id)다. 대표가 바뀌면 읽을 때 rep_id로 지금의 대표를 찾는다(4-1절).
조회 수와 담은 인원은 숫자 칸 없이 그때그때 센다(7절).
시각은 DB now()가 아니라 clock.now()로 넣는다(가짜 시계, S1).
연쇄 삭제를 걸지 않는다. delete_user(account 4-8절)가 users 줄보다 먼저 forget_user(4-9절)로 지운다.
"""

from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, Table, Text

from konnect.core.tables import metadata

# 한 사람이 한 프로그램에 한 줄. 해제하면 줄을 지우고 task_checks는 둔다(4-8절).
saved_programs = Table(
    "saved_programs",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("program_id", BigInteger, ForeignKey("notices.id"), primary_key=True),
    Column("notify", Boolean, nullable=False),  # 프로그램별 마감 알림 값
    Column("saved_at", DateTime(timezone=True), nullable=False),
)

# 상세를 처음 연 기록. 같은 사람이 다시 열어도 줄이 늘지 않는다(4-8절).
program_views = Table(
    "program_views",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("program_id", BigInteger, ForeignKey("notices.id"), primary_key=True),
    Column("viewed_at", DateTime(timezone=True), nullable=False),
)

# 끝낸 준비할 일. 체크를 풀면 줄을 지운다. task_text가 지금 할 일 글자와 다르면 끝내지 않은 것으로 본다(4-8절).
task_checks = Table(
    "task_checks",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("program_id", BigInteger, ForeignKey("notices.id"), primary_key=True),
    Column("task_no", Integer, primary_key=True),  # collect가 뽑은 할 일 순서
    Column("task_text", Text, nullable=False),
    Column("done_at", DateTime(timezone=True), nullable=False),
)
