import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, useLoaderData, type NonIndexRouteObject, type RouteObject } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from './api/client.ts'
import { toastApiError } from './api/errors.ts'
import App, { holdSplash, routes } from './App.tsx'
import { loadAlertDot, loadAlerts } from './features/notify/alerts.ts'
import { resetHomeView } from './features/programs/Home.tsx'
import { refreshWith, shouldReload } from './features/shell/nav.ts'
import { ScreenError } from './features/shell/ScreenError.tsx'
import alerts from './mocks/alerts.json'
import chatRoom from './mocks/chat-room.json'
import boardKonnect from './mocks/board-konnect.json'
import chat from './mocks/chat.json'
import experienceEmpty from './mocks/experience-empty.json'
import gain from './mocks/gain.json'
import alumni from './mocks/profile-alumni.json'
import notices from './mocks/notices.json'
import plans from './mocks/plans.json'
import student from './mocks/profile.json'
import programAlumni from './mocks/program-alumni.json'
import program from './mocks/program.json'
import share from './mocks/share.json'
import signup from './mocks/signup.json'

// 주소 표와 들어오기 확인(front.md F7 ①, shell 4-2절). 화면이 아직 없는 주소는 빈 자리의 제목으로 본다.
// 홈은 받은 목록(GET /api/programs)의 첫 제목으로, 상세(/programs/1)는 받은 프로그램의 제목으로 본다.
type Answer = { status?: number; body: unknown }
const NOT_LOGGED_IN: Answer = { status: 401, body: { detail: { code: 'not_logged_in' } } }
const NO_SIGNUP: Answer = { status: 401, body: { detail: { code: 'no_signup' } } }

// 가짜 서버. 경로('/me' 등)마다 줄 응답이고, 부를 때 읽으므로 시험 중에 바꿀 수 있다. 부른 경로는 calls에 남는다.
function serve(answers: Record<string, Answer>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = /\/api(\/[^?]*)/.exec(input)?.[1] ?? input
      // 화면 틀이 묻는 점(front.md F60, F63 ②)은 loader가 부르는 것이 아니라 calls에 남기지 않는다.
      if (path !== '/community/summary' && path !== '/alerts') calls.push(path)
      // 상세는 참여 경험도 함께 받는다(front.md F47). 따로 주지 않으면 리뷰가 없는 값이다. 마이페이지의 기록과 MY PAGE의 참여한 활동·내 리뷰는 따로 주지 않으면 빈 목록이다(F60, F77).
      // 경험 나누기는 따로 주지 않으면 가짜 응답이다(F57).
      const a =
        answers[path] ??
        (/^\/programs\/\d+\/experience$/.test(path)
          ? { body: experienceEmpty }
          : path === '/me/rank-history' || path === '/me/activities' || path === '/me/reviews'
            ? { body: { items: [] } }
            : path === '/share'
              ? { body: share }
              : { status: 404, body: {} })
      return new Response(JSON.stringify(a.body), {
        status: a.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return calls
}

function open(path: string, basename?: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path], basename })
  render(<App router={router} />)
  return router
}

const heading = (name: string) => screen.findByRole('heading', { name })
// /login의 첫 화면(스플래시의 시작 버튼, F25)과 로그인 단계(F26)
const start = () => screen.findByRole('button', { name: '이메일로 로그인' })
const loginStep = () => heading('구글 이메일로\n시작해요')
const firstTitle = notices.items[0].title
const home = () => screen.findByText(firstTitle)
const DETAIL: Answer = { body: { ...program, id: 1 } }
const detail = () => heading(program.title)

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.useRealTimers()
  resetHomeView()
  localStorage.clear()
})

test('로그인한 재학생이 /를 열면 홈이다', async () => {
  serve({ '/me': { body: student }, '/programs': { body: notices } })
  open('/')
  expect(await home()).toBeTruthy()
})

test('온보딩 전이면 /로 열어도 온보딩이고, 가입 중인지 묻지 않는다', async () => {
  const calls = serve({ '/me': { body: { ...student, onboarded: false } } })
  const router = open('/')
  expect(await heading('기본 정보를\n알려주세요')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/join')
  expect(calls).not.toContain('/signup')
})

test('온보딩에서 새로고침해도 온보딩이다', async () => {
  const calls = serve({ '/me': { body: { ...student, onboarded: false } } })
  open('/join')
  expect(await heading('기본 정보를\n알려주세요')).toBeTruthy()
  expect(calls).toEqual(['/me', '/programs/gain'])
})

test('가입 중에 약관 동의에서 새로고침하면 약관 동의다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': { body: signup } })
  open('/join')
  expect(await heading('약관에\n동의해 주세요')).toBeTruthy()
})

test('가입 중인데 신분을 고르기 전이면 토스트 없이 로그인이다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': { body: { ...signup, role: null } } })
  open('/join')
  expect(await loginStep()).toBeTruthy()
  expect(screen.queryByText('인증 시간이 지났어요. 다시 인증해 주세요')).toBeNull()
})

test('가입 중 상태가 지났으면 토스트와 로그인이다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': NO_SIGNUP })
  const router = open('/join')
  expect(await loginStep()).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
  expect(screen.getByText('인증 시간이 지났어요. 다시 인증해 주세요')).toBeTruthy()
})

test('로그인돼 있지 않으면 상세 주소로 열어도 로그인이다', async () => {
  serve({ '/me': NOT_LOGGED_IN })
  open('/programs/1')
  expect(await start()).toBeTruthy()
})

test('로그인돼 있으면 /login은 첫 탭이고, 졸업생의 달력은 Board다', async () => {
  serve({ '/me': { body: student }, '/programs': { body: notices } })
  open('/login')
  expect(await home()).toBeTruthy()
  serve({ '/me': { body: alumni } })
  open('/calendar')
  expect(await heading('Board')).toBeTruthy()
})

// 최근 검색어는 그 기기에만 있어 졸업생 계정으로 앱을 열면 지운다(programs 3-2절, DIFF-268).
test('졸업생으로 앱을 열면 그 기기의 최근 검색어를 지우고, 재학생은 지우지 않는다', async () => {
  localStorage.setItem('konnect:recent:7', '{"auto":true,"items":["인턴"]}')
  serve({ '/me': { body: student }, '/programs': { body: notices } })
  open('/')
  expect(await home()).toBeTruthy()
  expect(localStorage.getItem('konnect:recent:7')).not.toBeNull()
  serve({ '/me': { body: alumni } })
  open('/share')
  expect(await heading('Request')).toBeTruthy()
  expect(localStorage.getItem('konnect:recent:7')).toBeNull()
})

// 졸업생의 첫 탭은 Board라 카카오톡 공유 버튼도 거기에 있다(shell 3-12절 동문 초대, 시안 v2 board의 kakaoFab).
// v2의 경험 나누기(senior)에는 없다.
test('졸업생 Board에는 카카오톡 공유 버튼이 있고 Review(경험 나누기)에는 없다', async () => {
  serve({ '/me': { body: alumni }, '/board': { body: { items: [] } } })
  const router = open('/board')
  expect(await screen.findByRole('button', { name: '카카오톡으로 공유' })).toBeTruthy()
  await act(() => router.navigate('/share'))
  await heading('Request')
  expect(screen.queryByRole('button', { name: '카카오톡으로 공유' })).toBeNull()
})

// 재학생의 /share는 마이페이지 입구로 들어가는 별도 화면이라 Home이 아니다(shell 3-10절).
test('재학생이 마이페이지로 들어간 경험 나누기에는 카카오톡 공유 버튼이 없다', async () => {
  serve({ '/me': { body: student } })
  open('/share')
  expect(await heading('경험 나누기')).toBeTruthy()
  expect(screen.queryByRole('button', { name: '카카오톡으로 공유' })).toBeNull()
})

test('상세 주소로 열면 상세다', async () => {
  serve({ '/me': { body: alumni }, '/programs/1': { body: { ...programAlumni, id: 1 } } })
  open('/programs/1')
  expect(await heading(programAlumni.title)).toBeTruthy()
})

