"""탈퇴 때 community가 지우는 것(community 명세 4-10절, 10절 '탈퇴', server.md S53). 개발 DB에 `alembic upgrade head`를 한 뒤 돈다.

가짜 모듈이 아니라 진짜 community 모듈로 탈퇴(delete_user)를 시험한다(S17 'S22에서 넘김'과 같은 까닭).
"""

import base64
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, select
from test_community_chat import ask, block, say
from test_community_groups import REVIEW, people_ids, pick
from test_programs_query import make  # noqa: F401  make는 시험 도구다
from test_tables_account import AT
from test_tables_notices import board  # noqa: F401  board는 시험 도구다

from konnect.account.delete import delete_user
from konnect.community.chat import leave, room
from konnect.community.forget import forget_user, purge_expired, release_hold, unlink_proofs
from konnect.community.share import waiting
from konnect.core import clock
from konnect.core.tables.account import users
from konnect.core.tables.community import (
    activity_picks,
    chat_blocks,
    chat_images,
    chat_messages,
    chat_requests,
    rank_history,
    report_holds,
    reports,
    review_helpful,
    review_proofs,
    reviews,
)


def count(conn, table, uid):
    return conn.scalar(select(func.count()).select_from(table).where(table.c.user_id == uid))


def review(conn, uid, pid, **values):
    return conn.scalar(reviews.insert().values(user_id=uid, program_id=pid, **REVIEW | values).returning(reviews.c.id))


def report(conn, uid, review_id=None, request_id=None, done_at=None, **values):
    row = {"kind": "chat" if request_id else "review", "review_id": review_id, "request_id": request_id, "reporter_id": uid}
    return conn.scalar(reports.insert().values(row | {"created_at": AT, "done_at": done_at} | values).returning(reports.c.id))


def helpful(conn, uid, review_id):
    conn.execute(review_helpful.insert().values(review_id=review_id, user_id=uid, created_at=AT))


def left_reviews(conn, ids):
    """{리뷰 번호: (user_id, hold_id, 지우기를 미뤘는지)}. 지워진 리뷰는 없다."""
    r = reviews.c
    rows = conn.execute(select(r.id, r.user_id, r.hold_id, r.deleted_at).where(r.id.in_(ids))).all()
    return {x.id: (x.user_id, x.hold_id, x.deleted_at is not None) for x in rows}


def email_of(conn, uid):
    return conn.scalar(select(users.c.email).where(users.c.id == uid))


def test_delete_user_forgets_picks(conn, make):
    me, other = people_ids(conn, 2)
    pid = make()
    pick(conn, me, pid)
    pick(conn, other, pid)
    # 고른 활동이 남으면 users 줄을 지우지 못해 탈퇴·처음부터·시험 계정 지우기가 500이 된다(리뷰)
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)
    assert (count(conn, activity_picks, me), conn.scalar(select(func.count()).where(users.c.id == me))) == (0, 0)
    assert count(conn, activity_picks, other) == 1


@pytest.mark.parametrize("delete_reviews", [False, True])
def test_reviews(conn, make, delete_reviews):
    me, other = people_ids(conn, 2)
    pids = [make() for _ in range(4)]
    shown = review(conn, me, pids[0])
    hidden = review(conn, me, pids[1], hidden_at=AT)
    reported = review(conn, me, pids[2])
    report(conn, other, review_id=reported)
    hidden_reported = review(conn, me, pids[3], hidden_at=AT)
    report(conn, other, review_id=hidden_reported)
    theirs = review(conn, other, pids[0])
    helpful(conn, me, theirs)
    helpful(conn, other, shown)
    delete_user(conn, me, reason="탈퇴", delete_reviews=delete_reviews)
    # 숨긴 리뷰는 지운다. 숨기지 않은 리뷰는 '탈퇴한 사용자'로 남고 delete_reviews면 지운다.
    # 지울 리뷰에 처리 전 신고가 있으면 deleted_at만 적는다(4-10절, 4-3절)
    want = {theirs: (other, None, False), hidden_reported: (None, None, True)}
    want |= {reported: (None, None, True)} if delete_reviews else {shown: (None, None, False), reported: (None, None, False)}
    assert left_reviews(conn, [shown, hidden, reported, hidden_reported, theirs]) == want
    # 내가 누른 도움이 됐어요가 없다(DIFF-323)
    assert count(conn, review_helpful, me) == 0


