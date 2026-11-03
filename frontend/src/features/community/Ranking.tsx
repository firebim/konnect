import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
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

// 내 순위의 두 버튼 앞 그림(시안 konnect_ui.html의 BADGE_IC·BUBBLE_IC, 2026-10-25 최종안)
const BADGE_IC = (
  <svg className="badge-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <circle cx="12" cy="9" r="5.5" />
    <path d="M8.6 13.4L7 21l5-2.6 5 2.6-1.6-7.6" />
    <path d="M12 6.6l.8 1.6 1.7.2-1.2 1.2.3 1.7-1.6-.8-1.6.8.3-1.7-1.2-1.2 1.7-.2z" fill="currentColor" stroke="none" />
  </svg>
)
const BUBBLE_IC = (
  <svg className="bubble-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M12 3.5c-5 0-9 3.3-9 7.4 0 2.2 1.1 4.1 2.9 5.5l-.7 3.7 4-2.1c.9.2 1.8.3 2.8.3 5 0 9-3.3 9-7.4S17 3.5 12 3.5z" />
  </svg>
)

// 점수 기준 창(community 3-16절, 시안 v2 rankRule). 졸업생만인 항목은 작은 '졸업생만'을 붙인다.
const RULES: [name: string, alumOnly: boolean, points: number][] = [
  ['리뷰', false, 10],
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
        리뷰는 참여 인증을 뺀 모든 항목을 채워야 점수가 돼요. 한 활동에는 리뷰를 하나만 쓸 수 있어요. 응답은 실제로 답을 보낸 대화만 세고, 질문을 받은 지 24시간 안에 첫 답을 보내면 2점을 더 받아요.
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

// 화면 아래에 붙은 우리 학회 순위(v2-1106.md 3-2절, 시안 v2 myRankCard). 내 학회가 순위에 없으면(무소속·빈 값) 순위 없이 보인다.
// 시상대 아래 끝의 감지용 요소(sentinel)가 카드 위쪽 끝보다 아래에 있으면 겹치는 것이라 숨긴다.
function MyRankDock({ data, me, sentinel }: { data: SocietyRank; me: Me; sentinel: React.RefObject<HTMLDivElement | null> }) {
  const navigate = useNavigate()
  const card = useRef<HTMLDivElement>(null)
  const [hidden, setHidden] = useState(false)
  useEffect(() => {
    const el = card.current
    const mark = sentinel.current
    if (!el || !mark) return
    // 카드가 놓인 높이(탭바 위)까지 뺀 영역 안에 감지용 요소가 있으면 시상대가 카드 위에 있다.
    const lift = parseFloat(getComputedStyle(el).bottom) || 0
    const io = new IntersectionObserver((entries) => {
      const e = entries.at(-1)!
      setHidden(!e.isIntersecting && e.rootBounds != null && e.boundingClientRect.top >= e.rootBounds.bottom - 1)
    }, { rootMargin: `0px 0px -${el.offsetHeight + lift}px 0px` })
    io.observe(mark)
    return () => io.disconnect()
  }, [sentinel, data])

  const mine = data.me
  const goal = mine.rank == null ? '' : mine.goal_rank != null ? `${mine.goal_rank}등까지 ${mine.goal_left}점` : '지금 1등이에요'
  const progress = mine.progress ?? 0
  const self = { photo_url: me.features.photo ? me.photo_url : null }
  return (
    <div className={`rk-me${hidden ? ' is-hidden' : ''}`} data-testid="rank-dock" ref={card} inert={hidden}>
      <div className="col">
        <div className="rk-me-card">
          <div className="rk-me-top">
            {mine.rank == null || !mine.society ? <Avatar person={self} className="rk-me-av" /> : <SocietyPhoto name={mine.society} className="rk-me-av" />}
            <div className="rk-me-main">
              <small>{`우리 학회 순위 · 학회 ${data.societies.length}개 중`}</small>
              {mine.rank == null ? (
                <b>
                  순위 없음 <span>{mine.society || '학회 미입력'}</span>
                </b>
              ) : (
                <b>
                  {`${mine.rank}등`} <span>{`${mine.society} · ${mine.score}점`}</span>
                </b>
              )}
            </div>
            {goal && <span className="rk-goal">{goal}</span>}
          </div>
          <div className={`rk-bar light${mine.rank != null && mine.rank <= 3 ? ` tier${mine.rank}` : ''}`} role="progressbar" aria-label="다음 목표까지" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
            <i style={{ width: `${progress}%` }} />
          </div>
          <div className="rk-me-btns">
            <button className="cta rk-write" onClick={() => navigate('/share')}>
              {BADGE_IC}리뷰 쓰기 +10점
            </button>
            <button className="cta rk-wait" onClick={() => navigate('/share')}>
              {BUBBLE_IC}
              {mine.waiting > 0 ? `답 기다리는 후배 ${mine.waiting}명` : '경험 나누기'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

// 랭킹 본문(front.md F78, 시안 v2 rankPageHtml). 제목·점수 기준·시즌 머리·학회 시상대와 아래에 붙은 우리 학회 카드다.
// 시상대는 눌러도 창이 열리지 않는다. 시상대 아래에 연락처 목록(F79)이 붙는다.
export function RankingBoard({ data, me }: { data: SocietyRank; me: Me }) {
  const rule = useSheet('rankRule')
  const sentinel = useRef<HTMLDivElement>(null)
  const { season } = data
  // 시상대 자리는 왼쪽 2등, 가운데 1등, 오른쪽 3등이다. 학회가 모자라면 그 자리는 비운다.
  const pods = [1, 0, 2].map((i) => ({ i, society: data.societies[i] }))

  return (
    <>
      <div className="col rk-top">
        <div className="rk-head">
          <h2>학회별 경험 나눔 랭킹</h2>
          <button className="rk-rule-btn" onClick={() => rule.show()}>
            점수 기준 <span aria-hidden="true">ⓘ</span>
          </button>
        </div>
      </div>
      <section className="rk-hero">
        <div className="col">
          <div className="rk-season">
            <div>
              <small>{`${season.name} 시즌`}</small>
              <h3>이번 학기 최고의 학회</h3>
            </div>
            <span className="rk-dday">{`시즌 종료 D-${season.days_left}`}</span>
          </div>
          <div className="rk-prog">
            <div className="rk-bar">
              <i style={{ width: `${season.progress}%` }} />
            </div>
            <small>{`학기 ${season.progress}% 지남`}</small>
          </div>
          <div className="rk-podium">
            {pods.map(({ i, society: s }) =>
              s ? (
                <div key={s.name} className={`rk-pd rk-pd${i + 1}`}>
                  {i === 0 && CROWN}
                  <SocietyPhoto name={s.name} className="rk-pav" />
                  <b>{s.name}</b>
                  <small>{`${s.members}명 합산`}</small>
                  {i === 0 && <span className="rk-title">최고의 학회</span>}
                  <span className="rk-block">
                    <strong>{s.rank}</strong>
                    <span>{`${s.score}점`}</span>
                    {i === 0 && s.helped > 0 ? <em>{`후배 ${s.helped}명이 도움 받음`}</em> : null}
                  </span>
                </div>
              ) : (
                <div key={i} />
              ),
            )}
          </div>
        </div>
      </section>
      <div className="rk-sentinel" ref={sentinel} aria-hidden="true" />
      <ContactList me={me} />
      <MyRankDock data={data} me={me} sentinel={sentinel} />
      <RuleSheet />
    </>
  )
}
