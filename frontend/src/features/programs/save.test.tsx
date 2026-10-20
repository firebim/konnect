import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import notices from '../../mocks/notices.json'
import student from '../../mocks/profile.json'
import program from '../../mocks/program.json'
import { resetHomeView } from './Home.tsx'

// 별로 담기(front.md F17 ①, programs 3-7절). 앱의 주소 표로 연다. 오늘은 한국 날짜 2026-10-19다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-19T12:00:00+09:00'))
  resetHomeView()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }
type Reply = Answer | ((body: Record<string, unknown>) => Answer | Promise<Answer>)

// 가짜 서버. '방법 경로'마다 줄 응답이고 없으면 404다. 보낸 요청은 '방법 경로 본문'으로 calls에 남는다.
function serve(answers: Record<string, Reply>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method ?? 'GET'} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push(init?.body ? `${key} ${init.body}` : key)
      const a = answers[key]
      const { status = 200, body } = typeof a === 'function' ? await a(init?.body && JSON.parse(init.body as string)) : (a ?? { status: 404, body: {} })
      return Response.json(body, { status })
    }),
  )
  return calls
}

const HOME = { 'GET /me': { body: student }, 'GET /programs': { body: notices } }

function open(path: string) {
  render(<App router={createMemoryRouter(routes, { initialEntries: [path] })} />)
}

const star = (name: string) => screen.getByRole('button', { name })
const savedTab = () => screen.getByRole('tab', { name: /^관심/ })
const toastText = () => document.querySelector('.toast')?.textContent

