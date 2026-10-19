import { useEffect, useEffectEvent, useId, useRef, useState, type CSSProperties } from 'react'
import { Link } from 'react-router'
import type { ProgramItem } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { DDay } from '../../components/DDay.tsx'
import { Locked } from '../../components/Locked.tsx'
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
}

// 홈 맨 위 맞춤 추천 자리(programs 3-1절). 위에서 먼저 맞는 것 하나를 보인다.
// '수정'과 고르라는 카드가 맞춤 추천 기준 창을 여는 것은 F41이 단다.
export function HomeRecommend({ items, ready, query, interests, purposes }: Props) {
  const titleId = useId()
  if (query.trim()) return null
  if (!ready) return <Locked text="본인정보를 입력하면 추천 정보를 받을 수 있어요!" to="/me" />
  if (!interests.length && !purposes.length)
    return (
      <button type="button" className="rec-hint">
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
        <button type="button" className="text-btn">
          수정
        </button>
      </div>
      {/* 추천이 바뀌면(담음, 관심 분야를 고름) 첫 장부터 보인다(DIFF-279). 카드 줄만 새로 그려 스크롤과 장 번호를 처음으로 돌린다.
          머리는 그대로 두어, 기준 창에서 고르는 동안 추천이 바뀌어도 창을 닫으면 초점이 '수정'으로 돌아간다. */}
      <RecCards key={recs.map((r) => r.item.id).join()} recs={recs} />
    </section>
  )
}

// 넘기는 카드 줄과 아래 줄(점, 장 번호)
function RecCards({ recs }: { recs: ReturnType<typeof recommend> }) {
  const [at, setAt] = useState(0)
  const [out, setOut] = useState(false) // 흐려진 동안
  const [auto, setAuto] = useState(false) // 저절로 넘기는 동안은 장 번호를 읽지 않는다(WAI-ARIA 캐러셀)
  const stage = useRef<HTMLDivElement>(null)
  const strip = useRef<HTMLDivElement>(null)
  const last = useRef(0) // 마지막으로 만지거나 넘긴 때
  const target = useRef<number | null>(null) // 화살표로 미끄러지는 중의 도착 위치
  const mouse = useRef(false) // 마우스가 카드 위에 있다
  const fading = useRef<ReturnType<typeof setTimeout>>(undefined)
  const many = recs.length > 1

  // i번째 장이 붙는 스크롤 위치
  const left = (i: number) => {
    const cards = strip.current!.children as HTMLCollectionOf<HTMLElement>
    return cards[i].offsetLeft - cards[0].offsetLeft
  }
  // 손으로 밀면 붙은 장을 따라 점과 장 번호를 바꾼다. 스크롤 위치를 카드 사이 거리(카드 폭 + 간격)로 나눈다.
  // 화살표로 미끄러지는 동안은 따라가지 않는다(도착 전의 위치로 숫자가 되돌아가며 깜빡인다).
  const follow = () => {
    const s = strip.current!
    last.current = Date.now()
    if (target.current != null) {
      if (Math.abs(s.scrollLeft - target.current) < 2) target.current = null
      return
    }
    setAt(Math.round(s.scrollLeft / left(1)))
  }
  const touch = () => {
    last.current = Date.now()
    target.current = null
  }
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
    last.current = Date.now()
    const i = at + n
    if (i < 0 || i >= recs.length) return fadeTo((i + recs.length) % recs.length)
    target.current = left(i)
    setAt(i)
    strip.current!.scrollTo({ left: target.current, behavior: reduced() ? 'auto' : 'smooth' })
  }
  // 마우스가 카드 위에 있거나 키보드 초점이 그 안에 있으면 처음부터 다시 센다(초점이 간 카드가 밀려나지 않게).
  const tick = useEffectEvent(() => {
    if (mouse.current || stage.current!.querySelector(':focus-visible')) last.current = Date.now()
    else if (!reduced() && Date.now() - last.current >= REST) fadeTo((at + 1) % recs.length, true)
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
      <div
        ref={stage}
        className="rec-stage"
        onPointerEnter={(e) => {
          mouse.current = e.pointerType === 'mouse'
        }}
        onPointerLeave={() => {
          mouse.current = false
        }}
      >
        {/* 카드가 하나면 둘째 카드가 없으므로 따라가지 않는다(폭의 소수점 때문에 1px 넘쳐 스크롤이 일어날 수 있다). */}
        <div
          ref={strip}
          className={out ? 'rec-strip out' : 'rec-strip'}
          onScroll={many ? follow : undefined}
          onPointerDown={touch}
          onWheel={touch}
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
