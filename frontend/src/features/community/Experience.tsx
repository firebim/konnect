import { useId } from 'react'
import { Link } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { Experience, Me } from '../../api/types.ts'
import '../../styles/detail.css' // .rev-line·.kv-quote·.kv-none
import { STAR } from '../programs/NoticeCard.tsx'

// 상세의 리뷰 한 줄과 참여 경험 값을 받는다(community 6-2절). 상세 주소의 loader가 programs의 loadProgram과 함께 부른다.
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

// id는 프로그램 식별자, data는 loadExperience(id)의 값이다. 졸업생은 '선배' 대신 '사람'이다.
type Props = { id: number; data: Experience; me: Me }

// 리뷰 한 줄(community 3-1절, 시안 konnect_ui.html:2643, 2650): '★{평균} · 리뷰 {n}개 · 경험한 선배 {m}명 ›'.
// 리뷰가 없으면(평균이 null) 앞 두 칸 대신 '아직 리뷰가 없어요', 선배가 없으면 끝 칸을 뺀다. 누르면 참여 리뷰다.
// 별은 그림이라 화면 읽기에는 평균 앞에 '만족도'를 붙인다.
export function ReviewLine({ id, data, me }: Props) {
  const avg = data.score_avg?.toFixed(1)
  const people = data.people_count > 0 && `경험한 ${me.role === 'alumni' ? '사람' : '선배'} ${data.people_count}명`
  const rest = [avg ? `리뷰 ${data.review_count}개` : '아직 리뷰가 없어요', people].filter(Boolean).join(' · ')
  return (
    <Link className="rev-line" to={`/programs/${id}/reviews`} aria-label={avg ? `만족도 ${avg} · ${rest}` : undefined}>
      {avg && (
        <>
          <span className="rv-star">
            {STAR}
            {avg}
          </span>
          {' · '}
        </>
      )}
      {rest}
      {CHEV}
    </Link>
  )
}

// 참여 경험(community 3-1절, 시안 konnect_ui.html:2667-2670). 제목 오른쪽 글자 버튼은 리뷰가 있으면 '리뷰 모두 보기',
// 없으면 '리뷰 쓰기'이고 둘 다 참여 리뷰로 간다. 팁이 있는 리뷰가 없으면(tip이 null) 따옴표 줄을 뺀다(DIFF-316).
// 선배 칸의 '질문하기'·'보기'는 선배에게 질문하기·함께 경험한 사람으로 가고, 화면 읽기가 그 줄의 수를 설명으로 읽는다.
export function ExperienceSection({ id, data, me }: Props) {
  const alum = me.role === 'alumni'
  const avg = data.score_avg?.toFixed(1)
  const n = data.people_count
  const uid = useId()
  return (
    <section className="section">
      <div className="h-row">
        <h2>참여 경험</h2>
        <Link className="h-link" to={`/programs/${id}/reviews`}>
          {avg ? '리뷰 모두 보기' : '리뷰 쓰기'}
        </Link>
      </div>
      <dl className="kv">
        <dt>리뷰</dt>
        <dd>
          {avg ? (
            <>
              {`만족도 ${avg} · ${data.review_count}개`}
              {data.tip && <span className="kv-quote">{`“${data.tip}”`}</span>}
            </>
          ) : (
            <span className="kv-none">아직 없어요</span>
          )}
        </dd>
        <dt id={`${uid}-who`}>{alum ? '경험한 사람' : '선배'}</dt>
        <dd className="kv-flex">
          {n > 0 ? (
            <>
              <span id={`${uid}-n`}>{alum ? `${n}명` : `경험한 선배 ${n}명`}</span>
              {/* 졸업생 줄의 값은 '{m}명'뿐이라 칸 이름도 함께 읽는다 */}
              <Link className="h-link" to={`/programs/${id}/seniors`} aria-describedby={alum ? `${uid}-who ${uid}-n` : `${uid}-n`}>
                {alum ? '보기' : '질문하기'}
              </Link>
            </>
          ) : (
            <span className="kv-none">{alum ? '아직 없어요' : '아직 연결할 선배가 없어요'}</span>
          )}
        </dd>
      </dl>
    </section>
  )
}
