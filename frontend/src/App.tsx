import { useEffect, useRef, useState } from 'react'
import {
  Outlet,
  ScrollRestoration,
  replace,
  useLoaderData,
  useLocation,
  useNavigate,
  useNavigation,
  useRouteLoaderData,
  type DataRouter,
  type LoaderFunctionArgs,
  type RouteObject,
} from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { ApiError } from './api/client.ts'
import { onUnauthorized } from './api/errors.ts'
import type { Me, Plans } from './api/types.ts'
import { Loading } from './components/Loading.tsx'
import { LOAD, pageState } from './components/Sheet.tsx'
import { Toaster } from './components/Toast.tsx'
import { Login } from './features/account/Login.tsx'
import { fetchMe, fromJoin, joinLoader, type LoginStep } from './features/account/me.ts'
import { Splash } from './features/account/Splash.tsx'
import { StudentOnboarding } from './features/account/StudentOnboarding.tsx'
import { CalendarCard, loadPlans } from './features/programs/Calendar.tsx'
import { Detail, detailLoader } from './features/programs/Detail.tsx'
import { loadGain } from './features/programs/gain.ts'
import { Home, homeLoader, LOAD_FAILED, resetHomeView } from './features/programs/Home.tsx'
import { entryRedirect } from './features/shell/entry.ts'
import { Frame } from './features/shell/Frame.tsx'
import { appPath, guard, shouldReload } from './features/shell/nav.ts'
import { NotFound } from './features/shell/NotFound.tsx'
import { ScreenError } from './features/shell/ScreenError.tsx'

// 앱을 연 뒤 1초가 지나면 풀린다. 앱을 열 때 main.tsx가 부르고, 맨 위 loader가 이것을 기다리는 동안 스플래시가
// 보인다(HydrateFallback, DIFF-221). 그 뒤에 도는 loader는 이미 풀려 기다리지 않는다(DIFF-350).
let splashHeld = Promise.resolve()
export function holdSplash() {
  splashHeld = new Promise((resolve) => setTimeout(resolve, 1000))
}

// 맨 위 주소(모든 주소를 감싼다)의 loader. 내 정보를 받아 shell 4-2절 표대로 지금 기록을 바꿔 쓴다.
// 앱을 열 때와 처음 절차(/login·/join)를 드나들 때 돈다(shouldReload). 받은 내 정보는 useRouteLoaderData('root')로 읽는다.
async function rootLoader({ request, url }: LoaderFunctionArgs) {
  // 받지 못했어도 1초를 채운 뒤 오류 화면이다(shell 4-2절).
  const me = fetchMe(request)
  await Promise.allSettled([me, splashHeld])
  const to = entryRedirect(await me, appPath(url))
  if (to) throw replace(to)
  return me
}

function Root() {
  const navigate = useNavigate()
  // 화면에서 누른 일의 401(toastApiError)도 로그인으로 바꿔 쓴다(shell 4-2절). loader 안의 401은 guard가 한다.
  useEffect(() => {
    onUnauthorized(() => navigate('/login', { replace: true }))
  }, [navigate])
  // 앱 안에서 다른 화면으로 옮길 때는 새 화면의 데이터를 받을 때까지 지금 화면을 두고, 0.3초가 넘으면 화면 자리를
  // 불러오는 중으로 바꾼다(shell 4-5절). 다시 받기(다시 시도, onReload)와 같은 화면 안의 옮기기(창, 다시 받는 중에
  // 창을 닫으면 모든 loader가 돈다)는 이미 그린 화면을 그대로 둔다(base 7-8절). 옮기기 시작한 뒤에는 loader가 바꿔 써
  // 지금 경로로 돌아오는 옮기기(약관 동의 뒤 /login → /join)까지 끝날 때 불러오는 중을 거둔다. navigation.location에는
  // 하위 경로가 붙어 있어 appPath로 견준다.
  const navigation = useNavigation()
  const location = useLocation()
  const busy = navigation.state !== 'idle'
  const moving = navigation.state === 'loading' && appPath(navigation.location) !== appPath(location)
  const [late, setLate] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => {
    if (moving && !timer.current) timer.current = setTimeout(() => setLate(true), 300)
    if (busy) return
    clearTimeout(timer.current)
    timer.current = undefined
    setLate(false)
  }, [busy, moving])
  return (
    <>
      <Frame loading={busy && late}>
        {/* 화면 자리. 메뉴와 위쪽 줄은 이 밖에 있다. 다시 시도로 받은 뒤 초점이 여기로 온다(ScreenError). */}
        <div id="screen" tabIndex={-1}>
          {busy && late ? <Loading /> : <Outlet />}
        </div>
      </Frame>
      <ScrollRestoration />
    </>
  )
}

