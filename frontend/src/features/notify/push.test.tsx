import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, onTestFinished, test, vi, type Mock } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { Me } from '../../api/types.ts'
import alertsEmpty from '../../mocks/alerts-empty.json'
import experienceEmpty from '../../mocks/experience-empty.json'
import notices from '../../mocks/notices.json'
import student from '../../mocks/profile.json'
import program from '../../mocks/program.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { DeadlineAlertGroup } from '../account/MyPage.tsx'
import { resetHomeView } from '../programs/Home.tsx'
import { refreshWith } from '../shell/nav.ts'
import { askPush, pushEndpoint, pushState, syncPush } from './push.ts'

// 휴대폰 알림 다시 구독과 구독 끊기(front.md F64 ①, notify 3-9절, shell 4-2절). 앱의 주소 표로 연다.
// jsdom에는 서비스 워커·PushManager·Notification이 없어 가짜로 둔다.
type Answer = { status?: number; body?: unknown }
const NOT_LOGGED_IN: Answer = { status: 401, body: { detail: { code: 'not_logged_in' } } }
// URL용 base64의 '-'·'_'도 바이트로 바꾸는지 본다. 'AQID-_8'은 [1, 2, 3, 0xfb, 0xff]다.
const KEY = { public_key: 'AQID-_8', deadline_push: false }
const STUDENT: Record<string, Answer> = {
  'GET /me': { body: student },
  'GET /programs': { body: notices },
  'GET /push/key': { body: KEY },
  'PUT /push/subs': { status: 204 },
}

// 가짜 서버. '방법 경로'마다 줄 응답이고 없으면 404다. 부를 때 읽으므로 시험 중에 바꿀 수 있다.
function serve(answers: Record<string, Answer>) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method ?? 'GET'} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      const { status = 200, body = {} } = answers[key] ?? { status: 404 }
      return new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

const fakeSub = (endpoint: string) => ({
  endpoint,
  toJSON: () => ({ endpoint, expirationTime: null, keys: { p256dh: 'BFakeP256dhKey0000', auth: 'FakeAuth0000' } }),
})
const SUB = fakeSub('https://fcm.googleapis.com/fcm/send/fake-endpoint-0001')
// PUT /api/push/subs의 본문: 구독 JSON에 화면이 아는 내 계정 번호를 더한 것(notify 6-5절)
const subBody = (sub: typeof SUB, me_id = student.id) => ({ ...sub.toJSON(), me_id })
const CHANGED: Answer = { status: 409, body: { detail: { code: 'account_changed' } } }

type Device = {
  permission?: NotificationPermission
  answer?: NotificationPermission
  sub?: typeof SUB | null
  push?: boolean
  ua?: string
  touch?: number
  home?: boolean
}

// 이 기기. sub는 이미 있는 구독(없으면 null)이다. push가 거짓이면 PushManager·Notification이 없다(홈 화면에 추가하지 않은 아이폰).
// answer는 허락 창에서 고르는 답이다. ua·touch·home은 기기 이름, 터치 점 수, 홈 화면 앱(navigator.standalone)이다.
function device({ permission = 'granted', answer = 'granted', sub = SUB, push = true, ua, touch, home }: Device = {}) {
  const made = fakeSub('https://fcm.googleapis.com/fcm/send/fake-endpoint-0002')
  const reg = { pushManager: { getSubscription: vi.fn(async () => sub), subscribe: vi.fn(async () => made) } }
  const sw = { register: vi.fn(async () => reg), ready: Promise.resolve(reg), getRegistration: vi.fn(async () => reg) }
  const note = { permission, requestPermission: vi.fn(async () => (note.permission = answer)) }
  Object.defineProperty(navigator, 'serviceWorker', { value: sw, configurable: true })
  if (push) {
    vi.stubGlobal('PushManager', class {})
    vi.stubGlobal('Notification', note)
  }
  if (ua) Object.defineProperty(navigator, 'userAgent', { value: ua, configurable: true })
  if (touch) Object.defineProperty(navigator, 'maxTouchPoints', { value: touch, configurable: true })
  if (home) Object.defineProperty(navigator, 'standalone', { value: true, configurable: true })
  return { sw, reg, made, note }
}

function open(path = '/') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return router
}

