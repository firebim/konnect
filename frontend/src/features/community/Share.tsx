import { useEffect, useId, useMemo, useReducer, useRef, useState, type UIEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED } from '../../api/errors.ts'
import type { Me, Share } from '../../api/types.ts'
import { useSheet } from '../../components/Sheet.tsx'
import { relTime } from '../../lib/date.ts'
import { useDragScroll } from '../../lib/dragScroll.ts'
import '../../styles/rank.css'
import '../../styles/share.css'
import { CHEV } from '../account/fields/common.tsx'
import { toastMeError } from '../account/me.ts'
import { STAR } from '../programs/NoticeCard.tsx'
import { useRefreshScreen } from '../shell/nav.ts'
import { ActivitiesSheet, useActivitiesSheet } from './ActivitiesSheet.tsx'
import { DeclineDialog, toastDeclined } from './ChatRoom.tsx'
import { personText } from './person.tsx'
import { ANSWER_MAX_POINTS, rankGoal } from './Ranking.tsx'

// 경험 나누기 값을 받는다(community 6-18절).
export const loadShare = () => api<Share>('GET', '/share')

// 네 부품이 받는 값(community 8-2절). me는 11/6 뒤 경력 확인 창이 쓴다.
type Parts = { data: Share; me: Me; onCountsChanged: () => void }

// 그림(시안 konnect_ui.html:1558, 2943-2946)
const LOCK = (
  <svg className="lock" viewBox="0 0 24 24" aria-hidden="true">
    <rect x="5" y="10.5" width="14" height="10" rx="2" />
    <path d="M8.5 10.5V8a3.5 3.5 0 017 0v2.5" />
  </svg>
)
const EYE = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" />
    <circle cx="12" cy="12" r="3" />
  </svg>
)
const HEART = (
  <svg className="heart" viewBox="0 0 24 24" aria-hidden="true">
    <path d="M12 20.5s-7.5-4.6-7.5-10.2C4.5 7.4 6.7 5.5 9.1 5.5c1.3 0 2.3.6 2.9 1.6.6-1 1.6-1.6 2.9-1.6 2.4 0 4.6 1.9 4.6 4.8 0 5.6-7.5 10.2-7.5 10.2z" />
  </svg>
)
const ASK = (
  <svg className="ask-ic" viewBox="0 0 24 24" aria-hidden="true">
    <circle cx="12" cy="12" r="9" />
    <path d="M9.6 9.3a2.5 2.5 0 014.8.9c0 1.7-2.4 2.2-2.4 3.6" />
    <circle cx="12" cy="17" r=".6" fill="currentColor" />
  </svg>
)
const PLUS = (
  <svg className="plus-c" viewBox="0 0 24 24" aria-hidden="true">
    <circle cx="12" cy="12" r="9" />
    <path d="M12 8v8M8 12h8" />
  </svg>
)

// 안내 창의 경광등(시안 konnect_ui.html:3072). 그라데이션 id는 useId로 만들어 화면에 둘 이상 그려져도 겹치지 않는다.
function Siren() {
  const id = useId()
  return (
    <svg className="siren" viewBox="0 0 48 48" aria-hidden="true">
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#FF6B6B" />
          <stop offset="1" stopColor="#D61F2C" />
        </linearGradient>
      </defs>
      <path d="M24 4v5M10.5 9.5l3.4 3.6M37.5 9.5l-3.4 3.6M5 20h4.5M43 20h-4.5" stroke="#FFC233" strokeWidth="3" strokeLinecap="round" />
      <path d="M13 34V25a11 11 0 0122 0v9z" fill={`url(#${id})`} />
      <path d="M18.5 22a5.5 5.5 0 015-4.5" stroke="#fff" strokeOpacity=".75" strokeWidth="2.6" strokeLinecap="round" fill="none" />
      <rect x="9" y="33" width="30" height="7" rx="3" fill="#B9A7F0" />
      <rect x="9" y="37" width="30" height="3" rx="1.5" fill="#9883E0" />
    </svg>
  )
}

const HOUR = 3_600_000
const DAY = 24 * HOUR
const msLeft = (until: string) => Date.parse(until) - Date.now()

