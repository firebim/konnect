import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../../api/client.ts'
import type { BoardCredits } from '../../api/types.ts'

// 올해 졸업 정보(v2-1106 3-7절). 학회별로 묶여 온다.
const loadCredits = () => api<BoardCredits>('GET', '/board/credits')

const SPEED = 0.036 // 1ms에 올라가는 px(1초에 36px)
const START = 216 // 열자마자 이름이 보이는 위치
const REST = 3000 // 손을 뗀 뒤 다시 움직이기까지

// 저절로 올라가고 끝까지 가면 처음부터 돈다(시안 v2 crTick). 손을 대고 있는 동안과 손을 떼거나 휠을 굴린 뒤 3초는 멈춰서
// 사람이 옮긴 자리에서 다시 이어 간다(crGrab·crLetGo). 키로 옮겨도 같다. 움직임 줄이기 설정이면 저절로 움직이지 않는다.
// pointercancel은 놓은 것이 아니다. 손가락으로 밀기 시작하면 브라우저가 보내고 손가락은 아직 닿아 있다. 뗀 것은 touchend·touchcancel로 본다.
function useRoll(on: boolean) {
  const roll = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!on) return
    let pos: number | null = START
    let hold = 0
    let last = performance.now()
    let frame = 0
    const tick = (t: number) => {
      const r = roll.current
      const dt = Math.min(t - last, 100)
      last = t
      if (r && t > hold && !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
        pos ??= r.scrollTop
        pos += dt * SPEED
        if (pos >= r.scrollHeight - r.clientHeight) pos = 0
        r.scrollTop = pos
      }
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    const inRoll = (e: Event) => roll.current?.contains(e.target as Node)
    const grab = (e: Event) => {
      if (!inRoll(e)) return
      pos = null
      hold = Infinity
    }
    const letGo = (e: Event) => {
      if (hold !== Infinity && !inRoll(e)) return
      pos = null
      hold = performance.now() + REST
    }
    const grabs = ['touchstart', 'pointerdown']
    const lets = ['touchend', 'touchcancel', 'pointerup', 'wheel', 'keydown']
    grabs.forEach((k) => addEventListener(k, grab, { passive: true }))
    lets.forEach((k) => addEventListener(k, letGo, { passive: true }))
    return () => {
      cancelAnimationFrame(frame)
      grabs.forEach((k) => removeEventListener(k, grab))
      lets.forEach((k) => removeEventListener(k, letGo))
    }
  }, [on])
  return roll
}

// Notice 맨 위 졸업 정보 엔딩 크레딧(시안 v2 gradCreditsHtml). 학회 이름과 그 학회 사람이 아래에서 위로 올라가고 손으로도 넘긴다.
// 비었거나 받지 못하면 칸을 숨긴다(홈 슬라이드와 같다).
export function GradCredits() {
  const [data, setData] = useState<BoardCredits | null>(null)
  const roll = useRoll(!!data?.groups.length)
  useEffect(() => {
    let on = true
    loadCredits().then(
      (d) => on && setData(d),
      (e) => {
        if (!(e instanceof ApiError)) throw e
      },
    )
    return () => {
      on = false
    }
  }, [])
  if (!data?.groups.length) return null
  return (
    <section className="bd-credits" aria-label={`${data.year}년 졸업 정보`}>
      <div className="bd-cr-head">
        <h3>{`${data.year}년 졸업을 축하합니다`}</h3>
        <b>{`${data.total}명`}</b>
      </div>
      <div ref={roll} className="bd-cr-roll" tabIndex={0}>
        <div className="bd-cr-track">
          {data.groups.map((g) => [
            <p key={g.society} className="bd-cr-soc">
              {g.society}
            </p>,
            ...g.names.map((n, i) => <p key={`${g.society}-${i}`}>{n}</p>),
          ])}
          <p className="bd-cr-end">Konnect가 여러분의 다음을 응원해요</p>
        </div>
      </div>
    </section>
  )
}
