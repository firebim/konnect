import { useEffect, useEffectEvent, useId, useRef, useState, type CSSProperties } from 'react'
import { Link } from 'react-router'
import type { ProgramItem } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { DDay } from '../../components/DDay.tsx'
import { Locked } from '../../components/Locked.tsx'
import { useDragScroll } from '../../lib/dragScroll.ts'
import '../../styles/card.css'
import { SaveStar } from './NoticeCard.tsx'
import { recommend } from './recommend.ts'

// 그림은 시안의 것이다(konnect_ui.html:1954, 1964). 다음 추천 화살표는 CSS가 뒤집는다.
const svg = { viewBox: '0 0 24 24', 'aria-hidden': true, fill: 'none', stroke: 'currentColor', strokeLinecap: 'round' } as const
const BACK = <svg {...svg} strokeWidth="2" strokeLinejoin="round"><path d="M15 18l-6-6 6-6" /></svg>
const CHEV = <svg {...svg} strokeWidth="2.2"><path d="M9 18l6-6-6-6" /></svg>

// 10초 만지지 않으면 0.45초 흐려졌다가 0.7초에 걸쳐 다음 장이 나타난다(programs 3-1절, 시안 konnect_ui.html:3064).
const REST = 10000
const FADE_OUT = 450
const FADE_IN = 700
const reduced = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

type Props = {
  items: ProgramItem[]
  ready: boolean // profile_ready
  query: string
  interests: string[] // student.interests(카테고리 키)
  purposes: string[] // student.purposes
  onEdit?: () => void // '수정'과 고르라는 카드. 홈이 맞춤 추천 기준 창을 연다
}

// 홈 맨 위 맞춤 추천 자리(programs 3-1절). 위에서 먼저 맞는 것 하나를 보인다.
export function HomeRecommend({ items, ready, query, interests, purposes, onEdit }: Props) {
  const titleId = useId()
  // 한 번 만지면 홈을 떠날 때까지 저절로 넘기지 않는다. 추천이 바뀌어 카드 줄을 새로 그려도 그대로다.
  const [stopped, setStopped] = useState(false)
  if (query.trim()) return null
  if (!ready) return <Locked text="본인정보를 입력하면 추천 정보를 받을 수 있어요!" to="/me" />
  if (!interests.length && !purposes.length)
    return (
      <button type="button" className="rec-hint" onClick={onEdit}>
        <span>관심 분야와 참여 목적을 고르면 맞는 프로그램을 추천해 드려요</span>
        {CHEV}
      </button>
    )
  const recs = recommend(items, interests, purposes)
  if (!recs.length) return null
  return (
    <section className="rec" aria-labelledby={titleId}>
      <div className="rec-head">
        <h2 id={titleId}>맞춤 추천</h2>
        <button type="button" className="text-btn" onClick={onEdit}>
          수정
        </button>
      </div>
      {/* 추천이 바뀌면(담음, 관심 분야를 고름) 첫 장부터 보인다(DIFF-279). 카드 줄만 새로 그려 스크롤과 장 번호를 처음으로 돌린다.
          머리는 그대로 두어, 기준 창에서 고르는 동안 추천이 바뀌어도 창을 닫으면 초점이 '수정'으로 돌아간다.
          칸이 숨거나 고르라는 카드로 바뀌면 홈의 맞춤 추천 자리(data-focus-back)로 돌아간다. */}
      <RecCards key={recs.map((r) => r.item.id).join()} recs={recs} stopped={stopped} onStop={() => setStopped(true)} />
    </section>
  )
}

