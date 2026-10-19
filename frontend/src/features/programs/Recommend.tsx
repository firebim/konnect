import { useId, useState, type CSSProperties, type UIEvent } from 'react'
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

type Props = {
  items: ProgramItem[]
  ready: boolean // profile_ready
  query: string
  interests: string[] // student.interests(카테고리 키)
  purposes: string[] // student.purposes
}

// 홈 맨 위 맞춤 추천 자리(programs 3-1절). 위에서 먼저 맞는 것 하나를 보인다.
// '수정'과 고르라는 카드가 맞춤 추천 기준 창을 여는 것은 F41, 넘기기는 F14 ②가 단다.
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
  const many = recs.length > 1
  // 손으로 밀면 붙은 장을 따라 점과 장 번호를 바꾼다. 스크롤 위치를 카드 사이 거리(카드 폭 + 간격)로 나눈다.
  const follow = ({ currentTarget: s }: UIEvent<HTMLDivElement>) => {
    const [a, b] = s.children as HTMLCollectionOf<HTMLElement>
    setAt(Math.round(s.scrollLeft / (b.offsetLeft - a.offsetLeft)))
  }
  return (
    <>
      <div className="rec-stage">
        {/* 카드가 하나면 둘째 카드가 없으므로 따라가지 않는다(폭의 소수점 때문에 1px 넘쳐 스크롤이 일어날 수 있다). */}
        <div className="rec-strip" onScroll={many ? follow : undefined}>
          {recs.map(({ item, tags }) => (
            <RecCard key={item.id} item={item} tags={tags} />
          ))}
        </div>
        {many && (
          <>
            <button type="button" className="rec-nav prev" aria-label="이전 추천">
              {BACK}
            </button>
            <button type="button" className="rec-nav next" aria-label="다음 추천">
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
          <span className="rec-count" aria-live="polite" aria-atomic="true">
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
