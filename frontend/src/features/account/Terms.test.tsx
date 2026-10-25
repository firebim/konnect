import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, type InitialEntry } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import { LOAD } from '../../components/Sheet.tsx'
import alumni from '../../mocks/profile-alumni.json'
import profile from '../../mocks/profile.json'
import signup from '../../mocks/signup.json'

// 약관 동의(front.md F28, account 3-3절, 6-4절). 가입 중 상태로 /join을 열어 본다.
// wait를 주면 그 약속이 풀릴 때까지 응답하지 않는다.
type Answer = { status?: number; body?: unknown; wait?: Promise<unknown> }
const NOT_LOGGED_IN: Answer = { status: 401, body: { detail: { code: 'not_logged_in' } } }
const fail = (status: number, code: string): Answer => ({ status, body: { detail: { code } } })
const EXPIRED = '인증 시간이 지났어요. 다시 인증해 주세요'

// 가짜 서버. 'GET /me'처럼 방법과 경로마다 줄 응답이고, 부를 때 읽으므로 시험 중에 바꿀 수 있다.
function serve(answers: Record<string, Answer>) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      const a = answers[key] ?? { status: 404, body: {} }
      await a.wait
      return new Response(JSON.stringify(a.body ?? {}), {
        status: a.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return calls
}

afterEach(() => {
  vi.unstubAllGlobals()
  window.history.replaceState(null, '')
})

// entries는 기록이고 마지막이 지금 기록이다.
function open(answers: Record<string, Answer>, role: 'student' | 'alumni' = 'student', entries: InitialEntry[] = ['/join']) {
  answers = { 'GET /me': NOT_LOGGED_IN, 'GET /signup': { body: { ...signup, role } }, ...answers }
  const calls = serve(answers)
  const router = createMemoryRouter(routes, { initialEntries: entries, initialIndex: entries.length - 1 })
  render(<App router={router} />)
  return { answers, calls, router, user: userEvent.setup() }
}

// 앱이 쌓은 기록에서 두 번째 자리로 둔다(lib/history.ts의 idx). 메모리 라우터는 이 값을 두지 않는다.
const notFirst = () => window.history.replaceState({ idx: 1 }, '')

// 제목은 두 줄이다
const termsReady = () => screen.findByRole('heading', { name: /^약관에\s동의해 주세요$/ })
const onboardingReady = (role: 'student' | 'alumni' = 'student') =>
  screen.findByRole('heading', { name: role === 'student' ? /^기본 정보를\s알려주세요$/ : /^학적 정보를\s알려주세요$/ })
const box = (name: RegExp) => screen.getByRole('checkbox', { name })
const AGE = /만 14세 이상이에요/
const SERVICE = /^\[필수\] 서비스 이용약관/
const INFO = /지원 조건 판단용 정보 수집/
const CAREER = /졸업생 경력 정보 수집/
const SHARE = /동문 정보 제공/
const all = () => box(/전체 동의하기/)
const on = (name: RegExp) => box(name).getAttribute('aria-checked') === 'true'
const submit = () => screen.getByRole('button', { name: '동의하고 시작하기' }) as HTMLButtonElement
const posted = (calls: { key: string; body: unknown }[]) => calls.filter((c) => c.key === 'POST /signup')

test('재학생은 [필수] 둘과 지원 조건 정보 줄이고, 처음엔 모두 꺼져 있으며 시작하기는 흐리다', async () => {
  open({})
  await termsReady()
  expect(box(AGE).textContent).toBe('[필수] 만 14세 이상이에요')
  expect(box(INFO).textContent).toContain('(학점·어학·소득분위·장학금)')
  expect(screen.queryByRole('checkbox', { name: CAREER })).toBeNull()
  expect(screen.queryByRole('checkbox', { name: SHARE })).toBeNull()
  expect([AGE, SERVICE, INFO].some(on)).toBe(false)
  expect(on(/전체 동의하기/)).toBe(false)
  // 만 14세 줄은 본문이 없다
  expect(screen.queryByRole('button', { name: /만 14세 이상이에요 보기/ })).toBeNull()
  expect(submit().disabled).toBe(true)
  // [필수]는 파랑, [선택]은 회색 글자다
  expect(within(box(SERVICE)).getByText('[필수]').className).toBe('req-tag')
  expect(within(box(INFO)).getByText('[선택]').className).toBe('opt-tag')
})

test('졸업생은 경력 정보 줄과 받는 학과 이름이 든 동문 정보 줄이다', async () => {
  open({ 'GET /signup': { body: { ...signup, department: '컴퓨터공학부' } } }, 'alumni')
  await termsReady()
  expect(box(CAREER).textContent).toContain('(재직 상태·업종·직무)')
  expect(box(SHARE).textContent).toContain('[선택] 컴퓨터공학부 행사·동문 초청 안내를 위한 동문 정보 제공')
  expect(screen.getByText('동의하면 학과의 홈커밍·동문 모임·특강·멘토링 초청 소식을 이메일로 받아요')).toBeTruthy()
  expect(screen.queryByRole('checkbox', { name: INFO })).toBeNull()
  expect(on(SHARE)).toBe(false)
})

test('전체 동의하기는 하나라도 꺼져 있으면 모두 켜고, 모두 켜져 있으면 모두 끈다', async () => {
  const { user } = open({}, 'alumni')
  await termsReady()
  await user.click(box(CAREER))
  await user.click(all())
  expect([AGE, SERVICE, CAREER, SHARE].every(on)).toBe(true)
  expect(on(/전체 동의하기/)).toBe(true)
  expect(submit().disabled).toBe(false)
  await user.click(all())
  expect([AGE, SERVICE, CAREER, SHARE].some(on)).toBe(false)
  expect(submit().disabled).toBe(true)
})

test('[필수] 둘을 켜야 시작하기를 누를 수 있다', async () => {
  const { user } = open({})
  await termsReady()
  await user.click(box(AGE))
  expect(submit().disabled).toBe(true)
  await user.click(box(SERVICE))
  expect(submit().disabled).toBe(false)
  await user.click(box(AGE))
  expect(submit().disabled).toBe(true)
})

test('보기 > 본문 창의 동의는 그 줄을 켜고, 처리방침은 닫기만 있다', async () => {
  const { user, calls } = open({})
  await termsReady()
  await user.click(screen.getByRole('button', { name: '지원 조건 판단용 정보 수집 보기' }))
  const sheet = screen.getByRole('dialog', { name: '지원 조건 판단용 정보 수집·이용 동의(선택)' })
  await user.click(within(sheet).getByRole('button', { name: '동의' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(on(INFO)).toBe(true)
  // 저장은 '동의하고 시작하기' 때다
  expect(calls.filter((c) => c.key.startsWith('PUT'))).toEqual([])
  await user.click(screen.getByRole('button', { name: '개인정보 처리방침 보기' }))
  const privacy = screen.getByRole('dialog', { name: 'Konnect팀 개인정보 처리방침' })
  expect(within(privacy).queryByRole('button', { name: '동의' })).toBeNull()
  await user.click(within(privacy).getByRole('button', { name: '닫기' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('학과가 없으면 동문 정보 줄을 켤 수 없고 안내한다. 전체 동의는 그 줄을 빼고 모두 켠다', async () => {
  const { user } = open({ 'GET /signup': { body: { ...signup, department: null } } }, 'alumni')
  await termsReady()
  await user.click(box(SHARE))
  expect(await screen.findByText('학과가 없어 동문 정보 제공에 동의할 수 없어요')).toBeTruthy()
  expect(on(SHARE)).toBe(false)
  await user.click(all())
  expect([AGE, SERVICE, CAREER].every(on)).toBe(true)
  expect(on(SHARE)).toBe(false)
  expect(on(/전체 동의하기/)).toBe(true)
  await user.click(all())
  expect([AGE, SERVICE, CAREER].some(on)).toBe(false)
})

test('동의하고 시작하기는 고른 값을 보내고 재학생 온보딩을 연다(첫 기록이면 지금 기록을 바꿔 쓴다)', async () => {
  const { user, calls, answers, router } = open({})
  await termsReady()
  await user.click(box(AGE))
  await user.click(box(SERVICE))
  answers['POST /signup'] = { status: 201, body: { ...profile, onboarded: false } }
  answers['GET /me'] = { body: { ...profile, name: null, onboarded: false } }
  await user.click(submit())
  expect(await onboardingReady()).toBeTruthy()
  expect(posted(calls).map((c) => c.body)).toEqual([{ agreements: { age14: true, service: true, opt_info: false } }])
  expect(router.state.location.pathname).toBe('/join')
  expect(router.state.historyAction).toBe('REPLACE')
})

test('첫 기록이 아니면 한 칸 돌아가 로그인 단계의 기록까지 비우고 졸업생 온보딩을 연다', async () => {
  notFirst()
  const { user, calls, answers, router } = open({}, 'alumni', [{ pathname: '/login', state: { step: 'restore', load: LOAD } }, '/join'])
  await termsReady()
  await user.click(all())
  answers['POST /signup'] = { status: 201, body: { ...alumni, onboarded: false } }
  answers['GET /me'] = { body: { ...alumni, onboarded: false } }
  await user.click(submit())
  expect(await onboardingReady('alumni')).toBeTruthy()
  expect(posted(calls).map((c) => c.body)).toEqual([{ agreements: { age14: true, service: true, opt_career: true, alumni_share: true } }])
  expect(router.state.location.pathname).toBe('/join')
  // 로그인 기록을 /join으로 바꿔 써서 앞에 남은 기록이 없다.
  expect(router.state.historyAction).toBe('REPLACE')
  expect(screen.queryByRole('button', { name: '이메일로 로그인' })).toBeNull()
})

// 온보딩도 같은 /join이라 '앞으로'는 다시 받지 않고 온보딩 위에 그 기록의 창을 연다. 약관 동의의 창이 온보딩의 창으로
// 열리면 서비스 이용약관 본문의 '동의'가 opt_info 동의로 저장된다(F28 보안 리뷰).
test('가입한 뒤 앞으로 가도 약관 동의에서 열었던 창이 온보딩 위에 열리지 않는다', async () => {
  const { user, calls, answers, router } = open({})
  await termsReady()
  await user.click(screen.getByRole('button', { name: '서비스 이용약관 보기' }))
  await user.click(within(screen.getByRole('dialog', { name: '서비스 이용약관' })).getByRole('button', { name: '동의' }))
  await user.click(box(AGE))
  answers['POST /signup'] = { status: 201, body: { ...profile, onboarded: false } }
  answers['GET /me'] = { body: { ...profile, name: null, onboarded: false } }
  await user.click(submit())
  await onboardingReady()
  await act(() => router.navigate(1))
  expect(router.state.location.pathname).toBe('/join')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(calls.filter((c) => c.key.startsWith('PUT'))).toEqual([])
})

test('보내는 동안과 온보딩으로 옮기는 동안 시작하기를 누를 수 없다', async () => {
  let done!: (v?: unknown) => void
  const wait = new Promise((r) => (done = r))
  const { user, calls, answers } = open({})
  await termsReady()
  await user.click(all())
  answers['POST /signup'] = { status: 201, body: { ...profile, onboarded: false }, wait }
  await user.click(submit())
  expect(submit().disabled).toBe(true)
  await user.click(submit())
  expect(posted(calls)).toHaveLength(1)
  answers['GET /me'] = { body: { ...profile, name: null, onboarded: false }, wait: new Promise(() => {}) }
  await act(async () => done())
  // 같은 /join으로 바꿔 쓰므로 불러오는 중 없이 약관 동의가 남아 있다.
  expect(submit().disabled).toBe(true)
})

test.each([
  ['bad_consent', fail(400, 'bad_consent'), '입력한 값을 확인해 주세요'],
  ['bad_role', fail(400, 'bad_role'), '입력한 값을 확인해 주세요'],
  ['no_department', fail(409, 'no_department'), '학과가 없어 동문 정보 제공에 동의할 수 없어요'],
  ['500', { status: 500, body: {} }, '연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요'],
])('%s면 토스트를 띄우고 약관 동의에 남아 다시 누를 수 있다', async (_, answer, text) => {
  const { user, answers } = open({}, 'alumni')
  await termsReady()
  await user.click(all())
  answers['POST /signup'] = answer
  await user.click(submit())
  expect(await screen.findByText(text)).toBeTruthy()
  expect(submit().disabled).toBe(false)
  expect(on(SHARE)).toBe(true)
})

test('가입 중 상태가 지났으면 토스트와 로그인 처음 상태다', async () => {
  const { user, answers, router } = open({})
  await termsReady()
  await user.click(all())
  answers['POST /signup'] = fail(401, 'no_signup')
  await user.click(submit())
  expect(await screen.findByText(EXPIRED)).toBeTruthy()
  expect(await screen.findByRole('heading', { name: /^구글 이메일로\s시작해요$/ })).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
  expect((screen.getByLabelText('구글 이메일') as HTMLInputElement).value).toBe('')
})

// 구글 가입 중에 다른 구글 계정이 이 이메일을 차지했다(account 3-2절, 6-4절). 4초 토스트로 알리고 스플래시로 보낸다.
test('이미 가입된 계정과 맞지 않으면(account_mismatch) 4초 토스트 뒤 스플래시다', async () => {
  const { user, answers, router } = open({})
  await termsReady()
  await user.click(all())
  answers['POST /signup'] = fail(409, 'account_mismatch')
  await user.click(submit())
  const text = '이미 가입된 계정과 맞지 않아요. 가입한 구글 계정으로 다시 로그인해 주세요'
  expect(await screen.findByText(text)).toBeTruthy()
  expect(await screen.findByRole('button', { name: '이메일로 로그인' })).toBeTruthy()
  expect(screen.getByRole('link', { name: '구글로 시작하기' })).toBeTruthy()
  expect(router.state.location.pathname).toBe('/login')
  // 1.8초가 지나도 남는다(4초).
  await new Promise((r) => setTimeout(r, 2000))
  expect(screen.getByText(text)).toBeTruthy()
}, 10_000)

test('신분을 고르지 않았다고 하면(role_missing) 인증된 로그인 단계로 돌아간다', async () => {
  const { user, answers } = open({})
  await termsReady()
  await user.click(all())
  answers['POST /signup'] = fail(400, 'role_missing')
  answers['GET /signup'] = { body: { ...signup, role: null } }
  await user.click(submit())
  expect(await screen.findByText('✓ 인증되었습니다.')).toBeTruthy()
  expect((screen.getByRole('radio', { name: /^재학생/ }) as HTMLInputElement).checked).toBe(false)
})

test.each([
  ['첫 기록이면 로그인 단계로 바꿔 쓴다', false],
  ['첫 기록이 아니면 한 칸 돌아간다', true],
])('<는 인증된 로그인 단계다: %s', async (_, back) => {
  if (back) notFirst()
  const entries: InitialEntry[] = back ? [{ pathname: '/login', state: { step: 'restore', load: LOAD } }, '/join'] : ['/join']
  const { user, router } = open({}, 'alumni', entries)
  await termsReady()
  await user.click(screen.getByRole('button', { name: '이전' }))
  expect(await screen.findByText('✓ 인증되었습니다.')).toBeTruthy()
  expect((screen.getByRole('radio', { name: /^졸업생/ }) as HTMLInputElement).checked).toBe(true)
  expect(router.state.historyAction).toBe(back ? 'POP' : 'REPLACE')
})

test('로그인에서 다음으로 왔으면 PUT /api/signup 응답을 쓰고 GET /api/signup을 다시 부르지 않는다', async () => {
  const { user, calls } = open(
    {
      'POST /auth/code': { body: { sent_to: 'konnect.sample01@gmail.com', expires_at: '2026-10-26T14:30:00+09:00', resend_at: '2026-10-26T14:21:00+09:00' } },
      'POST /auth/verify': { body: { result: 'new' } },
      'PUT /signup': { body: { ...signup, role: 'alumni', department: '컴퓨터공학부' } },
    },
    'alumni',
    ['/login'],
  )
  await user.click(await screen.findByRole('button', { name: '이메일로 로그인' }))
  await user.type(await screen.findByLabelText('구글 이메일'), 'konnect.sample01{Enter}')
  await user.type(await screen.findByLabelText('인증번호'), '482913')
  await user.click(await screen.findByRole('radio', { name: /^졸업생/ }))
  await user.click(screen.getByRole('button', { name: '다음' }))
  await termsReady()
  expect(box(SHARE).textContent).toContain('컴퓨터공학부')
  expect(calls.filter((c) => c.key === 'GET /signup')).toEqual([])
})