test('없는 주소는 찾을 수 없는 화면이고 홈으로는 첫 탭을 바꿔 쓴다', async () => {
  serve({ '/me': { body: alumni } })
  const router = open('/nope')
  expect(await heading('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/nope')
  await userEvent.click(screen.getByRole('button', { name: '홈으로' }))
  expect(await heading('Board')).toBeTruthy()
  expect(router.state.historyAction).toBe('REPLACE')
})

test('앱 안에서 /login으로 옮기면 내 정보를 다시 받아 같은 규칙으로 바꿔 쓴다', async () => {
  const calls = serve({ '/me': { body: student }, '/programs': { body: notices }, '/programs/1': DETAIL })
  const router = open('/programs/1')
  await detail()
  await act(() => router.navigate('/login'))
  expect(await home()).toBeTruthy()
  expect(calls.filter((p) => p === '/me')).toHaveLength(2)
  expect(router.state.historyAction).toBe('REPLACE')
})

test('화면에서 누른 일의 401은 로그인으로 바꿔 쓴다', async () => {
  const answers = { '/me': { body: student } as Answer, '/programs/1': DETAIL }
  serve(answers)
  const router = open('/programs/1')
  await detail()
  answers['/me'] = NOT_LOGGED_IN
  act(() => toastApiError(new ApiError(401, 'not_logged_in', { code: 'not_logged_in' })))
  expect(await start()).toBeTruthy()
  expect(router.state.historyAction).toBe('REPLACE')
})

test('다시 받으면(revalidate) 앱의 내 정보가 새 값이다', async () => {
  const answers = { '/me': { body: student } as Answer, '/programs/1': DETAIL }
  serve(answers)
  const router = open('/programs/1')
  await detail()
  answers['/me'] = { body: { ...student, name: '김새값' } }
  await act(() => refreshWith(() => router.revalidate()))
  expect((router.state.loaderData.root as { name: string }).name).toBe('김새값')
})

test('앱을 열 때 내 정보를 받지 못하면 오류 내용 없이 안내와 다시 시도다', async () => {
  const answers: Record<string, Answer> = { '/me': { status: 500, body: {} }, '/programs': { body: notices } }
  serve(answers)
  open('/')
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(screen.queryByText(/Unexpected Application Error|API 오류/)).toBeNull()
  answers['/me'] = { body: student }
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await home()).toBeTruthy()
})

test('맨 위 오류 화면은 ApiError를 console에 찍지 않는다(422의 보낸 값)', async () => {
  const log = vi.spyOn(console, 'error').mockImplementation(() => {})
  serve({ '/me': { status: 500, body: {} } })
  open('/')
  await screen.findByText('불러오지 못했어요')
  expect(log).not.toHaveBeenCalled()
  log.mockRestore()
})

test('맨 위 오류 화면은 코드 실수를 console에 남긴다', async () => {
  const log = vi.spyOn(console, 'error').mockImplementation(() => {})
  // 응답을 읽다가 ApiError가 아닌 오류가 나게 한다(코드 실수 흉내).
  vi.stubGlobal('fetch', async () => ({
    get status(): number {
      throw new TypeError('코드 실수')
    },
  }))
  open('/')
  await screen.findByText('불러오지 못했어요')
  expect(log).toHaveBeenCalledWith(expect.any(TypeError))
  log.mockRestore()
})

