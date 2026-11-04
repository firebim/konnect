import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { AlertItem } from '../../api/types.ts'
import alertsAlumni from '../../mocks/alerts-alumni.json'
import alertsEmpty from '../../mocks/alerts-empty.json'
import alerts from '../../mocks/alerts.json'
import experience from '../../mocks/experience.json'
import notices from '../../mocks/notices.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import program from '../../mocks/program.json'
import reviews from '../../mocks/reviews.json'
import seniors from '../../mocks/seniors.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { resetHomeView } from '../programs/Home.tsx'

// 알림함(front.md F63 ①, notify 3-1·3-3·3-6절). 앱의 주소 표로 연다. 지금은 명세 예시처럼 한국 시각 2026-10-27(화) 15:00이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-27T15:00:00+09:00'))
  resetHomeView()
})
afterEach(async () => {
  // 토스트는 모듈 전역이라 남으면 다음 시험의 화면에 다시 보인다. 시험이 띄운 토스트(1.8초)가 닫히기를 기다린다.
  await waitFor(() => expect(toastText()).toBeUndefined(), { timeout: 3000 })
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

const STUDENT = { 'GET /me': { body: student }, 'GET /alerts': { body: alerts } }
// 상세는 프로그램과 참여 경험을 함께 받고, 리뷰·사람이 있으면 선배 경험 카드의 참여 리뷰·선배 목록도 받는다.
const EXPERIENCE = {
  'GET /programs/41601/experience': { body: experience },
  'GET /programs/41601/reviews': { body: reviews },
  'GET /programs/41601/seniors': { body: seniors },
}
const DETAIL = { 'GET /programs/41601': { body: { ...program, id: 41601 } }, ...EXPERIENCE }

function open(path = '/alerts') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return router
}

const item = (key: string, at: string): AlertItem => ({
  key,
  kind: 'msg',
  label: '새 메시지',
  title: key,
  sub: '내용',
  category: null,
  at,
  read: true,
  link: '/chat/1',
})
// 제목으로 찾은 줄(버튼)
const row = (title: string) => screen.getByText(title).closest('button')!
const isNew = (title: string) => row(title).classList.contains('new')
const toastText = () => document.querySelector('.toast')?.textContent
const OFF = '마감 알림이 꺼져 있어요'

test('묶음은 오늘·이번 주(오늘을 뺀 지난 6일)·지난 알림 순이고 줄은 받은 순서 그대로다', async () => {
  serve({
    ...STUDENT,
    'GET /alerts': {
      body: {
        items: [item('a', '2026-10-27T14:05:00+09:00'), item('b', '2026-10-21T10:00:00+09:00'), item('c', '2026-10-20T23:59:00+09:00')],
      },
    },
  })
  open()
  await screen.findByText('a')
  expect(screen.getAllByText(/^(오늘|이번 주|지난 알림|a|b|c)$/).map((e) => e.textContent)).toEqual(['오늘', 'a', '이번 주', 'b', '지난 알림', 'c'])
})

test('줄이 없는 묶음은 제목도 없다', async () => {
  serve({ ...STUDENT, 'GET /alerts': { body: { items: [item('a', '2026-10-27T14:05:00+09:00')] } } })
  open()
  await screen.findByText('a')
  expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['오늘'])
})

test('줄은 이름표·제목·아래 글·온 시각을 보이고 종류 이름을 al- 붙인 그림 클래스로 단다', async () => {
  serve(STUDENT)
  open()
  const msg = (await screen.findByText('김하늘 선배')).closest('button')!
  expect(within(msg).getByText('새 메시지')).toBeTruthy()
  expect(within(msg).getByText('제 경우에는 마감 일주일 전에 서류를 다 준비해 뒀어요.')).toBeTruthy()
  expect(within(msg).getByText('55분 전')).toBeTruthy()
  expect(msg.querySelector('.al-ic')?.className).toBe('al-ic al-msg')
  expect(row('2026학년도 2학기 교내 근로장학생 추가 모집 마감이 3일 남았어요').querySelector('.al-ic')?.className).toBe('al-ic al-due')
  // 오래된 줄의 시각: 5일 전, 19일 전(날짜)
  expect(within(row('박나래 선배')).getByText('5일 전')).toBeTruthy()
  expect(within(row('정다은 선배')).getByText('10월 8일(목)')).toBeTruthy()
})

