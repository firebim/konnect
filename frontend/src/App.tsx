import { useContext, useEffect, useRef, useState } from 'react'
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
import type { BoardList, BoardPost, Me, Plans, Rank, ReviewDetail, Share } from './api/types.ts'
import { Loading } from './components/Loading.tsx'
import { LOAD, pageState, useSheet } from './components/Sheet.tsx'
import { Toaster, toast } from './components/Toast.tsx'
import { AlumniOnboarding } from './features/account/AlumniOnboarding.tsx'
import { AlumniShareReaskDialog } from './features/account/AlumniShareReask.tsx'
import { Login, googleMessage, type GoogleError } from './features/account/Login.tsx'
import { fetchMe, fromJoin, fromLogin, joinLoader, type LoginStep } from './features/account/me.ts'
import {
  AlumniAcademicGroup,
  AlumniCareerGroup,
  DeadlineAlertGroup,
  InfoGroups,
  MyProfileCard,
  PolicyRows,
  ProfileGroup,
  ProfileHead,
} from './features/account/MyPage.tsx'
import { ProfileSheet } from './features/account/ProfileSheet.tsx'
import { SocietyAskDialog } from './features/account/SocietyAsk.tsx'
import { Splash } from './features/account/Splash.tsx'
import { StudentOnboarding } from './features/account/StudentOnboarding.tsx'
import { Terms } from './features/account/Terms.tsx'
import { WelcomeDialog } from './features/account/WelcomeDialog.tsx'
import { BoardPage, loadBoard } from './features/community/Board.tsx'
import { boardTitle, BoardPostPage, loadBoardPost } from './features/community/BoardPost.tsx'
import { ChatList, loadChat } from './features/community/ChatList.tsx'
import { ChatRoom, loadChatRoom } from './features/community/ChatRoom.tsx'
import { ExperienceSection, loadExperience, ReviewLine } from './features/community/Experience.tsx'
import { loadMyActivity, loadRankHistory, MyActivity, RankHistory, SeniorEntry } from './features/community/MyPageParts.tsx'
import { loadRanking, RankingBoard } from './features/community/Ranking.tsx'
import { reviewLoader, ReviewScreen } from './features/community/Review.tsx'
import { reviewEditLoader, ReviewEditScreen, type ReviewEditData } from './features/community/ReviewEdit.tsx'
import { MyReviewsScreen, myReviewsLoader, ReviewsScreen, reviewsLoader } from './features/community/Reviews.tsx'
import { SeniorsScreen, seniorsLoader } from './features/community/Seniors.tsx'
import { loadShare, ShareRequest } from './features/community/Share.tsx'
import { clearAlertSeen, loadAlerts } from './features/notify/alerts.ts'
import { AlertsPage } from './features/notify/Alerts.tsx'
import { syncPush } from './features/notify/push.ts'
import { CalendarCard, loadPlans } from './features/programs/Calendar.tsx'
import { Detail, loadProgram } from './features/programs/Detail.tsx'
import { loadGain } from './features/programs/gain.ts'
import { clearHomeCats, Home, homeLoader, LOAD_FAILED, resetHomeView } from './features/programs/Home.tsx'
import { clearRecentSearches } from './features/programs/recent.ts'
import { useGoBack } from './lib/history.ts'
import { entryRedirect, firstTabPath } from './features/shell/entry.ts'
import { CountsContext, Frame, isTabScreen, refreshDots, TabBar, useWide } from './features/shell/Frame.tsx'
import { appPath, guard, refreshWith, shouldReload, useRefreshScreen } from './features/shell/nav.ts'
import { NotFound } from './features/shell/NotFound.tsx'
import { ScreenError } from './features/shell/ScreenError.tsx'
import { Shortcuts } from './features/shell/Shortcuts.tsx'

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
  // 졸업생으로 앱을 열면 그 기기의 최근 검색어를 지운다(programs 3-2절, DIFF-268).
  if ((await me)?.role === 'alumni') clearRecentSearches()
  // 로그인이 풀려 있으면 이 기기의 '마지막으로 연 알림함' 값을 지워 다음 사람이 종 점을 처음부터 센다(notify 3-4절).
  // 로그아웃·탈퇴·401로 /login에 가면 이 loader가 다시 돌아(shouldReload 규칙 2) 모두 여기서 지운다(front.md F63 ②).
  if (!(await me)) clearAlertSeen()
  const to = entryRedirect(await me, appPath(url))
  if (to) throw replace(to)
  return me
}

