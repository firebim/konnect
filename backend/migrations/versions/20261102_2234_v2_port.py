"""v2 port: 학회·한 줄 소개·희망 진로, Board 글·반응, 졸업 정보, 피드백, 채용 문의(v2-1106 명세 2절, server.md S59)

추가만 한다. 운영 중인 코드는 새 칸과 표를 모르므로 운영 DB에 먼저 적용해도 깨지지 않는다.

Revision ID: ea5ddfdfbddd
Revises: 8c3e5a7f1d24
Create Date: 2026-11-02 22:34:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'ea5ddfdfbddd'
down_revision: Union[str, Sequence[str], None] = '8c3e5a7f1d24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# core/tables/__init__.py의 SOCIETIES와 같다. 마이그레이션은 앱 코드를 불러오지 않는다.
SOCIETIES = "'E-bizen', 'ITIS', 'SITA', 'X-ville', '한사랑'"

USERS_CHECKS = [
    ('ck_users_society', f"society IN ({SOCIETIES}, '무소속')"),
    ('ck_users_intro', 'char_length(intro) <= 40'),
    ('ck_users_wish', 'char_length(wish) <= 30'),
]


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("SET LOCAL lock_timeout = '5s'")  # 오래 열린 거래 뒤에서 기다리며 users·chat_requests를 쓰는 요청을 모두 세우지 않는다
    op.create_table('board_posts',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('author_id', sa.BigInteger(), nullable=True),
    sa.Column('cat', sa.Text(), nullable=False),
    sa.Column('sub', sa.Text(), nullable=False),
    sa.Column('target', sa.Text(), nullable=True),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('schedule', sa.Text(), nullable=True),
    sa.Column('due', sa.Date(), nullable=True),
    sa.Column('host', sa.Text(), nullable=True),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('hidden_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("cat IN ('event', 'job', 'occasion', 'meetup')", name=op.f('ck_board_posts_cat')),
    sa.CheckConstraint("target IN ('student', 'alumni', 'anyone')", name=op.f('ck_board_posts_target')),
    sa.CheckConstraint("(cat = 'event') = (author_id IS NULL)", name=op.f('ck_board_posts_event_author')),
    sa.CheckConstraint("(cat = 'job') = (target IS NOT NULL)", name=op.f('ck_board_posts_job_target')),
    sa.CheckConstraint('char_length(title) BETWEEN 1 AND 40', name=op.f('ck_board_posts_title')),
    sa.CheckConstraint('char_length(schedule) <= 40', name=op.f('ck_board_posts_schedule')),
    sa.CheckConstraint('char_length(body) BETWEEN 1 AND 1000', name=op.f('ck_board_posts_body')),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], name=op.f('fk_board_posts_author_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_board_posts'))
    )
    op.create_index('ix_board_posts_cat_created_at', 'board_posts', ['cat', 'created_at'], unique=False)
    op.create_table('board_reactions',
    sa.Column('post_id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['board_posts.id'], name=op.f('fk_board_reactions_post_id_board_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_board_reactions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('post_id', 'user_id', name=op.f('pk_board_reactions'))
    )
    op.create_table('grad_credits',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('year', sa.Integer(), nullable=False),
    sa.Column('society', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.CheckConstraint(f'society IN ({SOCIETIES})', name=op.f('ck_grad_credits_society')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_grad_credits'))
    )
    op.create_table('feedback',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('answer', sa.Text(), nullable=True),
    sa.Column('answered_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("kind IN ('feedback', 'inquiry')", name=op.f('ck_feedback_kind')),
    sa.CheckConstraint('char_length(body) BETWEEN 1 AND 1000', name=op.f('ck_feedback_body')),
    sa.CheckConstraint('char_length(answer) <= 500', name=op.f('ck_feedback_answer')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_feedback_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_feedback'))
    )
    op.add_column('users', sa.Column('society', sa.Text(), nullable=True))
    op.add_column('users', sa.Column('intro', sa.Text(), nullable=True))
    op.add_column('users', sa.Column('wish', sa.Text(), nullable=True))
    for name, condition in USERS_CHECKS:
        op.create_check_constraint(op.f(name), 'users', condition)
    op.add_column('chat_requests', sa.Column('board_post_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key(op.f('fk_chat_requests_board_post_id_board_posts'), 'chat_requests', 'board_posts', ['board_post_id'], ['id'], ondelete='SET NULL')
    op.create_check_constraint(op.f('ck_chat_requests_topic'), 'chat_requests', 'program_id IS NULL OR board_post_id IS NULL')


def downgrade() -> None:
    """Downgrade schema. 학회·소개·희망 진로와 Board 글·반응·졸업 정보·피드백이 모두 지워진다."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f('ck_chat_requests_topic'), 'chat_requests', type_='check')
    op.drop_constraint(op.f('fk_chat_requests_board_post_id_board_posts'), 'chat_requests', type_='foreignkey')
    op.drop_column('chat_requests', 'board_post_id')
    for name, _ in USERS_CHECKS:
        op.drop_constraint(op.f(name), 'users', type_='check')
    op.drop_column('users', 'wish')
    op.drop_column('users', 'intro')
    op.drop_column('users', 'society')
    op.drop_table('feedback')
    op.drop_table('grad_credits')
    op.drop_table('board_reactions')
    op.drop_index('ix_board_posts_cat_created_at', table_name='board_posts')
    op.drop_table('board_posts')
