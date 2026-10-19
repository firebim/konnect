"""programs DB 읽기·쓰기(programs 명세 9절). 지금은 다른 모듈이 부르는 지우기 둘(4-9절, server.md S22)만 있다."""

from konnect.core.tables.programs import program_views, saved_programs, task_checks


def forget_user(conn, user_id):
    """탈퇴·해지(account delete_user)가 부른다. 조회 기록도 개인정보라 지우고 그만큼 조회 수가 준다(4-9절).

    users 줄을 FOR UPDATE로 잠근 거래 안에서 부른다. 아니면 그사이 같은 사람의 새 줄이 들어와 users 삭제가 막힌다(S17).
    """
    forget_student_plans(conn, user_id)
    conn.execute(program_views.delete().where(program_views.c.user_id == user_id))


def forget_student_plans(conn, user_id):
    """졸업생으로 바꿀 때 account가 부른다. 담기·체크만 지우고 조회 기록은 둔다(4-9절, DIFF-181).

    역할을 바꾸는 UPDATE 뒤에 같은 거래에서 부른다. 담기·체크 쪽은 users 줄을 FOR SHARE로 읽어 재학생인지 본다(S26).
    """
    for table in (saved_programs, task_checks):
        conn.execute(table.delete().where(table.c.user_id == user_id))
