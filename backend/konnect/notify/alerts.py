"""알림 줄과 다른 모듈이 부르는 함수(notify 명세 8절, server.md S55~S57)."""

from konnect.core.tables.notify import alerts, chat_viewing, push_subs


def forget_user(conn, user_id):
    """탈퇴·해지 때 그 사람의 알림 줄, 구독, 보는 중 줄을 지운다(5-4절). account delete_user가 부른다."""
    for table in (alerts, push_subs, chat_viewing):
        conn.execute(table.delete().where(table.c.user_id == user_id))
