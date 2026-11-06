import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { flushSync } from 'react-dom'
import { useNavigate } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { BoardCat, BoardList, BoardPost, BoardReaction, Me } from '../../api/types.ts'
import { toast } from '../../components/Toast.tsx'
import { TopFab } from '../../components/TopFab.tsx'
import { daysAgo, daysLeft } from '../../lib/date.ts'
import '../../styles/board.css'
import '../../styles/card.css' // .search·.fscope·.fcats·.top-fab
import '../../styles/rank.css' // .rk-tabs
import { toastMeError } from '../account/me.ts'
import { CHECK, STAR, STAR_LINE, X } from '../programs/NoticeCard.tsx'
import { KakaoShare } from '../shell/KakaoShare.tsx'
import { BoardWrite, useBoardWrite } from './BoardWrite.tsx'
import { GradCredits } from './GradCredits.tsx'

export type BoardTab = 'konnect' | 'news'

// Board 목록(v2-1106 4절). 졸업생만 부른다. 전체/★관심 탭과 종류 알약은 화면이 거른다.
export const loadBoard = (tab: BoardTab) => api<BoardList>('GET', '/board', { query: { tab } })

// 반응을 누르거나(PUT) 취소한다(DELETE). 목록과 글 상세가 함께 쓴다.
export const saveReaction = (p: BoardPost, meId: number) =>
  api<BoardReaction>(p.reacted ? 'DELETE' : 'PUT', `/board/${p.id}/reaction`, { query: { me_id: meId } })

export const CAT_NAME: Record<BoardCat, string> = { event: '행사', job: '채용', mixer: '선후배 모임', occasion: '경조사', meetup: '졸업생 모임' }

// 게시판 전환 탭(시안 v2 board). Konnect Board = 행사·채용·선후배 모임, Notice = 경조사·졸업생 모임(12-2절).
export const TABS: Record<BoardTab, { name: string; cats: BoardCat[] }> = {
  konnect: { name: 'Konnect Board', cats: ['event', 'job', 'mixer'] },
  news: { name: 'Notice', cats: ['occasion', 'meetup'] },
}

// 윗줄 범위 탭(시안 v2 boardBarHtml). ★관심은 내가 찜하기·참여하기·축하해요·위로해요를 누른 글이다.
type Scope = 'all' | 'fav'
const SCOPES: [Scope, string][] = [['all', '전체'], ['fav', '관심']]

// 검색칸의 돋보기(시안 v2 I.search, 홈 검색칸과 같다)
export const SEARCH = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <circle cx="11" cy="11" r="7" />
    <path d="M20 20l-3.5-3.5" />
  </svg>
)

export const TARGET_NAME = { student: '재학생', alumni: '졸업생', anyone: '누구나' }

// 글마다 누르는 반응 하나(시안 v2 BOARD_REACT). 세부에 이름이 있으면 세부, 없으면 종류의 것이다.
// [버튼 글자, 아이콘, 'N명이 ○○'의 끝말, 누른 뒤 글 상세 버튼의 'N○○', 취소 안내]
type ReactAct = [string, 'join' | 'star' | 'heart' | 'ribbon', string, string, string]
const JOIN: ReactAct = ['참여하기', 'join', '참여해요', '명 참여 중', '참여를 취소했어요']
const REACT: Record<string, ReactAct> = {
  행사: JOIN,
  채용: ['찜하기', 'star', '찜했어요', '명 찜함', '찜을 취소했어요'],
  결혼: ['축하해요', 'heart', '축하해요', '명이 축하해요', '축하를 취소했어요'],
  부고: ['위로해요', 'ribbon', '위로해요', '명이 위로해요', '위로를 취소했어요'],
  '선후배 모임': JOIN,
  '졸업생 모임': JOIN,
}
export const reactAct = (p: BoardPost) => (Object.hasOwn(REACT, p.sub) ? REACT[p.sub] : REACT[CAT_NAME[p.cat]])

// 반응 아이콘(시안 v2 REACT_IC·reactIc): 참여(사람+), 찜(별), 축하(하트), 위로(근조 리본). 누르면 찜은 채운 별, 나머지는 ✓다.
const svg = { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, 'aria-hidden': true } as const
const REACT_IC = {
  join: (
    <svg {...svg} strokeLinecap="round">
      <circle cx="10" cy="8" r="4" />
      <path d="M3 20c0-3.6 3.1-6 7-6s7 2.4 7 6M19 8v6M16 11h6" />
    </svg>
  ),
  heart: (
    <svg {...svg} strokeLinejoin="round">
      <path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0112 7a4.3 4.3 0 017.5 2.8C19.5 15.4 12 20 12 20z" />
    </svg>
  ),
  ribbon: (
    <svg {...svg} strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 13s-3.5-3.2-3.5-6a3.5 3.5 0 017 0c0 2.8-3.5 6-3.5 6z" />
      <path d="M10.6 11.6L6.5 21M13.4 11.6L17.5 21" />
    </svg>
  ),
  star: STAR_LINE,
}
export const reactIcon = (p: BoardPost) => {
  const k = reactAct(p)[1]
  return p.reacted ? (k === 'star' ? STAR : CHECK) : REACT_IC[k]
}

