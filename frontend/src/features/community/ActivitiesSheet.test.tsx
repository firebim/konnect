import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { SAVE_FAILED } from '../../api/errors.ts'
import { Toaster } from '../../components/Toast.tsx'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { ActivitiesSheet, useActivitiesSheet } from './ActivitiesSheet.tsx'

// 참여한 활동 추가 창(front.md F57 ②, community 3-14절, 6절 activities, programs 6-9절 pick).
afterEach(() => vi.unstubAllGlobals())

type Answer = { status?: number; body?: unknown; hold?: Promise<void> }
type Call = { method: string; path: string; q: string | null; category: string | null; body?: unknown }

const PICKS = [
  { id: 30122, title: '2026 하계 해외 단기 연수 참가자 모집', category: 'intl', dept: '국제교류팀', posted_at: '2026-09-02' },
  { id: 41520, title: '데이터 분석 공모전', category: 'club', dept: '경영대학', posted_at: '2026-09-01' },
  { id: 41521, title: '학과 안내 모임', category: null, dept: '경영정보학부', posted_at: null },
]
const program = (i: number) => {
  const { posted_at: _, ...p } = PICKS[i]
  return p
}
// 30122는 직접 고른 것, 41533은 리뷰·질문으로 들어온 것이다.
const ACTIVITIES = {
  items: [
    { program: program(0), picked: true, auto: false },
    { program: { id: 41533, title: '겨울방학 IT 기업 현장실습생 모집', category: 'job', dept: '경영대학' }, picked: false, auto: true },
  ],
}
const FAILED = { status: 500, body: { detail: { code: 'internal' } } }
const ME_ID = 1024

// 가짜 서버: 전에 고른 것은 mine을 차례로(마지막 것은 계속), 목록은 picks(부른 값)로, 저장은 put을 준다. 부른 것은 calls에 남는다.
// picks는 기본으로 q가 제목·부서에 들어 있고 category가 맞는 줄을 준다.
function setup({
  intl = false,
  mine = [{ body: ACTIVITIES }],
  picks = (c: Call): Answer => ({
    body: { items: PICKS.filter((p) => (!c.category || p.category === c.category) && (!c.q || [p.title, p.dept].some((t) => t.includes(c.q!)))) },
  }),
  put = { body: ACTIVITIES },
}: { intl?: boolean; mine?: Answer[]; picks?: (c: Call) => Answer; put?: Answer } = {}) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit) => {
      const u = new URL(url, 'http://test')
      const call = {
        method: init.method!,
        path: u.pathname,
        q: u.searchParams.get('q'),
        category: u.searchParams.get('category'),
        body: init.body && JSON.parse(init.body as string),
      }
      calls.push(call)
      const a = call.method === 'PUT' ? put : call.path === '/api/me/activities' ? (mine.length > 1 ? mine.shift()! : mine[0]) : picks(call)
      await a.hold
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const onSaved = vi.fn()
  let setMeId!: (id: number) => void
  function Screen() {
    const open = useActivitiesSheet()
    const [meId, set] = useState(ME_ID)
    setMeId = set
    return (
      <main>
        <button onClick={() => open()}>참여했던 활동 추가하기</button>
        <ActivitiesSheet intl={intl} meId={meId} onSaved={onSaved} />
      </main>
    )
  }
  const router = createMemoryRouter([{ path: '/', element: <Screen /> }])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  const user = userEvent.setup()
  return {
    calls,
    user,
    onSaved,
    picks: () => calls.filter((c) => c.path === '/api/programs/pick'),
    puts: () => calls.filter((c) => c.method === 'PUT'),
    // 다른 탭에서 계정이 바뀐 뒤 맨 위 loader가 내 정보를 다시 받은 것처럼 화면의 meId만 바꾼다.
    changeMe: (id: number) => act(() => setMeId(id)),
    open: async () => {
      await user.click(screen.getByRole('button', { name: '참여했던 활동 추가하기' }))
      return within(await screen.findByRole('dialog', { name: '참여했던 활동' }))
    },
    closed: () => waitFor(() => expect(screen.queryByRole('dialog')).toBeNull()),
  }
}

