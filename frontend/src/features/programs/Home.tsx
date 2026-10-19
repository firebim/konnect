import { useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useLoaderData } from 'react-router'
import { api } from '../../api/client.ts'
import type { ProgramItem, ProgramList } from '../../api/types.ts'
import { homeList, type Filter } from './list.ts'
import { NoticeCard } from './NoticeCard.tsx'

const FIRST = 8 // 처음 보이는 카드 수(PLAN-570)

// 그림은 시안의 것이다(konnect_ui.html:1964).
const CHEV = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <path d="M9 18l6-6-6-6" />
  </svg>
)

// 홈 주소의 loader. 앱의 주소 표가 guard로 감싸 붙인다(front.md F11 ②).
export const homeLoader = () => api<ProgramList>('GET', '/programs')

// 홈(programs 3절). 탭·정렬·카테고리 줄은 F12, 검색은 F23이 더하고, 그때까지 걸러 보기는 처음 값이다.
export function Home() {
  const { items } = useLoaderData<typeof homeLoader>()
  const [filter, setFilter] = useState<Filter>({ tab: 'all', cats: [], query: '', sort: 'due' })
  return (
    <main>
      <ProgramGrid items={items} filter={filter} onClearCats={() => setFilter({ ...filter, cats: [] })} />
    </main>
  )
}

// 두 칸 격자의 카드 목록과 더보기, 빈 화면(programs 3-4절)
export function ProgramGrid({ items, filter, onClearCats }: { items: ProgramItem[]; filter: Filter; onClearCats: () => void }) {
  const grid = useRef<HTMLDivElement>(null)
  const { list } = homeList(items, filter)
  const q = filter.query.trim()
  // 탭·카테고리·정렬을 바꾸면 다시 8개부터다(DIFF-281). 그리는 중에 바뀐 것을 알아채 더보기를 끈다.
  const view = `${filter.tab} ${filter.cats.join()} ${filter.sort}`
  const [more, setMore] = useState(false)
  const [moreView, setMoreView] = useState(view)
  if (moreView !== view) {
    setMoreView(view)
    setMore(false)
  }
  // 검색어가 있는 동안에는 처음부터 모두 보인다(PLAN-571).
  const shown = more || q ? list : list.slice(0, FIRST)

  // 누른 버튼(더보기, 전체 보기)이 없어지므로 초점을 카드로 옮긴다. 더보기는 새로 보인 첫 카드다.
  const focusCard = (i: number) => grid.current?.querySelectorAll<HTMLElement>('.row-hit')[i]?.focus()
  const showMore = () => {
    flushSync(() => setMore(true))
    focusCard(FIRST)
  }
  const clearCats = () => {
    flushSync(onClearCats)
    focusCard(0)
  }

  // 위에서 먼저 맞는 것 하나(programs 3-4절 '빈 화면·대기 상태', DIFF-270)
  const empty = q ? (
    <p className="empty">
      '{q}' 검색 결과가 없어요
      <br />
      제목·요약·부서·카테고리 이름으로 찾아보세요
    </p>
  ) : filter.tab === 'saved' && !items.some((p) => p.saved) ? (
    <p className="empty">
      담은 프로그램이 없어요
      <br />
      프로그램 상세에서 관심 프로그램에 담아 보세요
    </p>
  ) : filter.cats.length ? (
    <div className="empty">
      <p>선택한 분야에 맞는 프로그램이 없어요</p>
      <button type="button" className="text-btn" onClick={clearCats}>
        전체 보기
      </button>
    </div>
  ) : filter.tab === 'ok' ? (
    <p className="empty">
      지금 조건으로 지원 가능한 프로그램이 없어요
      <br />
      마이페이지에서 비어 있는 내 정보를 채우면 판정되는 프로그램이 늘어요
    </p>
  ) : (
    <p className="empty">
      등록된 프로그램이 없어요
      <br />
      새 공지는 하루 네 번 모아요
    </p>
  )

  return (
    <div className="plist" ref={grid}>
      {list.length
        ? shown.map((p) => (
            <NoticeCard key={p.id} item={p} showSaved={filter.tab === 'saved'} />
          ))
        : empty}
      {shown.length < list.length && (
        <button type="button" className="list-more" onClick={showMore}>
          프로그램 더보기{CHEV}
        </button>
      )}
    </div>
  )
}