// 화면이 아직 없는 주소의 빈 자리. 그 화면을 만드는 작업이 바꾼다.
const blank = (name: string) => (
  <main>
    <h1>{name}</h1>
  </main>
)

// /login의 두 단계(account 3-1절·3-2절). 스플래시의 시작 버튼을 누르면 주소를 바꾸지 않고 로그인 단계이고,
// 로그인의 뒤로는 시작 버튼이 보이는 스플래시다. 단계는 그 /login 기록의 상태에 적어 약관 동의에서 휴대폰 뒤로·앞으로
// 와도 그 단계다(front.md F25 리뷰). 새로고침 전에 적은 단계는 버리고 시작 버튼이다(DIFF-223).
function LoginSteps() {
  const location = useLocation()
  const navigate = useNavigate()
  const saved = pageState(location.state).step as LoginStep | undefined
  // joinLoader가 보낸 단계는 이 기록에 적힐 때까지 fromJoin에서 읽는다.
  const step = fromJoin.step ?? saved ?? 'splash'
  // 로그인 단계에 있다가 joinLoader가 보내 왔으면(가입 중 상태가 지남) 로그인을 처음 상태로 다시 그린다.
  const firstKey = useRef(location.key)
  const [fresh, setFresh] = useState(0)
  useEffect(() => {
    if (!fromJoin.step) return
    if (saved === fromJoin.step) {
      fromJoin.step = null
      return
    }
    if (location.key !== firstKey.current) setFresh((n) => n + 1)
    navigate(location, { replace: true, state: { step: fromJoin.step, load: LOAD } })
  }, [location, saved, navigate])
  // 적히기 전에 이 화면이 사라졌으면 다음 /login에 남지 않게 지운다.
  useEffect(
    () => () => {
      fromJoin.step = null
    },
    [],
  )
  // 로그인으로 오면(401, 로그아웃·탈퇴) 앞 사람의 홈 걸러 보기를 비운다(front.md F12 남은 것). 홈이 떠난 뒤라
  // 바뀌는 것이 보이지 않고, 로그인돼 있어 첫 탭으로 보내질 때는 이 화면을 그리지 않아 걸러 보기가 남는다.
  useEffect(() => {
    resetHomeView()
  }, [])
  // 누른 버튼이 사라지므로 초점을 화면 자리로 옮긴다. 다음 Tab이 새 단계의 첫 버튼이다.
  const go = (next: LoginStep) => {
    void navigate(location, { replace: true, state: { step: next, load: LOAD } })
    document.getElementById('screen')?.focus()
  }
  // 이미 가입한 사람은 /로 바꿔 쓰고 맨 위 loader가 첫 탭이나 온보딩으로 보낸다(shell 3-2절).
  // '다음'은 약관 동의에서 뒤로 오면 되살리라고 이 기록에 적은 뒤 /join을 새 기록으로 쌓는다(shell 4-3절, DIFF-216).
  return step === 'splash' ? (
    <Splash onStart={() => go('login')} />
  ) : (
    <Login
      key={fresh}
      restore={step === 'restore'}
      onBack={() => go('splash')}
      onLoggedIn={() => navigate('/', { replace: true })}
      onNext={async () => {
        await navigate(location, { replace: true, state: { step: 'restore', load: LOAD } })
        await navigate('/join')
      }}
    />
  )
}

