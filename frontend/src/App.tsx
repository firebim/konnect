import { useEffect } from 'react'
import {
  Outlet,
  ScrollRestoration,
  replace,
  useLoaderData,
  useNavigate,
  useRevalidator,
  useRouteError,
  type DataRouter,
  type LoaderFunctionArgs,
  type RouteObject,
} from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { ApiError } from './api/client.ts'
import { onUnauthorized } from './api/errors.ts'
import { LoadError, Loading } from './components/Loading.tsx'
import { Toaster } from './components/Toast.tsx'
import { fetchMe, joinLoader } from './features/account/me.ts'
import { entryRedirect } from './features/shell/entry.ts'
import { appPath, guard, shouldReload } from './features/shell/nav.ts'
import { NotFound } from './features/shell/NotFound.tsx'

// 맨 위 주소(모든 주소를 감싼다)의 loader. 내 정보를 받아 shell 4-2절 표대로 지금 기록을 바꿔 쓴다.
// 앱을 열 때와 처음 절차(/login·/join)를 드나들 때 돈다(shouldReload). 받은 내 정보는 useRouteLoaderData('root')로 읽는다.
async function rootLoader({ request, url }: LoaderFunctionArgs) {
  const me = await fetchMe(request)
  const to = entryRedirect(me, appPath(url))
  if (to) throw replace(to)
  return me
}

function Root() {
  const navigate = useNavigate()
  // 화면에서 누른 일의 401(toastApiError)도 로그인으로 바꿔 쓴다(shell 4-2절). loader 안의 401은 guard가 한다.
  useEffect(() => {
    onUnauthorized(() => navigate('/login', { replace: true }))
  }, [navigate])
  return (
    <>
      <Outlet />
      <ScrollRestoration />
    </>
  )
}

// 내 정보나 처음 데이터를 받지 못하면(서버에 닿지 못함·500대) 메뉴 없이 화면 전체에 안내와 '다시 시도'를 둔다
// (shell 4-5절). 오류 내용은 보이지 않는다. '다시 시도'는 맨 위 loader부터 다시 부른다.
// 주소마다 그 자리에 두는 안내는 F7 ②가 정한다.
function RootError() {
  const { revalidate } = useRevalidator()
  const error = useRouteError()
  // 코드 실수는 화면에 보이지 않는 대신 console에 남긴다. ApiError는 422의 보낸 값이 들어 있을 수 있어 찍지 않는다.
  useEffect(() => {
    if (!(error instanceof ApiError)) console.error(error)
  }, [error])
  return (
    <main>
      <LoadError onRetry={revalidate} />
    </main>
  )
}

// 화면이 아직 없는 주소의 빈 자리. 그 화면을 만드는 작업이 바꾼다.
const blank = (name: string) => (
  <main>
    <h1>{name}</h1>
  </main>
)

function JoinBlank() {
  // 가입 중이면 GET /api/signup의 값, 온보딩이면 null(joinLoader)
  return blank(useLoaderData() ? '약관 동의' : '온보딩')
}

// 주소 표(shell 4-1절). 시험은 이 표로 createMemoryRouter를 만든다.
export const routes: RouteObject[] = [
  {
    id: 'root',
    path: '/',
    loader: rootLoader,
    shouldRevalidate: shouldReload,
    // 스플래시(F25)가 생기기 전까지 앱을 열 때 불러오는 중을 보인다.
    HydrateFallback: Loading,
    Component: Root,
    ErrorBoundary: RootError,
    children: [
      { index: true, element: blank('홈') },
      { path: 'login', element: blank('로그인') },
      { path: 'join', loader: guard(joinLoader), shouldRevalidate: shouldReload, Component: JoinBlank },
      { path: 'programs/:id', element: blank('프로그램 상세') },
      { path: 'calendar', element: blank('달력') },
      { path: 'me', element: blank('마이페이지') },
      { path: 'share', element: blank('경험 나누기') },
      { path: 'chat', element: blank('채팅') },
      { path: 'ranking', element: blank('랭킹') },
      { path: '*', Component: NotFound },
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