const home = () => screen.findByText(notices.items[0].title)
const start = () => screen.findByRole('button', { name: '이메일로 로그인' })
const sent = (calls: { key: string; body: unknown }[], key: string) => calls.filter((c) => c.key === key).map((c) => c.body)
// 기다리지 않고 보낸 요청이 다 끝나도록 미뤄 둔 일을 돌린다.
const settle = () => act(() => new Promise((r) => setTimeout(r, 0)))

const toastText = () => document.querySelector('.toast')?.textContent

afterEach(async () => {
  // 토스트는 모듈 전역이라 남으면 다음 시험의 화면에 다시 보인다. 시험이 띄운 토스트가 닫히기를 기다린다.
  // waitFor는 진짜 시계로 기다리므로 가짜 시계를 쓴 시험 뒤에는 먼저 되돌린다.
  vi.useRealTimers()
  await waitFor(() => expect(toastText()).toBeUndefined(), { timeout: 5000 })
  for (const key of ['serviceWorker', 'userAgent', 'maxTouchPoints', 'standalone']) delete (navigator as unknown as Record<string, unknown>)[key]
  localStorage.clear()
  vi.unstubAllGlobals()
  resetHomeView()
})

test('앱을 열어 로그인돼 있으면 서비스 워커를 등록하고 공개 키를 받아, 허락된 기기의 구독을 다시 저장한다', async () => {
  const { sw, reg } = device()
  const calls = serve(STUDENT)
  open('/')
  await home()
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toEqual([subBody(SUB)]))
  expect(sw.register).toHaveBeenCalledWith('/sw.js', { updateViaCache: 'none' })
  expect(calls.map((c) => c.key)).toContain('GET /push/key')
  expect(reg.pushManager.subscribe).not.toHaveBeenCalled()
})

test('허락됐는데 구독이 없으면 받은 공개 키로 새로 구독해 저장한다', async () => {
  const { reg, made } = device({ sub: null })
  const calls = serve(STUDENT)
  open('/')
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toEqual([subBody(made)]))
  expect(reg.pushManager.subscribe).toHaveBeenCalledWith({
    userVisibleOnly: true,
    applicationServerKey: new Uint8Array([1, 2, 3, 0xfb, 0xff]),
  })
})

test.each<NotificationPermission>(['default', 'denied'])('허락이 %s면 등록과 공개 키만 받고 구독하지 않는다', async (permission) => {
  const { sw, reg } = device({ permission })
  const calls = serve(STUDENT)
  open('/')
  await home()
  await waitFor(() => expect(calls.map((c) => c.key)).toContain('GET /push/key'))
  await settle()
  expect(sw.register).toHaveBeenCalled()
  expect(reg.pushManager.subscribe).not.toHaveBeenCalled()
  expect(sent(calls, 'PUT /push/subs')).toEqual([])
})

test('휴대폰 알림을 받을 수 없는 기기(홈 화면에 추가하지 않은 아이폰)에서는 등록도 하지 않는다', async () => {
  const { sw } = device({ push: false })
  const calls = serve(STUDENT)
  open('/')
  await home()
  await settle()
  expect(sw.register).not.toHaveBeenCalled()
  expect(calls.map((c) => c.key)).not.toContain('GET /push/key')
})

test('저장하지 못해도 아무것도 띄우지 않는다', async () => {
  device()
  const calls = serve({ ...STUDENT, 'PUT /push/subs': { status: 500 } })
  open('/')
  await home()
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toHaveLength(1))
  await settle()
  expect(document.querySelector('.toast')).toBeNull()
})

test('앱을 열었는데 로그인이 풀려 있으면 이 기기의 구독 주소로 로그아웃을 보내 서버의 줄을 지운다', async () => {
  const { sw } = device()
  const calls = serve({ 'GET /me': NOT_LOGGED_IN, 'POST /auth/logout': { status: 204 } })
  open('/')
  await start()
  await waitFor(() => expect(sent(calls, 'POST /auth/logout')).toEqual([{ push_endpoint: SUB.endpoint }]))
  expect(sw.register).not.toHaveBeenCalled()
})

test('로그인이 풀려 있어도 이 기기가 구독하지 않았으면 로그아웃을 보내지 않는다', async () => {
  device({ sub: null })
  const calls = serve({ 'GET /me': NOT_LOGGED_IN })
  open('/')
  await start()
  await settle()
  expect(calls.map((c) => c.key)).not.toContain('POST /auth/logout')
})

