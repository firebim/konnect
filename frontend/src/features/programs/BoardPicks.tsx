import { useEffect, useEffectEvent, useId, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { Link } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { BoardList, BoardPost } from '../../api/types.ts'
import { Select } from '../../components/Select.tsx'
import { toast } from '../../components/Toast.tsx'
import { useDragScroll } from '../../lib/dragScroll.ts'
import { daysLeft } from '../../lib/date.ts'
import '../../styles/card.css'
import { ANYONE, CAT_NAME, postWho, TARGET_NAME, tone } from '../community/Board.tsx'

// 그림은 시안의 것이다(konnect_ui.html:1954, 시안 v2 RC_IC). 다음 글 화살표는 CSS가 뒤집는다.
const svg = { viewBox: '0 0 24 24', 'aria-hidden': true, fill: 'none', stroke: 'currentColor', strokeLinecap: 'round' } as const
const BACK = <svg {...svg} strokeWidth="2" strokeLinejoin="round"><path d="M15 18l-6-6 6-6" /></svg>
export const IC = {
  event: (
    <svg {...svg} strokeWidth="2" strokeLinejoin="round">
      <path d="M3 10.5v3a1 1 0 001 1h2.5l6.5 4V5.5l-6.5 4H4a1 1 0 00-1 1z" fill="currentColor" />
      <path d="M16.5 8.5a5 5 0 010 7M19 6a8.5 8.5 0 010 12" />
    </svg>
  ),
  job: (
    <svg {...svg} strokeWidth="2" strokeLinejoin="round">
      <rect x="3" y="7" width="18" height="13" rx="2.5" />
      <path d="M8.5 7V5.5a2 2 0 012-2h3a2 2 0 012 2V7M3 12.5h18" />
    </svg>
  ),
  cal: (
    <svg {...svg} strokeWidth="1.8" strokeLinejoin="round">
      <rect x="3.5" y="5" width="17" height="15.5" rx="2.5" />
      <path d="M3.5 10h17M8 3v4M16 3v4" />
    </svg>
  ),
  host: (
    <svg {...svg} strokeWidth="1.8" strokeLinejoin="round">
      <path d="M2.5 9.5L12 5l9.5 4.5L12 14z" />
      <path d="M6.5 11.5v4c0 1.4 2.5 3 5.5 3s5.5-1.6 5.5-3v-4M21.5 9.5v5" />
    </svg>
  ),
  user: (
    <svg {...svg} strokeWidth="1.8" strokeLinejoin="round">
      <circle cx="12" cy="8" r="4" />
      <path d="M4 20.5c0-3.9 3.6-6.5 8-6.5s8 2.6 8 6.5" />
    </svg>
  ),
  save: (
    <svg {...svg} strokeWidth="1.9" strokeLinejoin="round">
      <path d="M6.5 3.5h11a1 1 0 011 1v16l-6.5-4.2-6.5 4.2v-16a1 1 0 011-1z" />
    </svg>
  ),
  down: (
    <svg {...svg} strokeWidth="2.2" strokeLinejoin="round">
      <path d="M6 9l6 6 6-6" />
    </svg>
  ),
}

// 10초 만지지 않으면 0.45초 흐려졌다가 0.7초에 걸쳐 다음 장이 나타난다(programs 3-1절, 시안 konnect_ui.html:3064).
const REST = 10000
const FADE_OUT = 450
const FADE_IN = 700
const reduced = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// 홈 슬라이드의 글(v2-1106 3-5절·11-5절). 전체(all)는 행사·채용을 번갈아, 행사·채용을 고르면 그 종류만 최대 5개를 서버가 고른다.
// 전체는 cat 없이 부른다(서버 기본값이 all이다).
export type PickCat = 'all' | 'event' | 'job' | 'mixer'
export const loadBoardPicks = (cat: PickCat = 'all') =>
  api<BoardList>('GET', '/board/picks', { query: { cat: cat === 'all' ? undefined : cat } })

// 제목 옆 고르기(시안 v2 REC_CATS)
const CATS: { value: PickCat; label: string }[] = [
  { value: 'all', label: '전체 보드' },
  { value: 'event', label: '행사' },
  { value: 'job', label: '채용' },
  { value: 'mixer', label: '선후배 모임' },
]

// 책갈피로 저장한 글 번호(v2-1106 11-5절). 서버에 보내지 않고 이 기기에 사람마다 둔다.
// localStorage가 막혔거나 망가졌으면 빈 채로 시작하고, 못 쓰면 지금 화면에만 남는다(recent.ts와 같다).
const SAVED = 'konnect:rec-saved:'
function loadSaved(meId: number): number[] {
  try {
    const l = JSON.parse(localStorage.getItem(SAVED + meId) ?? '[]')
    if (Array.isArray(l) && l.every((x) => typeof x === 'number')) return l
  } catch {
    // 막혔거나 망가졌으면 빈 채로 시작한다.
  }
  return []
}
function storeSaved(meId: number, l: number[]) {
  try {
    localStorage.setItem(SAVED + meId, JSON.stringify(l))
  } catch {
    // 막혔으면 지금 화면에만 남는다.
  }
}

// 슬라이드 책갈피, ★관심 탭의 저장 칸, 글 상세의 저장 버튼이 함께 쓰는 상태(시안 v2 recSaved). 한쪽에서 바꾸면 다른 쪽에 바로 알린다.
// 누구의 책갈피인지 함께 둔다. 다시 그리지 않고 사람 번호만 바뀌면 그 사람의 것을 새로 읽는다(1차 리뷰).
type Mine = { meId: number; ids: number[] }
const savedWatchers = new Set<(m: Mine) => void>()
export function useSavedPosts(meId: number) {
  const [mine, setMine] = useState<Mine>(() => ({ meId, ids: loadSaved(meId) }))
  useEffect(() => {
    savedWatchers.add(setMine)
    return () => {
      savedWatchers.delete(setMine)
    }
  }, [])
  const saved = mine.meId === meId ? mine.ids : loadSaved(meId)
  const toggle = (id: number) => {
    const on = !saved.includes(id)
    const ids = on ? [...saved, id] : saved.filter((x) => x !== id)
    storeSaved(meId, ids)
    savedWatchers.forEach((f) => f({ meId, ids }))
    toast(on ? '글을 저장했어요' : '저장을 취소했어요')
  }
  return { saved, toggle }
}

// 지운 글의 번호를 책갈피에서 뺀다(v2-1106 13절). 토스트 없이 다른 화면의 저장 상태에만 알린다.
export function forgetSaved(meId: number, id: number) {
  const ids = loadSaved(meId).filter((x) => x !== id)
  storeSaved(meId, ids)
  savedWatchers.forEach((f) => f({ meId, ids }))
}

// 재학생 홈 맨 위 'Konnect Board'(시안 v2 home). 검색어가 있거나 글이 없으면 자리를 숨긴다(고른 종류의 글이 없어도 같다, v2).
// cat: 고른 종류, onCat: 종류를 고르면 알린다(홈이 다시 받는다), meId: 책갈피를 두는 내 번호
type Props = { items: BoardPost[]; query: string; cat: PickCat; onCat: (cat: PickCat) => void; meId: number }
export function BoardPicks({ items, query, cat, onCat, meId }: Props) {
  const titleId = useId()
  // 한 번 만지면 홈을 떠날 때까지 저절로 넘기지 않는다. 검색어를 쳐서 숨었다 다시 보여도 그대로다.
  const [stopped, setStopped] = useState(false)
  const { saved, toggle } = useSavedPosts(meId)
  if (query.trim() || !items.length) return null
  const name = CATS.find((c) => c.value === cat)!.label
  return (
    <section className="rec" aria-labelledby={titleId}>
      <div className="rec-head">
        <h2 id={titleId}>Konnect Board</h2>
        <span className="rec-pick">
          <Select title="보드 고르기" aria-label={`보드 고르기, ${name}`} options={CATS} value={cat} onChange={onCat} />
          {IC.down}
        </span>
      </div>
      {/* 종류를 바꾸면 첫 장부터다(v2 recIdx = 0) */}
      <RecCards key={cat} items={items} stopped={stopped} onStop={() => setStopped(true)} saved={saved} onSave={(p) => toggle(p.id)} />
    </section>
  )
}

// 홈 ★관심 탭 맨 위 '저장한 Board 글'(시안 v2 favBoardHtml, v2-1106 12-5절). 기기에 둔 번호로 글을 받아 늦게 올린 것부터 보인다.
// 숨겨지거나 지워져 받지 못한 글과 저장한 글이 없을 때는 보이지 않는다.
export function FavBoard({ meId, programs = 0 }: { meId: number; programs?: number }) {
  const { saved, toggle } = useSavedPosts(meId)
  const [posts, setPosts] = useState<Record<number, BoardPost>>({})
  const asked = useRef(new Set<number>()) // 저장을 껐다 켜거나 다시 그려도 같은 글을 또 받지 않는다
  const box = useRef<HTMLElement>(null)
  useEffect(() => {
    for (const id of saved) {
      if (asked.current.has(id)) continue
      asked.current.add(id)
      api<BoardPost>('GET', `/board/${id}`).then(
        (p) => setPosts((now) => ({ ...now, [id]: p })),
        (e) => {
          if (!(e instanceof ApiError)) throw e
        },
      )
    }
  }, [saved])
  const list = saved.flatMap((id) => posts[id] ?? []).sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))
  if (!list.length) return null
  // 줄이 빠지면 누른 버튼의 초점이 사라지므로 다음 줄의 책갈피로, 칸이 없어지면 관심 탭으로 옮긴다(1차 리뷰).
  const cancel = (id: number, at: number) => {
    flushSync(() => toggle(id))
    const rest = box.current?.querySelectorAll<HTMLElement>('.fav-bd-save')
    ;(rest?.[Math.min(at, rest.length - 1)] ?? document.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]'))?.focus()
  }
  return (
    <>
    <section className="fav-bd" aria-label="저장한 Board 글" ref={box}>
      <h3 className="fav-bd-h">
        저장한 Board 글<small>{list.length}</small>
      </h3>
      <ul>
        {list.map((p, at) => (
          <li key={p.id}>
            <Link to={`/board/${p.id}`} className="fav-bd-open">
              <span className={`bd-cat bd-${tone(p)}`}>{`${CAT_NAME[p.cat]} · ${p.sub}`}</span>
              <b>{p.title}</b>
              {p.schedule && <small>{p.schedule}</small>}
            </Link>
            <button type="button" className="fav-bd-save" aria-pressed="true" aria-label={`${p.title} 저장 취소`} onClick={() => cancel(p.id, at)}>
              {IC.save}
            </button>
          </li>
        ))}
      </ul>
    </section>
    {programs > 0 && (
      <h3 className="fav-pg-h">
        관심 프로그램<small>{programs}</small>
      </h3>
    )}
    </>
  )
}

