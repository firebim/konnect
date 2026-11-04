import { createContext, Fragment, useContext, useEffect, useMemo, useReducer, useState, useSyncExternalStore, type ReactNode } from 'react'
import { useLocation, useMatches, useNavigate, useRouteLoaderData } from 'react-router'
import { ApiError } from '../../api/client.ts'
import type { CommunitySummary, Me, Plans } from '../../api/types.ts'
import { useGoBack, useGoRoot } from '../../lib/history.ts'
import { loadCommunitySummary } from '../community/summary.ts'
import { loadAlertDot } from '../notify/alerts.ts'
import { loadPlans } from '../programs/Calendar.tsx'
import { calendarDot } from '../programs/calendar.ts'
import '../../styles/shell.css'
import { firstTabPath } from './entry.ts'
import { Feedback } from './Feedback.tsx'
import icon from './konnect-app-icon.jpg'
import { appPath } from './nav.ts'
import wordmark from './konnect-wordmark.png'

// 주소 표(App.tsx)의 handle. bare면 메뉴와 위쪽 줄 없이 그린다(처음 절차, 찾을 수 없는 화면). 메뉴가 아닌 화면은
// title을 '<' 옆에 두고(신분마다 다르면 신분별 표), '<'는 앱이 쌓은 첫 기록이면 back(없으면 첫 탭)으로 간다(shell 4-1절 '돌아갈 메뉴').
// title이 함수면 그 주소가 받은 데이터로 정한다(받지 못했으면 빈 값을 넘긴다).
// ownBar면 위쪽 줄을 그 화면이 그린다(대화방, shell 3-6절). 처음 데이터를 받지 못해 실패 안내일 때는 '<'를 둔다.
// split이면 폭 1024px 이상에서 그 화면이 목록 위의 탭 줄과 나란히 놓기를 그린다(채팅, shell 3-6절). 실패 안내일 때는 다른 화면과 같다.
type Title = string | Record<Me['role'], string> | ((data: never) => string | undefined)
type Handle = { bare?: boolean; title?: Title; back?: string; ownBar?: boolean; split?: boolean }

// 메뉴 아이콘(시안 v2 MENU_IC, base 7-9절). 지금 화면이면 안을 채운다.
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
// 채운 아이콘 안의 선은 바탕색으로 그린다.
const inner = (on: boolean) => (on ? 'var(--surface)' : 'currentColor')
// Contact: 왼쪽에 색인 탭이 달린 연락처 수첩과 그 안의 사람
const CONTACT = (on: boolean) => (
  <>
    <rect x="5" y="3" width="15" height="18" rx="2.6" />
    <path d="M3 8h3.5M3 12h3.5M3 16h3.5" fill="none" />
    <circle cx="12.5" cy="10" r="2.6" fill="none" stroke={inner(on)} />
    <path d="M8.6 17c.6-2.1 2.1-3.3 3.9-3.3s3.3 1.2 3.9 3.3" fill="none" stroke={inner(on)} />
  </>
)
// Board: 위에 집게가 달린 게시판과 글줄 셋
const BOARD = (on: boolean) => (
  <>
    <rect x="4" y="4.5" width="16" height="16.5" rx="2.6" />
    <path d="M9 3h6v3.2H9z" fill={on ? 'var(--surface)' : 'none'} />
    <path d="M8 11h8M8 14.5h8M8 18h5" fill="none" stroke={inner(on)} />
  </>
)
// Request(경험 나누기): 받은 요청이 들어오는 요청함. 윗면 가운데가 파인 함에 편지 한 장이 꽂혀 있다(편지 아래쪽은 함에 가린다).
// 편지는 늘 선으로, 함은 지금 화면일 때 채운다.
const REQUEST = (on: boolean) => (
  <>
    <rect x="6.5" y="3" width="11" height="10.5" rx="1.6" fill="var(--surface)" />
    <path d="M6.8 4.6L12 8.3l5.2-3.7" fill="none" />
    <path d="M2.8 12.5h4.6l1.6 2.6h6l1.6-2.6h4.6V19a2 2 0 01-2 2H4.8a2 2 0 01-2-2z" fill={on ? 'currentColor' : 'var(--surface)'} />
  </>
)

// 아래 메뉴(시안 v2 menu). 졸업생은 Board가 첫 탭이고 경험 나누기가 Request이며 달력이 없다. Contact는 지금 랭킹 화면이다.
const MENUS: Record<Me['role'], [path: string, name: string, icon: (on: boolean) => ReactNode][]> = {
  student: [
    ['/', 'Home', HOME],
    ['/chat', 'Chat', CHAT],
    ['/calendar', 'Calendar', CALENDAR],
    ['/ranking', 'Contact', CONTACT],
  ],
  alumni: [
    ['/board', 'Board', BOARD],
    ['/share', 'Request', REQUEST],
    ['/chat', 'Chat', CHAT],
    ['/ranking', 'Contact', CONTACT],
  ],
}

