"""테이블 모델(base 명세 6-4절). 모듈마다 `core/tables/<모듈>.py`에 SQLAlchemy Core `Table`로 적고 이 MetaData에 모은다.

migrations/env.py가 이 metadata로 `alembic revision --autogenerate`와 `alembic check`를 한다.
모듈 파일을 더하면 이 파일 맨 아래에서 import해야 metadata에 들어간다.
"""

from sqlalchemy import MetaData

# 제약 이름 규칙. 이름이 늘 같아야 마이그레이션이 같은 이름으로 만들고 지운다. CheckConstraint에는 name=을 꼭 준다.
metadata = MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
    }
)

from konnect.core.tables import account, community, notices, notify, programs  # noqa: E402, F401
