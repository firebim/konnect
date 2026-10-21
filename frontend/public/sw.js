// 휴대폰 알림 받기와 누르기만 한다(notify 3-8절, 5-2절). 화면 파일을 저장해 두지 않는다.
// 범위는 이 파일이 있는 앞부분(Vercel '/', 교수님 서버 '/konnect/')이고, 아이콘 같은 상대 주소도 이 파일 기준이다.

// 새 판이 오면 바로 바꾸고, 열린 창을 모두 맡아 누를 때 그 창을 옮길 수 있게 한다(fetch를 다루지 않아 화면은 그대로다).
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

// 서버가 보낸 {title, body, path, tag}. 같은 tag의 알림은 앞의 것을 바꿔 하나만 남기고(DIFF-346) 다시 울린다.
// 내용이 없거나 JSON이 아니어도 앱 이름으로 띄운다. 띄우지 않은 푸시가 쌓이면 아이폰이 구독을 끊을 수 있다.
self.addEventListener('push', (event) => {
  let msg = {}
  try {
    msg = event.data.json() ?? {}
  } catch {
    // 아래 기본값으로 띄운다.
  }
  const { title = 'Konnect', body, path = '', tag } = msg
  // renotify는 tag가 없으면 오류라 tag가 있을 때만 켠다.
  const options = { body, tag, renotify: Boolean(tag), icon: 'icons/icon-192.png', data: { path } }
  event.waitUntil(self.registration.showNotification(title, options))
})

// 누르면 열린 Konnect 창을 앞으로 가져와 그 주소로 옮기고, 없거나 옮기지 못하면 새 창을 연다.
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const scope = self.registration.scope
  // path는 'chat/9'처럼 앞부분 없는 주소다(5-2절). 앞에 '/'가 붙거나 바깥 주소가 와도 범위 밖으로 나가지 않는다.
  const made = new URL(String(event.notification.data?.path ?? '').replace(/^\/+/, ''), scope).href
  const url = made.startsWith(scope) ? made : scope
  event.waitUntil(
    (async () => {
      const [win] = await self.clients.matchAll({ type: 'window' })
      if (win) {
        try {
          await win.focus()
          return await win.navigate(url)
        } catch {
          // 아래에서 새 창을 연다.
        }
      }
      return self.clients.openWindow(url)
    })(),
  )
})
