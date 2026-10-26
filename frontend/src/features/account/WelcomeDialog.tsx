import { useEffect } from 'react'
import type { Me } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import icon from '../shell/konnect-app-icon.jpg'

// 환영 인사 창(account 3-7절, 시안 konnect_ui.html:3016). 온보딩을 마친 직후 shell이 첫 탭 위에 연다(shell 3-2절).
// 11/6까지는 모두 경영정보학부로 미리 채우므로 학과는 원문대로 고정한다.
export function WelcomeDialog({ role }: { role: Me['role'] }) {
  const { open, close } = useSheet('welcome')
  // 폭죽은 이 창이 터뜨린다(PLAN-737).
  useEffect(() => {
    if (open) fireConfetti()
  }, [open])
  return (
    <Sheet name="welcome" title="환영 인사" variant="pop">
      <img src={icon} alt="" />
      <h2>{`국민대학교 경영정보학부\n${role === 'alumni' ? '선배님' : '학우님'} 환영합니다!`}</h2>
      <button className="cta" onClick={close}>
        시작하기
      </button>
    </Sheet>
  )
}

// 폭죽(시안 konnect_ui.html:3119-3139): 화면 왼쪽·오른쪽 아래에서 가운데 위쪽으로 색종이를 쏘아 올리고, 중력으로 떨어지며
// 약 3초 뒤 사라진다. 움직임 줄이기 설정에서는 터뜨리지 않는다. 색은 시안의 것이다.
const COLORS = ['#2563EB', '#FFCE44', '#F9C3D7', '#B3D3F7', '#B4DEB6', '#FFC9A8', '#D5C8F2']

function fireConfetti() {
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
  const cv = document.createElement('canvas')
  const ctx = cv.getContext('2d')
  if (!ctx) return
  cv.className = 'confetti'
  document.body.appendChild(cv)
  const dpr = devicePixelRatio || 1
  const W = innerWidth
  const H = innerHeight
  cv.width = W * dpr
  cv.height = H * dpr
  ctx.scale(dpr, dpr)
  const parts = [
    [0, 1],
    [W, -1],
  ].flatMap(([x0, dir]) =>
    Array.from({ length: 70 }, (_, i) => {
      const a = ((50 + Math.random() * 30) * Math.PI) / 180
      const v = 9 + Math.random() * 9
      return {
        x: x0,
        y: H * 0.75,
        vx: dir * Math.cos(a) * v,
        vy: -Math.sin(a) * v,
        r: Math.random() * 6,
        vr: (Math.random() - 0.5) * 0.3,
        w: 6 + Math.random() * 6,
        h: 4 + Math.random() * 4,
        c: COLORS[i % COLORS.length],
      }
    }),
  )
  const start = performance.now()
  const frame = (now: number) => {
    const t = now - start
    ctx.clearRect(0, 0, W, H)
    ctx.globalAlpha = Math.max(0, 1 - Math.max(0, t - 2200) / 800)
    for (const p of parts) {
      p.vy += 0.25
      p.vx *= 0.99
      p.x += p.vx
      p.y += p.vy
      p.r += p.vr
      ctx.save()
      ctx.translate(p.x, p.y)
      ctx.rotate(p.r)
      ctx.fillStyle = p.c
      ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h)
      ctx.restore()
    }
    if (t < 3000) requestAnimationFrame(frame)
    else cv.remove()
  }
  frame(start)
}