test('온보딩을 마치고 첫 탭으로 나오면 다시 저장한다', async () => {
  device()
  const answers = { ...STUDENT, 'GET /me': { body: { ...student, onboarded: false } } }
  const calls = serve(answers)
  const router = open('/')
  await waitFor(() => expect(router.state.location.pathname).toBe('/join'))
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toHaveLength(1))
  answers['GET /me'] = { body: student }
  await act(() => router.navigate('/'))
  await home()
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toHaveLength(2))
})

test('로그아웃 뒤 로그인 화면에서는 로그아웃을 다시 보내지 않고, 같은 창에서 다시 로그인하면 다시 저장한다', async () => {
  device()
  const answers = { ...STUDENT }
  const calls = serve(answers)
  const router = open('/')
  await home()
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toHaveLength(1))
  // 로그아웃은 확인 창이 구독 주소를 담아 보낸다(MyPage.test.tsx). 그 뒤 /login으로 가면 맨 위 loader가 401을 받는다.
  answers['GET /me'] = NOT_LOGGED_IN
  await act(() => router.navigate('/login', { replace: true }))
  await start()
  await settle()
  expect(calls.map((c) => c.key)).not.toContain('POST /auth/logout')
  answers['GET /me'] = { body: student }
  await act(() => router.navigate('/'))
  await home()
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toHaveLength(2))
})

test('앱을 연 채 로그인하면 다시 저장하고, 다시 받기에는 다시 저장하지 않는다', async () => {
  device()
  const answers = { ...STUDENT, 'GET /me': NOT_LOGGED_IN, 'POST /auth/logout': { status: 204 } }
  const calls = serve(answers)
  const router = open('/login')
  await start()
  answers['GET /me'] = { body: student }
  await act(() => router.navigate('/'))
  await home()
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toHaveLength(1))
  await act(() => refreshWith(() => router.revalidate()))
  await settle()
  expect(sent(calls, 'PUT /push/subs')).toHaveLength(1)
})

// 휴대폰 알림 상자와 허락 묻기(front.md F64 ②, notify 3-5·3-7절).
const ALERTS = { ...STUDENT, 'GET /alerts': { body: alertsEmpty } }
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
// 아이패드 Safari는 Mac처럼 보인다.
const IPAD = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15'
const NOTE = {
  ios: "아이폰은 Safari에서 공유 → '홈 화면에 추가'로 Konnect를 설치하면 휴대폰 알림을 받을 수 있어요",
  oldIos: 'iOS 16.4 이상에서 휴대폰 알림을 받을 수 있어요. 휴대폰을 업데이트해 주세요',
  browser: '이 브라우저에서는 휴대폰 알림을 받을 수 없어요. Chrome이나 Safari로 열어 주세요',
  denied: '휴대폰 알림이 차단돼 있어요. 휴대폰 설정에서 Konnect 알림을 허용해 주세요',
  off: '휴대폰 알림을 켜면 새 소식을 바로 알려드려요',
}
const pushOn = () => screen.findByRole('button', { name: '켜기', description: NOTE.off })

// 허락 창은 사용자가 누른 그때에만 뜨므로 누름 처리의 첫 await보다, 곧 그 저장 요청보다 먼저 묻는다(3-7절).
// n은 몇 번째로 띄운 허락 창인지다.
function askedFirst(ask: Mock, calls: { key: string }[], key: string, n = 0) {
  const i = calls.findIndex((c) => c.key === key)
  expect(i).toBeGreaterThanOrEqual(0)
  expect(ask.mock.invocationCallOrder[n]).toBeLessThan(vi.mocked(fetch).mock.invocationCallOrder[i])
}

test.each<[string, Device, string]>([
  ['홈 화면에 추가하지 않은 아이폰', { ua: IPHONE, push: false }, NOTE.ios],
  ['Mac처럼 보이는 아이패드', { ua: IPAD, touch: 5, push: false }, NOTE.ios],
  ['홈 화면에 추가했지만 iOS 16.4 전인 아이폰', { ua: IPHONE, home: true, push: false }, NOTE.oldIos],
  ['알림을 받을 수 없는 브라우저', { push: false }, NOTE.browser],
  ['알림을 차단한 기기', { permission: 'denied' }, NOTE.denied],
])('%s는 휴대폰 알림 상자에 안내만 있다', async (_, d, note) => {
  device(d)
  serve(ALERTS)
  open('/alerts')
  expect((await screen.findByText(note)).parentElement!.querySelector('button')).toBeNull()
})

