import { useEffect, useState, type ReactNode } from 'react'
import { useLocation, useMatches, useNavigate, useRouteLoaderData } from 'react-router'
import { ApiError } from '../../api/client.ts'
import type { Me, Plans } from '../../api/types.ts'
import { useGoBack, useGoRoot } from '../../lib/history.ts'
import { loadPlans } from '../programs/Calendar.tsx'
import { calendarDot } from '../programs/calendar.ts'
import '../../styles/shell.css'
import { firstTabPath } from './entry.ts'
import icon from './konnect-app-icon.jpg'
import { appPath } from './nav.ts'
import wordmark from './konnect-wordmark.png'

// 주소 표(App.tsx)의 handle. bare면 메뉴와 위쪽 줄 없이 그린다(처음 절차, 찾을 수 없는 화면). 메뉴가 아닌 화면은
// title을 '<' 옆에 두고, '<'는 앱이 쌓은 첫 기록이면 back(없으면 첫 탭)으로 간다(shell 4-1절 '돌아갈 메뉴').
type Handle = { bare?: boolean; title?: string; back?: string }

// 메뉴 아이콘(시안 konnect_ui.html:2048-2056, base 7-9절). 지금 화면이면 안을 채운다.
const HOME = () => <path d="M3.5 10.2L12 3.2l8.5 7V20a1 1 0 01-1 1h-4.6v-5.6H9.1V21H4.5a1 1 0 01-1-1z" />
const CHAT = () => (
  <path d="M12 3.2c-5.3 0-9.5 3.4-9.5 7.7 0 2.3 1.2 4.3 3.2 5.7l-.8 3.9 4.2-2.2c.9.2 1.9.3 2.9.3 5.3 0 9.5-3.4 9.5-7.7S17.3 3.2 12 3.2z" />
)
const CALENDAR = (on: boolean) => (
  <>
    <rect x="3.2" y="5" width="17.6" height="16" rx="2.6" />
    <path d="M3.2 10h17.6" stroke={on ? 'var(--surface)' : 'currentColor'} />
    <path d="M8 3v4M16 3v4" fill="none" />
  </>
)
const RANKING = () => (
  <>
    <path d="M8.5 21V10.5h7V21z" />
    <path d="M2.8 21v-6.5h5.7V21zM15.5 21v-4.5h5.7V21z" />
    <path d="M12 3.2l1 2 2.2.3-1.6 1.5.4 2.2-2-1-2 1 .4-2.2-1.6-1.5 2.2-.3z" />
  </>
)

// 아래 메뉴(shell 3-1절 표). 졸업생의 Home은 경험 나누기이고 달력이 없다.
const MENUS: Record<Me['role'], [path: string, name: string, icon: (on: boolean) => ReactNode][]> = {
  student: [
    ['/', 'Home', HOME],
    ['/chat', 'Chat', CHAT],
    ['/calendar', 'Calendar', CALENDAR],
    ['/ranking', 'Ranking', RANKING],
  ],
  alumni: [
    ['/share', 'Home', HOME],
    ['/chat', 'Chat', CHAT],
    ['/ranking', 'Ranking', RANKING],
  ],
}

const svg = { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true } as const

// 화면 틀이 점을 묻는 동안 맡겨 두는 다시 묻기 함수
let recount: (() => void) | undefined

// 점을 바로 다시 묻는다(shell 7절). 부품의 onCountsChanged가 이것이다. 실패해도 던지지 않는다.
export const refreshDots = () => recount?.()

// 달력 메뉴 점(shell 4-6절). on인 동안 처음, 앱이 다시 보일 때, refreshDots 때 일정을 받아 programs의 calendarDot으로 센다.
// 받지 못하면 토스트 없이 가진 값을 둔다(DIFF-357). 받기 전과 on이 꺼진 뒤(처음 절차, 찾을 수 없는 화면)는 꺼진 점이다.
function useCalendarDot(on: boolean) {
  const [plans, setPlans] = useState<Plans>()
  useEffect(() => {
    if (!on) return
    let last = 0
    const load = () => {
      if (document.hidden) return
      // 늦게 끝난 앞 요청이 뒤 요청의 값을 덮지 않게 마지막에 보낸 것만 쓴다.
      const mine = ++last
      loadPlans().then(
        (p) => mine === last && setPlans(p),
        (e: unknown) => {
          if (!(e instanceof ApiError)) throw e
        },
      )
    }
    recount = load
    load()
    document.addEventListener('visibilitychange', load)
    return () => {
      last++ // 끝나지 않은 요청의 값은 버린다
      recount = undefined
      document.removeEventListener('visibilitychange', load)
      setPlans(undefined)
    }
  }, [on])
  return plans ? calendarDot(plans) : false
}

