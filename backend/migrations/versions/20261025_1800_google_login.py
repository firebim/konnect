"""google login: users.google_sub와 모든 구글 계정을 받는 이메일 제약(결정 2026-10-25-google-oauth-login, account 명세 4-1·7절)

Revision ID: 8c3e5a7f1d24
Revises: 61c14cc54de9
Create Date: 2026-10-25 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '8c3e5a7f1d24'
down_revision: Union[str, Sequence[str], None] = '61c14cc54de9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (테이블, 칸, 옛 제약 이름, 새 제약 이름). CHECK 안의 값을 바꾸면 이름도 바꾼다(alembic check가 이름으로만 견준다).
CHECKS = [
    ('users', 'email', 'ck_users_email', 'ck_users_address'),
    ('objection_holds', 'email', 'ck_objection_holds_email', 'ck_objection_holds_address'),
    ('report_holds', 'writer_email', 'ck_report_holds_writer_email', 'ck_report_holds_writer_address'),
]


def _address(column: str) -> str:
    # core/tables/__init__.py의 address_check와 같다. 마이그레이션은 앱 코드를 불러오지 않는다.
    return (
        f"{column} ~ '^[a-z0-9]+@gmail\\.com$' OR ({column} ~ '^[!-?A-~]+@[a-z0-9-]+(\\.[a-z0-9-]+)+$'"
        f" AND {column} = lower({column}) AND {column} !~ '@(gmail|googlemail)\\.com$')"
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("SET LOCAL lock_timeout = '5s'")  # 오래 열린 거래 뒤에서 기다리며 users를 쓰는 요청을 모두 세우지 않는다
    op.add_column('users', sa.Column('google_sub', sa.Text(), nullable=True))
    op.create_unique_constraint(op.f('uq_users_google_sub'), 'users', ['google_sub'])
    for table, column, old, new in CHECKS:
        op.drop_constraint(op.f(old), table, type_='check')
        op.create_check_constraint(op.f(new), table, _address(column))


def downgrade() -> None:
    """Downgrade schema. Gmail 밖의 주소가 이미 들어 있으면 옛 제약을 만들지 못하고 거래째 되돌려진다.
    그 계정을 먼저 지운다(사람이 지우면 동의·세션 같은 딸린 줄이 걸리므로 탈퇴 처리로 지운다)."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    for table, column, old, new in CHECKS:
        op.drop_constraint(op.f(new), table, type_='check')
        op.create_check_constraint(op.f(old), table, f"{column} ~ '^[a-z0-9]+@gmail\\.com$'")
    op.drop_constraint(op.f('uq_users_google_sub'), 'users', type_='unique')
    op.drop_column('users', 'google_sub')