// 대상이 아닌 사람인지(시안 v2 boardWatcher, v2-1106 10-2·12-2). 대상은 채용과 졸업생이 올린 행사에 있다.
// 대상 재학생 채용을 보는 졸업생은 반응 버튼 대신 '후배 N명이 찜했어요'만 본다.
export const watching = (p: BoardPost, me: Me) => p.target !== null && p.target !== 'anyone' && (p.target === 'alumni') !== (me.role === 'alumni')

// 선후배 모임 sub의 '학회 상관없이'(12-1절). 그 밖의 sub는 참여 조건 학회다.
export const ANYONE = '누구나'

// 내 학회가 아니라 참여를 못 하는지(시안 v2 boardLocked, 12-2절). 이미 누른 사람은 취소할 수 있어 막지 않는다(시안과-다른-것 112번).
export const socLocked = (p: BoardPost, me: Me) => p.cat === 'mixer' && p.sub !== ANYONE && me.society !== p.sub && !p.reacted

// 반응을 저장하지 못했을 때의 토스트. 403 not_target(대상이 아님, 10-2)은 공통 토스트, society_only는 v2 안내, 그 밖은 저장 실패다(409는 계정 토스트).
export const toastReactError = (e: unknown, p: BoardPost) => {
  const code = e instanceof ApiError ? e.code : null
  toastMeError(e, code === 'not_target' ? undefined : code === 'society_only' ? `${p.sub} 회원만 참여할 수 있어요` : SAVE_FAILED)
}

// 종류 표시의 색(시안 v2 boardCls). 경조사는 부고만 회색이다.
export const tone = (p: BoardPost) => ({ event: 'ev', job: 'job', occasion: p.sub === '부고' ? 'sad' : 'joy', meetup: 'meet', mixer: 'meet' })[p.cat]

// 올린 사람(3-4절): 사용자 글은 '{이름} · {입학년도 뒤 두 자리}학번 졸업', 행사는 주최다.
export const postWho = (p: BoardPost) => (p.author ? `${p.author.name} · ${String(p.author.adm_year).slice(2)}학번 졸업` : (p.host ?? ''))

// 올린 날(3-4절): 한국 날짜로 오늘이면 '오늘', 그 전은 '○일 전'이다.
export const postAgo = (p: BoardPost) => {
  const n = daysAgo(p.created_at)
  return n > 0 ? `${n}일 전` : '오늘'
}

// 글 카드(시안 v2 boardCard). 위쪽(종류·세부·D-day, 제목, 일시, 태그, 내용)을 누르면 글 상세로 가고, 아래 반응 버튼은 따로 누른다.
function BoardCard({ post: p, watcher, locked, onReact }: { post: BoardPost; watcher: boolean; locked: boolean; onReact: () => void }) {
  const navigate = useNavigate()
  return (
    <article className={`bd-card${p.sub === '부고' ? ' mourn' : ''}`}>
      <button type="button" className="bd-open" aria-label={`${p.title} 자세히 보기`} onClick={() => navigate(`/board/${p.id}`)}>
        <span className="bd-top">
          <span className={`bd-cat bd-${tone(p)}`}>{`${CAT_NAME[p.cat]} · ${p.sub}`}</span>
          {p.due !== null && <span className="bd-due">{`D-${daysLeft(p.due)}`}</span>}
        </span>
        <span className="bd-title">{p.title}</span>
        {p.schedule && <span className="bd-when">{p.schedule}</span>}
        {/* 태그는 채용만이다. 행사의 대상은 태그로 보이지 않는다(v2) */}
        {p.cat === 'job' && p.target && (
          <span className="bd-tags">
            <span>{p.sub}</span>
            <span>{`대상 ${TARGET_NAME[p.target]}`}</span>
          </span>
        )}
        <span className="bd-body">{p.body}</span>
      </button>
      <div className="bd-foot">
        <small>{`${postWho(p)} · ${postAgo(p)}`}</small>
        {watcher ? (
          <small className="bd-picked">{`후배 ${p.reactions}명이 ${reactAct(p)[2]}`}</small>
        ) : locked ? (
          <small className="bd-picked bd-locked">{`${p.sub} 회원만 참여해요`}</small>
        ) : (
          <button type="button" className="bd-react" aria-pressed={p.reacted} onClick={onReact}>
            {reactIcon(p)}
            {reactAct(p)[0]} <b>{p.reactions}</b>
          </button>
        )}
      </div>
    </article>
  )
}

