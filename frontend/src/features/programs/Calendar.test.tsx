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
  localStorage.clear()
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
  const fetch = vi.fn(async (_url: string, _init?: RequestInit) => Response.json(plans))
  vi.stubGlobal('fetch', fetch)
  const { CalendarCard, loadPlans } = await import('./Calendar.tsx')
  const { Toaster } = await import('../../components/Toast.tsx')
  // shell이 주소의 loader로 받아 카드에 넘기는 것과 같다. 내 번호는 7이다.
  const Page = () => (
    <>
      <CalendarCard data={useLoaderData<Plans>()} meId={7} />
      <Toaster />
    </>
  )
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
  expect(await optionLabels(user, year())).toEqual(['2025', '2026', '2027'])
  expect([shown(year()), shown(month())]).toEqual(['2026', '10'])
  expect(screen.queryByRole('button', { name: '오늘' })).toBeNull()

  // 뒤 달은 오른쪽에서 넘어온다.
  await pickOption(user, month(), '11')
  cell('11월 30일')
  expect(cell('11월 30일').closest('.cal-month')!.classList).toContain('dir-next')
  // 앞 달은 왼쪽에서 넘어온다.
  await pickOption(user, year(), '2025')
  expect(cell('11월 30일').closest('.cal-month')!.classList).toContain('dir-prev')

  // '오늘'은 이번 달로 돌아오고 사라진다. 초점은 옆의 활동명 스위치로 간다.
  await user.click(screen.getByRole('button', { name: '오늘' }))
  expect(cell('10월 26일').classList).toContain('today')
  expect(screen.queryByRole('button', { name: '오늘' })).toBeNull()
  expect(document.activeElement).toBe(screen.getByRole('switch', { name: '활동명 보기' }))
})