test('목록 카드의 별을 누르면 별·관심 탭 건수를 먼저 바꾸고 PUT …/save {"notify":true}를 보내며 "관심 프로그램에 담았어요"다', async () => {
  const calls = serve({ ...HOME, 'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } } })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  expect(star('학과 학습 도우미 모집 담기 해제').getAttribute('aria-pressed')).toBe('true')
  expect(savedTab().textContent).toBe('관심 3')
  expect(toastText()).toBe('관심 프로그램에 담았어요')
  await waitFor(() => expect(calls).toContain('PUT /programs/41502/save {"notify":true}'))
})

test('마이페이지 마감 알림이 꺼져 있으면 담을 때 안내와 켜기가 붙고, 켜기는 PATCH /api/me 뒤 "마감 알림을 켰어요"이며 그 뒤로는 붙지 않는다', async () => {
  const me = { ...student, notify_deadline: false }
  const calls = serve({
    'GET /me': () => ({ body: me }),
    'GET /programs': { body: notices },
    'PATCH /me': (b) => {
      Object.assign(me, b)
      return { body: me }
    },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
    'PUT /programs/41561/save': { body: { saved: true, notify: true, saved_count: 2 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  expect(toastText()).toBe('관심 프로그램에 담았어요 · 마이페이지에서 마감 알림을 켜야 받아요 · 켜기')
  await userEvent.click(screen.getByRole('button', { name: '켜기' }))
  await waitFor(() => expect(toastText()).toBe('마감 알림을 켰어요'))
  expect(calls).toContain('PATCH /me {"notify_deadline":true}')
  // 내 정보를 다시 받아도 담은 별은 그대로다.
  await waitFor(() => expect(calls.filter((c) => c === 'GET /me')).toHaveLength(2))
  expect(star('학과 학습 도우미 모집 담기 해제')).toBeTruthy()
  await userEvent.click(star('전공 학술제 발표팀 모집 관심 프로그램에 담기'))
  expect(toastText()).toBe('관심 프로그램에 담았어요')
})

test('담은 별을 누르면 DELETE와 "담기를 해제했어요 · 되돌리기"이고, 되돌리기는 해제 전 알림 값으로 다시 담는다', async () => {
  const calls = serve({
    ...HOME,
    'DELETE /programs/41290/save': { body: { saved: false, notify: null, saved_count: 24 } },
    'PUT /programs/41290/save': (b) => ({ body: { saved: true, notify: b.notify, saved_count: 25 } }),
  })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2학기 교환학생 추가 선발 담기 해제'))
  // 관심 탭에서 빠진 카드의 별에 있던 초점은 남은 별로 옮긴다.
  expect(screen.queryByRole('button', { name: /^2학기 교환학생 추가 선발 / })).toBeNull()
  expect(document.activeElement).toBe(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제'))
  expect(savedTab().textContent).toBe('관심 1')
  expect(toastText()).toBe('담기를 해제했어요 · 되돌리기')
  await waitFor(() => expect(calls).toContain('DELETE /programs/41290/save'))
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(star('2학기 교환학생 추가 선발 담기 해제')).toBeTruthy()
  await waitFor(() => expect(calls).toContain('PUT /programs/41290/save {"notify":false}'))
})

test('저장에 실패하면 별·담은 인원·관심 탭 건수를 되돌리고 "저장하지 못했어요. 다시 시도해 주세요"다', async () => {
  let fail = () => {}
  serve({
    ...HOME,
    'DELETE /programs/41230/save': () => new Promise<Answer>((r) => (fail = () => r({ status: 500, body: {} }))),
  })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제'))
  expect(savedTab().textContent).toBe('관심 1')
  await act(async () => fail())
  await waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제').getAttribute('aria-pressed')).toBe('true')
  expect(savedTab().textContent).toBe('관심 2')
  expect(screen.getAllByRole('img', { name: /담은 인원 14명$/ })).toHaveLength(1)
})

test('맞춤 추천 카드의 별도 목록의 별과 같게 담고, 담은 프로그램은 추천에서 빠지며 초점은 첫 장의 별로 간다', async () => {
  const done = { body: { saved: true, notify: true, saved_count: 7 } }
  const calls = serve({ ...HOME, 'PUT /programs/41520/save': done, 'PUT /programs/41533/save': done, 'PUT /programs/41547/save': done })
  open('/')
  const rec = await screen.findByRole('region', { name: '맞춤 추천' })
  const stars = () => within(rec).getAllByRole('button', { name: / 관심 프로그램에 담기$/ })
  // 둘째 장의 별. 추천이 바뀌면 첫 장부터 보이므로(DIFF-279) 초점도 첫 장으로 간다.
  const title = stars()[1].getAttribute('aria-label')!.replace(' 관심 프로그램에 담기', '')
  const id = notices.items.find((p) => p.title === title)!.id
  await userEvent.click(stars()[1])
  expect(within(rec).queryByRole('link', { name: new RegExp(title) })).toBeNull()
  expect(document.activeElement).toBe(stars()[0])
  expect(toastText()).toBe('관심 프로그램에 담았어요')
  await waitFor(() => expect(calls).toContain(`PUT /programs/${id}/save {"notify":true}`))
})

test('맞춤 추천의 마지막 장을 담아 추천 칸이 없어지면 초점은 고른 탭으로 간다', async () => {
  const done = { body: { saved: true, notify: true, saved_count: 7 } }
  serve({ ...HOME, 'PUT /programs/41520/save': done, 'PUT /programs/41533/save': done, 'PUT /programs/41547/save': done })
  open('/')
  const rec = await screen.findByRole('region', { name: '맞춤 추천' })
  for (let n = 0; n < 3; n++) await userEvent.click(within(rec).getAllByRole('button', { name: / 관심 프로그램에 담기$/ })[0])
  expect(screen.queryByRole('region', { name: '맞춤 추천' })).toBeNull()
  expect(document.activeElement).toBe(screen.getByRole('tab', { name: /^전체/ }))
})

test('관심 탭의 마지막 카드를 해제하면 초점은 빈 안내로 간다', async () => {
  serve({
    ...HOME,
    'DELETE /programs/41230/save': { body: { saved: false, notify: null, saved_count: 13 } },
    'DELETE /programs/41290/save': { body: { saved: false, notify: null, saved_count: 24 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2학기 교환학생 추가 선발 담기 해제'))
  await userEvent.click(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제'))
  expect(document.activeElement).toBe(document.querySelector('.list-empty'))
  expect(document.activeElement?.textContent).toContain('담은 프로그램이 없어요')
})

test('같은 별을 빨리 두 번 누르면 요청을 누른 차례대로 하나씩 보내고, 둘 다 실패하면 처음 값으로 되돌린다', async () => {
  const fails: (() => void)[] = []
  const later = () => new Promise<Answer>((r) => fails.push(() => r({ status: 500, body: {} })))
  const calls = serve({ ...HOME, 'DELETE /programs/41230/save': later, 'PUT /programs/41230/save': later })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제' }))
  await userEvent.click(star('2026학년도 2학기 교내 근로장학생 추가 모집 관심 프로그램에 담기'))
  expect(calls.filter((c) => c.includes('/programs/41230/save'))).toEqual(['DELETE /programs/41230/save'])
  // 앞 요청이 실패해도 뒤에 누른 것이 화면을 정하므로 그대로이고 토스트도 바꾸지 않는다.
  await act(async () => fails[0]())
  await waitFor(() => expect(calls).toContain('PUT /programs/41230/save {"notify":true}'))
  expect(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제')).toBeTruthy()
  expect(toastText()).toBe('관심 프로그램에 담았어요')
  await act(async () => fails[1]())
  await waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제').getAttribute('aria-pressed')).toBe('true')
})

test('저장에 성공하면 담은 인원을 응답의 saved_count로 바꾼다', async () => {
  serve({
    ...HOME,
    'DELETE /programs/41290/save': { body: { saved: false, notify: null, saved_count: 20 } },
    'PUT /programs/41290/save': { body: { saved: true, notify: false, saved_count: 31 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2학기 교환학생 추가 선발 담기 해제'))
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(await screen.findByRole('img', { name: /담은 인원 31명$/ })).toBeTruthy()
})

test('졸업생 전용 막힘(403 students_only)이면 되돌리고 토스트는 바꾸지 않는다', async () => {
  serve({ ...HOME, 'PUT /programs/41502/save': { status: 403, body: { detail: { code: 'students_only' } } } })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await waitFor(() => expect(star('학과 학습 도우미 모집 관심 프로그램에 담기').getAttribute('aria-pressed')).toBe('false'))
  expect(toastText()).toBe('관심 프로그램에 담았어요')
})

test('켜기가 실패하면 "저장하지 못했어요. 다시 시도해 주세요"다', async () => {
  serve({
    'GET /me': { body: { ...student, notify_deadline: false } },
    'GET /programs': { body: notices },
    'PATCH /me': { status: 500, body: {} },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await userEvent.click(screen.getByRole('button', { name: '켜기' }))
  await waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
})

test('대신 지원 카드의 별도 목록의 별과 같게 담는다', async () => {
  const calls = serve({
    'GET /me': { body: student },
    'GET /programs/41230': { body: program },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
  })
  open('/programs/41230')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  expect(star('학과 학습 도우미 모집 담기 해제').getAttribute('aria-pressed')).toBe('true')
  expect(toastText()).toBe('관심 프로그램에 담았어요')
  await waitFor(() => expect(calls).toContain('PUT /programs/41502/save {"notify":true}'))
})
