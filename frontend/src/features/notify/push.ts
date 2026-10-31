import { ApiError, api } from '../../api/client.ts'

import type { PushKey } from '../../api/types.ts'
import { toast } from '../../components/Toast.tsx'
import { ACCOUNT_CHANGED } from '../account/me.ts'

// 앱을 열 때 받아 두는 공개 키(notify 3-9절, 6-4절). 허락 묻기(askPush)가 누름 처리 안에서 기다리지 않고 쓴다(3-7절).
let pushKey: PushKey | null = null

// 서비스 워커·PushManager·Notification이 모두 있어야 휴대폰 알림을 받는다(3-5절의 1~3번 기기는 없다).
const canPush = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

// URL용 base64(6-4절)를 pushManager.subscribe가 받는 바이트로 바꾼다.
const keyBytes = (key: string) => Uint8Array.from(atob(key.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0))

// 마지막으로 시작한 syncPush와 그 뒤 허락 묻기의 구독 저장. 로그아웃이 구독 주소를 읽기 전에 기다린다.
let syncing: Promise<void> = Promise.resolve()

// 이 기기의 구독 주소. 없거나 알 수 없으면 null이다(notify 8-2절). 로그아웃 확인 창이 POST /api/auth/logout에 담는다.
// 진행 중인 다시 구독·허락 묻기가 막 만든 구독도 로그아웃이 지울 수 있게 끝나기를 기다리되, 끝나지 않는 일(서비스 워커가 켜지지
// 않음 등)에 로그아웃이 묶이지 않게 5초까지만 기다린다.
export async function pushEndpoint(): Promise<string | null> {
  await Promise.race([syncing, new Promise((resolve) => setTimeout(resolve, 5000))])
  return endpoint()
}

async function endpoint() {
  try {
    const reg = await navigator.serviceWorker?.getRegistration()
    return (await reg?.pushManager?.getSubscription())?.endpoint ?? null
  } catch {
    return null
  }
}

// meId는 화면이 아는 내 계정 번호다. 로그인돼 있으면(번호가 있으면) 서비스 워커를 등록하고 공개 키를 받아 두며, 허락된 기기면
// 구독을 다시 저장한다. 같은 주소면 바뀌는 것이 없고 다른 계정의 줄이면 지금 계정으로 옮겨져, 다시 로그인하면 허락 창 없이
// 다시 받는다. 로그인이 풀려 있으면(null) 이 기기의 구독 주소로 서버의 줄을 지운다(notify 3-9절). 실패해도 아무것도 띄우지
// 않고 다음 때 다시 한다. 3-4절의 '마지막으로 연 알림함' 값은 같은 때 맨 위 loader가 지운다(clearAlertSeen, App.tsx).
export function syncPush(meId: number | null) {
  syncing = (meId === null ? forget() : resubscribe(meId)).catch(() => {})
}

const register = () => navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`, { updateViaCache: 'none' })

async function resubscribe(meId: number) {
  if (!canPush()) return
  await register()
  pushKey = await api<PushKey>('GET', '/push/key')
  if (Notification.permission === 'granted') await subscribe(meId)
}

// 이 기기의 구독(없으면 새로 만듦)을 서버에 저장한다. 구독은 동작 중인 서비스 워커가 있어야 만들 수 있다.
// meId는 부른 화면이 아는 내 계정 번호이고, 서버는 세션의 사용자와 다르면 거절한다(notify 6-5절).
async function subscribe(meId: number | undefined) {
  pushKey ??= await api<PushKey>('GET', '/push/key')
  const { pushManager } = await navigator.serviceWorker.ready
  const sub =
    (await pushManager.getSubscription()) ??
    (await pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(pushKey.public_key) }))
  await api<null>('PUT', '/push/subs', { body: { ...sub.toJSON(), me_id: meId } })
}

// 휴대폰 알림 상자의 몇 번인지(notify 3-5절 1~6번): 홈 화면에 추가하지 않은 아이폰, 16.4 전 iOS, 받을 수 없는 브라우저,
// 그 밖에는 허락 상태다. 가짜 응답 모드에서는 주소 뒤 ?push=로 고른다.
export type PushState = 'ios' | 'old_ios' | 'unsupported' | NotificationPermission

export function pushState(): PushState {
  const picked = import.meta.env.DEV && import.meta.env.VITE_USE_MOCKS === 'true' && new URLSearchParams(location.search).get('push')
  if (picked) return picked as PushState
  // 아이패드 Safari는 Mac처럼 보여 터치가 되는지로 가른다.
  const ua = navigator.userAgent
  const apple = /iPhone|iPad/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)
  const home = !!window.matchMedia?.('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true
  if (apple && !home) return 'ios'
  if (apple && !('PushManager' in window && 'Notification' in window)) return 'old_ios'
  if (!canPush()) return 'unsupported'
  return Notification.permission
}

const ASKED = 'konnect:push-asked:'
// 저장소를 쓸 수 없을 때 앱을 연 동안 기억하는 까닭
const asked = new Set<string>()

// 이 기기에서 그 까닭으로 처음 묻는지. 처음이면 물었다고 적는다.
function firstAsk(reason: string) {
  try {
    if (localStorage.getItem(ASKED + reason)) return false
    localStorage.setItem(ASKED + reason, '1')
    return true
  } catch {
    if (asked.has(reason)) return false
    asked.add(reason)
    return true
  }
}

// 휴대폰 알림 허락 묻기(notify 3-7절). 브라우저는 사용자가 누른 그때에만 허락 창을 띄우므로 부르는 쪽은 누름 처리의 첫
// await보다 먼저 부르고 기다리지 않는다. 창은 상자의 '켜기'('box')에서는 늘, 그 밖에는 까닭마다 이 기기에서 처음 한 번
// 띄우고, 'save'는 deadline_push가 참일 때(2026-11-06부터)만 한다. 허락되면 구독해 저장한다.
// 상자만 결과를 기다려 토스트를 고른다: 저장했으면 true, 허락됐는데 공개 키 받기·구독·저장이 실패했으면 false, 그 밖에는 undefined다.
// meId는 부른 화면이 요청에 싣는 것과 같은 내 계정 번호다. 다른 탭에서 계정이 바뀌어 서버가 거절하면(409) 구독은 새 계정으로
// 저장되지 않고, 상자는 다시 시도하라는 말이 소용없어 계정 안내를 띄운다. 그 밖의 까닭은 원래 버튼의 토스트가 한다(notify 3-7절).
export async function askPush(reason: 'box' | 'deadline' | 'chat' | 'save', meId: number | undefined): Promise<boolean | undefined> {
  const state = pushState()
  if (state !== 'default' && state !== 'granted') return
  if (reason === 'save' && !pushKey?.deadline_push) return
  if (state === 'default' && reason !== 'box' && !firstAsk(reason)) return
  try {
    if (state === 'default' && (await Notification.requestPermission()) !== 'granted') return
    // 앱을 열 때의 등록이 실패했어도 여기서 다시 한다. 로그아웃은 이 저장을 기다리고, 허락 창을 기다리지는 않는다.
    const saving = register().then(() => subscribe(meId))
    syncing = Promise.all([syncing, saving.catch(() => {})]).then(() => {})
    await saving
    return true
  } catch (e) {
    if (e instanceof ApiError && e.code === 'account_changed') {
      if (reason === 'box') toast(ACCOUNT_CHANGED)
      return
    }
    return false
  }
}

async function forget() {
  const push_endpoint = await endpoint()
  if (push_endpoint) await api<null>('POST', '/auth/logout', { body: { push_endpoint } })
}
