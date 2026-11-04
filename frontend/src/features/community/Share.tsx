import { useEffect, useReducer, type ReactNode } from 'react'
import { Link } from 'react-router'
import { api } from '../../api/client.ts'
import type { Me, Share } from '../../api/types.ts'
import { CATEGORIES } from '../../lib/category.ts'
import '../../styles/share.css'
import { useRefreshScreen } from '../shell/nav.ts'
import { ActivitiesSheet, useActivitiesSheet } from './ActivitiesSheet.tsx'
import { personText } from './person.tsx'

// 경험 나누기 값을 받는다(community 6-18절).
export const loadShare = () => api<Share>('GET', '/share')

// 화면이 받는 값(community 8-2절). me는 11/6 뒤 경력 확인 창이 쓴다.
type Parts = { data: Share; me: Me; onCountsChanged: () => void }

// 그림(시안 v2 LOCK_IC, PENCIL_IC, PLUS_CIRCLE_IC)
const LOCK = (
  <svg className="lock" viewBox="0 0 24 24" aria-hidden="true">
    <rect x="5" y="10.5" width="14" height="10" rx="2" />
    <path d="M8.5 10.5V8a3.5 3.5 0 017 0v2.5" />
  </svg>
)
const PENCIL = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M4 20h4L19 9l-4-4L4 16z" />
    <path d="M13.5 6.5l4 4" />
  </svg>
)
const PLUS = (
  <svg className="plus-c" viewBox="0 0 24 24" aria-hidden="true">
    <circle cx="12" cy="12" r="9" />
    <path d="M12 8v8M8 12h8" />
  </svg>
)

// 도와주면 받는 점수(시안 v2 RANK_PTS, v2-1106.md 10-1). 응답 3점에 하루 안이면 2점, 리뷰 10점에 첫 리뷰면 5점을 더한다.
const PTS = { answers: 3, fast: 2, reviews: 10, firstReview: 5 }
const HOUR = 3_600_000
const DAY = 24 * HOUR
// 빠른 답변까지 남은 시간(fast_until이 없거나 지났으면 0). 기기 시계가 늦어도 24시간을 넘지 않는다.
const fastLeft = (until: string | null) => (until ? Math.max(0, Math.min(Date.parse(until) - Date.now(), DAY)) : 0)
const taskDur = (ms: number) => (ms >= HOUR ? `${Math.floor(ms / HOUR)}시간` : `${Math.max(1, Math.ceil(ms / 60_000))}분`)
const categoryName = (key: string | null) => CATEGORIES.find((c) => c.key === key)?.name ?? '기타'

// 한 줄 항목(시안 v2 snTasks의 항목): 왼쪽 동그라미(새 요청이면 isNew), 제목, 회색 한 줄, 오른쪽 점수, 가는 곳
type Task = { key: number; av: ReactNode; isNew?: boolean; title: ReactNode; sub: string; pts: number; note?: string; to: string }

// 오른쪽 점수: 파란 굵은 '⚡ +5점'과 그 밑 회색 작은 글씨('N시간 안'·'첫 리뷰')
const side = (pts: number, note?: string) => (
  <span className="tk-fast">
    <b>{`⚡ +${pts}점`}</b>
    {note && <small>{note}</small>}
  </span>
)

// 묶음 상자 안의 목록(시안 v2 taskListHtml). 비었으면 한 줄 안내다.
const taskList = (l: Task[]) =>
  !l.length ? (
    <p className="tk-empty">처리할 일이 없어요</p>
  ) : (
    l.map((x) => (
      <Link key={x.key} className="tk-row" to={x.to}>
        {/* 동그라미는 회색 줄의 보낸 사람과 겹쳐 읽지 않고, 새 요청(파란 점)은 줄 이름 맨 앞에서 읽는다. */}
        {x.isNew && <span className="sr-only">새 요청</span>}
        <span className={x.isNew ? 'tk-av new' : 'tk-av'} aria-hidden="true">
          {x.av}
        </span>
        <span className="tk-main">
          <b>{x.title}</b>
          <small>{x.sub}</small>
        </span>
        <span className="tk-side">{side(x.pts, x.note)}</span>
      </Link>
    ))
  )

