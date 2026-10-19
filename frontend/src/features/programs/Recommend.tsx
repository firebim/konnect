import type { CSSProperties } from 'react'
import { Link } from 'react-router'
import type { ProgramItem } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { DDay } from '../../components/DDay.tsx'
import { Locked } from '../../components/Locked.tsx'
import '../../styles/card.css'
import { STAR, STAR_LINE } from './NoticeCard.tsx'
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
    <section className="rec" aria-labelledby="rec-title">
      <div className="rec-head">
        <h2 id="rec-title">맞춤 추천</h2>
        <button type="button" className="text-btn">
          수정
        </button>
      </div>
      <div className="rec-stage">
        <div className="rec-strip">
          {recs.map(({ item, tags }) => (
            <RecCard key={item.id} item={item} tags={tags} />
          ))}
        </div>
        {recs.length > 1 && (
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
      {recs.length > 1 && (
        <div className="rec-foot">
          <div className="rec-dots" aria-hidden="true">
            {recs.map(({ item }, i) => (
              <span key={item.id} className={i === 0 ? 'on' : undefined} />
            ))}
          </div>
          <span className="rec-count" aria-live="polite">
            <b>1</b> / {recs.length}
          </span>
        </div>
      )}
    </section>
  )
}

// 추천 카드 하나: 그 카테고리의 파스텔 바탕에 아래쪽이 검게 짙어지는 포스터. 별을 누르는 동작은 F17이 단다.
function RecCard({ item: p, tags }: { item: ProgramItem; tags: string[] }) {
  const colors = { '--bg': `var(--f-${p.category})`, '--d': `var(--d-${p.category})` } as CSSProperties
  return (
    <div className="rc" style={colors}>
      <button
        type="button"
        className={p.saved ? 'pc-star on' : 'pc-star'}
        aria-pressed={p.saved}
        aria-label={`${p.title} ${p.saved ? '담기 해제' : '관심 프로그램에 담기'}`}
      >
        {p.saved ? STAR : STAR_LINE}
      </button>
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