// 넘기는 카드 줄과 아래 줄(점, 화면 읽기용 장 번호)
type CardsProps = { items: BoardPost[]; stopped: boolean; onStop: () => void; saved: number[]; onSave: (p: BoardPost) => void }
function RecCards({ items, stopped, onStop, saved, onSave }: CardsProps) {
  const [at, setAt] = useState(0)
  const [out, setOut] = useState(false) // 흐려진 동안
  const [auto, setAuto] = useState(false) // 저절로 넘기는 동안은 장 번호를 읽지 않는다(WAI-ARIA 캐러셀)
  const stage = useRef<HTMLDivElement>(null)
  const strip = useRef<HTMLDivElement>(null)
  const last = useRef(0) // 마지막으로 넘긴 때(마우스·초점이 머무는 동안도 새로 잰다)
  const target = useRef<number | null>(null) // 화살표로 미끄러지는 중의 도착 위치
  const touching = useRef(false) // 손가락이 카드 줄에 닿아 있다
  const fading = useRef<ReturnType<typeof setTimeout>>(undefined)
  const many = items.length > 1

  // i번째 장이 붙는 스크롤 위치
  const left = (i: number) => {
    const cards = strip.current!.children as HTMLCollectionOf<HTMLElement>
    return cards[i].offsetLeft - cards[0].offsetLeft
  }
  // 손으로 밀면 붙은 장을 따라 점과 장 번호를 바꾼다. 스크롤 위치를 카드 사이 거리(카드 폭 + 간격)로 나눈다.
  // 화살표로 미끄러지는 동안은 따라가지 않는다(도착 전의 위치로 숫자가 되돌아가며 깜빡인다).
  // 카드 줄이 움직이면 다시 10초를 세고, 손가락을 댄 채 움직였으면(옆으로 밂) 저절로 넘기기를 그만둔다.
  const follow = () => {
    const s = strip.current!
    last.current = Date.now()
    if (touching.current) stop()
    if (target.current != null) {
      if (Math.abs(s.scrollLeft - target.current) < 2) target.current = null
      return
    }
    setAt(Math.round(s.scrollLeft / left(1)))
  }
  // 카드를 누르거나 손가락으로 밀거나 화살표를 누르면 저절로 넘기기를 그만둔다(화면만 누르는 사람도 멈출 수 있게, 시안과-다른-것 77번).
  // 흐려지던 중이면 예약한 장으로 옮기지 않고 지금 장에 멈춘다.
  const stop = () => {
    onStop()
    target.current = null
    clearTimeout(fading.current)
    fading.current = undefined
    setOut(false)
    setAuto(false)
  }
  // PC 마우스로 끌어 넘기고 놓으면 카드에 맞춘다. 손가락으로 민 것처럼 저절로 넘기기를 그만둔다.
  useDragScroll(strip, { snap: true, onDrag: stop })
  // 마우스가 카드 위에 있거나 키보드 초점이 그 안에 있다(초점이 간 카드가 밀려나지 않게 저절로 넘기지 않는다).
  // 화면을 누르는 기기는 손가락을 뗀 뒤에도 :hover가 남으므로 마우스가 있는 기기에서만 본다.
  const held = () => {
    const s = stage.current!
    return (window.matchMedia?.('(hover: hover)').matches && s.matches(':hover')) || !!s.querySelector(':focus-visible')
  }
  // 끝에서 처음(처음에서 끝)으로 갈 때와 저절로 넘길 때는 옆으로 휙 지나가지 않게 흐려졌다 나타난다.
  // 저절로 넘길 때 흐려지는 동안 마우스·초점이 오거나 카드 줄을 밀었으면 옮기지 않고 지금 장으로 돌아온다.
  const fadeTo = (i: number, byItself = false) => {
    const place = () => {
      target.current = null
      strip.current!.scrollLeft = left(i)
      setAt(i)
    }
    if (reduced()) return place()
    if (fading.current) return
    setAuto(byItself)
    setOut(true)
    const since = Date.now()
    fading.current = setTimeout(() => {
      fading.current = undefined
      const moved = last.current >= since
      last.current = Date.now()
      if (byItself && (moved || held())) {
        setOut(false)
        setAuto(false)
        return
      }
      place()
      setOut(false)
      if (byItself) setTimeout(() => setAuto(false), FADE_IN)
    }, FADE_OUT)
  }
  const step = (n: number) => {
    stop()
    const i = at + n
    if (i < 0 || i >= items.length) return fadeTo((i + items.length) % items.length)
    target.current = left(i)
    setAt(i)
    strip.current!.scrollTo({ left: target.current, behavior: reduced() ? 'auto' : 'smooth' })
  }
  // 마우스·초점이 머무는 동안은 처음부터 다시 센다.
  const tick = useEffectEvent(() => {
    if (stopped || reduced()) return
    if (held()) last.current = Date.now()
    else if (Date.now() - last.current >= REST) fadeTo((at + 1) % items.length, true)
  })
  useEffect(() => {
    if (!many) return
    last.current = Date.now()
    const id = setInterval(tick, 500)
    return () => {
      clearInterval(id)
      clearTimeout(fading.current)
    }
  }, [many])

  return (
    <>
      <div ref={stage} className="rec-stage">
        {/* 카드가 하나면 둘째 카드가 없으므로 따라가지 않는다(폭의 소수점 때문에 1px 넘쳐 스크롤이 일어날 수 있다).
            누르기는 click으로 본다. pointerdown은 카드에 손가락을 대고 페이지를 세로로 내릴 때도 일어난다.
            휠·트랙패드로 미는 것은 멈추지 않는다(세로로 내리다 카드 위를 지나기만 해도 멈춘다). */}
        <div
          ref={strip}
          className={out ? 'rec-strip out' : 'rec-strip'}
          onScroll={many ? follow : undefined}
          onClick={many ? stop : undefined}
          // 화살표로 미끄러지던 중에 휠로 밀면 도착을 기다리지 않고 밀린 장을 따라간다.
          onWheel={() => {
            target.current = null
          }}
          onTouchStart={() => {
            touching.current = true
          }}
          onTouchEnd={() => {
            touching.current = false
          }}
          onTouchCancel={() => {
            touching.current = false
          }}
        >
          {items.map((p, i) => (
            <RecCard key={p.id} post={p} at={i} total={items.length} saved={saved.includes(p.id)} onSave={() => onSave(p)} />
          ))}
        </div>
        {many && (
          <>
            <button type="button" className="rec-nav prev" aria-label="이전 글" onClick={() => step(-1)}>
              {BACK}
            </button>
            <button type="button" className="rec-nav next" aria-label="다음 글" onClick={() => step(1)}>
              {BACK}
            </button>
          </>
        )}
      </div>
      {many && (
        <div className="rec-foot">
          <div className="rec-dots" aria-hidden="true">
            {items.map((p, i) => (
              <span key={p.id} className={i === at ? 'on' : undefined} />
            ))}
          </div>
          {/* 바뀐 숫자만이 아니라 'n / 3'을 통째로 읽는다. 눈에는 카드 오른쪽 아래 장 번호가 보인다(v2). */}
          <span className="rec-count sr-only" aria-live={auto ? 'off' : 'polite'} aria-atomic="true">
            <b>{at + 1}</b> / {items.length}
          </span>
        </div>
      )}
    </>
  )
}