def test_drops_reviews_deferred_by_my_reports(conn, make):
    me, other, third = people_ids(conn, 3)
    pids = [make() for _ in range(2)]
    only_mine = review(conn, other, pids[0], deleted_at=AT)
    report(conn, me, review_id=only_mine)
    also_theirs = review(conn, other, pids[1], deleted_at=AT)
    report(conn, me, review_id=also_theirs)
    report(conn, third, review_id=also_theirs)
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)
    # 내 처리 전 신고 때문에 지우기를 미룬 남의 리뷰는 신고와 함께 바로 지운다. 남의 처리 전 신고도 있으면 둔다(S53 재리뷰)
    assert left_reviews(conn, [only_mine, also_theirs]) == {also_theirs: (other, None, True)}


def test_hold_keeps_hidden_reviews_until_release(conn, make):
    me, other = people_ids(conn, 2)
    pids = [make() for _ in range(3)]
    hidden = review(conn, me, pids[0], hidden_at=AT)
    hidden_reported = review(conn, me, pids[1], hidden_at=AT)
    report(conn, other, review_id=hidden_reported)
    shown = review(conn, me, pids[2])
    # 이의 검토 중 탈퇴: 숨긴 리뷰는 delete_reviews와 관계없이 남기고 hold_id를 적는다(4-10절)
    forget_user(conn, me, delete_reviews=True, hold_id=7)
    assert left_reviews(conn, [hidden, hidden_reported, shown]) == {hidden: (None, 7, False), hidden_reported: (None, 7, False)}
    release_hold(conn, 7)
    assert left_reviews(conn, [hidden, hidden_reported, shown]) == {hidden_reported: (None, None, True)}


def add_proof(conn, rid):
    """사진 줄 하나. 파일 이름을 돌려준다."""
    name = f"proof-{rid}.{'a' * 22}.jpg"
    conn.execute(review_proofs.insert().values(review_id=rid, path=name, uploaded_at=AT))
    return name


def proof_rows(conn, ids):
    return conn.scalars(select(review_proofs.c.review_id).where(review_proofs.c.review_id.in_(ids))).all()


@pytest.mark.parametrize("delete_reviews", [False, True])
def test_withdrawal_drops_proofs(conn, make, delete_reviews):
    me, other = people_ids(conn, 2)
    pids = [make() for _ in range(3)]
    shown = review(conn, me, pids[0])
    hidden = review(conn, me, pids[1], hidden_at=AT)
    reported = review(conn, me, pids[2])
    report(conn, other, review_id=reported)
    theirs = review(conn, other, pids[0])
    names = [add_proof(conn, rid) for rid in (shown, hidden, reported)]
    add_proof(conn, theirs)
    _, proofs = delete_user(conn, me, reason="탈퇴", delete_reviews=delete_reviews)
    # '탈퇴한 사용자'로 남는 리뷰, 지우는 리뷰, 지우기를 미룬 리뷰 모두 사진 줄을 지우고 확정한 뒤 지울 파일 이름을 준다(4-10절)
    assert sorted(proofs) == sorted(names)
    assert proof_rows(conn, [shown, hidden, reported, theirs]) == [theirs]


def test_hold_drops_proofs_now(conn, make):
    [me] = people_ids(conn, 1)
    hidden = review(conn, me, make(), hidden_at=AT)
    name = add_proof(conn, hidden)
    # 이의 검토 중 탈퇴로 남겨 두는 숨긴 리뷰도 사진은 지금 지운다. 그래서 release_hold에는 지울 사진이 없다
    assert forget_user(conn, me, delete_reviews=False, hold_id=7) == [name]
    assert proof_rows(conn, [hidden]) == []


def test_proof_file_is_removed_after_commit(conn, make, tmp_path, monkeypatch):
    monkeypatch.setenv("PROOF_DIR", str(tmp_path))
    [me] = people_ids(conn, 1)
    name = add_proof(conn, review(conn, me, make()))
    (tmp_path / name).write_bytes(b"x")
    _, proofs = delete_user(conn, me, reason="탈퇴", delete_reviews=False)
    # 거래 안에서는 파일을 둔다. 되돌려지면 줄이 남아 파일을 가리켜야 한다(S54 ① 리뷰)
    assert (tmp_path / name).exists()
    unlink_proofs(proofs)
    assert list(tmp_path.iterdir()) == []


def test_unlink_proofs_does_not_raise(monkeypatch, tmp_path, caplog):
    # 응답 뒤와 run_queue(예외를 내지 않는다)에서 부른다. 남은 파일은 운영 명령 proofs가 거둔다
    monkeypatch.setenv("PROOF_DIR", str(tmp_path / "없음"))
    unlink_proofs([f"proof-1.{'a' * 22}.jpg"])
    assert "지우지 못했다" in caplog.text


