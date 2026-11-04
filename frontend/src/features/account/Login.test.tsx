import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, onTestFinished, test, vi } from 'vitest'
import { toast, Toaster } from '../../components/Toast.tsx'
import { checkEmailId, Login } from './Login.tsx'

// 로그인: 아이디와 인증번호 받기(front.md F26, account 3-2절·6-2절). 서버는 fetch를 가짜로 바꾼다.

afterEach(() => {
  vi.unstubAllGlobals()
})

test.each([
  ['Konnect.Sample01@gmail.com', 'Konnect.Sample01'],
  ['a@GMAIL.COM', 'a'],
  [' a ', 'a'],
  ['a+b.c_d-e', 'a+b.c_d-e'],
  ['a'.repeat(64), 'a'.repeat(64)],
])('아이디 검사: %j는 아이디 %j만 남긴다', (text, id) => {
  expect(checkEmailId(text)).toEqual({ id, error: null })
})

// 1단계('@gmail.com' 떼기)는 검사에 걸려도 한다(3-2절).
test('아이디 검사: 검사에 걸려도 붙여 넣은 @gmail.com은 뗀다', () => {
  expect(checkEmailId('a b@gmail.com')).toEqual({ id: 'a b', error: 'email_has_at' })
})

const ch = String.fromCharCode
// 3-2절의 순서대로 먼저 맞는 것 하나다.
test.each([
  ['a\tb', 'email_has_at'],
  [`a${ch(0x3000)}b`, 'email_has_at'], // 전각 빈칸
  [`${ch(0xff41)}${ch(0xff42)}`, 'email_invalid'], // 전각 ab
  ['a@kookmin.ac.kr', 'email_kookmin'],
  ['@kookmin.ac.kr', 'email_kookmin'], // 빈 값보다 먼저
  ['a b@KOOKMIN.AC.KR', 'email_kookmin'], // 빈칸보다 먼저
  ['', 'email_empty'],
  ['   ', 'email_empty'],
  ['@gmail.com', 'email_empty'],
  ['a@b.com', 'email_has_at'],
  ['a b', 'email_has_at'],
  ['a b!', 'email_has_at'], // 쓸 수 없는 글자보다 먼저
  ['홍길동', 'email_invalid'],
  ['a_b', 'email_invalid'],
  ['a+b+c', 'email_invalid'],
  ['+abc', 'email_invalid'],
  ['.ab', 'email_invalid'],
  ['a..b', 'email_invalid'],
  ['a'.repeat(65), 'email_invalid'],
])('아이디 검사: %j는 %s', (text, error) => {
  expect(checkEmailId(text).error).toBe(error)
})

const SENT = { sent_to: 'konnect.sample01@gmail.com', expires_at: '2026-10-26T14:30:00+09:00', resend_at: '2026-10-26T14:21:00+09:00' }