// 글 카드 하나(시안 v2 boardRecCard). 종류와 관계없이 같은 진한 파랑이다. 위 줄은 종류 알약(행사는 확성기, 채용은 가방)과 D-day 알약,
// 제목 두 줄 → 짧은 선 → 일시와 주최·올린 사람 → 해시태그 알약, 오른쪽 아래 'i / 5', 오른쪽 위 책갈피다.
type CardProps = { post: BoardPost; at: number; total: number; saved: boolean; onSave: () => void }
function RecCard({ post: p, at, total, saved, onSave }: CardProps) {
  const job = p.cat === 'job'
  const meet = p.cat === 'mixer'
  const tags = job
    ? ['#동문채용', `#${p.sub}`, `#대상${p.target ? TARGET_NAME[p.target] : ''}`]
    : meet
      ? ['#선후배모임', `#${p.reactions}명참여`, p.sub === ANYONE ? `#${ANYONE}` : `#${p.sub}회원`]
      : ['#선후배행사', `#${p.reactions}명참여`, `#${p.sub.replace(/\s/g, '')}`]
  // 마감이 지난 글은 알약을 그리지 않는다(v2는 지난 글을 고르지 않는다).
  const n = p.due === null ? null : daysLeft(p.due)
  return (
    <div className="rc">
      <Link to={`/board/${p.id}`} className="rc-hit" aria-label={`${p.title} 자세히 보기`}>
        <span className="rc-top">
          <span className="rc-chip">
            {job ? IC.job : meet ? IC.user : IC.event}
            {`${CAT_NAME[p.cat]} · ${p.sub}`}
          </span>
          {n !== null && n >= 0 && <span className={n <= 3 ? 'rc-dday soon' : 'rc-dday'}>{n === 0 ? '오늘 마감' : `D-${n}`}</span>}
        </span>
        <span className="rc-title">{p.title}</span>
        <span className="rc-line" aria-hidden="true" />
        {p.schedule && (
          <span className="rc-info">
            {IC.cal}
            <span>{p.schedule}</span>
          </span>
        )}
        <span className="rc-info">
          {job || meet ? IC.user : IC.host}
          <span>{postWho(p)}</span>
        </span>
        <span className="rc-hash">
          {tags.map((t) => (
            <span key={t}>{t}</span>
          ))}
        </span>
        {total > 1 && (
          <span className="rc-count" aria-hidden="true">
            <b>{at + 1}</b> / {total}
          </span>
        )}
      </Link>
      <button type="button" className="rc-save" aria-pressed={saved} aria-label={`${p.title} ${saved ? '저장 취소' : '저장'}`} onClick={onSave}>
        {IC.save}
      </button>
    </div>
  )
}
