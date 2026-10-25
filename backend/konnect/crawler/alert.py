"""정기 실행의 실패 알림과 하루 요약을 팀 Gmail로 보낸다(collect 명세 9절, 작업 목록 collect.md 다음 묶음 '실패 알림과 하루 요약').

옵션 없는 `run`(작업 스케줄러가 부르는 수집 → 가공 → 적재)만 부른다. 손으로 돌리는 단계 실행·다듬기 실행은 보내지 않는다.
메일은 서버 밖(Gmail)으로 나가므로 단계 상태, 수, 게시판 key와 오류 종류(load._errors)만 쓴다. 주소·제목·오류 문장은 쓰지 않는다.
"""

from konnect.account.mail import MailError, send_team
from konnect.crawler.load import _errors


def report(logs, state, today):
    """logs(이번 실행의 단계별 실행 기록)를 보고, 정상이 아닌 단계가 있으면 실패 메일을, 모두 정상이면 그날 첫 요약 메일만 보낸다.
    요약을 보낸 날은 state/summary-<날짜>.txt로 남긴다. 메일을 보내지 못해도 실행은 이어 가고 화면에만 쓴다."""
    failed = any(log["status"] != "ok" for log in logs)
    marker = state / f"summary-{today.isoformat()}.txt"
    if not failed and marker.exists():
        return
    subject = f"[Konnect] 수집 {'실패' if failed else '요약'} {today.isoformat()}"
    try:
        send_team(subject, _body(logs))
    except MailError as e:  # 문장에는 실패 종류만 있다(주소·비밀번호 없음)
        print(f"알림 메일을 보내지 못했다: {e}")
        return
    if not failed:
        state.mkdir(parents=True, exist_ok=True)
        marker.write_text("", encoding="utf-8")


def _body(logs):
    lines = []
    for log in logs:
        lines.append(f"{log['step']}: {log['status']}")
        boards = log.get("boards") or []
        if log["step"] == "collect":
            lines.append(f"  새 글 {sum(b.get('new') or 0 for b in boards)}건, 요청 {log.get('requests', 0)}건")
        elif log["step"] == "process":
            lines.append(f"  읽은 글 {sum(b.get('read') or 0 for b in boards)}건")
        elif log.get("load"):
            lines.append(f"  적재 공지 {log['load'].get('notices', 0)}건")
        kinds = _errors(log)
        if kinds["stop"]:
            lines.append(f"  멈춘 이유: {kinds['stop']}")
        lines += [f"  {key}: {', '.join(found)}" for key, found in kinds["boards"].items()]
    lines.append("자세한 내용은 수집 PC의 logs/ 실행 기록을 본다.")
    return "\n".join(lines)
