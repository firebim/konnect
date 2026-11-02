import { Link } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { Experience, Me } from '../../api/types.ts'
import '../../styles/detail.css' // .rev-row·.rev-line·.rev-sep
import { STAR } from '../programs/NoticeCard.tsx'

// 상세의 참여 경험 한 줄 값을 받는다(community 6-2절). 상세 주소의 loader가 programs의 loadProgram과 함께 부른다.
// 숫자가 아닌 식별자는 loadProgram처럼 부르지 않고 404와 같게 던진다.
export async function loadExperience(id: string) {
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'program_not_found', null)
  return api<Experience>('GET', `/programs/${id}/experience`)
}

export const CHEV = (
  <svg className="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
    <path d="M9 18l6-6-6-6" />
  </svg>
)

// id는 프로그램 식별자, data는 loadExperience(id)의 값이다.
type Props = { id: number; data: Experience; me: Me }

// 제목 아래 참여 경험 한 줄(시안 v2 detail의 revLine). 평점·리뷰·선배는 상세에서 여기 한 번만 둔다.
// 왼쪽 '★{평균} · 리뷰 {n} ›'은 참여 리뷰로 가고, 리뷰가 없으면(평균이 null) 재학생은 '아직 리뷰가 없어요', 졸업생은 '리뷰 쓰기'다.
// 오른쪽 '선배 {m}명에게 질문 ›'(졸업생은 '경험한 사람 {m}명 ›')은 선배 목록으로 가고, 사람이 없으면 세로선과 함께 뺀다.
// 별은 그림이라 화면 읽기에는 평균 앞에 '만족도'를 붙인다.
export function ReviewLine({ id, data, me }: Props) {
  const alum = me.role === 'alumni'
  const avg = data.score_avg?.toFixed(1)
  const n = data.people_count
  return (
    <div className="rev-row">
      <Link className="rev-line" to={`/programs/${id}/reviews`} aria-label={avg ? `만족도 ${avg} · 리뷰 ${data.review_count}` : undefined}>
        {avg ? (
          <>
            <span className="rv-star">
              {STAR}
              {avg}
            </span>
            {` · 리뷰 ${data.review_count}`}
          </>
        ) : alum ? (
          '리뷰 쓰기'
        ) : (
          '아직 리뷰가 없어요'
        )}
        {CHEV}
      </Link>
      {n > 0 && (
        <>
          <span className="rev-sep" aria-hidden="true" />
          <Link className="rev-line" to={`/programs/${id}/seniors`}>
            {alum ? `경험한 사람 ${n}명` : `선배 ${n}명에게 질문`}
            {CHEV}
          </Link>
        </>
      )}
    </div>
  )
}
