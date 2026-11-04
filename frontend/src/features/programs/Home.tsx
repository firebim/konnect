import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState, useSyncExternalStore, type KeyboardEvent } from 'react'
import { flushSync } from 'react-dom'
import { useLoaderData, useRouteLoaderData, useSearchParams } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { BoardPost, Me, ProgramItem, ProgramList } from '../../api/types.ts'
import { Locked } from '../../components/Locked.tsx'
import { Select } from '../../components/Select.tsx'
import { toast } from '../../components/Toast.tsx'
import { CATEGORIES } from '../../lib/category.ts'
import { useDragScroll } from '../../lib/dragScroll.ts'
import { KakaoShare } from '../shell/KakaoShare.tsx'
import { homeList, type Filter, type Tab } from './list.ts'
import { NoticeCard, STAR, X } from './NoticeCard.tsx'
import { BACK, BoardPicks, loadBoardPicks, type PickCat } from './BoardPicks.tsx'
import { addRecent, changeRecent, getRecent, restoreRecent, subscribeRecent, type Recent } from './recent.ts'
import { StarContext, useSaves } from './save.ts'

const FIRST = 8 // 처음 보이는 카드 수(PLAN-570)

// 그림은 시안의 것이다(konnect_ui.html:1956, 1964).
const SEARCH = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <circle cx="11" cy="11" r="7" />
    <path d="M20 20l-3.5-3.5" />
  </svg>
)
const CHEV = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <path d="M9 18l6-6-6-6" />
  </svg>
)
const SORTS: { value: Filter['sort']; label: string }[] = [
  { value: 'due', label: '마감순' },
  { value: 'new', label: '최신순' },
  { value: 'popular', label: '인기순' },
]

// 홈의 걸러 보기와 더보기(DEC-564). 상세에 다녀와도 같은 목록을 그리도록 앱이 열려 있는 동안 메모리에 두고,
// 앱을 새로 열면 처음 값(전체·마감순·카테고리 없음·검색어 없음)이다.
type View = Filter & { more: boolean }
const START: View = { tab: 'all', cats: [], query: '', sort: 'due', more: false }
let view = START
const listeners = new Set<() => void>()
const subscribe = (f: () => void) => {
  listeners.add(f)
  return () => listeners.delete(f)
}
function setView(next: Partial<View>) {
  const v = { ...view, ...next }
  // 탭·카테고리·정렬을 바꾸면 다시 8개부터다(DIFF-281).
  if (v.tab !== view.tab || v.cats.join() !== view.cats.join() || v.sort !== view.sort) v.more = false
  view = v
  listeners.forEach((f) => f())
}

// 신분(내국인·유학생)이 바뀌어 저장되면 카테고리를 모두 끈다(programs 3-3절·8절). F35가 부른다.
export const clearHomeCats = () => setView({ cats: [] })
// 앱을 새로 연 것과 같은 처음 값으로 돌린다. 시험이 시험마다 부르고, 로그아웃·탈퇴 뒤에도 불러야 한다(front.md F12 남은 것).
export const resetHomeView = () => setView(START)

// 홈 주소의 loader. 앱의 주소 표가 guard로 감싸 붙인다(front.md F11 ②).
export const homeLoader = () => api<ProgramList>('GET', '/programs')

// 홈·상세·달력 주소의 처음 불러오기 실패 안내(programs 3절 첫머리, DIFF-269). 주소 표의 ScreenError에 넘긴다.
export const LOAD_FAILED = '프로그램을 불러오지 못했어요'

const TABS: [Tab, string][] = [
  ['all', '전체'],
  ['ok', '지원 가능'],
  ['saved', '관심'],
]