// 온보딩을 마치면 참이다. 첫 탭으로 옮기기가 끝나면 Root가 그 위에 환영 인사 창을 열고 지운다(shell 3-2절).
// 옮기는 중에 열면 창의 기록이 온보딩(/join) 위에 쌓인다.
let welcomeNext = false

function Root() {
  const me = useLoaderData<typeof rootLoader>()
  const navigate = useNavigate()
  // 화면에서 누른 일의 401(toastApiError)도 로그인으로 바꿔 쓴다(shell 4-2절). loader 안의 401은 guard가 한다.
  useEffect(() => {
    onUnauthorized(() => navigate('/login', { replace: true }))
  }, [navigate])
  // 휴대폰 알림(notify 3-9절, shell 4-2절): 앱을 열 때 로그인돼 있으면 다시 구독하고 풀려 있으면 구독을 끊는다. 앱을 연 채
  // 로그인(가입)하거나 온보딩을 마치면 다시 구독한다. 계정이 바뀌거나 온보딩을 마칠 때만 불러, 다시 받을 때마다 저장하지 않는다.
  // 로그아웃은 확인 창이 구독 주소를 담아 보내므로 그 뒤 로그인 화면에서는 부르지 않는다.
  const opened = useRef(false)
  const meId = me?.id
  const onboarded = me?.onboarded
  useEffect(() => {
    if (meId !== undefined) syncPush(meId)
    else if (!opened.current) syncPush(null)
    opened.current = true
  }, [meId, onboarded])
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
  const welcome = useSheet('welcome')
  useEffect(() => {
    if (!welcomeNext || busy) return
    welcomeNext = false
    // 옮기는 사이 로그인이 풀렸으면(401 뒤 /login) 열지 않는다.
    if (me?.onboarded) welcome.show()
  })
  // 동문 정보 다시 묻기가 켜져 있으면 탭 화면이 처음 보일 때 창을 띄운다(account 8절). 앱을 연 동안 계정마다 한 번만
  // 띄우고(shell 4-2절), 닫은 뒤 다시 묻지 않는 것은 서버 값이 한다. 답을 저장하면 내 정보를 다시 받는다.
  const reask = useSheet('reask')
  const reasked = useRef(new Set<number>())
  const refresh = useRefreshScreen()
  useEffect(() => {
    if (busy || !me?.alumni_share_reask || reasked.current.has(me.id) || !isTabScreen(me.role, appPath(location))) return
    reasked.current.add(me.id)
    reask.show()
  })
  return (
    <>
      <Frame loading={busy && late}>
        {/* 화면 자리. 메뉴와 위쪽 줄은 이 밖에 있다. 다시 시도로 받은 뒤 초점이 여기로 온다(ScreenError). */}
        <div id="screen" tabIndex={-1}>
          {busy && late ? <Loading /> : <Outlet />}
        </div>
      </Frame>
      {me && <WelcomeDialog role={me.role} />}
      {me && <AlumniShareReaskDialog key={me.id} me={me} onClose={refresh} />}
      {me && <SocietyAskDialog key={me.id} me={me} onSaved={refresh} />}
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
// 와도 그 단계다(front.md F25 리뷰). 새로고침 전에 적은 단계는 버리고 시작 버튼이다(DIFF-223). 다만 되살리기는 남겨
// 약관 동의에서 새로고침한 뒤 뒤로 와도 인증된 상태다(시안과-다른-것 27번). Login이 GET /api/signup으로 다시 확인한다.
function LoginSteps() {
  const location = useLocation()
  const navigate = useNavigate()
  const saved =
    (location.state as { step?: unknown } | null)?.step === 'restore' ? 'restore' : (pageState(location.state).step as LoginStep | undefined)
  // 새로고침 전에 적은 되살리기는 이 앱에서 다시 적어 둔다. 창은 새로고침 전의 기록 상태를 버리고 쓰기 때문이다(pageState).
  useEffect(() => {
    if (saved === 'restore' && pageState(location.state).step !== 'restore')
      void navigate(location, { replace: true, state: { step: 'restore', load: LOAD }, preventScrollReset: true })
  }, [location, saved, navigate])
  // 구글 계정 로그인이 돌려보낸 주소(결정 2026-10-25-google-oauth-login). /login?signup=1은 처음 가입이라 시작 버튼 없이
  // 가입 중 상태를 되살린 로그인 단계다. /login?error=<코드>는 스플래시 그대로이고 못 이은 이유를 4초 토스트로 한 번 알린다
  // (결정 2026-10-25-google-error-on-splash).
  const query = new URLSearchParams(location.search)
  const code = query.get('error')
  const fromGoogle: LoginStep | undefined = query.get('signup') === '1' ? 'restore' : undefined
  // joinLoader가 보낸 단계는 이 기록에 적힐 때까지 fromJoin에서 읽는다.
  const step = fromJoin.step ?? saved ?? fromGoogle ?? 'splash'
  // 오류는 처음 읽을 때 한 번만 쥐고 주소에서는 지운다. 남겨 두면 새로고침(기록 상태는 버려져 saved가 비는 경우)이나 이전으로 간 스플래시를 새로고침할 때
  // 같은 오류를 또 알린다. 이전·시작으로 다시 들어온 단계(saved가 있음)에서도 알리지 않는다.
  const [googleError] = useState<GoogleError | undefined>(() =>
    code && !saved ? { code, until: query.get('until') ?? undefined, open_at: query.get('open_at') ?? undefined } : undefined,
  )
  useEffect(() => {
    if (googleError) toast(googleMessage(googleError), undefined, true)
  }, [googleError])
  useEffect(() => {
    if (!code) return
    const rest = new URLSearchParams(location.search)
    for (const key of ['error', 'until', 'open_at']) rest.delete(key)
    void navigate({ pathname: location.pathname, search: rest.toString() }, { replace: true, state: { step: saved ?? 'splash', load: LOAD }, preventScrollReset: true })
  }, [code, saved, location.pathname, location.search, navigate])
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
      onNext={async (signup) => {
        // 약관 동의가 뜨기 전에 이 화면이 맨 위로 튀지 않게 한다.
        await navigate(location, { replace: true, state: { step: 'restore', load: LOAD }, preventScrollReset: true })
        fromLogin.signup = signup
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
  const goBack = useGoBack()
  // 약관 동의의 '<'는 한 칸 전의 로그인 단계이고, 첫 기록이면 되살리는 로그인 단계로 바꿔 쓴다. 마치면 한 칸 돌아가 그
  // 로그인 기록을, 첫 기록이면 지금 기록을 /join(온보딩)으로 바꿔 쓴다. 두 길 모두 옮기기 전과 같은 /join으로 끝나
  // 다시 받기로 감싼다(shell 4-3절, refreshWith).
  if (data.signup)
    return (
      <Terms
        signup={data.signup}
        onBack={() => void goBack('/login', { step: 'restore', load: LOAD })}
        onAgreed={() => refreshWith(async () => void (await goBack('/join')))}
      />
    )
  if (!me) return blank('온보딩')
  // 온보딩을 마치면 첫 탭과 환영 인사 창이다. 처음 절차로 돌아오지 않게 기록을 바꿔 쓴다(shell 3-2절).
  // 졸업생은 Board로 바로 간다. 홈을 거치면 졸업생에게 403인 홈 목록을 받는다.
  const home = firstTabPath(me.role)
  const onOnboarded = () => {
    welcomeNext = true
    navigate(home, { replace: true })
  }
  return me.role === 'student' ? (
    <StudentOnboarding me={me} unknown={data.unknown} home={home} onOnboarded={onOnboarded} />
  ) : (
    <AlumniOnboarding me={me} home={home} onOnboarded={onOnboarded} />
  )
}

// 상세의 처음 데이터(shell 4-1절). programs의 상세와 community의 리뷰 한 줄·참여 경험 값을 함께 받고, 하나라도
// 실패하면 화면 전체가 실패 안내다(shell 4-5절). 404면 찾을 수 없는 화면이다.
async function detailData({ params }: LoaderFunctionArgs) {
  const id = params.id ?? ''
  const [program, experience] = await Promise.all([loadProgram(id), loadExperience(id)])
  return { program, experience }
}

// 프로그램 상세(shell 3-4절). 리뷰 한 줄과 참여 경험의 링크는 받은 프로그램(대표 공지)의 식별자로 간다.
function DetailScreen() {
  const { program, experience } = useLoaderData<typeof detailData>()
  const me = useRouteLoaderData('root') as Me
  const parts = { id: program.id, data: experience, me }
  return (
    <Detail
      data={program}
      reviewLine={<ReviewLine {...parts} />}
      experience={<ExperienceSection {...parts} />}
      onCountsChanged={refreshDots}
    />
  )
}

// 달력 주소가 받은 일정(GET /api/me/plans)을 카드에 넘긴다(programs 8절). 체크 뒤 달력 점을 다시 센다(shell 4-6절).
function CalendarScreen() {
  return (
    <main>
      <CalendarCard data={useLoaderData<Plans>()} onCountsChanged={refreshDots} />
    </main>
  )
}

// 랭킹의 처음 데이터(community 6-19절). 처음은 내 신분의 랭킹이라 신분을 알려고 GET /api/me를 한 번 더 받는다(myData와 같다).
async function rankingData({ request }: LoaderFunctionArgs) {
  const me = await fetchMe(request)
  if (!me) throw replace('/login')
  return loadRanking(me.role)
}

function RankingScreen() {
  return (
    <main>
      <RankingBoard data={useLoaderData<Rank>()} me={useRouteLoaderData('root') as Me} />
    </main>
  )
}

// 경험 나누기(shell 3-8절, 시안 v2 senior). 답변을 기다리는 질문과 리뷰를 기다리는 활동이고 내용은 community다.
function ShareScreen() {
  return (
    <main className="sn-page">
      <ShareRequest data={useLoaderData<Share>()} me={useRouteLoaderData('root') as Me} onCountsChanged={refreshDots} />
    </main>
  )
}

// 졸업생의 첫 탭 Board(시안 v2 board). 처음은 Konnect Board 목록이다. 동문 초대 카카오톡 공유 버튼은 v2처럼 여기에 둔다(shell 3-12절).
const boardData = () => loadBoard('konnect')

function BoardScreen() {
  return <BoardPage data={useLoaderData<BoardList>()} me={useRouteLoaderData('root') as Me} />
}

// Board 글 상세(시안 v2 post). 졸업생은 Board에서, 재학생은 홈 슬라이드에서 들어온다. 404면 찾을 수 없는 화면이다.
const boardPostData = ({ params }: LoaderFunctionArgs) => loadBoardPost(params.id ?? '')

function BoardPostScreen() {
  const data = useLoaderData<BoardPost>()
  return <BoardPostPage key={data.id} data={data} me={useRouteLoaderData('root') as Me} />
}

// 채팅 목록(/chat)과 대화방(/chat/:id)의 처음 데이터(shell 3-6절·4-1절). 대화방은 폭과 관계없이 채팅 목록도 함께 받아,
// 좁게 열었다 넓혀도 다시 받지 않고 나란히 놓는다. 하나라도 실패하면 화면 전체가 실패 안내다(shell 4-5절). 404면 찾을 수 없는 화면이다.
// 대화방은 내 번호를 싣고 받는다(community 6-15절). 신분을 알려고 GET /api/me를 한 번 더 받고(myData와 같다), 로그인이 풀렸으면
// 번호 없이 보내도 서버가 401이라 guard가 로그인으로 보낸다.
async function chatData({ params, request }: LoaderFunctionArgs) {
  const { id } = params
  const me = id === undefined ? null : await fetchMe(request)
  const [room, chat] = await Promise.all([id === undefined ? null : loadChatRoom(id, me?.id), loadChat()])
  return { room, chat }
}

// 채팅 목록과 대화방(shell 3-6절). 폭 1024px 미만은 목록이나 대화방 하나이고, 이상이면 왼쪽 목록(위에 'Chat' 줄)과
// 오른쪽 대화방(없으면 "대화를 선택하세요")이다. 목록은 다른 화면처럼 창이 스크롤하고(4-4절) 대화방은 창 높이로 붙어 있다.
// 두 주소가 이 화면 하나를 써서(화면 틀도 같은 key) 대화방을 열거나 바꿔도 목록을 새로 그리지 않고, 그때는 창 스크롤도
// 처음으로 돌리지 않아 목록 위치가 남는다. 줄을 누르면 대화방에서는 지금 기록을 바꿔 쓰고 목록에서는 쌓는다(4-3절).
// 목록의 탭(물음 칸)은 대화방 주소에도 달고 가서 나란히 놓인 목록이 그 탭 그대로다. 대화방의 '<'는 첫 기록이면 채팅으로 간다.
function ChatScreen() {
  const { room, chat } = useLoaderData<typeof chatData>()
  const me = useRouteLoaderData('root') as Me
  const wide = useWide()
  const navigate = useNavigate()
  const { search } = useLocation()
  const goBack = useGoBack()
  const list = (
    <ChatList
      data={chat}
      me={me}
      roomId={room?.id ?? null}
      onOpenRoom={(id) => navigate({ pathname: `/chat/${id}`, search }, { replace: !!room, preventScrollReset: wide })}
    />
  )
  const talk = room && <ChatRoom key={room.id} data={room} wide={wide} onBack={() => void goBack('/chat')} onCountsChanged={refreshDots} />
  if (!wide) return <main>{talk ?? list}</main>
  return (
    <main className="split">
      <div className="sp-side">
        <TabBar name="Chat" />
        <div className="col sp-list">{list}</div>
      </div>
      <div className="sp-main">
        {room ? (
          <div key={room.id} className="col enter">
            {talk}
          </div>
        ) : (
          <p className="sp-empty">대화를 선택하세요</p>
        )}
      </div>
    </main>
  )
}

// 리뷰(community 3-3절). 지우면 이전 화면으로 가고(3-6절), 앱이 쌓은 첫 기록이면 '<'처럼 첫 탭으로 바꿔 쓴다(shell 4-1절 표).
function ReviewRoute() {
  const me = useRouteLoaderData('root') as Me
  const goBack = useGoBack()
  return (
    <ReviewScreen data={useLoaderData<ReviewDetail>()} onBack={() => void goBack(firstTabPath(me.role))} onCountsChanged={refreshDots} />
  )
}

// 리뷰 쓰기·수정(community 3-5절). 쓰기에서 수정으로 바꿔 열면 주소 표의 다른 줄이라 화면을 새로 그린다.
const ReviewEditRoute = () => (
  <ReviewEditScreen
    data={useLoaderData<ReviewEditData>()}
    photo={(useRouteLoaderData('root') as Me).features.photo}
    onCountsChanged={refreshDots}
  />
)

// MY PAGE의 처음 데이터(시안 v2 me): 내 정보와 community의 참여한 활동·최근 리뷰. 맨 위 주소는 MY PAGE로 옮길 때 다시 돌지
// 않으므로 GET /api/me를 한 번 더 받아 카드도 그 값으로 그린다(다른 탭에서 계정이 바뀌었어도 카드와 활동이 같은 계정이다).
// 로그인이 풀렸으면 로그인으로 바꿔 쓴다(shell 4-2절).
async function myData({ request }: LoaderFunctionArgs) {
  const me = await fetchMe(request)
  if (!me) throw replace('/login')
  return { me, ...(await loadMyActivity()) }
}

// MY PAGE(시안 v2 me, front.md F77): account의 프로필 카드 → community의 참여한 활동·최근 리뷰. 카드의 '＋ 정보 추가'는
// 내 정보 수정(/me/profile)이다. 카드를 저장하면 내 정보를 다시 받는다. 계정이 바뀌면 카드를 새로 그려 고치던 것을 버린다.
function MyPage() {
  const { me, ...data } = useLoaderData<typeof myData>()
  const refresh = useRefreshScreen()
  return (
    <main className="mypage">
      <MyProfileCard key={me.id} me={me} onReload={refresh} />
      <MyActivity data={data} />
    </main>
  )
}

// 내 정보 수정(예전 마이페이지)의 처음 데이터(shell 4-1절). 재학생만 programs의 '입력하면 n건 판정' 수를 받고(졸업생은 403), community의
// 기록을 함께 받는다. 하나라도 받지 못하면 화면 전체가 실패 안내다(4-5절). 맨 위 주소는 마이페이지로 옮길 때 다시 돌지 않아
// 신분을 알려고 GET /api/me를 한 번 더 받고, 로그인이 풀렸으면 로그인으로 바꿔 쓴다(shell 4-2절).
async function myInfoData({ request }: LoaderFunctionArgs) {
  const me = await fetchMe(request)
  if (!me) throw replace('/login')
  const [gain, history] = await Promise.all([me.role === 'student' ? loadGain() : null, loadRankHistory()])
  return { meId: me.id, gain, history }
}

// 내 정보 수정(shell 3-9절, 시안 v2 profile). 재학생은 account의 머리, 바로가기 칸, community의 경험 나누기 입구, account의 프로필·내 정보,
// community의 기록, account의 마감 알림·맨 아래 줄이고, 졸업생은 머리, 바로가기 칸, 프로필, 학적, 기록, 경력, 맨 아래 줄이다.
// 칸과 입구의 수는 화면 틀이 받은 값이다(4-6절). 저장 뒤에는 내 정보와 건수를 다시 받고, 신분이 바뀌었으면 홈 걸러 보기를
// 비운다(front.md F35 ①에서 정한 것).
function MyInfoEdit() {
  const { meId, gain, history } = useLoaderData<typeof myInfoData>()
  const me = useRouteLoaderData('root') as Me
  const refresh = useRefreshScreen()
  const waiting = useContext(CountsContext).summary?.waiting ?? null
  // 새로 받은 계정이 맨 위 주소의 계정과 다르면(다른 탭에서 같은 신분의 다른 계정으로 바뀜) 예전 계정의 정보를 그리지 않는다.
  if (meId !== me.id) return blank('마이페이지')
  // 다른 탭에서 다른 신분으로 다시 로그인했으면 맨 위 주소의 내 정보와 신분이 다를 수 있다. 졸업생만 건수가 없다.
  if (me.role === 'alumni' && !gain)
    return (
      <main className="mypage">
        <ProfileHead me={me} />
        <Shortcuts role="alumni" />
        <ProfileGroup me={me} />
        <AlumniAcademicGroup me={me} />
        <RankHistory data={history} />
        <AlumniCareerGroup me={me} />
        <ProfileSheet me={me} onSaved={refresh} />
        <PolicyRows me={me} onReload={refresh} />
      </main>
    )
  if (!gain || me.role !== 'student') return blank('마이페이지')
  return (
    <main className="mypage">
      <ProfileHead me={me} />
      <Shortcuts role="student" />
      <SeniorEntry waiting={waiting} />
      <ProfileGroup me={me} />
      <InfoGroups
        me={me}
        gain={gain}
        onReload={(saved) => {
          if ('is_intl' in saved) clearHomeCats()
          refresh()
        }}
      />
      <RankHistory data={history} />
      <DeadlineAlertGroup me={me} onReload={refresh} />
      <PolicyRows me={me} onReload={refresh} />
    </main>
  )
}

const ProgramsError = () => <ScreenError text={LOAD_FAILED} />
const AlertsError = () => <ScreenError text="알림을 불러오지 못했어요" />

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
        element: <Home onCountsChanged={refreshDots} />,
        ErrorBoundary: ProgramsError,
      },
      { path: 'login', handle: { bare: true }, Component: LoginSteps },
      { path: 'join', handle: { bare: true }, loader: guard(joinData), shouldRevalidate: shouldReload, Component: Join },
      {
        path: 'programs/:id',
        loader: guard(detailData),
        shouldRevalidate: shouldReload,
        Component: DetailScreen,
        ErrorBoundary: ProgramsError,
      },
      {
        path: 'programs/:id/reviews',
        handle: { title: '참여 리뷰' },
        loader: guard(reviewsLoader),
        shouldRevalidate: shouldReload,
        Component: ReviewsScreen,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'programs/:id/seniors',
        handle: { title: { student: '선배에게 질문하기', alumni: '함께 경험한 사람' } },
        loader: guard(seniorsLoader),
        shouldRevalidate: shouldReload,
        Component: SeniorsScreen,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'reviews/new',
        handle: { title: '리뷰 쓰기' },
        loader: guard(reviewEditLoader),
        shouldRevalidate: shouldReload,
        Component: ReviewEditRoute,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'reviews/:id',
        handle: { title: '리뷰' },
        loader: guard(reviewLoader),
        shouldRevalidate: shouldReload,
        Component: ReviewRoute,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'reviews/:id/edit',
        handle: { title: '리뷰 수정' },
        loader: guard(reviewEditLoader),
        shouldRevalidate: shouldReload,
        Component: ReviewEditRoute,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'calendar',
        loader: guard(loadPlans),
        shouldRevalidate: shouldReload,
        Component: CalendarScreen,
        ErrorBoundary: ProgramsError,
      },
      { path: 'me', loader: guard(myData), shouldRevalidate: shouldReload, Component: MyPage, ErrorBoundary: ScreenError },
      {
        path: 'me/profile',
        handle: { title: '내 정보 수정', back: '/me' },
        loader: guard(myInfoData),
        shouldRevalidate: shouldReload,
        Component: MyInfoEdit,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'me/reviews',
        handle: { title: '내 리뷰', back: '/me' },
        loader: guard(myReviewsLoader),
        shouldRevalidate: shouldReload,
        Component: MyReviewsScreen,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'board',
        loader: guard(boardData),
        shouldRevalidate: shouldReload,
        Component: BoardScreen,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'board/:id',
        handle: { title: boardTitle },
        loader: guard(boardPostData),
        shouldRevalidate: shouldReload,
        Component: BoardPostScreen,
        ErrorBoundary: ScreenError,
      },
      // 졸업생에게는 Request 메뉴이고, 재학생에게는 마이페이지 입구로 들어가는 메뉴가 아닌 화면이다(shell 3-10절).
      {
        path: 'share',
        handle: { title: '경험 나누기', back: '/me' },
        loader: guard(loadShare),
        shouldRevalidate: shouldReload,
        Component: ShareScreen,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'chat',
        handle: { split: true },
        loader: guard(chatData),
        shouldRevalidate: shouldReload,
        Component: ChatScreen,
        ErrorBoundary: ScreenError,
      },
      {
        path: 'chat/:id',
        handle: { back: '/chat', ownBar: true, split: true },
        loader: guard(chatData),
        shouldRevalidate: shouldReload,
        Component: ChatScreen,
        ErrorBoundary: ScreenError,
      },
      { path: 'ranking', loader: guard(rankingData), shouldRevalidate: shouldReload, Component: RankingScreen, ErrorBoundary: ScreenError },
      {
        path: 'alerts',
        handle: { title: '알림' },
        loader: guard(loadAlerts),
        shouldRevalidate: shouldReload,
        Component: AlertsPage,
        ErrorBoundary: AlertsError,
      },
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
