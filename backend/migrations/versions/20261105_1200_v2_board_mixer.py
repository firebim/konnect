"""v2 board mixer: 선후배 모임과 졸업생 행사를 받도록 board_posts 검사 제약 셋을 넓힌다(v2-1106 명세 12-1절, server.md S75)

칸은 더하지 않는다. 운영 중인 코드는 새 값을 쓰지 않으므로 먼저 적용해도 그대로 돈다.

Revision ID: 7d1c4e9a2b60
Revises: 2890841f662d
Create Date: 2026-11-05 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '7d1c4e9a2b60'
down_revision: Union[str, Sequence[str], None] = '2890841f662d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD = [
    ('ck_board_posts_cat', "cat IN ('event', 'job', 'occasion', 'meetup')"),
    ('ck_board_posts_event_author', "(cat = 'event') = (author_id IS NULL)"),
    ('ck_board_posts_job_target', "(cat = 'job') = (target IS NOT NULL)"),
]
NEW = [
    ('ck_board_posts_cat', "cat IN ('event', 'job', 'occasion', 'meetup', 'mixer')"),
    ('ck_board_posts_event_author', "author_id IS NOT NULL OR cat = 'event'"),
    ('ck_board_posts_job_target', "cat = 'event' OR (cat = 'job') = (target IS NOT NULL)"),
]


def _replace(checks) -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")  # 오래 열린 거래 뒤에서 기다리며 Board 요청을 모두 세우지 않는다
    for name, condition in checks:
        op.drop_constraint(op.f(name), 'board_posts', type_='check')
        op.create_check_constraint(op.f(name), 'board_posts', condition)


def upgrade() -> None:
    """Upgrade schema."""
    _replace(NEW)


def downgrade() -> None:
    """Downgrade schema. 선후배 모임이나 졸업생 행사 글이 있으면 옛 제약이 거절해 실패한다. 그 글을 먼저 정리한다."""
    _replace(OLD)
