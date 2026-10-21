"""alumni destruction tables: 동문 정보 제공 기록·묶음 기록·파기 요청 목록·동문 정보 파일과 consents 인덱스(account 명세 7절, server.md S33)

Revision ID: 61c14cc54de9
Revises: d08e371dd639
Create Date: 2026-10-21 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '61c14cc54de9'
down_revision: Union[str, Sequence[str], None] = 'd08e371dd639'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('alumni_files',
    sa.Column('token_hash', sa.Text(), nullable=False),
    sa.Column('path', sa.Text(), nullable=False),
    sa.Column('department', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('token_hash', name=op.f('pk_alumni_files'))
    )
    op.create_table('alumni_provision_batches',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('department', sa.Text(), nullable=False),
    sa.Column('sent_to', sa.Text(), nullable=False),
    sa.Column('provided_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('count', sa.Integer(), nullable=False),
    sa.Column('fields', postgresql.ARRAY(sa.Text()), nullable=False),
    sa.CheckConstraint("sent_to ~ '^[a-z0-9._-]+@kookmin\\.ac\\.kr$'", name=op.f('ck_alumni_provision_batches_sent_to')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_alumni_provision_batches'))
    )
    op.create_table('destruction_requests',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('department', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('student_no', sa.Text(), nullable=False),
    sa.Column('added_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_destruction_requests_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_destruction_requests'))
    )
    op.create_index('uq_destruction_requests_user_id_department', 'destruction_requests', ['user_id', 'department'], unique=True, postgresql_where=sa.text('user_id IS NOT NULL'))
    op.create_table('alumni_provisions',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('department', sa.Text(), nullable=False),
    sa.Column('sent_to', sa.Text(), nullable=False),
    sa.Column('provided_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('batch_id', sa.BigInteger(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('student_no', sa.Text(), nullable=False),
    sa.CheckConstraint("sent_to ~ '^[a-z0-9._-]+@kookmin\\.ac\\.kr$'", name=op.f('ck_alumni_provisions_sent_to')),
    sa.ForeignKeyConstraint(['batch_id'], ['alumni_provision_batches.id'], name=op.f('fk_alumni_provisions_batch_id_alumni_provision_batches')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_alumni_provisions_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_alumni_provisions'))
    )
    op.create_index(op.f('ix_alumni_provisions_user_id'), 'alumni_provisions', ['user_id'], unique=False)
    op.create_index('ix_consents_user_id_kind_id', 'consents', ['user_id', 'kind', 'id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_consents_user_id_kind_id', table_name='consents')
    op.drop_index(op.f('ix_alumni_provisions_user_id'), table_name='alumni_provisions')
    op.drop_table('alumni_provisions')
    op.drop_index('uq_destruction_requests_user_id_department', table_name='destruction_requests', postgresql_where=sa.text('user_id IS NOT NULL'))
    op.drop_table('destruction_requests')
    op.drop_table('alumni_provision_batches')
    op.drop_table('alumni_files')
