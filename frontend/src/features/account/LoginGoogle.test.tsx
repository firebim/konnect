import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { Toaster } from '../../components/Toast.tsx'
import { Login } from './Login.tsx'

// 로그인 화면의 구글 계정 로그인(결정 2026-10-25-google-oauth-login, account 3-2절). 인증번호 로그인은 그대로 두고
// 구글로 계속하기를 더했다. 서버는 fetch를 가짜로 바꾼다. 인증번호 쪽 시험은 Login.test.tsx에 있다.

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

type Answer = { status?: number; body: unknown }
function serve(...answers: Answer[]) {
  const fetch = vi.fn(async (_input: string, _init?: RequestInit) => {
    const a = answers.shift() ?? { body: {} }
    return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

function setup(props: Partial<ComponentProps<typeof Login>> = {}) {
  const onBack = vi.fn()
  const onNext = vi.fn()
  const router = createMemoryRouter([{ path: '/', element: <Login onBack={onBack} onNext={onNext} {...props} /> }])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { onBack, onNext }
}

const OK = '✓ 인증되었습니다.'
const googleLink = () => screen.getByRole('link', { name: '구글로 계속하기' })
const SIGNUP = { sent_to: 's40.hong@kookmin.ac.kr', role: null, department: '경영정보학부', expires_at: '2026-10-26T14:30:00+09:00' }

test('로그인 단계에 구글로 계속하기 링크가 있고 이메일 아이디 칸도 그대로 있다', () => {
  setup()
  expect(googleLink().getAttribute('href')).toBe('/api/auth/google')
  expect(screen.getByLabelText('구글 이메일')).toBeTruthy()
  expect(screen.getByRole('button', { name: '인증번호 받기' })).toBeTruthy()
})

test('교수님 서버처럼 주소 앞부분이 있으면 링크에도 붙는다', () => {
  vi.stubEnv('BASE_URL', '/konnect/')
  setup()
  expect(googleLink().getAttribute('href')).toBe('/konnect/api/auth/google')
})

// 구글 콜백이 돌려보낸 /login?error=<코드>(결정 기록 '콜백이 화면에 주는 약속'). 아는 코드만 골라 보여 준다.
test.each([
  ['google_failed', '구글 로그인에 실패했어요. 다시 시도해 주세요'],
  ['google_denied', '구글 로그인을 취소했어요'],
  ['email_unverified', '구글이 확인하지 않은 이메일이라 쓸 수 없어요. 다른 구글 계정으로 시도해 주세요'],
  ['account_mismatch', '이 이메일은 다른 구글 계정으로 가입돼 있어요. 가입한 구글 계정으로 들어와 주세요'],
  ['in_app_browser', '카카오톡 같은 앱 안에서는 구글 로그인이 안 돼요. 크롬이나 사파리로 열거나 아래에서 인증번호로 시작해 주세요'],
  ['something_new', '로그인하지 못했어요. 다시 시도해 주세요'],
])('구글 오류 %s는 토스트다', async (code, text) => {
  setup({ googleError: { code } })
  expect(await screen.findByText(text)).toBeTruthy()
})

test('가입을 아직 받지 않으면 서버가 준 열리는 날을 쓴다', async () => {
  setup({ googleError: { code: 'signup_closed', open_at: '2026-10-27T00:00:00+09:00' } })
  expect(await screen.findByText(/^아직 가입을 받지 않아요\. (2026년 )?10월 27일\(화\)부터 가입할 수 있어요$/)).toBeTruthy()
})

test('해지된 이메일이면 다시 가입할 수 있는 날까지 알린다', async () => {
  setup({ googleError: { code: 'terminated', until: '2027-04-26' } })
  expect(await screen.findByText(/^이용 계약이 해지되어 (2027년 )?4월 26일\(월\)까지 다시 가입할 수 없어요$/)).toBeTruthy()
})

test('인증번호 받기가 가입 닫힘이면 서버가 준 열리는 날을 쓴다', async () => {
  serve({ status: 403, body: { detail: { code: 'signup_closed', open_at: '2026-10-27T00:00:00+09:00' } } })
  setup()
  await userEvent.type(screen.getByLabelText('구글 이메일'), 'konnect.sample01')
  await userEvent.click(screen.getByRole('button', { name: '인증번호 받기' }))
  expect(await screen.findByText(/^아직 가입을 받지 않아요\. (2026년 )?10월 27일\(화\)부터 가입할 수 있어요$/)).toBeTruthy()
})

test('구글로 가입한 계정이 인증번호로 들어오면 구글로 들어오라고 알린다', async () => {
  serve({ body: { sent_to: 'konnect.sample01@gmail.com', expires_at: '2026-10-26T14:30:00+09:00', resend_at: '2026-10-26T14:21:00+09:00' } }, {
    status: 403,
    body: { detail: { code: 'use_google' } },
  })
  setup()
  await userEvent.type(screen.getByLabelText('구글 이메일'), 'konnect.sample01{Enter}')
  await userEvent.type(await screen.findByLabelText('인증번호'), '482913')
  expect(await screen.findByText('이 계정은 구글로 가입했어요. 위의 "구글로 계속하기"로 들어와 주세요')).toBeTruthy()
})

// 구글 로그인으로 처음 온 사람은 /login?signup=1로 와서 가입 중 상태를 되살린다. Gmail이 아닌 주소(학교·회사 구글 계정)는
// 아이디 칸이 아니라 주소를 그대로 보인다.
test('Gmail이 아닌 구글 계정으로 되살리면 주소와 인증됨, 신분 고르기이고 구글·인증번호 입력은 없다', async () => {
  serve({ body: SIGNUP })
  setup({ restore: true })
  expect(await screen.findByText(OK)).toBeTruthy()
  expect(screen.getByText('s40.hong@kookmin.ac.kr')).toBeTruthy()
  expect(screen.getAllByRole('radio')).toHaveLength(2)
  expect(screen.queryByLabelText('구글 이메일')).toBeNull()
  expect(screen.queryByRole('link', { name: '구글로 계속하기' })).toBeNull()
  expect(screen.getByRole('link', { name: '다른 구글 계정으로' }).getAttribute('href')).toBe('/api/auth/google')
})

test('되살린 구글 계정은 신분을 골라야 다음이 켜지고, 다음은 신분을 저장해 약관 동의로 넘긴다', async () => {
  const saved = { ...SIGNUP, role: 'student' }
  const fetch = serve({ body: SIGNUP }, { body: saved })
  const { onNext } = setup({ restore: true })
  await screen.findByText(OK)
  const next = screen.getByRole('button', { name: '다음' })
  expect(next.hasAttribute('disabled')).toBe(true)
  await userEvent.click(screen.getByRole('radio', { name: /^재학생/ }))
  await userEvent.click(next)
  const [url, init] = fetch.mock.calls[1]
  expect([url, init?.method, JSON.parse(String(init?.body))]).toEqual(['/api/signup', 'PUT', { role: 'student' }])
  await vi.waitFor(() => expect(onNext).toHaveBeenCalledWith(saved))
})
