"""community 테이블(community 명세 7절, server.md S39). career_checks는 경력 확인(11/6 뒤)을 만들 때 더한다.

program_id는 그때의 프로그램 식별자(notices.id)다. 읽을 때 rep_id·series_key로 묶음을 찾는다(4-2절).
점수·리뷰 수·평균·응답 정보는 숫자 칸 없이 읽을 때 센다(7절). reviews.view_count만 숫자 칸이다.
시각은 DB now()가 아니라 clock.now()로 넣는다(가짜 시계, S1). 참거짓과 수도 앱이 넣는다.
계정 쪽 연쇄 삭제를 걸지 않는다. delete_user(account 4-8절)가 users 줄보다 먼저 forget_user(4-10절)로 지운다.
Board 글·반응(v2-1106 2절)만은 users 줄을 지우면 함께 지워진다(CASCADE).
리뷰·대화에 딸린 줄(도움이 됐어요, 인증 사진, 글, 대화 사진)은 운영팀의 DELETE(5절)가 막히지 않게 함께 지우고, 신고 줄은 번호 칸만 비운다.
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
    Index,
    Integer,
    LargeBinary,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB

from konnect.core.tables import SOCIETIES, address_check, metadata

_STATE = "IN ('left', 'blocked', 'withdrawn')"

# 직접 고른 참여한 활동. 리뷰를 쓴 것·질문을 받은 것은 읽을 때 합친다(4-2절).
activity_picks = Table(
    "activity_picks",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("program_id", BigInteger, ForeignKey("notices.id"), primary_key=True),
    Column("added_at", DateTime(timezone=True), nullable=False),
)

reviews = Table(
    "reviews",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id"), index=True),  # 탈퇴하면 빈 값(4-10절)
    Column("program_id", BigInteger, ForeignKey("notices.id"), nullable=False, index=True),
    Column("term", Text, nullable=False),
    Column("score", Integer, nullable=False),
    Column("recommend", Boolean, nullable=False),
    Column("body", Text, nullable=False),
    Column("tip", Text, nullable=False),  # 팁이 없으면 ''(4-3절)
    Column("verified", Boolean, nullable=False),
    Column("view_count", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("completed_at", DateTime(timezone=True)),  # 처음 다 채운 때. 팁을 비워도 그대로 둔다(4-3절)
    Column("hidden_at", DateTime(timezone=True)),
    Column("hidden_reason", Text),
    # objection_holds.id. 결과가 나오면 release_hold가 이 번호로 지우고 같은 거래에서 보관 줄도 지워져 가리키지 않는다(4-10절).
    Column("hold_id", BigInteger),
    Column("deleted_at", DateTime(timezone=True)),  # 처리 전 신고가 있어 지우기를 미룬 리뷰(4-3절)
    CheckConstraint("score BETWEEN 1 AND 5", name="score"),
)

review_helpful = Table(
    "review_helpful",
    metadata,
    Column("review_id", BigInteger, ForeignKey("reviews.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# 참여 인증 사진(2026-11-06부터). 사진 파일은 PROOF_DIR에 있고 확인하면 줄과 파일을 지운다(4-3절).
review_proofs = Table(
    "review_proofs",
    metadata,
    Column("review_id", BigInteger, ForeignKey("reviews.id", ondelete="CASCADE"), primary_key=True),
    Column("path", Text, nullable=False),
    Column("uploaded_at", DateTime(timezone=True), nullable=False),
)

# 요청 하나가 대화방 하나다(4-4절).
chat_requests = Table(
    "chat_requests",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("from_user", BigInteger, ForeignKey("users.id"), index=True),  # 탈퇴하면 빈 값
    Column("to_user", BigInteger, ForeignKey("users.id"), index=True),
    Column("program_id", BigInteger, ForeignKey("notices.id")),  # 기타 질문은 빈 값
    Column("anon", Boolean, nullable=False),
    Column("status", Text, nullable=False),
    Column("silent", Boolean, nullable=False),  # 차단당한 사람이 보낸 요청. 받는 쪽에 숨긴다
    Column("created_at", DateTime(timezone=True), nullable=False),  # 첫 질문 시각(4-7절)
    Column("decided_at", DateTime(timezone=True)),
    Column("thanked_at", DateTime(timezone=True)),
    Column("from_state", Text),
    Column("to_state", Text),
    # 읽은 위치(chat_messages.id). 글과 서로 가리키지 않게 번호만 둔다.
    Column("from_read_id", BigInteger),
    Column("to_read_id", BigInteger),
    # 채용 글로 보낸 요청(v2-1106 3-6절). 글을 지우면 비어 기타 질문처럼 보인다
    Column("board_post_id", BigInteger, ForeignKey("board_posts.id", ondelete="SET NULL")),
    CheckConstraint("status IN ('pending', 'accepted', 'declined')", name="status"),
    CheckConstraint(f"from_state {_STATE}", name="from_state"),
    CheckConstraint(f"to_state {_STATE}", name="to_state"),
    CheckConstraint("program_id IS NULL OR board_post_id IS NULL", name="topic"),
)

# 첫 질문이 첫 글이다. 글쓴이는 쪽(side)으로만 안다(4-10절).
chat_messages = Table(
    "chat_messages",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("request_id", BigInteger, ForeignKey("chat_requests.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("side", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("hidden_at", DateTime(timezone=True)),
    # 글·사진·링크(v2-1106 11-1절). 사진 글은 text가 ''. 기본값은 칸을 모르는 운영 중인 코드가 넣어도 되게 둔다
    Column("kind", Text, nullable=False, server_default="text"),
    CheckConstraint("side IN ('from', 'to')", name="side"),
    CheckConstraint("kind IN ('text', 'image', 'link')", name="kind"),
)

# 대화 사진(v2-1106 11-2절). 이사 전까지 DB에 둔다(결정 기록 2026-11-04-chat-photos-in-db-before-move). 늘 JPEG다.
chat_images = Table(
    "chat_images",
    metadata,
    Column("message_id", BigInteger, ForeignKey("chat_messages.id", ondelete="CASCADE"), primary_key=True),
    Column("data", LargeBinary, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

chat_blocks = Table(
    "chat_blocks",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id"), nullable=False),  # 차단한 사람
    Column("blocked_id", BigInteger, ForeignKey("users.id"), nullable=False),
    Column("anon_only", Boolean, nullable=False),  # 익명으로 온 질문의 방에서 한 차단(4-4절)
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# 신고한 사람이 탈퇴하면 그 신고 줄도 지운다(4-10절).
reports = Table(
    "reports",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("kind", Text, nullable=False),
    Column("review_id", BigInteger, ForeignKey("reviews.id", ondelete="SET NULL")),
    Column("request_id", BigInteger, ForeignKey("chat_requests.id", ondelete="SET NULL")),
    Column("reporter_id", BigInteger, ForeignKey("users.id"), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("done_at", DateTime(timezone=True)),
    # 대화 신고 사유(v2-1106 11-3절). 리뷰 신고와 사유 없이 온 옛 신고는 빈 값이다
    Column("reason", Text),
    Column("detail", Text),
    CheckConstraint("kind IN ('review', 'chat')", name="kind"),
    CheckConstraint("reason IN ('abuse', 'harass', 'spam', 'privacy', 'fraud', 'other')", name="reason"),
    CheckConstraint("char_length(detail) <= 300", name="detail"),
)

# 탈퇴한 사람의 숨긴 메시지와 그 신고 기록. 6개월 뒤 purge_expired가 지운다(4-10절).
report_holds = Table(
    "report_holds",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("data", JSONB(none_as_null=True), nullable=False),  # 글·시각·대화 번호·신고 기록
    Column("writer_email", Text, nullable=False),  # users.email(정리한 주소)을 옮긴다
    Column("expires_at", Date, nullable=False),
    CheckConstraint(address_check("writer_email"), name="writer_address"),
)

# 한 사람은 추천인을 한 번만 저장한다(4-8절).
referrals = Table(
    "referrals",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("referrer_id", BigInteger, ForeignKey("users.id"), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

referrer_searches = Table(
    "referrer_searches",
    metadata,
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("day", Date, primary_key=True),  # 한국 시간 날짜
    Column("count", Integer, nullable=False),
)

# 지난 시즌 기록을 남긴 표시. 시즌이 기본 키라 두 요청이 겹쳐도 한 번만 남긴다(4-7절).
rank_seasons = Table(
    "rank_seasons",
    metadata,
    Column("season", Text, primary_key=True),  # '2026-2학기'
    Column("closed_at", DateTime(timezone=True), nullable=False),
)

rank_history = Table(
    "rank_history",
    metadata,
    Column("season", Text, primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id"), primary_key=True),
    Column("role", Text, nullable=False),
    Column("rank", Integer, nullable=False),
    Column("total", Integer, nullable=False),  # 그 시즌 그 신분의 1점 이상 인원
    Column("score", Integer, nullable=False),
)

# Board 글 하나가 한 줄이다(v2-1106 2절, 3-4절, 12-1절). 쓴 사람이 없는 글은 운영팀 행사뿐이다. 대상은 행사·채용에만 있고 운영팀 행사는 빈 값이다.
board_posts = Table(
    "board_posts",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("author_id", BigInteger, ForeignKey("users.id", ondelete="CASCADE")),
    Column("cat", Text, nullable=False),
    Column("sub", Text, nullable=False),  # 세부 이름. 종류마다 받는 값은 API가 본다(3-4절 표)
    Column("target", Text),
    Column("title", Text, nullable=False),
    Column("schedule", Text),  # '일시·장소' 또는 '마감' 글
    Column("due", Date),  # 운영팀 행사만. 지나면 목록에서 빠진다
    Column("host", Text),  # 운영팀 행사만
    Column("body", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("hidden_at", DateTime(timezone=True)),  # 운영팀이 숨긴 때(board-hide)
    CheckConstraint("cat IN ('event', 'job', 'occasion', 'meetup', 'mixer')", name="cat"),
    CheckConstraint("target IN ('student', 'alumni', 'anyone')", name="target"),
    CheckConstraint("author_id IS NOT NULL OR cat = 'event'", name="event_author"),
    CheckConstraint("cat = 'event' OR (cat = 'job') = (target IS NOT NULL)", name="job_target"),
    CheckConstraint("char_length(title) BETWEEN 1 AND 40", name="title"),
    CheckConstraint("char_length(schedule) <= 40", name="schedule"),
    CheckConstraint("char_length(body) BETWEEN 1 AND 1000", name="body"),
    Index("ix_board_posts_cat_created_at", "cat", "created_at"),
)

board_reactions = Table(
    "board_reactions",
    metadata,
    Column("post_id", BigInteger, ForeignKey("board_posts.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# 졸업 정보 엔딩 크레딧(v2-1106 3-7절). 운영 명령으로만 넣는다. id가 넣은 순서다.
grad_credits = Table(
    "grad_credits",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("year", Integer, nullable=False),
    Column("society", Text, nullable=False),
    Column("name", Text, nullable=False),
    CheckConstraint(f"society IN ({', '.join(f"'{s}'" for s in SOCIETIES)})", name="society"),
)