test('하위 경로(/konnect/)에서도 같은 규칙이다', async () => {
  vi.stubEnv('BASE_URL', '/konnect/')
  serve({ '/me': { body: alumni } })
  const router = open('/konnect/calendar', '/konnect')
  expect(await heading('Board')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/konnect/board')
})

// 처음 데이터를 받는 주소(front.md F7 ②). 받기를 시험이 늦추거나 실패시키도록 시험용 주소 /t를 주소 표에 더한다.
// loader는 부를 때마다 load()를 부르고 그 값을 제목에 보인다.
function openWithScreen(path: string, load: () => Promise<string>, basename?: string) {
  const root = routes[0] as NonIndexRouteObject
  const t: RouteObject = {
    path: 't',
    loader: load,
    shouldRevalidate: shouldReload,
    ErrorBoundary: () => <ScreenError text="프로그램을 불러오지 못했어요" />,
    Component: () => (
      <main>
        <h1>{useLoaderData() as string}</h1>
      </main>
    ),
  }
  const router = createMemoryRouter([{ ...root, children: [t, ...root.children!] }], { initialEntries: [path], basename })
  render(<App router={router} />)
  return router
}

// 기다리게 한 응답. resolve·reject를 시험이 부른다.
function pending() {
  let resolve!: (v: string) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<string>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

test('창을 열면(같은 주소로 기록 더하기) loader를 다시 부르지 않는다', async () => {
  const calls = serve({ '/me': { body: student } })
  const load = vi.fn(async () => '시험')
  const router = openWithScreen('/t', load)
  await heading('시험')
  await act(() => router.navigate('/t', { state: { sheets: [{ name: '창' }] } }))
  await act(() => router.navigate(-1))
  expect(load).toHaveBeenCalledOnce()
  // 달력 점은 앱 안 화면이 처음 보일 때 한 번 묻는다(shell 4-6절).
  expect(calls).toEqual(['/me', '/me/plans'])
})

test('처음 데이터를 받지 못하면 그 자리에 안내와 다시 시도이고, 누르면 내 정보와 그 주소를 다시 받는다', async () => {
  const answers = { '/me': { body: student } as Answer }
  const calls = serve(answers)
  const load = vi.fn<() => Promise<string>>().mockRejectedValueOnce(new ApiError(500, '', null))
  openWithScreen('/t', load)
  expect(await screen.findByText('프로그램을 불러오지 못했어요')).toBeTruthy()
  answers['/me'] = { body: { ...student, name: '김새값' } }
  const second = pending()
  load.mockReturnValueOnce(second.promise)
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  // 다시 받는 동안 그 자리에 불러오는 중
  expect(await screen.findByText('불러오는 중이에요')).toBeTruthy()
  await act(async () => second.resolve('시험'))
  expect(await heading('시험')).toBeTruthy()
  expect(load).toHaveBeenCalledTimes(2)
  expect(calls).toEqual(['/me', '/me/plans', '/me'])
})

test('다시 시도 뒤 화면을 다시 그리면 초점이 그 자리에 있다', async () => {
  serve({ '/me': { body: student } })
  const fail = () => Promise.reject(new ApiError(0, '', null))
  const load = vi.fn<() => Promise<string>>().mockImplementationOnce(fail).mockImplementationOnce(fail)
  openWithScreen('/t', load)
  await userEvent.click(await screen.findByRole('button', { name: '다시 시도' }))
  // 또 실패: 안내 자리(main)에 초점
  await screen.findByRole('button', { name: '다시 시도' })
  expect(document.activeElement).toBe(screen.getByRole('main'))
  load.mockResolvedValueOnce('시험')
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  // 받음: 화면 자리에 초점
  await heading('시험')
  expect(document.activeElement).toBe(document.getElementById('screen'))
})

test('앱 안에서 옮길 때 0.3초가 넘으면 그 자리에 불러오는 중이다', async () => {
  serve({ '/me': { body: student }, '/programs/1': DETAIL })
  const later = pending()
  const router = openWithScreen('/programs/1', () => later.promise)
  await detail()
  act(() => void router.navigate('/t'))
  // 0.3초 전에는 지금 화면
  expect(screen.getByRole('heading', { name: program.title })).toBeTruthy()
  expect(await screen.findByText('불러오는 중이에요')).toBeTruthy()
  await act(async () => later.resolve('시험'))
  expect(await heading('시험')).toBeTruthy()
})

// shell 4-3: 약관 동의를 마치면(첫 기록) 지금 기록을 /join으로 바꿔 쓴다. 주소가 같아 다시 받기로 감싸야 한다(F7 ① 리뷰).
test('약관 동의 뒤 다시 받기로 /join을 바꿔 쓰면 온보딩이다', async () => {
  const answers: Record<string, Answer> = { '/me': NOT_LOGGED_IN, '/signup': { body: signup } }
  serve(answers)
  const router = open('/join')
  await heading('약관에\n동의해 주세요')
  answers['/me'] = { body: { ...student, onboarded: false } }
  await act(() => refreshWith(() => router.navigate('/join', { replace: true })))
  expect(await heading('기본 정보를\n알려주세요')).toBeTruthy()
})

test('처음 데이터가 404면 찾을 수 없는 화면이다', async () => {
  serve({ '/me': { body: student } })
  openWithScreen('/t', () => Promise.reject(new ApiError(404, 'program_not_found', { code: 'program_not_found' })))
  expect(await heading('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(screen.queryByRole('button', { name: '다시 시도' })).toBeNull()
})

test.each(['', '/konnect'])('다시 받는 중에 창을 닫아도(같은 주소로 옮김) 화면은 그대로다(하위 경로 "%s")', async (base) => {
  vi.stubEnv('BASE_URL', `${base}/`)
  serve({ '/me': { body: student } })
  const later = pending()
  const load = vi.fn<() => Promise<string>>().mockResolvedValueOnce('시험').mockReturnValue(later.promise)
  const router = openWithScreen(`${base}/t`, load, base || undefined)
  await heading('시험')
  act(() => void refreshWith(() => router.revalidate()))
  act(() => void router.navigate('/t', { state: { sheets: [] } }))
  await new Promise((r) => setTimeout(r, 400))
  expect(screen.queryByText('불러오는 중이에요')).toBeNull()
  expect(screen.getByRole('heading', { name: '시험' })).toBeTruthy()
  await act(async () => later.resolve('시험'))
})

// shell 4-3: 첫 기록이 아니면 한 칸 돌아간다. 돌아간 /login에서 맨 위 loader가 /join으로 바꿔 쓰는데, 그 옮기기는
// 옮기기 전 주소 /join과 견주어져 같은 주소다. 그래서 이 길도 다시 받기로 감싼다(F7 ② 리뷰).
test('약관 동의 뒤 다시 받기로 한 칸 돌아가도 온보딩이다', async () => {
  const answers: Record<string, Answer> = { '/me': NOT_LOGGED_IN, '/signup': { body: signup } }
  serve(answers)
  const router = createMemoryRouter(routes, { initialEntries: ['/login', '/join'], initialIndex: 1 })
  render(<App router={router} />)
  await heading('약관에\n동의해 주세요')
  answers['/me'] = { body: { ...student, onboarded: false } }
  await act(() => refreshWith(() => router.navigate(-1)))
  expect(await heading('기본 정보를\n알려주세요')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/join')
})

test('다시 시도 뒤 404면 찾을 수 없는 화면이고 초점은 화면 자리다', async () => {
  serve({ '/me': { body: student } })
  const load = vi
    .fn<() => Promise<string>>()
    .mockRejectedValueOnce(new ApiError(500, '', null))
    .mockRejectedValueOnce(new ApiError(404, 'program_not_found', { code: 'program_not_found' }))
  openWithScreen('/t', load)
  await userEvent.click(await screen.findByRole('button', { name: '다시 시도' }))
  await heading('찾을 수 없는 화면이에요')
  expect(document.activeElement).toBe(document.getElementById('screen'))
})

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

// 한 칸 돌아간 /login에서 맨 위 loader가 /join으로 바꿔 쓰면 그 옮기기는 지금 경로(/join)로 돌아온다. 그동안 지나간
// 약관 동의를 다시 보이지 않는다(F7 ② 리뷰).
test('약관 동의 뒤 한 칸 돌아갈 때 0.3초가 넘으면 온보딩까지 불러오는 중이다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': { body: signup } })
  const router = createMemoryRouter(routes, { initialEntries: ['/login', '/join'], initialIndex: 1 })
  render(<App router={router} />)
  await heading('약관에\n동의해 주세요')
  // 이제 GET /api/me가 0.5초 걸린다. /login에서 한 번(0~0.5초), /join으로 바꿔 쓴 뒤 한 번(0.5~1초) 받는다.
  vi.stubGlobal('fetch', async () => {
    await sleep(500)
    return new Response(JSON.stringify({ ...student, onboarded: false }), {
      headers: { 'Content-Type': 'application/json' },
    })
  })
  act(() => void refreshWith(() => router.navigate(-1)))
  await act(() => sleep(750))
  expect(screen.getByText('불러오는 중이에요')).toBeTruthy()
  expect(screen.queryByRole('heading', { name: '약관에\n동의해 주세요' })).toBeNull()
  expect(await heading('기본 정보를\n알려주세요')).toBeTruthy()
})

// 홈 주소(front.md F11 ②, programs 3절 첫머리)
test('홈 목록을 받지 못하면 공통 토스트 없이 그 자리에 안내와 다시 시도이고, 누르면 다시 받는다', async () => {
  const answers: Record<string, Answer> = { '/me': { body: student }, '/programs': { status: 500, body: {} } }
  serve(answers)
  open('/')
  expect(await screen.findByText('프로그램을 불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('status').textContent).toBe('')
  answers['/programs'] = { body: notices }
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await home()).toBeTruthy()
})

// 맨 위 loader가 /board로 바꿔 쓰는 동안 홈 loader는 403을 받는다. 바꿔 쓰기가 오류보다 먼저다(F11 ② 리뷰).
test('졸업생이 /로 열면 홈 목록의 403 대신 Board다', async () => {
  serve({ '/me': { body: alumni }, '/programs': { status: 403, body: { detail: { code: 'students_only' } } } })
  const router = open('/')
  expect(await heading('Board')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/board')
  expect(screen.queryByText('프로그램을 불러오지 못했어요')).toBeNull()
})

// 마이페이지의 관심 프로그램 칸처럼 /?tab=saved로 온다. 경로가 같고 tab만 바뀌므로 목록을 다시 받지 않는다(shell 4-4절 규칙 3).
test('홈에서 /?tab=saved로 오면 관심 탭을 고르고 주소에서 떼며 목록은 다시 받지 않는다', async () => {
  const calls = serve({ '/me': { body: student }, '/programs': { body: notices } })
  const router = open('/')
  await home()
  await act(() => router.navigate('/?tab=saved'))
  expect(screen.getByRole('tab', { name: /^관심/ }).getAttribute('aria-selected')).toBe('true')
  expect(router.state.location.search).toBe('')
  // 맨 위 슬라이드 글(/board/picks)은 홈이 따로 한 번 받는다(F80).
  expect(calls).toEqual(['/me', '/programs', '/board/picks', '/me/plans'])
})

// 달력 주소(front.md F20 ②, programs 3-8절)
const calendar = () => screen.findByRole('switch', { name: '활동명 보기' })

test('재학생이 /calendar를 열면 받은 일정으로 달력이다', async () => {
  const calls = serve({ '/me': { body: student }, '/me/plans': { body: plans } })
  open('/calendar')
  expect(await calendar()).toBeTruthy()
  // 스위치는 일정이 비어도 그려지므로, 받은 일정이 카드에 닿았는지는 빈 안내가 없는 것으로 본다.
  expect(screen.queryByText('담은 프로그램이 없어요')).toBeNull()
  // 둘째는 화면 틀이 달력 점을 따로 묻는 것이다(shell 4-6절).
  expect(calls).toEqual(['/me', '/me/plans', '/me/plans'])
})

test('달력 일정을 받지 못하면 공통 토스트 없이 그 자리에 안내와 다시 시도이고, 누르면 다시 받는다', async () => {
  const answers: Record<string, Answer> = { '/me': { body: student }, '/me/plans': { status: 500, body: {} } }
  serve(answers)
  open('/calendar')
  expect(await screen.findByText('프로그램을 불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('status').textContent).toBe('')
  answers['/me/plans'] = { body: plans }
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await calendar()).toBeTruthy()
})

// 달력 메뉴 점(front.md F22 ②, shell 4-6절). 가짜 일정의 10/30 할 일이 끝나지 않아 10/29에는 점이 켜진다.
// 카드의 onCountsChanged는 없어도 되는 값이라 주소 표가 넘기지 않으면 타입 검사 대신 이 시험이 잡는다.
test('달력 주소에서 할 일을 체크하면 달력 점을 다시 세고, 앱이 다시 보일 때도 센다', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-29T12:00:00+09:00'))
  const answers: Record<string, Answer> = {
    '/me': { body: student },
    '/me/plans': { body: plans },
    '/programs/41230/tasks/2': { body: {} },
  }
  serve(answers)
  open('/calendar')
  const lit = () => screen.findByRole('button', { name: 'Calendar (오늘·내일 할 일 있음)' })
  expect(await lit()).toBeTruthy()
  answers['/me/plans'] = { body: { ...plans, tasks: plans.tasks.map((t) => ({ ...t, done: true })) } }
  await userEvent.click(await screen.findByRole('button', { name: '목록으로 보기' }))
  await userEvent.click(screen.getByRole('checkbox', { name: /포털에서 신청서 제출/ }))
  expect(await screen.findByRole('button', { name: 'Calendar' })).toBeTruthy()
  answers['/me/plans'] = { body: plans }
  act(() => void document.dispatchEvent(new Event('visibilitychange')))
  expect(await lit()).toBeTruthy()
})

// 앱을 연 채 자정이 지나면 오늘·내일이 바뀐다. 30초마다 가진 일정으로 다시 세고 일정은 다시 받지 않는다(shell 4-6절).
// 가짜 일정의 남은 할 일은 10/30이라 10/30에는 켜지고 10/31에는 꺼진다.
test('앱을 연 채 날이 바뀌면 30초 안에 가진 일정으로 달력 점을 다시 센다', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-30T23:59:50+09:00'))
  const calls = serve({ '/me': { body: student }, '/me/plans': { body: plans } })
  open('/calendar')
  expect(await screen.findByRole('button', { name: 'Calendar (오늘·내일 할 일 있음)' })).toBeTruthy()
  act(() => vi.advanceTimersByTime(30_000))
  expect(screen.getByRole('button', { name: 'Calendar' })).toBeTruthy()
  expect(calls).toEqual(['/me', '/me/plans', '/me/plans'])
})

// 앱을 열 때 스플래시(front.md F25, shell 4-2절). main.tsx처럼 holdSplash()를 부르고 연다.
test('상세 주소로 새로고침하면 스플래시 1초 뒤 상세다', async () => {
  serve({ '/me': { body: student }, '/programs/1': DETAIL })
  holdSplash()
  open('/programs/1')
  expect(screen.getByRole('progressbar')).toBeTruthy()
  await act(() => sleep(900))
  expect(screen.queryByRole('heading', { name: program.title })).toBeNull()
  expect(await detail()).toBeTruthy()
})

test('로그인돼 있지 않으면 스플래시 1초 뒤 시작 버튼이고, 누르면 로그인 단계다', async () => {
  serve({ '/me': NOT_LOGGED_IN })
  holdSplash()
  const router = open('/')
  await act(() => sleep(900))
  expect(screen.queryByRole('button', { name: '이메일로 로그인' })).toBeNull()
  await userEvent.click(await start())
  expect(await loginStep()).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
})

test('가입 중 상태가 지나 /join에서 오면 스플래시가 아니라 로그인 단계다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': NO_SIGNUP })
  open('/join')
  expect(await loginStep()).toBeTruthy()
  expect(screen.queryByRole('button', { name: '이메일로 로그인' })).toBeNull()
})

