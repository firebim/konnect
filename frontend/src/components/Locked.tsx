import { Link } from 'react-router'

// 잠긴 기능 표시(base 7절, PLAN-875). 빗금 바탕에 이유와 할 일을 적은 상자이고, 누르면 그 일을 할 곳으로 간다.
export function Locked({ text, to }: { text: string; to: string }) {
  return (
    <Link className="locked" to={to}>
      <span>{text}</span>
    </Link>
  )
}
