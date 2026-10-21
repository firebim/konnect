"""리뷰 API(server.md S42~, community 명세 6-4·6-5절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다(로그인 시험은 S9의 test_account_session.py).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select
from test_api_programs import error, login, me  # noqa: F401  login·me는 시험 도구다
from test_community_groups import review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account import mail
from konnect.core.tables.community import reports, review_helpful, reviews

BODY = {"term": "2024 겨울방학 참가", "score": 5, "recommend": True, "body": "실무 데이터를\n다뤄 봤어요.", "tip": ""}


def write(client, pid, **values):
    return client.post("/api/reviews", json={"program_id": pid} | BODY | values)


def mine(conn, uid):
    """그 사람의 리뷰 번호(지운 것도)."""
    return conn.scalars(select(reviews.c.id).where(reviews.c.user_id == uid).order_by(reviews.c.id)).all()


def views(conn, rid):
    return conn.scalar(select(reviews.c.view_count).where(reviews.c.id == rid))


def test_write_and_read(conn, client, login, me, make):
    pid = make(title="s42 현장실습", category="취업·인턴", dept="경영대학")
    got = write(client, pid, term=" 2024 겨울방학 참가 ")
    assert got.status_code == 201
    [rid] = mine(conn, me)
    author = {"id": me, "name": None, "role": "student", "department": None, "adm_year": None, "photo_url": None}
    # 6-4절 모양. 앞뒤 공백을 뺀다(4-3절)
    assert got.json() == {
        "id": rid,
        "program": {"id": pid, "title": "s42 현장실습", "category": "job", "dept": "경영대학"},
        "author": author,
        "mine": True,
        "term": "2024 겨울방학 참가",
        "score": 5,
        "recommend": True,
        "body": "실무 데이터를\n다뤄 봤어요.",
        "tip": "",
        "verified": False,
        "complete": False,
        "hidden": False,
        "helpful_count": 0,
        "helped_by_me": False,
        "views": 0,
    }
    other = add_user(conn, email="s42apitest02@gmail.com")
    conn.execute(review_helpful.insert().values(review_id=rid, user_id=other, created_at=AT))
    login(other)
    # 남이 열 때마다 1 는다. 같은 사람이 다시 열어도 센다. 남에게는 조회수를 주지 않는다
    for _ in range(2):
        got = client.get(f"/api/reviews/{rid}").json()
    assert (got["mine"], got["author"], got["views"], got["helpful_count"], got["helped_by_me"]) == (False, author, None, 1, True)
    assert views(conn, rid) == 2
    login(me)
    assert client.get(f"/api/reviews/{rid}").json()["views"] == 2  # 쓴 사람이 열면 그대로다
    assert views(conn, rid) == 2


def test_withdrawn_author(conn, client, me, make):
    pid = make()
    review(conn, None, pid)
    [rid] = conn.scalars(select(reviews.c.id).where(reviews.c.program_id == pid)).all()
    got = client.get(f"/api/reviews/{rid}").json()
    assert (got["author"], got["mine"]) == (None, False)  # 탈퇴한 사람(6-1절)


def test_one_per_group(conn, client, login, me, make):
    old = make(series_key="s42-winter", posted_at=date(2025, 1, 1))
    new = make(series_key="s42-winter", posted_at=date(2026, 1, 1))
    first = write(client, old).json()["id"]
    # 같은 series_key의 다른 해 공지도 같은 묶음이다(4-3절)
    assert write(client, new).json() == {"detail": {"code": "review_exists", "review_id": first, "hidden": False}}
    login(add_user(conn, email="s42apitest02@gmail.com"))
    assert write(client, new).status_code == 201  # 다른 사람은 쓸 수 있다


def test_exists_picks_latest_shown(conn, client, me, make, fake_clock):
    """409의 리뷰 번호는 6-3절 `my_review_id`와 같다: 숨기지 않은 것 가운데 가장 최근, 없으면 숨긴 것."""
    a, b, c = (make(series_key="s42-two") for _ in range(3))
    review(conn, me, a, created_at=AT)
    review(conn, me, b, created_at=AT + timedelta(days=1))
    review(conn, me, c, created_at=AT + timedelta(days=2), hidden_at=AT)
    _, newer, _ = mine(conn, me)
    assert write(client, a).json()["detail"] == {"code": "review_exists", "review_id": newer, "hidden": False}
    hidden_only = make()
    review(conn, me, hidden_only, hidden_at=AT)
    assert write(client, hidden_only).json()["detail"] == {"code": "review_exists", "review_id": mine(conn, me)[-1], "hidden": True}
    gone = make()
    review(conn, me, gone, deleted_at=AT)  # 지우기를 미룬 리뷰는 없는 리뷰다
    assert write(client, gone).status_code == 201


def test_invisible_program(conn, client, login, me, make):
    for pid in (make(category="화면에서 뺌"), make(category="한국어·문화"), 2**63 - 1):
        error(write(client, pid), 404, "program_not_found")
    assert mine(conn, me) == []
    kor = make(category="한국어·문화")
    review(conn, add_user(conn, email="s42apitest02@gmail.com", is_intl=True), kor)
    [rid] = conn.scalars(select(reviews.c.id).where(reviews.c.program_id == kor)).all()
    error(client.get(f"/api/reviews/{rid}"), 404, "program_not_found")  # 내국인에게 보이지 않는 프로그램
    assert views(conn, rid) == 0


def test_not_found_and_not_mine(conn, client, login, me, make):
    other = add_user(conn, email="s42apitest02@gmail.com")
    pid = make()
    review(conn, other, pid)
    review(conn, other, make(), hidden_at=AT)
    review(conn, me, make(), hidden_at=AT)
    review(conn, me, make(), deleted_at=AT)
    theirs, their_hidden = mine(conn, other)
    my_hidden, my_deleted = mine(conn, me)
    error(client.patch(f"/api/reviews/{theirs}", json={"score": 1}), 403, "not_mine")
    error(client.delete(f"/api/reviews/{theirs}"), 403, "not_mine")
    # 없는 리뷰, 지운 리뷰(쓴 사람에게도), 남이 쓴 숨긴 리뷰는 404다(6-1절)
    for rid in (2**63 - 1, my_deleted, their_hidden):
        for response in (client.get(f"/api/reviews/{rid}"), client.patch(f"/api/reviews/{rid}", json={}), client.delete(f"/api/reviews/{rid}")):
            error(response, 404, "review_not_found")
    # 숨긴 내 리뷰는 나에게 보이고 고칠 수 없고 지울 수 있다(12절 질문 2)
    assert client.get(f"/api/reviews/{my_hidden}").json()["hidden"] is True
    error(client.patch(f"/api/reviews/{my_hidden}", json={"score": 1}), 403, "hidden_review")
    assert client.delete(f"/api/reviews/{my_hidden}").status_code == 204
    assert mine(conn, me) == [my_deleted]
    assert client.get(f"/api/reviews/{2**63}").status_code == 422  # bigint 밖


def test_patch_only_sent(conn, client, me, make):
    rid = write(client, make()).json()["id"]
    got = client.patch(f"/api/reviews/{rid}", json={"score": 3, "tip": " 면접 팁 "})
    assert got.status_code == 200
    assert {k: got.json()[k] for k in ("term", "score", "tip", "complete")} == {"term": BODY["term"], "score": 3, "tip": "면접 팁", "complete": True}


S21 = "가" * 21


@pytest.mark.parametrize(
    "values",
    [
        {"score": 0}, {"score": 6}, {"score": True}, {"score": 4.0}, {"score": "5"},
        {"term": ""}, {"term": "  "}, {"term": S21}, {"body": " "}, {"body": "가" * 2001}, {"tip": "가" * 1001},
        {"recommend": "true"}, {"recommend": None}, {"body": "a\x00b"}, {"extra": 1},
    ],
)
def test_bad_values(client, me, make, values):
    """4-3절 범위 밖은 422. 고치기도 같은 검사다."""
    pid = make()
    assert write(client, pid, **values).status_code == 422
    rid = write(client, pid).json()["id"]
    assert client.patch(f"/api/reviews/{rid}", json=values).status_code == 422


def test_bad_patch(client, me, make):
    pid = make()
    rid = write(client, pid).json()["id"]
    # 프로그램은 바꿀 수 없고, 빈 값(null)으로 칸을 지울 수 없다(6-5절)
    for values in ({"program_id": pid}, {"term": None}, {"tip": None}):
        assert client.patch(f"/api/reviews/{rid}", json=values).status_code == 422
    assert client.post("/api/reviews", json={"program_id": pid} | {k: BODY[k] for k in ("term", "score", "recommend")}).status_code == 422
    assert write(client, 2**63).status_code == 422


def test_edge_lengths(conn, client, me, make):
    long = {"term": " " + "가" * 20 + " ", "body": "가" * 2000, "tip": "가" * 1000}
    got = write(client, make(), **long).json()
    assert (got["term"], len(got["body"]), len(got["tip"])) == ("가" * 20, 2000, 1000)


def report(client, rid):
    return client.post(f"/api/reviews/{rid}/report")


def reported(conn, uid):
    return conn.scalar(select(func.count()).where(reports.c.reporter_id == uid))


@pytest.fixture
def sent(monkeypatch):
    got = []
    monkeypatch.setattr(mail, "send_team", lambda subject, body: got.append((subject, body)))
    return got


def test_report(conn, client, me, make, sent):
    writer = add_user(conn, email="s44apitest01@gmail.com")
    review(conn, writer, make())
    [rid] = mine(conn, writer)
    for _ in range(2):
        got = report(client, rid)
        assert (got.status_code, got.content) == (204, b"")
    # 같은 사람의 두 번째 신고는 줄·메일을 더 만들지 않는다(6-7절)
    [row] = conn.execute(select(reports).where(reports.c.reporter_id == me)).all()
    assert (row.kind, row.review_id, row.request_id, row.done_at) == ("review", rid, None, None)
    # 제목·본문은 번호뿐이라 리뷰 내용과 이름이 없다(4-9절, 10절 '신고')
    assert sent == [(f"[Konnect] 리뷰 {rid}번 신고 접수", f"신고 번호 {row.id}. 내용은 DB에서 확인해 주세요.")]


def test_report_mail_fails(conn, client, me, make, monkeypatch):
    def fail(subject, body):
        raise mail.MailError("SMTPServerDisconnected")

    monkeypatch.setattr(mail, "send_team", fail)
    writer = add_user(conn, email="s44apitest01@gmail.com")
    review(conn, writer, make())
    [rid] = mine(conn, writer)
    assert report(client, rid).status_code == 204  # 메일을 보내지 못해도 접수된다(4-9절)
    assert reported(conn, me) == 1


def test_report_not_found(conn, client, me, make, sent):
    writer = add_user(conn, email="s44apitest01@gmail.com")
    review(conn, writer, make(), hidden_at=AT)
    review(conn, writer, make(), deleted_at=AT)
    # 남이 쓴 숨긴 리뷰, 지우기를 미룬 리뷰, 없는 리뷰(6-1절)
    for rid in [*mine(conn, writer), 2**62]:
        error(report(client, rid), 404, "review_not_found")
    assert (reported(conn, me), sent) == (0, [])


def test_report_skipped(conn, client, me, make, sent):
    # 내 리뷰(숨긴 것도)는 아무것도 하지 않는다(화면에 메뉴가 없다, 2026-10-21 개발자 정함)
    review(conn, me, make())
    review(conn, me, make(), hidden_at=AT)
    for rid in mine(conn, me):
        assert report(client, rid).status_code == 204
    # 내국인에게 보이지 않는 프로그램의 리뷰는 리뷰 하나 보기와 같은 404다(6-1절)
    kor = make(category="한국어·문화")
    review(conn, add_user(conn, email="s44apitest01@gmail.com", is_intl=True), kor)
    [rid] = conn.scalars(select(reviews.c.id).where(reviews.c.program_id == kor)).all()
    error(report(client, rid), 404, "program_not_found")
    assert (reported(conn, me), sent) == (0, [])


def test_report_again_after_done(conn, client, me, make, sent):
    writer = add_user(conn, email="s44apitest01@gmail.com")
    review(conn, writer, make())
    [rid] = mine(conn, writer)
    report(client, rid)
    conn.execute(reports.update().where(reports.c.reporter_id == me).values(done_at=AT))
    assert report(client, rid).status_code == 204
    assert (reported(conn, me), len(sent)) == (2, 2)
