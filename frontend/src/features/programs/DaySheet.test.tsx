import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, useLoaderData } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Plans } from '../../api/types.ts'

// 오늘은 한국 날짜 2026-10-26(월)이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
  vi.resetModules()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

// programs 6-8절 예시와 같다.
const PLANS: Plans = {
  programs: [
    { id: 41230, title: '2026학년도 2학기 교내 근로장학생 추가 모집', category: 'sch', bar_start: '2026-10-20', bar_end: '2026-10-30', closed: false },
    { id: 41290, title: '2학기 교환학생 추가 선발', category: 'intl', bar_start: '2026-10-12', bar_end: '2026-10-15', closed: true },
  ],
  tasks: [
    { program_id: 41230, no: 1, date: '2026-10-28', text: '재학증명서 발급', done: true, is_deadline: false },
    { program_id: 41230, no: 2, date: '2026-10-30', text: '포털에서 신청서 제출', done: false, is_deadline: true },
    { program_id: 41290, no: 1, date: '2026-10-14', text: '어학 성적표 준비', done: false, is_deadline: false },
  ],
}

// GET /api/me/plans는 PLANS로, 그 밖의 요청(체크 저장)은 reply로 답한다. 칸을 눌러 그날 창을 연다.
async function open(day: string, reply = (body: string) => Response.json(JSON.parse(body))) {
  const fetch = vi.fn(async (url: string, init?: RequestInit) => (url === '/api/me/plans' ? Response.json(PLANS) : reply(String(init?.body))))
  vi.stubGlobal('fetch', fetch)
  const { CalendarCard, loadPlans } = await import('./Calendar.tsx')
  const { Toaster } = await import('../../components/Toast.tsx')
  const Page = () => (
    <>
      <CalendarCard data={useLoaderData<Plans>()} meId={7} />
      <Toaster />
    </>
  )
  // 창을 열고 닫는 같은 주소 이동에는 다시 받지 않는다(App의 shouldReload와 같다).
  const router = createMemoryRouter(
    [
      { path: '/calendar', loader: loadPlans, shouldRevalidate: () => false, Component: Page },
      { path: '/programs/:id', Component: () => <p>상세</p> },
    ],
    { initialEntries: ['/calendar'] },
  )
  render(<RouterProvider router={router} />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: `${day} 일정 보기` }))
  return { fetch, router, user }
}

// 양옆 이웃 날 카드는 밀 때만 보이고 화면 읽기에서 빠진다. 가운데 카드만 본다.
const card = () => within(document.querySelector('.cal-pop-card:not([aria-hidden])') as HTMLElement)
const title = () => screen.getByRole('heading', { level: 2 }).textContent
const box = (name: string) => card().getByRole('checkbox', { name: new RegExp(name) })
// 마우스로 카드 줄을 옆으로 끈다. 날이 바뀌면 카드 줄을 새로 그리므로 매번 찾는다.
const swipe = (dx: number, dy = 0) => {
  const track = document.querySelector('.cal-pop-track') as HTMLElement
  fireEvent.pointerDown(track, { clientX: 200, clientY: 300 })
  fireEvent.pointerMove(track, { clientX: 200 + dx, clientY: 300 + dy })
  fireEvent.pointerUp(track, { clientX: 200 + dx, clientY: 300 + dy })
}

test('날짜 칸을 누르면 그날 할 일과 모집 중인 프로그램이 흐린 가운데 카드 창으로 뜬다', async () => {
  await open('10월 28일')
  expect(screen.getByRole('dialog', { name: '10월 28일(수) 일정' }).className).toBe('sheet-blur')
  expect(title()).toBe('10월 28일(수) 2일 뒤')

  expect(card().getByText('준비할 일')).toBeTruthy()
  expect(box('재학증명서 발급').getAttribute('aria-checked')).toBe('true')
  expect(box('재학증명서 발급').textContent).toBe('재학증명서 발급2026학년도 2학기 교내 근로장학생 추가 모집')

  expect(card().getByText('모집 중인 프로그램')).toBeTruthy()
  expect(card().getByRole('button', { name: /교내 근로장학생/ }).textContent).toBe('2026학년도 2학기 교내 근로장학생 추가 모집10월 20일(화) ~ 10월 30일(금)')
  // 마감한 교환학생(10/12~10/15)은 그날 모집 중이 아니다.
  expect(card().queryByText('2학기 교환학생 추가 선발')).toBeNull()
})

