import { act, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, onTestFinished, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import notices from '../../mocks/notices.json'
import student from '../../mocks/profile.json'
import { resetHomeView } from '../programs/Home.tsx'
import { refreshWith } from '../shell/nav.ts'
import { pushEndpoint, syncPush } from './push.ts'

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

// 이 기기. sub는 이미 있는 구독(없으면 null)이다. push가 거짓이면 PushManager·Notification이 없다(홈 화면에 추가하지 않은 아이폰).
function device({ permission = 'granted', sub = SUB, push = true }: { permission?: NotificationPermission; sub?: typeof SUB | null; push?: boolean } = {}) {
  const made = fakeSub('https://fcm.googleapis.com/fcm/send/fake-endpoint-0002')
  const reg = { pushManager: { getSubscription: vi.fn(async () => sub), subscribe: vi.fn(async () => made) } }
  const sw = { register: vi.fn(async () => reg), ready: Promise.resolve(reg), getRegistration: vi.fn(async () => reg) }
  Object.defineProperty(navigator, 'serviceWorker', { value: sw, configurable: true })
  if (push) {
    vi.stubGlobal('PushManager', class {})
    vi.stubGlobal('Notification', { permission })
  }
  return { sw, reg, made }
}

function open(path = '/') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return router
}

const home = () => screen.findByText(notices.items[0].title)
const start = () => screen.findByRole('button', { name: '구글 이메일로 시작하기' })
const sent = (calls: { key: string; body: unknown }[], key: string) => calls.filter((c) => c.key === key).map((c) => c.body)
// 기다리지 않고 보낸 요청이 다 끝나도록 미뤄 둔 일을 돌린다.
const settle = () => act(() => new Promise((r) => setTimeout(r, 0)))

afterEach(() => {
  delete (navigator as { serviceWorker?: unknown }).serviceWorker
  vi.unstubAllGlobals()
  resetHomeView()
})

test('앱을 열어 로그인돼 있으면 서비스 워커를 등록하고 공개 키를 받아, 허락된 기기의 구독을 다시 저장한다', async () => {
  const { sw, reg } = device()
  const calls = serve(STUDENT)
  open('/')
  await home()
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toEqual([SUB.toJSON()]))
  expect(sw.register).toHaveBeenCalledWith('/sw.js', { updateViaCache: 'none' })
  expect(calls.map((c) => c.key)).toContain('GET /push/key')
  expect(reg.pushManager.subscribe).not.toHaveBeenCalled()
})

test('허락됐는데 구독이 없으면 받은 공개 키로 새로 구독해 저장한다', async () => {
  const { reg, made } = device({ sub: null })
  const calls = serve(STUDENT)
  open('/')
  await waitFor(() => expect(sent(calls, 'PUT /push/subs')).toEqual([made.toJSON()]))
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

test('다시 구독하는 중에 구독 주소를 물으면 끝날 때까지 기다려 막 만든 주소를 준다', async () => {
  const { made, release } = slowSubscribe()
  serve(STUDENT)
  syncPush(true)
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
  syncPush(true)
  let endpoint: string | null | undefined
  void pushEndpoint().then((e) => (endpoint = e))
  await vi.advanceTimersByTimeAsync(4900)
  expect(endpoint).toBeUndefined()
  await vi.advanceTimersByTimeAsync(100)
  expect(endpoint).toBeNull()
})