test('화살표로 달을 넘기고 해가 바뀌면 연도도 바뀌며, 고를 수 있는 범위 끝에서는 넘어가지 않는다', async () => {
  const user = userEvent.setup()
  await open()
  const prev = () => screen.getByRole('button', { name: '이전 달' })
  const next = () => screen.getByRole('button', { name: '다음 달' })
  const at = () => [shown(year()), shown(month())]

  await user.click(next())
  expect(at()).toEqual(['2026', '11'])
  expect(cell('11월 30일').closest('.cal-month')!.classList).toContain('dir-next')
  await user.click(prev())
  expect(at()).toEqual(['2026', '10'])
  expect(cell('10월 26일').closest('.cal-month')!.classList).toContain('dir-prev')

  await pickOption(user, month(), '12')
  await user.click(next())
  expect(at()).toEqual(['2027', '1'])
  await user.click(prev())
  expect(at()).toEqual(['2026', '12'])

  await pickOption(user, year(), '2025')
  await pickOption(user, month(), '1')
  expect(prev().getAttribute('aria-disabled')).toBe('true')
  await user.click(prev())
  expect(at()).toEqual(['2025', '1'])
  expect(next().getAttribute('aria-disabled')).toBe('false')

  await pickOption(user, year(), '2027')
  await pickOption(user, month(), '12')
  expect(next().getAttribute('aria-disabled')).toBe('true')
  await user.click(next())
  expect(at()).toEqual(['2027', '12'])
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
  // DIFF-273. 시안 v2 #424가 ＋ 안내를 더했다.
  screen.getByText('홈에서 관심 프로그램을 담으면 모집 기간과 준비할 일이 달력에 보여요. 오른쪽 아래 ＋로 일정과 할 일을 직접 추가할 수도 있어요')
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

// ── 일정·할 일 직접 추가(front.md F93, v2-1106 11-6절, 시안 v2 calAdd·popMine·mineOn) ──
const KEY = 'konnect:my-cal:7'
const stored = () => JSON.parse(localStorage.getItem(KEY) ?? '[]')
const toastText = () => screen.getByRole('status').textContent
const seed = (items: object[]) => localStorage.setItem(KEY, JSON.stringify(items))
const mine = (id: string, date: string, extra: object = {}) => ({ id, kind: 'event', title: `가짜 일정 ${id}`, date, time: '', color: 'mine', done: false, ...extra })
// 서버에 보낸 것은 달력 일정 받기(GET /api/me/plans)뿐이다. 창을 열면 시험의 주소가 그 loader를 다시 부른다.
const onlyPlans = (fetch: { mock: { calls: unknown[][] } }) =>
  fetch.mock.calls.every(([url, init]) => url === '/api/me/plans' && ((init as RequestInit | undefined)?.method ?? 'GET') === 'GET')
const dialog = (name: string | RegExp) => screen.findByRole('dialog', { name })
// 날짜 창의 가운데(그날) 카드. 양옆 카드는 밀 때만 보인다.
const dayCard = () => within(document.querySelector('.cal-pop-card:not([aria-hidden])') as HTMLElement)

test('오른쪽 아래 ＋로 일정을 추가하면 이 기기에만 저장하고 막대와 날짜 창에 보인다', async () => {
  const user = userEvent.setup()
  const { fetch } = await open()
  await user.click(screen.getByRole('button', { name: '일정·할 일 추가' }))
  const add = within(await dialog('일정·할 일 추가'))
  // 오늘 날짜가 들어 있고 처음 종류는 일정, 색은 회색이다.
  expect(add.getByLabelText('날짜')).toHaveProperty('value', '2026-10-26')
  expect(add.getByRole('button', { name: '일정' }).getAttribute('aria-pressed')).toBe('true')
  expect(add.getByRole('radio', { name: '회색' }).getAttribute('aria-checked')).toBe('true')
  expect(add.getByLabelText('제목')).toHaveProperty('maxLength', 40)
  expect(document.activeElement).toBe(add.getByLabelText('제목'))

  await user.type(add.getByLabelText('제목'), '학회 정기 모임')
  await user.clear(add.getByLabelText('날짜'))
  await user.type(add.getByLabelText('날짜'), '2026-10-29')
  await user.type(add.getByLabelText('시간 (선택)'), '14:30')
  await user.click(add.getByRole('radio', { name: '초록 (국제교류 색)' }))
  expect(add.getByRole('radio', { name: '초록 (국제교류 색)' }).getAttribute('aria-checked')).toBe('true')
  expect(add.getByRole('radio', { name: '회색' }).getAttribute('aria-checked')).toBe('false')
  await user.click(add.getByRole('button', { name: '추가' }))

  await vi.waitFor(() => expect(screen.queryByRole('dialog', { name: '일정·할 일 추가' })).toBeNull())
  expect(toastText()).toBe('10월 29일(목)에 일정을 추가했어요')
  expect(stored()).toMatchObject([{ kind: 'event', title: '학회 정기 모임', date: '2026-10-29', time: '14:30', color: 'intl', done: false }])
  // 하루짜리라 준비할 일처럼 그 날짜 칸의 네모이고 색은 고른 색이다.
  const b = bar('10월 29일', '학회 정기 모임')
  expect(pos(b)).toBe('4,4,1')
  expect(b.classList).toContain('task')
  expect(b.style.getPropertyValue('--f')).toBe('var(--f-intl)')

  await user.click(cell('10월 29일'))
  await dialog(/^10월 29일/)
  dayCard().getByText('내 일정·할 일')
  dayCard().getByText('학회 정기 모임')
  dayCard().getByText('오후 2:30 · 내 일정')
  // 서버에는 처음 일정을 받은 것 말고 아무 요청도 없다.
  expect(onlyPlans(fetch)).toBe(true)
})

test('날짜 창의 추가 버튼은 그 날로 열고, 할 일은 시간 칸이 없고 체크·지우기·되돌리기가 된다', async () => {
  const user = userEvent.setup()
  const { fetch } = await open()
  await user.click(cell('10월 31일'))
  await dialog(/^10월 31일/)
  await user.click(dayCard().getByRole('button', { name: '＋ 이 날에 일정·할 일 추가' }))
  const add = within(await dialog('일정·할 일 추가'))
  expect(add.getByLabelText('날짜')).toHaveProperty('value', '2026-10-31')
  await user.click(add.getByRole('button', { name: '할 일' }))
  expect(add.queryByLabelText('시간 (선택)')).toBeNull()
  await user.type(add.getByLabelText('제목'), '자기소개서 초안 쓰기')
  await user.click(add.getByRole('button', { name: '추가' }))

  // 추가 창만 닫히고 그 날짜 창으로 돌아온다.
  await vi.waitFor(() => expect(screen.queryByRole('dialog', { name: '일정·할 일 추가' })).toBeNull())
  await dialog('10월 31일(토) 일정')
  expect(toastText()).toBe('10월 31일(토)에 할 일을 추가했어요')
  const todo = () => dayCard().getByRole('checkbox', { name: /자기소개서 초안 쓰기/ })
  expect(todo().getAttribute('aria-checked')).toBe('false')
  dayCard().getByText('내 할 일')
  await user.click(todo())
  expect(todo().getAttribute('aria-checked')).toBe('true')
  expect(stored()).toMatchObject([{ kind: 'todo', time: '', done: true }])
  expect(bar('10월 31일', '자기소개서 초안 쓰기').classList).toContain('done')

  await user.click(dayCard().getByRole('button', { name: '자기소개서 초안 쓰기 지우기' }))
  expect(dayCard().queryByText('자기소개서 초안 쓰기')).toBeNull()
  expect(stored()).toEqual([])
  expect(toastText()).toBe('할 일을 지웠어요 · 되돌리기')
  await user.click(screen.getByRole('button', { name: '되돌리기' }))
  dayCard().getByText('자기소개서 초안 쓰기')
  expect(onlyPlans(fetch)).toBe(true)
})

test('날짜 창에서 연 추가 창의 날짜를 바꾸면 추가한 뒤 그 날짜 창과 그 달로 간다', async () => {
  const user = userEvent.setup()
  await open()
  await user.click(cell('10월 31일'))
  await dialog(/^10월 31일/)
  await user.click(dayCard().getByRole('button', { name: '＋ 이 날에 일정·할 일 추가' }))
  const add = within(await dialog('일정·할 일 추가'))
  await user.type(add.getByLabelText('제목'), '학회 정기 모임')
  await user.clear(add.getByLabelText('날짜'))
  await user.type(add.getByLabelText('날짜'), '2026-11-03')
  await user.click(add.getByRole('button', { name: '추가' }))
  await screen.findByRole('dialog', { name: '11월 3일(화) 일정' })
  dayCard().getByText('학회 정기 모임')
  expect(shown(month())).toBe('11')
})

test('제목이나 날짜가 비면 추가하지 않는다', async () => {
  const user = userEvent.setup()
  await open()
  await user.click(screen.getByRole('button', { name: '일정·할 일 추가' }))
  const add = within(await dialog('일정·할 일 추가'))
  await user.type(add.getByLabelText('제목'), '   ')
  await user.click(add.getByRole('button', { name: '추가' }))
  expect(toastText()).toBe('제목을 적어 주세요')
  expect(document.activeElement).toBe(add.getByLabelText('제목'))
  await user.type(add.getByLabelText('제목'), '모임')
  await user.clear(add.getByLabelText('날짜'))
  await user.click(add.getByRole('button', { name: '추가' }))
  expect(toastText()).toBe('날짜를 골라 주세요')
  expect(stored()).toEqual([])
  await dialog('일정·할 일 추가')
})

test('100개가 있으면 101번째는 막는다', async () => {
  const user = userEvent.setup()
  seed(Array.from({ length: 100 }, (_, i) => mine(`m${i}`, '2026-09-01')))
  await open()
  await user.click(screen.getByRole('button', { name: '일정·할 일 추가' }))
  const add = within(await dialog('일정·할 일 추가'))
  await user.type(add.getByLabelText('제목'), '하나 더')
  await user.click(add.getByRole('button', { name: '추가' }))
  expect(toastText()).toBe('더 추가할 수 없어요')
  expect(stored()).toHaveLength(100)
})

test('담은 프로그램이 없어도 내 일정이 있으면 빈 화면 문구가 없고, 그 달 전체 창에도 보인다', async () => {
  const user = userEvent.setup()
  seed([mine('a', '2026-10-28', { time: '09:00' }), mine('b', '2026-10-28', { kind: 'todo', title: '가짜 할 일' }), mine('c', '2026-11-02')])
  await open({ programs: [], tasks: [] })
  expect(screen.queryByText('담은 프로그램이 없어요')).toBeNull()
  bar('10월 28일', '가짜 일정 a')
  await user.click(screen.getByRole('button', { name: '목록으로 보기' }))
  const m = within(await dialog('10월 전체 일정'))
  // 할 일 수에는 내 할 일도 센다. 시간이 없는 것이 앞이다.
  m.getByText('할 일 1개')
  const group = within(m.getByRole('group', { name: '10월 28일(수)' }))
  expect(group.getAllByText(/^가짜/).map((el) => el.textContent)).toEqual(['가짜 할 일', '가짜 일정 a'])
  expect(m.queryByText('가짜 일정 c')).toBeNull()
})

const strip = (day: string) => cell(day).closest('.cal-row')!.querySelector('.lane-strip') as HTMLElement

test('막대 줄 높이에 내 일정이 차지한 줄도 센다', async () => {
  // 10/14 주: 프로그램 막대 0번 줄, 10/14 할 일 1번 줄, 같은 날 내 일정이 2번 줄이다(넘치지 않음).
  seed([mine('a', '2026-10-14')])
  await open()
  expect(pos(bar('10월 14일', '가짜 일정 a'))).toBe('3,3,2')
  expect(strip('10월 14일').style.getPropertyValue('--lanes')).toBe('3')
})

test('담은 프로그램 없이 내 일정만 있는 주도 막대 한 줄을 둔다', async () => {
  seed([mine('a', '2026-10-28')])
  await open({ programs: [], tasks: [] })
  expect(strip('10월 28일').style.getPropertyValue('--lanes')).toBe('1')
})

test('다른 사람 번호의 일정은 보이지 않는다', async () => {
  localStorage.setItem('konnect:my-cal:8', JSON.stringify([mine('a', '2026-10-28')]))
  await open()
  expect(screen.queryByText('가짜 일정 a')).toBeNull()
})
