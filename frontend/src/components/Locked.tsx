import { Link } from 'react-router'
import { useGoRoot } from '../lib/history.ts'

// 잠긴 기능 표시(base 7절, PLAN-875). 빗금 바탕에 이유와 할 일을 적은 상자이고, 누르면 그 일을 할 곳으로 간다.
// 가는 곳은 마이페이지 같은 상위 화면이라 지나온 기록을 비운다(shell 4-3절).
export function Locked({ text, to }: { text: string; to: string }) {
  const goRoot = useGoRoot()
  return (
    <Link
      className="locked"
      to={to}
      onClick={(e) => {
        // 새 탭·새 창으로 여는 누르기는 브라우저에 맡긴다.
        if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
        e.preventDefault()
        goRoot(to)
      }}
    >
      <span>{text}</span>
    </Link>
  )
}
