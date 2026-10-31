"""③ 중복 제거. 글자 뽑기가 쓴 pipeline/ 파일끼리 같은 공지를 찾아 대표 하나를 정한다.

    후보: 말머리를 뺀 제목이 같거나, 회사·기관 이름을 남긴 화면 제목이 CANDIDATE_RATIO 넘게 닮거나, 드문 낱말(RARE_DOCS건 이하의
        제목에만 나오는 낱말: 메리츠증권·SSAFY·17기)을 RARE_SHARED개 이상 같이 쓰고, 게시일이 CANDIDATE_DAYS일 안인 짝(10/31)
    바로 묶음: 제목이 같고 본문+포스터·첨부 글자가 SAME_RATIO 이상 닮고 글 속 날짜(월·일)가 모두 같은 짝(AI 안 씀)
    바로 묶음: 제목이 글자까지 같고 한쪽 본문이 제목·링크뿐인 짝(AI 안 씀, 10/26 사용자)
    사람이 정한 짝: state/dedup-manual.json에 적은 짝은 늘 묶는다(10/26 사용자)
    llm-x 판단: 나머지 후보는 두 글의 게시판·게시일·제목·본문 앞부분(가린 글)을 보내 같은 공지인지 묻는다(prompts/dedup-p2.md,
        기간 연장·정정 공지도 같은 공지). 같다고 하면 묶고, 다르다고 하거나 묻지 못하면 묶지 않고 서로 dup_suspects에 적는다(사람 확인용)
    이미 있는 글끼리(10/31 사용자: 화면의 공지는 다시 묶거나 풀지 않는다): 이번 실행의 새 글·바뀐 글이 끼지 않은 짝은 다시 묻지
        않고 저장한 답을 쓴다(답이 없으면 묶지 않는다). 대표였던 글은 계속 대표다. 새 글은 그 아래에 붙고, 새 줄만 대표에 반영된다(ai.py)

10/25 사용자: 제목 규칙만으로는 같은 채용을 여러 게시판이 올린 것(괄호 모양만 다름)을 놓치고, 회차·절차가 다른 글을 잘못 묶을
수 있어 경계는 llm-x가 판단한다. 확실하지 않으면 묶지 않는다(같은 제목의 다른 기수·차수가 화면에서 사라지지 않게).
물은 답은 state/dedup-ai.json에 두고 같은 두 글은 다시 묻지 않는다. 글은 지우지 않는다. 파일마다 rep(대표 "게시판/글 폴더")와
dup_suspects를 적고, 적재가 rep으로 notices.rep_id를 정한다. 대표는 묶음에서 글자가 가장 많은 글이다(같으면 먼저 올라온 글).
"""

import difflib
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path

from konnect.pipeline.common import load_boards, screen_title, swap_in
from konnect.pipeline.extract import OUT
from konnect.pipeline.llm import LLM, LLMError, StopLLM, Unmasked

SAME_RATIO = 0.9  # 10/25 잰 값: 제목이 같은 짝 가운데 이 이상 닮고 날짜가 같은 짝이 90개였다
COMPARE_CHARS = 3000  # 닮은 정도는 빈칸을 뺀 앞 이만큼으로 잰다
MIN_CHARS = 30  # 글자가 이보다 적으면 견줄 수 없어 애매로 둔다
HEAD = re.compile(r"\[[^\]]*\]")  # 말머리
DATE = re.compile(r"(\d{1,2})\s*[./월]\s*(\d{1,2})")
PROMPT = "dedup-p2"  # 같은 공지인지 묻는 지시문. p2(10/31): 기간 연장·정정 공지도 같은 공지
CANDIDATE_RATIO = 0.8  # 화면 제목이 이만큼 닮으면 후보
RARE_DOCS, RARE_SHARED = 3, 2  # 10/31 잰 값: 사람이 묶은 짝 4개 중 3개를 잡고 후보는 10짝 늘었다(닮음 기준을 0.6으로 낮추면 123짝)
CANDIDATE_DAYS = 60  # 게시일이 이 안이어야 후보. 10/31 30→60: 기간 연장 공지는 원래 공고보다 한 달쯤 뒤에 올라온다(지금 데이터로 늘어나는 후보 0)
EXCERPT = 600  # AI에 보내는 본문 앞부분 글자 수
ASKED = "dedup-ai.json"  # state/에 둔 AI 답
MANUAL = "dedup-manual.json"  # state/에 둔 사람이 정한 같은 공지 짝 [["게시판/글", "게시판/글"], ...](10/26 사용자)
SECONDS = 1200  # 한 실행에서 중복 판단에 쓰는 시간 상한


