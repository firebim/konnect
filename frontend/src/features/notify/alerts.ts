import { api } from '../../api/client.ts'
import type { Alerts } from '../../api/types.ts'

// 이 기기에서 마지막으로 연 알림함 목록의 가장 늦은 온 시각(밀리초)이다(notify 3-4절). 사람 번호로 나누지 않는다.
const SEEN = 'konnect:alert-seen'
// 기기 저장소에 적지 못했으면(비공개 창, 저장 공간이 꽉 참 등) 앱을 연 동안만 기억한다. undefined면 저장소를 읽는다.
let memo: string | null | undefined

function readSeen() {
  if (memo !== undefined) return memo
  try {
    return localStorage.getItem(SEEN)
  } catch {
    return null
  }
}

function writeSeen(value: string | null) {
  try {
    if (value === null) localStorage.removeItem(SEEN)
    else localStorage.setItem(SEEN, value)
    memo = undefined
  } catch {
    memo = value
  }
}

// 알림함 목록(notify 6-2절). /alerts의 loader이고 받은 그대로 돌려준다. 받은 목록의 가장 늦은 온 시각을 적어 종 점을 끈다.
// 받는 동안 이동이 취소됐으면(다른 메뉴를 누름, 로그아웃) 보지 않은 목록이라 적지 않는다.
export async function loadAlerts(args?: { request: Request }) {
  const alerts = await api<Alerts>('GET', '/alerts')
  if (alerts.items.length && !args?.request.signal.aborted) writeSeen(String(Math.max(...alerts.items.map((a) => Date.parse(a.at)))))
  return alerts
}

// 종 점(3-4절). 적은 시각보다 늦게 온 안 읽은 줄이 있으면 참이다. 이 목록은 적지 않는다. 받지 못하면 거부한다.
export async function loadAlertDot() {
  const { items } = await api<Alerts>('GET', '/alerts')
  const seen = Number(readSeen() ?? -Infinity)
  return items.some((a) => !a.read && Date.parse(a.at) > seen)
}

// 적은 시각을 이 기기에서 지워, 다음에 로그인하는 사람은 처음부터 센다(8-2절). 맨 위 loader가 내 정보 null을 받으면 부른다.
export function clearAlertSeen() {
  writeSeen(null)
}
