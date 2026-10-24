"""새 파이프라인 실행 파일. 단계를 차례로 잇는다(그림 docs/planning/파이프라인.png).

    평소(작업 스케줄러, 평일 12·17시): ① 크롤러 → ② 새 글 글자 뽑기 → ③ 중복 제거 → ④ AI 추출 → ⑤ 검토표·메일(지난 검토표는 실행 처음에 반영)
    --backfill: 학교 사이트에 요청하지 않고, 받아 둔 원본 가운데 최근 WINDOW_DAYS일 글과 고정글을 글자 뽑기 → 중복 제거

backend 폴더에서 `uv run --env-file ../.env python -m konnect.pipeline.run [--backfill]`
실행 처음에 지난 검토표를 반영하고 승인된 공지를 DB에 넣는다(DATABASE_URL이 있을 때).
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
    """켜진 boards의 받아 둔 글 가운데 아직 뽑지 않았고, 고정글이거나 목록·RSS 날짜가 최근 WINDOW_DAYS일 안이거나 그 날짜를
    모르는 글(상세에서 읽는다)의 [(게시판 key, 글 폴더)]."""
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
            if meta.get("pinned") or not day or day >= since:
                out.append((board["key"], folder))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m konnect.pipeline.run", description="새 파이프라인을 돌린다.")
    parser.add_argument("--backfill", action="store_true", help="학교 사이트에 요청하지 않고 받아 둔 최근 글을 채운다")
    args = parser.parse_args(argv)
    data_dir, contact = os.environ.get("KONNECT_DATA_DIR"), os.environ.get("CRAWLER_CONTACT")
    if not data_dir or not (contact or args.backfill):
        print("KONNECT_DATA_DIR·CRAWLER_CONTACT가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.")
        return 1
    data_dir = Path(data_dir)
    held, reason = lock(data_dir / "state" / "run.lock")  # 기존 실행과 같은 잠금
    if not held:
        print(f"멈춤: {reason}")
        return 1
    started = datetime.now(KST)
    log = {"started_at": started.isoformat(timespec="seconds"), "backfill": args.backfill}
    boards = [b for b in load_boards() if b["enabled"]]
    with held:
        log["review_applied"] = review.apply(data_dir)  # 지난 검토표의 승인·고친 값
        if os.environ.get("DATABASE_URL"):  # 승인된 공지만 넣는다
            log["load"] = load.load(data_dir, os.environ["DATABASE_URL"])
        if args.backfill:
            new = recent_posts(data_dir, boards, started.date())
        else:
            fetcher = Fetcher(contact, data_dir / "state", limit=500, max_seconds=MAX_SECONDS)
            with fetcher.client:
                log["crawl"] = crawler.crawl(boards, fetcher, data_dir)
            log["requests"] = fetcher.count
            new = log["crawl"]["new"]
        log["extract"] = extract.extract(data_dir, new)
        log["dedup"] = dedup.dedup(data_dir, new)
        log["ai"] = ai.run(data_dir)
        sheet, rows = review.make(data_dir, started)
        log["review"] = {"sheet": str(sheet) if sheet else None, "rows": len(rows)}
    logs = data_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / f"pipeline-{started:%Y%m%d-%H%M%S}.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    e, d, a = log["extract"], log["dedup"], log["ai"]
    print(f"새 글 {len(new)}건, 뽑음 {e['read']}건(글자 {e['texts']}개, 실패 {e['failed']}), 묶음 {d['grouped']}짝, "
          f"의심 {d['suspects']}짝, AI {a['called']}건(실패 {a['failed']}, 멈춤 {a['stopped'] or '없음'})")
    if sheet:
        summary = (f"새 글 {len(new)}건, 확인할 글 {len(rows)}건. 지난 검토 반영: 승인 {log['review_applied']['approved']}건, "
                   f"빼기 {log['review_applied']['rejected']}건.")
        try:
            log["review"]["mail"] = review.mail(sheet, rows, summary) or "보냄"
        except OSError as err:  # smtplib 오류 포함. 메일을 못 보내도 검토표는 남는다
            log["review"]["mail"] = f"보내지 못함: {type(err).__name__}"
        print(f"검토표 {sheet} ({len(rows)}건), 메일: {log['review']['mail']}")
    return 1 if e["failed"] or (log.get("crawl") or {}).get("reason") else 0


if __name__ == "__main__":
    sys.exit(main())