test('화살표와 ←·→로 전날·다음 날을 보고, 마감일 할 일과 일정 없는 날을 표시한다', async () => {
  const { user } = await open('10월 28일')
  await user.click(screen.getByRole('button', { name: '다음 날' }))
  await waitFor(() => expect(title()).toBe('10월 29일(목) 3일 뒤'))
  await user.keyboard('{ArrowRight}')
  await waitFor(() => expect(title()).toBe('10월 30일(금) 4일 뒤'))
  expect(box('포털에서 신청서 제출').textContent).toBe('포털에서 신청서 제출2026학년도 2학기 교내 근로장학생 추가 모집 · 모집 마감')

  await user.keyboard('{ArrowRight}')
  await waitFor(() => expect(title()).toBe('10월 31일(토) 5일 뒤'))
  expect(card().getByText('이 날은 일정이 없어요')).toBeTruthy()
  expect(card().queryByText('준비할 일')).toBeNull()

  await user.click(screen.getByRole('button', { name: '전날' }))
  await waitFor(() => expect(title()).toBe('10월 30일(금) 4일 뒤'))
})

test('옆으로 밀면 넘기고, 세로로 움직이거나 덜 밀면 그대로다', async () => {
  await open('10월 28일')
  // jsdom은 카드 폭이 0이라 8px 넘게 밀면 넘어간다.
  swipe(-100)
  await waitFor(() => expect(title()).toBe('10월 29일(목) 3일 뒤'))
  swipe(100)
  await waitFor(() => expect(title()).toBe('10월 28일(수) 2일 뒤'))
  swipe(-5)
  swipe(-30, 80)
  await new Promise((r) => setTimeout(r, 300))
  expect(title()).toBe('10월 28일(수) 2일 뒤')
})

test('밀고 난 뒤에도 키보드로 누를 수 있고, ←·→로 넘겨도 초점이 창 안에 남고 새 날짜를 읽어 준다', async () => {
  const { user } = await open('10월 28일')
  swipe(-100)
  await waitFor(() => expect(title()).toBe('10월 29일(목) 3일 뒤'))
  card().getByRole('button', { name: /교내 근로장학생/ }).focus()
  await user.keyboard('{ArrowLeft}')
  await waitFor(() => expect(title()).toBe('10월 28일(수) 2일 뒤'))
  expect(document.activeElement?.getAttribute('role')).toBe('dialog')
  expect(screen.getByRole('heading', { level: 2 }).getAttribute('aria-live')).toBe('polite')

  box('재학증명서 발급').focus()
  await user.keyboard('{Enter}')
  expect(box('재학증명서 발급').getAttribute('aria-checked')).toBe('false')
})

test('넘어가는 중에 오늘로 돌아가기를 누르면 오늘이다', async () => {
  await open('10월 27일')
  fireEvent.click(screen.getByRole('button', { name: '다음 날' }))
  fireEvent.click(screen.getByRole('button', { name: '오늘로 돌아가기' }))
  await new Promise((r) => setTimeout(r, 300))
  expect(title()).toBe('10월 26일(월) 오늘')
})

test('오늘이 아니면 오늘로 돌아가기가 있고 누르면 오늘이다', async () => {
  const { user } = await open('10월 27일')
  expect(title()).toBe('10월 27일(화) 내일')
  await user.click(screen.getByRole('button', { name: '오늘로 돌아가기' }))
  expect(title()).toBe('10월 26일(월) 오늘')
  expect(screen.queryByRole('button', { name: '오늘로 돌아가기' })).toBeNull()
  await user.click(screen.getByRole('button', { name: '전날' }))
  await waitFor(() => expect(title()).toBe('10월 25일(일) 1일 전'))
})

