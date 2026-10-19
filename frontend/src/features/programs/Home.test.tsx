import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState, type ReactNode } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ProgramItem } from '../../api/types.ts'
import { Home, homeLoader, ProgramGrid } from './Home.tsx'
import type { Filter } from './list.ts'

// 홈 목록·더보기·빈 화면(front.md F11 ①, programs 3-4절). 오늘은 한국 날짜 2026-10-26이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

// 식별자 1부터 n개. 마감이 하루씩 늦어 마감순이면 식별자 순서다.
const items = (n: number, o: Partial<ProgramItem> = {}): ProgramItem[] =>
  Array.from({ length: n }, (_, i) => ({
    id: i + 1,
    title: `프로그램 ${i + 1}`,
    dept: '학생지원팀',
    category: 'sch',
    summary: null,
    info: null,
    apply_start: null,
    apply_end: `2026-11-${String(i + 1).padStart(2, '0')}`,
    posted_at: null,
    closed: false,
    views: 0,
    saved_count: 0,
    saved: false,
    notify: null,
    verdict: 'ok',
    reason: null,
    ...o,
  }))

const ALL: Filter = { tab: 'all', cats: [], query: '', sort: 'due' }

// 시험 안의 작은 주소 표. 앱의 주소 표에 붙이는 것은 F11 ②다.
function open(element: ReactNode, loader?: () => Promise<unknown>) {
  const router = createMemoryRouter([
    { path: '/', loader, element },
    { path: '/programs/:id', element: <p>상세 화면</p> },
  ])
  return { router, view: render(<RouterProvider router={router} />) }
}

// 카드는 상세로 가는 링크이고 이름은 이름표·D-day·제목이라 제목으로 끝난다.
const card = (no: number) => screen.getByRole('link', { name: new RegExp(`프로그램 ${no}$`) })
const cards = () => screen.queryAllByRole('link', { name: /프로그램 \d+$/ })
const more = () => screen.queryByRole('button', { name: '프로그램 더보기' })
const grid = (list: ProgramItem[], filter: Partial<Filter> = {}) => (
  <ProgramGrid items={list} filter={{ ...ALL, ...filter }} onClearCats={() => {}} />
)

test('홈 loader가 GET /api/programs를 받아 처음 8개를 보이고, 더보기를 누르면 모두 보인다', async () => {
  const fetch = vi.fn(async (_url: string) => Response.json({ profile_ready: true, items: items(10) }))
  vi.stubGlobal('fetch', fetch)
  open(<Home />, homeLoader)
  await screen.findByRole('button', { name: '프로그램 더보기' })
  expect(fetch.mock.calls[0][0]).toBe('/api/programs')
  expect(cards().map((c) => c.textContent?.match(/프로그램 \d+/)?.[0])).toEqual(items(8).map((p) => p.title))
  await userEvent.click(more()!)
  expect(cards()).toHaveLength(10)
  expect(more()).toBeNull()
  // 더보기 버튼이 없어져도 초점을 잃지 않고 새로 보인 첫 카드로 간다.
  expect(document.activeElement).toBe(card(9))
})

test('8개 이하면 더보기가 없다', () => {
  open(grid(items(8)))
  expect(cards()).toHaveLength(8)
  expect(more()).toBeNull()
})

test('검색어가 있으면 처음부터 모두 보이고 더보기가 없다', () => {
  open(grid(items(10), { query: ' 프로그램 ' }))
  expect(cards()).toHaveLength(10)
  expect(more()).toBeNull()
})

// DIFF-281. 바꿨다가 처음 값으로 돌아와도 8개다.
test.each<[string, Partial<Filter>]>([
  ['탭을', { tab: 'saved' }],
  ['카테고리를', { cats: ['job'] }],
  ['정렬을', { sort: 'new' }],
])('더보기를 누른 뒤 %s 바꾸면 다시 8개다', async (_, change) => {
  let setFilter: (f: Filter) => void = () => {}
  function Wrap() {
    const [filter, set] = useState(ALL)
    setFilter = set
    return grid(items(10), filter)
  }
  open(<Wrap />)
  await userEvent.click(more()!)
  act(() => setFilter({ ...ALL, ...change }))
  act(() => setFilter(ALL))
  expect(cards()).toHaveLength(8)
})

// 위에서 먼저 맞는 것 하나(programs 3-4절 '빈 화면·대기 상태', DIFF-270).
test.each<[string, Partial<Filter>, ProgramItem[], string[]]>([
  ['검색어가 있음', { tab: 'saved', cats: ['sch'], query: ' 없는말 ' }, [], ["'없는말' 검색 결과가 없어요", '제목·요약·부서·카테고리 이름으로 찾아보세요']],
  ['관심 탭인데 담은 것이 없음', { tab: 'saved', cats: ['sch'] }, items(2), ['담은 프로그램이 없어요', '프로그램 상세에서 관심 프로그램에 담아 보세요']],
  ['카테고리를 켰음', { tab: 'ok', cats: ['job'] }, items(2), ['선택한 분야에 맞는 프로그램이 없어요', '전체 보기']],
  ['지원 가능 탭', { tab: 'ok' }, items(2, { verdict: 'no' }), ['지금 조건으로 지원 가능한 프로그램이 없어요', '마이페이지에서 비어 있는 내 정보를 채우면 판정되는 프로그램이 늘어요']],
  ['그 밖', {}, [], ['등록된 프로그램이 없어요', '새 공지는 하루 네 번 모아요']],
])('빈 화면: %s', (_, filter, list, lines) => {
  const { view } = open(grid(list, filter))
  const empty = view.container.querySelector('.empty')!
  expect(empty.textContent).toBe(lines.join(''))
  expect(cards()).toHaveLength(0)
})

test("카테고리 빈 화면의 '전체 보기'는 카테고리를 모두 끄고, 사라진 버튼 대신 첫 카드에 초점을 둔다", async () => {
  function Wrap() {
    const [filter, setFilter] = useState<Filter>({ ...ALL, cats: ['job'] })
    return <ProgramGrid items={items(2)} filter={filter} onClearCats={() => setFilter({ ...filter, cats: [] })} />
  }
  open(<Wrap />)
  await userEvent.click(screen.getByRole('button', { name: '전체 보기' }))
  expect(cards()).toHaveLength(2)
  expect(document.activeElement).toBe(card(1))
})

test('카드를 누르면 그 프로그램의 상세로 간다', async () => {
  const { router } = open(grid(items(3)))
  await userEvent.click(card(2))
  expect(router.state.location.pathname).toBe('/programs/2')
  expect(screen.getByText('상세 화면')).toBeTruthy()
})
