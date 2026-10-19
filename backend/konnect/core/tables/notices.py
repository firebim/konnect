"""공지 테이블 다섯(collect 명세 8-2절). collect 적재(collect-process.md P9)가 쓰고 programs·community·notify가 읽는다.

칸·자료형·키·값 제한은 collect 8-1·8-2절이 기준이다. 칸을 바꾸면 새 마이그레이션으로 맞추고, 적재를 시작한 뒤에는
이용자 데이터가 notices.id를 가리키므로 테이블을 지우고 다시 만들지 않는다(8-1절).
CHECK 안의 값을 바꾸면 이름도 바꾼다(alembic check가 CHECK를 이름으로만 견준다). tests/test_tables_notices.py가
코드의 값(extract/facts.py CATEGORIES, crawler/files.py COUNTS)이 모두 들어가는지 본다.
"""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

from konnect.core.tables import metadata


def _one_of(column, values):
    return f"{column} IN ({', '.join(f"'{v}'" for v in values)})"


# 모집 시작·마감. 시각이 없는 마감(그날 끝까지)과 있는 마감을 가르려고 날짜 자료형이 아니라 글자로 둔다(8-2절).
_APPLY_DATE = "'^[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2})?$'"

boards = Table(
    "boards",
    metadata,
    Column("key", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("site", Text, nullable=False),
    Column("engine", Text, nullable=False),
    Column("template", Text, nullable=False),
    Column("list_url", Text, nullable=False),
    Column("enabled", Boolean, nullable=False),
    Column("files", Boolean, nullable=False),
)

crawl_runs = Table(
    "crawl_runs",
    metadata,
    Column("started_at", DateTime(timezone=True), primary_key=True),
    Column("finished_at", DateTime(timezone=True)),
    Column("step", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("new_posts", JSONB, nullable=False),
    Column("requests", Integer, nullable=False),
    Column("errors", JSONB, nullable=False),
)

notices = Table(
    "notices",
    metadata,
    # BY DEFAULT라 이사(base 3-5절) 때 번호를 그대로 넣을 수 있다.
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("board_key", Text, ForeignKey("boards.key"), nullable=False),
    Column("post_no", Text, nullable=False),
    # 새 공지는 번호를 먼저 받아(nextval) id와 rep_id에 같이 넣는다.
    Column("rep_id", BigInteger, ForeignKey("notices.id"), nullable=False),
    Column("series_key", Text),
    Column("title", Text),
    Column("posted_at", Date),
    Column("dept", Text, nullable=False),
    Column("board_label", Text),
    Column("url", Text),
    Column("raw_path", Text, nullable=False),
    Column("is_pinned", Boolean, nullable=False),
    Column("category", Text),
    Column("info_location", Text),
    Column("template_unknown", Boolean, nullable=False),
    Column("test_data", Boolean, nullable=False),
    Column("fetched_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("board_key", "post_no"),
    CheckConstraint(
        _one_of("category", ("장학", "취업·인턴", "국제교류", "교내활동", "학사·전공", "한국어·문화", "화면에서 뺌")),
        name="category",
    ),
    CheckConstraint(
        _one_of("info_location", ("본문", "이미지만", "첨부만", "링크만", "원문 확인 필요")), name="info_location"
    ),
)

notice_files = Table(
    "notice_files",
    metadata,
    Column("notice_id", BigInteger, ForeignKey("notices.id"), primary_key=True),
    Column("ord", Integer, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("name", Text),
    Column("type", Text),
    Column("size", Integer),
    Column("status", Text, nullable=False),
    Column("has_text", Boolean, nullable=False),
    CheckConstraint(_one_of("status", ("받음", "건너뜀", "허가 필요", "받지 않는 위치", "실패")), name="status"),
)

notice_facts = Table(
    "notice_facts",
    metadata,
    Column("notice_id", BigInteger, ForeignKey("notices.id"), primary_key=True),
    Column("apply_start", Text),
    Column("apply_end", Text),
    Column("facts", JSONB, nullable=False),
    Column("model", Text, nullable=False),
    Column("prompt_version", Text, nullable=False),
    Column("extracted_at", DateTime(timezone=True), nullable=False),
    CheckConstraint(f"apply_start ~ {_APPLY_DATE}", name="apply_start"),
    CheckConstraint(f"apply_end ~ {_APPLY_DATE}", name="apply_end"),
)
