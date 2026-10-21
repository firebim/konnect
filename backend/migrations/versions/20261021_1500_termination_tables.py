"""termination tables: 경고·해지 알림·이의 검토 보관 테이블 셋(account 명세 7절, server.md S31)

Revision ID: b7c41e9a2d53
Revises: 801edb898260
Create Date: 2026-10-21 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c41e9a2d53'
down_revision: Union[str, Sequence[str], None] = '801edb898260'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('objection_holds',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('email', sa.Text(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('notified_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('objection_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('withdrawn_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("email ~ '^[a-z0-9]+@gmail\\.com$'", name=op.f('ck_objection_holds_email')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_objection_holds'))
    )
    op.create_table('account_warnings',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('warned_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_account_warnings_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_account_warnings'))
    )
    op.create_table('termination_notices',
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('notified_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('objection_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_termination_notices_user_id_users')),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_termination_notices'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('termination_notices')
    op.drop_table('account_warnings')
    op.drop_table('objection_holds')
