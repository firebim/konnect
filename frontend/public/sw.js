// 휴대폰 알림 받기와 누르기만 한다(notify 3-8절, 5-2절). 화면 파일을 저장해 두지 않는다.
// 범위는 이 파일이 있는 앞부분(Vercel '/', 교수님 서버 '/konnect/')이고, 아이콘 같은 상대 주소도 이 파일 기준이다.

// 새 판이 오면 바로 바꾸고, 열린 창을 모두 맡아 누를 때 그 창을 옮길 수 있게 한다(fetch를 다루지 않아 화면은 그대로다).
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

// 서버가 보낸 {title, body, path, tag}. 같은 tag의 알림은 앞의 것을 바꿔 하나만 남는다(DIFF-346).
self.addEventListener('push', (event) => {
  const { title, body, path, tag } = event.data.json()
  event.waitUntil(self.registration.showNotification(title, { body, tag, icon: 'icons/icon-192.png', data: { path } }))
})

// 누르면 열린 Konnect 창을 앞으로 가져와 그 주소로 옮기고, 없으면 새 창을 연다.
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = new URL(event.notification.data.path, self.registration.scope).href
  event.waitUntil(
    (async () => {
      const [win] = await self.clients.matchAll({ type: 'window' })
      if (!win) return self.clients.openWindow(url)
      await win.focus()
      return win.navigate(url)
    })(),
  )
})
