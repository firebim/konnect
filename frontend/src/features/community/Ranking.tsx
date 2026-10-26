import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { Me, Rank } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import '../../styles/rank.css'
import { PersonSheet, usePersonSheet } from './PersonSheet.tsx'
import { Avatar, personText } from './person.tsx'

// 랭킹 값을 받는다(community 6-19절). 탭을 바꿀 때마다 그 신분으로 다시 받는다.
export const loadRanking = (role: Me['role']) => api<Rank>('GET', '/rank', { query: { role } })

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

const ROLE_NAME = { student: '재학생', alumni: '졸업생' }

// 등수 변화(base PLAN-864): 오르면 빨간 ▲, 내리면 파란 ▼, 같으면 '-'.
function Move({ move }: { move: number }) {
  if (move > 0) return <small className="rk-up">{`▲ ${move}`}</small>
  if (move < 0) return <small className="rk-down">{`▼ ${-move}`}</small>
  return <small className="rk-same">-</small>
}

// 점수 기준 창(community 3-16절, 시안 konnect_ui.html:3010-3013). 졸업생만인 항목은 작은 '졸업생만'을 붙인다.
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
        점수는 학기마다 새로 시작하고, 지난 학기 등수와 점수는 마이페이지의 기록에 남아요.
      </p>
      <button className="cta weak" onClick={close}>
        닫기
      </button>
    </Sheet>
  )
}

// 내 순위의 목표 글(3-15절). 1등이면 '지금 1등이에요'이고 목표가 없으면 빈 글이다. 경험 나누기의 내 순위도 쓴다.
export const rankGoal = (mine: Rank['me']) =>
  mine.rank === 1 ? '지금 1등이에요' : mine.goal_rank != null ? `${mine.goal_rank}등까지 ${mine.goal_left}점` : ''

