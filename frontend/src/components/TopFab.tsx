import { useEffect, useState } from 'react'

// '맨 위로'(시안 v2 top-fab·toTop). 화면 높이의 80%보다 내리면 보인다. 숨었을 때는 hidden이라 누를 수도 Tab으로 갈 수도 없다.
// 누르면 맨 위로 올라가고, 키보드로 쓰는 사람을 위해 onTop으로 초점을 맨 위에 옮긴다. 모양은 card.css .top-fab이다.
export function TopFab({ onTop }: { onTop: () => void }) {
  const [low, setLow] = useState(false)
  useEffect(() => {
    const on = () => setLow(scrollY > innerHeight * 0.8)
    on()
    addEventListener('scroll', on, { passive: true })
    addEventListener('resize', on) // 기준이 창 높이라 높이가 바뀌어도 다시 본다(1차 리뷰, v2는 스크롤만 본다)
    return () => {
      removeEventListener('scroll', on)
      removeEventListener('resize', on)
    }
  }, [])
  const toTop = () => {
    scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
    onTop()
  }
  return (
    <button type="button" className="top-fab" hidden={!low} onClick={toTop}>
      <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeLinecap="round" strokeWidth="2" strokeLinejoin="round">
        <path d="M15 18l-6-6 6-6" />
      </svg>
      맨 위로
    </button>
  )
}
