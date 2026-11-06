import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState, type ReactNode } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { BoardPost, ProgramItem } from '../../api/types.ts'
import { optionLabels, pickOption, shown } from '../../components/selectTestUtils.ts'
import { Toaster } from '../../components/Toast.tsx'
import { clearHomeCats, Home, homeLoader, ProgramGrid, resetHomeView } from './Home.tsx'
import type { Filter } from './list.ts'
import { clearRecentSearches } from './recent.ts'

// 홈 목록·빈 화면(front.md F11 ①, programs 3-4절). 오늘은 한국 날짜 2026-10-26이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
  resetHomeView()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  clearRecentSearches()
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
    until_filled: false,
    posted_at: null,
    closed: false,
    views: 0,
    saved_count: 0,
    saved: false,
    notify: null,
    verdict: 'ok',
    reason: null,
    needs_original: false,
    original_blocked: false,
    check_conds: [],
    ...o,
  }))

const ALL: Filter = { tab: 'all', cats: [], query: '', sort: 'due' }

// 시험 안의 작은 주소 표. 앱의 주소 표(App.tsx)에 붙인 홈은 App.test.tsx가 본다.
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
const grid = (list: ProgramItem[], filter: Partial<Filter> = {}) => (
  <ProgramGrid items={list} filter={{ ...ALL, ...filter }} onClearCats={() => {}} />
)

// 앱의 주소 표처럼 맨 위 주소(내 정보, F7)가 홈·상세·마이페이지를 감싼다. ready: profile_ready, intl: 유학생
// picks: 맨 위 슬라이드의 Board 글(GET /api/board/picks). 주소마다 다르게 주려면 주소를 받는 함수다.
function openHome(
  list: ProgramItem[],
  { ready = true, intl = false, at = '/', picks = [] as BoardPost[] | ((url: string) => BoardPost[]) } = {},
) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      Response.json(
        String(url).includes('/board/picks')
          ? { items: typeof picks === 'function' ? picks(String(url)) : picks }
          : { profile_ready: ready, items: list },
      ),
    ),
  )
  const router = createMemoryRouter(
    [
      {
        id: 'root',
        path: '/',
        loader: () => ({ id: 7, student: { is_intl: intl } }),
        children: [
          // shell 4-4절 규칙 3처럼 경로가 같으면(물음 칸 tab만 바뀌면) 다시 받지 않는다.
          { index: true, loader: homeLoader, shouldRevalidate: ({ currentUrl, nextUrl }) => currentUrl.pathname !== nextUrl.pathname, element: <Home /> },
          { path: 'programs/:id', element: <p>상세 화면</p> },
          { path: 'me', element: <p>마이페이지</p> },
        ],
      },
    ],
    { initialEntries: [at] },
  )
  render(<RouterProvider router={router} />)
  return router
}