test('앱을 열 때 내 정보를 받지 못해도 스플래시를 1초 둔 뒤 안내다', async () => {
  serve({ '/me': { status: 500, body: {} } })
  holdSplash()
  open('/')
  await act(() => sleep(900))
  expect(screen.getByRole('progressbar')).toBeTruthy()
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
})

// 로그인(front.md F26)
test('로그인 단계의 뒤로는 시작 버튼이 보이는 스플래시이고 주소는 그대로다', async () => {
  serve({ '/me': NOT_LOGGED_IN })
  const router = open('/login')
  // 누른 버튼이 사라져도 초점은 body로 빠지지 않고 화면 자리로 온다.
  await userEvent.click(await start())
  await loginStep()
  expect(document.activeElement?.id).toBe('screen')
  await userEvent.click(screen.getByRole('button', { name: '이전' }))
  expect(await start()).toBeTruthy()
  expect(document.activeElement?.id).toBe('screen')
  expect(screen.queryByRole('progressbar')).toBeNull()
  expect(router.state.location.pathname).toBe('/login')
})

test('401로 로그인에 오면 홈 걸러 보기를 비운다', async () => {
  const answers = { '/me': { body: student } as Answer, '/programs': { body: notices } as Answer }
  serve(answers)
  const router = open('/')
  await home()
  await userEvent.click(screen.getByRole('tab', { name: /^관심/ }))
  answers['/me'] = NOT_LOGGED_IN
  act(() => toastApiError(new ApiError(401, 'not_logged_in', { code: 'not_logged_in' })))
  await start()
  answers['/me'] = { body: student }
  await act(() => router.navigate('/'))
  await home()
  expect(screen.getByRole('tab', { name: /^전체/ }).getAttribute('aria-selected')).toBe('true')
})

// 인증과 재학생·졸업생 고르기(front.md F27). 로그인 단계는 그 /login 기록의 상태에 적는다(F25 리뷰 메모).
const SENT: Answer = { body: { sent_to: 'konnect.sample01@gmail.com', expires_at: '2026-10-26T14:30:00+09:00', resend_at: '2026-10-26T14:21:00+09:00' } }
const OK = '✓ 인증되었습니다.'
const idBox = () => screen.findByLabelText('구글 이메일') as Promise<HTMLInputElement>

// 시작 버튼부터 인증번호를 넣기 바로 전까지
async function toCode() {
  await userEvent.click(await start())
  await userEvent.type(await idBox(), 'konnect.sample01{Enter}')
  return (await screen.findByLabelText('인증번호')) as HTMLInputElement
}

test('이미 가입했고 온보딩 전인 이메일로 인증하면 온보딩이다', async () => {
  const answers: Record<string, Answer> = {
    '/me': NOT_LOGGED_IN,
    '/auth/code': SENT,
    '/auth/verify': { body: { result: 'member', role: 'student', onboarded: false } },
  }
  serve(answers)
  const router = open('/login')
  await userEvent.type(await toCode(), '48291')
  answers['/me'] = { body: { ...student, onboarded: false } }
  await userEvent.type(screen.getByLabelText('인증번호'), '3')
  expect(await heading('기본 정보를\n알려주세요')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/join')
})

test('다음 → 약관 동의에서 뒤로 오면 인증된 로그인 단계를 되살리고, 앞으로 가면 약관 동의다', async () => {
  const calls = serve({ '/me': NOT_LOGGED_IN, '/auth/code': SENT, '/auth/verify': { body: { result: 'new' } }, '/signup': { body: signup } })
  const router = open('/login')
  await userEvent.type(await toCode(), '482913')
  await userEvent.click(await screen.findByRole('radio', { name: /^졸업생/ }))
  // 처음 열 때는 되살리지 않는다.
  expect(calls).not.toContain('/signup')
  await userEvent.click(screen.getByRole('button', { name: '다음' }))
  expect(await heading('약관에\n동의해 주세요')).toBeTruthy()
  expect(router.state.historyAction).toBe('PUSH')
  await act(() => router.navigate(-1))
  expect(await screen.findByText(OK)).toBeTruthy()
  expect((await idBox()).value).toBe('konnect.sample01')
  expect((screen.getByRole('radio', { name: /^졸업생/ }) as HTMLInputElement).checked).toBe(true)
  await act(() => router.navigate(1))
  expect(await heading('약관에\n동의해 주세요')).toBeTruthy()
})

test('뒤로 온 로그인 단계에서 앞으로 갔는데 가입 중 상태가 지났으면 처음 상태이고, 그 뒤 /login은 스플래시다', async () => {
  const answers: Record<string, Answer> = { '/me': NOT_LOGGED_IN, '/auth/code': SENT, '/auth/verify': { body: { result: 'new' } }, '/signup': { body: signup } }
  serve(answers)
  const router = open('/login')
  await userEvent.type(await toCode(), '482913')
  await userEvent.click(await screen.findByRole('radio', { name: /^졸업생/ }))
  await userEvent.click(screen.getByRole('button', { name: '다음' }))
  await heading('약관에\n동의해 주세요')
  await act(() => router.navigate(-1))
  await screen.findByText(OK)
  answers['/signup'] = NO_SIGNUP
  await act(() => router.navigate(1))
  expect(await screen.findByText('인증 시간이 지났어요. 다시 인증해 주세요')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
  await waitFor(() => expect(screen.queryByText(OK)).toBeNull())
  expect((await idBox()).value).toBe('')
  // 로그아웃·401처럼 /login으로 바꿔 쓰면 시작 버튼이다(로그인 단계 표시가 남지 않는다).
  await act(() => router.navigate('/login', { replace: true }))
  expect(await start()).toBeTruthy()
})

test('로그인 단계에서 창을 열어도 뒤는 로그인 단계다', async () => {
  serve({ '/me': NOT_LOGGED_IN })
  open('/login')
  await userEvent.click(await start())
  await loginStep()
  await userEvent.click(screen.getByRole('button', { name: '개인정보 처리방침' }))
  expect(screen.getByRole('dialog', { name: 'Konnect팀 개인정보 처리방침' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: '이메일로 로그인', hidden: true })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: '닫기' }))
  expect(await loginStep()).toBeTruthy()
})

