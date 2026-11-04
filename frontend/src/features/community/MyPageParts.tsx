import { useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import type { Activities, MyReviews, RankHistoryList } from '../../api/types.ts'
import '../../styles/mypage.css'
import { CHEV, CLOCK_IC, GROUP_ICON } from '../account/fields/common.tsx'
import { ActivitySection, RecentReviewSection } from './ProfileCard.tsx'

// 마이페이지의 community 부분(community 3-18절, 8-2절). 배치는 shell 3-9절이다.

// 마이페이지 기록(6-20절). 마이페이지 주소의 loader가 함께 받는다.
export const loadRankHistory = () => api<RankHistoryList>('GET', '/me/rank-history')

// MY PAGE의 참여한 활동(6-9절 GET /api/me/activities)과 최근 리뷰(6-8절 GET /api/me/reviews, 처음 쓴 때가 늦은 순이라 앞의 둘).
// MY PAGE 주소의 loader가 함께 받는다(시안 v2 me).
export async function loadMyActivity() {
  const [acts, reviews] = await Promise.all([api<Activities>('GET', '/me/activities'), api<MyReviews>('GET', '/me/reviews')])
  return {
    activities: acts.items.map((a) => a.program),
    reviews: reviews.items.slice(0, 2).map((r) => ({ id: r.id, score: r.score, program_title: r.program.title, body: r.body })),
  }
}
export type MyActivityData = Awaited<ReturnType<typeof loadMyActivity>>

// MY PAGE의 프로필 카드 아래(시안 v2 me): 참여한 활동 → 최근 리뷰. 사람 프로필 창과 같은 모양이고 활동을 누르면 상세를 기록에 쌓는다.
export function MyActivity({ data }: { data: MyActivityData }) {
  const navigate = useNavigate()
  return (
    <>
      <ActivitySection items={data.activities} onOpen={(id) => navigate(`/programs/${id}`)} />
      <RecentReviewSection items={data.reviews} />
    </>
  )
}

// 재학생의 경험 나누기 입구(시안 konnect_ui.html:1859-1860). waiting은 답을 기다리는 후배 수이고, 받기 전(null)이면
// 수 자리에 '–'다(shell 4-6절, DIFF-357). 누르면 경험 나누기를 기록에 쌓는다(재학생에게는 메뉴가 아닌 화면이다).
export function SeniorEntry({ waiting }: { waiting: number | null }) {
  const navigate = useNavigate()
  return (
    <button type="button" className="sn-entry" onClick={() => navigate('/share')}>
      <span>
        <b>경험 나누기</b>
        <small>{waiting ? `답을 기다리는 후배가 ${waiting}명 있어요` : '참여한 활동의 리뷰와 후배 질문을 모아 봐요'}</small>
      </span>
      {/* 수는 글에 이미 있고 '–'는 값이 아니라 화면 읽기에서 뺀다 */}
      {waiting === null ? (
        <i className="sn-count none" aria-hidden="true">
          –
        </i>
      ) : (
        waiting > 0 && (
          <i className="sn-count" aria-hidden="true">
            {waiting}
          </i>
        )
      )}
      {CHEV}
    </button>
  )
}

// 기록 묶음(시안 konnect_ui.html:2465-2467): 지난 학기마다 '{학기} 랭킹'과 '{신분} {N}명 중', 오른쪽 '{n}등 · {점수}점'. 없으면 안내다.
export function RankHistory({ data }: { data: RankHistoryList }) {
  return (
    <div className="set-group">
      <h2>
        {GROUP_ICON.기록}기록
      </h2>
      {data.items.length ? (
        data.items.map((h) => (
          <div key={`${h.season}-${h.role}`} className="set-row">
            <span>
              {`${h.season} 랭킹`}
              <small>{`${h.role === 'alumni' ? '졸업생' : '재학생'} ${h.total}명 중`}</small>
            </span>
            <span className="set-val">{`${h.rank}등 · ${h.score}점`}</span>
          </div>
        ))
      ) : (
        <div className="set-row empty">
          <i className="set-empty-ic">{CLOCK_IC}</i>
          <span>
            지난 학기 기록이 없어요<small>학기가 끝나면 그 학기의 랭킹 등수와 점수가 여기에 남아요</small>
          </span>
        </div>
      )}
    </div>
  )
}
