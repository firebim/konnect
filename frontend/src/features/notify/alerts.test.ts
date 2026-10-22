import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { AlertItem } from '../../api/types.ts'
import { clearAlertSeen, loadAlertDot, loadAlerts } from './alerts.ts'

// 종 점(front.md F63 ②, notify 3-4절). 알림함을 열 때 받은 목록의 가장 늦은 온 시각을 이 기기에 적고, 그보다 늦게 온
// 안 읽은 줄이 있으면 점이다.
const row = (key: string, at: string, read = false): AlertItem => ({
  key,
  kind: 'msg',
  label: '새 메시지',
  title: '김하늘 선배',
  sub: '',
  category: null,
  at,
  read,
  link: '/chat/9',
})

// 가짜 서버. GET /api/alerts가 그때의 items를 준다.
let items: AlertItem[] = []
beforeEach(() => {
  localStorage.clear()
  clearAlertSeen()
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Response.json({ items })),
  )
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('알림함을 연 적이 없으면 안 읽은 줄이 있을 때 점이다', async () => {
  items = [row('msg:2', '2026-10-27T14:05:00+09:00', true), row('msg:1', '2026-10-20T10:00:00+09:00')]
  expect(await loadAlertDot()).toBe(true)
  items = [row('msg:2', '2026-10-27T14:05:00+09:00', true)]
  expect(await loadAlertDot()).toBe(false)
})

test('알림함을 열면 점이 꺼지고, 그 뒤에 온 안 읽은 줄만 다시 켠다', async () => {
  items = [row('msg:2', '2026-10-27T14:05:00+09:00'), row('msg:1', '2026-10-20T10:00:00+09:00')]
  await loadAlerts()
  expect(await loadAlertDot()).toBe(false)
  // 점을 세려고 받은 목록은 적지 않는다.
  items = [row('msg:3', '2026-10-27T05:06:00Z'), ...items]
  expect(await loadAlertDot()).toBe(true)
  expect(await loadAlertDot()).toBe(true)
  // 시간대가 달라도 시각으로 견준다(05:06Z는 14:06+09:00).
  items = [row('msg:3', '2026-10-27T05:05:00Z'), ...items.slice(1)]
  expect(await loadAlertDot()).toBe(false)
})

test('빈 알림함을 열면 적은 값을 그대로 둔다', async () => {
  items = [row('msg:1', '2026-10-20T10:00:00+09:00')]
  await loadAlerts()
  items = []
  await loadAlerts()
  items = [row('msg:1', '2026-10-20T10:00:00+09:00')]
  expect(await loadAlertDot()).toBe(false)
})

test('clearAlertSeen 뒤에는 처음부터 센다', async () => {
  items = [row('msg:1', '2026-10-20T10:00:00+09:00')]
  await loadAlerts()
  clearAlertSeen()
  expect(await loadAlertDot()).toBe(true)
})

test('기기 저장소를 쓸 수 없으면 앱을 연 동안만 기억한다', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  items = [row('msg:1', '2026-10-20T10:00:00+09:00')]
  await loadAlerts()
  expect(await loadAlertDot()).toBe(false)
})

test('저장소에 쓰기만 막혀도 앱을 연 동안 기억한다', async () => {
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('full')
  })
  items = [row('msg:1', '2026-10-20T10:00:00+09:00')]
  await loadAlerts()
  expect(await loadAlertDot()).toBe(false)
})

test('알림함으로 가는 이동이 취소됐으면 받은 목록의 시각을 적지 않는다', async () => {
  const moving = new AbortController()
  moving.abort()
  items = [row('msg:1', '2026-10-20T10:00:00+09:00')]
  await loadAlerts({ request: new Request('http://localhost/alerts', { signal: moving.signal }) })
  expect(await loadAlertDot()).toBe(true)
})

test('받지 못하면 거부한다', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Response.json({}, { status: 500 })),
  )
  await expect(loadAlertDot()).rejects.toThrow()
})
