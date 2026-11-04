import { useEffect, useState } from 'react'
import { api, ApiError } from '../../api/client.ts'
import type { BoardCredits } from '../../api/types.ts'

// 올해 졸업 정보(v2-1106 3-7절). 학회별로 묶여 온다.
const loadCredits = () => api<BoardCredits>('GET', '/board/credits')

// 전달합니다 맨 위 졸업 정보 엔딩 크레딧(시안 v2 gradCreditsHtml). 학회 이름과 그 학회 사람이 아래에서 위로 올라간다.
// 움직임 줄이기 설정이면 CSS가 멈추고 손으로 넘기게 한다(board.css). 비었거나 받지 못하면 칸을 숨긴다(홈 슬라이드와 같다).
export function GradCredits() {
  const [data, setData] = useState<BoardCredits | null>(null)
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
        <small>졸업 정보 · 각 학회에서 받았어요</small>
        <h3>{`${data.year}년 졸업을 축하합니다`}</h3>
        <b>{`${data.total}명`}</b>
      </div>
      <div className="bd-cr-roll">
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
