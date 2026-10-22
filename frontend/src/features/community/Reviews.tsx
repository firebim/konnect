import { Link, useLoaderData, type LoaderFunctionArgs } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { ReviewItem, Reviews } from '../../api/types.ts'
import '../../styles/detail.css' // .detail·.detail-top·.foot
import '../../styles/reviews.css'
import { STAR } from '../programs/NoticeCard.tsx'
import { personText } from './person.tsx'

// 참여 리뷰 주소의 받기 함수(community 8-2절, 6-3절). 숫자가 아닌 식별자는 loadExperience처럼 부르지 않고 404와 같게 던진다.
export async function reviewsLoader({ params }: LoaderFunctionArgs) {
  const id = params.id ?? ''
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'program_not_found', null)
  return api<Reviews>('GET', `/programs/${id}/reviews`)
}

// 별 5개(시안 konnect_ui.html:2936). n을 반올림한 수만큼 채우고, 이름은 화면의 평균처럼 소수 한 자리까지 읽는다.
export function Stars({ n }: { n: number }) {
  return (
    <span className="stars" role="img" aria-label={`만족도 ${Number(n.toFixed(1))}점`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <span key={i} className={i <= Math.round(n) ? 'on' : undefined}>
          {STAR}
        </span>
      ))}
    </span>
  )
}

// 리뷰 카드(3-2절, 시안 konnect_ui.html:2951-2956). 내 리뷰는 이름 자리에 '내가 작성'이고, 탈퇴한 사람은 '탈퇴한 사용자'만이다.
function ReviewCard({ r }: { r: ReviewItem }) {
  const who = personText(r.author, { grad: true })
  return (
    <Link className="rv-card" to={`/reviews/${r.id}`}>
      <span className="exp-head">
        <b className="rv-term">{r.term}</b>
        {r.verified && <span className="vf-tag">✓ 참여 인증</span>}
        {r.mine && <span className="rv-mine">내 리뷰</span>}
        <Stars n={r.score} />
      </span>
      <span className="exp-quote">{r.body}</span>
      <span className="exp-by">{[r.mine ? '내가 작성' : who.name, who.info].filter(Boolean).join(' · ')}</span>
    </Link>
  )
}

// 참여 리뷰(community 3-2절, 시안 konnect_ui.html:2752-2764). 위의 뒤로·제목 틀은 shell이다.
// 아래 버튼은 내 리뷰가 없으면 리뷰 쓰기, 있으면 흐린 '내 리뷰 수정하기', 숨긴 리뷰뿐이면 흐린 '내 리뷰 보기'다(DIFF-329).
export function ReviewsScreen() {
  const d = useLoaderData<Reviews>()
  const avg = d.score_avg
  const mine = d.my_review_id
  const [to, label] =
    mine === null
      ? [`/reviews/new?program=${d.program.id}`, '리뷰 쓰기']
      : d.my_review_hidden
        ? [`/reviews/${mine}`, '내 리뷰 보기']
        : [`/reviews/${mine}/edit`, '내 리뷰 수정하기']
  return (
    <main className="detail">
      <div className="detail-top">
        <p className="label">{d.program.dept}</p>
        <h2 className="title">{d.program.title}</h2>
      </div>
      {avg === null ? (
        <div className="rv-empty">
          <p>아직 리뷰가 없어요</p>
          <p>이 프로그램에 참여했다면 첫 리뷰를 남겨 보세요</p>
        </div>
      ) : (
        <>
          <div className="rv-hero">
            {/* 화면 읽기는 별 그림의 이름으로 평균을 읽는다 */}
            <b aria-hidden="true">{avg.toFixed(1)}</b>
            <div>
              <Stars n={avg} />
              <small>{`리뷰 ${d.review_count}개 · 참여자 ${d.review_count}명 중 ${d.recommend_count}명이 추천`}</small>
            </div>
          </div>
          <p className="rv-note">리뷰는 참여자 개인의 경험이에요. 자격 요건과 일정은 공지 원문에서 확인하세요.</p>
          <div>
            {d.items.map((r) => (
              <ReviewCard key={r.id} r={r} />
            ))}
          </div>
        </>
      )}
      <div className="foot">
        <Link className={mine === null ? 'cta rv-cta' : 'cta rv-cta weak'} to={to}>
          {label}
        </Link>
      </div>
    </main>
  )
}