// 탭과 카테고리 알약은 이름 뒤에 건수가 붙는다(입력 전에는 붙지 않기도 한다).
const tab = (name: string) => screen.getByRole('tab', { name: new RegExp(`^${name}( \\d+)?$`) })
const pill = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name}( \\d+)?$`) })
const sort = () => screen.getByRole('combobox', { name: '정렬' })
const tabNames = () => screen.getAllByRole('tab').map((t) => t.textContent)
const titles = () => cards().map((c) => c.textContent?.match(/프로그램 \d+/)?.[0])

test('홈 loader가 GET /api/programs를 받아 처음부터 모두 보이고 더보기가 없다(v2 #444)', async () => {
  const fetch = vi.fn(async (url: string) =>
    Response.json(url.includes('/board/picks') ? { items: [] } : { profile_ready: true, items: items(10) }),
  )
  vi.stubGlobal('fetch', fetch)
  open(<Home />, homeLoader)
  await screen.findByRole('tablist')
  expect(fetch.mock.calls[0][0]).toBe('/api/programs')
  expect(cards().map((c) => c.textContent?.match(/프로그램 \d+/)?.[0])).toEqual(items(10).map((p) => p.title))
  expect(screen.queryByRole('button', { name: '프로그램 더보기' })).toBeNull()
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

// 빈 안내는 늘 있는 알림 영역에 들어가 걸러 보기로 0이 되면 화면 읽기가 알린다(F11 남은 것).
test('빈 안내는 알림 영역에 들어간다', () => {
  open(grid(items(2), { cats: ['job'] }))
  expect(screen.getByRole('status').textContent).toBe('선택한 분야에 맞는 프로그램이 없어요전체 보기')
})

test('목록이 있으면 알림 영역은 비어 있다', () => {
  open(grid(items(2)))
  expect(screen.getByRole('status').textContent).toBe('')
})

test("'전체 보기' 뒤에도 목록이 비면 초점을 빈 안내에 둔다", async () => {
  function Wrap() {
    const [filter, setFilter] = useState<Filter>({ ...ALL, tab: 'ok', cats: ['job'] })
    return (
      <ProgramGrid items={items(2, { verdict: 'no' })} filter={filter} onClearCats={() => setFilter({ ...filter, cats: [] })} />
    )
  }
  open(<Wrap />)
  await userEvent.click(screen.getByRole('button', { name: '전체 보기' }))
  expect(screen.getByRole('status').textContent).toContain('지금 조건으로 지원 가능한 프로그램이 없어요')
  expect(document.activeElement).toBe(screen.getByRole('status'))
})

// 탭·정렬·카테고리 줄(front.md F12, programs 3-3절). 1~3 장학(1은 담음), 4 취업·인턴, 5 취업·인턴 지원 불가. 조회 수는 식별자 순
const FIVE = items(5).map((p, i): ProgramItem => ({ ...p, category: i < 3 ? 'sch' : 'job', verdict: i === 4 ? 'no' : 'ok', saved: i === 0, views: i }))

test('탭은 건수와 함께 보이고 처음은 전체·마감순이다. 카테고리를 켜면 탭 건수가, 탭을 고르면 카테고리 건수가 따른다', async () => {
  openHome(FIVE)
  await screen.findByRole('tablist')
  expect(tabNames()).toEqual(['전체 5', '지원 가능 4', '관심 1'])
  expect(tab('전체').getAttribute('aria-selected')).toBe('true')
  expect(shown(sort())).toBe('마감순')
  expect(await optionLabels(userEvent, sort())).toEqual(['마감순', '최신순', '인기순'])
  // 한국어·문화는 유학생에게만 보인다.
  expect(screen.queryByRole('button', { name: /^한국어·문화/ })).toBeNull()
  expect(pill('장학').textContent).toBe('장학 3')
  // 초기화는 고른 카테고리가 없어도 맨 앞에 늘 있고, 그때 누르면 그대로다(v2 F98)
  await userEvent.click(screen.getByRole('button', { name: '초기화' }))
  expect(tabNames()).toEqual(['전체 5', '지원 가능 4', '관심 1'])

  await userEvent.click(pill('취업·인턴'))
  expect(pill('취업·인턴').getAttribute('aria-pressed')).toBe('true')
  expect(tabNames()).toEqual(['전체 2', '지원 가능 1', '관심 0'])
  expect(cards()).toHaveLength(2)

  await userEvent.click(tab('지원 가능'))
  expect(tab('지원 가능').getAttribute('aria-selected')).toBe('true')
  expect([pill('장학').textContent, pill('취업·인턴').textContent]).toEqual(['장학 3', '취업·인턴 1'])

  // 누르면 모두 끄고, 버튼이 사라지지 않으므로 초점은 초기화에 남는다(v2 F98).
  await userEvent.click(screen.getByRole('button', { name: '초기화' }))
  expect(pill('취업·인턴').getAttribute('aria-pressed')).toBe('false')
  expect(document.activeElement).toBe(screen.getByRole('button', { name: '초기화' }))
})

test('홈을 화면 높이의 80%보다 내리면 맨 위로가 보이고, 누르면 맨 위로 올라가 초점이 맨 위 슬라이드 자리로 간다', async () => {
  const scrollTo = vi.fn()
  vi.stubGlobal('scrollTo', scrollTo)
  vi.stubGlobal('innerHeight', 1000)
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: q === '(prefers-reduced-motion: reduce)' }))
  const scroll = (y: number) => {
    vi.stubGlobal('scrollY', y)
    fireEvent.scroll(window)
  }
  openHome(FIVE)
  await screen.findByRole('tablist')
  // 위에 있을 때는 숨어 있어 누를 수도 Tab으로 갈 수도 없다
  const top = () => screen.queryByRole('button', { name: '맨 위로' })
  expect(top()).toBeNull()
  scroll(800)
  expect(top()).toBeNull()
  scroll(801)
  await userEvent.click(top()!)
  // 움직임 줄이기 설정이면 바로 올라간다
  expect(scrollTo).toHaveBeenCalledWith({ top: 0, behavior: 'auto' })
  expect(document.activeElement?.className).toBe('home-rec')
  scroll(0)
  expect(top()).toBeNull()
  // 창 높이가 바뀌어도 기준을 다시 본다(1차 리뷰). 700은 1000의 80% 아래지만 800의 80%(640) 위다
  scroll(700)
  expect(top()).toBeNull()
  vi.stubGlobal('innerHeight', 800)
  fireEvent(window, new Event('resize'))
  expect(top()).not.toBeNull()
})

test('정렬을 바꾸면 그 순서로 보인다', async () => {
  openHome(FIVE)
  await screen.findByRole('tablist')
  await pickOption(userEvent, sort(), '인기순')
  expect(titles()).toEqual(['프로그램 5', '프로그램 4', '프로그램 3', '프로그램 2', '프로그램 1'])
})

test('탭은 왼쪽·오른쪽 화살표로 옮겨 고른다', async () => {
  openHome(FIVE)
  await userEvent.click(await screen.findByRole('tab', { name: '전체 5' }))
  await userEvent.keyboard('{ArrowRight}')
  expect(document.activeElement).toBe(tab('지원 가능'))
  expect(tab('지원 가능').getAttribute('aria-selected')).toBe('true')
  await userEvent.keyboard('{ArrowLeft}{ArrowLeft}')
  expect(document.activeElement).toBe(tab('관심'))
  expect(titles()).toEqual(['프로그램 1'])
})

test('유학생에게는 한국어·문화 알약이 보인다', async () => {
  openHome(FIVE, { intl: true })
  expect((await screen.findByRole('button', { name: /^한국어·문화/ })).textContent).toBe('한국어·문화 0')
})

test('본인정보 입력 전이면 지원 가능 탭 건수를 숨기고, 그 탭에서는 카테고리 건수 대신 목록 자리에 입력 안내를 두며 누르면 /me로 간다', async () => {
  const router = openHome(FIVE, { ready: false })
  await screen.findByRole('tablist')
  expect(tabNames()).toEqual(['전체 5', '지원 가능', '관심 1'])
  expect(pill('장학').textContent).toBe('장학 3')
  await userEvent.click(tab('지원 가능'))
  expect(pill('장학').textContent).toBe('장학')
  expect(cards()).toHaveLength(0)
  await userEvent.click(within(screen.getByRole('tabpanel')).getByRole('link', { name: '본인정보를 입력하면 추천 정보를 받을 수 있어요!' }))
  expect(router.state.location.pathname).toBe('/me')
})

test('상세에 다녀오면 탭·카테고리·정렬을 지킨다(DEC-564)', async () => {
  const router = openHome(items(12, { saved: true }))
  await screen.findByRole('tablist')
  await pickOption(userEvent, sort(), '인기순')
  await userEvent.click(tab('관심'))
  await userEvent.click(pill('장학'))
  await userEvent.click(card(12))
  await screen.findByText('상세 화면')
  await act(() => router.navigate(-1))
  await screen.findByRole('tablist')
  expect(shown(sort())).toBe('인기순')
  expect(tab('관심').getAttribute('aria-selected')).toBe('true')
  expect(pill('장학').getAttribute('aria-pressed')).toBe('true')
  expect(cards()).toHaveLength(12)
})

test('/?tab=saved로 오면 관심 탭을 고르고 카테고리를 비운 뒤 주소에서 뗀다', async () => {
  const router = openHome(FIVE)
  await userEvent.click(await screen.findByRole('button', { name: '취업·인턴 2' }))
  await act(() => router.navigate('/?tab=saved'))
  // 받은 목록으로 탭만 바꿔 그리고 다시 받지 않는다(shell 4-4절 규칙 3). 슬라이드 글(/api/board/picks)은 따로 센다.
  expect(vi.mocked(fetch).mock.calls.filter(([url]) => url === '/api/programs')).toHaveLength(1)
  expect(router.state.location.search).toBe('')
  expect(tab('관심').getAttribute('aria-selected')).toBe('true')
  expect(pill('취업·인턴').getAttribute('aria-pressed')).toBe('false')
})

// 마이페이지의 관심 프로그램 칸에서 오는 길(shell 4-7절). 홈이 새로 그려질 때도 주소를 보고 바꾼다.
test('마이페이지에서 /?tab=saved로 오면 관심 탭을 고르고 주소에서 뗀다', async () => {
  const router = openHome(FIVE, { at: '/me' })
  await screen.findByText('마이페이지')
  await act(() => router.navigate('/?tab=saved'))
  await waitFor(() => expect(router.state.location.search).toBe(''))
  expect(tab('관심').getAttribute('aria-selected')).toBe('true')
})

test('clearHomeCats()는 홈 카테고리를 모두 끈다(신분이 바뀌면 F35가 부른다)', async () => {
  openHome(FIVE)
  await userEvent.click(await screen.findByRole('button', { name: '장학 3' }))
  act(() => clearHomeCats())
  expect(pill('장학').getAttribute('aria-pressed')).toBe('false')
})

// 맨 위 슬라이드의 글 하나(front.md F80, v2-1106 3-5절)
const PICK: BoardPost = {
  id: 1, cat: 'event', sub: '홈커밍', target: null, title: '경영정보학부 홈커밍데이', schedule: '11/6(목) 18:00', due: '2026-11-06',
  host: '경영정보학부 학생회', author: null, body: '', created_at: '2026-10-25T10:00:00+09:00', reactions: 42, reacted: false, mine: false,
  request: null,
}
const PICKS = 'Konnect Board'

test("홈 맨 위에 GET /api/board/picks로 받은 'Konnect Board' 슬라이드가 있고, 맞춤 추천은 없다(F80)", async () => {
  openHome(FIVE, { picks: [PICK] })
  const slide = await screen.findByRole('region', { name: PICKS })
  expect(within(slide).getByRole('link').getAttribute('href')).toBe('/board/1')
  expect(vi.mocked(fetch).mock.calls.map(([url]) => String(url))).toContain('/api/board/picks')
  expect(screen.queryByText('맞춤 추천')).toBeNull()
  expect(screen.queryByText('관심 분야를 고르면 맞는 프로그램을 추천해 드려요')).toBeNull()
})

test('본인정보 입력 전이어도 슬라이드는 같고 맨 위에 입력 안내가 없다', async () => {
  openHome(FIVE, { ready: false, picks: [PICK] })
  expect(await screen.findByRole('region', { name: PICKS })).toBeTruthy()
  // 목록 자리의 입력 안내(지원 가능 탭)만 남고 맨 위 자리에는 없다
  expect(screen.queryByRole('link', { name: '본인정보를 입력하면 추천 정보를 받을 수 있어요!' })).toBeNull()
})

test('슬라이드 글을 받지 못하거나 비면 자리를 숨기고 목록은 그대로다', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      String(url).includes('/board/picks')
        ? Response.json({ code: 'server' }, { status: 500 })
        : Response.json({ profile_ready: true, items: FIVE }),
    ),
  )
  const router = createMemoryRouter([
    { id: 'root', path: '/', loader: () => ({ id: 7, student: { is_intl: false } }), children: [{ index: true, loader: homeLoader, element: <Home /> }] },
  ])
  render(<RouterProvider router={router} />)
  await screen.findByRole('tablist')
  await waitFor(() => expect(vi.mocked(fetch).mock.calls.map(([url]) => String(url))).toContain('/api/board/picks'))
  expect(screen.queryByRole('region', { name: PICKS })).toBeNull()
  expect(cards()).toHaveLength(5)
})

test("슬라이드의 '보드 고르기'로 행사·채용을 고르면 GET /api/board/picks?cat=으로 다시 받아 그 글을 보인다(F92)", async () => {
  const JOB_PICK: BoardPost = { ...PICK, id: 6, cat: 'job', sub: '인턴', target: 'student', title: '서비스 기획 인턴', due: null }
  openHome(FIVE, { picks: (u) => (u.endsWith('cat=job') ? [JOB_PICK] : u.endsWith('cat=event') ? [PICK] : [PICK, JOB_PICK]) })
  const slide = await screen.findByRole('region', { name: PICKS })
  await waitFor(() => expect(within(slide).getAllByRole('link')).toHaveLength(2))
  await pickOption(userEvent, screen.getByRole('combobox', { name: '보드 고르기, 전체 보드' }), '채용')
  await waitFor(() => expect(within(slide).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/board/6']))
  expect(screen.getByRole('combobox', { name: '보드 고르기, 채용' })).toBeTruthy()
  const urls = vi.mocked(fetch).mock.calls.map(([url]) => String(url))
  expect(urls).toContain('/api/board/picks')
  expect(urls).toContain('/api/board/picks?cat=job')
})

// 1차 리뷰(F92): 고른 종류를 받지 못하면 고르기 칸과 카드가 어긋나지 않게 앞의 종류·글을 그대로 두고 알린다.
test("'보드 고르기'로 고른 종류를 받지 못하면 칸과 글은 앞의 것 그대로이고 연결 안내를 띄운다", async () => {
  openHome(FIVE, { picks: [PICK] })
  render(<Toaster />)
  const slide = await screen.findByRole('region', { name: PICKS })
  await waitFor(() => expect(within(slide).getAllByRole('link')).toHaveLength(1))
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ code: 'server' }, { status: 500 })))
  await pickOption(userEvent, screen.getByRole('combobox', { name: '보드 고르기, 전체 보드' }), '채용')
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  expect(screen.getByRole('combobox', { name: '보드 고르기, 전체 보드' })).toBeTruthy()
  expect(within(slide).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/board/1'])
})

// 검색창(front.md F23 ①, programs 3-2절)
const search = () => screen.getByRole<HTMLInputElement>('searchbox', { name: '프로그램 검색' })
const clear = () => screen.queryByRole('button', { name: '검색어 지우기' })

test('검색창은 늘 보이고, 글자를 칠 때마다 목록과 탭·카테고리 건수가 바뀌며 슬라이드를 숨긴다', async () => {
  openHome(FIVE, { picks: [PICK] })
  await screen.findByRole('region', { name: PICKS })
  await userEvent.type(search(), '프')
  expect(cards()).toHaveLength(5)
  expect(screen.queryByRole('region', { name: PICKS })).toBeNull()
  await userEvent.type(search(), '로그램 1')
  expect(titles()).toEqual(['프로그램 1'])
  expect(tabNames()).toEqual(['전체 1', '지원 가능 1', '관심 1'])
  expect(pill('장학').textContent).toBe('장학 1')
  expect(pill('취업·인턴').textContent).toBe('취업·인턴 0')
})

test('×는 검색어가 있을 때만 있고, 누르면 검색어를 지우고 검색칸에 초점을 둔다', async () => {
  openHome(FIVE)
  await screen.findByRole('tablist')
  expect(clear()).toBeNull()
  await userEvent.type(search(), '없는말')
  expect(cards()).toHaveLength(0)
  await userEvent.click(clear()!)
  expect(search().value).toBe('')
  expect(document.activeElement).toBe(search())
  expect(clear()).toBeNull()
  expect(cards()).toHaveLength(5)
})

// 첫 글자에 슬라이드가 숨어도 검색칸은 그대로 남아 한글 조합이 끊기지 않는다(programs 3-1절 (제안)).
test('한글을 조합하는 동안 검색칸이 새로 그려지지 않고 초점과 글자를 지킨다', async () => {
  openHome(FIVE, { picks: [PICK] })
  await screen.findByRole('region', { name: PICKS })
  const box = search()
  box.focus()
  fireEvent.compositionStart(box)
  fireEvent.change(box, { target: { value: '프' } })
  fireEvent.change(box, { target: { value: '프ㄹ' } })
  fireEvent.compositionEnd(box)
  expect(screen.queryByRole('region', { name: PICKS })).toBeNull()
  expect(search()).toBe(box)
  expect(document.activeElement).toBe(box)
  expect(box.value).toBe('프ㄹ')
})

test('상세에 다녀오면 검색어를 지킨다(DEC-564)', async () => {
  const router = openHome(FIVE)
  await screen.findByRole('tablist')
  await userEvent.type(search(), '프로그램 2')
  await userEvent.click(card(2))
  await screen.findByText('상세 화면')
  await act(() => router.navigate(-1))
  await screen.findByRole('tablist')
  expect(search().value).toBe('프로그램 2')
  expect(titles()).toEqual(['프로그램 2'])
})

// 최근 검색어 창과 저장(front.md F23 ②, programs 3-2절). 사람 번호는 7이다.
const KEY = 'konnect:recent:7'
const recentBox = () => screen.queryByRole('region', { name: '최근 검색어' })
const words = () => within(recentBox()!).queryAllByRole('listitem').map((li) => li.textContent)
const stored = () => JSON.parse(localStorage.getItem(KEY)!)
const button = (name: string) => screen.getByRole('button', { name })

test('검색칸에 초점이 오고 검색어가 비었을 때 열리고, 치면 닫히며 어떻게 지워도 다시 열린다', async () => {
  openHome(FIVE)
  await screen.findByRole('tablist')
  expect(recentBox()).toBeNull()
  await userEvent.click(search())
  expect(recentBox()!.textContent).toContain('최근 검색어 내역이 없습니다.')
  await userEvent.type(search(), '프')
  expect(recentBox()).toBeNull()
  // Esc는 브라우저가 검색칸을 비우고 input 이벤트만 낸다(×를 거치지 않는다).
  fireEvent.change(search(), { target: { value: '' } })
  expect(recentBox()).not.toBeNull()

  // '닫기'는 창만 닫고, 사라진 버튼 대신 검색칸에 초점을 둔다. 검색칸을 다시 누르면 열린다.
  await userEvent.click(button('닫기'))
  expect(recentBox()).toBeNull()
  expect(document.activeElement).toBe(search())
  await userEvent.click(search())
  expect(recentBox()).not.toBeNull()

  // 닫은 뒤 치고 ×로 지워도 열린다.
  await userEvent.click(button('닫기'))
  await userEvent.type(search(), '프')
  await userEvent.click(clear()!)
  expect(recentBox()).not.toBeNull()
})

test('Enter(한글 조합 중의 Enter는 빼고)를 누르면 저장하고 키보드를 내리며, 검색어를 누르면 그 검색어로 검색하고 저장한 뒤 창을 닫는다', async () => {
  openHome(FIVE)
  await screen.findByRole('tablist')
  await userEvent.type(search(), ' 프로그램 2 ')
  fireEvent.keyDown(search(), { key: 'Enter', isComposing: true })
  // Safari는 조합을 확정하는 Enter를 조합이 끝난 뒤 keyCode 229로 보낸다.
  fireEvent.keyDown(search(), { key: 'Enter', keyCode: 229 })
  // 홈이 뜨기만 해서는 기기에 적지 않는다.
  expect(localStorage.getItem(KEY)).toBeNull()
  await userEvent.keyboard('{Enter}')
  expect(stored().items).toEqual(['프로그램 2'])
  expect(document.activeElement).not.toBe(search())
  await userEvent.clear(search())
  await userEvent.type(search(), '프로그램 3{Enter}')
  await userEvent.clear(search())
  expect(words()).toEqual(['프로그램 3', '프로그램 2'])

  await userEvent.click(within(recentBox()!).getByRole('button', { name: '프로그램 2' }))
  expect(search().value).toBe('프로그램 2')
  expect(titles()).toEqual(['프로그램 2'])
  expect(recentBox()).toBeNull()
  expect(stored().items).toEqual(['프로그램 2', '프로그램 3'])
  expect(document.activeElement).toBe(search())
})

test('검색어가 있는 동안 카드를 열면(가운데 클릭도) 저장한다', async () => {
  openHome(FIVE)
  await screen.findByRole('tablist')
  await userEvent.type(search(), '프로그램')
  fireEvent(card(1), new MouseEvent('auxclick', { bubbles: true, button: 1 }))
  expect(stored().items).toEqual(['프로그램'])
  await userEvent.clear(search())
  await userEvent.type(search(), '프로그램 3')
  await userEvent.click(card(3))
  await screen.findByText('상세 화면')
  expect(stored().items).toEqual(['프로그램 3', '프로그램'])
})

test("줄을 지우면 토스트와 '되돌리기'이고, 되돌리면 같은 자리에 되살린다", async () => {
  localStorage.setItem(KEY, JSON.stringify({ auto: true, items: ['가', '나', '다'] }))
  openHome(FIVE)
  render(<Toaster />)
  await screen.findByRole('tablist')
  await userEvent.click(search())
  expect(words()).toEqual(['가', '나', '다'])
  await userEvent.click(button('나 삭제'))
  expect(words()).toEqual(['가', '다'])
  expect(stored().items).toEqual(['가', '다'])
  // 누른 ×가 없어지므로 초점을 검색칸에 둔다.
  expect(document.activeElement).toBe(search())
  expect(screen.getByText(/^검색어를 지웠어요/)).toBeTruthy()
  await userEvent.click(button('되돌리기'))
  expect(words()).toEqual(['가', '나', '다'])
  expect(stored().items).toEqual(['가', '나', '다'])
})

test("줄을 지우고 다른 화면으로 가도 '되돌리기'로 되살린다", async () => {
  localStorage.setItem(KEY, JSON.stringify({ auto: true, items: ['가', '나'] }))
  const router = openHome(FIVE)
  render(<Toaster />)
  await screen.findByRole('tablist')
  await userEvent.click(search())
  await userEvent.click(button('가 삭제'))
  await userEvent.click(card(1))
  await screen.findByText('상세 화면')
  await userEvent.click(button('되돌리기'))
  expect(stored().items).toEqual(['가', '나'])
  await act(() => router.navigate(-1))
  await screen.findByRole('tablist')
  await userEvent.click(search())
  expect(words()).toEqual(['가', '나'])
})

test('자동저장을 끄면 토스트와 꺼짐 안내이고 저장하지 않으며, 켜면 다시 저장한다', async () => {
  openHome(FIVE)
  render(<Toaster />)
  await screen.findByRole('tablist')
  await userEvent.click(search())
  await userEvent.click(button('자동저장 끄기'))
  expect(screen.getByText('검색어 자동저장을 껐어요')).toBeTruthy()
  expect(recentBox()!.textContent).toContain('검색어 자동저장 기능이 꺼져 있습니다.')
  expect(stored()).toEqual({ auto: false, items: [] })
  await userEvent.type(search(), '프로그램{Enter}')
  expect(stored().items).toEqual([])

  await userEvent.clear(search())
  await userEvent.click(button('자동저장 켜기'))
  expect(screen.getByText('검색어 자동저장을 켰어요')).toBeTruthy()
  expect(recentBox()!.textContent).toContain('최근 검색어 내역이 없습니다.')
  await userEvent.type(search(), '프로그램{Enter}')
  expect(stored()).toEqual({ auto: true, items: ['프로그램'] })
})

test('localStorage가 막혀도 화면은 돌고, 지금 화면에서는 저장한 검색어가 보인다', async () => {
  vi.stubGlobal('localStorage', undefined)
  openHome(FIVE)
  await screen.findByRole('tablist')
  await userEvent.type(search(), '프로그램{Enter}')
  await userEvent.clear(search())
  expect(words()).toEqual(['프로그램'])
})

// 저장한 Board 글은 ★관심 탭 맨 위에만 있고 검색 중에는 없다(시안 v2 listCardHtml). 탭 숫자는 찜한 프로그램만 센다.
test('저장한 Board 글은 관심 탭에서 검색어가 없을 때만 보이고 탭 숫자에 들지 않는다', async () => {
  localStorage.setItem('konnect:rec-saved:7', JSON.stringify([70]))
  openHome(items(2, { saved: true }))
  await screen.findByRole('tablist')
  vi.stubGlobal(
    'fetch',
    vi.fn(async () =>
      Response.json({ id: 70, cat: 'event', sub: '홈커밍', title: '저장한 글', schedule: null, created_at: '2026-10-20T10:00:00+09:00' }),
    ),
  )
  expect(screen.queryByRole('region', { name: '저장한 Board 글' })).toBeNull()
  await userEvent.click(tab('관심'))
  expect(tab('관심').textContent).toBe('관심 2')
  expect(await screen.findByText('저장한 글')).toBeTruthy()
  await userEvent.type(screen.getByRole('searchbox'), '프로그램')
  expect(screen.queryByRole('region', { name: '저장한 Board 글' })).toBeNull()
})

// 저장한 Board 글 칸과 아래 프로그램 카드를 제목으로 나눈다(시안 v2 favBoardHtml). '공지'가 아니라 앱이 쓰는 '프로그램'이다.
test('저장한 Board 글이 없으면 관심 프로그램 제목이 붙지 않는다', async () => {
  localStorage.setItem('konnect:rec-saved:7', '[]') // 앞 시험에서 저장한 글이 남지 않게 한다
  openHome(items(2, { saved: true }))
  await screen.findByRole('tablist')
  await userEvent.click(tab('관심'))
  expect(screen.queryByRole('heading', { name: /관심 프로그램/ })).toBeNull()
})

test('저장한 Board 글이 있으면 아래 카드 위에 관심 프로그램 제목이 붙는다', async () => {
  localStorage.setItem('konnect:rec-saved:7', JSON.stringify([70]))
  openHome(items(2, { saved: true }))
  await screen.findByRole('tablist')
  vi.stubGlobal(
    'fetch',
    vi.fn(async () =>
      Response.json({ id: 70, cat: 'event', sub: '홈커밍', title: '저장한 글', schedule: null, created_at: '2026-10-20T10:00:00+09:00' }),
    ),
  )
  await userEvent.click(tab('관심'))
  await screen.findByRole('region', { name: '저장한 Board 글' })
  expect(screen.getByRole('heading', { name: '관심 프로그램2' })).toBeTruthy()
})

test('저장한 Board 글을 모두 취소해 칸이 없어지면 초점이 관심 탭으로 간다', async () => {
  localStorage.setItem('konnect:rec-saved:7', JSON.stringify([70]))
  openHome(items(2, { saved: true }))
  await screen.findByRole('tablist')
  vi.stubGlobal(
    'fetch',
    vi.fn(async () =>
      Response.json({ id: 70, cat: 'event', sub: '홈커밍', title: '저장한 글', schedule: null, created_at: '2026-10-20T10:00:00+09:00' }),
    ),
  )
  await userEvent.click(tab('관심'))
  await userEvent.click(await screen.findByRole('button', { name: '저장한 글 저장 취소' }))
  expect(screen.queryByRole('region', { name: '저장한 Board 글' })).toBeNull()
  expect(document.activeElement).toBe(tab('관심'))
})
