"""Alembic 실행 설정(base 명세 6-4절). 대상은 core/tables의 MetaData 하나다.

주소는 MIGRATION_DATABASE_URL이 있으면 그것, 없으면 DATABASE_URL이다. Supabase에 테이블을 만들 때만 개발 담당 PC의
.env에 MIGRATION_DATABASE_URL을 넣고, upgrade head가 끝나면 그 줄을 지운다(README '자주 쓰는 명령').

backend/alembic.ini: 마이그레이션 폴더(migrations), `import konnect`가 되게 backend 폴더를 경로에 넣기(prepend_sys_path),
새 파일 이름 `<날짜>_<시각>_<짧은 영어>.py`(file_template, 예: 20261022_1530_notice_tables.py), 실행 기록 설정.
alembic이 그 파일을 Windows 기본 인코딩(cp949)으로 읽어 한국어를 넣으면 깨지므로 설명은 여기에 둔다.
"""

import os
import sys
from logging.config import fileConfig

from alembic import command, context
from sqlalchemy import make_url

from konnect.core.db import make_engine
from konnect.core.tables import metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

raw_url = os.environ.get("MIGRATION_DATABASE_URL") or os.environ["DATABASE_URL"]
# 찍는 호스트가 실제로 붙는 곳이어야 한다. 주소 뒤 ?host= 등과 PG 환경변수는 호스트를 바꾸고(tests/conftest.py와 같은 조건),
# 비밀번호의 @를 퍼센트 인코딩하지 않으면 비밀번호 조각이 호스트나 make_url 오류 글로 찍힌다. 그래서 찍기 전에 거절한다.
if raw_url.count("@") > 1:
    sys.exit("DB 주소에 @가 둘 이상이라 멈춘다. 비밀번호의 @·: 같은 글자는 퍼센트 인코딩한다(@는 %40).")
url = make_url(raw_url)
if (
    not url.host
    or any(k in url.query for k in ("host", "hostaddr", "service"))
    or any(os.environ.get(n) for n in ("PGHOST", "PGHOSTADDR", "PGSERVICE"))
):
    sys.exit("DB 주소의 호스트를 알 수 없어 멈춘다. 호스트는 주소의 @ 뒤에만 쓰고, 비밀번호의 @·: 같은 글자는 퍼센트 인코딩한다.")
# 어느 DB에 도는지 찍는다(비밀번호는 찍지 않는다). `--sql`은 SQL을 stdout에 내므로 stderr에 찍는다.
print(f"대상 DB 호스트: {url.host}", file=sys.stderr)

if context.is_offline_mode():
    # `alembic upgrade <판>:head --sql`. DB에 붙지 않고 SQL만 뽑는다. Supabase 기간(10/26부터)에 SQL 편집기에서 돌린다.
    context.configure(url=url, target_metadata=metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()
else:
    # 바깥 DB(Supabase)는 .env에 남은 줄로 평소 명령이 잘못 가지 않게, 호스트를 손으로 적어야 돈다(README).
    if url.host != "127.0.0.1":
        if context.get_x_argument(as_dictionary=True).get("target") != url.host:
            sys.exit("개발용 DB(127.0.0.1)가 아니라 멈춘다. 이 DB가 맞으면 -x target=<위 호스트>를 붙인다(README).")
        if getattr(config.cmd_opts, "cmd", (None,))[0] is command.downgrade:
            sys.exit("바깥 DB에는 downgrade를 하지 않는다.")
        if url.query.get("sslmode") not in ("require", "verify-ca", "verify-full"):
            sys.exit("바깥 DB 주소에는 ?sslmode=require(또는 verify-ca·verify-full)를 붙인다. 없으면 암호화 없이 붙을 수 있다.")
    with make_engine(url).connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=metadata,
            # alembic check가 칸 기본값과 CHECK 제약도 견준다. CHECK는 이름으로만 견주므로 안의 조건을 바꾸면
            # 이름도 바꾸거나 시험(test_tables_<모듈>.py)으로 본다.
            compare_server_default=True,
            autogenerate_plugins=["alembic.autogenerate.*", "alembic.ext.checkconstraint_byname"],
        )
        with context.begin_transaction():
            context.run_migrations()
