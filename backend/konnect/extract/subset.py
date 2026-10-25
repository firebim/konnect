"""게시일로 원본 폴더의 일부를 떼어 다듬기·시험 폴더를 만든다(결정 기록 2026-10-24-extraction-test-by-post-date.md).

backend 폴더에서 `uv run --env-file ../.env python -m konnect.extract.subset --out <빈 폴더> --since 2026-10-03 --until 2026-10-16`
게시일은 가공(process)이 상세에서 읽은 값이다. 만든 폴더를 KONNECT_DATA_DIR로 두고 `run --step process`와
`judge --out`을 돌리면 원래 원본 폴더는 건드리지 않고 그 글만 가공·채점한다. 학교 사이트에는 요청하지 않는다.
"""

import argparse
import os
import shutil
import sys
from datetime import date
from pathlib import Path

from konnect.crawler.boards import load_boards
from konnect.crawler.collect import check_data_dir
from konnect.crawler.fetch import StopCrawl
from konnect.crawler.process import process
from konnect.crawler.run import START_FILE

STATE = ("names.txt", START_FILE, "ai-names")  # 가리기(이름 목록·AI 이름)와 가공(시작일)에 쓰는 것만 옮긴다. 잠금은 옮기지 않는다.


def make(data, out, since, until):
    """data의 글 가운데 게시일이 since~until(None이면 끝 없음)인 글을 out에 같은 모양으로 복사하고 수를 돌려준다.
    목록(lists/)은 고정 여부·분류 라벨을 읽는 데 쓰여 통째로 옮긴다. 미러 글·뺀 글·날짜를 모르는 글은 옮기지 않는다."""
    data, out = Path(data).resolve(), Path(out).resolve()
    check_data_dir(out)  # 원본이 들어가므로 저장소 안·OneDrive면 멈춘다
    if out.is_relative_to(data) or data.is_relative_to(out):
        raise ValueError(f"--out은 원본 폴더({data}) 밖이어야 한다: {out}")
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"--out 폴더가 비어 있지 않다: {out}")
    start = date.fromisoformat((data / "state" / START_FILE).read_text(encoding="utf-8-sig").strip())
    _, posts = process([b for b in load_boards() if b["enabled"]], data, start)
    got = {"copied": 0, "date_unknown": 0}
    for post in posts:
        if "mirror_of" in post or "excluded" in post:
            continue
        if post["posted"] is None:
            got["date_unknown"] += 1
            continue
        if post["posted"] < since or (until and post["posted"] > until):
            continue
        shutil.copytree(data / "raw" / post["key"] / post["folder"], out / "raw" / post["key"] / post["folder"])
        got["copied"] += 1
    if (data / "lists").is_dir():
        shutil.copytree(data / "lists", out / "lists")
    for name in STATE:
        src = data / "state" / name
        if src.is_dir():
            shutil.copytree(src, out / "state" / name)
        elif src.exists():
            (out / "state").mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out / "state" / name)
    # 작년 시험 데이터(test-raw/)는 지워졌다(같은 결정 기록). 빈 폴더를 두어 judge --out이 다듬기 묶음을 만들게 한다.
    (out / "test-raw").mkdir(parents=True, exist_ok=True)
    return got


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m konnect.extract.subset", description="게시일로 다듬기·시험 폴더를 만든다.")
    parser.add_argument("--out", required=True, help="만들 빈 폴더. 원본 폴더·저장소 밖이고 OneDrive가 아니어야 한다")
    parser.add_argument("--since", required=True, type=date.fromisoformat, help="이 게시일부터(YYYY-MM-DD)")
    parser.add_argument("--until", type=date.fromisoformat, help="이 게시일까지(YYYY-MM-DD). 없으면 끝까지")
    args = parser.parse_args(argv)
    if not os.environ.get("KONNECT_DATA_DIR"):
        print("KONNECT_DATA_DIR가 없다. backend 폴더에서 `uv run --env-file ../.env ...`로 실행한다.", file=sys.stderr)
        return 1
    try:
        got = make(os.environ["KONNECT_DATA_DIR"], args.out, args.since, args.until)
    except (StopCrawl, ValueError, OSError) as e:  # 폴더 검사와 시작일 파일 문제
        print(f"멈춤: {e}", file=sys.stderr)
        return 1
    print(f"글 {got['copied']}건을 옮겼다(날짜 모름 {got['date_unknown']}건은 뺐다): {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
