import { api } from '../../api/client.ts'

type PushKey = { public_key: string; deadline_push: boolean }

// 앱을 열 때 받아 두는 공개 키(notify 3-9절, 6-4절). 허락 묻기(askPush)가 누름 처리 안에서 기다리지 않고 쓴다(3-7절).
let pushKey: PushKey | null = null

// 서비스 워커·PushManager·Notification이 모두 있어야 휴대폰 알림을 받는다(3-5절의 1~3번 기기는 없다).
const canPush = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

// URL용 base64(6-4절)를 pushManager.subscribe가 받는 바이트로 바꾼다.
const keyBytes = (key: string) => Uint8Array.from(atob(key.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0))

// 마지막으로 시작한 syncPush. 로그아웃이 구독 주소를 읽기 전에 기다린다.
let syncing: Promise<void> = Promise.resolve()

// 이 기기의 구독 주소. 없거나 알 수 없으면 null이다(notify 8-2절). 로그아웃 확인 창이 POST /api/auth/logout에 담는다.
// 진행 중인 다시 구독이 막 만든 구독도 로그아웃이 지울 수 있게 끝나기를 기다리되, 끝나지 않는 일(서비스 워커가 켜지지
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

// 로그인돼 있으면 서비스 워커를 등록하고 공개 키를 받아 두며, 허락된 기기면 구독을 다시 저장한다. 같은 주소면 바뀌는 것이
// 없고 다른 계정의 줄이면 지금 계정으로 옮겨져, 다시 로그인하면 허락 창 없이 다시 받는다. 로그인이 풀려 있으면 이 기기의
// 구독 주소로 서버의 줄을 지운다(notify 3-9절). 실패해도 아무것도 띄우지 않고 다음 때 다시 한다.
// shortcut: 3-4절의 '마지막으로 연 알림함' 값 지우기(clearAlertSeen)는 F63 ②가 그 값을 만들 때 false 쪽에 잇는다.
export function syncPush(loggedIn: boolean) {
  syncing = (loggedIn ? resubscribe() : forget()).catch(() => {})
}

async function resubscribe() {
  if (!canPush()) return
  await navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`, { updateViaCache: 'none' })
  pushKey = await api<PushKey>('GET', '/push/key')
  if (Notification.permission !== 'granted') return
  // 구독은 동작 중인 서비스 워커가 있어야 만들 수 있다.
  const { pushManager } = await navigator.serviceWorker.ready
  const sub =
    (await pushManager.getSubscription()) ??
    (await pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(pushKey.public_key) }))
  await api<null>('PUT', '/push/subs', { body: sub.toJSON() })
}

async function forget() {
  const push_endpoint = await endpoint()
  if (push_endpoint) await api<null>('POST', '/auth/logout', { body: { push_endpoint } })
}
