"""account 테이블(account 명세 7절) 가운데 로그인·가입·내 정보에 쓰는 일곱(server.md S5)과 경고·해지 알림·이의 셋(S31).

동문 정보·파기 요청(S33)은 그 작업이 이 파일에 더한다.
시각은 DB now()가 아니라 clock.now()로 넣는다(가짜 시계, S1). ops_queue와 경고·해지 알림은 사람이 SQL 편집기로 넣으므로
기본값을 둔다(5-1절).
연쇄 삭제를 걸지 않는다. delete_user(4-8절)가 동의·세션·경고·해지 알림을 먼저 지우고 users 줄을 지운다.
해시와 키(token_hash, email_key, code_hash, email_hash)는 16진 글자다. 원래 주소나 번호가 잘못 들어가지 않게 token_hash 밖의 셋은
CHECK로 막는다(token_hash는 원래 토큰과 모양이 같을 수 있다).
jsonb 칸은 none_as_null로 None을 JSON 'null'이 아니라 빈 값으로 넣는다.
CHECK 안의 값을 바꾸면 이름도 바꾼다(alembic check가 CHECK를 이름으로만 견준다).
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
    Numeric,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from konnect.core.tables import metadata

_HEX = "'^[0-9a-f]{64}$'"  # HMAC-SHA256 hexdigest

users = Table(
    "users",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("email", Text, nullable=False, unique=True),  # normalize_email로 정리한 주소(4-1절)
    Column("role", Text, nullable=False),
    # 온보딩 전에는 이름과 학적이 비어 있다. 학과는 11/6 뒤 없는 사람이 있다(4-6절).
    Column("name", Text),
    Column("department", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("terms_version", Text, nullable=False),
    Column("terms_agreed_at", DateTime(timezone=True), nullable=False),
    Column("onboarded_at", DateTime(timezone=True)),
    Column("notify_deadline", Boolean, nullable=False),
    Column("is_intl", Boolean, nullable=False),
    Column("academic_status", Text),
    Column("grad_plan_year", Integer),
    Column("grad_plan_term", Integer),
    Column("semesters_done", Integer),
    Column("adm_year", Integer),  # 재학생·졸업생 모두
    Column("gpa", Numeric(3, 2)),
    Column("credits", Integer),
    Column("langs", JSONB(none_as_null=True), nullable=False),
    Column("topik", Integer),
    Column("income", Integer),
    Column("scholarships", ARRAY(Text), nullable=False),
    Column("interests", ARRAY(Text), nullable=False),
    Column("purposes", ARRAY(Text), nullable=False),
    Column("alum_grad_year", Integer),
    Column("alum_grad_term", Integer),
    Column("career", JSONB(none_as_null=True)),
    Column("photo_path", Text),
    Column("alumni_share_reask", Boolean, nullable=False),
    # 마지막 로그인 시각·IP 칸은 두지 않는다(4-4절).
    CheckConstraint(r"email ~ '^[a-z0-9]+@gmail\.com$'", name="email"),
    CheckConstraint("role IN ('student', 'alumni')", name="role"),
)

# [선택] 동의·거두기를 한 줄씩 쌓는다. 지금 상태는 kind마다 마지막 줄이다(4-5절).
consents = Table(
    "consents",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("agreed", Boolean, nullable=False),
    Column("department", Text),  # alumni_share 줄에 그때의 받는 학과
    Column("at", DateTime(timezone=True), nullable=False),
    CheckConstraint("kind IN ('opt_info', 'opt_career', 'alumni_share')", name="kind"),
)

# 요청이 와도 고쳐 쓰지 않는다. 연장은 쿠키로만 한다(4-4절).
sessions = Table(
    "sessions",
    metadata,
    Column("token_hash", Text, primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id"), nullable=False),
    Column("max_expires_at", DateTime(timezone=True), nullable=False),  # 로그인 + 1년
)

# 이메일 칸이 없다. email_key = HMAC(AUTH_SECRET, 정리한 주소)(4-1절).
login_codes = Table(
    "login_codes",
    metadata,
    Column("email_key", Text, primary_key=True),
    Column("code_hash", Text),  # 유효 시간이 지나면 빈 값(4-2절)
    Column("code_expires_at", DateTime(timezone=True), nullable=False),
    Column("sent_at", DateTime(timezone=True), nullable=False),
    Column("wrong_count", Integer, nullable=False),
    Column("last_wrong_at", DateTime(timezone=True)),
    Column("locked_until", DateTime(timezone=True)),
    CheckConstraint(f"email_key ~ {_HEX}", name="email_key"),
    CheckConstraint(f"code_hash ~ {_HEX}", name="code_hash"),
)

# 해지된 날부터 6개월 다시 가입을 거절한다(4-9절). 지난 기록이 지워지기 전에 다시 해지돼도 겹치지 않게 해지 시각까지 키로 둔다.
termination_records = Table(
    "termination_records",
    metadata,
    Column("email_hash", Text, primary_key=True),  # HMAC(EMAIL_HASH_KEY, 정리한 주소)
    Column("reason", Text, nullable=False),
    Column("notified_at", DateTime(timezone=True), nullable=False),
    Column("terminated_at", DateTime(timezone=True), primary_key=True),
    Column("expires_at", Date, nullable=False),  # 해지된 날 + 6개월
    CheckConstraint(f"email_hash ~ {_HEX}", name="email_hash"),
)

# 인증번호 메일 사본 지우기 남음 표시(4-2절, S8 ②).
mail_cleanup = Table(
    "mail_cleanup",
    metadata,
    Column("since", DateTime(timezone=True), primary_key=True),
    Column("last_try_at", DateTime(timezone=True), nullable=False),
    Column("alerted", Boolean, nullable=False),
)

# Supabase 기간의 운영 일(5-1절). 개발 담당이 SQL 편집기에서 넣고 서비스가 처리한 뒤 지운다(S30).
ops_queue = Table(
    "ops_queue",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("action", Text, nullable=False),
    Column("email", Text),  # 사람이 적은 그대로다. 처리 전에 normalize_email로 정리한다(S30)
    Column("args", JSONB(none_as_null=True), nullable=False, server_default=text("'{}'::jsonb")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("error", Text),
    CheckConstraint(
        "action IN ('purge-test-accounts', 'terminate', 'objection-result', 'fix-department')", name="action"
    ),
)

# 경고(4-7절). 다시 어겼는지 보는 데 쓰고 탈퇴·해지 때 지운다.
account_warnings = Table(
    "account_warnings",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id"), nullable=False),
    Column("reason", Text, nullable=False),
    Column("warned_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

# 해지 알림(4-7·4-9절). 이의를 받으면 objection_at을 적는다. 이 줄이 있는 사람이 지워지면 delete_user가 해지를 판정한다(S31).
termination_notices = Table(
    "termination_notices",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("reason", Text, nullable=False),
    Column("notified_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("objection_at", DateTime(timezone=True)),
)

# 이의 검토 중 탈퇴(4-9절). 결과(objection-result, S32)가 나올 때까지 둔다. users 줄이 지워진 뒤에도 남아 외래 키가 없다.
objection_holds = Table(
    "objection_holds",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("email", Text, nullable=False),  # users.email(정리한 주소)을 옮긴다. 결과를 알리려고
    Column("reason", Text, nullable=False),
    Column("notified_at", DateTime(timezone=True), nullable=False),
    Column("objection_at", DateTime(timezone=True), nullable=False),
    Column("withdrawn_at", DateTime(timezone=True), nullable=False),
    CheckConstraint(r"email ~ '^[a-z0-9]+@gmail\.com$'", name="email"),  # users.email과 같다(S6 보안 리뷰)
)