def dedup(data_dir, new_posts, ask=True):
    """pipeline/ 전체에서 묶음과 의심을 다시 계산해 파일에 적는다. grouped·suspects는 new_posts가 낀 짝의 수, ai_*는 이번에 AI에게
    물은 짝이다. ask가 거짓이거나 llm-x 설정이 없으면 묻지 않는다."""
    data_dir = Path(data_dir)
    out = data_dir / OUT
    recs = {}
    for path in sorted(out.glob("*/*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        recs[f"{rec['key']}/{rec['folder']}"] = (path, rec)
    new = {f"{k}/{f}" for k, f in new_posts}
    parent = {rid: rid for rid in recs}  # 묶음(union-find)
    suspects = defaultdict(set)
    got = {"grouped": 0, "suspects": 0, "ai_asked": 0, "ai_same": 0, "ai_failed": 0, "stopped": None}
    asked_file = data_dir / "state" / ASKED
    asked = json.loads(asked_file.read_text(encoding="utf-8")) if asked_file.exists() else {}
    judge = _Judge(ask and os.environ.get("LLM_API_KEY", "").strip() and os.environ.get("LLM_BASE_URL", "").strip())
    with judge:
        for a, b in _candidates(recs):
            ra, rb = recs[a][1], recs[b][1]
            same = _same(ra, rb)
            if not same:
                key, fp, fresh = f"{a}|{b}", _fingerprint(ra, rb), a in new or b in new
                if (old := asked.get(key)) and (old["fp"] == fp or not fresh):
                    same = old["same"]
                elif fresh and (answer := judge.same(ra, rb, got)) is not None:
                    asked[key] = {"same": answer, "fp": fp}
                    same = answer
            if same:
                parent[_root(parent, a)] = _root(parent, b)
            else:
                suspects[a].add(b)
                suspects[b].add(a)
            if a in new or b in new:
                got["grouped" if same else "suspects"] += 1
    manual = data_dir / "state" / MANUAL
    for a, b in json.loads(manual.read_text(encoding="utf-8")) if manual.exists() else []:
        if a in recs and b in recs:  # 제목이 달라 후보가 되지 않는 같은 행사(M.AX CON 351·544)
            parent[_root(parent, a)] = _root(parent, b)
    if judge.used:
        swap_in(asked_file, json.dumps(asked, ensure_ascii=False, indent=1))
    groups = defaultdict(list)
    for rid in recs:
        groups[_root(parent, rid)].append(rid)
    for members in groups.values():
        was = [r for r in members if recs[r][1].get("rep") == r]  # 앞 실행에서 대표였던 글. 새 글은 rep이 없다
        rep = max(was or members, key=lambda r: (len(_text(recs[r][1])), _earlier(recs[r][1]), r))
        for rid in members:
            path, rec = recs[rid]
            mark = {"rep": rep, "dup_suspects": sorted(suspects[rid] - set(members))}
            # 묶음의 다른 글이 되면 묶이기 전 정제 결과를 지운다. 대표 글이 합집합으로 정제하고 적재도 쓰지 않는다(10/26)
            stale = [k for k in ("facts", "extract", "apply_start", "apply_end") if k in rec] if rep != rid else []
            if stale or any(rec.get(k) != v for k, v in mark.items()):
                swap_in(path, json.dumps({k: v for k, v in rec.items() if k not in stale} | mark, ensure_ascii=False, indent=2))
    return got


def _candidates(recs):
    """비교할 짝 [(a, b)]. a < b."""
    heads = {rid: re.sub(r"\s", "", HEAD.sub("", rec.get("title") or "")) for rid, (_, rec) in recs.items()}
    keys = {rid: _key(rec.get("title")) for rid, (_, rec) in recs.items()}
    words = {rid: _words(rec.get("title")) for rid, (_, rec) in recs.items()}
    docs = Counter(w for ws in words.values() for w in ws)
    rare = {rid: {w for w in ws if docs[w] <= RARE_DOCS} for rid, ws in words.items()}
    out = []
    for a, b in combinations(sorted(recs), 2):
        ra, rb = recs[a][1], recs[b][1]
        if heads[a] and heads[a] == heads[b]:
            out.append((a, b))
        elif not _close(ra, rb):
            continue
        elif len(rare[a] & rare[b]) >= RARE_SHARED:
            out.append((a, b))
        elif min(len(keys[a]), len(keys[b])) >= 6:
            m = difflib.SequenceMatcher(None, keys[a], keys[b])
            if m.quick_ratio() >= CANDIDATE_RATIO and m.ratio() >= CANDIDATE_RATIO:
                out.append((a, b))
    return out


def _words(title):
    """화면 제목의 두 글자 이상 낱말(숫자만인 것은 뺀다)."""
    return {w for w in re.findall(r"[가-힣A-Za-z0-9]+", screen_title(title) or "") if len(w) >= 2 and not w.isdigit()}


def _key(title):
    """후보를 고를 때 보는 제목: 화면 제목(회사·기관 이름은 남기고 날짜 괄호·말머리를 뺌)에서 글자와 숫자만."""
    return re.sub(r"[^가-힣A-Za-z0-9]", "", screen_title(title) or "")


def _close(a, b):
    if not (a.get("posted") and b.get("posted")):
        return True
    return abs((date.fromisoformat(a["posted"]) - date.fromisoformat(b["posted"])).days) <= CANDIDATE_DAYS


def _excerpt(rec, board):
    body = " ".join([rec.get("body") or "", *(t["text"] or "" for t in rec.get("texts") or [])])
    body = re.sub(r"\s+", " ", body)[:EXCERPT]
    return "\n".join([f"게시판: {board}", f"게시일: {rec.get('posted') or '모름'}", f"제목: {rec.get('title') or ''}",
                      "본문 앞부분:", body])


def _fingerprint(a, b):
    return hashlib.sha256("\n".join([PROMPT, _excerpt(a, ""), _excerpt(b, "")]).encode()).hexdigest()


class _Judge:
    """llm-x에게 두 글이 같은 공지인지 묻는다. 묻지 못하면 None(묶지 않는다)."""

    def __init__(self, enabled):
        self.enabled, self.used, self.llm = bool(enabled), False, None
        self.boards = {b["key"]: b["name"] for b in load_boards()}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.llm:
            self.llm.client.close()

    def same(self, a, b, got):
        if not self.enabled or got["stopped"]:
            return None
        if self.llm is None:
            self.llm = LLM(SECONDS)
            self.system = (Path(__file__).with_name("prompts") / f"{PROMPT}.md").read_text(encoding="utf-8")
        text = "\n".join(["공지 A", _excerpt(a, self.boards[a["key"]]), "", "공지 B", _excerpt(b, self.boards[b["key"]])])
        try:
            reply, _ = self.llm.chat([{"role": "system", "content": self.system}, {"role": "user", "content": text}])
            answer = json.JSONDecoder().raw_decode(reply[reply.index("{"):])[0]["same"]
        except StopLLM as e:
            got["stopped"] = str(e)
            return None
        except (LLMError, Unmasked, ValueError, KeyError, TypeError):
            got["ai_failed"] += 1
            return None
        if not isinstance(answer, bool):
            got["ai_failed"] += 1
            return None
        self.used = True
        got["ai_asked"] += 1
        got["ai_same"] += answer
        return answer


def adds(rep, members):
    """AI에 대표 글 뒤에 덧붙여 보낼 묶음의 다른 글. 줄 단위 합집합이다(10/26 사용자): 대표 글(제목 포함)과 앞서 붙인 줄에 이미
    있는 줄은 빼고 없는 줄만 원래 순서로 body에 남긴다. 빈칸·기호('>'·'▶' 등)는 보지 않고, 대표 글이 여러 줄로 나눠 쓴 내용도
    이어 붙여 견준다. 붙일 줄이 없는 글은 뺀다."""
    seen = _line_key(" ".join([rep.get("title") or "", *_lines(rep)]))
    out = []
    for m in members:
        new = []
        for x in _lines(m):
            if (k := _line_key(x)) and k not in seen:
                seen += "|" + k
                new.append(x)
        if new:
            out.append({**m, "body": "\n".join(new), "texts": []})
    return out


def _lines(rec):
    return [x for t in [rec.get("body") or "", *(t["text"] or "" for t in rec.get("texts") or [])] for x in t.split("\n")]


def _line_key(line):
    return re.sub(r"[^가-힣A-Za-z0-9]", "", line)


def members(recs):
    """{대표 id: [묶음의 다른 글 기록]}. recs는 {id: 기록}."""
    out = defaultdict(list)
    for rid, rec in recs.items():
        if rec.get("rep", rid) != rid:
            out[rec["rep"]].append(rec)
    return out


def _same(a, b):
    # 제목이 같고 한쪽 본문이 제목·링크뿐이면 견줄 내용이 없어도 같은 공지다(10/26 사용자: HOSKO 748·1080이 두 장으로 보임)
    if re.sub(r"\s", "", a.get("title") or "") == re.sub(r"\s", "", b.get("title") or "") and (_link_only(a) or _link_only(b)):
        return True
    ta, tb = _text(a), _text(b)
    if min(len(ta), len(tb)) < MIN_CHARS or _dates(ta) != _dates(tb):
        return False
    return difflib.SequenceMatcher(None, ta[:COMPARE_CHARS], tb[:COMPARE_CHARS]).ratio() >= SAME_RATIO


def _text(rec):
    """본문과 포스터·첨부 글자를 빈칸 없이 잇는다."""
    return re.sub(r"\s", "", " ".join([rec.get("body") or "", *(t["text"] for t in rec.get("texts") or [])]))


def _link_only(rec):
    """본문·포스터 글자가 제목과 링크뿐인가."""
    text = re.sub(r"https?://\S+", "", " ".join([rec.get("body") or "", *(t["text"] or "" for t in rec.get("texts") or [])]))
    return len(re.sub(r"\s", "", text.replace(rec.get("title") or "", ""))) < MIN_CHARS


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