test('새 프로그램의 아래 글은 카테고리 이름이 그 색 글자로 앞에 붙고, 다른 종류는 붙지 않는다', async () => {
  serve(STUDENT)
  open()
  await screen.findByText('김하늘 선배')
  const sub = within(row('겨울 계절학기 학습 튜터 모집')).getByText('장학').parentElement!
  expect(within(sub).getByText('장학').className).toBe('cat-word cat-sch')
  expect(sub.textContent).toBe('장학 · 교수학습지원센터 · 11월 6일(금)까지')
  expect(row('김하늘 선배').querySelector('.cat-word')).toBeNull()
})

test('카테고리 표에 없는 키면 이름도 구분점도 붙이지 않는다', async () => {
  const rec = { ...item('rec:1', '2026-10-27T12:00:00+09:00'), kind: 'rec', category: 'zzz', sub: '교수학습지원센터 · 11월 6일(금)까지' }
  serve({ ...STUDENT, 'GET /alerts': { body: { items: [rec] } } })
  open()
  expect(await screen.findByText('교수학습지원센터 · 11월 6일(금)까지')).toBeTruthy()
})

test('안 읽은 줄만 파란 바탕(new)이고, 화면 읽기 프로그램에는 "읽지 않음"으로 읽힌다', async () => {
  serve(STUDENT)
  open()
  await screen.findByText('김하늘 선배')
  expect(isNew('김하늘 선배')).toBe(true)
  expect(isNew('김하늘 선배가 대화 요청을 수락했어요')).toBe(false)
  expect(within(row('김하늘 선배')).getByText('읽지 않음')).toBeTruthy()
  expect(within(row('김하늘 선배가 대화 요청을 수락했어요')).queryByText('읽지 않음')).toBeNull()
})

test('누르면 먼저 흰 바탕으로 바꾸고 POST /api/alerts/read를 보내며, 그 응답을 기다리지 않고 link로 간다', async () => {
  let arrive = () => {}
  const calls = serve({
    ...STUDENT,
    ...EXPERIENCE,
    'POST /alerts/read': () => new Promise(() => {}), // 끝내 오지 않는다
    'GET /programs/41601': () =>
      new Promise((resolve) => {
        arrive = () => resolve({ body: { ...program, id: 41601 } })
      }),
  })
  const router = open()
  await userEvent.click(await screen.findByText('겨울 계절학기 학습 튜터 모집'))
  expect(isNew('겨울 계절학기 학습 튜터 모집')).toBe(false)
  expect(within(row('겨울 계절학기 학습 튜터 모집')).queryByText('읽지 않음')).toBeNull()
  expect(calls).toContain(`POST /alerts/read {"me_id":${student.id},"key":"rec:41601"}`)
  // 가는 곳의 데이터를 받는 중이라 아직 알림함이다.
  expect(router.state.location.pathname).toBe('/alerts')
  arrive()
  await waitFor(() => expect(router.state.location.pathname).toBe('/programs/41601'))
})

// 문의·피드백 답 알림(v2-1106.md 4절): 갈 곳(link)이 없어 누르면 읽음만 적고 알림함에 머문다.
test('문의 답 알림은 채팅 그림이고, 누르면 읽음만 적고 알림함에 머문다', async () => {
  const fb = { ...item('feedback:7', '2026-10-27T14:00:00+09:00'), kind: 'feedback', label: '문의 답변', title: '문의에 답했어요', sub: '확인했어요', read: false, link: null }
  const calls = serve({ ...STUDENT, 'GET /alerts': { body: { items: [fb] } }, 'POST /alerts/read': { status: 204, body: null } })
  const router = open()
  await userEvent.click(await screen.findByText('문의에 답했어요'))
  expect(row('문의에 답했어요').querySelector('.al-ic')?.className).toBe('al-ic al-feedback')
  expect(row('문의에 답했어요').querySelector('.al-ic path')).not.toBeNull()
  expect(isNew('문의에 답했어요')).toBe(false)
  await waitFor(() => expect(calls).toContain(`POST /alerts/read {"me_id":${student.id},"key":"feedback:7"}`))
  expect(router.state.location.pathname).toBe('/alerts')
})