test('이미 켠 기기에는 휴대폰 알림 상자가 없다', async () => {
  device()
  serve(ALERTS)
  open('/alerts')
  await screen.findByText('새 알림이 없어요')
  expect(screen.queryByText(/휴대폰 알림/)).toBeNull()
})

test("상자의 '켜기'는 허락 창을 띄우고, 구독해 저장하면 \"휴대폰 알림을 켰어요\"와 함께 상자가 사라진다", async () => {
  const { note, made } = device({ permission: 'default', sub: null })
  const calls = serve(ALERTS)
  open('/alerts')
  await userEvent.click(await pushOn())
  await waitFor(() => expect(toastText()).toBe('휴대폰 알림을 켰어요'))
  expect(note.requestPermission).toHaveBeenCalledTimes(1)
  expect(sent(calls, 'PUT /push/subs')).toEqual([subBody(made)])
  expect(screen.queryByText(NOTE.off)).toBeNull()
})

test('허락했는데 저장하지 못하면 "휴대폰 알림을 켜지 못했어요. 다시 시도해 주세요"이고 상자는 사라진다', async () => {
  device({ permission: 'default' })
  serve({ ...ALERTS, 'PUT /push/subs': { status: 500 } })
  open('/alerts')
  await userEvent.click(await pushOn())
  await waitFor(() => expect(toastText()).toBe('휴대폰 알림을 켜지 못했어요. 다시 시도해 주세요'))
  expect(screen.queryByText(NOTE.off)).toBeNull()
})

test('허락 창에서 막으면 토스트 없이 차단 안내로 바뀐다', async () => {
  device({ permission: 'default', answer: 'denied' })
  const calls = serve(ALERTS)
  open('/alerts')
  await userEvent.click(await pushOn())
  await screen.findByText(NOTE.denied)
  expect(toastText()).toBeUndefined()
  expect(sent(calls, 'PUT /push/subs')).toEqual([])
})

test("허락 창을 그냥 닫으면 상자가 그대로이고, '켜기'는 누를 때마다 다시 묻는다", async () => {
  const { note } = device({ permission: 'default', answer: 'default' })
  serve(ALERTS)
  open('/alerts')
  await userEvent.click(await pushOn())
  await waitFor(() => expect(note.requestPermission).toHaveBeenCalledTimes(1))
  await userEvent.click(await pushOn())
  await waitFor(() => expect(note.requestPermission).toHaveBeenCalledTimes(2))
  expect(toastText()).toBeUndefined()
})

test('마감 알림 켜기·대화 요청 보내기의 허락 창은 까닭마다 이 기기에서 처음 한 번만 띄운다', async () => {
  const { note } = device({ permission: 'default', answer: 'default' })
  serve(STUDENT)
  for (const reason of ['deadline', 'deadline', 'chat', 'chat'] as const) await askPush(reason, student.id)
  expect(note.requestPermission).toHaveBeenCalledTimes(2)
})

test('이미 허락된 기기는 창 없이 구독해 저장한다', async () => {
  const { note } = device()
  const calls = serve(STUDENT)
  await askPush('deadline', student.id)
  expect(note.requestPermission).not.toHaveBeenCalled()
  expect(sent(calls, 'PUT /push/subs')).toEqual([subBody(SUB)])
})

test('구독 저장에는 부른 쪽이 넘긴 계정 번호를 싣는다', async () => {
  device()
  const calls = serve(STUDENT)
  await askPush('deadline', 777)
  expect(sent(calls, 'PUT /push/subs')).toEqual([subBody(SUB, 777)])
})

test("다른 탭에서 계정이 바뀌어 저장하지 못하면(409) 상자의 '켜기'는 다시 시도하라는 말 대신 계정 안내를 띄운다", async () => {
  device({ permission: 'default', sub: null })
  serve({ ...ALERTS, 'PUT /push/subs': CHANGED })
  open('/alerts')
  await userEvent.click(await pushOn())
  await waitFor(() => expect(toastText()).toBe(ACCOUNT_CHANGED))
  expect(screen.queryByText(NOTE.off)).toBeNull()
})

