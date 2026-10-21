import { expect, test, vi } from 'vitest'
import code from '../../../public/sw.js?raw'

// 서비스 워커(public/sw.js, front.md F64 ①, notify 3-8절). 서비스 워커의 전역(self)을 가짜로 넘겨 돌린다.
const SCOPE = 'https://konnect.example/konnect/'
type Win = { focus: () => Promise<Win>; navigate: (url: string) => Promise<Win> }

function load(windows: Win[] = []) {
  const on: Record<string, (e: unknown) => void> = {}
  const self = {
    registration: { scope: SCOPE, showNotification: vi.fn(async () => {}) },
    clients: { matchAll: vi.fn(async () => windows), openWindow: vi.fn(async () => null), claim: vi.fn(async () => {}) },
    skipWaiting: vi.fn(async () => {}),
    addEventListener: (type: string, fn: (e: unknown) => void) => {
      on[type] = fn
    },
  }
  new Function('self', code)(self)
  return { on, self }
}

// waitUntil에 넘긴 일이 끝나기를 기다릴 수 있는 사건
function event(fields: object) {
  const waits: Promise<unknown>[] = []
  return { ...fields, waitUntil: (p: Promise<unknown>) => waits.push(p), done: () => Promise.all(waits) }
}

test('받은 휴대폰 알림을 제목·내용·묶음으로 띄우고, 같은 묶음이면 다시 울린다. 머리 그림은 앱 아이콘이다', async () => {
  const { on, self } = load()
  const body = { title: '김하늘 선배가 답변했어요', body: '제 경우에는 마감 일주일 전에 서류를 다 준비해 뒀어요.', path: 'chat/9', tag: 'chat:9' }
  const e = event({ data: { json: () => body } })
  on.push(e)
  await e.done()
  expect(self.registration.showNotification).toHaveBeenCalledWith('김하늘 선배가 답변했어요', {
    body: body.body,
    tag: 'chat:9',
    renotify: true,
    icon: 'icons/icon-192.png',
    data: { path: 'chat/9' },
  })
})

// 띄우지 않고 끝난 푸시가 쌓이면 아이폰이 구독을 끊을 수 있다.
test.each([
  ['내용이 없어도', null],
  [
    'JSON이 아니어도',
    {
      json: () => {
        throw new SyntaxError('JSON 아님')
      },
    },
  ],
])('%s 앱 이름으로 알림을 띄운다', async (_, data) => {
  const { on, self } = load()
  const e = event({ data })
  on.push(e)
  await e.done()
  expect(self.registration.showNotification).toHaveBeenCalledWith('Konnect', expect.objectContaining({ renotify: false, data: { path: '' } }))
})

test('누르면 알림을 닫고, 열린 Konnect 창을 앞으로 가져와 그 주소로 옮긴다', async () => {
  const win: Win = { focus: vi.fn(async () => win), navigate: vi.fn(async () => win) }
  const { on, self } = load([win])
  const close = vi.fn()
  const e = event({ notification: { close, data: { path: 'chat/9' } } })
  on.notificationclick(e)
  await e.done()
  expect(close).toHaveBeenCalled()
  expect(win.focus).toHaveBeenCalled()
  expect(win.navigate).toHaveBeenCalledWith(`${SCOPE}chat/9`)
  expect(self.clients.openWindow).not.toHaveBeenCalled()
})

test.each([
  ['앞에 /가 붙은 주소', '/chat/9', `${SCOPE}chat/9`],
  ['바깥 주소', 'https://other.example/x', SCOPE],
  ['범위 위로 가는 주소', '../x', SCOPE],
  ['주소 없음', undefined, SCOPE],
])('누를 때 %s도 서비스 워커 범위 밖으로 나가지 않는다', async (_, path, url) => {
  const { on, self } = load()
  const e = event({ notification: { close: vi.fn(), data: path === undefined ? null : { path } } })
  on.notificationclick(e)
  await e.done()
  expect(self.clients.openWindow).toHaveBeenCalledWith(url)
})

test('열린 창을 옮기지 못하면 그 주소로 새 창을 연다', async () => {
  const win: Win = { focus: vi.fn(async () => win), navigate: vi.fn(async () => Promise.reject(new TypeError('맡지 않은 창'))) }
  const { on, self } = load([win])
  const e = event({ notification: { close: vi.fn(), data: { path: 'chat/9' } } })
  on.notificationclick(e)
  await e.done()
  expect(self.clients.openWindow).toHaveBeenCalledWith(`${SCOPE}chat/9`)
})

test('열린 창이 없으면 그 주소로 새 창을 연다', async () => {
  const { on, self } = load()
  const e = event({ notification: { close: vi.fn(), data: { path: 'programs/41230' } } })
  on.notificationclick(e)
  await e.done()
  expect(self.clients.openWindow).toHaveBeenCalledWith(`${SCOPE}programs/41230`)
})
