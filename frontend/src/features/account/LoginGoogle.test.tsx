import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { Toaster } from '../../components/Toast.tsx'
import { Login, googleMessage } from './Login.tsx'

// 로그인 화면의 구글 계정 로그인(결정 2026-10-25-google-oauth-login, account 3-2절). 구글로 시작하기 버튼은 스플래시에 있고
// (Splash.test.tsx) 이 화면은 이메일 인증번호 쪽이다. 구글이 돌려보낸 오류의 글과 되살리기를 여기서 본다.
// 서버는 fetch를 가짜로 바꾼다. 인증번호 쪽 시험은 Login.test.tsx에 있다.

afterEach(() => {
  vi.unstubAllGlobals()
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
const SIGNUP = { sent_to: 's40corp01@corp.example.com', role: null, department: '경영정보학부', expires_at: '2026-10-26T14:30:00+09:00', google: true }

test('로그인 단계는 이메일 쪽만이다: 구글 링크는 없고 아이디 칸과 인증번호 받기가 있다', () => {
  setup()
  expect(screen.queryByRole('link', { name: '구글로 시작하기' })).toBeNull()
  expect(screen.queryByRole('link', { name: '구글로 계속하기' })).toBeNull()
  expect(screen.getByLabelText('구글 이메일')).toBeTruthy()
  expect(screen.getByRole('button', { name: '인증번호 받기' })).toBeTruthy()
})

// 구글 콜백이 돌려보낸 /login?error=<코드>(결정 기록 '콜백이 화면에 주는 약속'). 아는 코드만 골라 보여 준다.
// 이 글은 스플래시(App.tsx의 LoginSteps)가 토스트로 알린다(결정 2026-10-25-google-error-on-splash). 알리는 시험은 App.test.tsx에 있다.
test.each([
  ['google_failed', '구글 로그인에 실패했어요. 다시 시도해 주세요'],
  ['google_denied', '구글 로그인을 취소했어요'],
  ['email_unverified', '구글이 확인하지 않은 이메일이라 쓸 수 없어요. 다른 구글 계정으로 시도해 주세요'],
  ['account_mismatch', '이 이메일은 다른 구글 계정으로 가입돼 있어요. 가입한 구글 계정으로 들어와 주세요'],
  ['in_app_browser', "카카오톡 같은 앱 안에서는 구글 로그인이 안 돼요. 크롬이나 사파리로 열거나 '이메일로 로그인'을 눌러 주세요"],
  ['something_new', '로그인하지 못했어요. 다시 시도해 주세요'],
])('구글 오류 %s의 글', (code, text) => {
  expect(googleMessage({ code })).toBe(text)
})

test('가입을 아직 받지 않으면 서버가 준 열리는 날을 쓴다', () => {
  expect(googleMessage({ code: 'signup_closed', open_at: '2026-10-27T00:00:00+09:00' })).toMatch(
    /^아직 가입을 받지 않아요\. (2026년 )?10월 27일\(화\)부터 가입할 수 있어요$/,
  )
})

test('해지된 이메일이면 다시 가입할 수 있는 날까지 알린다', () => {
  expect(googleMessage({ code: 'terminated', until: '2027-04-26' })).toMatch(/^이용 계약이 해지되어 (2027년 )?4월 26일\(월\)까지 다시 가입할 수 없어요$/)
})

// 주소로 온 날짜는 모양이 맞을 때만 쓴다. 모양이 틀리면 "NaN년 …"을 보이지 않고 날짜 없는 안내로 대신한다.
test('해지 안내의 날짜가 날짜 모양이 아니면 날짜 없는 안내를 쓴다', () => {
  const text = googleMessage({ code: 'terminated', until: 'abc' })
  expect(text).toBe('로그인하지 못했어요. 다시 시도해 주세요')
  expect(text).not.toMatch(/NaN|undefined/)
})

// 없는 날(2026-99-99)은 formatDate가 다른 날로 굴려 NaN도 안 나오므로, 서버가 준 날이 아닌 값은 열리는 날 없이 옛 문구를 쓰는지 본다.
test('가입 닫힘 안내의 열리는 날이 없는 날이면 그 날을 쓰지 않고 옛 문구를 쓴다', () => {
  expect(googleMessage({ code: 'signup_closed', open_at: '2026-99-99' })).toBe('아직 가입을 받지 않아요. 10월 26일부터 가입할 수 있어요')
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
  expect(await screen.findByText('이 계정은 구글로 가입했어요. 이전 화면의 "구글로 시작하기"로 들어와 주세요')).toBeTruthy()
})

// 구글 로그인으로 처음 온 사람은 /login?signup=1로 와서 가입 중 상태를 되살린다. Gmail이 아닌 주소(학교·회사 구글 계정)는
// 아이디 칸이 아니라 주소를 그대로 보인다.
test('Gmail이 아닌 구글 계정으로 되살리면 주소와 인증됨, 신분 고르기이고 구글·인증번호 입력은 없다', async () => {
  serve({ body: SIGNUP })
  setup({ restore: true })
  expect(await screen.findByText(OK)).toBeTruthy()
  expect(screen.getByText('s40corp01@corp.example.com')).toBeTruthy()
  expect(screen.getAllByRole('radio')).toHaveLength(2)
  expect(screen.queryByLabelText('구글 이메일')).toBeNull()
  expect(screen.queryByRole('link', { name: '구글로 시작하기' })).toBeNull()
  expect(screen.getByRole('link', { name: '다른 구글 계정으로' }).getAttribute('href')).toBe('/api/auth/google')
})

// Gmail도 구글로 가입하면 인증번호를 받지 않으므로 아이디 칸·인증번호 다시 받기·빈 인증번호 칸 없이 주소를 그대로 보인다(10/26 QA).
test('Gmail 구글 계정으로 되살려도 아이디·인증번호 칸 없이 주소와 인증됨, 다른 구글 계정으로만 보인다', async () => {
  serve({ body: { ...SIGNUP, sent_to: 'Konnect.Sample01@gmail.com' } })
  setup({ restore: true })
  expect(await screen.findByText(OK)).toBeTruthy()
  expect(screen.getByText('Konnect.Sample01@gmail.com')).toBeTruthy()
  expect(screen.getAllByRole('radio')).toHaveLength(2)
  expect(screen.queryByLabelText('구글 이메일')).toBeNull()
  expect(screen.queryByLabelText('인증번호')).toBeNull()
  expect(screen.queryByRole('button', { name: /인증번호/ })).toBeNull()
  expect(screen.getByRole('link', { name: '다른 구글 계정으로' }).getAttribute('href')).toBe('/api/auth/google')
})

// 인증번호로 시작한 가입(google 거짓)은 약관에서 뒤로 와도 아이디 칸으로 되살아나 아이디를 고칠 수 있다(DIFF-217).
test('인증번호로 시작한 Gmail 가입은 아이디 칸과 인증됨으로 되살리고 구글 주소 줄은 없다', async () => {
  serve({ body: { ...SIGNUP, sent_to: 'konnect.sample01@gmail.com', google: false } })
  setup({ restore: true })
  expect(await screen.findByText(OK)).toBeTruthy()
  expect((screen.getByLabelText('구글 이메일') as HTMLInputElement).value).toBe('konnect.sample01')
  expect(screen.queryByRole('link', { name: '다른 구글 계정으로' })).toBeNull()
})

// 되살린 구글 계정은 아이디 칸이 없다. 가입 시간이 지나 처음 상태로 돌아가면 누른 '다음'이 흐려져 초점을 잃으므로
// 새로 생긴 아이디 칸으로 옮겨야 한다.
test('되살린 구글 계정의 가입 시간이 지나 다음이 실패하면 초점을 아이디 칸으로 옮긴다', async () => {
  serve({ body: SIGNUP }, { status: 401, body: { detail: { code: 'no_signup' } } })
  setup({ restore: true })
  await screen.findByText(OK)
  await userEvent.click(screen.getByRole('radio', { name: /^재학생/ }))
  await userEvent.click(screen.getByRole('button', { name: '다음' }))
  const box = await screen.findByLabelText('구글 이메일')
  await vi.waitFor(() => expect(document.activeElement).toBe(box))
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
