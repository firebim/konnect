import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, useLoaderData } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Plans } from '../../api/types.ts'
import { pickOption } from '../../components/selectTestUtils.ts'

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

const PLANS: Plans = {
  programs: [
    { id: 41230, title: '2026학년도 2학기 교내 근로장학생 추가 모집', category: 'sch', bar_start: '2026-10-20', bar_end: '2026-10-30', closed: false },
    { id: 41290, title: '2학기 교환학생 추가 선발', category: 'intl', bar_start: '2026-10-12', bar_end: '2026-10-15', closed: true },
  ],
  tasks: [
    { program_id: 41230, no: 1, date: '2026-10-26', text: '재학증명서 발급', done: true, is_deadline: false },
    { program_id: 41230, no: 2, date: '2026-10-30', text: '포털에서 신청서 제출', done: false, is_deadline: true },
    { program_id: 41230, no: 3, date: '2026-10-27', text: '추천서 받기', done: false, is_deadline: false },
    { program_id: 41230, no: 4, date: null, text: '면접 준비', done: false, is_deadline: false },
    { program_id: 41290, no: 1, date: '2026-10-14', text: '어학 성적표 준비', done: false, is_deadline: false },
  ],
}

// GET /api/me/plans는 PLANS로, 그 밖의 요청(체크 저장)은 reply로 답한다. 목록으로 보기를 눌러 그 달 창을 연다.
async function open(reply = (body: string) => Response.json(JSON.parse(body)), month?: string) {
  const fetch = vi.fn(async (url: string, init?: RequestInit) => (url === '/api/me/plans' ? Response.json(PLANS) : reply(String(init?.body))))
  vi.stubGlobal('fetch', fetch)
  const counts = vi.fn()
  const { CalendarCard, loadPlans } = await import('./Calendar.tsx')
  const Page = () => <CalendarCard data={useLoaderData<Plans>()} meId={7} onCountsChanged={counts} />
  const router = createMemoryRouter(
    [
      { path: '/calendar', loader: loadPlans, shouldRevalidate: () => false, Component: Page },
      { path: '/programs/:id', Component: () => <p>상세</p> },
    ],
    { initialEntries: ['/calendar'] },
  )
  render(<RouterProvider router={router} />)
  const user = userEvent.setup()
  if (month) await pickOption(user, await screen.findByRole('combobox', { name: '월 고르기' }), month)
  await user.click(await screen.findByRole('button', { name: '목록으로 보기' }))
  return { fetch, router, user, counts }
}

const card = () => within(document.querySelector('.cal-pop-card') as HTMLElement)
const title = () => screen.getByRole('heading', { level: 2 }).textContent
const box = (name: string) => card().getByRole('checkbox', { name: new RegExp(name) })

test('목록으로 보기를 누르면 그 달 할 일을 날짜별로, 그 달에 걸친 프로그램을 마감이 빠른 순으로 보인다', async () => {
  await open()
  expect(screen.getByRole('dialog', { name: '10월 전체 일정' }).className).toBe('sheet-blur')
  // 날짜를 모르는 '면접 준비'는 세지 않는다.
  expect(title()).toBe('10월 전체 할 일 4개')
  // 날짜와 모집 중인 프로그램은 제목이라 화면 읽기가 제목 단위로 건너뛴다.
  expect(card().getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
    '10월 14일(수)',
    '10월 26일(월) 오늘',
    '10월 27일(화) 내일',
    '10월 30일(금)',
    '10월에 모집 중인 프로그램',
  ])
  // Tab으로 체크 상자에 들어가면 화면 읽기가 묶음 이름(날짜)을 읽는다.
  expect(within(card().getByRole('group', { name: '10월 27일(화) 내일' })).getByRole('checkbox', { name: /추천서 받기/ })).toBeTruthy()
  expect(box('재학증명서 발급').getAttribute('aria-checked')).toBe('true')
  expect(box('포털에서 신청서 제출').textContent).toBe('포털에서 신청서 제출2026학년도 2학기 교내 근로장학생 추가 모집 · 모집 마감')
  expect(card().queryByText('면접 준비')).toBeNull()

  expect(card().getByText('10월에 모집 중인 프로그램')).toBeTruthy()
  expect(card().getAllByRole('button').map((b) => b.textContent)).toEqual([
    '2학기 교환학생 추가 선발10월 12일(월) ~ 10월 15일(목)',
    '2026학년도 2학기 교내 근로장학생 추가 모집10월 20일(화) ~ 10월 30일(금)',
  ])
})

test('보고 있는 달이 비어 있으면 안내한다', async () => {
  await open(undefined, '9')
  expect(screen.getByRole('dialog', { name: '9월 전체 일정' })).toBeTruthy()
  expect(title()).toBe('9월 전체 할 일 0개')
  expect(card().getByText('이 달은 일정이 없어요')).toBeTruthy()
  expect(card().queryByText('9월에 모집 중인 프로그램')).toBeNull()
})

test('체크하면 PUT으로 저장하고 저장된 뒤 onCountsChanged를 부른다', async () => {
  const { fetch, user, counts } = await open()
  await user.click(box('추천서 받기'))
  expect(box('추천서 받기').getAttribute('aria-checked')).toBe('true')
  const [url, init] = fetch.mock.calls.at(-1)!
  expect([url, init?.method, init?.body]).toEqual(['/api/programs/41230/tasks/3', 'PUT', '{"done":true}'])
  await waitFor(() => expect(counts).toHaveBeenCalledTimes(1))
})

test('저장에 실패하면 되돌리고 onCountsChanged를 부르지 않는다', async () => {
  const { user, counts } = await open(() => Response.json({ detail: { code: 'server_error' } }, { status: 500 }))
  await user.click(box('추천서 받기'))
  await waitFor(() => expect(box('추천서 받기').getAttribute('aria-checked')).toBe('false'))
  expect(counts).not.toHaveBeenCalled()
})

test('할 일이 없어졌으면(task_not_found) 달력을 다시 받은 뒤 onCountsChanged를 부른다', async () => {
  const { fetch, user, counts } = await open(() => Response.json({ detail: { code: 'task_not_found' } }, { status: 404 }))
  await user.click(box('추천서 받기'))
  await waitFor(() => expect(fetch.mock.calls.filter(([url]) => url === '/api/me/plans')).toHaveLength(2))
  await waitFor(() => expect(counts).toHaveBeenCalledTimes(1))
})

test('프로그램 줄을 누르면 상세로 가고, 뒤로 오면 창은 닫혀 있다', async () => {
  const { router, user } = await open()
  await user.click(card().getByRole('button', { name: /교환학생/ }))
  expect(await screen.findByText('상세')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/programs/41290')
  await act(() => router.navigate(-1))
  await screen.findByRole('button', { name: '목록으로 보기' })
  expect(screen.queryByRole('dialog')).toBeNull()
})
