import { useContext } from 'react'
import { useNavigate } from 'react-router'
import type { Me } from '../../api/types.ts'
import { useGoRoot } from '../../lib/history.ts'
import { CountsContext } from './Frame.tsx'

// 마이페이지 바로가기 세 칸(shell 3-9절, 시안 konnect_ui.html:2722-2726). 재학생은 관심 프로그램·내 리뷰·대화 요청,
// 졸업생은 내 리뷰·참여한 활동·대화 요청이다. 수는 화면 틀이 받은 값이고 받기 전이나 한 번도 받지 못했으면 '–'다
// (4-6절, DIFF-357). 내 리뷰는 기록에 쌓고, 나머지는 상위 화면이라 지나온 기록을 비운다(4-3절).
export function Shortcuts({ role }: { role: Me['role'] }) {
  const { summary, plans } = useContext(CountsContext)
  const navigate = useNavigate()
  const goRoot = useGoRoot()
  // 화면 읽기 이름은 수와 새 요청 점을 함께 읽는다('대화 요청 3개, 새 요청 있음').
  const tile = (name: string, count: number | undefined, go: () => void, fresh?: boolean) => (
    <button
      key={name}
      type="button"
      className="pf-tile"
      aria-label={count === undefined ? name : `${name} ${count}개${fresh ? ', 새 요청 있음' : ''}`}
      onClick={go}
    >
      <b>
        {count ?? '–'}
        {fresh && <i className="pf-new" aria-hidden="true" />}
      </b>
      <span>{name}</span>
    </button>
  )
  const reviews = tile('내 리뷰', summary?.my_reviews, () => navigate('/me/reviews'))
  return (
    <div className="pf-tiles">
      {role === 'student'
        ? [tile('관심 프로그램', plans?.programs.length, () => goRoot('/?tab=saved')), reviews]
        : [reviews, tile('참여한 활동', summary?.activities, () => goRoot('/share'))]}
      {tile('대화 요청', summary?.request_count, () => goRoot('/chat?tab=req'), summary?.new_request)}
    </div>
  )
}
