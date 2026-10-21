"""notify 테이블(notify 명세 7절, server.md S40).

알림함은 부를 때마다 만들고, alerts에는 새 메시지 줄과 읽음·보냄 표시만 둔다(4-1절).
만든 때·누른 때 칸을 두지 않는다(7절, account PLAN-445). 시각은 clock.now()로, 참거짓도 앱이 넣는다(S39와 같다).
세 테이블 모두 계정이 지워지면 함께 지운다. forget_user(5-4절)도 지우지만 빠뜨려도 users 줄을 지울 수 있다.
"""

from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Identity, Table, Text

from konnect.core.tables import metadata

alerts = Table(
    "alerts",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("key", Text, primary_key=True),  # 4-1절 모양. 검사는 API가 한다(6-3절)
    Column("msg_id", BigInteger, ForeignKey("chat_messages.id", ondelete="CASCADE")),  # 새 메시지만 값
    Column("at", DateTime(timezone=True), nullable=False),  # 그 알림의 온 시각. 30일 지우기에 쓴다
    Column("read", Boolean, nullable=False),
    Column("pushed", Boolean, nullable=False),  # 마감 휴대폰 알림을 보냈음(5-3절)
)

push_subs = Table(
    "push_subs",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("endpoint", Text, nullable=False, unique=True),
    Column("p256dh", Text, nullable=False),
    Column("auth", Text, nullable=False),
)

# 지금 대화방을 보고 있는 사람. 한 사람이 한 대화에 한 줄을 덮어쓰고 지난 줄은 지운다(4-3절).
chat_viewing = Table(
    "chat_viewing",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("request_id", BigInteger, ForeignKey("chat_requests.id", ondelete="CASCADE"), primary_key=True),
    Column("until", DateTime(timezone=True), nullable=False, index=True),  # 마지막으로 물은 때 + 8초
)