// 넘기는 카드 줄과 아래 줄(점, 장 번호)
type CardsProps = { recs: ReturnType<typeof recommend>; stopped: boolean; onStop: () => void }
function RecCards({ recs, stopped, onStop }: CardsProps) {
  const [at, setAt] = useState(0)
  const [out, setOut] = useState(false) // 흐려진 동안
  const [auto, setAuto] = useState(false) // 저절로 넘기는 동안은 장 번호를 읽지 않는다(WAI-ARIA 캐러셀)
  const stage = useRef<HTMLDivElement>(null)
  const strip = useRef<HTMLDivElement>(null)
  const last = useRef(0) // 마지막으로 넘긴 때(마우스·초점이 머무는 동안도 새로 잰다)
  const target = useRef<number | null>(null) // 화살표로 미끄러지는 중의 도착 위치
  const touching = useRef(false) // 손가락이 카드 줄에 닿아 있다
  const fading = useRef<ReturnType<typeof setTimeout>>(undefined)
  const many = recs.length > 1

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
  // 끝에서 처음(처음에서 끝)으로 갈 때와 저절로 넘길 때는 옆으로 휙 지나가지 않게 흐려졌다 나타난다.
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
    fading.current = setTimeout(() => {
      fading.current = undefined
      last.current = Date.now()
      place()
      setOut(false)
      if (byItself) setTimeout(() => setAuto(false), FADE_IN)
    }, FADE_OUT)
  }
  const step = (n: number) => {
    stop()
    const i = at + n
    if (i < 0 || i >= recs.length) return fadeTo((i + recs.length) % recs.length)
    target.current = left(i)
    setAt(i)
    strip.current!.scrollTo({ left: target.current, behavior: reduced() ? 'auto' : 'smooth' })
  }
  // 마우스가 카드 위에 있거나 키보드 초점이 그 안에 있으면 처음부터 다시 센다(초점이 간 카드가 밀려나지 않게).
  // 화면을 누르는 기기는 손가락을 뗀 뒤에도 :hover가 남으므로 마우스가 있는 기기에서만 본다.
  const tick = useEffectEvent(() => {
    if (stopped || reduced()) return
    const s = stage.current!
    if ((window.matchMedia?.('(hover: hover)').matches && s.matches(':hover')) || s.querySelector(':focus-visible'))
      last.current = Date.now()
    else if (Date.now() - last.current >= REST) fadeTo((at + 1) % recs.length, true)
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
          {recs.map(({ item, tags }) => (
            <RecCard key={item.id} item={item} tags={tags} />
          ))}
        </div>
        {many && (
          <>
            <button type="button" className="rec-nav prev" aria-label="이전 추천" onClick={() => step(-1)}>
              {BACK}
            </button>
            <button type="button" className="rec-nav next" aria-label="다음 추천" onClick={() => step(1)}>
              {BACK}
            </button>
          </>
        )}
      </div>
      {many && (
        <div className="rec-foot">
          <div className="rec-dots" aria-hidden="true">
            {recs.map(({ item }, i) => (
              <span key={item.id} className={i === at ? 'on' : undefined} />
            ))}
          </div>
          {/* 바뀐 숫자만이 아니라 'n / 3'을 통째로 읽는다. */}
          <span className="rec-count" aria-live={auto ? 'off' : 'polite'} aria-atomic="true">
            <b>{at + 1}</b> / {recs.length}
          </span>
        </div>
      )}
    </>
  )
}

// 추천 카드 하나: 그 카테고리의 파스텔 바탕에 아래쪽이 검게 짙어지는 포스터
function RecCard({ item: p, tags }: { item: ProgramItem; tags: string[] }) {
  const colors = { '--bg': `var(--f-${p.category})`, '--d': `var(--d-${p.category})` } as CSSProperties
  return (
    <div className="rc" style={colors}>
      <SaveStar item={p} />
      <Link to={`/programs/${p.id}`} className="rc-hit">
        <span className="rc-top">
          <CategoryTag category={p.category} />
          <DDay end={p.apply_end} closed={p.closed} place="card" />
        </span>
        <span className="rc-title">{p.title}</span>
        <span className="rc-desc">
          <b>{p.summary}</b>
          {p.info && <span>{p.info}</span>}
        </span>
        <span className="rc-hash">{tags.join(' ')}</span>
      </Link>
    </div>
  )
}
