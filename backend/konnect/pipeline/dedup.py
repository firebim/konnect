"""새 파이프라인 ② 중복 제거. 글자 뽑기가 쓴 pipeline/ 파일끼리 같은 공지를 찾아 대표 하나를 정한다.

    후보: 말머리([장학] 등)와 빈칸을 뺀 제목이 같은 글
    같은 공지(자동): 본문+포스터·첨부 글자가 SAME_RATIO 이상 닮고 글 속 날짜(월·일)가 모두 같음 → 대표 아래로 묶음
    애매: 나머지 후보 → 묶지 않고 서로 dup_suspects에 적어 사람 확인(HITL)에 띄운다

글은 지우지 않는다. 파일마다 rep(대표 "게시판/글 폴더")와 dup_suspects를 적고, 적재가 rep으로 notices.rep_id를 정한다.
대표는 묶음에서 글자가 가장 많은 글이다(같으면 먼저 올라온 글). 실행마다 전체를 다시 계산해 같은 결과가 나온다.
같은 제목의 다른 기수·차수(날짜가 다름)를 묶으면 한 공지가 화면에서 사라지므로, 확실한 것만 자동으로 묶는다(10/25 사용자 정함).
"""

import difflib
import json
import re
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from konnect.pipeline.common import swap_in
from konnect.pipeline.extract import OUT

SAME_RATIO = 0.9  # 10/25 잰 값: 제목이 같은 짝 가운데 이 이상 닮고 날짜가 같은 짝이 90개였다
COMPARE_CHARS = 3000  # 닮은 정도는 빈칸을 뺀 앞 이만큼으로 잰다
MIN_CHARS = 30  # 글자가 이보다 적으면 견줄 수 없어 애매로 둔다
HEAD = re.compile(r"\[[^\]]*\]")  # 말머리
DATE = re.compile(r"(\d{1,2})\s*[./월]\s*(\d{1,2})")


def dedup(data_dir, new_posts):
    """pipeline/ 전체에서 묶음과 의심을 다시 계산해 파일에 적는다. {grouped, suspects}는 new_posts가 낀 짝의 수다."""
    out = Path(data_dir) / OUT
    recs = {}
    for path in sorted(out.glob("*/*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        recs[f"{rec['key']}/{rec['folder']}"] = (path, rec)
    new = {f"{k}/{f}" for k, f in new_posts}
    by_title = defaultdict(list)
    for rid, (_, rec) in recs.items():
        if title := re.sub(r"\s", "", HEAD.sub("", rec.get("title") or "")):
            by_title[title].append(rid)
    parent = {rid: rid for rid in recs}  # 묶음(union-find)
    suspects = defaultdict(set)
    got = {"grouped": 0, "suspects": 0}
    for ids in by_title.values():
        for a, b in combinations(ids, 2):
            same = _same(recs[a][1], recs[b][1])
            if same:
                parent[_root(parent, a)] = _root(parent, b)
            else:
                suspects[a].add(b)
                suspects[b].add(a)
            if a in new or b in new:
                got["grouped" if same else "suspects"] += 1
    groups = defaultdict(list)
    for rid in recs:
        groups[_root(parent, rid)].append(rid)
    for members in groups.values():
        rep = max(members, key=lambda r: (len(_text(recs[r][1])), _earlier(recs[r][1]), r))
        for rid in members:
            path, rec = recs[rid]
            mark = {"rep": rep, "dup_suspects": sorted(suspects[rid] - set(members))}
            if any(rec.get(k) != v for k, v in mark.items()):
                swap_in(path, json.dumps(rec | mark, ensure_ascii=False, indent=2))
    return got


def _same(a, b):
    ta, tb = _text(a), _text(b)
    if min(len(ta), len(tb)) < MIN_CHARS or _dates(ta) != _dates(tb):
        return False
    return difflib.SequenceMatcher(None, ta[:COMPARE_CHARS], tb[:COMPARE_CHARS]).ratio() >= SAME_RATIO


def _text(rec):
    """본문과 포스터·첨부 글자를 빈칸 없이 잇는다."""
    return re.sub(r"\s", "", " ".join([rec.get("body") or "", *(t["text"] for t in rec.get("texts") or [])]))


def _dates(text):
    return {(int(m), int(d)) for m, d in DATE.findall(text) if 1 <= int(m) <= 12 and 1 <= int(d) <= 31}


def _earlier(rec):
    """먼저 올라온 글이 큰 값(max로 고를 때 앞선다). 게시일을 모르면 가장 뒤다."""
    return tuple(-int(x) for x in rec["posted"].split("-")) if rec.get("posted") else (-99999,)


def _root(parent, x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x
