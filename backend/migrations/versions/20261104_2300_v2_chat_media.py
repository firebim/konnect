"""v2 chat media: 대화 글 종류(글·사진·링크), 대화 사진, 신고 사유(v2-1106 명세 11-1절, server.md S70)

추가만 한다. 운영 중인 코드는 새 칸을 모르고 kind 없이 글을 넣으므로 kind에 기본값 'text'를 둔다. 기존 글도 'text'가 된다.

Revision ID: 2890841f662d
Revises: ea5ddfdfbddd
Create Date: 2026-11-04 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '2890841f662d'
down_revision: Union[str, Sequence[str], None] = 'ea5ddfdfbddd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHECKS = [
    ('chat_messages', 'ck_chat_messages_kind', "kind IN ('text', 'image', 'link')"),
    ('reports', 'ck_reports_reason', "reason IN ('abuse', 'harass', 'spam', 'privacy', 'fraud', 'other')"),
    ('reports', 'ck_reports_detail', 'char_length(detail) <= 300'),
]


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("SET LOCAL lock_timeout = '5s'")  # 오래 열린 거래 뒤에서 기다리며 대화·신고 요청을 모두 세우지 않는다
    op.add_column('chat_messages', sa.Column('kind', sa.Text(), server_default='text', nullable=False))
    op.add_column('reports', sa.Column('reason', sa.Text(), nullable=True))
    op.add_column('reports', sa.Column('detail', sa.Text(), nullable=True))
    for table, name, condition in CHECKS:
        op.create_check_constraint(op.f(name), table, condition)
    op.create_table('chat_images',
    sa.Column('message_id', sa.BigInteger(), nullable=False),
    sa.Column('data', sa.LargeBinary(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['message_id'], ['chat_messages.id'], name=op.f('fk_chat_images_message_id_chat_messages'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('message_id', name=op.f('pk_chat_images'))
    )


def downgrade() -> None:
    """Downgrade schema. 대화 사진, 글 종류, 신고 사유가 모두 지워진다."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_table('chat_images')
    for table, name, _ in CHECKS:
        op.drop_constraint(op.f(name), table, type_='check')
    op.drop_column('reports', 'detail')
    op.drop_column('reports', 'reason')
    op.drop_column('chat_messages', 'kind')