// 화면 틀(shell 3-1절): 위쪽 줄, 내용 열, 아래 메뉴. 탭 화면(메뉴 화면과 마이페이지)은 아래 메뉴와 종·사람 아이콘을,
// 그 밖의 화면은 '<'와 제목을 둔다. 메뉴와 사람 아이콘은 지나온 기록을 비우고, 종은 기록에 쌓는다(shell 4-3절).
// loading이면 화면 자리(children)가 불러오는 중이라 떠나는 화면의 위쪽 줄도 거둔다. 메뉴는 둔다(shell 4-5절).
export function Frame({ loading, children }: { loading: boolean; children: ReactNode }) {
  const me = useRouteLoaderData('root') as Me | null
  const path = appPath(useLocation())
  const handle = (useMatches().at(-1)?.handle ?? {}) as Handle
  const navigate = useNavigate()
  const goRoot = useGoRoot()
  const goBack = useGoBack()
  // 졸업생은 달력 메뉴가 없다.
  const calendarLit = useCalendarDot(me?.role === 'student' && !handle.bare)
  if (!me || handle.bare) return children
  const menus = MENUS[me.role]
  // 탭 화면의 이름. 마이페이지는 아래 메뉴에 없지만 탭 화면이다.
  const tab = path === '/me' ? 'MY PAGE' : menus.find(([to]) => to === path)?.[1]
  return (
    <>
      {loading ? null : tab ? (
        // 홈은 이름 대신 로고이고 위쪽 줄이 내용과 함께 올라간다(shell 3-1절 표).
        <header className={`col bar-top${path === '/' ? ' home' : ''}`}>
          {path === '/' ? (
            // 어두운 화면에서는 가로형 로고의 회색 글자가 묻혀 앱 아이콘과 글자로 바꾼다(base 7절).
            <h1 className="wordmark" aria-label="Konnect">
              <img className="wm-light" src={wordmark} alt="" />
              <span className="wm-dark">
                <img src={icon} alt="" />
                Konnect
              </span>
            </h1>
          ) : (
            <span />
          )}
          {path === '/' ? <span /> : <h1>{tab}</h1>}
          <div className="bar-actions">
            <button type="button" className="icon-btn bell" aria-label="알림" onClick={() => navigate('/alerts')}>
              <svg {...svg} strokeWidth={2}>
                <path d="M6 9a6 6 0 0112 0c0 5 2 6.5 2 6.5H4S6 14 6 9z" />
                <path d="M10 19a2 2 0 004 0" />
              </svg>
            </button>
            <button type="button" className="icon-btn" aria-label="마이페이지" onClick={() => goRoot('/me')}>
              <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <circle cx="12" cy="8" r="4.5" />
                <path d="M3 21c0-4.4 4-7 9-7s9 2.6 9 7z" />
              </svg>
            </button>
          </div>
        </header>
      ) : (
        <header className="col bar-top sub">
          <button type="button" className="icon-btn back" aria-label="뒤로" onClick={() => goBack(handle.back ?? firstTabPath(me.role))}>
            <svg {...svg} strokeWidth={2}>
              <path d="M15 18l-6-6 6-6" />
            </svg>
          </button>
          {handle.title && <h1>{handle.title}</h1>}
        </header>
      )}
      <div className={tab ? 'col with-tabs' : 'col'}>{children}</div>
      {tab && (
        <div className="tabwrap">
          <nav className="tabbar" aria-label="메뉴">
            {menus.map(([to, name, draw]) => {
              const lit = to === '/calendar' && calendarLit
              return (
                <button
                  key={to}
                  type="button"
                  className="tab"
                  aria-current={to === path ? 'page' : undefined}
                  // 점은 개수 없이 이름 뒤 괄호로 읽는다(shell 3-1절, DIFF-358).
                  aria-label={lit ? `${name} (오늘·내일 할 일 있음)` : undefined}
                  onClick={() => goRoot(to)}
                >
                  <span className="menu-ic">
                    <svg {...svg} fill={to === path ? 'currentColor' : 'none'} strokeWidth={1.8}>
                      {draw(to === path)}
                    </svg>
                    {lit && <i className="menu-badge" aria-hidden="true" />}
                  </span>
                  {name}
                </button>
              )
            })}
          </nav>
        </div>
      )}
    </>
  )
}
