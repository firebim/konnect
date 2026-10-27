import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, useLoaderData } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Plans } from '../../api/types.ts'
import { optionLabels, pickOption, shown } from '../../components/selectTestUtils.ts'

// 오늘은 한국 날짜 2026-10-26(월)이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
  // 보던 달과 활동명은 모듈이 앱 안에서 지키므로 시험마다 앱을 새로 연 것처럼 다시 불러온다.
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

async function open(plans: Plans = PLANS) {
  const fetch = vi.fn(async (_url: string) => Response.json(plans))
  vi.stubGlobal('fetch', fetch)
  const { CalendarCard, loadPlans } = await import('./Calendar.tsx')
  // shell이 주소의 loader로 받아 카드에 넘기는 것과 같다.
  const Page = () => <CalendarCard data={useLoaderData<Plans>()} />
  const router = createMemoryRouter([{ path: '/calendar', loader: loadPlans, Component: Page }], {
    initialEntries: ['/calendar'],
  })
  const view = render(<RouterProvider router={router} />)
  await screen.findByRole('switch', { name: '활동명 보기' })
  return { fetch, view }
}

const cell = (name: string) => screen.getByRole('button', { name: `${name} 일정 보기` })
// 그 날짜가 든 주의 막대 하나. 칸 번호(0이 일요일)와 줄은 CSS 변수로 넘긴다.
const bar = (day: string, text: string) => within(cell(day).closest('.cal-row') as HTMLElement).getByText(text).closest('.cal-bar') as HTMLElement
const pos = (el: HTMLElement) => ['--from', '--to', '--lane'].map((k) => el.style.getPropertyValue(k)).join(',')
const month = () => screen.getByRole('combobox', { name: '월 고르기' })
const year = () => screen.getByRole('combobox', { name: '연도 고르기' })

test('GET /api/me/plans의 막대와 할 일이 그 날짜 칸에 그려진다', async () => {
  const { fetch } = await open()
  expect(fetch.mock.calls[0][0]).toBe('/api/me/plans')

  // 10/20(화)~10/30(금) 막대는 10/25 주에서 왼쪽이 끊겨 일~금이다.
  const sch = bar('10월 28일', '2026학년도 2학기 교내 근로장학생 추가 모집')
  expect(pos(sch)).toBe('0,5,0')
  expect(sch.classList).toContain('cl')
  expect(sch.classList).not.toContain('cr')
  expect(sch.style.getPropertyValue('--f')).toBe('var(--f-sch)')
  expect(pos(bar('10월 28일', '재학증명서 발급'))).toBe('3,3,1')
  // 10/28 할 일이 끝난 다음 칸부터 같은 줄을 다시 쓴다.
  expect(pos(bar('10월 28일', '포털에서 신청서 제출'))).toBe('5,5,1')
  // 10/12(월)~10/15(목) 막대와 10/14(수) 할 일
  expect(pos(bar('10월 14일', '2학기 교환학생 추가 선발'))).toBe('1,4,0')
  expect(pos(bar('10월 14일', '어학 성적표 준비'))).toBe('3,3,1')
})

test('끝낸 할 일은 흐리고 카테고리가 없으면 회색이다', async () => {
  await open({ ...PLANS, programs: [{ ...PLANS.programs[0], category: null }, PLANS.programs[1]] })
  const done = bar('10월 28일', '재학증명서 발급').classList
  expect(done).toContain('task')
  expect(done).toContain('done')
  expect(bar('10월 30일', '포털에서 신청서 제출').classList).not.toContain('done')
  // DIFF-262
  expect(bar('10월 28일', '2026학년도 2학기 교내 근로장학생 추가 모집').style.getPropertyValue('--f')).toBe('var(--line)')
})