test('읽음을 적지 못해도 토스트 없이 간다', async () => {
  let posted = false
  serve({
    ...STUDENT,
    ...DETAIL,
    'POST /alerts/read': () => {
      posted = true
      return { status: 500, body: {} }
    },
  })
  const router = open()
  await userEvent.click(await screen.findByText('겨울 계절학기 학습 튜터 모집'))
  await waitFor(() => expect(posted).toBe(true))
  // 실패 응답을 다 받아 처리할 때까지 잠시 기다린 뒤에도 토스트가 없어야 한다.
  await act(() => new Promise((resolve) => setTimeout(resolve, 50)))
  await waitFor(() => expect(router.state.location.pathname).toBe('/programs/41601'))
  expect(toastText()).toBeUndefined()
})

test('다른 탭에서 계정이 바뀌어 읽음을 적지 못하면(409) 그래도 가되 계정 안내 토스트를 띄운다', async () => {
  serve({ ...STUDENT, ...DETAIL, 'POST /alerts/read': { status: 409, body: { detail: { code: 'account_changed' } } } })
  const router = open()
  await userEvent.click(await screen.findByText('겨울 계절학기 학습 튜터 모집'))
  await waitFor(() => expect(toastText()).toBe(ACCOUNT_CHANGED))
  await waitFor(() => expect(router.state.location.pathname).toBe('/programs/41601'))
})

test('알림이 없으면 재학생에게는 담기 안내를 보인다', async () => {
  serve({ ...STUDENT, 'GET /alerts': { body: alertsEmpty } })
  open()
  expect(await screen.findByText('새 알림이 없어요')).toBeTruthy()
  expect(screen.getByText('관심 프로그램을 담으면 마감과 준비할 일을 여기서 알려드려요')).toBeTruthy()
  expect(screen.queryByRole('heading', { level: 2 })).toBeNull()
})

test('알림이 없으면 졸업생에게는 후배 안내를 보인다', async () => {
  serve({ 'GET /me': { body: alumni }, 'GET /alerts': { body: alertsEmpty } })
  open()
  expect(await screen.findByText('새 알림이 없어요')).toBeTruthy()
  expect(screen.getByText('후배가 질문을 보내거나 메시지가 오면 여기서 알려드려요')).toBeTruthy()
})

test('졸업생의 알림함에는 새 질문과 새 메시지가 보이고 마감 알림 상자는 없다', async () => {
  serve({ 'GET /me': { body: alumni }, 'GET /alerts': { body: alertsAlumni } })
  open()
  expect(await screen.findByText('익명 후배 · 기타 질문')).toBeTruthy()
  expect(isNew('익명 후배 · 기타 질문')).toBe(true)
  expect(screen.queryByText(OFF)).toBeNull()
})

test('재학생이고 마감 알림이 꺼져 있으면 "마감 알림이 꺼져 있어요"와 켜기가 있다', async () => {
  serve({ ...STUDENT, 'GET /me': { body: { ...student, notify_deadline: false } } })
  open()
  expect(await screen.findByText(OFF)).toBeTruthy()
  expect(screen.getByRole('button', { name: '켜기' })).toBeTruthy()
})

test('마감 알림이 켜져 있으면 상자가 없다', async () => {
  serve(STUDENT)
  open()
  await screen.findByText('김하늘 선배')
  expect(screen.queryByText(OFF)).toBeNull()
})

test('상자는 알림이 없는 화면에도 그대로 있다', async () => {
  serve({ 'GET /me': { body: { ...student, notify_deadline: false } }, 'GET /alerts': { body: alertsEmpty } })
  open()
  expect(await screen.findByText('새 알림이 없어요')).toBeTruthy()
  expect(screen.getByText(OFF)).toBeTruthy()
})

test("'켜기'는 PATCH /api/me 뒤 \"마감 알림을 켰어요\"이고, 상자가 사라지며 목록을 다시 받는다", async () => {
  const me = { ...student, notify_deadline: false }
  const calls = serve({
    ...STUDENT,
    'GET /me': () => ({ body: me }),
    'PATCH /me': (b) => {
      Object.assign(me, b)
      return { body: me }
    },
  })
  open()
  await userEvent.click(await screen.findByRole('button', { name: '켜기' }))
  await waitFor(() => expect(screen.queryByText(OFF)).toBeNull())
  expect(calls).toContain(`PATCH /me {"me_id":${student.id},"notify_deadline":true}`)
  expect(toastText()).toBe('마감 알림을 켰어요')
  // 화면 틀의 종 점(F63 ②)도 처음에 한 번 GET /alerts를 묻는다.
  expect(calls.filter((c) => c === 'GET /alerts')).toHaveLength(3)
  // 누른 버튼이 사라져도 초점이 body로 떨어지지 않고 화면 자리에 있다.
  expect(document.activeElement).toBe(document.getElementById('screen'))
})