// 빠른 응답 안내(3-13절, 시안 konnect_ui.html:2814). fast_until까지 남은 시간과 첫 질문부터 지난 시간 막대이고, 지났으면 숨긴다(DEC-338).
// 기기 시계가 늦어도 남은 시간은 24시간을 넘지 않는다. urgent는 여러 장 중 가장 급한 첫 카드의 붉은 모양이다.
function FastBox({ until, urgent }: { until: string; urgent: boolean }) {
  const left = Math.min(msLeft(until), DAY)
  if (left <= 0) return null
  const text = left >= HOUR ? `${Math.floor(left / HOUR)}시간` : `${Math.max(1, Math.ceil(left / 60_000))}분`
  return (
    <div className={urgent ? 'sn-fast urgent' : 'sn-fast'}>
      <div className="sn-fast-top">
        <span>
          24시간 안에 답하면 <b>+2점</b>
        </span>
        <small>{`${text} 남음`}</small>
      </div>
      <div className="sn-fast-bar" aria-hidden="true">
        <i style={{ width: `${Math.round(((DAY - left) / DAY) * 100)}%` }} />
      </div>
    </div>
  )
}

// 남은 시간이 적은 카드가 앞이다. 지났거나 없는 카드는 Infinity라 원래 순서대로 뒤에 간다(정렬은 안정이다).
const fastKey = (w: Share['waiting'][number]) => {
  const left = w.fast_until ? msLeft(w.fast_until) : 0
  return left > 0 ? Math.min(left, DAY) : Infinity
}
// 넘기는 상자 안에서 i번째 카드가 첫 카드보다 오른쪽으로 떨어진 거리
const cardLeft = (box: HTMLElement, i: number) => (box.children[i] as HTMLElement).offsetLeft - (box.children[0] as HTMLElement).offsetLeft