// 탭 화면(메뉴 화면과 마이페이지)인지. 동문 정보 다시 묻기 창은 탭 화면에서 띄운다(account 8절).
export const isTabScreen = (role: Me['role'], path: string) => path === '/me' || MENUS[role].some(([to]) => to === path)

const svg = { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true } as const

// 화면 틀이 점을 묻는 동안 맡겨 두는 다시 묻기 함수
let recount: (() => void) | undefined

// 점을 바로 다시 묻는다(shell 7절). 부품의 onCountsChanged가 이것이다. 부른 쪽에 오류를 던지지 않는다.
export const refreshDots = () => recount?.()

// 화면 틀이 받은 점·칸 수(shell 4-6절). 받기 전과 받지 못했으면 비어 있다. 마이페이지 칸과 경험 나누기 입구가 읽는다.
// bell은 종 점(notify 3-4절)이다.
export type Counts = { summary?: CommunitySummary; plans?: Plans; bell?: boolean }
export const CountsContext = createContext<Counts>({})

// 화면 자리가 실패 안내(ScreenError)인 동안 ScreenError가 참으로 알린다. 대화방끼리처럼 같은 주소 틀로 옮기다 받지 못하면
// React Router가 앞 화면의 loaderData를 남겨(front.md F55 남은 것) 그것으로는 실패를 알 수 없다.
export const FailedContext = createContext<(failed: boolean) => void>(() => {})

// 받기 실패(ApiError)는 삼키고, 코드 실수는 감추지 않고 처리되지 않은 오류로 남긴다(api/errors.ts와 같다).
const keep = (e: unknown) => {
  if (!(e instanceof ApiError)) throw e
}

// 점·칸 수를 묻는다(shell 4-6절). on인 동안 community 값과 종 점은 처음, 30초마다, 앱이 다시 보일 때, 주소가 바뀔 때, refreshDots 때
// 받는다. 재학생의 일정은 처음, 앱이 다시 보일 때, refreshDots 때만 받고, 30초마다는 가진 일정으로 달력 점을 다시 센다
// (자정이 지나면 오늘·내일이 바뀐다). 앱이 보이지 않으면 묻지 않는다. 받지 못하면 토스트 없이 가진 값을 둔다(DIFF-357).
// 받기 전과 on이 꺼진 뒤(처음 절차, 찾을 수 없는 화면)는 비어 있다. 알림함을 받아 그렸으면(opened) 종 점을 바로 끈다.
function useCounts(on: boolean, student: boolean, where: string, opened: boolean): Counts {
  const [summary, setSummary] = useState<CommunitySummary>()
  const [plans, setPlans] = useState<Plans>()
  const [bell, setBell] = useState<boolean>()
  // 알림함에 들어가면 사라진다(notify 3-4절). 다시 묻기가 실패하거나 늦어도 돌아온 화면에 옛 점이 남지 않는다.
  if (opened && bell) setBell(false)
  // 늘면 다시 그려 달력 점을 다시 세고 community 값과 종 점을 다시 묻는다.
  const [tick, again] = useReducer((n: number) => n + 1, 0)
  useEffect(() => {
    if (!on) return
    let last = 0
    const getPlans = () => {
      if (!student || document.hidden) return
      // 늦게 끝난 앞 요청이 뒤 요청의 값을 덮지 않게 마지막에 보낸 것만 쓴다.
      const mine = ++last
      loadPlans().then((p) => mine === last && setPlans(p), keep)
    }
    const load = () => {
      if (document.hidden) return
      again()
      getPlans()
    }
    recount = load
    getPlans()
    document.addEventListener('visibilitychange', load)
    const timer = setInterval(again, 30_000)
    return () => {
      last++ // 끝나지 않은 요청의 값은 버린다
      recount = undefined
      document.removeEventListener('visibilitychange', load)
      clearInterval(timer)
      setPlans(undefined)
      setSummary(undefined)
      setBell(undefined)
    }
  }, [on, student])
  // community 값과 종 점. 위 effect가 다시 돌며 지운 값도 다시 받는다(신분만 바뀔 때). 다시 물으면 앞 요청의 값은 버린다.
  useEffect(() => {
    if (!on || document.hidden) return
    let alive = true
    loadCommunitySummary().then((s) => alive && setSummary(s), keep)
    loadAlertDot().then((b) => alive && setBell(b), keep)
    return () => {
      alive = false
    }
  }, [on, student, where, tick])
  // 값이 그대로면 Context를 읽는 화면을 다시 그리지 않는다.
  return useMemo(() => ({ summary, plans, bell }), [summary, plans, bell])
}

