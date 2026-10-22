import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { Me, Rank } from '../../api/types.ts'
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

const ROLE_NAME = { student: '재학생', alumni: '졸업생' }

// 등수 변화(base PLAN-864): 오르면 빨간 ▲, 내리면 파란 ▼, 같으면 '-'.
function Move({ move }: { move: number }) {
  if (move > 0) return <small className="rk-up">{`▲ ${move}`}</small>
  if (move < 0) return <small className="rk-down">{`▼ ${-move}`}</small>
  return <small className="rk-same">-</small>
}

// 랭킹 본문(community 3-15절, 시안 konnect_ui.html:1745-1782). 제목·점수 기준·탭·시즌·시상대·4위부터 목록이다.
// 점수 기준 창과 화면 아래의 내 순위(MyRankDock)는 F58 ②다. 시상대와 목록의 사람은 사람 프로필 창, 내 줄은 마이페이지다.
export function RankingBoard({ data, me }: { data: Rank; me: Me }) {
  const navigate = useNavigate()
  const openPerson = usePersonSheet()
  const [role, setRole] = useState(data.role as Me['role'])
  const [shown, setShown] = useState(data)

  // 처음 받은 값은 내 신분이다. 다른 탭을 고르면 그 신분의 값을 받고, 받는 동안과 실패하면 앞의 값을 그대로 둔다.
  useEffect(() => {
    if (role === shown.role) return
    let stale = false
    loadRanking(role).then(
      (next) => !stale && setShown(next),
      (err) => {
        if (stale) return
        setRole(shown.role as Me['role'])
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
          <button className="rk-rule-btn">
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
                    key={p.rank + p.person.id}
                    className={`rk-pd rk-pd${p.rank}`}
                    aria-label={`${p.rank}등 ${t.name}${p.me ? '(나)' : ' 프로필 보기'}`}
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
                <button key={p.person.id} className={`rk-row${p.me ? ' me' : ''}`} aria-label={`${p.rank}등 ${t.name}`} onClick={() => go(p)}>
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
      <PersonSheet />
    </>
  )
}