type Sheet = ReturnType<typeof within>
// 체크 줄: [제목, 아래 작은 글, 눌림]
const rows = (sheet: Sheet) =>
  within(sheet.getByRole('group', { name: '활동 목록' }))
    .queryAllByRole('button')
    .map((b) => [b.querySelector('b')?.textContent, b.querySelector('small')?.textContent, b.getAttribute('aria-pressed')])
const row = (sheet: Sheet, title: string) =>
  within(sheet.getByRole('group', { name: '활동 목록' })).getByRole('button', { name: new RegExp(title) })
// 고른 칩: 제목. 고른 것이 없으면 그 칸이 없다.
const picked = (sheet: Sheet) => {
  const group = sheet.queryByRole('group', { name: /^고른 활동/ })
  return group && within(group).getAllByRole('button').map((b) => b.textContent)
}
const cats = (sheet: Sheet) =>
  within(sheet.getByRole('group', { name: '카테고리' }))
    .getAllByRole('button')
    .map((b) => [b.textContent, b.getAttribute('aria-pressed')])

test('열면 제목·안내와 전에 직접 고른 활동이 고른 칩과 체크 줄에 골라져 있다. 리뷰·질문으로 들어온 활동은 칩에 없다', async () => {
  const s = setup()
  const sheet = await s.open()
  sheet.getByText('고른 활동에서 후배가 리뷰를 보고 질문을 보낼 수 있어요. 리뷰를 쓰거나 질문을 받은 활동은 저절로 들어가요')
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  expect(s.calls.map((c) => `${c.method} ${c.path}`)).toEqual(['GET /api/me/activities', 'GET /api/programs/pick'])
  // 처음 목록은 검색어·카테고리 없이 묻는다.
  expect(s.picks()[0]).toMatchObject({ q: null, category: null })
  expect(sheet.getByRole('group', { name: '고른 활동 1개 · 누르면 빠져요' })).toBeTruthy()
  expect(picked(sheet)).toEqual(['2026 하계 해외 단기 연수 참가자 모집'])
  // 카테고리가 없는 줄은 부서만이다.
  expect(rows(sheet)).toEqual([
    ['2026 하계 해외 단기 연수 참가자 모집', '국제교류 · 국제교류팀', 'true'],
    ['데이터 분석 공모전', '교내활동 · 경영대학', 'false'],
    ['학과 안내 모임', '경영정보학부', 'false'],
  ])
  const search = sheet.getByRole<HTMLInputElement>('searchbox', { name: '활동 검색' })
  expect(search.placeholder).toBe('활동 이름, 부서로 검색')
})

test('카테고리 칩은 전체와 보는 사람에게 보이는 카테고리이고 하나만 고른다. 누르면 그 카테고리로 묻는다', async () => {
  const s = setup()
  const sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  expect(cats(sheet)).toEqual([
    ['전체', 'true'],
    ['장학', 'false'],
    ['취업·인턴', 'false'],
    ['국제교류', 'false'],
    ['교내활동', 'false'],
    ['학사·전공', 'false'],
  ])
  await s.user.click(sheet.getByRole('button', { name: '교내활동' }))
  await waitFor(() => expect(rows(sheet)).toEqual([['데이터 분석 공모전', '교내활동 · 경영대학', 'false']]))
  expect(s.picks().at(-1)).toMatchObject({ q: null, category: 'club' })
  expect(cats(sheet).filter(([, p]) => p === 'true')).toEqual([['교내활동', 'true']])
  await s.user.click(sheet.getByRole('button', { name: '전체' }))
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  expect(s.picks().at(-1)).toMatchObject({ category: null })
})

test('유학생 재학생이면 한국어·문화 칩도 있다', async () => {
  const s = setup({ intl: true })
  const sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  expect(cats(sheet).map(([name]) => name)).toEqual(['전체', '장학', '취업·인턴', '국제교류', '교내활동', '학사·전공', '한국어·문화'])
})

