"""휴대폰 알림 구독과 보내기(notify 명세 5-1·5-2절, 8-2절, server.md S55), 확정 뒤 대화 휴대폰 알림 보내기(S56),
반복 작업과 마감 휴대폰 알림(5-3절, S58)."""

import asyncio
import json
import logging
import os
import re
from datetime import datetime, time
from time import monotonic

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert

from konnect.account import alumni
from konnect.core import clock, db
from konnect.core.tables.account import users
from konnect.core.tables.notify import alerts as alert_rows  # 모듈 alerts와 이름이 겹친다
from konnect.core.tables.notify import chat_viewing, push_subs
from konnect.notify import alerts

log = logging.getLogger(__name__)

MAX_ENDPOINT = 2000  # 유일 색인 한계(약 2.7KB)보다 아래(S40 리뷰, 10/21 사용자 정함)
MAX_SUBS = 5  # 한 사람의 구독 수. 넘으면 가장 먼저 저장한 것부터 지운다(10/21 사용자 정함). 같은 계정이 다시 저장해도 그대로다
TTL = 24 * 60 * 60  # 1일(5-2절)
TIMEOUT = 5  # 구독 하나에 5초까지(5-2절)
# 한 번 부를 때 전체 5초. 넘으면 남은 구독은 건너뛰고 기록만 남긴다(10/22 사용자 정함, PR #243)
# ponytail: 구독 사이에만 재서 보내는 중인 구독 하나만큼 넘을 수 있다. 꼭 5초에 끊어야 하면 스레드로 끊는다
TOTAL = 5
EVERY = 60  # 반복 작업은 1분마다 깬다(5-3절)
PUSH_HOUR = 9  # 마감 휴대폰 알림은 한국 시간 오전 9시 뒤(5-3절)
DEADLINE_DAYS = (7, 1)  # 휴대폰으로는 마감 D-7·D-1(PLAN-396). 오늘 마감은 알림함에만 있다
MAX_TRIES = 5  # 실패한 사람이 있으면 다음 분에 다시 훑되 하루 5번까지. 계속 실패하는 사람 때문에 매분 모두를 훑지 않는다(S58 재리뷰)

# 서버가 이 주소로 요청을 보내므로 알려진 브라우저 알림 서버만 받는다(5-1절). URL을 나눠 호스트를 보지 않고 전체를 맞춘다.
# 나눠 보면 'x@호스트', '호스트\@다른 곳', 포트처럼 검사와 실제 요청이 다르게 읽는 주소가 생긴다.
# 호스트 바로 뒤는 '/'이고, 그 뒤는 URL에 쓰는 글자만 받는다(빈칸·역슬래시·'#'·줄바꿈은 안 된다).
_LABELS = r"(?:[a-z0-9-]+\.)+"
_ENDPOINT = re.compile(
    rf"https://(?:fcm\.googleapis\.com|{_LABELS}push\.services\.mozilla\.com|{_LABELS}push\.apple\.com|{_LABELS}notify\.windows\.com)"
    r"/[A-Za-z0-9\-._~%!$&'()*+,;=:@/?]*"
)


def valid_endpoint(endpoint):
    return len(endpoint) <= MAX_ENDPOINT and _ENDPOINT.fullmatch(endpoint) is not None


def save(conn, user_id, endpoint, p256dh, auth):
    """구독을 넣는다. 같은 주소가 있으면 키를 바꾸고 지금 계정으로 옮긴다(5-1절). 주소는 부른 쪽이 valid_endpoint로 봤다."""
    c = push_subs.c
    keys = {"user_id": user_id, "p256dh": p256dh, "auth": auth}
    # 다른 계정에서 옮겨 오면 새 번호를 받아 아래 5개 제한에 먼저 걸리지 않는다(S55 리뷰). 같은 계정이 다시 저장하면 번호를 둬
    # 앱을 연 순서를 남기지 않는다(S55 재리뷰). 줄을 그 자리에서 고치므로 같은 때 온 로그아웃도 이 줄을 지운다.
    new_id = case((c.user_id == user_id, c.id), else_=func.nextval(func.pg_get_serial_sequence("push_subs", "id")))
    conn.execute(insert(push_subs).values(endpoint=endpoint, **keys).on_conflict_do_update(index_elements=[c.endpoint], set_=keys | {"id": new_id}))
    newest = select(c.id).where(c.user_id == user_id).order_by(c.id.desc()).limit(MAX_SUBS)
    conn.execute(push_subs.delete().where(c.user_id == user_id, c.id.not_in(newest)))


