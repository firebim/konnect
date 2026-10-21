"""programs API(programs 명세 6절, server.md S24~S29). 모두 로그인이 필요하다(6-1절)."""

from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Path, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from konnect.account import profile
from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.core.tables.account import users
from konnect.programs import judge, query

router = APIRouter()

# 프로그램 식별자. bigint 밖을 DB에 넘기면 500이 나서 422로 막는다(S23 리뷰).
ProgramId = Annotated[int, Path(ge=-(2**63), le=2**63 - 1)]


class Save(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    notify: bool


class Done(BaseModel):  # 요청과 응답이 같은 모양이다(6-5절)
    model_config = ConfigDict(strict=True, extra="forbid")
    done: bool


class Saved(BaseModel):
    saved: bool
    notify: bool | None
    saved_count: int


class ProgramItem(BaseModel):
    """홈 목록의 줄(6-2절)."""

    id: int
    title: str | None
    dept: str
    category: str | None
    summary: str | None
    info: str | None
    apply_start: str | None
    apply_end: str | None
    posted_at: date | None
    closed: bool
    views: int
    saved_count: int
    saved: bool
    notify: bool | None
    verdict: Literal["ok", "no", "need_info", "check"]
    reason: str | None


class ProgramList(BaseModel):  # 이름은 types.ts와 같다
    profile_ready: bool
    items: list[ProgramItem]


class Cond(BaseModel):
    """판정 줄의 칩 하나(4-3절)."""

    label: str
    state: Literal["pass", "fail", "missing", "unknown"]
    tone: Literal["sem", "gpa", "lang", "major", "any"]
    tip: str


class Ask(BaseModel):
    field: str  # GET /api/me 칸 이름
    text: str


class Task(BaseModel):
    no: int
    date: str | None
    text: str
    done: bool
    is_deadline: bool


class ProgramDetailBase(BaseModel):
    """상세(6-3절)의 졸업생 응답. 판정·담기·준비할 일 칸이 없다(PLAN-402)."""

    id: int
    title: str | None
    dept: str
    category: str | None
    apply_start: str | None
    apply_end: str | None
    closed: bool
    url: str
    needs_original: bool
    summary_table: list[tuple[str, str]]


class Judgement(BaseModel):  # 이름은 types.ts와 같다
    """판정 물어보기(6-6절)의 응답. 칸의 뜻은 상세(6-3절)와 같다."""

    verdict: Literal["ok", "no", "need_info", "check"]
    reason: str | None
    conds: list[Cond]
    asks: list[Ask]
    alt: ProgramItem | None


class StudentProgram(ProgramItem, ProgramDetailBase):
    """상세(6-3절)의 재학생 응답. 6-2절 줄의 칸 모두와 판정 줄·대신 지원·준비할 것."""

    conds: list[Cond]
    asks: list[Ask]
    alt: ProgramItem | None
    tasks: list[Task]


class Gain(BaseModel):  # 이름은 types.ts와 같다
    by_field: dict[str, int]
    unknown_total: int


class PlanProgram(BaseModel):
    """달력(6-8절)의 담은 프로그램. 막대는 날짜만이고 마감을 모르면 둘 다 None이다."""

    id: int
    title: str | None
    category: str | None
    bar_start: str | None
    bar_end: str | None
    closed: bool


class PlanTask(Task):
    program_id: int


class Plans(BaseModel):
    programs: list[PlanProgram]
    tasks: list[PlanTask]


class PickItem(BaseModel):
    id: int
    title: str | None
    category: str | None
    dept: str
    posted_at: date | None


class PickList(BaseModel):
    items: list[PickItem]


def _judged(conn, me, found, mine):
    """[(6-2절 줄, 판정, 판정 줄)]. 목록·상세·판정 물어보기·건수가 같은 순서(파일 → 원문 확인 필요 → 판정)로
    판정하게 하나로 둔다(S24 리뷰). `found`는 `query.read`의 줄, `mine`은 `query.my_saved`다.
    줄에는 상세가 쓰는 `needs_original`도 있다."""
    files = query.files(conn, [p["id"] for p in found])
    out = []
    for p in found:
        original = judge.needs_original(p["info_location"], files.get(p["id"], []))
        verdict, rows = judge.judge(p["facts"], me, original)
        reason = judge.explain(verdict, rows, me)["reason"]
        item = p | {"needs_original": original, "saved": p["id"] in mine, "notify": mine.get(p["id"]), "verdict": verdict, "reason": reason}
        out.append((item, verdict, rows))
    return out


def _tasks(p, done):
    """준비할 것(4-8절). 상세와 달력이 같이 쓴다. `done`은 `query.checks`다.
    끝낸 표시의 글자가 지금 글자와 다르면 다시 추출된 것이라 끝내지 않은 것이다."""
    end = p["apply_end"] and p["apply_end"][:10]
    return [
        {"no": t["ord"], "date": t["date"], "text": t["text"], "done": (t["ord"], t["text"]) in done}
        | {"is_deadline": end is not None and t["date"] == end}
        for t in (p["facts"] or {}).get("tasks") or []
    ]


@router.get("/programs")
def programs(user_id: LoggedIn, conn: Conn) -> ProgramList:
    """홈 목록(6-2절): 마감이 지나지 않은 보이는 프로그램 전부와 내가 담은 것 전부. 순서는 정하지 않는다."""
    me = profile.read_me(conn, user_id)
    if me["role"] != "student":
        raise api_error(403, "students_only")
    s, mine = me["student"], query.my_saved(conn, user_id)
    # 마감 전에 담은 것은 두 쪽에 다 있어 id로 겹친 줄을 뺀다
    found = {p["id"]: p for p in query.read(conn, s["is_intl"], open_only=True) + query.read(conn, s["is_intl"], list(mine))}
    items = [item for item, _, _ in _judged(conn, me, list(found.values()), mine)]
    ready = None not in (me["department"], s["semesters_done"], s["adm_year"])  # 이수 학기 0도 값이다
    return ProgramList(profile_ready=ready, items=items)


@router.get("/programs/gain")  # {program_id}보다 먼저 둔다. 뒤에 두면 그쪽에 잡혀 422다
def gain(user_id: LoggedIn, conn: Conn) -> Gain:
    """입력하면 판정되는 건수(6-7절, 4-7절). 마감 전의 보이는 프로그램을 목록과 같은 판정 함수로 판정해 센다."""
    me = profile.read_me(conn, user_id)
    if me["role"] != "student":
        raise api_error(403, "students_only")
    found = query.read(conn, me["student"]["is_intl"], open_only=True)
    return Gain(**judge.gain(_judged(conn, me, found, {})))  # 건수는 담았는지를 쓰지 않는다


@router.get("/me/plans")
def plans(user_id: LoggedIn, conn: Conn) -> Plans:
    """달력(6-8절): 담은 프로그램 전부(마감이 지난 것 포함)와 그 준비할 일. 담은 뒤 보이지 않게 된 것은 뺀다(S26 리뷰).
    같은 날 마감은 화면이 API 순서대로 두므로 식별자 순으로 준다(결정 기록 2026-10-19-plans-bar-end-date-only.md)."""
    me = profile.read_me(conn, user_id)
    if me["role"] != "student":
        raise api_error(403, "students_only")
    found = sorted(query.read(conn, me["student"]["is_intl"], list(query.my_saved(conn, user_id))), key=lambda p: p["id"])
    items, tasks = [], []
    for p in found:
        start = end = None  # 마감을 모르면 막대가 없다
        if p["apply_end"]:
            end = p["apply_end"][:10]  # 시각이 있어도 날짜만(같은 결정 기록)
            start = p["apply_start"]
            if start is None or start > end:  # AI가 마감보다 늦게 뽑은 시작일은 없는 것으로 본다(거꾸로 된 막대는 못 그린다)
                start = str(date.fromisoformat(end) - timedelta(days=3))
        items.append(PlanProgram(**p, bar_start=start, bar_end=end))
        # shortcut: 담은 프로그램마다 체크를 한 번씩 읽는다. 담은 수가 수십을 넘으면 한 문장으로 읽는다
        tasks += [t | {"program_id": p["id"]} for t in _tasks(p, query.checks(conn, user_id, p["id"]))]
    return Plans(programs=items, tasks=tasks)


@router.get("/programs/pick")  # {program_id}보다 먼저 둔다. 뒤에 두면 그쪽에 잡혀 422다
def pick(
    user_id: LoggedIn,
    conn: Conn,
    q: Annotated[str, Query(pattern=r"^[^\x00]*$")] = "",  # NUL은 PostgreSQL이 받지 않아 500이 된다
    category: Literal[*query.CATEGORY_KEYS.values()] | None = None,
) -> PickList:
    """참여했던 활동 고르기(6-9절, 모두). 검색어는 홈 검색처럼 앞뒤 빈칸을 뺀다(3-2절).
    졸업생은 신분을 받지 않아 유학생 졸업생도 한국어·문화를 고를 수 없다(4-2절)."""
    s = profile.read_me(conn, user_id)["student"]
    return PickList(items=query.pick(conn, s is not None and s["is_intl"], q.strip(), category))


@router.get("/programs/{program_id}")
def program(program_id: ProgramId, request: Request, user_id: LoggedIn, conn: Conn) -> StudentProgram | ProgramDetailBase:
    """상세(6-3절). 대표가 아닌 식별자면 대표를 돌려준다(4-1절). 처음 열면 조회 기록을 남긴다(4-8절)."""
    # 탈퇴(forget_user)가 기록을 지운 뒤 조회 기록이 들어가 500이 나지 않게 users 줄을 FOR SHARE로 읽는다.
    # 탈퇴가 먼저 확정되면 read_me가 401이다
    conn.execute(select(users.c.id).where(users.c.id == user_id).with_for_update(read=True))
    me = profile.read_me(conn, user_id)
    s = me["student"]
    found = query.read(conn, s is not None and s["is_intl"], [program_id])  # 졸업생에게 한국어·문화는 없다(4-2절)
    if not found:
        raise api_error(404, "program_not_found")
    p = found[0]
    # GET은 다른 출처 막기(main.py)를 거치지 않는다. 10/28 뒤 다른 *.kookmin.ac.kr 페이지의 <img>도 쿠키를 싣고 오므로
    # 같은 출처의 fetch(헤더가 없는 옛 브라우저 포함)만 기록한다(결정 기록 2026-10-21-detail-view-same-origin.md)
    if request.headers.get("sec-fetch-site") in (None, "same-origin"):
        query.view(conn, user_id, p["id"])
    facts = p["facts"] or {}
    table = facts.get("fields") or []
    if s is None:  # 졸업생에게는 판정 함수를 부르지 않는다(판정 함수는 재학생 값만 받는다, S18 리뷰)
        original = judge.needs_original(p["info_location"], query.files(conn, [p["id"]]).get(p["id"], []))
        return ProgramDetailBase(**p, needs_original=original, summary_table=table)
    p["views"] = query.views(conn, p["id"])  # 이번 조회와, 거의 동시에 먼저 확정된 같은 사람의 조회를 센다
    mine = query.my_saved(conn, user_id)
    [(item, verdict, rows)] = _judged(conn, me, [p], mine)
    # 대신 지원은 지원 불가일 때만 고르므로 그때만 마감 전 프로그램을 모두 판정한다(4-6절)
    others = _judged(conn, me, query.read(conn, s["is_intl"], open_only=True), mine) if verdict == "no" else []
    tasks = _tasks(p, query.checks(conn, user_id, p["id"]) if item["saved"] else set())
    return StudentProgram(**(item | judge.explain(verdict, rows, me)), alt=judge.alt(item, verdict, others), tasks=tasks, summary_table=table)


def _student_program(conn, user_id, program_id):
    """재학생이 담기·체크하거나 판정을 물을 프로그램(지금의 대표 줄). 졸업생은 403, 보이지 않으면 404(6-1절).

    users 줄을 FOR SHARE로 읽는다. 졸업생으로 바꾸는 거래(forget_student_plans)와 겹쳐 졸업생 계정에
    담기·체크가 남지 않게 하려는 것이다(S22 리뷰). 그 거래는 역할을 바꾸는 UPDATE를 먼저 한다.
    """
    me = conn.execute(select(users.c.role, users.c.is_intl).where(users.c.id == user_id).with_for_update(read=True)).first()
    if me is None:  # 로그인을 확인한 뒤 같은 사람의 탈퇴가 먼저 확정됐다
        raise api_error(401, "not_logged_in")
    if me.role != "student":
        raise api_error(403, "students_only")
    found = query.read(conn, me.is_intl, [program_id])
    if not found:
        raise api_error(404, "program_not_found")
    return found[0]


@router.put("/programs/{program_id}/save")
def save(program_id: ProgramId, body: Save, user_id: LoggedIn, conn: Conn) -> Saved:
    rep = _student_program(conn, user_id, program_id)["id"]
    query.save(conn, user_id, rep, body.notify)
    return Saved(saved=True, notify=body.notify, saved_count=query.saved_count(conn, rep))


@router.delete("/programs/{program_id}/save")
def unsave(program_id: ProgramId, user_id: LoggedIn, conn: Conn) -> Saved:
    rep = _student_program(conn, user_id, program_id)["id"]
    query.unsave(conn, user_id, rep)
    return Saved(saved=False, notify=None, saved_count=query.saved_count(conn, rep))


@router.put("/programs/{program_id}/tasks/{no}")
def check_task(program_id: ProgramId, no: int, body: Done, user_id: LoggedIn, conn: Conn) -> Done:
    program = _student_program(conn, user_id, program_id)
    if not query.is_saved(conn, user_id, program["id"]):
        raise api_error(409, "not_saved")
    tasks = (program["facts"] or {}).get("tasks") or []
    text = next((t["text"] for t in tasks if t["ord"] == no), None)
    if text is None:  # 다시 추출돼 그 순서가 없다. no를 DB에 넘기기 전에 거른다(int 밖이면 500)
        raise api_error(404, "task_not_found")
    if body.done:
        query.check_task(conn, user_id, program["id"], no, text)
    else:
        query.uncheck_task(conn, user_id, program["id"], no)
    return body


@router.post("/programs/{program_id}/judge")
def judge_preview(program_id: ProgramId, user_id: LoggedIn, conn: Conn, body: dict = Body()) -> Judgement:
    """보낸 값을 저장된 내 정보 위에 얹어 이 프로그램을 판정한다(6-6절, 4-4절). DB는 바꾸지 않는다(DEC-512).
    본문을 dict로 받아야 5·null이 validate_patch 전에 422가 된다(S13). 본문이 dict면 졸업생 403은 값을 검사하기 전이다."""
    p = _student_program(conn, user_id, program_id)
    me = profile.read_me(conn, user_id)
    sent = profile.validate_patch(me, body)
    intl = me["student"]["is_intl"]  # 보이는 프로그램은 저장된 신분으로 고른다(상세와 같다)
    s = me["student"] | {k: v for k, v in sent.items() if k in me["student"]}
    s["grade"] = profile.grade(s["semesters_done"])  # judge는 grade를 그대로 믿는다(S18 리뷰)
    me = me | {k: v for k, v in sent.items() if k in me} | {"student": s}  # department·name은 바깥 칸이다
    mine = query.my_saved(conn, user_id)
    [(item, verdict, rows)] = _judged(conn, me, [p], mine)
    others = _judged(conn, me, query.read(conn, intl, open_only=True), mine) if verdict == "no" else []
    return Judgement(verdict=verdict, **judge.explain(verdict, rows, me), alt=judge.alt(item, verdict, others))