// 검색어가 들어간 글인지(시안 v2 boardListHtml): 제목·내용·올린 사람·종류·세부·태그(대상)에서 찾는다. 대소문자는 가리지 않는다.
const matches = (p: BoardPost, q: string) =>
  [p.title, p.body, postWho(p), CAT_NAME[p.cat], p.sub, p.cat === 'job' && p.target && TARGET_NAME[p.target]].some((s) => s && s.toLowerCase().includes(q))

// 졸업생 Board(시안 v2 board): 게시판 전환 탭, (Notice만) 졸업 정보, 검색칸, 전체/★관심 탭과 '＋ 글쓰기', 종류 알약, 글 목록,
// '맨 위로', 카카오톡 공유 버튼.
// 처음 받은 값은 Konnect Board다. 다른 탭을 고르면 그 목록을 받고, 받는 동안과 실패하면 앞 목록을 그대로 둔다(랭킹 탭과 같다).
// 글을 올리면 round를 하나 늘려 보던 게시판을 다시 받는다(F72).
export function BoardPage({ data, me }: { data: BoardList; me: Me }) {
  const [tab, setTab] = useState<BoardTab>('konnect')
  const [round, setRound] = useState(0)
  const [shown, setShown] = useState({ tab: 'konnect' as BoardTab, round: 0, items: data.items })
  const [scope, setScope] = useState<Scope>('all')
  const [cats, setCats] = useState<BoardCat[]>([]) // 켠 종류 알약. 비면 모두다
  const tabs = useRef<HTMLDivElement>(null)
  const [query, setQuery] = useState('') // 게시판을 바꿔도 남는다(v2)
  const search = useRef<HTMLInputElement>(null)
  // 다시 받기로 새 값이 오면 처음 탭과 그 값으로 바꾼다(렌더 중에 맞추는 방식).
  const [from, setFrom] = useState(data)
  if (from !== data) {
    setFrom(data)
    setShown({ tab: 'konnect', round, items: data.items })
    setTab('konnect')
    setScope('all')
    setCats([])
  }
  // 화면이 붙을 때의 계정 번호. 그 뒤 내 정보가 바뀌어도 앞 계정이 누른 반응을 새 번호로 보내지 않는다(리뷰 화면과 같다).
  const [meId] = useState(me.id)
  // 저장 중인 글 번호. 저장하는 동안 다시 누른 것은 무시한다(도움이 됐어요와 같다).
  const saving = useRef(new Set<number>())
  const write = useBoardWrite()

  useEffect(() => {
    if (tab === shown.tab && round === shown.round) return
    let stale = false
    loadBoard(tab).then(
      (next) => {
        if (stale) return
        setShown({ tab, round, items: next.items })
        // 받는 동안 앞 게시판의 알약이나 탭을 눌렀어도 새 게시판은 처음 상태로 시작한다.
        setScope('all')
        setCats([])
      },
      (err) => {
        if (stale) return
        setTab(shown.tab)
        setRound(shown.round)
        toastApiError(err)
      },
    )
    return () => {
      stale = true
    }
  }, [tab, round, shown.tab, shown.round])

  // 게시판을 바꾸면 필터는 처음 상태로 돌아간다(v2).
  const pickTab = (next: BoardTab) => {
    setTab(next)
    setScope('all')
    setCats([])
  }

  // 고른 범위 탭만 Tab 키로 오고 왼쪽·오른쪽 화살표로 옆 탭을 고른다(WAI-ARIA 탭, 홈 필터와 같다).
  const moveScope = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    const i = scope === 'all' ? 1 : 0 // 탭이 둘이라 어느 쪽이든 다른 탭이다
    setScope(SCOPES[i][0])
    ;(e.currentTarget.children[i] as HTMLElement).focus()
  }

  const patch = (id: number, r: BoardReaction) =>
    setShown((s) => ({ ...s, items: s.items.map((p) => (p.id === id ? { ...p, ...r } : p)) }))

  // 화면을 먼저 바꾸고(수 ±1) 저장하며, 받은 수로 맞춘다. 취소했으면 v2 취소 안내를 띄운다.
  // 저장하지 못하면 되돌리고 토스트다(toastReactError).
  async function react(p: BoardPost) {
    if (saving.current.has(p.id)) return
    saving.current.add(p.id)
    const was = { reactions: p.reactions, reacted: p.reacted }
    // ★관심에서 취소하면 그 글이 목록에서 빠져 누른 버튼의 초점이 사라지므로 다음 글의 반응 버튼으로, 남은 글이 없으면 ★관심 탭으로 옮긴다.
    const at = scope === 'fav' && p.reacted ? list.indexOf(p) : -1
    // 학회를 옮긴 사람이 취소하면 버튼이 안내 글로 바뀌어 초점이 사라지므로 그 카드의 열기로 옮긴다(1차 리뷰).
    const swapped = scope === 'all' && p.reacted && socLocked({ ...p, reacted: false }, me) ? list.indexOf(p) : -1
    flushSync(() => patch(p.id, { reactions: p.reactions + (p.reacted ? -1 : 1), reacted: !p.reacted }))
    if (swapped >= 0) document.querySelectorAll<HTMLElement>('#board-list .bd-open')[swapped]?.focus()
    if (at >= 0) {
      const rest = document.querySelectorAll<HTMLElement>('#board-list .bd-react')
      ;(rest[Math.min(at, rest.length - 1)] ?? document.getElementById('board-tab-fav'))?.focus()
    }
    try {
      patch(p.id, await saveReaction(p, meId))
      if (was.reacted) toast(reactAct(p)[4])
    } catch (e) {
      patch(p.id, was)
      toastReactError(e, p)
    } finally {
      saving.current.delete(p.id)
    }
  }

  const kinds = TABS[shown.tab].cats
  const q = query.trim()
  const base = shown.items.filter((p) => kinds.includes(p.cat) && (!q || matches(p, q.toLowerCase())))
  const inCats = (p: BoardPost) => !cats.length || cats.includes(p.cat)
  const inScope = (s: Scope) => (p: BoardPost) => s === 'all' || p.reacted
  const list = base.filter((p) => inCats(p) && inScope(scope)(p))
  return (
    <main className="bd-page">
      <div ref={tabs} className="rk-tabs bd-tabs" role="tablist">
        {(Object.keys(TABS) as BoardTab[]).map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} onClick={() => tab !== t && pickTab(t)}>
            {TABS[t].name}
          </button>
        ))}
      </div>
      {shown.tab === 'news' && <GradCredits />}
      <div className="search">
        <label>
          {SEARCH}
          <input
            ref={search}
            type="search"
            aria-label="게시글 검색"
            placeholder="제목, 내용, 올린 사람으로 검색"
            autoComplete="off"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        {query && (
          <button
            type="button"
            className="icon-btn"
            aria-label="검색어 지우기"
            onClick={() => {
              setQuery('')
              search.current?.focus()
            }}
          >
            {X}
          </button>
        )}
      </div>
      <div className="fscope">
        <div className="ftabs" role="tablist" aria-label="글 범위" onKeyDown={moveScope}>
          {SCOPES.map(([s, name]) => (
            <button
              key={s}
              type="button"
              role="tab"
              id={`board-tab-${s}`}
              className="ftab"
              aria-selected={scope === s}
              aria-controls="board-list"
              tabIndex={scope === s ? 0 : -1}
              onClick={() => setScope(s)}
            >
              {s === 'fav' && STAR}
              {name} <small>{base.filter((p) => inCats(p) && inScope(s)(p)).length}</small>
            </button>
          ))}
        </div>
        <button
          type="button"
          className="text-btn bd-write"
          // Notice는 알약을 모임 하나만 켰으면 모임, 아니면 경조사로 연다(v2).
          onClick={() => write({ cat: cats.length === 1 ? cats[0] : shown.tab === 'konnect' ? 'event' : 'occasion' })}
        >
          ＋ 글쓰기
        </button>
      </div>
      <div className="fcats">
        {kinds.map((c) => (
          <button
            key={c}
            type="button"
            className="fpill"
            aria-pressed={cats.includes(c)}
            onClick={() => setCats(cats.includes(c) ? cats.filter((x) => x !== c) : [...cats, c])}
          >
            {CAT_NAME[c]} <small>{base.filter((p) => inScope(scope)(p) && p.cat === c).length}</small>
          </button>
        ))}
      </div>
      <div className="bd-list" id="board-list" role="tabpanel" aria-labelledby={`board-tab-${scope}`}>
        {list.length ? (
          list.map((p) => <BoardCard key={p.id} post={p} watcher={watching(p, me)} locked={socLocked(p, me)} onReact={() => react(p)} />)
        ) : (
          <p className="bd-empty">
            {q ? (
              `'${q}'에 맞는 글이 없어요`
            ) : scope === 'fav' ? (
              <>
                아직 관심 글이 없어요
                <br />
                {shown.tab === 'news' ? '축하해요·위로해요·참여하기' : '찜하기·참여하기'}를 누르면 여기 모여요
              </>
            ) : (
              '아직 올라온 글이 없어요. 첫 글을 올려 보세요'
            )}
          </p>
        )}
      </div>
      <TopFab onTop={() => tabs.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus({ preventScroll: true })} />
      <KakaoShare />
      <BoardWrite
        meId={meId}
        onPosted={() => {
          setRound((r) => r + 1)
          setScope('all')
          setCats([])
        }}
      />
    </main>
  )
}
