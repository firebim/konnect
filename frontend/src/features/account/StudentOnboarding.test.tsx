import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import notices from '../../mocks/notices.json'
import profile from '../../mocks/profile.json'
import { nextGradPlan } from './fields/Academic.tsx'

// 재학생 온보딩(front.md F33 ①, account 3-5절, 6-6절). 온보딩 전 내 정보로 /join을 열어 본다.
type Answer = { status?: number; body?: unknown }
const before = { ...profile, name: null, onboarded: false }

// 가짜 서버. 'GET /me'처럼 방법과 경로마다 줄 응답이고, 부를 때 읽으므로 시험 중에 바꿀 수 있다.
function serve(answers: Record<string, Answer>) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      const a = answers[key] ?? { status: 404, body: {} }
      return new Response(JSON.stringify(a.body ?? {}), {
        status: a.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return calls
}

function open(answers: Record<string, Answer>, consent = true) {
  answers = {
    'GET /me': { body: { ...before, consents: { opt_info: consent } } },
    'GET /programs/gain': { body: { by_field: {}, unknown_total: 15 } },
    'GET /programs': { body: notices },
    ...answers,
  }
  const calls = serve(answers)
  const router = createMemoryRouter(routes, { initialEntries: ['/join'] })
  render(<App router={router} />)
  return { answers, calls, router, user: userEvent.setup() }
}

// 제목은 두 줄이다
const screenReady = () => screen.findByRole('heading', { name: /^기본 정보를\s알려주세요$/ })
const start = () => screen.getByRole('button', { name: '시작하기' }) as HTMLButtonElement
const posted = (calls: { key: string; body: unknown }[]) => calls.filter((c) => c.key === 'POST /me/onboarding')

// 필수(이름, 몇 학기 차, 입학년도)를 채운다.
async function fillRequired(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByRole('textbox', { name: '이름' }), '홍길동')
  await user.type(screen.getByRole('textbox', { name: '몇 학기 차' }), '3')
  await user.type(screen.getByRole('textbox', { name: '입학년도' }), '2025')
}

afterEach(() => {
  vi.unstubAllGlobals()
})

