"""programs API(programs 명세 6절, server.md S24~S29). 모두 로그인이 필요하다(6-1절)."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Path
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


@router.get("/programs")
def programs(user_id: LoggedIn, conn: Conn) -> ProgramList:
    """홈 목록(6-2절): 마감이 지나지 않은 보이는 프로그램 전부와 내가 담은 것 전부. 순서는 정하지 않는다."""
    me = profile.read_me(conn, user_id)
    if me["role"] != "student":
        raise api_error(403, "students_only")
    s, mine = me["student"], query.my_saved(conn, user_id)
    # 마감 전에 담은 것은 두 쪽에 다 있어 id로 겹친 줄을 뺀다
    found = {p["id"]: p for p in query.read(conn, s["is_intl"], open_only=True) + query.read(conn, s["is_intl"], list(mine))}
    files = query.files(conn, list(found))
    items = []
    for p in found.values():
        verdict, rows = judge.judge(p["facts"], me, judge.needs_original(p["info_location"], files.get(p["id"], [])))
        reason = judge.explain(verdict, rows, me)["reason"]
        items.append(p | {"saved": p["id"] in mine, "notify": mine.get(p["id"]), "verdict": verdict, "reason": reason})
    ready = None not in (me["department"], s["semesters_done"], s["adm_year"])  # 이수 학기 0도 값이다
    return ProgramList(profile_ready=ready, items=items)


def _student_program(conn, user_id, program_id):
    """재학생이 담기·체크할 프로그램(지금의 대표 줄). 졸업생은 403, 보이지 않으면 404(6-1절).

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