test('새로고침 전에 적은 로그인 단계는 버리고 시작 버튼이다', async () => {
  serve({ '/me': NOT_LOGGED_IN })
  const router = createMemoryRouter(routes, { initialEntries: [{ pathname: '/login', state: { step: 'login', load: '앞' } }] })
  render(<App router={router} />)
  expect(await start()).toBeTruthy()
})

test('약관 동의에서 새로고침한 뒤 뒤로 와도 인증된 로그인 단계를 되살린다(시안과-다른-것 27번)', async () => {
  const calls = serve({ '/me': NOT_LOGGED_IN, '/signup': { body: signup } })
  const router = createMemoryRouter(routes, { initialEntries: [{ pathname: '/login', state: { step: 'restore', load: '앞' } }, '/join'], initialIndex: 1 })
  render(<App router={router} />)
  await heading('약관에\n동의해 주세요')
  await act(() => router.navigate(-1))
  expect(await screen.findByText(OK)).toBeTruthy()
  // 창을 열고 닫아도 그 로그인 단계이고 다시 받지 않는다.
  const before = calls.filter((c) => c === '/signup').length
  await userEvent.click(screen.getByRole('button', { name: '개인정보 처리방침' }))
  expect(screen.queryByRole('button', { name: '이메일로 로그인', hidden: true })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: '닫기' }))
  expect(await screen.findByText(OK)).toBeTruthy()
  expect(calls.filter((c) => c === '/signup')).toHaveLength(before)
})

test('신분을 고르기 전에 /join에서 오면 인증된 상태를 되살려 신분만 고르면 된다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': { body: { ...signup, role: null } } })
  open('/join')
  expect(await screen.findByText(OK)).toBeTruthy()
  expect((screen.getByRole('radio', { name: /^재학생/ }) as HTMLInputElement).checked).toBe(false)
  expect((screen.getByRole('radio', { name: /^졸업생/ }) as HTMLInputElement).checked).toBe(false)
})

// MY PAGE(front.md F77·F89, 시안 v2 me): 프로필 카드 → 내 활동 → 내 정보 항목 한 화면이다. 예전 내 정보 수정(/me/profile)은 MY PAGE로 바꿔 쓴다.
// 1차 리뷰(F77): 맨 위 주소는 MY PAGE로 옮길 때 다시 돌지 않는다. 화면 전체를 MY PAGE가 새로 받은 내 정보로 그려 같은 계정이다.
test('다른 탭에서 다른 계정으로 바뀐 뒤 MY PAGE로 옮기면 카드와 항목은 새로 받은 계정이다', async () => {
  const answers: Record<string, Answer> = { '/me': { body: student }, '/programs': { body: notices }, '/programs/gain': { body: gain } }
  serve(answers)
  const router = open('/')
  await home()
  answers['/me'] = { body: { ...student, id: 99, name: '김새값', intro: '새 계정 소개' } }
  await act(() => router.navigate('/me'))
  expect(await screen.findByText('새 계정 소개')).toBeTruthy()
  expect(document.querySelector('.pc-name')!.textContent).toBe('김새값')
  expect(screen.getByRole('button', { name: /^이름/ }).querySelector('.set-val')!.textContent).toBe('김새값')
  expect(screen.queryByText('홍길동')).toBeNull()
})

test('카드를 고치는 중에 다시 받은 내 정보의 계정이 바뀌면 고치던 것을 버린다', async () => {
  const answers: Record<string, Answer> = { '/me': { body: student }, '/programs/gain': { body: gain } }
  serve(answers)
  const router = open('/me')
  await userEvent.click(await screen.findByRole('button', { name: '프로필 편집' }))
  await userEvent.type(screen.getByRole('textbox', { name: '한 줄 소개' }), ' 고치는 중')
  answers['/me'] = { body: { ...student, id: 99, name: '김새값', intro: '새 계정 소개' } }
  // 저장 뒤 다시 받기와 같은 길(refreshWith)로 다시 받는다.
  await act(() => refreshWith(() => router.revalidate()))
  expect(await screen.findByText('새 계정 소개')).toBeTruthy()
  expect(screen.queryByRole('textbox', { name: '한 줄 소개' })).toBeNull()
})

test('재학생 MY PAGE는 카드, 내 활동, 학적·성적·장학·관심, 기록, 알림, 맨 아래 줄 순서이고 사진 머리·정보 추가·프로필 묶음·참여한 활동이 없다', async () => {
  const calls = serve({ '/me': { body: student }, '/programs/gain': { body: gain } })
  open('/me')
  expect(await screen.findByText('데이터로 문제를 푸는 경영정보학도')).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'MY PAGE' })).toBeTruthy()
  const groups = screen.getAllByRole('heading', { level: 2 })
  expect(groups.map((h) => h.textContent)).toEqual(['내 활동', '학적', '성적', '장학', '관심', '기록', '알림'])
  const card = document.querySelector('.pc')!
  expect(card.compareDocumentPosition(groups[0]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(screen.getByRole('button', { name: /^내 리뷰/ })).toBeTruthy()
  expect(screen.getByRole('button', { name: /^경험 나누기/ })).toBeTruthy()
  for (const name of ['개인정보 처리방침', '약관 및 정책', '로그아웃', '탈퇴하기']) expect(screen.getByRole('button', { name })).toBeTruthy()
  expect(screen.queryByRole('button', { name: '＋ 정보 추가' })).toBeNull()
  expect(screen.queryByText('사진 바꾸기')).toBeNull()
  expect(document.querySelector('.pf-head')).toBeNull()
  expect(screen.queryByRole('heading', { name: '프로필' })).toBeNull()
  expect(screen.queryByRole('heading', { name: '참여한 활동' })).toBeNull()
  expect(calls).toEqual(expect.arrayContaining(['/me', '/programs/gain', '/me/rank-history']))
  expect(calls).not.toContain('/me/activities')
})