test('한 화면에 학적·관심·지원 조건 정보가 있고, 지원 조건 정보는 접혀 있다', async () => {
  const { user } = open({})
  await screenReady()
  expect(screen.getByText('공지마다 다른 지원 자격을 대신 따져 드려요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '재학' }).getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByText('맞춤 추천에만 써요')).toBeTruthy()
  // 가입 때는 내국인이라 '한국어·문화'가 없다
  const interests = screen.getByRole('group', { name: '관심 분야' })
  expect(within(interests).queryByRole('button', { name: '한국어·문화' })).toBeNull()
  expect(screen.getByRole('group', { name: '참여 목적' })).toBeTruthy()
  // 접힌 버튼에 지금 모르는 프로그램 수(GET /api/programs/gain의 unknown_total). 처음 데이터라 그릴 때 이미 있다.
  const more = screen.getByRole('button', { name: /학점·어학·소득분위·장학금 입력하기/ })
  expect(more.textContent).toContain('입력하면 장학금의 지원 가능 여부를 알려드려요 · 지금 모르는 프로그램 15개')
  expect(screen.queryByRole('textbox', { name: '평균 학점' })).toBeNull()

  await user.click(more)
  // 누른 버튼이 사라지므로 초점을 안내로 옮긴다
  expect(document.activeElement).toBe(screen.getByText('성적·장학 정보는 다른 사람에게 보이지 않아요'))
  expect(screen.getByRole('textbox', { name: '평균 학점' })).toBeTruthy()
  expect(screen.getByRole('group', { name: '어학 성적' })).toBeTruthy()
  expect(screen.getByRole('combobox', { name: '소득분위' })).toBeTruthy()
  // 장학금 칸의 작은 안내는 칩 묶음의 설명으로 읽힌다
  const scholarships = screen.getByRole('group', { name: '기존 수혜 장학금' })
  expect(document.getElementById(scholarships.getAttribute('aria-describedby') ?? '')?.textContent).toBe(
    '받았거나 받고 있는 장학금을 모두 골라 주세요. 같이 받을 수 없는 장학금을 가릴 때 써요',
  )
  // 온보딩에서는 TOPIK을 묻지 않는다(가입 때는 내국인이다)
  expect(screen.queryByRole('group', { name: '한국어능력(TOPIK)' })).toBeNull()
})

test('온보딩을 마친 사람이 /join을 열면 첫 탭이고, 지금 모르는 프로그램 수는 받지 않는다', async () => {
  const { calls } = open({ 'GET /me': { body: profile } })
  expect(await screen.findByText(notices.items[0].title)).toBeTruthy()
  expect(calls.map((c) => c.key)).not.toContain('GET /programs/gain')
})

test.each([
  ['0개면', { body: { by_field: {}, unknown_total: 0 } }],
  ['받지 못해도 온보딩은 열리고', { status: 500 }],
])('지금 모르는 프로그램이 %s 그 부분을 뺀다', async (_, gain) => {
  open({ 'GET /programs/gain': gain })
  await screenReady()
  expect(screen.getByText('입력하면 장학금의 지원 가능 여부를 알려드려요')).toBeTruthy()
})

test('[선택] 동의를 하지 않았으면 안내와 동의하기이고, 동의하면 그 자리에 칸이 펼쳐진다', async () => {
  const { calls, user } = open({ 'PUT /me/consents/opt_info': { body: { ...before, consents: { opt_info: true } } } }, false)
  await screenReady()
  expect(screen.getByText('동의하면 프로그램 지원 가능 여부도 알려 드려요')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /입력하기/ })).toBeNull()
  // 접힌 버튼이 없으니 지금 모르는 프로그램 수도 받지 않는다
  expect(calls.map((c) => c.key)).not.toContain('GET /programs/gain')

  await user.click(screen.getByRole('button', { name: '동의하기' }))
  const sheet = await screen.findByRole('dialog', { name: '지원 조건 판단용 정보 수집·이용 동의(선택)' })
  await user.click(within(sheet).getByRole('button', { name: '동의' }))
  const note = await screen.findByText('성적·장학 정보는 다른 사람에게 보이지 않아요')
  expect(screen.getByRole('textbox', { name: '평균 학점' })).toBeTruthy()
  expect(calls.find((c) => c.key === 'PUT /me/consents/opt_info')?.body).toEqual({ agreed: true })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  // 창이 돌려줄 '동의하기'가 사라졌으므로, 창이 닫힌 뒤 초점을 안내로 옮긴다
  await waitFor(() => expect(document.activeElement).toBe(note))
})

test('필수를 채워야 시작하기를 누를 수 있고, 누르면 온보딩을 저장하고 홈으로 간다', async () => {
  const { answers, calls, router, user } = open({ 'POST /me/onboarding': { body: profile } })
  await screenReady()
  expect(start().disabled).toBe(true)
  await fillRequired(user)
  expect(start().disabled).toBe(false)

  await user.click(screen.getByRole('button', { name: '졸업예정' }))
  await user.click(within(screen.getByRole('group', { name: '관심 분야' })).getByRole('button', { name: '장학' }))
  await user.click(screen.getByRole('button', { name: '진로 탐색' }))
  await user.click(screen.getByRole('button', { name: /학점·어학·소득분위·장학금 입력하기/ }))
  await user.type(screen.getByRole('textbox', { name: '평균 학점' }), '3.8')
  await user.selectOptions(screen.getByRole('combobox', { name: '소득분위' }), '3')
  await user.click(screen.getByRole('button', { name: '국가장학금' }))

  answers['GET /me'] = { body: profile }
  await user.click(start())
  expect(await screen.findByText(notices.items[0].title)).toBeTruthy()
  expect(posted(calls).map((c) => c.body)).toEqual([
    {
      name: '홍길동',
      academic_status: '졸업예정',
      grad_plan: nextGradPlan(),
      semester_now: 3,
      adm_year: 2025,
      interests: ['sch'],
      purposes: ['진로 탐색'],
      gpa: 3.8,
      credits: null,
      langs: {},
      income: 3,
      scholarships: ['국가장학금'],
    },
  ])
  // 처음 절차를 마치면 뒤로 온보딩에 돌아오지 않는다(시안과-다른-것 61번)
  expect(router.state.location.pathname).toBe('/')
  expect(router.state.historyAction).toBe('REPLACE')
})