// /join의 처음 데이터(shell 4-1절). 가입 중이면 account의 약관 동의 값이다. 온보딩이면 programs의 '지금 모르는 프로그램
// N개'(account 3-5절)를 더한다. opt_info에 동의한 재학생만 보이므로 그때만 받고, 서버 오류로 받지 못하면 그 부분만 빼고
// 온보딩을 연다(시안과-다른-것 44번). 온보딩을 마쳤으면 맨 위 주소가 첫 탭으로 보내므로 받지 않는다.
async function joinData(args: LoaderFunctionArgs) {
  const signup = await joinLoader(args)
  if (signup) return { signup }
  const me = await fetchMe(args.request)
  const gain =
    me?.role === 'student' && !me.onboarded && me.consents.opt_info
      ? await loadGain().catch((e: unknown) => {
          if (e instanceof ApiError) return null
          throw e
        })
      : null
  return { unknown: gain?.unknown_total ?? 0 }
}

function Join() {
  // 온보딩이면 맨 위 주소가 받은 내 정보가 있다.
  const data = useLoaderData<typeof joinData>()
  const me = useRouteLoaderData('root') as Me | null
  const navigate = useNavigate()
  if ('signup' in data) return blank('약관 동의')
  // 온보딩을 마치면 첫 탭이다. 처음 절차로 돌아오지 않게 기록을 바꿔 쓴다(shell 3-2절). 환영 인사 창은 F33 ②에서 띄운다.
  const onOnboarded = () => navigate('/', { replace: true })
  return me?.role === 'student' ? (
    <StudentOnboarding me={me} unknown={data.unknown} onOnboarded={onOnboarded} />
  ) : (
    blank('온보딩')
  )
}

// 달력 주소가 받은 일정(GET /api/me/plans)을 카드에 넘긴다(programs 8절).
function CalendarScreen() {
  return (
    <main>
      <CalendarCard data={useLoaderData<Plans>()} />
    </main>
  )
}

const ProgramsError = () => <ScreenError text={LOAD_FAILED} />

// 주소 표(shell 4-1절). 시험은 이 표로 createMemoryRouter를 만든다.
// 처음 데이터를 받는 주소는 loader: guard(그 모듈의 loader), shouldRevalidate: shouldReload,
// ErrorBoundary: 그 모듈의 안내를 넘긴 ScreenError(예: <ScreenError text="프로그램을 불러오지 못했어요" />)를 단다.
// handle은 화면 틀(Frame)이 읽는다: bare(메뉴·위쪽 줄 없음), 메뉴가 아닌 화면의 title과 back(돌아갈 메뉴, 없으면 첫 탭).
export const routes: RouteObject[] = [
  {
    id: 'root',
    path: '/',
    loader: rootLoader,
    shouldRevalidate: shouldReload,
    // 앱을 열 때는 맨 위와 연 주소의 loader가 끝날 때까지 스플래시의 불러오는 중이다(shell 4-2절).
    HydrateFallback: Splash,
    Component: Root,
    ErrorBoundary: ScreenError,
    children: [
      {
        index: true,
        loader: guard(homeLoader),
        shouldRevalidate: shouldReload,
        Component: Home,
        ErrorBoundary: ProgramsError,
      },
      { path: 'login', handle: { bare: true }, Component: LoginSteps },
      { path: 'join', handle: { bare: true }, loader: guard(joinData), shouldRevalidate: shouldReload, Component: Join },
      {
        path: 'programs/:id',
        loader: guard(detailLoader),
        shouldRevalidate: shouldReload,
        Component: Detail,
        ErrorBoundary: ProgramsError,
      },
      {
        path: 'calendar',
        loader: guard(loadPlans),
        shouldRevalidate: shouldReload,
        Component: CalendarScreen,
        ErrorBoundary: ProgramsError,
      },
      { path: 'me', element: blank('마이페이지') },
      // 재학생에게는 마이페이지 입구로 들어가는 메뉴가 아닌 화면이다(shell 3-10절).
      { path: 'share', handle: { title: '경험 나누기', back: '/me' }, element: blank('경험 나누기') },
      { path: 'chat', element: blank('채팅') },
      { path: 'ranking', element: blank('랭킹') },
      { path: 'alerts', handle: { title: '알림' }, element: blank('알림함') },
      { path: '*', handle: { bare: true }, Component: NotFound },
    ],
  },
]

// main.tsx가 브라우저 라우터를, 시험이 createMemoryRouter(routes)를 넘긴다.
export default function App({ router }: { router: DataRouter }) {
  return (
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>
  )
}