test('예전 내 정보 수정 주소(/me/profile)로 오면 MY PAGE로 바꿔 쓴다', async () => {
  serve({ '/me': { body: student }, '/programs/gain': { body: gain } })
  const router = open('/me/profile')
  expect(await screen.findByText('데이터로 문제를 푸는 경영정보학도')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/me')
  expect(router.state.historyAction).toBe('REPLACE')
  expect(screen.queryByRole('heading', { name: '내 정보 수정' })).toBeNull()
})

// 1차 리뷰(F89): 내 활동의 수는 화면 틀이 맨 위 주소의 계정으로 받은 값이다. MY PAGE가 새로 받은 계정과 다르면 수를 믿을 수 없어 '–'다.
test('다른 탭에서 다른 계정으로 바뀐 뒤 MY PAGE로 옮기면 내 활동의 수는 예전 계정의 값이 아니라 –다', async () => {
  const answers: Record<string, Answer> = {
    '/me': { body: student },
    '/programs/gain': { body: gain },
    '/community/summary': { body: { chat_dot: false, request_count: 0, new_request: false, waiting: 4, my_reviews: 5, activities: 0 } },
  }
  serve(answers)
  const router = open('/me')
  const mine = () => screen.getByRole('button', { name: /^내 리뷰/ }).querySelector('.set-val')!.textContent
  await waitFor(() => expect(mine()).toBe('5개'))
  answers['/me'] = { body: { ...student, id: 99, name: '김새값', intro: '새 계정 소개' } }
  answers['/community/summary'] = { status: 500, body: {} }
  await act(() => router.navigate('/share'))
  await act(() => router.navigate('/me'))
  expect(await screen.findByText('새 계정 소개')).toBeTruthy()
  expect(mine()).toBe('–')
  expect(screen.getByRole('button', { name: /^경험 나누기/ }).textContent).not.toContain('4명')
})

test('재학생 MY PAGE는 받은 건수로 내 정보 줄을 보이고, 신분을 저장하면 내 정보와 건수를 다시 받고 홈 걸러 보기를 비운다', async () => {
  const calls = serve({ '/me': { body: { ...student, student: { ...student.student, gpa: null } } }, '/programs': { body: notices }, '/programs/gain': { body: gain } })
  const router = open('/')
  await home()
  await userEvent.click(screen.getByRole('button', { name: /^장학/ }))
  await act(() => router.navigate('/me'))
  expect(await screen.findByText('입력하면 12건 판정')).toBeTruthy()
  expect(calls.filter((c) => c === '/programs/gain')).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: /^신분/ }))
  await userEvent.click(screen.getByRole('button', { name: '유학생' }))
  await userEvent.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(calls.filter((c) => c === '/programs/gain')).toHaveLength(2))
  await act(() => router.navigate('/'))
  await home()
  expect(screen.getByRole('button', { name: /^장학/ }).getAttribute('aria-pressed')).toBe('false')
})

test('졸업생 MY PAGE는 건수를 받지 않는다', async () => {
  const calls = serve({ '/me': { body: alumni } })
  open('/me')
  expect(await screen.findByText('김선배', { selector: 'b' })).toBeTruthy()
  expect(calls).not.toContain('/programs/gain')
})

test('졸업생 MY PAGE는 카드, 내 활동(내 리뷰만), 학적, 기록, 경력과 맨 아래 네 줄이고 마감 알림 줄이 없다(account 3-9절)', async () => {
  serve({ '/me': { body: alumni } })
  open('/me')
  expect(await screen.findByText('경영정보학부 15학번 · 2021년 졸업 · 졸업생')).toBeTruthy()
  expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['내 활동', '학적', '기록', '경력'])
  expect(screen.getByRole('button', { name: /^내 리뷰/ })).toBeTruthy()
  expect(screen.queryByRole('button', { name: /^경험 나누기/ })).toBeNull()
  for (const name of ['개인정보 처리방침', '약관 및 정책', '로그아웃', '탈퇴하기']) expect(screen.getByRole('button', { name })).toBeTruthy()
  expect(screen.queryByRole('switch')).toBeNull()
})

test('맨 위 주소의 내 정보가 졸업생인데 다른 탭에서 재학생으로 다시 로그인했으면 MY PAGE는 새로 받은 재학생 화면이다', async () => {
  const answers = { '/me': { body: alumni } as Answer, '/programs/gain': { body: gain } as Answer }
  serve(answers)
  const router = open('/share')
  await heading('Request')
  answers['/me'] = { body: student }
  await act(() => router.navigate('/me'))
  expect(await screen.findByRole('heading', { name: '성적', level: 2 })).toBeTruthy()
  expect(document.querySelector('.pc-name')!.textContent).toBe('홍길동')
  expect(screen.queryByText('김선배')).toBeNull()
})

test('로그인이 풀린 채 마이페이지로 옮기면 로그인이다', async () => {
  const answers = { '/me': { body: student } as Answer, '/programs': { body: notices } as Answer }
  serve(answers)
  const router = open('/')
  await home()
  answers['/me'] = NOT_LOGGED_IN
  await act(() => router.navigate('/me'))
  expect(await start()).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
})

test('마이페이지에서 로그아웃하면 내 정보를 다시 받아 시작 버튼이 보이는 스플래시이고, 뒤로 와도 마이페이지가 아니다', async () => {
  const answers = { '/me': { body: student } as Answer, '/programs/gain': { body: gain } as Answer, '/auth/logout': { body: null } as Answer }
  const calls = serve(answers)
  const router = open('/me')
  await userEvent.click(await screen.findByRole('button', { name: '로그아웃' }))
  const dialog = screen.getByRole('dialog', { name: '로그아웃할까요?' })
  answers['/me'] = NOT_LOGGED_IN
  await userEvent.click(within(dialog).getByRole('button', { name: '로그아웃' }))
  expect(await start()).toBeTruthy()
  expect(calls).toContain('/auth/logout')
  expect(calls.filter((p) => p === '/me')).toHaveLength(2)
  expect(router.state.historyAction).toBe('REPLACE')
  await act(() => router.navigate(-1))
  expect(await start()).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
})

test('로그아웃하면 이 기기의 마지막으로 연 알림함 값을 지워 다음 사람은 종 점을 처음부터 센다(F63 ②)', async () => {
  const answers = { '/me': { body: student } as Answer, '/programs/gain': { body: gain } as Answer, '/auth/logout': { body: null } as Answer, '/alerts': { body: alerts } as Answer }
  serve(answers)
  await loadAlerts()
  open('/me')
  await userEvent.click(await screen.findByRole('button', { name: '로그아웃' }))
  // 로그인돼 있는 동안은 그대로다.
  expect(await loadAlertDot()).toBe(false)
  answers['/me'] = NOT_LOGGED_IN
  await userEvent.click(within(screen.getByRole('dialog', { name: '로그아웃할까요?' })).getByRole('button', { name: '로그아웃' }))
  expect(await start()).toBeTruthy()
  expect(await loadAlertDot()).toBe(true)
})

test('마이페이지에서 탈퇴하면 그 기기의 최근 검색어를 지우고 스플래시에 탈퇴했어요다', async () => {
  localStorage.setItem('konnect:recent:7', '{"auto":true,"items":["인턴"]}')
  const answers = { '/me': { body: student } as Answer, '/programs/gain': { body: gain } as Answer, '/me/withdraw': { body: null } as Answer }
  const calls = serve(answers)
  const router = open('/me')
  await userEvent.click(await screen.findByRole('button', { name: '탈퇴하기' }))
  const dialog = screen.getByRole('dialog', { name: '탈퇴할까요?' })
  answers['/me'] = NOT_LOGGED_IN
  await userEvent.click(within(dialog).getByRole('button', { name: '탈퇴하기' }))
  expect(await start()).toBeTruthy()
  expect(calls).toContain('/me/withdraw')
  expect(screen.getByText('탈퇴했어요')).toBeTruthy()
  expect(localStorage.getItem('konnect:recent:7')).toBeNull()
  expect(router.state.historyAction).toBe('REPLACE')
})

test('탈퇴하는 동안 휴대폰 뒤로 창이 닫혀도, 끝나면 마이페이지에 남지 않고 시작 버튼이 보이는 스플래시다', async () => {
  const answers = { '/me': { body: student } as Answer, '/programs/gain': { body: gain } as Answer, '/me/withdraw': { body: null } as Answer }
  serve(answers)
  // 탈퇴 응답만 release()를 부를 때까지 늦춘다.
  const inner = globalThis.fetch
  let release!: () => void
  const held = new Promise<void>((r) => (release = r))
  vi.stubGlobal('fetch', (input: string, init?: RequestInit) =>
    input.includes('/me/withdraw') ? held.then(() => inner(input, init)) : inner(input, init),
  )
  const router = open('/me')
  await userEvent.click(await screen.findByRole('button', { name: '탈퇴하기' }))
  await userEvent.click(within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('button', { name: '탈퇴하기' }))
  await act(() => router.navigate(-1))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  answers['/me'] = NOT_LOGGED_IN
  release()
  expect(await start()).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
})

