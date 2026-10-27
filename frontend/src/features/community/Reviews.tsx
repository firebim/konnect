import { Link, useLoaderData, useRouteLoaderData, type LoaderFunctionArgs } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { Me, MyReviews, Person, ReviewItem, Reviews } from '../../api/types.ts'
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
// 내 리뷰 목록(3-6절)은 맨 위에 프로그램 제목을 더하고 '내 리뷰' 이름표를 빼며, 숨긴 리뷰에 이름표를 붙인다.
function ReviewCard({ r, program, hidden }: { r: ReviewItem; program?: string; hidden?: boolean }) {
  const who = personText(r.author, { grad: true })
  return (
    <Link className="rv-card" to={`/reviews/${r.id}`}>
      {program !== undefined && <b className="rv-prog">{program}</b>}
      {hidden && <span className="rv-hidden">운영팀이 숨긴 리뷰예요 · 다른 사람에게 보이지 않아요</span>}
      <span className="exp-head">
        {r.term && <b className="rv-term">{r.term}</b>}
        {r.verified && <span className="vf-tag">✓ 참여 인증</span>}
        {r.mine && program === undefined && <span className="rv-mine">내 리뷰</span>}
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

export const myReviewsLoader = () => api<MyReviews>('GET', '/me/reviews')

// 내 리뷰(community 3-6절, 시안 konnect_ui.html:2846-2852). 순서는 받은 그대로이고, 위의 뒤로·제목 틀은 shell이다.
export function MyReviewsScreen() {
  const { items } = useLoaderData<MyReviews>()
  const me = useRouteLoaderData('root') as Me
  // 응답에 쓴 사람이 없어 '내가 작성 · {사람 정보}'를 내 정보로 만든다. 입학년도는 온보딩에서 받아 늘 있다.
  const self: Person = { id: me.id, name: '', role: me.role, department: me.department, adm_year: (me.student ?? me.alumni)?.adm_year ?? 0, photo_url: null }
  return (
    <main className="detail">
      {items.length === 0 ? (
        <div className="rv-empty">
          <p>아직 작성한 리뷰가 없어요</p>
          <p>참여한 프로그램의 상세 화면에서 리뷰를 남길 수 있어요</p>
        </div>
      ) : (
        items.map((r) => <ReviewCard key={r.id} r={{ ...r, mine: true, author: self }} program={r.program.title} hidden={r.hidden} />)
      )}
    </main>
  )
}