test("'켜기'를 저장하는 동안 초점을 다른 곳으로 옮겼으면 성공해도 끌어오지 않는다", async () => {
  const me = { ...student, notify_deadline: false }
  let finish = () => {}
  serve({
    ...STUDENT,
    'GET /me': () => ({ body: me }),
    'PATCH /me': (b) =>
      new Promise<Answer>((resolve) => {
        finish = () => {
          Object.assign(me, b)
          resolve({ body: me })
        }
      }),
  })
  open()
  await userEvent.click(await screen.findByRole('button', { name: '켜기' }))
  row('김하늘 선배').focus()
  finish()
  await waitFor(() => expect(screen.queryByText(OFF)).toBeNull())
  expect(document.activeElement).toBe(row('김하늘 선배'))
})

test("'켜기'를 저장하는 동안 다시 눌러도 한 번만 보낸다", async () => {
  const me = { ...student, notify_deadline: false }
  let finish = () => {}
  const calls = serve({
    ...STUDENT,
    'GET /me': () => ({ body: me }),
    'PATCH /me': (b) =>
      new Promise<Answer>((resolve) => {
        finish = () => {
          Object.assign(me, b)
          resolve({ body: me })
        }
      }),
  })
  open()
  const on = await screen.findByRole('button', { name: '켜기' })
  await userEvent.click(on)
  await userEvent.click(on)
  finish()
  await waitFor(() => expect(screen.queryByText(OFF)).toBeNull())
  expect(calls.filter((c) => c.startsWith('PATCH /me'))).toHaveLength(1)
})

test("'켜기'를 저장하지 못하면 상자를 두고 저장 실패 토스트를 띄운다", async () => {
  const calls = serve({
    ...STUDENT,
    'GET /me': { body: { ...student, notify_deadline: false } },
    'PATCH /me': { status: 500, body: {} },
  })
  open()
  await userEvent.click(await screen.findByRole('button', { name: '켜기' }))
  await waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(screen.getByText(OFF)).toBeTruthy()
  // 화면 틀의 종 점(F63 ②)도 처음에 한 번 GET /alerts를 묻는다.
  expect(calls.filter((c) => c === 'GET /alerts')).toHaveLength(2)
})

test("'켜기'가 다른 계정으로 바뀌었다는 409로 거절되면 상자를 두고 그 토스트를 띄운다", async () => {
  serve({
    ...STUDENT,
    'GET /me': { body: { ...student, notify_deadline: false } },
    'PATCH /me': { status: 409, body: { detail: { code: 'account_changed' } } },
  })
  open()
  await userEvent.click(await screen.findByRole('button', { name: '켜기' }))
  await waitFor(() => expect(toastText()).toBe('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요'))
  expect(screen.getByText(OFF)).toBeTruthy()
})

test('다른 화면에서 알림함으로 옮길 때 0.3초가 넘게 걸리면 화면 자리가 "불러오는 중이에요"다', async () => {
  let arrive = () => {}
  serve({
    ...STUDENT,
    'GET /programs': { body: notices },
    'GET /alerts': () =>
      new Promise<Answer>((resolve) => {
        arrive = () => resolve({ body: alerts })
      }),
  })
  const router = open('/')
  await screen.findByText(notices.items[0].title)
  act(() => {
    void router.navigate('/alerts')
  })
  expect(await screen.findByText('불러오는 중이에요')).toBeTruthy()
  arrive()
  expect(await screen.findByText('김하늘 선배')).toBeTruthy()
})

test('처음 받기가 실패하면 "알림을 불러오지 못했어요"와 다시 시도이고, 토스트는 없다', async () => {
  let ok = false
  serve({ ...STUDENT, 'GET /alerts': () => (ok ? { body: alerts } : { status: 500, body: {} }) })
  open()
  expect(await screen.findByText('알림을 불러오지 못했어요')).toBeTruthy()
  expect(toastText()).toBeUndefined()
  ok = true
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await screen.findByText('김하늘 선배')).toBeTruthy()
})