// 로고(홈 위쪽 줄과 사이드 메뉴 맨 위). 어두운 화면에서는 가로형 로고의 회색 글자가 묻혀 앱 아이콘과 글자로 바꾼다(base 7절).
const logo = (
  <>
    <img className="wm-light" src={wordmark} alt="" />
    <span className="wm-dark">
      <img src={icon} alt="" />
      Konnect
    </span>
  </>
)

// 폭 1024px 이상이면 아래 메뉴 대신 왼쪽 사이드 메뉴다(shell 3-1절). 창 폭이 바뀌면 다시 그린다.
const WIDE = '(min-width: 1024px)'
const watchWide = (onChange: () => void) => {
  const media = window.matchMedia?.(WIDE)
  media?.addEventListener('change', onChange)
  return () => media?.removeEventListener('change', onChange)
}
const isWide = () => !!window.matchMedia?.(WIDE).matches
export const useWide = () => useSyncExternalStore(watchWide, isWide)

// 탭 화면의 위쪽 줄(shell 3-1절 표): 가운데 이름과 오른쪽 종·사람. 이름이 없으면 홈이라 이름 대신 로고이고 내용과 함께
// 올라간다. 종은 기록에 쌓고 사람은 지나온 기록을 비운다(shell 4-3절). 폭 1024px 이상의 채팅은 목록 위에 둔다(3-6절).
export function TabBar({ name, withLogo, left }: { name?: string; withLogo?: boolean; left?: boolean }) {
  const { bell } = useContext(CountsContext)
  const navigate = useNavigate()
  const goRoot = useGoRoot()
  // withLogo(졸업생 Board): 이름 대신 왼쪽에 로고를 두고 이름은 화면 읽기 프로그램만 읽게 하며, 홈과 달리 위에 붙어 있다.
  // left(마이페이지): 이름을 가운데가 아니라 왼쪽에 크게 둔다.
  return (
    <header className={`col bar-top enter${withLogo ? ' logo-bar' : left ? ' left-title' : name ? '' : ' home'}`}>
      {withLogo ? (
        <span className="wordmark" aria-hidden="true">
          {logo}
        </span>
      ) : name ? (
        <span />
      ) : (
        <h1 className="wordmark" aria-label="Konnect">
          {logo}
        </h1>
      )}
      {name ? <h1 className={withLogo ? 'sr-only' : undefined}>{name}</h1> : <span />}
      <div className="bar-actions">
        <button type="button" className="icon-btn bell" aria-label={bell ? '알림 (새 알림 있음)' : '알림'} onClick={() => navigate('/alerts')}>
          <svg {...svg} strokeWidth={2}>
            <path d="M6 9a6 6 0 0112 0c0 5 2 6.5 2 6.5H4S6 14 6 9z" />
            <path d="M10 19a2 2 0 004 0" />
          </svg>
          {bell && <i className="bell-dot" aria-hidden="true" />}
        </button>
        <button type="button" className="icon-btn" aria-label="마이페이지" onClick={() => goRoot('/me')}>
          <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <circle cx="12" cy="8" r="4.5" />
            <path d="M3 21c0-4.4 4-7 9-7s9 2.6 9 7z" />
          </svg>
        </button>
      </div>
    </header>
  )
}