def test_chats(conn, make):
    me, a, b, c = people_ids(conn, 4)
    pid = make()
    pending = ask(conn, me, a, pid)
    declined = ask(conn, b, me, None, status="declined")
    silent = ask(conn, a, me, pid, status="declined", silent=True)
    live = ask(conn, me, a, None, status="accepted")
    say(conn, live, "from", "질문")
    say(conn, live, "to", "답")
    gone = ask(conn, b, me, pid, status="accepted", from_state="left")
    kept = ask(conn, c, me, pid, status="accepted", from_state="left")
    report(conn, c, request_id=kept)
    mine = ask(conn, a, me, pid, status="accepted", from_state="blocked")
    report(conn, me, request_id=mine)
    asked = ask(conn, me, c, None)
    report(conn, c, request_id=asked)
    report(conn, me, review_id=review(conn, a, pid))
    block(conn, me, b)
    block(conn, c, me, anon_only=True)
    block(conn, a, b)
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)

    c_ = chat_requests.c
    rows = conn.execute(select(c_.id, c_.from_user, c_.to_user, c_.from_state, c_.to_state).where(
        c_.id.in_([pending, declined, silent, live, gone, kept, mine, asked])
    )).all()
    # 대기 중·미수락은 지운다. 상대가 끝낸 방도 지운다. 처리 전 신고가 있으면 두 사람 모두에게서 없애고 줄은 남긴다
    # (4-4절 '지우기', 처리방침 제7조 6항). 남는 방은 내 쪽을 비우고 withdrawn으로 적는다(S39 리뷰).
    # 내가 한 신고는 처리 전 것도 지워 그 방도 지워진다
    assert sorted(rows) == sorted([
        (live, None, a, "withdrawn", None), (kept, c, None, "left", "withdrawn"), (asked, None, c, "withdrawn", "left"),
    ])
    assert waiting(conn, c) == 0  # 남긴 요청은 받은 사람의 답을 기다리는 후배에도 없다(S53 재리뷰)
    assert conn.scalar(select(func.count()).where(chat_messages.c.request_id == live)) == 2
    seen = room(conn, a, live)
    assert (seen["ended"], seen["peer"]) == ("withdrawn", None)
    assert conn.scalar(select(func.count()).where(reports.c.reporter_id == me)) == 0
    assert conn.execute(select(chat_blocks.c.user_id, chat_blocks.c.blocked_id).where(
        (chat_blocks.c.user_id.in_([me, a, b, c])) | (chat_blocks.c.blocked_id.in_([me, a, b, c]))
    )).all() == [(a, b)]


def test_hidden_messages_are_held(conn, fake_clock):
    me, a, b = people_ids(conn, 3)
    email = email_of(conn, me)
    talk = ask(conn, me, a, None, status="accepted")
    m1 = say(conn, talk, "from", "숨긴 내 글", hidden_at=AT)
    say(conn, talk, "to", "숨긴 상대 글", hidden_at=AT)
    say(conn, talk, "from", "보이는 내 글")
    theirs = report(conn, a, request_id=talk)
    report(conn, me, request_id=talk)
    first = ask(conn, me, b, None)
    m2 = say(conn, first, "from", "숨긴 첫 질문", minutes=1, hidden_at=AT)
    say(conn, ask(conn, a, me, None, status="accepted"), "from", "상대가 쓴 숨긴 글", hidden_at=AT)
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)

    rows = conn.execute(select(report_holds).where(report_holds.c.writer_email == email).order_by(report_holds.c.id)).all()
    # 내가 쓴 숨긴 메시지와 그 대화의 신고 기록을 이메일·만료(6개월)와 함께 둔다(4-10절). 내가 한 신고는 지워져 없다
    assert [(x.expires_at, x.data["request_id"]) for x in rows] == [(date(2027, 4, 26), talk), (date(2027, 4, 26), first)]
    held, asked = rows[0].data, rows[1].data
    assert [(x["id"], x["text"], datetime.fromisoformat(x["at"])) for x in held["messages"]] == [(m1, "숨긴 내 글", fake_clock.now)]
    assert [(x["id"], x["reporter_id"], datetime.fromisoformat(x["created_at"]), x["done_at"]) for x in held["reports"]] == [
        (theirs, a, AT, None)
    ]
    assert ([x["id"] for x in asked["messages"]], asked["reports"]) == ([m2], [])
    assert conn.scalar(select(func.count()).where(chat_requests.c.id == first)) == 0  # 대기 중 요청은 지웠다