test('검색은 0.3초 동안 더 치지 않으면 한 번 묻고, 목록만 바꿔 검색 칸의 초점을 지킨다', async () => {
  const s = setup()
  const sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  const search = sheet.getByRole('searchbox', { name: '활동 검색' })
  await s.user.type(search, '공모')
  // 친 바로 뒤에는 아직 묻지 않는다.
  expect(s.picks()).toHaveLength(1)
  await waitFor(() => expect(rows(sheet)).toEqual([['데이터 분석 공모전', '교내활동 · 경영대학', 'false']]))
  expect(s.picks().map((c) => c.q)).toEqual([null, '공모'])
  expect(document.activeElement).toBe(search)
  // 앞뒤 빈칸만 바뀌면 다시 묻지 않는다.
  await s.user.type(search, ' ')
  await new Promise((r) => setTimeout(r, 400))
  expect(s.picks()).toHaveLength(2)
})

test("결과가 없으면 '찾는 활동이 없어요'와 '다른 이름이나 카테고리로 찾아보세요'", async () => {
  const s = setup({ picks: () => ({ body: { items: [] } }) })
  const sheet = await s.open()
  expect((await sheet.findByText(/^찾는 활동이 없어요/)).textContent).toBe('찾는 활동이 없어요다른 이름이나 카테고리로 찾아보세요')
})

test('줄을 누르면 고르거나 빼고, 고른 칩을 누르면 빠진다', async () => {
  const s = setup()
  const sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  expect(row(sheet, '데이터 분석 공모전').getAttribute('aria-pressed')).toBe('true')
  expect(sheet.getByRole('group', { name: '고른 활동 2개 · 누르면 빠져요' })).toBeTruthy()
  expect(picked(sheet)).toEqual(['2026 하계 해외 단기 연수 참가자 모집', '데이터 분석 공모전'])
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  expect(picked(sheet)).toEqual(['2026 하계 해외 단기 연수 참가자 모집'])
  const chips = sheet.getByRole('group', { name: /^고른 활동/ })
  await s.user.click(within(chips).getByRole('button', { name: '2026 하계 해외 단기 연수 참가자 모집' }))
  expect(picked(sheet)).toBeNull()
  expect(row(sheet, '2026 하계 해외').getAttribute('aria-pressed')).toBe('false')
})

test('칩을 빼면 초점은 다음 칩으로, 남은 칩이 없으면 검색 칸으로 간다', async () => {
  const s = setup({ mine: [{ body: { items: [0, 1].map((i) => ({ program: program(i), picked: true, auto: false })) } }] })
  const sheet = await s.open()
  await waitFor(() => expect(picked(sheet)).toHaveLength(2))
  const chip = (name: string) => within(sheet.getByRole('group', { name: /^고른 활동/ })).getByRole('button', { name })
  await s.user.click(chip('2026 하계 해외 단기 연수 참가자 모집'))
  expect(document.activeElement).toBe(chip('데이터 분석 공모전'))
  await s.user.click(chip('데이터 분석 공모전'))
  expect(document.activeElement).toBe(sheet.getByRole('searchbox', { name: '활동 검색' }))
})

test('바꾸지 않고 닫으면(완료) 저장하지 않는다. 골랐다 다시 빼도 같다', async () => {
  const s = setup()
  let sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(sheet.getByRole('button', { name: '완료' }))
  await s.closed()
  sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  await s.user.click(sheet.getByRole('button', { name: '완료' }))
  await s.closed()
  expect(s.puts()).toEqual([])
  expect(s.onSaved).not.toHaveBeenCalled()
})

test('바꾼 뒤 닫으면(Esc) 직접 고른 것 전부를 PUT으로 한 번 보내고 onSaved를 부른다', async () => {
  const s = setup()
  const sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  await s.user.keyboard('{Escape}')
  await s.closed()
  await waitFor(() => expect(s.onSaved).toHaveBeenCalledTimes(1))
  expect(s.puts()).toEqual([expect.objectContaining({ path: '/api/me/activities', body: { me_id: ME_ID, program_ids: [30122, 41520] } })])
})

