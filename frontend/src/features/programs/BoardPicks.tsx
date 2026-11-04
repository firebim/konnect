import { useEffect, useEffectEvent, useId, useRef, useState, type CSSProperties } from 'react'
import { Link } from 'react-router'
import { api } from '../../api/client.ts'
import type { BoardList, BoardPost } from '../../api/types.ts'
import { DDay } from '../../components/DDay.tsx'
import { useDragScroll } from '../../lib/dragScroll.ts'
import '../../styles/card.css'
import { CAT_NAME, postWho, TARGET_NAME } from '../community/Board.tsx'

// 그림은 시안의 것이다(konnect_ui.html:1954). 다음 글 화살표는 CSS가 뒤집는다.
const svg = { viewBox: '0 0 24 24', 'aria-hidden': true, fill: 'none', stroke: 'currentColor', strokeLinecap: 'round' } as const
const BACK = <svg {...svg} strokeWidth="2" strokeLinejoin="round"><path d="M15 18l-6-6 6-6" /></svg>

// 10초 만지지 않으면 0.45초 흐려졌다가 0.7초에 걸쳐 다음 장이 나타난다(programs 3-1절, 시안 konnect_ui.html:3064).
const REST = 10000
const FADE_OUT = 450
const FADE_IN = 700
const reduced = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// 홈 슬라이드의 글(v2-1106 3-5절). 행사·채용을 번갈아 최대 5개를 서버가 고른다.
export const loadBoardPicks = () => api<BoardList>('GET', '/board/picks')

// 재학생 홈 맨 위 'Konnect Board'(시안 v2 home). 검색어가 있거나 글이 없으면 자리를 숨긴다.
export function BoardPicks({ items, query }: { items: BoardPost[]; query: string }) {
  const titleId = useId()
  // 한 번 만지면 홈을 떠날 때까지 저절로 넘기지 않는다. 검색어를 쳐서 숨었다 다시 보여도 그대로다.
  const [stopped, setStopped] = useState(false)
  if (query.trim() || !items.length) return null
  return (
    <section className="rec" aria-labelledby={titleId}>
      <div className="rec-head">
        <h2 id={titleId}>Konnect Board</h2>
      </div>
      <RecCards items={items} stopped={stopped} onStop={() => setStopped(true)} />
    </section>
  )
}

// 넘기는 카드 줄과 아래 줄(점, 장 번호)
type CardsProps = { items: BoardPost[]; stopped: boolean; onStop: () => void }
function RecCards({ items, stopped, onStop }: CardsProps) {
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
          {items.map((p) => (
            <RecCard key={p.id} post={p} />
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
          {/* 바뀐 숫자만이 아니라 'n / 3'을 통째로 읽는다. */}
          <span className="rec-count" aria-live={auto ? 'off' : 'polite'} aria-atomic="true">
            <b>{at + 1}</b> / {items.length}
          </span>
        </div>
      )}
    </>
  )
}

// 글 카드 하나(시안 v2 boardRecCard): 예전 추천 카드와 같은 포스터 모양이다. 행사는 교내활동 색, 채용은 취업·인턴 색이다.
function RecCard({ post: p }: { post: BoardPost }) {
  const k = p.cat === 'job' ? 'job' : 'club'
  const colors = { '--bg': `var(--f-${k})`, '--d': `var(--d-${k})` } as CSSProperties
  const tags =
    p.cat === 'job'
      ? ['#동문채용', `#${p.sub}`, `#대상${p.target ? TARGET_NAME[p.target] : ''}`]
      : ['#선후배행사', `#${p.reactions}명이함께가요`]
  return (
    <div className="rc" style={colors}>
      <Link to={`/board/${p.id}`} className="rc-hit">
        <span className="rc-top">
          {`${CAT_NAME[p.cat]} · ${p.sub}`}
          {p.due !== null && <DDay end={p.due} closed={false} place="card" />}
        </span>
        <span className="rc-title">{p.title}</span>
        <span className="rc-desc">
          <b>{p.schedule ?? ''}</b>
          <span>{postWho(p)}</span>
        </span>
        <span className="rc-hash">{tags.join(' ')}</span>
      </Link>
    </div>
  )
}