test('체크하면 화면을 먼저 바꾸고 PUT으로 저장한다. 토스트는 없다', async () => {
  const { fetch, user } = await open('10월 28일')
  await user.click(box('재학증명서 발급'))
  expect(box('재학증명서 발급').getAttribute('aria-checked')).toBe('false')
  const [url, init] = fetch.mock.calls.at(-1)!
  expect([url, init?.method, init?.body]).toEqual(['/api/programs/41230/tasks/1', 'PUT', '{"done":false}'])
  // 뒤의 달력 칸도 끝내지 않은 할 일로 바뀐다.
  const dot = within(screen.getByRole('button', { name: '10월 28일 일정 보기' }).closest('.cal-row') as HTMLElement)
    .getByText('재학증명서 발급')
    .closest('.cal-bar') as HTMLElement
  expect(dot.classList).not.toContain('done')
  await act(() => new Promise((r) => setTimeout(r, 50)))
  expect(screen.getByRole('status').textContent).toBe('')
})

test('저장에 실패하면 되돌리고 토스트, 할 일이 없어졌으면 달력을 다시 받는다', async () => {
  const { fetch, user } = await open('10월 28일', () => Response.json({ detail: { code: 'task_not_found' } }, { status: 404 }))
  await user.click(box('재학증명서 발급'))
  await waitFor(() => expect(box('재학증명서 발급').getAttribute('aria-checked')).toBe('true'))
  expect(screen.getByRole('status').textContent).toBe('저장하지 못했어요. 다시 시도해 주세요')
  await waitFor(() => expect(fetch.mock.calls.filter(([url]) => url === '/api/me/plans')).toHaveLength(2))
})

test('졸업생 전용 막힘(403 students_only)이면 되돌리고 토스트는 없다', async () => {
  const { user } = await open('10월 28일', () => Response.json({ detail: { code: 'students_only' } }, { status: 403 }))
  await user.click(box('재학증명서 발급'))
  await waitFor(() => expect(box('재학증명서 발급').getAttribute('aria-checked')).toBe('true'))
  expect(screen.getByRole('status').textContent).toBe('')
})

test('프로그램 줄을 누르면 상세로 가고, 뒤로 오면 창은 닫혀 있다', async () => {
  const { router, user } = await open('10월 28일')
  await user.click(card().getByRole('button', { name: /교내 근로장학생/ }))
  expect(await screen.findByText('상세')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/programs/41230')
  await act(() => router.navigate(-1))
  await screen.findByRole('button', { name: '10월 28일 일정 보기' })
  expect(screen.queryByRole('dialog')).toBeNull()
})

// me_id(programs 6-5절). 위 시험은 root 주소 없이 달력만 붙여 meId가 비어 있다. 앱에서는 root가 내 정보를 주므로 그 번호를 싣는다.
test('체크는 root의 내 정보 번호를 me_id로 싣는다', async () => {
  const fetch = vi.fn(async (url: string, init?: RequestInit) => (url === '/api/me/plans' ? Response.json(PLANS) : Response.json(JSON.parse(String(init?.body)))))
  vi.stubGlobal('fetch', fetch)
  const { CalendarCard, loadPlans } = await import('./Calendar.tsx')
  const Page = () => <CalendarCard data={useLoaderData<Plans>()} meId={7} />
  const router = createMemoryRouter(
    [{ id: 'root', path: '/', loader: () => ({ id: 1024 }), children: [{ path: 'calendar', loader: loadPlans, Component: Page }] }],
    { initialEntries: ['/calendar'] },
  )
  render(<RouterProvider router={router} />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: '10월 28일 일정 보기' }))
  await waitFor(() => box('재학증명서 발급')) // 카드가 뜰 때까지
  await user.click(box('재학증명서 발급'))
  await waitFor(() => {
    const [url, init] = fetch.mock.calls.at(-1)!
    expect([url, init?.method, init?.body]).toEqual(['/api/programs/41230/tasks/1', 'PUT', '{"me_id":1024,"done":false}'])
  })
})
