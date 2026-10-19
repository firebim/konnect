import type { ReactNode } from 'react'
import { useLocation, useMatches, useNavigate, useRouteLoaderData } from 'react-router'
import type { Me } from '../../api/types.ts'
import { useGoBack, useGoRoot } from '../../lib/history.ts'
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
            {menus.map(([to, name, draw]) => (
              <button key={to} type="button" className="tab" aria-current={to === path ? 'page' : undefined} onClick={() => goRoot(to)}>
                <svg {...svg} fill={to === path ? 'currentColor' : 'none'} strokeWidth={1.8}>
                  {draw(to === path)}
                </svg>
                {name}
              </button>
            ))}
          </nav>
        </div>
      )}
    </>
  )
}