// 화면 틀(shell 3-1절): 위쪽 줄, 내용 열, 아래 메뉴(폭 1024px 이상은 사이드 메뉴). 탭 화면(메뉴 화면과 마이페이지)은
// 아래 메뉴와 종·사람 아이콘을, 그 밖의 화면은 '<'와 제목을 둔다. 메뉴와 사람 아이콘은 지나온 기록을 비우고, 종은 기록에 쌓는다(shell 4-3절).
// loading이면 화면 자리(children)가 불러오는 중이라 떠나는 화면의 위쪽 줄도 거둔다. 메뉴는 둔다(shell 4-5절).
export function Frame({ loading, children }: { loading: boolean; children: ReactNode }) {
  const me = useRouteLoaderData('root') as Me | null
  const location = useLocation()
  const path = appPath(location)
  const match = useMatches().at(-1)
  const handle = (match?.handle ?? {}) as Handle
  const goRoot = useGoRoot()
  const goBack = useGoBack()
  // 졸업생은 달력 메뉴가 없어 일정을 받지 않는다. 물음 칸만 바뀌어도(채팅 탭) 주소가 바뀐 것이다.
  const counts = useCounts(!!me && !handle.bare, me?.role === 'student', path + location.search, path === '/alerts' && !!match?.loaderData)
  const wide = useWide()
  const [failed, setFailed] = useState(false)
  // 마지막으로 연 상위 화면. 메뉴가 아닌 화면에서 사이드 메뉴의 지금 위치다. 로그아웃해도 남지만, 로그인하면 늘 첫 탭을
  // 먼저 열어(entryRedirect 갈래 4) 다른 사람의 값이 남지 않는다.
  const [lastRoot, setLastRoot] = useState<string>()
  if (!me || handle.bare) return children
  const menus = MENUS[me.role]
  // 탭 화면의 이름. 마이페이지는 아래 메뉴에 없지만 탭 화면이다.
  const tab = path === '/me' ? 'MY PAGE' : menus.find(([to]) => to === path)?.[1]
  if (tab && path !== lastRoot) setLastRoot(path)
  // 켜진 메뉴. 메뉴가 아닌 화면은 마지막으로 연 상위 화면이고, 연 적이 없으면 돌아갈 메뉴다. 마이페이지면 켜진 줄이 없다(shell 3-1절).
  const at = tab ? path : (lastRoot ?? handle.back ?? firstTabPath(me.role))
  const t = handle.title
  const title = typeof t === 'function' ? (t as (data: unknown) => string | undefined)(match?.loaderData) : typeof t === 'string' ? t : t?.[me.role]
  // 메뉴 점(shell 3-1절 '점'). 켜졌으면 화면 읽기 이름 뒤 괄호에 붙일 말이다. 개수는 읽지 않는다(DIFF-358).
  const dots: Record<string, string | false> = {
    '/chat': !!counts.summary?.chat_dot && '새 글·요청 있음',
    '/calendar': !!counts.plans && calendarDot(counts.plans) && '오늘·내일 할 일 있음',
  }
  // 졸업생 Request 메뉴의 빨간 숫자(시안 v2 menuCount): 답을 기다리는 후배 수. 0이면 없고 수를 이름으로 읽는다.
  const waiting = (me.role === 'alumni' && counts.summary?.waiting) || 0
  const items = (className: string) =>
    menus.map(([to, name, draw]) => {
      const n = to === '/share' ? waiting : 0
      const dot = n ? `답을 기다리는 후배 ${n}명` : dots[to]
      return (
        <button
          key={to}
          type="button"
          className={className}
          aria-current={to !== at ? undefined : tab ? 'page' : 'true'}
          aria-label={dot ? `${name} (${dot})` : undefined}
          onClick={() => goRoot(to)}
        >
          <span className="menu-ic">
            <svg {...svg} fill={to === at ? 'currentColor' : 'none'} strokeWidth={1.8}>
              {draw(to === at)}
            </svg>
            {n ? (
              <i className="menu-count" aria-hidden="true">
                {n > 9 ? '9+' : n}
              </i>
            ) : (
              dot && <i className="menu-badge" aria-hidden="true" />
            )}
          </span>
          {name}
        </button>
      )
    })
  // 폭 1024px 이상의 채팅은 두 주소(목록, 대화방)를 같은 key로 두어, 대화방을 열거나 바꿔도 왼쪽 목록을 새로 그리지 않는다(3-6절).
  const chatWide = wide && handle.split
  const split = chatWide && !failed
  return (
    <CountsContext value={counts}>
      {wide && (
        <aside className="side">
          <div className="wordmark" aria-hidden="true">
            {logo}
          </div>
          <nav aria-label="메뉴">{items('nav-item')}</nav>
        </aside>
      )}
      {/* 위쪽 줄과 내용 열은 주소가 바뀌면 새로 그려 들어오는 움직임(.enter)을 다시 건다. 같은 주소에서 창을 열고 닫을 때는 그대로다(shell 4-3절 끝) */}
      <Fragment key={chatWide ? '/chat' : path}>
        {loading || split ? null : tab ? (
          <TabBar name={path === '/' ? undefined : tab} withLogo={path === '/board'} left={path === '/me'} />
        ) : handle.ownBar && !failed ? null : (
          <header className="col bar-top sub enter">
            <button type="button" className="icon-btn back" aria-label="뒤로" onClick={() => goBack(handle.back ?? firstTabPath(me.role))}>
              <svg {...svg} strokeWidth={2}>
                <path d="M15 18l-6-6 6-6" />
              </svg>
            </button>
            {title && <h1>{title}</h1>}
          </header>
        )}
        <div className={split ? 'enter' : tab && !wide ? 'col enter with-tabs' : 'col enter'}>
          <FailedContext value={setFailed}>{children}</FailedContext>
        </div>
      </Fragment>
      {tab && !wide && (
        <div className="tabwrap">
          <nav className="tabbar" aria-label="메뉴">
            {items('tab')}
          </nav>
        </div>
      )}
      {/* 피드백·문의 버튼은 재학생 Home과 졸업생 Board 탭에만 띄운다(시안 v2 frameHtml) */}
      {tab && (path === '/' || path === '/board') && <Feedback />}
    </CountsContext>
  )
}