test('[선택] 동의를 하지 않았으면 성적·장학 칸은 빈 값으로 보낸다', async () => {
  const { answers, calls, user } = open({ 'POST /me/onboarding': { body: profile } }, false)
  await screenReady()
  await fillRequired(user)
  answers['GET /me'] = { body: profile }
  await user.click(start())
  await screen.findByText(notices.items[0].title)
  expect(posted(calls)[0].body).toMatchObject({ grad_plan: null, gpa: null, credits: null, langs: {}, income: null, scholarships: [] })
})

test('범위 밖 값이 있으면 시작하기를 누를 수 없다', async () => {
  const { user } = open({})
  await screenReady()
  await fillRequired(user)
  await user.click(await screen.findByRole('button', { name: /학점·어학·소득분위·장학금 입력하기/ }))
  await user.type(screen.getByRole('textbox', { name: '평균 학점' }), '4.6')
  expect(start().disabled).toBe(true)
  await user.clear(screen.getByRole('textbox', { name: '평균 학점' }))
  expect(start().disabled).toBe(false)
  // 어학 종류를 고르고 점수를 비워 두어도 막힌다
  await user.click(screen.getByRole('button', { name: 'TOEIC' }))
  expect(start().disabled).toBe(true)
  await user.clear(screen.getByRole('textbox', { name: '몇 학기 차' }))
  await user.type(screen.getByRole('textbox', { name: '몇 학기 차' }), '9')
  await user.click(screen.getByRole('button', { name: 'TOEIC' }))
  expect(start().disabled).toBe(true)
})

// 표에 없는 403(다른 출처 막기, base 6-1절)은 값 탓이 아니다
test.each([
  ['500', { status: 500 }],
  ['403 cross_site', { status: 403, body: { detail: { code: 'cross_site' } } }],
])('%s면 저장하지 못했다는 토스트를 띄우고 화면 값은 그대로 둔다', async (_, answer) => {
  const { router, user } = open({ 'POST /me/onboarding': answer })
  await screenReady()
  await fillRequired(user)
  await user.click(start())
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  expect((screen.getByRole('textbox', { name: '이름' }) as HTMLInputElement).value).toBe('홍길동')
  expect(start().disabled).toBe(false)
  expect(router.state.location.pathname).toBe('/join')
})

test.each([
  ['403 consent_required', { status: 403, body: { detail: { code: 'consent_required', consent: 'opt_info' } } }],
  ['422', { status: 422, body: { detail: [] } }],
])('%s면 토스트 "입력한 값을 확인해 주세요"', async (_, answer) => {
  const { user } = open({ 'POST /me/onboarding': answer })
  await screenReady()
  await fillRequired(user)
  await user.click(start())
  expect(await screen.findByText('입력한 값을 확인해 주세요')).toBeTruthy()
})

test('이미 온보딩을 마쳤으면(409) 첫 탭으로 간다', async () => {
  const { answers, router, user } = open({
    'POST /me/onboarding': { status: 409, body: { detail: { code: 'already_onboarded' } } },
  })
  await screenReady()
  await fillRequired(user)
  answers['GET /me'] = { body: profile }
  await user.click(start())
  expect(await screen.findByText(notices.items[0].title)).toBeTruthy()
  expect(router.state.location.pathname).toBe('/')
})