test('다른 탭에서 계정이 바뀌어 저장하지 못해도 상자 밖의 허락 묻기는 아무것도 띄우지 않는다(원래 버튼의 토스트만 보인다)', async () => {
  device()
  serve({ ...STUDENT, 'PUT /push/subs': CHANGED })
  expect(await askPush('chat', student.id)).toBeUndefined()
  expect(toastText()).toBeUndefined()
})

test.each<[string, Device]>([
  ['차단한 기기', { permission: 'denied' }],
  ['받을 수 없는 기기', { push: false }],
])('%s에서는 묻지도 구독하지도 않는다', async (_, d) => {
  const { note, reg } = device(d)
  const calls = serve(STUDENT)
  await askPush('deadline', student.id)
  expect(note.requestPermission).not.toHaveBeenCalled()
  expect(reg.pushManager.getSubscription).not.toHaveBeenCalled()
  expect(sent(calls, 'PUT /push/subs')).toEqual([])
})

test('별로 담기는 공개 키의 deadline_push가 참일 때(2026-11-06부터)만 묻는다', async () => {
  const { note } = device({ permission: 'default', answer: 'default' })
  const answers = { ...STUDENT }
  serve(answers)
  // 앱을 열 때처럼 공개 키를 받아 둔다. pushEndpoint()는 그 일이 끝나기를 기다린다.
  syncPush(student.id)
  await pushEndpoint()
  await askPush('save', student.id)
  expect(note.requestPermission).not.toHaveBeenCalled()
  answers['GET /push/key'] = { body: { ...KEY, deadline_push: true } }
  syncPush(student.id)
  await pushEndpoint()
  await askPush('save', student.id)
  expect(note.requestPermission).toHaveBeenCalledTimes(1)
})

test('알림함의 마감 알림 켜기로 허락하면 휴대폰 알림 상자도 사라진다', async () => {
  device({ permission: 'default', sub: null })
  serve({ ...ALERTS, 'GET /me': { body: { ...student, notify_deadline: false } }, 'PATCH /me': { body: student } })
  open('/alerts')
  await pushOn()
  await userEvent.click(await screen.findByRole('button', { name: '켜기', description: '마감 알림이 꺼져 있어요' }))
  await waitFor(() => expect(screen.queryByText(NOTE.off)).toBeNull())
})

test('알림함의 마감 알림 켜기는 저장보다 먼저 허락을 묻는다', async () => {
  const { note } = device({ permission: 'default', answer: 'default' })
  const calls = serve({ ...ALERTS, 'GET /me': { body: { ...student, notify_deadline: false } }, 'PATCH /me': { body: student } })
  open('/alerts')
  await userEvent.click(await screen.findByRole('button', { name: '켜기', description: '마감 알림이 꺼져 있어요' }))
  await waitFor(() => expect(sent(calls, 'PATCH /me')).toHaveLength(1))
  askedFirst(note.requestPermission, calls, 'PATCH /me')
})

test.each([
  [false, 1],
  [true, 0],
])('마이페이지 마감 알림 스위치는 켤 때만 저장보다 먼저 허락을 묻는다(켜져 있었음: %s)', async (was, asks) => {
  const { note } = device({ permission: 'default', answer: 'default' })
  const calls = serve({ 'PATCH /me': { body: student } })
  render(<DeadlineAlertGroup me={{ ...student, notify_deadline: was } as Me} onReload={() => {}} />)
  await userEvent.click(screen.getByRole('switch', { name: '마감 알림' }))
  await waitFor(() => expect(sent(calls, 'PATCH /me')).toHaveLength(1))
  expect(note.requestPermission).toHaveBeenCalledTimes(asks)
  if (asks) askedFirst(note.requestPermission, calls, 'PATCH /me')
})

test("상세의 '찜하고 달력에 추가하기' 버튼은 별과 같게 deadline_push가 참이면 저장보다 먼저 허락을 묻는다", async () => {
  const { note } = device({ permission: 'default', answer: 'default' })
  const calls = serve({
    ...STUDENT,
    'GET /push/key': { body: { ...KEY, deadline_push: true } },
    'GET /programs/41601': { body: { ...program, id: 41601, saved: false, notify: null } },
    'GET /programs/41601/experience': { body: experienceEmpty },
    'PUT /programs/41601/save': { body: { saved: true, notify: true, saved_count: 1 } },
  })
  open('/programs/41601')
  await waitFor(() => expect(calls.map((c) => c.key)).toContain('GET /push/key'))
  await settle()
  await userEvent.click(await screen.findByRole('button', { name: '찜하고 달력에 추가하기' }))
  await waitFor(() => expect(sent(calls, 'PUT /programs/41601/save')).toHaveLength(1))
  askedFirst(note.requestPermission, calls, 'PUT /programs/41601/save')
})