// 가짜 서버. 부를 때마다 answers의 앞에서 하나씩 꺼내 준다. 함수면 부를 때 응답을 만든다(잠금이 풀리는 시각, 늦게 오는 응답).
type Answer = { status?: number; body: unknown }
function serve(...answers: (Answer | (() => Answer | Promise<Answer>))[]) {
  const fetch = vi.fn(async (_input: string, _init?: RequestInit) => {
    const next = answers.shift() ?? { body: SENT }
    const a = await (typeof next === 'function' ? next() : next)
    return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

function setup() {
  const onBack = vi.fn()
  const router = createMemoryRouter([{ path: '/', element: <Login onBack={onBack} /> }])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return onBack
}

const idBox = () => screen.getByLabelText('구글 이메일')
const sendBtn = () => screen.getByRole('button', { name: '인증번호 받기' })
const resendBtn = () => screen.getByRole('button', { name: '인증번호 다시 받기' })
const LOCKED = '인증번호를 5번 틀려서 10분 뒤에 다시 할 수 있어요'

test('처음에는 제목, 아이디 칸, 흐린 다음, 처리방침이고 인증번호 칸이 없다', () => {
  setup()
  expect(screen.getByRole('heading', { name: '구글 이메일로\n시작해요' })).toBeTruthy()
  expect(screen.getByText('@gmail.com')).toBeTruthy()
  expect(idBox().getAttribute('placeholder')).toBe('아이디')
  expect(screen.getByRole('button', { name: '다음' }).hasAttribute('disabled')).toBe(true)
  expect(screen.queryByLabelText('인증번호')).toBeNull()
})

test('인증번호 받기를 누르면 아이디를 보내고, 성공하면 토스트와 인증번호 칸에 초점, 안내, 다시 받기다', async () => {
  const fetch = serve()
  setup()
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  const [url, init] = fetch.mock.calls[0]
  expect(url).toBe('/api/auth/code')
  expect(init?.method).toBe('POST')
  expect(JSON.parse(String(init?.body))).toEqual({ email_id: 'konnect.sample01' })
  expect(await screen.findByText('인증번호를 보냈어요')).toBeTruthy()
  const code = screen.getByLabelText('인증번호')
  expect(document.activeElement).toBe(code)
  expect(code.getAttribute('inputmode')).toBe('numeric')
  expect(code.getAttribute('autocomplete')).toBe('one-time-code')
  expect(code.getAttribute('placeholder')).toBe('6자리 숫자')
  expect(screen.getByText('konnect.sample01@gmail.com(으)로 보냈어요. 메일이 안 보이면 스팸함도 확인해 주세요')).toBeTruthy()
  expect(resendBtn()).toBeTruthy()
  expect(screen.queryByRole('button', { name: '인증번호 받기' })).toBeNull()
})

test('아이디 칸에서 Enter를 눌러도 보내고, 붙여 넣은 주소는 아이디만 남긴다', async () => {
  const fetch = serve()
  setup()
  await userEvent.type(idBox(), 'Konnect.Sample01@gmail.com{Enter}')
  expect(JSON.parse(String(fetch.mock.calls[0][1]?.body))).toEqual({ email_id: 'Konnect.Sample01' })
  expect((idBox() as HTMLInputElement).value).toBe('Konnect.Sample01')
  expect(await screen.findByLabelText('인증번호')).toBeTruthy()
})

test('검사에 걸리면 보내지 않고 토스트다', async () => {
  const fetch = serve()
  setup()
  await userEvent.type(idBox(), 'kim@kookmin.ac.kr')
  await userEvent.click(sendBtn())
  expect(screen.getByText('국민대학교 메일 대신 구글 이메일 아이디를 적어 주세요')).toBeTruthy()
  await userEvent.clear(idBox())
  await userEvent.click(sendBtn())
  expect(screen.getByText('구글 이메일 아이디를 적어 주세요')).toBeTruthy()
  await userEvent.type(idBox(), 'a b@gmail.com')
  await userEvent.click(sendBtn())
  expect(screen.getByText('@ 앞의 아이디만 적어 주세요')).toBeTruthy()
  expect((idBox() as HTMLInputElement).value).toBe('a b')
  expect(fetch).not.toHaveBeenCalled()
  expect(document.activeElement).toBe(idBox())
})

test('보낸 뒤 아이디를 고치면 인증번호 칸이 닫히고, 보낸 아이디로 되돌리면 다시 보인다', async () => {
  serve()
  setup()
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  await screen.findByLabelText('인증번호')
  await userEvent.type(idBox(), 'x')
  expect(screen.queryByLabelText('인증번호')).toBeNull()
  expect(sendBtn()).toBeTruthy()
  await userEvent.type(idBox(), '{Backspace}')
  expect(screen.getByLabelText('인증번호')).toBeTruthy()
  expect(resendBtn()).toBeTruthy()
  // 같은 메일함이면(대소문자·점을 정리해 같은 주소, 4-1절) 칸은 그대로다.
  await userEvent.clear(idBox())
  await userEvent.type(idBox(), 'KonnectSample01')
  expect(screen.getByLabelText('인증번호')).toBeTruthy()
  // 검사에 걸리는 값은 정리하면 같아 보여도 같은 아이디가 아니다.
  await userEvent.type(idBox(), '.')
  expect(screen.queryByLabelText('인증번호')).toBeNull()
})

test('보내는 동안 아이디를 고치면 응답이 와도 인증번호 칸을 열지 않는다', async () => {
  let release = () => {}
  serve(() => new Promise<Answer>((r) => (release = () => r({ body: SENT }))))
  setup()
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  await userEvent.type(idBox(), 'x')
  await act(async () => release())
  expect(await screen.findByText('인증번호를 보냈어요')).toBeTruthy()
  expect(screen.queryByLabelText('인증번호')).toBeNull()
})

test('다시 받으면 넣던 인증번호를 지운다', async () => {
  serve()
  setup()
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  await userEvent.type(await screen.findByLabelText('인증번호'), '12')
  await userEvent.click(resendBtn())
  await waitFor(() => expect((screen.getByLabelText('인증번호') as HTMLInputElement).value).toBe(''))
  expect(document.activeElement).toBe(screen.getByLabelText('인증번호'))
})

test.each([
  [400, 'email_invalid', '구글 이메일 아이디를 확인해 주세요'],
  [403, 'signup_closed', '아직 가입을 받지 않아요. 10월 26일부터 가입할 수 있어요'],
  [429, 'too_soon', '잠시 뒤에 다시 받아 주세요'],
  [502, 'mail_failed', '메일을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요'],
  [500, '', '연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요'],
])('보내기가 %i %s면 토스트이고 인증번호 칸은 열리지 않는다', async (status, code, text) => {
  serve({ status, body: { detail: code ? { code } : null } })
  setup()
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  expect(await screen.findByText(text)).toBeTruthy()
  expect(screen.queryByLabelText('인증번호')).toBeNull()
})

// 0.5초 뒤에 풀리는 잠금
const lockedFor = () => ({ status: 429, body: { detail: { code: 'locked', until: new Date(Date.now() + 500).toISOString() } } })

// 칸과 이어진 안내(aria-describedby)
const msgOf = (box: HTMLElement) => document.getElementById(box.getAttribute('aria-describedby') ?? '')
const dimmed = (button: HTMLElement) => button.getAttribute('aria-disabled') === 'true'

// 잠금 안내는 화면 읽기 프로그램이 읽도록 늘 그려 둔 알림 칸에 쓰고, 누른 버튼은 초점을 잃지 않게 aria-disabled로 흐린다.
test('처음 받을 때 잠겨 있으면 아이디 칸 아래 안내이고, 풀리는 시각까지 받기를 흐린다', async () => {
  const fetch = serve(lockedFor)
  setup()
  expect(msgOf(idBox())?.getAttribute('role')).toBe('status')
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  expect(await screen.findByText(LOCKED)).toBe(msgOf(idBox()))
  expect(dimmed(sendBtn())).toBe(true)
  expect(document.activeElement).toBe(sendBtn())
  await userEvent.click(sendBtn())
  expect(fetch).toHaveBeenCalledOnce()
  await waitFor(() => expect(dimmed(sendBtn())).toBe(false), { timeout: 2000 })
  expect(screen.queryByText(LOCKED)).toBeNull()
})

test('다시 받을 때 잠겨 있으면 인증번호 칸 아래 안내이고, 풀리는 시각까지 칸과 다시 받기를 흐린다', async () => {
  serve({ body: SENT }, lockedFor)
  setup()
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  await userEvent.click(await screen.findByRole('button', { name: '인증번호 다시 받기' }))
  const code = screen.getByLabelText('인증번호')
  // 보냈다는 안내 자리(알림 칸)에 잠금 안내다.
  await waitFor(() => expect(msgOf(code)?.textContent).toBe(LOCKED))
  expect(msgOf(code)?.getAttribute('role')).toBe('status')
  expect(code.hasAttribute('disabled')).toBe(true)
  expect(dimmed(resendBtn())).toBe(true)
  expect(document.activeElement).toBe(resendBtn())
  await waitFor(() => expect(dimmed(resendBtn())).toBe(false), { timeout: 2000 })
  expect(screen.getByLabelText('인증번호').hasAttribute('disabled')).toBe(false)
  expect(msgOf(screen.getByLabelText('인증번호'))?.textContent).toMatch(/\(으\)로 보냈어요/)
})

// 잠금은 그 이메일의 것이다(4-2절).
test('잠긴 뒤 아이디를 다른 주소로 고치면 받을 수 있고, 같은 아이디로 되돌리면 다시 흐리다', async () => {
  serve({ status: 429, body: { detail: { code: 'locked', until: new Date(Date.now() + 600_000).toISOString() } } })
  setup()
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  await screen.findByText(LOCKED)
  await userEvent.type(idBox(), 'x')
  expect(dimmed(sendBtn())).toBe(false)
  expect(screen.queryByText(LOCKED)).toBeNull()
  await userEvent.type(idBox(), '{Backspace}')
  expect(dimmed(sendBtn())).toBe(true)
  expect(screen.getByText(LOCKED)).toBeTruthy()
  // 같은 메일함을 다르게 적어도(대소문자·점·'+' 뒤) 같은 잠금이다(4-1절).
  await userEvent.clear(idBox())
  await userEvent.type(idBox(), 'Konnect.Sample01+x')
  expect(dimmed(sendBtn())).toBe(true)
})

test('보내는 동안 화면을 떠나면 실패해도 토스트를 띄우지 않는다', async () => {
  let release = () => {}
  serve(() => new Promise<Answer>((r) => (release = () => r({ status: 502, body: { detail: { code: 'mail_failed' } } }))))
  const { unmount } = render(<RouterProvider router={createMemoryRouter([{ path: '/', element: <Login onBack={vi.fn()} /> }])} />)
  render(<Toaster />)
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  // 앞 시험의 토스트가 남아 있지 않게 표시 토스트로 바꿔 두고, 새 토스트가 그것을 바꾸지 않는지 본다.
  act(() => toast('표시'))
  unmount()
  await act(async () => {
    release()
    await new Promise((r) => setTimeout(r, 50))
  })
  expect(screen.getByText('표시')).toBeTruthy()
})

// 인증과 재학생·졸업생 고르기(front.md F27, account 3-2절·6-3절·6-4절)

const NEW: Answer = { body: { result: 'new' } }
const SIGNUP = { sent_to: 'konnect.sample01@gmail.com', role: 'alumni', department: '경영정보학부', expires_at: '2026-10-26T14:52:00+09:00' }
const NO_SIGNUP: Answer = { status: 401, body: { detail: { code: 'no_signup' } } }
const OK = '✓ 인증되었습니다.'
const EXPIRED = '인증 시간이 지났어요. 다시 인증해 주세요'

function setupVerify(restore = false) {
  const onLoggedIn = vi.fn()
  const onNext = vi.fn()
  const element = <Login onBack={vi.fn()} onLoggedIn={onLoggedIn} onNext={onNext} restore={restore} />
  render(
    <>
      <RouterProvider router={createMemoryRouter([{ path: '/', element }])} />
      <Toaster />
    </>,
  )
  return { onLoggedIn, onNext }
}

const codeBox = () => screen.getByLabelText('인증번호') as HTMLInputElement
const nextBtn = () => screen.getByRole('button', { name: '다음' })
const student = () => screen.getByRole('radio', { name: /^재학생/ }) as HTMLInputElement
const alumni = () => screen.getByRole('radio', { name: /^졸업생/ }) as HTMLInputElement

// 인증번호를 받아 칸을 연다.
async function sendCode() {
  await userEvent.type(idBox(), 'konnect.sample01')
  await userEvent.click(sendBtn())
  await screen.findByLabelText('인증번호')
}

const bodyOf = (fetch: ReturnType<typeof serve>, i: number) => JSON.parse(String(fetch.mock.calls[i][1]?.body))

test('6자리를 다 넣으면 바로 확인하고, 맞으면 초록 안내와 고칠 수 없는 칸, 아무것도 고르지 않은 고르기다', async () => {
  const fetch = serve({ body: SENT }, NEW)
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '48291')
  expect(fetch).toHaveBeenCalledOnce()
  await userEvent.type(codeBox(), '3')
  expect(fetch.mock.calls[1][0]).toBe('/api/auth/verify')
  expect(fetch.mock.calls[1][1]?.method).toBe('POST')
  expect(bodyOf(fetch, 1)).toEqual({ email_id: 'konnect.sample01', code: '482913' })
  expect(await screen.findByText(OK)).toBe(msgOf(codeBox()))
  expect(codeBox().readOnly).toBe(true)
  await userEvent.type(codeBox(), '1')
  expect(codeBox().value).toBe('482913')
  expect(screen.getByRole('radiogroup', { name: '재학생·졸업생' })).toBeTruthy()
  expect(student().checked).toBe(false)
  expect(alumni().checked).toBe(false)
  expect(screen.getByText('휴학생·졸업예정자도 재학생이에요')).toBeTruthy()
  // 졸업생 설명은 v2에서 지웠다(v2-1106.md F66)
  expect(alumni().closest('label')!.querySelector('small')).toBeNull()
  expect(nextBtn().hasAttribute('disabled')).toBe(true)
  await userEvent.click(alumni())
  expect(nextBtn().hasAttribute('disabled')).toBe(false)
})

test('인증번호 칸은 숫자만 받고, Enter면 6자리가 아니어도 확인한다', async () => {
  const fetch = serve({ body: SENT }, { status: 422, body: { detail: [] } })
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '1a2-3{Enter}')
  expect(codeBox().value).toBe('123')
  expect(bodyOf(fetch, 1)).toEqual({ email_id: 'konnect.sample01', code: '123' })
  expect(await screen.findByText('입력한 값을 확인해 주세요')).toBeTruthy()
})

test('붙여 넣은 번호는 빈칸을 빼고 확인하고, 6자리 뒤에 친 글자는 받지 않는다', async () => {
  const fetch = serve({ body: SENT }, { status: 400, body: { detail: { code: 'code_mismatch', wrong_count: 1 } } })
  setupVerify()
  await sendCode()
  await userEvent.click(codeBox())
  await userEvent.paste(' 482 913')
  expect(bodyOf(fetch, 1)).toEqual({ email_id: 'konnect.sample01', code: '482913' })
  await screen.findByText('✕ 인증번호를 확인해주세요.')
  // 틀린 번호 끝에 친 숫자·빈칸은 받지 않아 같은 번호를 다시 확인하지 않는다(5번 틀리면 잠긴다).
  await userEvent.type(codeBox(), '7 ', { initialSelectionStart: 6, initialSelectionEnd: 6 })
  expect(codeBox().value).toBe('482913')
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('이미 가입한 이메일이면 고르기 없이 onLoggedIn이다', async () => {
  serve({ body: SENT }, { body: { result: 'member', role: 'student', onboarded: false } })
  const { onLoggedIn } = setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await waitFor(() => expect(onLoggedIn).toHaveBeenCalledOnce())
  expect(screen.queryByRole('radiogroup')).toBeNull()
})

test('틀리면 빨간 안내이고 칸의 글자를 골라 둔 채 초점을 두며, 다시 고치기 시작하면 안내를 지운다', async () => {
  serve({ body: SENT }, { status: 400, body: { detail: { code: 'code_mismatch', wrong_count: 1 } } })
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '000000')
  expect(await screen.findByText('✕ 인증번호를 확인해주세요.')).toBe(msgOf(codeBox()))
  expect(document.activeElement).toBe(codeBox())
  expect([codeBox().selectionStart, codeBox().selectionEnd]).toEqual([0, 6])
  expect(screen.queryByRole('radiogroup')).toBeNull()
  // 골라 둔 글자 위에 바로 친다(type은 먼저 눌러 고른 것을 푼다).
  await userEvent.keyboard('1')
  expect(codeBox().value).toBe('1')
  expect(screen.queryByText('✕ 인증번호를 확인해주세요.')).toBeNull()
})

test.each([
  [400, { code: 'code_expired' }, '인증번호가 만료됐어요. 다시 받아 주세요'],
  // 날짜는 앱의 날짜 글(formatDate)이라 요일이 붙고, 올해가 아니면 연도도 붙는다.
  [403, { code: 'terminated', until: '2027-04-29' }, /^이용 계약이 해지되어 (2027년 )?4월 29일\(목\)까지 다시 가입할 수 없어요$/],
])('확인이 %i %j면 칸 아래 안내이고 고르기를 열지 않으며 다음은 흐리다', async (status, detail, text) => {
  serve({ body: SENT }, { status, body: { detail } })
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  expect(await screen.findByText(text)).toBe(msgOf(codeBox()))
  expect(screen.queryByRole('radiogroup')).toBeNull()
  expect(nextBtn().hasAttribute('disabled')).toBe(true)
})

test.each([
  [403, 'signup_closed', '아직 가입을 받지 않아요. 10월 26일부터 가입할 수 있어요'],
  [500, '', '연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요'],
])('확인이 %i %s면 토스트다', async (status, code, text) => {
  serve({ body: SENT }, { status, body: { detail: code ? { code } : null } })
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  expect(await screen.findByText(text)).toBeTruthy()
  expect(screen.queryByText(OK)).toBeNull()
})

// 칸의 disabled는 그 칸에 있던 초점을 잃게 하므로 초점을 흐린 '인증번호 다시 받기'로 옮긴다(front.md F26 'F27에 넘길 것').
test('확인하다 잠기면 칸 아래 잠금 안내, 칸과 다시 받기를 흐리고 초점은 다시 받기다', async () => {
  serve({ body: SENT }, lockedFor)
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '000000')
  await waitFor(() => expect(msgOf(codeBox())?.textContent).toBe(LOCKED))
  expect(codeBox().disabled).toBe(true)
  expect(dimmed(resendBtn())).toBe(true)
  expect(document.activeElement).toBe(resendBtn())
  await waitFor(() => expect(codeBox().disabled).toBe(false), { timeout: 2000 })
})

test('인증된 뒤 아이디를 고치면 인증 결과와 고르기를 닫고, 되돌려 적어도 다시 받아야 한다', async () => {
  serve({ body: SENT }, NEW)
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await userEvent.click(await screen.findByRole('radio', { name: /^재학생/ }))
  await userEvent.type(idBox(), 'x')
  expect(screen.queryByText(OK)).toBeNull()
  expect(screen.queryByRole('radiogroup')).toBeNull()
  expect(screen.queryByLabelText('인증번호')).toBeNull()
  await userEvent.type(idBox(), '{Backspace}')
  expect(screen.queryByLabelText('인증번호')).toBeNull()
  expect(sendBtn()).toBeTruthy()
  expect(nextBtn().hasAttribute('disabled')).toBe(true)
})

test('인증된 뒤 다시 받으면 인증 결과와 고르기를 지운다', async () => {
  serve({ body: SENT }, NEW, { body: SENT })
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await userEvent.click(await screen.findByRole('radio', { name: /^졸업생/ }))
  await userEvent.click(resendBtn())
  await waitFor(() => expect(codeBox().value).toBe(''))
  expect(codeBox().readOnly).toBe(false)
  expect(screen.queryByText(OK)).toBeNull()
  expect(screen.queryByRole('radiogroup')).toBeNull()
})

test('다음은 고른 신분을 PUT /api/signup으로 보내고 onNext다', async () => {
  const fetch = serve({ body: SENT }, NEW, { body: SIGNUP })
  const { onNext } = setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await userEvent.click(await screen.findByRole('radio', { name: /^졸업생/ }))
  await userEvent.click(nextBtn())
  expect(fetch.mock.calls[2][0]).toBe('/api/signup')
  expect(fetch.mock.calls[2][1]?.method).toBe('PUT')
  expect(bodyOf(fetch, 2)).toEqual({ role: 'alumni' })
  await waitFor(() => expect(onNext).toHaveBeenCalledOnce())
})

test('다음이 401 no_signup이면 처음 상태와 토스트다', async () => {
  serve({ body: SENT }, NEW, NO_SIGNUP)
  const { onNext } = setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await userEvent.click(await screen.findByRole('radio', { name: /^재학생/ }))
  await userEvent.click(nextBtn())
  expect(await screen.findByText(EXPIRED)).toBeTruthy()
  expect((idBox() as HTMLInputElement).value).toBe('')
  expect(screen.queryByLabelText('인증번호')).toBeNull()
  expect(nextBtn().hasAttribute('disabled')).toBe(true)
  expect(document.activeElement).toBe(idBox())
  expect(onNext).not.toHaveBeenCalled()
})

test('다음이 400 bad_role이면 토스트이고 그대로다', async () => {
  serve({ body: SENT }, NEW, { status: 400, body: { detail: { code: 'bad_role' } } })
  const { onNext } = setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await userEvent.click(await screen.findByRole('radio', { name: /^재학생/ }))
  await userEvent.click(nextBtn())
  expect(await screen.findByText('입력한 값을 확인해 주세요')).toBeTruthy()
  expect(screen.getByText(OK)).toBeTruthy()
  expect(onNext).not.toHaveBeenCalled()
})

test('되살리기면 GET /api/signup으로 아이디, 인증됨, 고른 신분을 보이고 다음이 켜진다', async () => {
  const fetch = serve({ body: SIGNUP })
  setupVerify(true)
  expect(await screen.findByText(OK)).toBeTruthy()
  expect(fetch.mock.calls[0][0]).toBe('/api/signup')
  expect(fetch.mock.calls[0][1]?.method).toBe('GET')
  expect((idBox() as HTMLInputElement).value).toBe('konnect.sample01')
  expect(codeBox().readOnly).toBe(true)
  expect(alumni().checked).toBe(true)
  expect(nextBtn().hasAttribute('disabled')).toBe(false)
  // 되살린 뒤에도 아이디를 고치면 다시 인증한다(DIFF-217).
  await userEvent.type(idBox(), 'x')
  expect(screen.queryByText(OK)).toBeNull()
  expect(nextBtn().hasAttribute('disabled')).toBe(true)
})

test('되살리기가 401 no_signup이면 처음 상태와 토스트다', async () => {
  serve(NO_SIGNUP)
  setupVerify(true)
  expect(await screen.findByText(EXPIRED)).toBeTruthy()
  expect((idBox() as HTMLInputElement).value).toBe('')
  expect(screen.queryByLabelText('인증번호')).toBeNull()
})

test('되살리기가 아니면 GET /api/signup을 부르지 않는다', async () => {
  const fetch = serve()
  setupVerify()
  await act(() => new Promise((r) => setTimeout(r, 50)))
  expect(fetch).not.toHaveBeenCalled()
})

test('열린 뒤 되살리기로 바뀌어도 GET /api/signup을 부르지 않는다(다음을 누르고 약관 동의를 받는 동안)', async () => {
  const fetch = serve()
  let setRestore = (_: boolean) => {}
  function Steps() {
    const [restore, set] = useState(false)
    setRestore = set
    return <Login onBack={vi.fn()} restore={restore} />
  }
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: <Steps /> }])} />)
  await screen.findByLabelText('구글 이메일')
  act(() => setRestore(true))
  await act(() => new Promise((r) => setTimeout(r, 50)))
  expect(fetch).not.toHaveBeenCalled()
})

