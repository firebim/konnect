import { Link } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { Experience, Me, Reviews, Seniors } from '../../api/types.ts'
import '../../styles/detail.css' // .xp-card
import { STAR } from '../programs/NoticeCard.tsx'
import { Avatar } from './person.tsx'

// 상세의 선배 경험 카드 값을 받는다(community 6-2절). 상세 주소의 loader가 programs의 loadProgram과 함께 부른다.
// 카드의 추천 수·첫 리뷰는 참여 리뷰(6-3절), 얼굴·보통 응답 시간은 선배 목록(6-11절)에서 온다. 리뷰나 사람이 있을 때만
// 참여 경험을 받은 바로 뒤에 부른다(프로그램을 기다리지 않는다). 숫자가 아닌 식별자는 loadProgram처럼 부르지 않고 404와 같게 던진다.
export async function loadExperience(id: string) {
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'program_not_found', null)
  const data = await api<Experience>('GET', `/programs/${id}/experience`)
  const [reviews, seniors] = await Promise.all([
    data.review_count ? api<Reviews>('GET', `/programs/${id}/reviews`) : null,
    data.people_count ? api<Seniors>('GET', `/programs/${id}/seniors`) : null,
  ])
  return { data, reviews, seniors }
}

export const CHEV = (
  <svg className="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
    <path d="M9 18l6-6-6-6" />
  </svg>
)

// id는 프로그램 식별자, 나머지는 loadExperience(id)의 값이다.
type Props = { id: number; me: Me } & Awaited<ReturnType<typeof loadExperience>>

// 상세의 선배 경험 카드(시안 v2 expCard). 재학생 '선배 경험', 졸업생 '참여 경험' 구역이고 공지 요약 위에 둔다.
// 위쪽은 평점 줄(→ 참여 리뷰)과 첫 리뷰 본문 한 줄(→ 그 리뷰), 리뷰가 없으면 첫 리뷰를 권하는 줄(→ 참여 리뷰)이다.
// 아래쪽은 경험한 사람의 얼굴(세 명까지, 사진이 없으면 기본 아이콘)·인원·보통 응답 시간과 작은 '질문하기'(졸업생 '보기', → 선배 목록)이고,
// 사람이 없으면 두지 않는다. 선배 목록을 받았으면 인원·얼굴·아래쪽을 모두 그 목록 하나로 정한다(참여 경험을 받은 뒤 사람이 줄어도 어긋나지 않는다). 보통 응답 시간은 응답 일수가 있는 사람의 평균을 반올림하고, 아무에게도 없으면 그 줄을 뺀다.
export function ExperienceCard({ id, data, reviews, seniors, me }: Props) {
  const alum = me.role === 'alumni'
  // 참여 리뷰를 받았으면 평균·리뷰 수·추천 수를 모두 그 응답에서 읽는다. 참여 경험을 받은 뒤 리뷰가 늘어도 'N명 중 M명'이 어긋나지 않는다.
  const counts = reviews ?? data
  const avg = counts.score_avg?.toFixed(1)
  const n = counts.review_count
  const rec = `${n}명 중 ${reviews?.recommend_count ?? 0}명이 추천`
  const first = reviews?.items[0]
  const people = seniors?.items ?? []
  const days = people.flatMap((s) => (s.resp?.days != null ? [s.resp.days] : []))
  const usual = days.length ? Math.round(days.reduce((a, d) => a + d, 0) / days.length) : null
  return (
    <section className="section">
      <div className="h-row">
        <h2>{alum ? '참여 경험' : '선배 경험'}</h2>
      </div>
      <div className="xp-card">
        {avg ? (
          <>
            <Link className="xp-sum" to={`/programs/${id}/reviews`} aria-label={`만족도 ${avg} · ${rec} · 리뷰 ${n}개 모두 보기`}>
              <b>
                {STAR}
                {avg}
              </b>
              <small>{rec}</small>
              <span className="xp-more">
                {`리뷰 ${n}개 모두 보기`}
                {CHEV}
              </span>
            </Link>
            {first && (
              <Link className="xp-q" to={`/reviews/${first.id}`}>
                <span>{first.body}</span>
              </Link>
            )}
          </>
        ) : (
          <Link className="xp-empty" to={`/programs/${id}/reviews`}>
            <b>아직 리뷰가 없어요</b>
            <small>이 프로그램에 참여했다면 첫 리뷰를 남겨 보세요</small>
          </Link>
        )}
        {people.length > 0 && (
          <div className="xp-sn">
            <div className="xp-who">
              <span className="xp-avs" aria-hidden="true">
                {people.slice(0, 3).map((s) => (
                  <Avatar key={s.person.id} person={s.person} className="xp-av" />
                ))}
              </span>
              <span>
                <b>{alum ? `경험한 사람 ${people.length}명` : `선배 ${people.length}명`}</b>
                {usual !== null && <small>{`보통 ${usual}일 안에 답해요`}</small>}
              </span>
              <Link className="cta weak xp-ask" to={`/programs/${id}/seniors`} aria-label={alum ? '함께 경험한 사람 보기' : '선배에게 질문하기'}>
                {alum ? '보기' : '질문하기'}
              </Link>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