test("담은 뒤 토스트의 '켜기'는 저장보다 먼저 허락을 묻고, 별로 담기는 deadline_push가 참이면 묻는다", async () => {
  const { note } = device({ permission: 'default', answer: 'default' })
  const calls = serve({
    ...STUDENT,
    'GET /me': { body: { ...student, notify_deadline: false } },
    'GET /push/key': { body: { ...KEY, deadline_push: true } },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
    'PATCH /me': { body: student },
  })
  open('/')
  await waitFor(() => expect(calls.map((c) => c.key)).toContain('GET /push/key'))
  await settle()
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await waitFor(() => expect(sent(calls, 'PUT /programs/41502/save')).toHaveLength(1))
  askedFirst(note.requestPermission, calls, 'PUT /programs/41502/save')
  await userEvent.click(screen.getByRole('button', { name: '켜기' }))
  await waitFor(() => expect(sent(calls, 'PATCH /me')).toHaveLength(1))
  expect(note.requestPermission).toHaveBeenCalledTimes(2)
  askedFirst(note.requestPermission, calls, 'PATCH /me', 1)
})

test('가짜 응답 모드에서만 주소 뒤 ?push=로 상자를 고른다', () => {
  device()
  history.replaceState(null, '', '/alerts?push=ios')
  onTestFinished(() => {
    history.replaceState(null, '', '/')
    vi.unstubAllEnvs()
  })
  expect(pushState()).toBe('granted')
  vi.stubEnv('VITE_USE_MOCKS', 'true')
  expect(pushState()).toBe('ios')
})

// 로그인 직후 로그아웃하면 아직 끝나지 않은 다시 구독이 로그아웃 뒤에 서버 줄을 남길 수 있다(F64 ① 리뷰).
// 아래 두 시험은 끝나지 않은 syncPush를 남기므로 맨 뒤에 둔다.
function slowSubscribe() {
  const { reg, made } = device({ sub: null })
  let current: typeof SUB | null = null
  let release = () => {}
  const held = new Promise<void>((r) => (release = r))
  reg.pushManager.getSubscription.mockImplementation(async () => current)
  reg.pushManager.subscribe.mockImplementation(async () => {
    await held
    current = made
    return made
  })
  return { made, release }
}

test('허락 묻기가 구독하는 중에 구독 주소를 물으면 끝날 때까지 기다려 막 만든 주소를 준다', async () => {
  const { made, release } = slowSubscribe()
  serve(STUDENT)
  void askPush('deadline', student.id)
  const endpoint = pushEndpoint()
  await settle()
  release()
  expect(await endpoint).toBe(made.endpoint)
})

test('허락 창이 떠 있는 동안에는 구독 주소를 물어도 기다리지 않는다', async () => {
  const { note } = device({ permission: 'default' })
  note.requestPermission.mockReturnValue(new Promise(() => {}))
  serve(STUDENT)
  void askPush('box', student.id)
  const waited = new Promise((r) => setTimeout(() => r('기다림'), 1000))
  expect(await Promise.race([pushEndpoint(), waited])).toBe(SUB.endpoint)
})

test('다시 구독하는 중에 구독 주소를 물으면 끝날 때까지 기다려 막 만든 주소를 준다', async () => {
  const { made, release } = slowSubscribe()
  serve(STUDENT)
  syncPush(student.id)
  const endpoint = pushEndpoint()
  await settle()
  release()
  expect(await endpoint).toBe(made.endpoint)
})

test('다시 구독이 5초 안에 끝나지 않으면 더 기다리지 않고 지금 주소를 준다', async () => {
  vi.useFakeTimers()
  onTestFinished(() => void vi.useRealTimers())
  slowSubscribe()
  serve(STUDENT)
  syncPush(student.id)
  let endpoint: string | null | undefined
  void pushEndpoint().then((e) => (endpoint = e))
  await vi.advanceTimersByTimeAsync(4900)
  expect(endpoint).toBeUndefined()
  await vi.advanceTimersByTimeAsync(100)
  expect(endpoint).toBeNull()
})
