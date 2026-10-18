import type { ProgramItem } from '../../api/types.ts'
import { CATEGORIES } from '../../lib/category.ts'
import { daysLeft } from '../../lib/date.ts'

// 홈 목록의 탭·카테고리·검색·정렬·건수를 받은 items로 화면에서 센다(programs 3-2, 3-3절).
export type Tab = 'all' | 'ok' | 'saved'
export type Filter = { tab: Tab; cats: string[]; query: string; sort: 'due' | 'new' | 'popular' }

// 마감이 지났는지는 API의 closed를 쓰고, 화면을 자정 너머 열어 두어 마감일이 지난 것도 지남으로 본다(DDay와 같다, base 7-3 표 2번 줄).
const gone = (p: ProgramItem) => p.closed || (p.apply_end !== null && daysLeft(p.apply_end) < 0)

// 관심 탭은 마감이 지난 담은 것도 넣는다(그래서 검색에서도 찾는다, DIFF-264).
const inTab = (p: ProgramItem, tab: Tab) => (tab === 'saved' ? p.saved : !gone(p) && (tab === 'all' || p.verdict === 'ok'))

const categoryName = (key: string | null) => CATEGORIES.find((c) => c.key === key)?.name

const hits = (p: ProgramItem, q: string) =>
  !q || [p.title, p.summary, p.dept, categoryName(p.category)].some((s) => s?.toLowerCase().includes(q))

const asc = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0)

// 시각이 없는 마감은 그날 끝까지로 보아 같은 날의 시각 있는 마감 뒤에 둔다(DIFF-290). 마감을 모르면 가장 늦다(DIFF-261).
const dueKey = (p: ProgramItem) => (p.apply_end === null ? '9999' : p.apply_end.length === 10 ? `${p.apply_end}T24:00` : p.apply_end)
// 최신순은 시작일, 모르면 게시일. 둘 다 모르면 빈 글이라 늦은 것 먼저일 때 맨 뒤다.
const newKey = (p: ProgramItem) => p.apply_start ?? p.posted_at ?? ''

// 마감이 빠른 것, 같으면 게시일이 늦은 것(모르면 뒤), 그래도 같으면 식별자가 큰(나중에 모은) 것 먼저(DIFF-282)
const byDue = (a: ProgramItem, b: ProgramItem) =>
  asc(dueKey(a), dueKey(b)) || asc(b.posted_at ?? '', a.posted_at ?? '') || b.id - a.id

const SORTS: Record<Filter['sort'], (a: ProgramItem, b: ProgramItem) => number> = {
  due: byDue,
  new: (a, b) => asc(newKey(b), newKey(a)) || byDue(a, b),
  popular: (a, b) => b.views - a.views || byDue(a, b),
}

// 마감이 지난 것(관심 탭에만 있다)은 고른 정렬과 관계없이 맨 뒤이고, 그 안에서는 마감이 늦은 것 먼저다(DIFF-263).
const compare = (sort: Filter['sort']) => (a: ProgramItem, b: ProgramItem) => {
  const [ga, gb] = [gone(a), gone(b)]
  if (ga !== gb) return ga ? 1 : -1
  return ga ? asc(dueKey(b), dueKey(a)) || byDue(a, b) : SORTS[sort](a, b)
}

export function homeList(items: ProgramItem[], f: Filter) {
  const q = f.query.trim().toLowerCase()
  const found = items.filter((p) => hits(p, q))
  const inCats = (p: ProgramItem) => f.cats.length === 0 || (p.category !== null && f.cats.includes(p.category))
  const inThisTab = found.filter((p) => inTab(p, f.tab))
  const tabCount = (tab: Tab) => found.filter((p) => inTab(p, tab) && inCats(p)).length
  return {
    list: inThisTab.filter(inCats).sort(compare(f.sort)),
    // 탭 건수는 켠 카테고리와 검색어 안에서, 카테고리 건수는 고른 탭과 검색어 안에서 센다.
    tabCounts: { all: tabCount('all'), ok: tabCount('ok'), saved: tabCount('saved') },
    catCounts: Object.fromEntries(CATEGORIES.map((c) => [c.key, inThisTab.filter((p) => p.category === c.key).length])),
  }
}
