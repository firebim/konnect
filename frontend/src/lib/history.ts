import { useLocation, useNavigate } from 'react-router'

// 앱이 쌓은 기록에서 지금 자리. React Router가 브라우저 기록(history.state)에 두는 idx이고 첫 기록이면 0이다.
// 새로고침해도 남는다. 시험의 메모리 라우터는 이 값을 두지 않아 늘 첫 기록으로 본다.
const idx = () => (window.history.state as { idx?: number } | null)?.idx ?? 0

// 상위 화면(아래 메뉴의 화면과 마이페이지)으로 가기(shell 4-3절, DIFF-351). 지나온 기록을 비우고 첫 기록을 그 주소로
// 바꿔 쓰므로, 그 화면에서 브라우저 뒤로를 누르면 앱 앞의 화면으로 나간다. 지금 그 화면이면 맨 위로 스크롤만 한다.
// shell의 메뉴와 화면 안의 버튼(빗금 안내 등)이 같이 쓰려고 shell이 아니라 여기에 둔다(shell 1절).
export function useGoRoot() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  return (path: string) => {
    if (pathname === path) return window.scrollTo(0, 0)
    const n = idx()
    if (!n) return void navigate(path, { replace: true })
    // 첫 기록으로 돌아간 뒤 바꿔 쓴다. 돌아가는 옮기기는 React Router가 받기 시작하지만 그리기 전에 이 옮기기가 끊는다.
    window.addEventListener('popstate', () => void navigate(path, { replace: true }), { once: true })
    void navigate(-n)
  }
}

// 메뉴가 아닌 화면의 '<'(shell 4-3절). 기록 하나 전으로 가고, 앱이 쌓은 첫 기록(알림·주소로 바로 연 화면)이면
// 돌아갈 곳(fallback)으로 바꿔 쓴다.
export function useGoBack() {
  const navigate = useNavigate()
  return (fallback: string) => void (idx() ? navigate(-1) : navigate(fallback, { replace: true }))
}
