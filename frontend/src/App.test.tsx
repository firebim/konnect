import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from './api/client.ts'
import { toastApiError } from './api/errors.ts'
import App, { routes } from './App.tsx'
import alumni from './mocks/profile-alumni.json'
import student from './mocks/profile.json'
import signup from './mocks/signup.json'

// 주소 표와 들어오기 확인(front.md F7 ①, shell 4-2절). 화면이 아직 없는 주소는 빈 자리의 제목으로 본다.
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
      calls.push(path)
      const a = answers[path] ?? { status: 404, body: {} }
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

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

test('로그인한 재학생이 /를 열면 홈이다', async () => {
  serve({ '/me': { body: student } })
  open('/')
  expect(await heading('홈')).toBeTruthy()
})

test('온보딩 전이면 /로 열어도 온보딩이고, 가입 중인지 묻지 않는다', async () => {
  const calls = serve({ '/me': { body: { ...student, onboarded: false } } })
  const router = open('/')
  expect(await heading('온보딩')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/join')
  expect(calls).not.toContain('/signup')
})

test('온보딩에서 새로고침해도 온보딩이다', async () => {
  const calls = serve({ '/me': { body: { ...student, onboarded: false } } })
  open('/join')
  expect(await heading('온보딩')).toBeTruthy()
  expect(calls).toEqual(['/me'])
})

test('가입 중에 약관 동의에서 새로고침하면 약관 동의다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': { body: signup } })
  open('/join')
  expect(await heading('약관 동의')).toBeTruthy()
})

test('가입 중인데 신분을 고르기 전이면 토스트 없이 로그인이다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': { body: { ...signup, role: null } } })
  open('/join')
  expect(await heading('로그인')).toBeTruthy()
  expect(screen.queryByText('인증 시간이 지났어요. 다시 인증해 주세요')).toBeNull()
})

test('가입 중 상태가 지났으면 토스트와 로그인이다', async () => {
  serve({ '/me': NOT_LOGGED_IN, '/signup': NO_SIGNUP })
  const router = open('/join')
  expect(await heading('로그인')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
  expect(screen.getByText('인증 시간이 지났어요. 다시 인증해 주세요')).toBeTruthy()
})

test('로그인돼 있지 않으면 상세 주소로 열어도 로그인이다', async () => {
  serve({ '/me': NOT_LOGGED_IN })
  open('/programs/1')
  expect(await heading('로그인')).toBeTruthy()
})

test('로그인돼 있으면 /login은 첫 탭이고, 졸업생의 달력은 경험 나누기다', async () => {
  serve({ '/me': { body: student } })
  open('/login')
  expect(await heading('홈')).toBeTruthy()
  serve({ '/me': { body: alumni } })
  open('/calendar')
  expect(await heading('경험 나누기')).toBeTruthy()
})

test('상세 주소로 열면 상세다', async () => {
  serve({ '/me': { body: alumni } })
  open('/programs/1')
  expect(await heading('프로그램 상세')).toBeTruthy()
})

test('없는 주소는 찾을 수 없는 화면이고 홈으로는 첫 탭을 바꿔 쓴다', async () => {
  serve({ '/me': { body: alumni } })
  const router = open('/nope')
  expect(await heading('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/nope')
  await userEvent.click(screen.getByRole('button', { name: '홈으로' }))
  expect(await heading('경험 나누기')).toBeTruthy()
  expect(router.state.historyAction).toBe('REPLACE')
})

test('앱 안에서 /login으로 옮기면 내 정보를 다시 받아 같은 규칙으로 바꿔 쓴다', async () => {
  const calls = serve({ '/me': { body: student } })
  const router = open('/programs/1')
  await heading('프로그램 상세')
  await act(() => router.navigate('/login'))
  expect(await heading('홈')).toBeTruthy()
  expect(calls.filter((p) => p === '/me')).toHaveLength(2)
  expect(router.state.historyAction).toBe('REPLACE')
})

test('화면에서 누른 일의 401은 로그인으로 바꿔 쓴다', async () => {
  const answers = { '/me': { body: student } as Answer }
  serve(answers)
  const router = open('/programs/1')
  await heading('프로그램 상세')
  answers['/me'] = NOT_LOGGED_IN
  act(() => toastApiError(new ApiError(401, 'not_logged_in', { code: 'not_logged_in' })))
  expect(await heading('로그인')).toBeTruthy()
  expect(router.state.historyAction).toBe('REPLACE')
})

test('다시 받으면(revalidate) 앱의 내 정보가 새 값이다', async () => {
  const answers = { '/me': { body: student } as Answer }
  serve(answers)
  const router = open('/programs/1')
  await heading('프로그램 상세')
  answers['/me'] = { body: { ...student, name: '김새값' } }
  await act(() => router.revalidate())
  expect((router.state.loaderData.root as { name: string }).name).toBe('김새값')
})

test('앱을 열 때 내 정보를 받지 못하면 오류 내용 없이 안내와 다시 시도다', async () => {
  const answers = { '/me': { status: 500, body: {} } as Answer }
  serve(answers)
  open('/')
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(screen.queryByText(/Unexpected Application Error|API 오류/)).toBeNull()
  answers['/me'] = { body: student }
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await heading('홈')).toBeTruthy()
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
  expect(await heading('경험 나누기')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/konnect/share')
})