// 받은 요청 두 묶음(시안 v2 snTasks). 질문은 빠른 답변 남은 시간이 짧은 것부터(없거나 지난 것은 받은 순서대로 뒤),
// 리뷰는 점수가 높은(첫 리뷰) 것과 기다리는 후배가 많은 것부터다.
function tasks({ waiting, todo }: Share) {
  const ans = waiting.map((w) => {
    const left = fastLeft(w.fast_until)
    const anon = !!w.peer && 'anon' in w.peer
    const name = personText(w.peer).name
    const pts = PTS.answers + (left ? PTS.fast : 0)
    return {
      task: {
        key: w.id,
        av: anon ? LOCK : name[0],
        isNew: w.status === 'pending',
        // 숨긴 글이면 서버가 빈 값을 준다. 대화방과 같은 문구다(AI가 정함).
        title: w.question || '운영팀이 숨긴 메시지예요',
        sub: `${name} · ${w.program?.title ?? '기타 질문'}`,
        pts,
        note: left ? `${taskDur(left)} 안` : undefined,
        to: `/chat/${w.id}`,
      },
      left,
    }
  })
  const rv = todo.map((t) => ({
    key: t.program.id,
    av: PENCIL,
    title: t.program.title,
    sub: `후배 ${t.saved_count}명이 기다려요 · ${categoryName(t.program.category)}`,
    pts: PTS.reviews + (t.review_count ? 0 : PTS.firstReview),
    note: t.review_count ? undefined : '첫 리뷰',
    to: `/reviews/new?program=${t.program.id}`,
    wait: t.saved_count,
  }))
  return {
    ans: ans.sort((a, b) => (a.left || Infinity) - (b.left || Infinity) || b.task.pts - a.task.pts).map((a) => a.task),
    rv: rv.sort((a, b) => b.pts - a.pts || b.wait - a.wait),
  }
}

// 경험 나누기(시안 v2 senior). 졸업생에게는 아래 메뉴의 Request 탭이고, 재학생은 내 정보에서 들어온다.
// 맨 위 큰 문장과 '참여했던 활동 추가하기' → 답변을 기다리는 질문 → 굵은 회색 띠 → 리뷰를 기다리는 활동이다.
// 묶음은 상자에 세 줄 높이로 담고 넘치면 상자 안에서 스크롤한다. 열어 둔 동안 1분마다 남은 시간을 다시 센다.
export function ShareRequest({ data, me, onCountsChanged }: Parts) {
  const refresh = useRefreshScreen()
  const openActivities = useActivitiesSheet()
  const [, tick] = useReducer((n: number) => n + 1, 0)
  useEffect(() => {
    const timer = setInterval(tick, 60_000)
    return () => clearInterval(timer)
  }, [])
  const t = tasks(data)
  const group = (id: 'ans' | 'rv', title: string, extra?: ReactNode) => (
    <section className="tk-sec">
      <div className="tk-sec-head">
        <h3>{title}</h3>
        {extra}
      </div>
      <div className={`tk-box ${id}`}>{taskList(t[id])}</div>
    </section>
  )
  return (
    <>
      <section className="tk-hero">
        {t.ans.length ? (
          <>
            <h2>{`후배 ${t.ans.length}명이 답을 기다려요`}</h2>
            <p>선배님의 답변 하나하나가 후배들에게 큰 도움이 돼요</p>
          </>
        ) : (
          <>
            <h2>지금은 기다리는 질문이 없어요</h2>
            <p>{t.rv.length ? `참여한 활동 ${t.rv.length}개에 리뷰를 남겨 보세요` : '참여했던 활동을 더하면 후배 질문을 받을 수 있어요'}</p>
          </>
        )}
        <button type="button" className="tk-add" onClick={openActivities}>
          {PLUS}참여했던 활동 추가하기
        </button>
      </section>
      {group('ans', '답변을 기다리는 질문', t.ans.length > 0 && <span className="tk-bonus">{`하루 안에 답하면 ⚡ ${PTS.fast}점 더!`}</span>)}
      <hr className="tk-gap" />
      {group('rv', '리뷰를 기다리는 활동')}
      {/* 저장하면 리뷰를 기다리는 활동과 큰 문장이 바뀌므로 다시 받는다. 졸업생은 한국어·문화를 고를 수 없다(programs 4-2절). */}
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