test('저장은 창을 연 때의 me_id를 싣는다. 열린 동안 화면의 계정이 바뀌어도 새 번호를 싣지 않고, 다시 열면 그때의 번호다', async () => {
  const s = setup()
  let sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  s.changeMe(ME_ID + 1)
  await s.user.click(sheet.getByRole('button', { name: '완료' }))
  await s.closed()
  await waitFor(() => expect(s.puts()).toHaveLength(1))
  sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  await s.user.click(sheet.getByRole('button', { name: '완료' }))
  await s.closed()
  await waitFor(() => expect(s.puts()).toHaveLength(2))
  expect(s.puts().map((c) => (c.body as { me_id: number }).me_id)).toEqual([ME_ID, ME_ID + 1])
})

test('다른 계정으로 바뀌었다는 409면 그 토스트이고 onSaved를 부르지 않는다(account_changed)', async () => {
  const s = setup({ put: { status: 409, body: { detail: { code: 'account_changed' } } } })
  const sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  await s.user.click(sheet.getByRole('button', { name: '완료' }))
  await screen.findByText(ACCOUNT_CHANGED)
  expect(screen.queryByText(SAVE_FAILED)).toBeNull()
  expect(s.onSaved).not.toHaveBeenCalled()
})

test('저장하지 못하면 공통 토스트이고, 다시 열면 저장 전 상태다', async () => {
  const s = setup({ put: FAILED })
  let sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(row(sheet, '데이터 분석 공모전'))
  await s.user.click(sheet.getByRole('button', { name: '완료' }))
  await screen.findByText(SAVE_FAILED)
  expect(s.onSaved).not.toHaveBeenCalled()
  sheet = await s.open()
  await waitFor(() => expect(picked(sheet)).toEqual(['2026 하계 해외 단기 연수 참가자 모집']))
  expect(s.calls.filter((c) => c.path === '/api/me/activities' && c.method === 'GET')).toHaveLength(2)
})

test("전에 고른 것을 받지 못하면 '불러오지 못했어요'이고 닫아도 저장하지 않는다. '다시 시도'로 다시 받는다", async () => {
  const s = setup({ mine: [FAILED, FAILED, { body: ACTIVITIES }] })
  let sheet = await s.open()
  await sheet.findByText('불러오지 못했어요')
  await s.user.click(sheet.getByRole('button', { name: '완료' }))
  await s.closed()
  expect(s.puts()).toEqual([])
  sheet = await s.open()
  await s.user.click(await sheet.findByRole('button', { name: '다시 시도' }))
  await waitFor(() => expect(picked(sheet)).toEqual(['2026 하계 해외 단기 연수 참가자 모집']))
})

test("목록을 받지 못하면 '불러오지 못했어요'와 '다시 시도'", async () => {
  let fail = true
  const s = setup({ picks: () => (fail ? FAILED : { body: { items: PICKS } }) })
  const sheet = await s.open()
  await sheet.findByText('불러오지 못했어요')
  fail = false
  await s.user.click(sheet.getByRole('button', { name: '다시 시도' }))
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
})

test('늦게 온 옛 목록은 버린다', async () => {
  let release!: () => void
  const hold = new Promise<void>((r) => (release = r))
  const s = setup({ picks: (c) => (c.category === 'club' ? { body: { items: [PICKS[1]] }, hold } : { body: { items: PICKS } }) })
  const sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  await s.user.click(sheet.getByRole('button', { name: '교내활동' }))
  await s.user.click(sheet.getByRole('button', { name: '전체' }))
  await waitFor(() => expect(s.picks()).toHaveLength(3))
  release()
  // 옛 답이 받아졌다면 그려질 만큼 기다린다.
  await new Promise((r) => setTimeout(r, 50))
  expect(rows(sheet)).toHaveLength(3)
})

// 창이 길어 스크롤해도 '완료'가 창 아래에 붙어 있도록 버튼 줄(.past-foot, activities.css)에 담는다.
test('완료 버튼은 창 아래에 붙는 줄에 있다', async () => {
  const s = setup()
  const sheet = await s.open()
  await waitFor(() => expect(rows(sheet)).toHaveLength(3))
  expect(sheet.getByRole('button', { name: '완료' }).closest('.past-foot')).not.toBeNull()
})
