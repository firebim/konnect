"""리뷰 API(server.md S42~, community 명세 6-2~6-8절). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.
로그인은 의존성을 바꿔 끼워 건너뛴다(로그인 시험은 S9의 test_account_session.py).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select
from test_api_programs import error, login, me, mine as logged_in_id  # noqa: F401  login·me는 시험 도구다
from test_community_groups import REVIEW, pick, review
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT, add_user
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account import mail
from konnect.core.tables.account import users
from konnect.core.tables.community import reports, review_helpful, reviews

BODY = {"term": "2024 겨울방학 참가", "score": 5, "recommend": True, "body": "실무 데이터를\n다뤄 봤어요.", "tip": ""}


def write(client, pid, **values):
    """쓰기(6-3절). JSON 본문에 `me_id`를 싣는다."""
    return client.post("/api/reviews", json={"me_id": logged_in_id(), "program_id": pid} | BODY | values)


def edit(client, rid, values):
    """고치기(6-5절). JSON 본문에 `me_id`를 싣는다."""
    return client.patch(f"/api/reviews/{rid}", json={"me_id": logged_in_id()} | values)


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


def delete(client, rid):
    """지우기(6-5절). 본문이 없어 쿼리 `me_id`를 받는다."""
    return client.delete(f"/api/reviews/{rid}", params={"me_id": logged_in_id()})


def test_not_found_and_not_mine(conn, client, login, me, make):
    other = add_user(conn, email="s42apitest02@gmail.com")
    pid = make()
    review(conn, other, pid)
    review(conn, other, make(), hidden_at=AT)
    review(conn, me, make(), hidden_at=AT)
    review(conn, me, make(), deleted_at=AT)
    theirs, their_hidden = mine(conn, other)
    my_hidden, my_deleted = mine(conn, me)
    error(edit(client, theirs, {"score": 1}), 403, "not_mine")
    error(delete(client, theirs), 403, "not_mine")
    # 없는 리뷰, 지운 리뷰(쓴 사람에게도), 남이 쓴 숨긴 리뷰는 404다(6-1절)
    for rid in (2**63 - 1, my_deleted, their_hidden):
        for response in (client.get(f"/api/reviews/{rid}"), edit(client, rid, {}), delete(client, rid)):
            error(response, 404, "review_not_found")
    # 숨긴 내 리뷰는 나에게 보이고 고칠 수 없고 지울 수 있다(12절 질문 2)
    assert client.get(f"/api/reviews/{my_hidden}").json()["hidden"] is True
    error(edit(client, my_hidden, {"score": 1}), 403, "hidden_review")
    assert delete(client, my_hidden).status_code == 204
    assert mine(conn, me) == [my_deleted]
    assert client.get(f"/api/reviews/{2**63}").status_code == 422  # bigint 밖


def test_patch_only_sent(conn, client, me, make):
    rid = write(client, make()).json()["id"]
    got = edit(client, rid, {"score": 3, "tip": " 면접 팁 "})
    assert got.status_code == 200
    assert {k: got.json()[k] for k in ("term", "score", "tip", "complete")} == {"term": BODY["term"], "score": 3, "tip": "면접 팁", "complete": True}


S21 = "가" * 21


@pytest.mark.parametrize(
    "values",
    [
        {"score": 0}, {"score": 6}, {"score": True}, {"score": 4.0}, {"score": "5"},
        {"term": S21}, {"body": " "}, {"body": "가" * 14}, {"body": " " + "가" * 14 + " "}, {"body": "😀" * 14},
        {"body": "가" * 2001}, {"tip": "가" * 1001},
        {"recommend": "true"}, {"recommend": None}, {"body": "a\x00b"}, {"extra": 1},
    ],
)
def test_bad_values(client, me, make, values):
    """4-3절 범위 밖은 422. 고치기도 같은 검사다."""
    pid = make()
    assert write(client, pid, **values).status_code == 422
    rid = write(client, pid).json()["id"]
    assert edit(client, rid, values).status_code == 422


def test_term_is_optional(client, me, make):
    """참여 시기는 안 골라도 된다. 비거나 공백뿐인 값은 빈 글자로 저장하고, 고치기로 비울 수도 있다."""
    for term in ("", "  "):
        got = write(client, make(), term=term)
        assert (got.status_code, got.json()["term"]) == (201, "")
    rid = write(client, make()).json()["id"]
    got = edit(client, rid, {"term": ""})
    assert (got.status_code, got.json()["term"]) == (200, "")
    # 팁을 채워도 참여 시기가 비어 있으면 다 채운 리뷰가 아니다(랭킹 점수가 되지 않는다)
    got = write(client, make(), term="", tip="팁")
    assert (got.status_code, got.json()["complete"]) == (201, False)


def test_body_needs_15_chars(client, me, make):
    """실제 활동 내용은 앞뒤 공백을 뺀 15자부터다. 글자 수(유니코드 코드 포인트)로 센다."""
    for body in ("가" * 15, " " + "가" * 15 + " ", "😀" * 15):
        got = write(client, make(), body=body)
        assert (got.status_code, got.json()["body"]) == (201, body.strip())
    rid = write(client, make()).json()["id"]
    assert edit(client, rid, {"body": "가" * 15}).status_code == 200


def test_bad_patch(client, me, make):
    pid = make()
    rid = write(client, pid).json()["id"]
    # 프로그램은 바꿀 수 없고, 빈 값(null)으로 칸을 지울 수 없다(6-5절)
    for values in ({"program_id": pid}, {"term": None}, {"tip": None}):
        assert edit(client, rid, values).status_code == 422
    assert client.post("/api/reviews", json={"me_id": logged_in_id(), "program_id": pid} | {k: BODY[k] for k in ("term", "score", "recommend")}).status_code == 422
    assert write(client, 2**63).status_code == 422


def test_edge_lengths(conn, client, me, make):
    long = {"term": " " + "가" * 20 + " ", "body": "가" * 2000, "tip": "가" * 1000}
    got = write(client, make(), **long).json()
    assert (got["term"], len(got["body"]), len(got["tip"])) == ("가" * 20, 2000, 1000)


def report(client, rid):
    return client.post(f"/api/reviews/{rid}/report", params={"me_id": logged_in_id()})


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


def add(conn, uid, pid, **values):
    """리뷰를 넣고 번호를 준다."""
    return conn.scalar(reviews.insert().values(user_id=uid, program_id=pid, **REVIEW | values).returning(reviews.c.id))


def person(uid, name=None, role="student", department=None, adm_year=None):
    return {"id": uid, "name": name, "role": role, "department": department, "adm_year": adm_year, "photo_url": None}


def test_program_reviews(conn, client, me, make):
    """참여 리뷰(6-3절)와 참여 경험(6-2절)은 묶음의 리뷰 전부이고, 숨긴 리뷰는 목록·평균·수에 없다(10절 '숨김')."""
    old = make(series_key="s43-g", posted_at=date(2025, 1, 1))
    new = make(series_key="s43-g", posted_at=date(2026, 1, 1), title="s43 현장실습", category="취업·인턴", dept="경영대학")
    alum = add_user(conn, email="s43apitest02@gmail.com", role="alumni", name="김선배", department="경영정보학부", adm_year=2015)
    other, third = (add_user(conn, email=f"s43apitest0{i}@gmail.com") for i in (3, 4))
    day = [AT + timedelta(days=i) for i in range(6)]
    gone = add(conn, None, old, score=4, recommend=False, tip="옛 팁", created_at=day[0])  # 탈퇴한 사람
    by_third = add(conn, third, old, score=4, created_at=day[1])
    by_me = add(conn, me, new, score=4, tip="새 팁", created_at=day[2], updated_at=day[5])  # 고쳐도 자리는 그대로(3-2절)
    by_alum = add(conn, alum, old, score=5, created_at=day[3])
    add(conn, other, new, score=1, tip="숨긴 팁", created_at=day[4], hidden_at=AT)
    add(conn, other, new, score=1, created_at=day[4], deleted_at=AT)  # 지우기를 미룬 리뷰
    item = {"term": REVIEW["term"], "verified": False, "body": REVIEW["body"]}
    got = client.get(f"/api/programs/{old}/reviews")
    assert got.status_code == 200
    # 프로그램은 묶음의 대표 가운데 게시일이 가장 늦은 것이다(4-2절). 평균 17/4 = 4.25는 소수 한 자리로 반올림한다
    assert got.json() == {
        "program": {"id": new, "title": "s43 현장실습", "category": "job", "dept": "경영대학"},
        "review_count": 4,
        "score_avg": 4.3,
        "recommend_count": 3,
        "my_review_id": by_me,
        "my_review_hidden": False,
        "items": [
            item | {"id": by_alum, "score": 5, "mine": False, "author": person(alum, "김선배", "alumni", "경영정보학부", 2015)},
            item | {"id": by_me, "score": 4, "mine": True, "author": person(me)},
            item | {"id": by_third, "score": 4, "mine": False, "author": person(third)},
            item | {"id": gone, "score": 4, "mine": False, "author": None},
        ],
    }
    # 팁은 참여 리뷰 순서에서 팁이 있는 첫 리뷰의 것(3-1절). 사람 수는 나와 탈퇴한 사람을 빼고 숨긴 리뷰를 쓴 사람도 든다(4-2절)
    assert client.get(f"/api/programs/{new}/experience").json() == {"review_count": 4, "score_avg": 4.3, "tip": "새 팁", "people_count": 3}


def test_no_reviews(conn, client, me, make):
    hidden_only, empty = make(), make()
    mine_hidden = add(conn, me, hidden_only, hidden_at=AT)
    got = client.get(f"/api/programs/{hidden_only}/reviews").json()
    # 숨긴 리뷰뿐인 묶음에서는 my_review_hidden이 참이다(10절 '숨김', 12절 질문 2)
    assert {k: got[k] for k in ("review_count", "score_avg", "recommend_count", "my_review_id", "my_review_hidden", "items")} == {
        "review_count": 0, "score_avg": None, "recommend_count": 0, "my_review_id": mine_hidden, "my_review_hidden": True, "items": [],
    }
    assert client.get(f"/api/programs/{hidden_only}/experience").json() == {"review_count": 0, "score_avg": None, "tip": None, "people_count": 0}
    pick(conn, add_user(conn, email="s43apitest02@gmail.com"), empty)
    got = client.get(f"/api/programs/{empty}/reviews").json()
    assert (got["my_review_id"], got["my_review_hidden"], got["items"]) == (None, False, [])
    # 리뷰가 없어도 고른 사람이 있으면 사람 수는 0이 아니다(6-2절)
    assert client.get(f"/api/programs/{empty}/experience").json() == {"review_count": 0, "score_avg": None, "tip": None, "people_count": 1}


def test_lists_invisible_program(conn, client, me, make):
    for pid in (make(category="화면에서 뺌"), make(category="한국어·문화"), 2**62):
        for path in ("experience", "reviews"):
            error(client.get(f"/api/programs/{pid}/{path}"), 404, "program_not_found")
    assert client.get(f"/api/programs/{2**63}/reviews").status_code == 422  # bigint 밖


def test_my_reviews(conn, client, me, make):
    """내 리뷰(6-8절): 처음 쓴 때가 늦은 순이고 숨긴 것도 온다. 지운 것과 나에게 보이지 않는 프로그램의 리뷰는 없다
    (10/21 사용자 결정, server.md S43)."""
    old = make(series_key="s43-mine", posted_at=date(2025, 1, 1))
    new = make(series_key="s43-mine", posted_at=date(2026, 1, 1), title="s43 새 공지", category="장학", dept="학생처")
    shown = add(conn, me, old, created_at=AT)
    hidden = add(conn, me, make(), created_at=AT + timedelta(days=2), hidden_at=AT)
    add(conn, me, make(), created_at=AT + timedelta(days=1), deleted_at=AT)
    add(conn, me, make(category="한국어·문화"), created_at=AT + timedelta(days=3))
    add(conn, me, make(category="화면에서 뺌"), created_at=AT + timedelta(days=3))
    add(conn, add_user(conn, email="s43apitest02@gmail.com"), old)
    got = client.get("/api/me/reviews")
    assert got.status_code == 200
    items = got.json()["items"]
    assert [(i["id"], i["hidden"]) for i in items] == [(hidden, True), (shown, False)]
    # 프로그램은 나에게 보일 묶음의 이름이다(4-2절)
    assert items[1] == {
        "id": shown, "program": {"id": new, "title": "s43 새 공지", "category": "sch", "dept": "학생처"},
        "term": REVIEW["term"], "score": 5, "verified": False, "hidden": False, "body": REVIEW["body"],
    }


def test_after_graduation(conn, client, login, make):
    """유학생이 졸업생이 되면 한국어·문화는 보이지 않아, 그 리뷰는 내 리뷰에 없고 참여 리뷰는 404다(10/21 사용자 결정)."""
    uid = add_user(conn, email="s43apitest05@gmail.com", is_intl=True)
    login(uid)
    pid = make(category="한국어·문화")
    rid = add(conn, uid, pid)
    assert [i["id"] for i in client.get("/api/me/reviews").json()["items"]] == [rid]
    conn.execute(users.update().where(users.c.id == uid).values(role="alumni"))
    assert client.get("/api/me/reviews").json()["items"] == []
    error(client.get(f"/api/programs/{pid}/reviews"), 404, "program_not_found")
    assert client.get(f"/api/programs/{make()}/experience").status_code == 200  # 다른 프로그램은 졸업생도 같은 모양이다(6-2절)


def helpful(client, rid, on=True):
    return client.request("PUT" if on else "DELETE", f"/api/reviews/{rid}/helpful", params={"me_id": logged_in_id()})


def test_helpful(conn, client, me, make):
    rid = add(conn, add_user(conn, email="s43apitest02@gmail.com"), make())
    # 두 번 눌러도 1, 취소하면 0. 이미 그 상태여도 같은 응답이다(6-6절)
    for on, want in ((True, 1), (True, 1), (False, 0), (False, 0)):
        got = helpful(client, rid, on)
        assert (got.status_code, got.json()) == (200, {"helpful_count": want, "helped_by_me": on})
    helpful(client, rid)
    assert {k: client.get(f"/api/reviews/{rid}").json()[k] for k in ("helpful_count", "helped_by_me")} == {"helpful_count": 1, "helped_by_me": True}


def test_helpful_refused(conn, client, me, make):
    writer = add_user(conn, email="s43apitest02@gmail.com")
    own, own_hidden = add(conn, me, make()), add(conn, me, make(), hidden_at=AT)
    their_hidden, deleted = add(conn, writer, make(), hidden_at=AT), add(conn, writer, make(), deleted_at=AT)
    kor = add(conn, add_user(conn, email="s43apitest03@gmail.com", is_intl=True), make(category="한국어·문화"))
    for on in (True, False):
        error(helpful(client, own, on), 403, "own_review")
        error(helpful(client, own_hidden, on), 403, "hidden_review")
        # 남이 쓴 숨긴 리뷰, 지운 리뷰, 없는 리뷰는 404다(6-1절)
        for rid in (their_hidden, deleted, 2**62):
            error(helpful(client, rid, on), 404, "review_not_found")
        error(helpful(client, kor, on), 404, "program_not_found")  # 내국인에게 보이지 않는 프로그램
    assert conn.scalar(select(func.count()).where(review_helpful.c.user_id == me)) == 0


# me_id(6-5~6-7절). 본문이 없는 지우기·도움이 됐어요·신고는 쿼리로 받는다. 같은 브라우저의 옛 탭이 보낸 요청이 새 계정으로 처리되지 않는다.
# 계정 확인이 리뷰 확인(404, 403 not_mine)보다 먼저이고, 아무것도 바꾸거나 알리지 않는다.
ME_ID_ACTIONS = [("DELETE", ""), ("PUT", "/helpful"), ("DELETE", "/helpful"), ("POST", "/report")]


@pytest.mark.parametrize(("method", "tail"), ME_ID_ACTIONS)
def test_action_other_account_is_409_and_changes_nothing(conn, client, me, make, sent, method, tail):
    writer = add_user(conn, email="s43apitest02@gmail.com")
    theirs, own = add(conn, writer, make()), add(conn, me, make())
    conn.execute(review_helpful.insert().values(review_id=theirs, user_id=me, created_at=AT))  # 취소가 지울 줄
    for rid in (theirs, own, 2**62):  # 남의 리뷰·내 리뷰·없는 리뷰도 account_changed가 먼저다
        error(client.request(method, f"/api/reviews/{rid}{tail}", params={"me_id": writer}), 409, "account_changed")
    assert (mine(conn, writer), mine(conn, me)) == ([theirs], [own])
    assert conn.scalar(select(func.count()).select_from(review_helpful)) == 1
    assert (reported(conn, me), sent) == (0, [])


@pytest.mark.parametrize(("method", "tail"), ME_ID_ACTIONS)
@pytest.mark.parametrize("params", [{}, {"me_id": "text"}, {"me_id": ""}])
def test_action_me_id_must_be_int(conn, client, me, make, sent, method, tail, params):
    theirs, own = add(conn, add_user(conn, email="s43apitest02@gmail.com"), make()), add(conn, me, make())
    for rid in (theirs, own):
        assert client.request(method, f"/api/reviews/{rid}{tail}", params=params).status_code == 422  # 배포 전에 열어 둔 옛 탭
    assert mine(conn, me) == [own]
    assert conn.scalar(select(func.count()).select_from(review_helpful)) == 0
    assert (reported(conn, me), sent) == (0, [])


@pytest.mark.parametrize(("method", "tail"), ME_ID_ACTIONS)
def test_action_needs_login_even_without_me_id(client, monkeypatch, method, tail):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    r = client.request(method, f"/api/reviews/1{tail}")
    assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})


# 쓰기·고치기는 본문이 JSON이라 me_id를 본문에 싣는다(6-3절, 6-5절). 계정 확인이 프로그램·리뷰 확인(404, 403 not_mine)보다 먼저이고 아무것도 바꾸지 않는다.
def snapshot(conn):
    return conn.execute(select(reviews).order_by(reviews.c.id)).all()


def test_write_edit_other_account_is_409_and_changes_nothing(conn, client, me, make):
    writer = add_user(conn, email="s42apitest02@gmail.com")
    theirs, own = add(conn, writer, make()), add(conn, me, make())
    before = snapshot(conn)
    for rid in (theirs, own, 2**62):  # 남의 리뷰·내 리뷰·없는 리뷰도 account_changed가 먼저다
        error(client.patch(f"/api/reviews/{rid}", json={"me_id": writer, "score": 1}), 409, "account_changed")
    for pid in (make(), 2**62):  # 없는 프로그램도 같다
        error(client.post("/api/reviews", json={"me_id": writer, "program_id": pid} | BODY), 409, "account_changed")
    assert snapshot(conn) == before


@pytest.mark.parametrize("me_id", [None, "text", "", 1.5, True, "1"])  # None은 칸을 뺀다. 배포 전에 열어 둔 옛 탭도 같다
def test_write_edit_me_id_must_be_int(conn, client, me, make, me_id):
    own = add(conn, me, make())
    before, values = snapshot(conn), {} if me_id is None else {"me_id": me_id}
    assert client.patch(f"/api/reviews/{own}", json={"score": 1} | values).status_code == 422
    assert client.post("/api/reviews", json={"program_id": make()} | BODY | values).status_code == 422
    assert snapshot(conn) == before


def test_write_edit_need_login_even_without_me_id(client, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-auth-secret-0000000000000000")  # CI에는 키가 없다
    for r in (client.post("/api/reviews", json={"program_id": 1} | BODY), client.patch("/api/reviews/1", json={"score": 1})):
        assert (r.status_code, r.json()) == (401, {"detail": {"code": "not_logged_in"}})
