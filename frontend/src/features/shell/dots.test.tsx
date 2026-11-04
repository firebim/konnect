import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, type DataRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import alerts from '../../mocks/alerts.json'
import chat from '../../mocks/chat.json'
import gain from '../../mocks/gain.json'
import notices from '../../mocks/notices.json'
import plans from '../../mocks/plans.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import rankHistory from '../../mocks/rank-history.json'
import summary from '../../mocks/summary.json'
import { clearAlertSeen } from '../notify/alerts.ts'
import { refreshDots } from './Frame.tsx'
import { refreshWith } from './nav.ts'

// 채팅 점과 MY PAGE 내 활동(front.md F60·F89, shell 3-1절 '점', 3-9절, 4-6절). 화면 틀이 community 값(GET /api/community/summary)을
// 묻는 때와, 받은 값을 Chat 메뉴·MY PAGE 내 활동(내 리뷰, 경험 나누기)에 다는 것을 본다. 가짜 summary는 chat_dot·new_request가 참이고
// 대화 요청 3, 내 리뷰 2, 참여한 활동 4, 답을 기다리는 후배 1이다. 가짜 일정의 담은 프로그램은 2개다.
type Answer = { status?: number; body: unknown } | (() => Promise<Response>)
const NOT_LOGGED_IN: Answer = { status: 401, body: { detail: { code: 'not_logged_in' } } }

let router: DataRouter | undefined

