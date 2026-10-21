"""신고(server.md S44, community 명세 4-9·10절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다. 메일은 가짜다."""

from datetime import timedelta

from sqlalchemy import select, update
from test_community_groups import ask, review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account import mail
from konnect.community.reports import add, alert
from konnect.core.tables.community import chat_requests, reports, reviews


def people(conn, n):
    return [add_user(conn, email=f"s44reports{i:02}@gmail.com") for i in range(1, n + 1)]


def rows(conn, *reporters):
    c = reports.c
    query = select(c.kind, c.review_id, c.request_id, c.reporter_id).where(c.reporter_id.in_(reporters))
    return conn.execute(query.order_by(c.id)).all()


def test_add_once_until_done(conn, make):
    a, b, writer = people(conn, 3)
    pid = make()
    review(conn, writer, pid)
    rid = conn.scalar(select(reviews.c.id).where(reviews.c.user_id == writer))
    ask(conn, writer, a, pid)
    qid = conn.scalar(select(chat_requests.c.id).where(chat_requests.c.from_user == writer))
    first = add(conn, a, "review", rid)
    assert first is not None
    # 같은 사람이 같은 대상을 처리 전에 다시 신고하면 줄을 더 만들지 않는다(4-9절)
    assert add(conn, a, "review", rid) is None
    # 다른 사람, 다른 종류의 대상은 따로다
    assert add(conn, b, "review", rid) is not None
    assert add(conn, a, "chat", qid) is not None
    assert rows(conn, a, b) == [("review", rid, None, a), ("review", rid, None, b), ("chat", None, qid, a)]
    # 처리 끝남을 적은 뒤에는 다시 신고할 수 있다
    conn.execute(update(reports).where(reports.c.id == first).values(done_at=AT))
    assert add(conn, a, "review", rid) is not None
    assert len(rows(conn, a, b)) == 4


def test_alert_has_numbers_only(monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "send_team", lambda subject, body: sent.append((subject, body)))
    alert("review", 7, 3)
    alert("chat", 12, 4)
    assert sent == [
        ("[Konnect] 리뷰 7번 신고 접수", "신고 번호 3. 내용은 DB에서 확인해 주세요."),
        ("[Konnect] 대화 12번 신고 접수", "신고 번호 4. 내용은 DB에서 확인해 주세요."),
    ]


def test_alert_mail_fails(monkeypatch, caplog):
    def fail(subject, body):
        raise mail.MailError("SMTPServerDisconnected")

    monkeypatch.setattr(mail, "send_team", fail)
    alert("review", 7, 3)  # 보내지 못해도 신고는 접수돼 있다(4-9절)
    assert "신고 메일을 보내지 못했다" in caplog.text


def test_daily_mail_limit(conn, make, fake_clock):
    a, writer = people(conn, 2)
    for _ in range(7):
        review(conn, writer, make())
    rids = conn.scalars(select(reviews.c.id).where(reviews.c.user_id == writer).order_by(reviews.c.id)).all()
    # 24시간에 5건까지만 메일로 알리고, 넘으면 줄만 넣는다(팀 Gmail 하루 한도, 2026-10-21 개발자 정함)
    got = [add(conn, a, "review", rid) for rid in rids[:6]]
    assert [g is not None for g in got] == [True] * 5 + [False]
    assert len(rows(conn, a)) == 6
    fake_clock.now += timedelta(days=1)
    assert add(conn, a, "review", rids[6]) is not None


def test_gone_target(conn):
    [a] = people(conn, 1)
    assert (add(conn, a, "review", 2**62), add(conn, a, "chat", 2**62)) == (None, None)
    assert rows(conn, a) == []
