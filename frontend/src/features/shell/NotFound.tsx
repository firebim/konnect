import { useNavigate, useRouteLoaderData } from 'react-router'
import type { Me } from '../../api/types.ts'
import '../../styles/buttons.css'
import '../../styles/shell.css'
import { firstTabPath } from './entry.ts'

// 찾을 수 없는 화면(shell 3-13절). 주소는 연 주소 그대로 두고, '홈으로'는 첫 탭으로 지금 기록을 바꿔 쓴다.
export function NotFound() {
  // 로그인하지 않았거나 온보딩 전이면 맨 위 loader가 먼저 /login·/join으로 보내므로 늘 있다.
  const me = useRouteLoaderData('root') as Me
  const navigate = useNavigate()
  return (
    <main className="not-found">
      <h1>찾을 수 없는 화면이에요</h1>
      <button type="button" className="cta" onClick={() => navigate(firstTabPath(me.role), { replace: true })}>
        홈으로
      </button>
    </main>
  )
}