// 가짜 서버. 경로마다 줄 응답이고 부를 때 읽으므로 시험 중에 바꿀 수 있다. 함수면 그 약속이 응답이다. 부른 경로는 돌려준 배열에 남는다.
function serve(answers: Record<string, Answer>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = /\/api(\/[^?]*)/.exec(input)?.[1] ?? input
      calls.push(path)
      const a = answers[path] ?? { status: 404, body: {} }
      if (typeof a === 'function') return a()
      return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

const base = (me: unknown = student): Record<string, Answer> => ({
  '/me': { body: me },
  '/programs': { body: notices },
  '/programs/gain': { body: gain },
  '/me/plans': { body: plans },
  '/me/rank-history': { body: rankHistory },
  '/community/summary': { body: summary },
  '/chat': { body: chat },
})

// 시험이 풀 때까지 기다리게 한 응답
function later() {
  let resolve!: (r: Response) => void
  const promise = new Promise<Response>((res) => (resolve = res))
  return { get: () => promise, resolve }
}

function open(path: string) {
  router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return router
}

const asked = (calls: string[]) => calls.filter((p) => p === '/community/summary').length
const menu = () => within(screen.getByRole('navigation', { name: '메뉴' }))
const chatLit = async () => within(await screen.findByRole('navigation', { name: '메뉴' })).findByRole('button', { name: 'Chat (새 글·요청 있음)' })
const myPage = () => screen.findByRole('heading', { name: 'MY PAGE' })
const where = () => router!.state.location.pathname + router!.state.location.search
const hidden = (on: boolean) => vi.spyOn(document, 'hidden', 'get').mockReturnValue(on)
const shown = () => act(() => void document.dispatchEvent(new Event('visibilitychange')))

beforeEach(() => {
  vi.stubGlobal('scrollTo', vi.fn())
  // 가짜 일정에 오늘·내일 할 일이 없는 날이라 달력 점이 꺼져 있다.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})

afterEach(() => {
  router?.dispose()
  router = undefined
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

test('앱 안 화면이 처음 보일 때 한 번 묻고, chat_dot이 참이면 Chat 메뉴에 점을 단다', async () => {
  const calls = serve(base())
  open('/ranking')
  expect(await chatLit()).toBeTruthy()
  expect(asked(calls)).toBe(1)
})

test.each([
  ['로그인', '/login', NOT_LOGGED_IN],
  ['온보딩', '/join', { body: { ...student, onboarded: false } }],
  ['찾을 수 없는 화면', '/nope', { body: student }],
])('%s에서는 묻지 않는다', async (_, path, me) => {
  const calls = serve({ ...base(), '/me': me as Answer })
  open(path)
  await waitFor(() => expect(calls).toContain('/me'))
  await act(() => new Promise((r) => setTimeout(r, 50)))
  expect(asked(calls)).toBe(0)
})

test('앱이 보이는 동안 30초마다 묻고, 보이지 않으면 묻지 않는다', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  const calls = serve(base())
  open('/ranking')
  await chatLit()
  act(() => vi.advanceTimersByTime(30_000))
  expect(asked(calls)).toBe(2)
  hidden(true)
  act(() => vi.advanceTimersByTime(30_000))
  expect(asked(calls)).toBe(2)
})

test('앱이 다시 보일 때 묻고, 숨을 때는 묻지 않는다', async () => {
  const calls = serve(base())
  open('/ranking')
  await chatLit()
  hidden(true)
  shown()
  expect(asked(calls)).toBe(1)
  hidden(false)
  shown()
  expect(asked(calls)).toBe(2)
})

test('물음 칸만 바뀌어도(채팅 탭) 묻는다', async () => {
  const calls = serve(base())
  open('/chat')
  await chatLit()
  await act(() => router!.navigate('/chat?tab=req'))
  await waitFor(() => expect(asked(calls)).toBe(2))
})

test('같은 주소에서 다시 받아 신분만 바뀌어도 community 값을 다시 묻는다', async () => {
  const answers = base()
  const calls = serve(answers)
  open('/ranking')
  await chatLit()
  answers['/me'] = { body: alumni }
  await act(() => refreshWith(async () => void (await router!.revalidate())))
  expect(await chatLit()).toBeTruthy()
  expect(asked(calls)).toBe(2)
})

test('주소가 바뀔 때 묻는다', async () => {
  const calls = serve(base())
  open('/ranking')
  await chatLit()
  await act(() => router!.navigate('/chat'))
  await waitFor(() => expect(asked(calls)).toBe(2))
})

test('onCountsChanged(refreshDots)면 바로 다시 묻고 받은 값으로 점을 바꾼다', async () => {
  const answers = base()
  const calls = serve(answers)
  open('/ranking')
  await chatLit()
  answers['/community/summary'] = { body: { ...summary, chat_dot: false } }
  act(() => refreshDots())
  expect(await menu().findByRole('button', { name: 'Chat' })).toBeTruthy()
  expect(asked(calls)).toBe(2)
})

test('묻다가 실패하면 토스트 없이 가진 값을 둔다', async () => {
  const answers = base()
  const calls = serve(answers)
  open('/ranking')
  await chatLit()
  answers['/community/summary'] = { status: 500, body: {} }
  act(() => refreshDots())
  await waitFor(() => expect(asked(calls)).toBe(2))
  await act(() => new Promise((r) => setTimeout(r, 50)))
  expect(menu().getByRole('button', { name: 'Chat (새 글·요청 있음)' })).toBeTruthy()
  expect(screen.getByRole('status').textContent).toBe('')
})

// 졸업생 Request 메뉴의 숫자 배지(front.md F69, 시안 v2 menuCount). summary의 waiting이고 10 이상이면 '9+', 0이면 없다.
test.each([
  [1, '1'],
  [9, '9'],
  [10, '9+'],
])('졸업생 Request 메뉴에 답을 기다리는 후배 %i명이면 숫자 %s를 달고 이름으로 수를 읽는다', async (waiting, shown) => {
  serve({ ...base(alumni), '/community/summary': { body: { ...summary, waiting } } })
  open('/ranking')
  const review = await within(await screen.findByRole('navigation', { name: '메뉴' })).findByRole('button', {
    name: `Request (답을 기다리는 후배 ${waiting}명)`,
  })
  expect(review.querySelector('.menu-count')?.textContent).toBe(shown)
  expect(review.querySelector('.menu-badge')).toBeNull()
})

test('답을 기다리는 후배가 없으면 Request 메뉴에 숫자가 없고, 재학생 메뉴에는 Request가 없다', async () => {
  serve({ ...base(alumni), '/community/summary': { body: { ...summary, waiting: 0 } } })
  open('/ranking')
  await chatLit()
  const review = menu().getByRole('button', { name: 'Request' })
  expect(review.querySelector('.menu-count')).toBeNull()
  router!.dispose()
  cleanup()
  serve(base())
  open('/ranking')
  await chatLit()
  expect(menu().queryByRole('button', { name: /^Request/ })).toBeNull()
  expect(document.querySelector('.menu-count')).toBeNull()
})

// MY PAGE '내 활동'(front.md F89, 시안 v2 myActsHtml): 내 리뷰 수와 답을 기다리는 후배 수는 화면 틀이 받은 값이다.
const actRow = (name: RegExp) => screen.getByRole('button', { name })

test('재학생 MY PAGE 내 활동은 내 리뷰 수와 답을 기다리는 후배 수를 보인다', async () => {
  serve(base())
  open('/me')
  await myPage()
  // 입구는 값을 받기 전에 '–'로 먼저 보이므로 받은 수가 보일 때까지 기다린다.
  const entry = (await screen.findByText('답을 기다리는 후배가 1명 있어요')).closest('button')!
  expect(entry.querySelector('.sn-count')!.textContent).toBe('1')
  expect(actRow(/^내 리뷰/).querySelector('.set-val')!.textContent).toBe('2개')
})

test('졸업생 MY PAGE 내 활동은 내 리뷰 줄 하나다', async () => {
  serve(base(alumni))
  open('/me')
  await myPage()
  await waitFor(() => expect(actRow(/^내 리뷰/).querySelector('.set-val')!.textContent).toBe('2개'))
  expect(screen.queryByRole('button', { name: /^경험 나누기/ })).toBeNull()
})

test('받기 전과 한 번도 받지 못했을 때는 내 활동의 수 자리가 –다', async () => {
  const counts = later()
  serve({ ...base(), '/community/summary': counts.get })
  open('/me')
  await myPage()
  await screen.findByRole('heading', { name: '내 활동', level: 2 })
  expect(actRow(/^내 리뷰/).querySelector('.set-val')!.textContent).toBe('–')
  expect(actRow(/^경험 나누기/).querySelector('.sn-count.none')!.textContent).toBe('–')
  await act(async () => counts.resolve(new Response('{}', { status: 500 })))
  expect(actRow(/^내 리뷰/).querySelector('.set-val')!.textContent).toBe('–')
  expect(actRow(/^경험 나누기/).querySelector('.sn-count.none')!.textContent).toBe('–')
})

test('MY PAGE는 기록을 함께 받고, 받지 못하면 화면 전체가 실패 안내다', async () => {
  const calls = serve({ ...base(), '/me/rank-history': { status: 500, body: {} } })
  open('/me')
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(calls).toContain('/me/rank-history')
  expect(screen.queryByText('입력하면 12건 판정')).toBeNull()
})

test.each([
  ['재학생 내 리뷰', student, /^내 리뷰/, '/me/reviews'],
  ['재학생 경험 나누기', student, /^경험 나누기/, '/share'],
  ['졸업생 내 리뷰', alumni, /^내 리뷰/, '/me/reviews'],
])('%s 줄을 누르면 그 화면을 기록에 쌓는다', async (_, me, name, to) => {
  serve(base(me))
  open('/me')
  await userEvent.click(await screen.findByRole('button', { name }))
  await waitFor(() => expect(where()).toBe(to))
  expect(router!.state.historyAction).toBe('PUSH')
})

test('내 리뷰는 제목이 있는 메뉴가 아닌 화면이고 뒤로면 MY PAGE다', async () => {
  serve(base())
  open('/me')
  await userEvent.click(await screen.findByRole('button', { name: /^내 리뷰/ }))
  expect(await screen.findByRole('banner')).toBeTruthy()
  expect(within(screen.getByRole('banner')).getByRole('heading', { name: '내 리뷰' })).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: '뒤로' }))
  expect(await myPage()).toBeTruthy()
})

// 종 점(front.md F63 ②, notify 3-4절). 가짜 alerts.json에는 안 읽은 줄이 있고, 시험마다 이 기기의 값을 지우고 시작한다.
const bell = (name: string) => screen.findByRole('button', { name })
const alertsAsked = (calls: string[]) => calls.filter((p) => p === '/alerts').length

test('종 점은 community 값과 같은 때에 묻고, 새 알림이 있으면 점과 이름을 단다', async () => {
  clearAlertSeen()
  const calls = serve({ ...base(), '/alerts': { body: alerts } })
  open('/ranking')
  expect((await bell('알림 (새 알림 있음)')).querySelector('.bell-dot')).toBeTruthy()
  await act(() => router!.navigate('/chat'))
  await waitFor(() => expect(asked(calls)).toBe(2))
  expect(alertsAsked(calls)).toBe(2)
})

test('알림함에 들어갔다 나오면 다시 묻기를 기다리지 않고 종 점이 꺼져 있다', async () => {
  clearAlertSeen()
  // 처음 종 점과 알림함 loader만 받고, 그 뒤 다시 묻기는 모두 실패한다.
  let n = 0
  serve({ ...base(), '/alerts': async () => Response.json(++n <= 2 ? alerts : {}, { status: n <= 2 ? 200 : 500 }) })
  open('/ranking')
  await userEvent.click(await bell('알림 (새 알림 있음)'))
  // 라우터 상태가 아니라 알림함이 그려진 것을 기다린다(라우터는 화면을 transition으로 바꾼다).
  await screen.findByRole('heading', { name: '알림' })
  await act(() => router!.navigate(-1))
  const off = await bell('알림')
  expect(off.querySelector('.bell-dot')).toBeNull()
})

test('종 점을 묻다가 실패하면 토스트 없이 가진 값을 둔다', async () => {
  clearAlertSeen()
  const answers = { ...base(), '/alerts': { body: alerts } as Answer }
  const calls = serve(answers)
  open('/ranking')
  await bell('알림 (새 알림 있음)')
  answers['/alerts'] = { status: 500, body: {} }
  act(() => refreshDots())
  await waitFor(() => expect(alertsAsked(calls)).toBe(2))
  await act(() => new Promise((r) => setTimeout(r, 50)))
  expect(screen.getByRole('button', { name: '알림 (새 알림 있음)' })).toBeTruthy()
  expect(screen.getByRole('status').textContent).toBe('')
})
