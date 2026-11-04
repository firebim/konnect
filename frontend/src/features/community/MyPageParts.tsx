import { useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import type { Me, RankHistoryList } from '../../api/types.ts'
import '../../styles/mypage.css'
import { CHEV, CLOCK_IC, GROUP_ICON } from '../account/fields/common.tsx'

// 마이페이지의 community 부분(community 3-18절, 8-2절). 배치는 shell 3-9절이다.

// 마이페이지 기록(6-20절). 마이페이지 주소의 loader가 함께 받는다.
export const loadRankHistory = () => api<RankHistoryList>('GET', '/me/rank-history')

// MY PAGE '내 활동' 묶음(시안 v2 myActsHtml, front.md F89). 다른 길이 없는 화면만 둔다: 내 리뷰(재학생·졸업생)와 경험 나누기(재학생만,
// 졸업생은 아래 메뉴). 관심 프로그램·대화 요청·참여한 활동은 다른 길이 있어 두지 않는다. reviews는 내 리뷰 수, waiting은 답을 기다리는
// 후배 수이고 화면 틀이 받은 값이다. 받기 전(null)이면 수 자리에 '–'다(shell 4-6절, DIFF-357). 두 줄 모두 기록에 쌓는다.
export function MyActs({ role, reviews, waiting }: { role: Me['role']; reviews: number | null; waiting: number | null }) {
  const navigate = useNavigate()
  return (
    <div className="set-group">
      <h2>
        {GROUP_ICON.활동}내 활동
      </h2>
      <button type="button" className="set-row" onClick={() => navigate('/me/reviews')}>
        <span>내 리뷰</span>
        <span className="set-val">{reviews === null ? '–' : `${reviews}개`}</span>
        {CHEV}
      </button>
      {role === 'student' && (
        <button type="button" className="set-row" onClick={() => navigate('/share')}>
          <span>
            경험 나누기<small>{waiting ? `답을 기다리는 후배가 ${waiting}명 있어요` : '참여한 활동의 리뷰와 후배 질문을 모아 봐요'}</small>
          </span>
          {/* 수는 글에 이미 있고 '–'는 값이 아니라 화면 읽기에서 뺀다 */}
          <span className="set-val">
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
          </span>
          {CHEV}
        </button>
      )}
    </div>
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