// ① 답을 기다리는 후배(3-13절, 시안 konnect_ui.html:2814-2824, 2835-2836). 카드의 질문 부분과 답변하기는 대화방이고,
// 답변하기는 대기 중이면 수락한 뒤 간다. 대기 중이면 다른 선배에게 넘기기(요청 거절 확인 창)가 있다.
// 여럿이면 카드를 옆으로 넘기고(1/N과 점이 따라간다) 남은 시간이 가장 적은 카드가 맨 앞이다. 줄 세우기는 받을 때 한 번만 해서 보는 동안 카드가 자리를 옮기지 않는다.
// 열어 둔 동안 1분마다 다시 센다.
export function ShareWaiting({ data, me, onCountsChanged }: Parts) {
  const navigate = useNavigate()
  const refresh = useRefreshScreen()
  const declineSheet = useSheet<number>('chat-decline')
  const { waiting } = data
  const [, tick] = useReducer((n: number) => n + 1, 0)
  useEffect(() => {
    const timer = setInterval(tick, 60_000)
    return () => clearInterval(timer)
  }, [])
  const sorted = useMemo(() => [...waiting].sort((a, b) => fastKey(a) - fastKey(b) || 0), [waiting])
  const n = sorted.length
  const many = n > 1
  const box = useRef<HTMLDivElement>(null)
  useDragScroll(box, { snap: true }) // PC 마우스로 끌어 넘기고 놓으면 카드에 맞춘다
  const [page, setPage] = useState(0)
  // 한 장으로 줄어 상자가 없어지면 다음에 다시 여럿이 될 때 처음부터 보인다. 카드가 줄어도 남은 카드 안에 머문다.
  if (!many && page !== 0) setPage(0)
  const shown = Math.min(page, n - 1)
  const slide = (e: UIEvent<HTMLDivElement>) => setPage(Math.min(n - 1, Math.max(0, Math.round(e.currentTarget.scrollLeft / cardLeft(e.currentTarget, 1)))))
  // 수락·거절이 실패했다. 404(지워진 요청)·409(이미 처리됨)는 다른 기기 등에서 바뀐 것이라 다시 받고, 그 밖은 공통 저장 실패 문구다(6-17절).
  // 409 account_changed는 요청이 바뀐 것이 아니라 계정이 바뀐 것이라 다시 받지 않고 토스트로 새로 고치라고 알린다.
  const gone = (e: unknown) => e instanceof ApiError && (e.status === 404 || e.status === 409) && e.code !== 'account_changed'
  const failed = (e: unknown) => (gone(e) ? void refresh() : toastMeError(e, SAVE_FAILED))
  const changed = () => {
    onCountsChanged()
    void refresh()
  }

  const answer = (w: Share['waiting'][number]) => {
    if (w.status === 'accepted') return void navigate(`/chat/${w.id}`)
    api('POST', `/chat/${w.id}/accept`, { query: { me_id: me.id } }).then(() => {
      onCountsChanged()
      void navigate(`/chat/${w.id}`)
    }, failed)
  }

  // 거절한 요청은 목록에서 빠지므로 다시 받는다. 실패하면 창을 그대로 두고, 404·409면 창을 닫고 다시 받는다.
  const decline = async () => {
    const id = declineSheet.args!
    try {
      await api('POST', `/chat/${id}/decline`, { query: { me_id: me.id } })
    } catch (e) {
      failed(e)
      if (gone(e)) return
      throw e
    }
    changed()
    toastDeclined(id, me.id, changed)
  }

  const cards = sorted.map((w, i) => {
    const p = personText(w.peer, { grad: true })
    const from = w.peer && 'anon' in w.peer ? <>{LOCK}익명 후배</> : p.info ? `${p.name} · ${p.info}` : p.name
    // 가장 급한 카드는 여럿일 때 맨 앞이면서 아직 시간이 남은 카드 하나다.
    const urgent = many && i === 0 && !!w.fast_until && msLeft(w.fast_until) > 0
    return (
      <div key={w.id} className={urgent ? 'sn-card sn-wait urgent' : 'sn-card sn-wait'}>
        <Link className="sn-wait-hit" to={`/chat/${w.id}`}>
          <span className="sn-tags">
            <span className="sn-tag blue">{w.program?.title ?? '기타 질문'}</span>
            {w.from_review && <span className="sn-tag">내 리뷰를 보고 질문했어요</span>}
          </span>
          {/* 숨긴 글이면 서버가 빈 값을 준다. 대화방과 같은 문구다(AI가 정함). */}
          {w.question ? <span className="sn-wait-q">{w.question}</span> : <span className="sn-wait-q sn-hidden">운영팀이 숨긴 메시지예요</span>}
          <span className="sn-wait-from">
            {from}
            {` · ${relTime(w.asked_at)}`}
          </span>
        </Link>
        {w.fast_until && <FastBox until={w.fast_until} urgent={urgent} />}
        <button type="button" className="cta sn-answer" onClick={() => answer(w)}>
          답변하기{CHEV}
        </button>
        {w.status === 'pending' && (
          <button type="button" className="sn-pass" onClick={() => declineSheet.show(w.id)}>
            이번엔 다른 선배에게 넘길게요
          </button>
        )}
      </div>
    )
  })

  return (
    <>
      <div className="sn-h-row first">
        <h2 className="sn-h first">
          답을 기다리는 후배{waiting.length > 0 && <em>{waiting.length}</em>}
        </h2>
        {many && (
          <span className="sn-pg" aria-hidden="true">
            {shown + 1}
            <small>{`/${n}`}</small>
          </span>
        )}
      </div>
      {/* 안내 창: 졸업생에게는 답하면 받는 최대 점수와 '포인트 UP'을 더한다(시안과 같다). 재학생은 응답 점수가 없어 안내만이다. */}
      {waiting.length > 0 && (
        <div className="sn-notice">
          <Siren />
          <span className="sn-notice-main">
            <b>{`후배 ${waiting.length}명이 선배님의 조언을 기다리고 있어요!`}</b>
            {me.role === 'alumni' && (
              <small>
                24시간 내 답변 시 <em>{`최대 +${ANSWER_MAX_POINTS}점 적립`}</em>
              </small>
            )}
          </span>
          {me.role === 'alumni' && <span className="sn-notice-pill">포인트 UP</span>}
        </div>
      )}
      {waiting.length === 0 && <p className="sn-none">지금 답을 기다리는 후배가 없어요</p>}
      {many ? (
        <>
          <div className="sn-carousel" ref={box} onScroll={slide}>
            {cards}
          </div>
          <div className="sn-dots">
            {sorted.map((w, i) => (
              <button
                key={w.id}
                type="button"
                aria-label={`${i + 1}번째 후배 카드`}
                aria-current={i === shown ? 'true' : undefined}
                onClick={() => box.current!.scrollTo({ left: cardLeft(box.current!, i), behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })}
              >
                <i />
              </button>
            ))}
          </div>
        </>
      ) : (
        cards
      )}
      <DeclineDialog onConfirm={decline} />
    </>
  )
}