def remove_endpoint(conn, endpoint):
    """그 주소의 구독을 누구의 것이든 지운다(8-2절. 그 주소는 그 기기에서만 알 수 있다). 로그아웃이 부른다.
    저장될 수 없는 주소(긴 주소, NUL 같은 글자)는 찾지 않는다. 로그아웃은 본문 때문에 422나 DB 오류(500)를 내면
    세션이 남는다(S17·S55 리뷰)."""
    if valid_endpoint(endpoint):
        conn.execute(push_subs.delete().where(push_subs.c.endpoint == endpoint))


def send(conn, user_id, title, body, path, tag):
    """그 사람의 구독마다 휴대폰 알림을 보낸다(5-2절). 실패해도 예외를 내지 않는다(부른 요청은 성공이다).

    404·410이면 그 구독을 지운다. 그 밖의 실패는 사람 번호와 상태 코드(없으면 예외 이름)만 기록한다.
    예외 글에는 알림 서버의 응답 본문이나 구독 주소가 들어 있어 남기지 않는다.
    """
    key, subject = os.environ.get("VAPID_PRIVATE_KEY"), os.environ.get("VAPID_SUBJECT")
    if not key or not subject:
        log.error("VAPID_PRIVATE_KEY·VAPID_SUBJECT가 없어 휴대폰 알림을 보내지 않는다")
        return
    # 불러오는 데 1초 넘게 걸린다. Vercel은 요청마다 켜질 수 있어 보낼 때만 불러온다.
    import pywebpush
    import requests

    data = json.dumps({"title": title, "body": body, "path": path, "tag": tag}, ensure_ascii=False)
    with requests.Session() as session:
        # 주소 검사(5-1절)는 첫 주소만 보므로 알림 서버가 다른 곳으로 넘겨도 따라가지 않는다(TooManyRedirects, S55 보안 리뷰)
        session.max_redirects = 0
        subs = conn.execute(select(push_subs).where(push_subs.c.user_id == user_id)).all()
        deadline = monotonic() + TOTAL
        for n, sub in enumerate(subs):
            if monotonic() >= deadline:
                log.warning("휴대폰 알림 전체 상한을 넘어 남은 구독을 건너뛰었다: 사람 %s 구독 %s개", user_id, len(subs) - n)
                break
            try:
                pywebpush.webpush(
                    {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data,
                    vapid_private_key=key,
                    vapid_claims={"sub": subject},  # webpush가 aud를 적어 넣으므로 구독마다 새로 만든다
                    ttl=TTL,
                    timeout=TIMEOUT,
                    requests_session=session,
                )
            except pywebpush.WebPushException as e:
                if e.status_code in (404, 410):
                    conn.execute(push_subs.delete().where(push_subs.c.id == sub.id))
                else:
                    log.warning("휴대폰 알림을 보내지 못했다: 사람 %s 상태 %s", user_id, e.status_code)
            except Exception as e:  # 연결 실패, 브라우저가 준 키가 틀림, 다른 곳으로 넘김 등
                log.warning("휴대폰 알림을 보내지 못했다: 사람 %s 상태 %s", user_id, type(e).__name__)


def deliver(note):
    """대화 휴대폰 알림을 보낸다. 요청 거래를 확정한 뒤 BackgroundTasks로 부른다(10/22 사용자 정함, S56 리뷰).
    거래 안에서 보내면 알림 서버를 기다리는 동안 잡은 줄을 놓지 않고, 되돌려진 글의 알림이 나간다.
    note는 alerts의 대화 함수가 돌려준 값이고 None(보고 있는 대화)이면 보내지 않는다. 구독은 따로 연 거래로 읽고 지운다."""
    if note is not None:
        with db.open_session() as s, s.begin():
            send(s, **note)


async def jobs():
    """반복 작업(5-3절). FastAPI가 켜질 때 NOTIFY_JOBS가 참이면 띄우고(api/main.py) 1분마다 tick을 부른다.
    DB와 알림 서버를 기다리는 동안 요청을 막지 않게 따로 된 스레드에서 돌고, 실패해도 기록하고 다음 분에 다시 한다."""
    done = {}
    while True:
        try:
            await asyncio.to_thread(tick, done)
        except Exception:
            log.exception("반복 작업이 실패했다")
        await asyncio.sleep(EVERY)


def tick(done):
    """마감 휴대폰 알림은 보낼 때가 된 뒤 하루 한 번 보내고, 하루 한 번 지난 줄을 지운다(5-3절).
    지우기가 실패해도 알림을 막지 않게 알림이 먼저다(S58 리뷰).
    `done`은 이 프로세스의 오늘 한 일이다. 다시 켜지면 비어 있어 또 하지만 `pushed`로 한 번만 간다.
    shortcut: 9시 뒤 하루 한 번만 훑어 그 뒤에 알림을 켠 사람은 그날 휴대폰 알림이 없다. 받아야 하면 1분마다 훑되 대상 사람을 줄인다."""
    today = clock.today()
    if done.get("day") != today:  # 날이 바뀌면 처음부터
        done.clear()
        done.update(day=today, tries=0)
    try:
        if not done.get("due"):
            ok = push_deadlines()  # DB에 아예 못 붙으면(사람 목록 읽기) 예외라 횟수에 세지 않고, DB가 돌아오면 그날 안에 보낸다
            if ok is not None:
                done["tries"] += 1
                done["due"] = ok or done["tries"] >= MAX_TRIES
        if not done.get("purge"):
            with db.open_session() as s, s.begin():
                purge(s)
            done["purge"] = True
    finally:
        # 7일 지난 동문 정보 파일(account 5-2절). 처리방침이 '늦어도 만든 날부터 7일'이라 1분마다 본다.
        # 위가 실패해도 돌고(S35 재리뷰), 이것이 실패해도 위를 막지 않게 끝에 둔다
        with db.open_session() as s, s.begin():
            alumni.drop_expired(s)


def purge(conn):
    """온 시각이 30일 지난 알림 줄과 시각이 지난 보는 중 줄을 지운다(5-3절)."""
    now = clock.now()
    conn.execute(alert_rows.delete().where(alert_rows.c.at < now - alerts.KEEP))
    conn.execute(chat_viewing.delete().where(chat_viewing.c.until < now))


def push_deadlines():
    """2026-11-06부터 한국 시간 9시 뒤, 남은 날이 7·1인 마감 알림(alerts.program_alerts)을 휴대폰으로 보낸다(5-3절, 3-8절).
    보낼 때 전이면 None, 실패한 사람이 있으면 거짓이라 다음 분에 다시 훑는다(tick). 날짜는 설정이 아니라 코드다.
    그날 담은 것(온 시각이 오늘 0시가 아님, DIFF-335)은 뺀다.

    `due:` 줄의 `pushed`를 거짓에서 참으로 바꾼 쪽만 보내 여러 번 돌거나 FastAPI가 여럿이어도 한 번이다.
    표시를 확정한 뒤 보내므로 보내기에 실패하면 다시 보내지 않는다(11절). 한 사람이 실패해도 다음 사람은 보낸다.
    """
    now = clock.now()
    if now.date() < clock.NOV6 or now.hour < PUSH_HOUR:
        return None
    midnight = datetime.combine(now.date(), time(), clock.KST)
    c = alert_rows.c
    with db.open_session() as s:
        students = s.scalars(select(users.c.id).where(users.c.role == "student", users.c.notify_deadline).order_by(users.c.id)).all()
    ok = True
    for uid in students:
        try:
            with db.open_session() as s:
                claimed = []
                for a in alerts.program_alerts(s, uid):
                    if a["kind"] != "due" or a["at"] != midnight or int(a["key"].rsplit(":", 1)[1]) not in DEADLINE_DAYS:
                        continue
                    claim = insert(alert_rows).values(user_id=uid, key=a["key"], at=a["at"], read=False, pushed=True)
                    claim = claim.on_conflict_do_update(index_elements=[c.user_id, c.key], set_={"pushed": True}, where=~c.pushed)
                    if s.execute(claim.returning(c.key)).first():
                        claimed.append(a)
                s.commit()
                for a in claimed:
                    # 알림함의 아래 글(3-2절)과 같고, 할 일을 다 끝냈으면 3-8절의 한 문장을 더한다
                    body = a["sub"] + (". 공식 경로로 지원하세요" if a["sub"] == "준비할 일을 모두 마쳤어요" else "")
                    if len(body) > alerts.BODY_MAX:
                        body = body[:alerts.BODY_MAX] + "…"
                    send(s, uid, a["title"], body, a["link"].removeprefix("/"), a["key"].rsplit(":", 1)[0])
                s.commit()  # 404·410 구독 지우기
        except Exception:
            log.exception("마감 휴대폰 알림을 보내지 못했다: 사람 %s", uid)
            ok = False
    return ok