// 동문 정보 제공 다시 묻기 창(front.md F40, account 3-15절·8절, shell 4-2절)
const reask = () => screen.queryByRole('dialog', { name: /다시 동의할까요\?$/ })

test('다시 묻기가 켜진 졸업생은 탭 화면이 처음 보일 때 창이 뜨고, 답하면 내 정보를 다시 받으며 앱을 연 동안 다시 띄우지 않는다', async () => {
  const reasking = { ...alumni, alumni_share_reask: true }
  const calls = serve({
    '/me': { body: reasking },
    '/programs/1': { body: { ...programAlumni, id: 1 } },
    '/me/consents/alumni_share': { body: { ...reasking, alumni_share_reask: false } },
    '/chat': { body: chat },
  })
  // 상세는 탭 화면이 아니다.
  const router = open('/programs/1')
  await heading(programAlumni.title)
  expect(reask()).toBeNull()

  await act(() => router.navigate('/share'))
  await waitFor(() => expect(reask()).toBeTruthy())
  await userEvent.click(screen.getByRole('button', { name: '동의' }))
  await waitFor(() => expect(reask()).toBeNull())
  expect(calls.filter((c) => c === '/me')).toHaveLength(2)

  // 서버가 아직 참을 주어도(저장하지 못함) 다시 띄우지 않는다.
  await act(() => router.navigate('/chat'))
  await heading('Chat')
  expect(reask()).toBeNull()
})

test('답한 뒤 401로 로그인에 왔다가 다시 로그인하고 앞으로 가도 창을 다시 띄우지 않고 보내지 않는다', async () => {
  const reasking = { ...alumni, alumni_share_reask: true }
  const answers: Record<string, Answer> = {
    '/me': { body: reasking },
    '/me/consents/alumni_share': { body: { ...reasking, alumni_share_reask: false } },
  }
  const calls = serve(answers)
  const router = open('/share')
  await waitFor(() => expect(reask()).toBeTruthy())
  await userEvent.click(screen.getByRole('button', { name: '동의' }))
  await waitFor(() => expect(reask()).toBeNull())

  answers['/me'] = NOT_LOGGED_IN
  act(() => toastApiError(new ApiError(401, 'not_logged_in', { code: 'not_logged_in' })))
  await start()
  // 다시 로그인하면 /를 바꿔 쓴다. 앞으로 쪽에 다시 묻기 창의 기록이 남아 있다.
  answers['/me'] = { body: alumni }
  await act(() => router.navigate('/', { replace: true }))
  await heading('Board')

  await act(() => router.navigate(1))
  await waitFor(() => expect(reask()).toBeNull())
  expect(screen.getByRole('heading', { name: 'Board' })).toBeTruthy()
  expect(calls.filter((c) => c === '/me/consents/alumni_share')).toHaveLength(1)
})

test('다시 묻기가 꺼져 있으면 창이 뜨지 않는다', async () => {
  serve({ '/me': { body: alumni } })
  open('/share')
  await heading('Request')
  expect(reask()).toBeNull()
})


// 채팅 목록 주소(front.md F54, shell 3-6절·4-1절·4-4절)
test('/chat?tab=req로 열면 요청 탭이고, 탭만 바꾸면 다시 받지 않으며, 줄을 누르면 대화방을 새 기록으로 연다', async () => {
  const calls = serve({ '/me': { body: student }, '/chat': { body: chat } })
  const router = open('/chat?tab=req')
  expect(await heading('Chat')).toBeTruthy()
  expect(screen.getByRole('tab', { name: '요청 2' }).getAttribute('aria-selected')).toBe('true')
  await userEvent.click(screen.getByRole('tab', { name: '전체' }))
  expect(router.state.location.search).toBe('')
  expect(calls.filter((c) => c === '/chat')).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: /^김선배/ }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/chat/9001'))
  expect(router.state.historyAction).toBe('PUSH')
})

test('채팅 목록을 받지 못하면 그 자리에 불러오지 못했어요와 다시 시도다', async () => {
  serve({ '/me': { body: student }, '/chat': { status: 503, body: {} } })
  open('/chat')
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '다시 시도' })).toBeTruthy()
})

// 대화방 주소(front.md F55 ①, shell 3-6절·4-1절)
test('/chat/:id는 대화방과 채팅 목록을 함께 받고, 위쪽 줄은 대화방이 그리며 첫 기록의 뒤로는 채팅이다', async () => {
  const calls = serve({ '/me': { body: student }, '/chat/9001': { body: chatRoom }, '/chat': { body: chat } })
  const router = open('/chat/9001')
  expect(await heading('김선배')).toBeTruthy()
  expect(calls).toContain('/chat')
  expect(screen.getAllByRole('button', { name: '뒤로' })).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: '뒤로' }))
  expect(await heading('Chat')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/chat')
})

test('없는 대화방이면 찾을 수 없는 화면이다', async () => {
  serve({ '/me': { body: student }, '/chat': { body: chat } })
  open('/chat/1')
  expect(await heading('찾을 수 없는 화면이에요')).toBeTruthy()
})

test('대화방을 받지 못하면 그 자리에 다시 시도이고, 위쪽 줄은 화면 틀의 뒤로다', async () => {
  serve({ '/me': { body: student }, '/chat/9001': { status: 503, body: {} }, '/chat': { body: chat } })
  open('/chat/9001')
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '뒤로' })).toBeTruthy()
})

// PC에서 채팅 목록과 대화방 나란히(front.md F61, shell 3-6절). jsdom에는 matchMedia가 없어 다른 시험은 폰 폭이다.
// 돌려준 함수로 창 폭을 바꾼다.
function wide(on = true) {
  const listeners = new Set<() => void>()
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: q === '(min-width: 1024px)' && on,
    addEventListener: (_: string, f: () => void) => listeners.add(f),
    removeEventListener: (_: string, f: () => void) => listeners.delete(f),
  }))
  return (next: boolean) => {
    on = next
    for (const f of listeners) f()
  }
}
const room9004 = { ...chatRoom, id: 9004, peer: { ...chatRoom.peer, id: 1503, name: '이선배' } }
const row = (name: RegExp) => within(screen.getByRole('tabpanel')).getByRole('button', { name })