// 화면 아래에 붙은 내 순위(community 3-15절, 시안 konnect_ui.html:1771-1782, 1784-1802). 보고 있는 탭과 관계없이 내 신분의 순위다.
// 시상대 아래 끝의 감지용 요소(sentinel)가 카드 위쪽 끝보다 아래에 있으면 겹치는 것이라 숨긴다.
function MyRankDock({ mine, me, sentinel }: { mine: Rank['me']; me: Me; sentinel: React.RefObject<HTMLDivElement | null> }) {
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
  }, [sentinel, mine])

  const goal = rankGoal(mine)
  const self = { id: me.id, name: me.name ?? '', role: me.role, department: null, adm_year: 0, photo_url: me.features.photo ? me.photo_url : null }
  const tier = mine.rank != null && mine.rank <= 3 ? ` tier${mine.rank}` : ''
  return (
    <div className={`rk-me${hidden ? ' is-hidden' : ''}`} data-testid="rank-dock" ref={card} inert={hidden}>
      <div className="col">
        <div className="rk-me-card">
          <div className="rk-me-top">
            <Avatar person={self} className="rk-me-av" />
            <div className="rk-me-main">
              <small>{`내 순위 · ${ROLE_NAME[mine.role]} ${mine.total}명 중`}</small>
              {mine.rank == null ? (
                <b>리뷰를 쓰면 랭킹에 올라요</b>
              ) : (
                <b>
                  {`${mine.rank}등`} <span>{`${mine.score}점`}</span>
                </b>
              )}
            </div>
            {goal && <span className="rk-goal">{goal}</span>}
          </div>
          <div className={`rk-bar light${tier}`} role="progressbar" aria-label="다음 목표까지" aria-valuenow={mine.progress} aria-valuemin={0} aria-valuemax={100}>
            <i style={{ width: `${mine.progress}%` }} />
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

// 랭킹 본문(community 3-15절, 시안 konnect_ui.html:1745-1782). 제목·점수 기준·탭·시즌·시상대·4위부터 목록이다.
// 시상대와 목록의 사람은 사람 프로필 창, 내 줄은 마이페이지다.
export function RankingBoard({ data, me }: { data: Rank; me: Me }) {
  const navigate = useNavigate()
  const openPerson = usePersonSheet()
  const rule = useSheet('rankRule')
  const sentinel = useRef<HTMLDivElement>(null)
  const [role, setRole] = useState(data.role)
  const [shown, setShown] = useState(data)
  // 다시 받기로 새 값이 오면 탭과 목록을 그 값으로 바꾼다(렌더 중에 맞추는 방식).
  const [from, setFrom] = useState(data)
  if (from !== data) {
    setFrom(data)
    setShown(data)
    setRole(data.role)
  }

  // 처음 받은 값은 내 신분이다. 다른 탭을 고르면 그 신분의 값을 받고, 받는 동안과 실패하면 앞의 값을 그대로 둔다.
  useEffect(() => {
    if (role === shown.role) return
    let stale = false
    loadRanking(role).then(
      (next) => !stale && setShown(next),
      (err) => {
        if (stale) return
        setRole(shown.role)
        toastApiError(err)
      },
    )
    return () => {
      stale = true
    }
  }, [role, shown.role])

  const order: Me['role'][] = me.role === 'alumni' ? ['alumni', 'student'] : ['student', 'alumni']
  const { season } = shown
  const go = (p: { me: boolean; person: { id: number } }) => (p.me ? navigate('/me') : openPerson(p.person.id))
  // 시상대 자리는 왼쪽 2등, 가운데 1등, 오른쪽 3등이다. 사람이 없는 자리는 비운다.
  const pods = [1, 0, 2].map((i) => shown.podium[i])

  return (
    <>
      <div className="col rk-top">
        <div className="rk-head">
          <h2>경험 나눔 랭킹</h2>
          <button className="rk-rule-btn" onClick={() => rule.show()}>
            점수 기준 <span aria-hidden="true">ⓘ</span>
          </button>
        </div>
        <div className="rk-tabs" role="tablist">
          {order.map((r) => (
            <button key={r} role="tab" aria-selected={role === r} onClick={() => setRole(r)}>
              {ROLE_NAME[r]}
            </button>
          ))}
        </div>
      </div>
      <section className="rk-hero">
        <div className="col">
          <div className="rk-season">
            <div>
              <small>{`${season.name} 시즌`}</small>
              <h3>이번 학기 최고의 길잡이</h3>
            </div>
            <span className="rk-dday">{`시즌 종료 D-${season.days_left}`}</span>
          </div>
          <div className="rk-prog">
            <div className="rk-bar">
              <i style={{ width: `${season.progress}%` }} />
            </div>
            <small>{`학기 ${season.progress}% 지남`}</small>
          </div>
          {shown.podium.length === 0 ? (
            <p className="rk-empty">아직 랭킹에 오른 사람이 없어요</p>
          ) : (
            <div className="rk-podium">
              {pods.map((p, k) => {
                if (!p) return <div key={k} />
                const t = personText(p.person, { grad: true })
                return (
                  <button
                    key={p.person.id}
                    className={`rk-pd rk-pd${p.rank}`}
                    aria-label={`${p.rank}등 ${t.name}${p.me ? '(나)' : ' 프로필 보기'}, ${p.score}점, ${p.title}`}
                    onClick={() => go(p)}
                  >
                    {p.rank === 1 && CROWN}
                    <Avatar person={p.person} className="rk-pav" />
                    <b>{t.name}</b>
                    <small>{t.info}</small>
                    <span className="rk-title">{p.title}</span>
                    <span className="rk-block">
                      <strong>{p.rank}</strong>
                      <span>{`${p.score}점`}</span>
                      {p.helped ? <em>{`후배 ${p.helped}명이 도움 받음`}</em> : null}
                    </span>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </section>
      <div className="rk-sentinel" ref={sentinel} aria-hidden="true" />
      <div className="col rk-list">
        {shown.list.length > 0 && (
          <>
            <div className="rk-list-head">
              <h3>4위부터</h3>
              <small>어제보다</small>
            </div>
            {shown.list.map((p) => {
              const t = personText(p.person, { grad: true })
              return (
                <button key={p.person.id} className={`rk-row${p.me ? ' me' : ''}`} onClick={() => go(p)}>
                  <span className="rk-no">{p.rank}</span>
                  <Avatar person={p.person} className="rk-av" />
                  <span className="rk-who">
                    <span>
                      <b>{p.me ? `${t.name} (나)` : t.name}</b>
                      <span className="rk-tag">{p.title}</span>
                    </span>
                    <small>{t.info}</small>
                  </span>
                  <span className="rk-sc">
                    <b>{`${p.score}점`}</b>
                    <Move move={p.move} />
                  </span>
                </button>
              )
            })}
          </>
        )}
      </div>
      <MyRankDock mine={shown.me} me={me} sentinel={sentinel} />
      <PersonSheet />
      <RuleSheet />
    </>
  )
}