// 홈(programs 3절). onCountsChanged: 담기가 저장되면 shell이 달력 메뉴 점을 다시 센다. 주소 표가 넘긴다.
export function Home({ onCountsChanged }: { onCountsChanged?: () => void }) {
  const { profile_ready, items: got } = useLoaderData<typeof homeLoader>()
  // 별로 바꾼 담기 값을 얹은 목록이라 관심 탭 건수·목록이 함께 바뀐다(programs 3-7절).
  const { merge, star } = useSaves(onCountsChanged)
  const items = got.map(merge)
  // 앱의 주소 표에서는 맨 위 주소가 내 정보를 받는다(App.tsx).
  const me = useRouteLoaderData('root') as Me | null | undefined
  const v = useSyncExternalStore(subscribe, () => view)
  // 맨 위 슬라이드의 Board 글(v2-1106 3-5절). 홈 목록과 따로 받고, 받지 못하면 빈 채로 두어 자리를 숨긴다.
  // 제목 옆에서 종류를 고르면 그 종류로 다시 받는다(11-5절). 고르기 칸은 받은 글의 종류를 보이므로, 다시 받지 못하면
  // 칸과 글을 앞의 것 그대로 두고 공통 안내를 띄운다(1차 리뷰). 마지막에 부른 것만 그리고, 홈을 떠나면 그리지 않는다.
  const [picks, setPicks] = useState<{ cat: PickCat; items: BoardPost[] }>({ cat: 'all', items: [] })
  const asked = useRef(0)
  const showPicks = (cat: PickCat, picked: boolean) => {
    const n = ++asked.current
    loadBoardPicks(cat).then(
      (d) => n === asked.current && setPicks({ cat, items: d.items }),
      (e) => {
        if (!(e instanceof ApiError)) throw e
        if (picked && n === asked.current) toastApiError(e)
      },
    )
  }
  const firstPicks = useEffectEvent(() => showPicks('all', false))
  useEffect(() => {
    const ask = asked
    firstPicks()
    return () => {
      ask.current++
    }
  }, [])
  // 마이페이지의 관심 프로그램 칸에서 /?tab=saved로 오면 관심 탭을 고르고 검색어·카테고리를 비운 뒤 주소에서 뗀다(programs 3-3절).
  // tab만 바뀌면 loader를 다시 부르지 않으므로(shell 4-4절 규칙 3) 화면이 주소를 보고, 그리기 전에 바꾼다.
  const [params, setParams] = useSearchParams()
  const savedTab = params.get('tab') === 'saved'
  useLayoutEffect(() => {
    if (!savedTab) return
    setView({ tab: 'saved', query: '', cats: [] })
    setParams(
      (p) => {
        p.delete('tab')
        return p
      },
      { replace: true },
    )
  }, [savedTab, setParams])
  // '맨 위로'(v2 F98): 화면 높이의 80%보다 내리면 보인다. 숨었을 때는 hidden이라 누를 수도 Tab으로 갈 수도 없다
  const [low, setLow] = useState(false)
  useEffect(() => {
    const on = () => setLow(scrollY > innerHeight * 0.8)
    on()
    addEventListener('scroll', on, { passive: true })
    addEventListener('resize', on) // 기준이 창 높이라 높이가 바뀌어도 다시 본다(1차 리뷰, v2는 스크롤만 본다)
    return () => {
      removeEventListener('scroll', on)
      removeEventListener('resize', on)
    }
  }, [])
  const rec = useRef<HTMLDivElement>(null)
  const toTop = () => {
    scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
    rec.current?.focus({ preventScroll: true })
  }
  return (
    <StarContext value={star}>
      <main>
        <div className="home-rec" ref={rec} tabIndex={-1}>
          {me && <BoardPicks items={picks.items} query={v.query} cat={picks.cat} onCat={(c) => showPicks(c, true)} meId={me.id} />}
        </div>
        <HomeSearch query={v.query} id={me?.id} />
        <HomeFilterBar items={items} filter={v} ready={profile_ready} intl={me?.student?.is_intl === true} />
        <div id="home-list" role="tabpanel" aria-labelledby={`home-tab-${v.tab}`}>
          {v.tab === 'ok' && !profile_ready ? (
            // 본인정보 입력 전에는 지원 가능 여부를 알 수 없어 목록 자리에 입력 안내를 둔다(PLAN-559).
            <Locked text="본인정보를 입력하면 추천 정보를 받을 수 있어요!" to="/me" />
          ) : (
            <ProgramGrid
              items={items}
              filter={v}
              more={v.more}
              onMore={() => setView({ more: true })}
              onClearCats={() => setView({ cats: [] })}
              onOpen={() => changeRecent(me?.id, (r) => addRecent(r, v.query))}
            />
          )}
        </div>
        <button type="button" className="top-fab" hidden={!low} onClick={toTop}>
          {BACK}맨 위로
        </button>
        <KakaoShare />
      </main>
    </StarContext>
  )
}