test('되살리기가 서버 오류면 토스트 없이 그 자리에 안내와 다시 시도이고, 다시 시도하면 다시 받는다(shell 4-5절)', async () => {
  const fetch = serve({ status: 500, body: {} }, { body: SIGNUP })
  setupVerify(true)
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(screen.queryByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeNull()
  // 누른 '다시 시도'가 사라지므로 초점은 화면 자리다(ScreenError와 같다).
  const place = document.body.appendChild(Object.assign(document.createElement('div'), { id: 'screen', tabIndex: -1 }))
  onTestFinished(() => place.remove())
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(document.activeElement).toBe(place)
  expect(await screen.findByText(OK)).toBeTruthy()
  expect(fetch.mock.calls[1][0]).toBe('/api/signup')
})

test('맞으면 고르기가 보이게 스크롤한다(시안 konnect_ui.html:2501)', async () => {
  const scroll = vi.fn()
  Element.prototype.scrollIntoView = scroll
  onTestFinished(() => {
    delete (Element.prototype as Partial<Element>).scrollIntoView
  })
  serve({ body: SENT }, NEW)
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await screen.findByText(OK)
  expect(scroll).toHaveBeenCalledExactlyOnceWith({ block: 'nearest', behavior: 'smooth' })
  expect(scroll.mock.contexts[0]).toBe(screen.getByRole('radiogroup', { name: '재학생·졸업생' }))
})

test('확인하는 동안 다른 아이디로 다시 받으면 늦게 온 앞 아이디의 인증 결과를 버린다(DIFF-215)', async () => {
  let release = () => {}
  serve({ body: SENT }, () => new Promise<Answer>((r) => (release = () => r(NEW))), { body: { ...SENT, sent_to: 'konnect.sample02@gmail.com' } })
  setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await userEvent.type(idBox(), '{Backspace}2')
  await userEvent.click(sendBtn())
  await screen.findByLabelText('인증번호')
  await act(async () => {
    release()
    await new Promise((r) => setTimeout(r, 50))
  })
  expect(screen.queryByText(OK)).toBeNull()
  expect(screen.queryByRole('radiogroup')).toBeNull()
})

test('확인하는 동안 다시 받아도 늦게 온 응답이 이미 가입한 이메일이면 onLoggedIn이다(서버가 이미 로그인시켰다)', async () => {
  let release = () => {}
  const member: Answer = { body: { result: 'member', role: 'student', onboarded: true } }
  serve({ body: SENT }, () => new Promise<Answer>((r) => (release = () => r(member))), { body: { ...SENT, sent_to: 'konnect.sample02@gmail.com' } })
  const { onLoggedIn } = setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await userEvent.type(idBox(), '{Backspace}2')
  await userEvent.click(sendBtn())
  await screen.findByLabelText('인증번호')
  await act(async () => release())
  await waitFor(() => expect(onLoggedIn).toHaveBeenCalledOnce())
})

test('다음을 기다리는 동안 아이디를 고치면 응답이 와도 약관 동의로 가지 않는다(DIFF-215)', async () => {
  let release = () => {}
  serve({ body: SENT }, NEW, () => new Promise<Answer>((r) => (release = () => r({ body: SIGNUP }))))
  const { onNext } = setupVerify()
  await sendCode()
  await userEvent.type(codeBox(), '482913')
  await userEvent.click(await screen.findByRole('radio', { name: /^졸업생/ }))
  await userEvent.click(nextBtn())
  await userEvent.type(idBox(), 'x')
  await act(async () => {
    release()
    await new Promise((r) => setTimeout(r, 50))
  })
  expect(onNext).not.toHaveBeenCalled()
})

test('개인정보 처리방침은 본문 창을 닫기로 열고, 뒤로는 연 쪽의 일을 한다', async () => {
  const onBack = setup()
  await userEvent.click(screen.getByRole('button', { name: '개인정보 처리방침' }))
  const dialog = screen.getByRole('dialog', { name: 'Konnect팀 개인정보 처리방침' })
  expect(within(dialog).getByRole('button', { name: '닫기' })).toBeTruthy()
  await userEvent.click(within(dialog).getByRole('button', { name: '닫기' }))
  await userEvent.click(screen.getByRole('button', { name: '이전' }))
  expect(onBack).toHaveBeenCalledOnce()
})