test('한 주가 3줄을 넘으면 넘친 날짜 칸에 +N', async () => {
  const p = (id: number) => ({ ...PLANS.programs[0], id, title: `가짜 프로그램 ${id}`, bar_start: '2026-10-05', bar_end: '2026-10-06' })
  await open({ programs: [1, 2, 3, 4].map(p), tasks: [] })
  const row = within(cell('10월 5일').closest('.cal-row') as HTMLElement)
  expect(row.getAllByText('+1').map((el) => el.style.getPropertyValue('--from'))).toEqual(['1', '2'])
})

test('오늘은 동그라미이고 앞뒤 달의 날은 누를 수 없다', async () => {
  await open()
  expect(cell('10월 26일').classList).toContain('today')
  expect(cell('10월 26일').getAttribute('aria-current')).toBe('date')
  expect(cell('10월 25일').hasAttribute('aria-current')).toBe(false)
  // 앞뒤 달의 날은 버튼이 아니고 화면 읽기에서도 빠진다.
  expect(screen.queryByRole('button', { name: '9월 27일 일정 보기' })).toBeNull()
  const firstWeek = within(cell('10월 1일').closest('.cal-row') as HTMLElement)
  expect(firstWeek.getByText('27').closest('.wd')!.getAttribute('aria-hidden')).toBe('true')
  // 요일 줄: 일요일은 빨강, 이번 달이면 오늘의 요일이 굵다.
  const labels = within(document.querySelector('.cal-month > .week-days') as HTMLElement)
  expect(labels.getByText('일').classList).toContain('sun')
  expect(labels.getByText('월').classList).toContain('on')
})

test('연도·월을 고르면 그 달로 넘어오고 다른 달이면 오늘이 보인다', async () => {
  const user = userEvent.setup()
  await open()
  expect(await optionLabels(user, year())).toEqual(['2025', '2026'])
  expect([shown(year()), shown(month())]).toEqual(['2026', '10'])
  expect(screen.queryByRole('button', { name: '오늘' })).toBeNull()

  // 뒤 달은 오른쪽에서 넘어온다.
  await pickOption(user, month(), '11')
  cell('11월 30일')
  expect(cell('11월 30일').closest('.cal-month')!.classList).toContain('dir-next')
  // 앞 달은 왼쪽에서 넘어온다.
  await pickOption(user, year(), '2025')
  expect(cell('11월 30일').closest('.cal-month')!.classList).toContain('dir-prev')

  // '오늘'은 이번 달로 돌아오고 사라진다. 초점은 옆의 활동명 스위치로 간다(월 고르기면 아이폰에서 목록이 열림).
  await user.click(screen.getByRole('button', { name: '오늘' }))
  expect(cell('10월 26일').classList).toContain('today')
  expect(screen.queryByRole('button', { name: '오늘' })).toBeNull()
  expect(document.activeElement).toBe(screen.getByRole('switch', { name: '활동명 보기' }))
})

test('활동명을 끄면 막대와 할 일의 이름을 지운다', async () => {
  const user = userEvent.setup()
  await open()
  const sw = screen.getByRole('switch', { name: '활동명 보기' })
  expect(sw.getAttribute('aria-checked')).toBe('true')
  await user.click(sw)
  expect(sw.getAttribute('aria-checked')).toBe('false')
  expect(screen.queryByText('재학증명서 발급')).toBeNull()
  expect(cell('10월 28일').closest('.cal-month')!.classList).not.toContain('names')
})

test('담은 것이 없으면 안내한다', async () => {
  await open({ programs: [], tasks: [] })
  screen.getByText('담은 프로그램이 없어요')
  // DIFF-273
  screen.getByText('홈에서 관심 프로그램을 담으면 모집 기간과 준비할 일이 달력에 보여요')
})

test('보던 달과 활동명은 앱 안에서 다른 화면에 다녀와도 지킨다', async () => {
  const user = userEvent.setup()
  const { view } = await open()
  await pickOption(user, month(), '12')
  await user.click(screen.getByRole('switch', { name: '활동명 보기' }))
  view.unmount()

  await open()
  expect(shown(month())).toBe('12')
  expect(screen.getByRole('switch', { name: '활동명 보기' }).getAttribute('aria-checked')).toBe('false')
})
