"""새 파이프라인 실행 파일. 단계를 차례로 잇는다(번호는 README.md, 그림 docs/planning/파이프라인.png).

    평소(작업 스케줄러, 평일 12·17시): 지난 검토표 반영 → ① 크롤러 → ②④ 새 글 글자 뽑기·가리기 → ③ 중복 제거 → ⑤ AI 추출
    → ⑥ (걸리지 않은 새 글은 자동 승인) → ⑦ 승인된 공지를 PILOT_DATABASE_URL(Supabase)에 적재 → 검토표·메일
    --backfill: 학교 사이트에 요청하지 않고, 받아 둔 원본 가운데 최근 WINDOW_DAYS일 글(고정글도 같다)을 글자 뽑기부터 한다

backend 폴더에서 `uv run --env-file ../.env python -m konnect.pipeline.run [--backfill]`
수집이 멈추거나 단계가 실패하면 검토표가 없어도 메일로 알린다(옛 crawler/alert.py에서 가져옴).
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from konnect.pipeline import ai, crawler, dedup, extract, load, review
from konnect.pipeline.common import KST, load_boards, lock
from konnect.pipeline.fetch import Fetcher

MAX_SECONDS = 2 * 3600  # 수집의 실행 시간 상한


def recent_posts(data_dir, boards, today):
    """켜진 boards의 받아 둔 글 가운데 아직 뽑지 않았고, 목록·RSS 날짜가 최근 WINDOW_DAYS일 안이거나 그 날짜를
    모르는 글(상세에서 읽는다)의 [(게시판 key, 글 폴더)]. 고정글도 같다(10/25 사용자)."""
    data_dir, since = Path(data_dir), str(today - timedelta(days=crawler.WINDOW_DAYS))
    out = []
    for board in boards:
        if not board["enabled"]:
            continue
        for path in sorted((data_dir / "raw" / board["key"]).glob("*/meta.json")):
            folder = path.parent.name
            if (data_dir / extract.OUT / board["key"] / f"{folder}.json").exists():
                continue
            meta = json.loads(path.read_text(encoding="utf-8-sig"))
            day = (meta.get("rss_posted") or "")[:10] or meta.get("list_date")
            if not day or day >= since:
                out.append((board["key"], folder))
    return out


def unread_posts(data_dir, boards, today):
    """켜진 boards의 뽑아 둔 글 가운데 받은 포스터·첨부를 아직 글자로 읽지 않은 최근 WINDOW_DAYS일 안의 글(10/31: 글자 읽기
    30분 상한·OCR 환경 실패·다음 실행에 다시 받은 첨부). 다시 뽑으면 글이 바뀌어 AI가 다시 정제한다."""
    since, out = str(today - timedelta(days=crawler.WINDOW_DAYS)), []
    for board in boards:
        for path in sorted((data_dir / extract.OUT / board["key"]).glob("*.json")):
            rec = json.loads(path.read_text(encoding="utf-8-sig"))
            meta = data_dir / "raw" / board["key"] / rec["folder"] / "meta.json"
            if (rec.get("posted") or "") < since or not meta.exists():
                continue
            files = json.loads(meta.read_text(encoding="utf-8-sig")).get("files") or []
            if any(e.get("status") == "받음" and extract.READABLE.fullmatch(e.get("file", "")) and "text" not in e for e in files):
                out.append((board["key"], rec["folder"]))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m konnect.pipeline.run", description="새 파이프라인을 돌린다.")
    parser.add_argument("--backfill", action="store_true", help="학교 사이트에 요청하지 않고 받아 둔 최근 글을 채운다")
    parser.add_argument("--no-load", action="store_true", help="DB에 적재하지 않는다(대조 전 시험 실행, 10/31)")
    args = parser.parse_args(argv)
    data_dir, contact = os.environ.get("KONNECT_DATA_DIR"), os.environ.get("CRAWLER_CONTACT")
    if not data_dir or not (contact or args.backfill):
        print("KONNECT_DATA_DIR·CRAWLER_CONTACT가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.")
        return 1
    data_dir = Path(data_dir)
    held, reason = lock(data_dir / "state" / "run.lock")  # 두 실행이 겹치지 않게
    if not held:
        print(f"멈춤: {reason}")
        return 1
    started = datetime.now(KST)
    log = {"started_at": started.isoformat(timespec="seconds"), "backfill": args.backfill, "no_load": args.no_load}
    boards = [b for b in load_boards() if b["enabled"]]
    problems = []
    with held:
        try:
            log["review_applied"] = review.apply(data_dir)  # 지난 검토표의 승인·고친 값
            changed = []  # 학교가 고친, 이미 받은 글(10/31). 기존 공지에 바뀐 칸만 반영한다
            if args.backfill:
                new = recent_posts(data_dir, boards, started.date())
            else:
                fetcher = Fetcher(contact, data_dir / "state", limit=500, max_seconds=MAX_SECONDS)
                with fetcher.client:
                    log["crawl"] = crawler.crawl(boards, fetcher, data_dir)
                log["requests"] = fetcher.count
                new, changed = log["crawl"]["new"], log["crawl"]["changed"]
                problems += [f"수집 멈춤: {log['crawl']['reason']}"] if log["crawl"]["reason"] else []
                problems += [f"게시판 {b['key']}: {b['error']}" for b in log["crawl"]["boards"] if b["error"]]
                problems += [f"게시판 {b['key']}: 목록 {crawler.MAX_PAGES}쪽까지 모두 새 글이라 놓친 글이 있을 수 있음"
                             for b in log["crawl"]["boards"] if b["missed"]]
            reread = [p for p in unread_posts(data_dir, boards, started.date()) if p not in new + changed]
            log["reread"] = len(reread)
            log["extract"] = extract.extract(data_dir, new + changed + reread)
            log["dedup"] = dedup.dedup(data_dir, new + changed + reread)  # 이 글들이 낀 짝만 AI에게 묻는다
            log["ai"] = ai.run(data_dir)
            e, a = log["extract"], log["ai"]
            problems += [f"글자 뽑기 실패 {e['failed']}건"] if e["failed"] else []
            problems += [f"AI 멈춤: {a['stopped']}"] if a["stopped"] else []
            problems += [f"AI 실패 {a['failed']}건"] if a["failed"] else []
            log["review_auto"] = review.auto_approve(data_dir)  # 걸리지 않은 새 글은 바로 공개, 걸린 글만 검토표로(10/31 사용자)
            if os.environ.get("PILOT_DATABASE_URL") and not args.no_load:
                log["load"] = load.load(data_dir, os.environ["PILOT_DATABASE_URL"])
            sheet, rows = review.make(data_dir, started)
            log["review"] = {"sheet": str(sheet) if sheet else None, "rows": len(rows)}
        except Exception as err:  # 어느 단계가 죽어도 기록과 메일은 남긴다. 오류 문장에는 주소가 들 수 있어 종류만
            problems.append(f"실행이 멈춤: {type(err).__name__}")
            sheet, rows = None, []
            log.setdefault("review", {"sheet": None, "rows": 0})
    log["problems"] = problems
    print(f"새 글 {len(new) if 'extract' in log else '?'}건, " + (f"문제 {len(problems)}개: {'; '.join(problems)}" if problems else "문제 없음"))
    report = _report(log)  # 메일이 안 가도 보이게 실행 결과에 찍는다(10/31 사용자: 11/6까지는 직접 돌린다)
    if report:
        print("\n".join(report))
    if sheet or problems or report:
        summary = "\n".join([f"실행 {started:%m/%d %H:%M}", *(f"- {p}" for p in problems or ["문제 없음"]), *report]
                            + ([f"검토표: {sheet}"] if sheet else []))
        try:
            log["review"]["mail"] = review.mail(summary, sheet, rows) or "보냄"
        except OSError as err:  # smtplib 오류 포함. 메일을 못 보내도 기록은 남는다
            log["review"]["mail"] = f"보내지 못함: {type(err).__name__}"
        print(f"메일: {log['review']['mail']}")
    logs = data_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / f"pipeline-{started:%Y%m%d-%H%M%S}.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return 1 if problems else 0


def _report(log):
    """보류한 글(사람이 검토표에서 O·X), 바뀐 칸만 고친 공지, 손으로 고친 값이 꺼진 공지 목록."""
    held, patched = (log.get("review_auto") or {}).get("held", []), (log.get("ai") or {}).get("patched", [])
    out = [f"보류 {len(held)}건(검토표에서 O·X):", *(f"  {rid}: {', '.join(why)}" for rid, why in held)] if held else []
    if patched:
        out += [f"바뀐 칸만 고친 공지 {len(patched)}건:", *(f"  {rid}: {', '.join(keys)}" for rid, keys in patched)]
    if stale := (log.get("load") or {}).get("stale_fixes"):  # 원문이 바뀌어 손으로 고친 값을 쓰지 않은 공지. 다시 대조한다
        out += [f"고친 값이 꺼진 공지 {len(stale)}건(원문이 바뀜, 원문과 다시 대조):", *(f"  {rid}" for rid in stale)]
    return out


if __name__ == "__main__":
    sys.exit(main())