// ② 리뷰를 기다리는 활동(3-13절, 시안 konnect_ui.html:2825-2827, 2837-2839). 맨 아래 '참여했던 활동 추가하기'는 참여한 활동 추가 창이고,
// 저장하면 리뷰를 기다리는 활동과 안내가 바뀌므로 다시 받는다. 졸업생은 한국어·문화를 고를 수 없다(programs 4-2절).
export function ShareReviewTodo({ data, me, onCountsChanged }: Parts) {
  const { todo } = data
  const refresh = useRefreshScreen()
  const openActivities = useActivitiesSheet()
  // 둘 이상이면 처음 하나만 보이고 '전체보기'로 모두 본다(시안 fbba794). 버튼 이름이 곧 상태라 aria-expanded는 두지 않는다.
  const [all, setAll] = useState(false)
  return (
    <>
      <div className="sn-h-row">
        <h2 className="sn-h">
          리뷰를 기다리는 활동{todo.length > 0 && <em>{todo.length}</em>}
        </h2>
        {todo.length > 1 && (
          <button type="button" className="sn-more" onClick={() => setAll(!all)}>
            {all ? '접기' : '전체보기'}
          </button>
        )}
      </div>
      <div className="sn-card sn-todos">
        {todo.length === 0 && (
          <p className="sn-none">
            {data.has_activities
              ? '참여한 활동의 리뷰를 모두 썼어요. 참여했던 활동이 더 있다면 추가해 주세요'
              : '참여한 활동이 아직 없어요. 아래에서 참여했던 프로그램을 골라 주세요'}
          </p>
        )}
        {(all ? todo : todo.slice(0, 1)).map((t) => (
          <div key={t.program.id} className="sn-todo">
            <div className="sn-todo-main">
              <b>{t.program.title}</b>
              <small>
                <em>{`후배 ${t.saved_count}명`}</em>
                {`이 리뷰를 기다려요 · 리뷰 ${t.review_count}개`}
              </small>
            </div>
            <Link className="sn-write" to={`/reviews/new?program=${t.program.id}`}>
              리뷰 쓰기<small>+10점</small>
            </Link>
          </div>
        ))}
        <button type="button" className="sn-add" onClick={openActivities}>
          {PLUS}참여했던 활동 추가하기
        </button>
      </div>
      <ActivitiesSheet
        intl={me.role === 'student' && me.student?.is_intl === true}
        meId={me.id}
        onSaved={() => {
          onCountsChanged()
          void refresh()
        }}
      />
    </>
  )
}

// ③ 내가 쓴 리뷰(3-13절, 시안 konnect_ui.html:2828-2831, 2840). 쓴 리뷰가 없으면 구역이 없다.
export function ShareMyReviews({ data }: Parts) {
  if (data.done.length === 0) return null
  return (
    <>
      <h2 className="sn-h">
        내가 쓴 리뷰<em>{data.done.length}</em>
      </h2>
      {data.done.map((d) => (
        <Link key={d.review_id} className="sn-card sn-done" to={`/reviews/${d.review_id}`}>
          <span className="sn-done-head">
            <b>{d.program.title}</b>
            <small className="sn-star">
              {STAR}
              <span className="sr-only">내가 준 별점 </span>
              <b>{`${d.score}.0`}</b>
            </small>
          </span>
          <span className="sn-done-body">
            <span className="sn-tiles">
              <span>
                {EYE}
                <b>{d.views}</b>
                <small>조회수</small>
              </span>
              <span className="pink">
                {HEART}
                <b>{d.helpful}</b>
                <small>도움돼요</small>
              </span>
              <span>
                {ASK}
                <b>{d.asked}</b>
                <small>받은 질문</small>
              </span>
            </span>
          </span>
        </Link>
      ))}
    </>
  )
}

// ④ 맨 아래 내 순위(3-13절, 시안 konnect_ui.html:2841-2842). 누르면 랭킹이다. 0점이면 등수 자리에 안내이고 점수가 없다.
export function ShareMyRank({ data }: Parts) {
  const mine = data.my_rank
  const goal = rankGoal(mine)
  const tier = mine.rank != null && mine.rank <= 3 ? ` tier${mine.rank}` : ''
  return (
    <Link className="sn-card sn-rank" to="/ranking">
      <span className="sn-rank-top">
        <span>내 순위</span>
        {mine.rank == null ? (
          <b className="sn-rank-none">리뷰를 쓰면 랭킹에 올라요</b>
        ) : (
          <>
            <b>{`${mine.rank}등`}</b>
            <small>{`${mine.score}점`}</small>
          </>
        )}
        {goal && <span className="rk-goal">{goal}</span>}
        {CHEV}
      </span>
      <span className={`rk-bar light${tier}`} role="progressbar" aria-label="다음 목표까지" aria-valuenow={mine.progress} aria-valuemin={0} aria-valuemax={100}>
        <i style={{ width: `${mine.progress}%` }} />
      </span>
    </Link>
  )
}