test('폭 1024px 이상이면 /chat은 목록 위의 Chat 줄과 "대화를 선택하세요"이고, 줄을 누르면 대화방을 쌓아 목록 옆에 연다', async () => {
  wide()
  const scroll = vi.fn()
  vi.stubGlobal('scrollTo', scroll)
  serve({ '/me': { body: student }, '/chat': { body: chat }, '/chat/9001': { body: chatRoom } })
  const router = open('/chat')
  expect(await heading('Chat')).toBeTruthy()
  expect(screen.getByText('대화를 선택하세요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '알림' })).toBeTruthy()
  expect(within(row(/^김선배/)).getByRole('img', { name: '안 읽은 글 1개' })).toBeTruthy()
  const tabs = screen.getByRole('tablist')
  scroll.mockClear()
  await userEvent.click(row(/^김선배/))
  expect(await heading('김선배')).toBeTruthy()
  expect(router.state.historyAction).toBe('PUSH')
  // 목록은 새로 그리지 않고 창 스크롤도 처음으로 돌리지 않는다(목록 위치가 남는다). 지금 방의 줄을 알리고, 열린 방은
  // 받은 글을 바로 읽으므로 안 읽은 수를 두지 않는다. 대화방의 뒤로는 보이지 않는다.
  expect(screen.getByRole('tablist')).toBe(tabs)
  expect(scroll).not.toHaveBeenCalled()
  expect(screen.getByRole('heading', { name: 'Chat' })).toBeTruthy()
  expect(row(/^김선배/).getAttribute('aria-current')).toBe('true')
  expect(within(row(/^김선배/)).queryByRole('img')).toBeNull()
  expect(screen.queryByRole('button', { name: '뒤로' })).toBeNull()
  expect(screen.queryByText('대화를 선택하세요')).toBeNull()
})

test('폭 1024px 이상의 대화방에서 다른 줄을 누르면 지금 기록을 바꿔 쓰고, 목록은 고른 탭 그대로다', async () => {
  wide()
  serve({ '/me': { body: student }, '/chat': { body: chat }, '/chat/9001': { body: chatRoom }, '/chat/9004': { body: room9004 } })
  const router = open('/chat/9001')
  await heading('김선배')
  await userEvent.click(screen.getByRole('tab', { name: '요청 2' }))
  const tabs = screen.getByRole('tablist')
  await userEvent.click(row(/^이선배/))
  expect(await heading('이선배')).toBeTruthy()
  expect(router.state.historyAction).toBe('REPLACE')
  expect(router.state.location.pathname).toBe('/chat/9004')
  expect(screen.getByRole('tablist')).toBe(tabs)
  expect(screen.getByRole('tab', { name: '요청 2' }).getAttribute('aria-selected')).toBe('true')
  expect(row(/^이선배/).getAttribute('aria-current')).toBe('true')
})

test('폭 1024px 이상의 대화방에서 수락하면 옆 목록을 바로 다시 받아 전체 탭에 그 방이 보인다', async () => {
  wide()
  const pending = { ...chatRoom, id: 9003, asker: false, status: 'pending' }
  const answers: Record<string, Answer> = {
    '/me': { body: student },
    '/chat': { body: chat },
    '/chat/9003': { body: pending },
    '/chat/9003/accept': { body: { ...pending, status: 'accepted' } },
  }
  const calls = serve(answers)
  open('/chat/9003')
  const accept = await screen.findByRole('button', { name: '수락' })
  const shownRows = () => within(screen.getByRole('tabpanel')).getAllByRole('button')
  // 수락 전에는 받은 요청(지금 방)이 전체 탭 둘째 줄이다. 수락 뒤 다시 받으면 그 방이 첫 줄이 된다.
  expect(shownRows()).toHaveLength(2)
  expect(shownRows()[0].getAttribute('aria-current')).toBeNull()
  answers['/chat'] = { body: { ...chat, rooms: [chat.received[0], ...chat.rooms], received: [] } }
  await userEvent.click(accept)
  await waitFor(() => expect(shownRows()[0].getAttribute('aria-current')).toBe('true'))
  expect(shownRows()).toHaveLength(2)
  expect(calls.filter((c) => c === '/chat')).toHaveLength(2)
})

test('폭 1024px 이상의 안읽음 탭에서 연 방은 안 읽은 수만 빼고 목록에 남는다', async () => {
  wide()
  serve({ '/me': { body: student }, '/chat': { body: chat }, '/chat/9001': { body: chatRoom } })
  open('/chat?tab=unread')
  await userEvent.click(await screen.findByRole('button', { name: /^김선배/ }))
  expect(await heading('김선배')).toBeTruthy()
  expect(row(/^김선배/).getAttribute('aria-current')).toBe('true')
  expect(within(row(/^김선배/)).queryByRole('img')).toBeNull()
  expect(screen.queryByText('안 읽은 글이 없어요')).toBeNull()
})

test('좁게 연 대화방을 넓히면 다시 받지 않고 목록 옆에 놓는다', async () => {
  const resize = wide(false)
  const calls = serve({ '/me': { body: student }, '/chat': { body: chat }, '/chat/9001': { body: chatRoom } })
  open('/chat/9001')
  await heading('김선배')
  expect(screen.getByRole('button', { name: '뒤로' })).toBeTruthy()
  act(() => resize(true))
  expect(await heading('Chat')).toBeTruthy()
  expect(row(/^김선배/).getAttribute('aria-current')).toBe('true')
  expect(screen.queryByRole('button', { name: '뒤로' })).toBeNull()
  expect(calls.filter((c) => c.startsWith('/chat'))).toEqual(['/chat/9001', '/chat'])
})

test('대화방끼리 옮기다 받지 못하면 실패 안내 위에 화면 틀의 뒤로가 있다', async () => {
  wide()
  serve({ '/me': { body: student }, '/chat': { body: chat }, '/chat/9001': { body: chatRoom }, '/chat/9004': { status: 503, body: {} } })
  open('/chat/9001')
  await heading('김선배')
  await userEvent.click(screen.getByRole('tab', { name: '요청 2' }))
  await userEvent.click(row(/^이선배/))
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '뒤로' })).toBeTruthy()
})

// 구글 계정 로그인이 돌려보내는 주소(결정 2026-10-25-google-error-on-splash). 로그인 단계가 아니라 스플래시에서 4초 토스트로 알린다.
test('/login?error=<코드>로 오면 스플래시이고 오류를 4초 토스트로 한 번 알리고 주소에서 지운다', async () => {
  serve({ '/me': NOT_LOGGED_IN })
  const router = open('/login?error=google_denied&until=2027-04-26')
  expect(await start()).toBeTruthy()
  expect(screen.getByRole('link', { name: '구글로 시작하기' })).toBeTruthy()
  expect(await screen.findByText('구글 로그인을 취소했어요')).toBeTruthy()
  expect(screen.queryByLabelText('구글 이메일')).toBeNull()
  // 새로고침해도 같은 오류가 또 뜨지 않게 주소에서 오류를 지운다.
  await waitFor(() => expect(router.state.location.search).toBe(''))
  // 1.8초가 지나도 남는다(4초).
  const shown = screen.getByRole('status').firstElementChild
  await new Promise((r) => setTimeout(r, 2000))
  expect(screen.getByRole('status').firstElementChild).toBe(shown)
  // 로그인 단계로 갔다가 이전으로 돌아와도 다시 알리지 않는다. 다시 알리면 같은 글이라도 새 토스트로 그려지므로 같은 요소인지 본다.
  await userEvent.click(screen.getByRole('button', { name: '이메일로 로그인' }))
  await loginStep()
  await userEvent.click(screen.getByRole('button', { name: '이전' }))
  await start()
  const now = screen.getByRole('status').firstElementChild
  expect(now === null || now === shown).toBe(true)
}, 10_000)

// 서버가 붙이는 날짜(until·open_at)가 주소에서 문구까지 이어진다. open_at의 '+'는 서버가 %2B로 인코딩해 보낸다.
test.each([
  ['terminated&until=2027-04-26', /^이용 계약이 해지되어 (2027년 )?4월 26일\(월\)까지 다시 가입할 수 없어요$/],
  ['signup_closed&open_at=2026-10-27T00:00:00%2B09:00', /^아직 가입을 받지 않아요\. (2026년 )?10월 27일\(화\)부터 가입할 수 있어요$/],
])('/login?error=%s이면 스플래시에서 날짜가 든 안내를 한다', async (query, text) => {
  serve({ '/me': NOT_LOGGED_IN })
  open(`/login?error=${query}`)
  expect(await screen.findByText(text)).toBeTruthy()
  expect(await start()).toBeTruthy()
})

test('/login?signup=1로 오면 가입 중 상태를 되살린 로그인 단계다', async () => {
  const calls = serve({ '/me': NOT_LOGGED_IN, '/signup': { body: { ...signup, role: null } } })
  open('/login?signup=1')
  expect(await screen.findByText(OK)).toBeTruthy()
  expect(calls).toContain('/signup')
  expect(screen.getAllByRole('radio')).toHaveLength(2)
})

// Board는 처음에 Konnect Board 목록을 받는다(front.md F70, v2-1106 4절).
test('졸업생 Board는 Konnect Board 목록을 받아 그린다', async () => {
  const calls = serve({ '/me': { body: alumni }, '/board': { body: boardKonnect } })
  open('/board')
  expect(await screen.findByText(boardKonnect.items[0].title)).toBeTruthy()
  expect(calls).toContain('/board')
})
