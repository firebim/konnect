import { matchPath, useLocation, useNavigate } from 'react-router'

// 앱이 쌓은 기록에서 지금 자리. React Router가 브라우저 기록(history.state)에 두는 idx이고 첫 기록이면 0이다.
// 새로고침해도 남는다. 시험의 메모리 라우터는 이 값을 두지 않아 늘 첫 기록으로 본다.
const idx = () => (window.history.state as { idx?: number } | null)?.idx ?? 0

// 이 문서(앱)가 열린 기록의 idx. 새로고침하면 그 앞 기록은 옛 문서의 것이라, 돌아가면 popstate 없이 그 주소를
// 처음부터 연다. 그래서 상위 화면으로 갈 때는 여기까지만 돌아가고, 그 앞 기록은 비우지 못한다.
const first = idx()

// 기록 하나 전이 이 문서가 쌓은 기록인지. 아니면(새로고침한 뒤) 돌아가면 그 화면을 처음부터 연다.
export const canGoBack = () => idx() > first

// 첫 기록으로 돌아가는 중인지. 그동안 또 누르면 한 번 더 돌아가 앱 앞으로 나가므로 받지 않는다.
let leaving = false

// 상위 화면(아래 메뉴의 화면과 마이페이지)으로 가기(shell 4-3절, DIFF-351). 지나온 기록을 비우고 첫 기록을 그 주소로
// 바꿔 쓰므로, 그 화면에서 브라우저 뒤로를 누르면 앱 앞의 화면으로 나간다. 지금 그 화면이면 맨 위로 스크롤만 한다.
// shell의 메뉴와 화면 안의 버튼(빗금 안내 등)이 같이 쓰려고 shell이 아니라 여기에 둔다(shell 1절).
export function useGoRoot() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  return (path: string) => {
    if (leaving) return
    // React Router처럼 대소문자와 끝의 '/'를 가리지 않는다.
    if (matchPath(path, pathname)) return window.scrollTo(0, 0)
    const n = idx() - first
    if (n <= 0) return void navigate(path, { replace: true })
    // 첫 기록으로 돌아간 뒤 바꿔 쓴다. 돌아가는 옮기기는 React Router에 넘기지 않는다. 넘기면 첫 기록의 데이터를 받거나,
    // 받을 데이터가 없는 화면이면 바꿔 쓰기 전에 그 화면을 그린다. 같은 window의 듣는 함수는 capture가 먼저 불린다.
    leaving = true
    window.addEventListener(
      'popstate',
      (e) => {
        e.stopImmediatePropagation()
        leaving = false
        void navigate(path, { replace: true })
      },
      { once: true, capture: true },
    )
    void navigate(-n)
  }
}

// 메뉴가 아닌 화면의 '<'(shell 4-3절). 기록 하나 전으로 가고, 앱이 쌓은 첫 기록(알림·주소로 바로 연 화면)이면
// 돌아갈 곳(fallback)으로 바꿔 쓴다. 새로고침한 뒤 앞 기록이 옛 문서의 것이어도 그 화면을 처음부터 열 뿐 가는 곳은 맞다.
// state는 바꿔 쓸 때 그 기록에 싣는다. 옮기기가 끝나면 풀리는 약속을 돌려준다.
export function useGoBack() {
  const navigate = useNavigate()
  return (fallback: string, state?: unknown) => (idx() ? navigate(-1) : navigate(fallback, { replace: true, state }))
}