// 검색창과 최근 검색어 창(programs 3-2절). 글자마다 목록·건수가 바뀌고 맨 위 슬라이드가 숨는다.
// 슬라이드가 숨어도 검색칸은 같은 자리에 남아 새로 그려지지 않으므로 한글 조합이 끊기지 않는다.
// id: 사람 번호. 최근 검색어는 사람마다 따로다.
function HomeSearch({ query, id }: { query: string; id: number | undefined }) {
  const input = useRef<HTMLInputElement>(null)
  const recent = useSyncExternalStore(subscribeRecent, () => getRecent(id))
  const setRecent = (f: (r: Recent) => Recent) => changeRecent(id, f)
  // 최근 검색어 창은 검색칸에 초점이 오면 열리고 검색어가 있는 동안 숨는다. 검색어가 비면 '닫기'로 닫았어도 다시 연다.
  // ×·지우기 키·Esc(브라우저가 비운다) 어느 것으로 지워도 onChange를 거친다.
  const [open, setOpen] = useState(false)
  const type = (q: string) => {
    setView({ query: q })
    if (!q) setOpen(true)
  }
  const save = (q: string) => setRecent((r) => addRecent(r, q))
  // 아래는 누른 버튼이 없어지므로 초점을 검색칸에 둔다.
  const clear = () => {
    type('')
    input.current?.focus()
  }
  const pick = (q: string) => {
    setView({ query: q })
    save(q)
    input.current?.focus()
  }
  const remove = (i: number, q: string) => {
    setRecent((r) => ({ ...r, items: r.items.filter((x) => x !== q) }))
    input.current?.focus()
    toast('검색어를 지웠어요', { label: '되돌리기', onClick: () => setRecent((r) => restoreRecent(r, i, q)) })
  }
  // 초점이 와서 다시 열린 것을 닫으려고 초점을 먼저 옮긴다. 다시 열기는 검색칸을 누를 때다(onClick).
  const close = () => {
    input.current?.focus()
    setOpen(false)
  }
  const toggleAuto = () => {
    setRecent((r) => ({ ...r, auto: !r.auto }))
    toast(recent.auto ? '검색어 자동저장을 껐어요' : '검색어 자동저장을 켰어요')
  }
  return (
    <>
      <div className="search">
        <label>
          {SEARCH}
          <input
            ref={input}
            type="search"
            aria-label="프로그램 검색"
            placeholder="프로그램 이름, 부서로 검색"
            autoComplete="off"
            value={query}
            onChange={(e) => type(e.target.value)}
            onFocus={() => setOpen(true)}
            onClick={() => setOpen(true)}
            onKeyDown={(e) => {
              // 한글 조합 중의 Enter는 글자 확정이므로 저장하지 않는다. 저장하면 키보드를 내린다.
              // Safari는 조합을 확정하는 Enter를 조합이 끝난 뒤 keyCode 229로 보낸다.
              if (e.key !== 'Enter' || e.nativeEvent.isComposing || e.keyCode === 229) return
              save(query)
              e.currentTarget.blur()
            }}
          />
        </label>
        {query && (
          <button type="button" className="icon-btn" aria-label="검색어 지우기" onClick={clear}>
            {X}
          </button>
        )}
      </div>
      {open && !query && (
        <div className="recent" role="region" aria-label="최근 검색어">
          {!recent.auto ? (
            <p className="recent-empty">검색어 자동저장 기능이 꺼져 있습니다.</p>
          ) : recent.items.length ? (
            <ul className="recent-list">
              {recent.items.map((q, i) => (
                <li key={q}>
                  <button type="button" className="recent-pick" onClick={() => pick(q)}>
                    {SEARCH}
                    <span>{q}</span>
                  </button>
                  <button type="button" className="icon-btn" aria-label={`${q} 삭제`} onClick={() => remove(i, q)}>
                    {X}
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="recent-empty">최근 검색어 내역이 없습니다.</p>
          )}
          <div className="recent-foot">
            <button type="button" className="text-btn" onClick={toggleAuto}>
              {recent.auto ? '자동저장 끄기' : '자동저장 켜기'}
            </button>
            <button type="button" className="text-btn" onClick={close}>
              닫기
            </button>
          </div>
        </div>
      )}
    </>
  )
}

// 탭·정렬·카테고리 두 줄(programs 3-3절). ready가 거짓(본인정보 입력 전)이면 지원 가능 탭의 건수와,
// 그 탭을 골랐을 때 카테고리 건수를 숨긴다(PLAN-560). 한국어·문화는 유학생에게만 보인다(PLAN-566).
function HomeFilterBar({ items, filter, ready, intl }: { items: ProgramItem[]; filter: Filter; ready: boolean; intl: boolean }) {
  const pills = useRef<HTMLDivElement>(null)
  useDragScroll(pills) // PC 마우스로 끌어 넘긴다
  const { tabCounts, catCounts } = homeList(items, filter)
  const count = (n: number) => (
    <>
      {' '}
      <small>{n}</small>
    </>
  )
  const toggle = (key: string) =>
    setView({ cats: filter.cats.includes(key) ? filter.cats.filter((k) => k !== key) : [...filter.cats, key] })
  // 고른 탭만 Tab 키로 오고 왼쪽·오른쪽 화살표로 옆 탭을 고른다(WAI-ARIA 탭).
  const moveTab = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    const i = (TABS.findIndex(([t]) => t === filter.tab) + step + TABS.length) % TABS.length
    setView({ tab: TABS[i][0] })
    ;(e.currentTarget.children[i] as HTMLElement).focus()
  }
  return (
    <div className="fbar">
      <div className="fscope">
        <div className="ftabs" role="tablist" onKeyDown={moveTab}>
          {TABS.map(([t, name]) => (
            <button
              key={t}
              type="button"
              role="tab"
              id={`home-tab-${t}`}
              className="ftab"
              aria-selected={filter.tab === t}
              aria-controls="home-list"
              tabIndex={filter.tab === t ? 0 : -1}
              onClick={() => setView({ tab: t })}
            >
              {t === 'saved' && STAR}
              {name}
              {(t !== 'ok' || ready) && count(tabCounts[t])}
            </button>
          ))}
        </div>
        <label className="sort">
          <Select className="sort-btn" title="정렬" aria-label="정렬" options={SORTS} value={filter.sort} onChange={(sort) => setView({ sort })} />
          {CHEV}
        </label>
      </div>
      <div className="fcats" ref={pills}>
        {/* 고른 카테고리가 없어도 늘 보인다(v2 F98). 사라지지 않으므로 누른 뒤 초점은 그대로다 */}
        <button type="button" className="fpill reset" onClick={() => setView({ cats: [] })}>
          초기화
        </button>
        {CATEGORIES.filter((c) => c.key !== 'kor' || intl).map((c) => (
          <button key={c.key} type="button" className="fpill" aria-pressed={filter.cats.includes(c.key)} onClick={() => toggle(c.key)}>
            {c.name}
            {(filter.tab !== 'ok' || ready) && count(catCounts[c.key])}
          </button>
        ))}
      </div>
    </div>
  )
}

// 두 칸 격자의 카드 목록과 더보기, 빈 화면(programs 3-4절). more: 더보기를 눌렀는지(홈이 지킨다, DEC-564)
export function ProgramGrid({
  items,
  filter,
  more,
  onMore,
  onClearCats,
  onOpen,
}: {
  items: ProgramItem[]
  filter: Filter
  more: boolean
  onMore: () => void
  onClearCats: () => void
  onOpen?: () => void // 카드를 열 때. 홈은 검색어를 최근 검색어에 저장한다(programs 3-4절).
}) {
  const grid = useRef<HTMLDivElement>(null)
  const status = useRef<HTMLDivElement>(null)
  const { list } = homeList(items, filter)
  const q = filter.query.trim()
  // 검색어가 있는 동안에는 처음부터 모두 보인다(PLAN-571).
  const shown = more || q ? list : list.slice(0, FIRST)

  // 누른 버튼(더보기, 전체 보기)이 없어지므로 초점을 카드로 옮긴다. 더보기는 새로 보인 첫 카드다.
  // 전체 보기 뒤에도 목록이 비면(지원 가능 탭에 지원 가능한 것이 없을 때 등) 새 빈 안내로 옮긴다.
  const showMore = () => {
    flushSync(onMore)
    grid.current?.querySelectorAll<HTMLElement>('.row-hit')[FIRST]?.focus()
  }
  const clearCats = () => {
    flushSync(onClearCats)
    ;(grid.current?.querySelector<HTMLElement>('.row-hit') ?? status.current)?.focus()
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
    <>
      <div className="plist" ref={grid}>
        {shown.map((p) => (
          <NoticeCard key={p.id} item={p} showSaved={filter.tab === 'saved'} onOpen={onOpen} />
        ))}
        {shown.length < list.length && (
          <button type="button" className="list-more" onClick={showMore}>
            프로그램 더보기{CHEV}
          </button>
        )}
      </div>
      {/* 빈 안내는 늘 있는 알림 영역에 넣어, 걸러 보기·검색으로 목록이 비면 화면 읽기가 알린다. */}
      <div className="list-empty" role="status" tabIndex={-1} ref={status}>
        {list.length ? null : empty}
      </div>
    </>
  )
}
