import type { Me } from '../../api/types.ts'

// 아래 메뉴의 첫 탭(shell 4-1절). 재학생 홈, 졸업생 경험 나누기
export function firstTabPath(role: Me['role']) {
  return role === 'alumni' ? '/share' : '/'
}

// 앱을 열 때와 처음 절차(/login·/join)를 드나들 때 갈 곳(shell 4-2절 표, 먼저 맞는 갈래 하나). 그대로면 null.
// pathname은 하위 경로를 뗀 앱 안 주소다.
export function entryRedirect(me: Me | null, pathname: string): string | null {
  const entry = pathname === '/login' || pathname === '/join'
  // 갈래 1·2. /join이면 가입 중인지는 account의 joinLoader가 본다.
  if (!me) return entry ? null : '/login'
  // 갈래 3. 온보딩은 /join에서 role대로 연다.
  if (!me.onboarded) return pathname === '/join' ? null : '/join'
  // 갈래 4
  if (entry) return firstTabPath(me.role)
  // 갈래 5. 홈·달력 API는 졸업생에게 403이다.
  if (me.role === 'alumni' && (pathname === '/' || pathname === '/calendar')) return '/share'
  // 갈래 6. 알림·공유 링크·새로고침으로 연 화면은 그대로다.
  return null
}