def test_held_reports_keep_reason_after_reporter_leaves(conn):
    # 보관한 신고 기록에 사유와 내용이 있어, 그 뒤 신고한 사람이 탈퇴해 신고 줄이 지워져도 남는다(v2-1106 11-3절, 4-10절)
    me, a = people_ids(conn, 2)
    email = email_of(conn, me)
    talk = ask(conn, me, a, None, status="accepted")
    say(conn, talk, "from", "숨긴 내 글", hidden_at=AT)
    old = report(conn, a, request_id=talk, done_at=AT)  # 사유를 받기 전의 신고
    new = report(conn, a, request_id=talk, reason="other", detail="돈을 보내 달래요")
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)
    delete_user(conn, a, reason="탈퇴", delete_reviews=False)

    assert conn.scalar(select(func.count()).where(reports.c.id.in_([old, new]))) == 0
    [held] = conn.scalars(select(report_holds.c.data).where(report_holds.c.writer_email == email)).all()
    assert [(x["id"], x["reason"], x["detail"]) for x in held["reports"]] == [(old, None, None), (new, "other", "돈을 보내 달래요")]


def test_hidden_photo_is_held_after_room_is_gone(conn, fake_clock):
    # 숨긴 사진 글은 종류와 사진(base64)을 함께 둔다. 상대도 나가 방과 사진 줄이 지워져도 6개월 남는다(v2-1106 11-1절, 4-10절)
    me, a = people_ids(conn, 2)
    email = email_of(conn, me)
    talk = ask(conn, me, a, None, status="accepted")
    photo = say(conn, talk, "from", "", kind="image", hidden_at=AT)
    jpeg = bytes([0xFF, 0xD8, 0xFF]) + "사진".encode()
    conn.execute(chat_images.insert().values(message_id=photo, data=jpeg, created_at=AT))
    link = say(conn, talk, "from", "https://a.com", kind="link", hidden_at=AT)
    shown = say(conn, talk, "from", "", kind="image")
    conn.execute(chat_images.insert().values(message_id=shown, data=jpeg, created_at=AT))
    text = say(conn, talk, "from", "숨긴 글", hidden_at=AT)
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)
    leave(conn, a, talk)

    assert conn.scalar(select(func.count()).where(chat_requests.c.id == talk)) == 0
    assert conn.scalar(select(func.count()).select_from(chat_images).where(chat_images.c.message_id.in_([photo, shown]))) == 0
    [held] = conn.scalars(select(report_holds.c.data).where(report_holds.c.writer_email == email)).all()
    assert [x | {"at": datetime.fromisoformat(x["at"])} for x in held["messages"]] == [
        {"id": photo, "kind": "image", "text": "", "image": base64.b64encode(jpeg).decode(), "at": fake_clock.now},
        {"id": link, "kind": "link", "text": "https://a.com", "at": fake_clock.now},
        {"id": text, "kind": "text", "text": "숨긴 글", "at": fake_clock.now},  # 숨기지 않은 사진은 두지 않는다
    ]


def test_forgets_the_rest(conn):
    [me] = people_ids(conn, 1)
    conn.execute(rank_history.insert().values(season="2026-1학기", user_id=me, role="student", rank=1, total=1, score=10))
    delete_user(conn, me, reason="탈퇴", delete_reviews=False)
    assert count(conn, rank_history, me) == 0


def test_purge_expired(conn, make, fake_clock):
    today = clock.now().date()
    ids = [
        conn.scalar(report_holds.insert().values(data={}, writer_email="s53hold@gmail.com", expires_at=day).returning(report_holds.c.id))
        for day in (today, today + timedelta(days=1))
    ]
    me, other = people_ids(conn, 2)
    now = clock.now()
    # 차단 뒤 상대가 거절한 내 요청은 60초 동안 되돌릴 수 있어 남고, 그 뒤 두 사람 모두에게 없는 대화로 지운다(S48에서 넘김)
    old = ask(conn, me, other, None, status="declined", from_state="blocked", decided_at=now - timedelta(seconds=60))
    fresh = ask(conn, me, other, None, status="declined", from_state="blocked", decided_at=now)
    reported = ask(conn, me, other, None, status="accepted", from_state="left", to_state="blocked")
    report(conn, other, request_id=reported)
    # 지우기를 미룬 리뷰도 처리 전 신고가 없으면 5절 문장대로 지운다. 신고한 사람이 탈퇴해 신고가 지워지면 남지 않게(S53 리뷰)
    deferred = review(conn, me, make(), deleted_at=AT)
    deferred_reported = review(conn, other, make(), deleted_at=AT)
    report(conn, me, review_id=deferred_reported)
    purge_expired(conn)
    assert conn.scalars(select(report_holds.c.id).where(report_holds.c.id.in_(ids))).all() == ids[1:]
    left = conn.scalars(select(chat_requests.c.id).where(chat_requests.c.id.in_([old, fresh, reported]))).all()
    assert sorted(left) == sorted([fresh, reported])
    assert left_reviews(conn, [deferred, deferred_reported]) == {deferred_reported: (other, None, True)}
