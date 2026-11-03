import { api } from '../../api/client.ts'
import type { Me, MyRank, SocietyRank } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import '../../styles/rank.css'
import { ContactList } from './Contacts.tsx'
import { Avatar } from './person.tsx'
import { SOCIETY_IMG } from './societies/index.ts'

// 학회별 랭킹 값을 받는다(v2-1106.md 3-2절·4절). 재학생과 졸업생이 같은 순위라 신분을 보내지 않는다.
export const loadRanking = () => api<SocietyRank>('GET', '/rank')

const CROWN = (
  <svg className="rk-crown" viewBox="0 0 48 30" aria-hidden="true">
    <path d="M4 9l10 8 10-14 10 14 10-8-4 19H8z" />
    <circle cx="24" cy="20" r="2.6" />
  </svg>
)

// 점수 기준 창(community 3-16절, 시안 v2 rankRule). 졸업생만인 항목은 작은 '졸업생만'을 붙인다.
const FIRST_REVIEW_POINTS = 5
const RULES: [name: string, alumOnly: boolean, points: number][] = [
  ['리뷰', false, 10],
  ['첫 리뷰 보너스', false, FIRST_REVIEW_POINTS],
  ["리뷰의 '도움이 됐어요'", false, 5],
  ['응답', true, 3],
  ['24시간 안 응답', true, 2],
  ['응답 만족', false, 3],
  ['추천인', true, 5],
]

// 후배의 질문에 답해 받을 수 있는 점수의 합(응답 + 24시간 안 응답 + 응답 만족). 경험 나누기의 안내 창이 쓴다.
export const ANSWER_MAX_POINTS = RULES.filter(([name]) => ['응답', '24시간 안 응답', '응답 만족'].includes(name)).reduce(
  (sum, [, , points]) => sum + points,
  0,
)

function RuleSheet() {
  const { close } = useSheet('rankRule')
  return (
    <Sheet name="rankRule" title="점수 기준">
      <h2 aria-hidden="true">점수 기준</h2>
      <ul className="rk-rules">
        {RULES.map(([name, alumOnly, points]) => (
          <li key={name}>
            <span>
              {name}
              {alumOnly && (
                <>
                  {' '}
                  <small>졸업생만</small>
                </>
              )}
            </span>
            <b>{`${points}점`}</b>
          </li>
        ))}
      </ul>
      <p className="rk-rule-note">
        {`리뷰는 참여 인증을 뺀 모든 항목을 채워야 점수가 돼요. 아직 리뷰가 없는 활동에 첫 리뷰를 쓰면 ${FIRST_REVIEW_POINTS}점을 더 받아요. 한 활동에는 리뷰를 하나만 쓸 수 있어요. 응답은 실제로 답을 보낸 대화만 세고, 질문을 받은 지 24시간 안에 첫 답을 보내면 2점을 더 받아요.`}
        <br />
        점수는 학기마다 새로 시작하고, 지난 학기 등수와 점수는 내 정보의 기록에 남아요.
      </p>
      <button className="cta weak" onClick={close}>
        닫기
      </button>
    </Sheet>
  )
}

// 경험 나누기의 내 순위 목표 글(3-15절). 1등이면 '지금 1등이에요'이고 목표가 없으면 빈 글이다.
export const rankGoal = (mine: MyRank) =>
  mine.rank === 1 ? '지금 1등이에요' : mine.goal_rank != null ? `${mine.goal_rank}등까지 ${mine.goal_left}점` : ''

// 학회 사진 동그라미(시안 v2 rk-soc). 글자가 가장자리에 닿는 E-bizen만 안쪽에 맞춘다. 사진이 없는 이름이면 기본 그림이다.
function SocietyPhoto({ name, className }: { name: string; className: string }) {
  const src = SOCIETY_IMG[name as keyof typeof SOCIETY_IMG]
  if (!src) return <Avatar person={null} className={className} />
  return <img className={`av-img ${className} rk-soc${name === 'E-bizen' ? ' fit' : ''}`} src={src} alt="" />
}

// 랭킹 본문(front.md F78·F90, 시안 v2 rankPageHtml). 제목·점수 기준·시즌 종료 D-day 알약·학회 시상대다.
// 시상대는 눌러도 창이 열리지 않는다. 시상대 아래에 연락처 목록(F79)이 붙는다. 우리 학회 순위 카드는 v2에 없다.
export function RankingBoard({ data, me }: { data: SocietyRank; me: Me }) {
  const rule = useSheet('rankRule')
  // 시상대 자리는 왼쪽 2등, 가운데 1등, 오른쪽 3등이다. 학회가 모자라면 그 자리는 비운다.
  const pods = [1, 0, 2].map((i) => ({ i, society: data.societies[i] }))

  return (
    <>
      <div className="col rk-top">
        <div className="rk-head">
          <h2>Konnect Ranking</h2>
          <button className="rk-rule-btn" onClick={() => rule.show()}>
            점수 기준 <span aria-hidden="true">ⓘ</span>
          </button>
        </div>
      </div>
      <section className="rk-hero">
        <div className="col">
          <div className="rk-season">
            <span className="rk-dday">{`시즌 종료 D-${data.season.days_left}`}</span>
          </div>
          <div className="rk-podium">
            {pods.map(({ i, society: s }) =>
              s ? (
                <div key={s.name} className={`rk-pd rk-pd${i + 1}`}>
                  {i === 0 && CROWN}
                  <SocietyPhoto name={s.name} className="rk-pav" />
                  <b>{s.name}</b>
                  <span className="rk-block">
                    <strong>
                      {s.rank}
                      <sup>{['st', 'nd', 'rd'][s.rank - 1] ?? 'th'}</sup>
                    </strong>
                    <span>{`${s.score}점`}</span>
                  </span>
                </div>
              ) : (
                <div key={i} />
              ),
            )}
          </div>
        </div>
      </section>
      <ContactList me={me} />
      <RuleSheet />
    </>
  )
}
