import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import { pickOption } from '../../components/selectTestUtils.ts'
import { LOAD } from '../../components/Sheet.tsx'
import notices from '../../mocks/notices.json'
import profile from '../../mocks/profile.json'
import { nextGradPlan } from './fields/Academic.tsx'

// 재학생 온보딩(front.md F33 ①, account 3-5절, 6-6절). 온보딩 전 내 정보로 /join을 열어 본다.
type Answer = { status?: number; body?: unknown }
const before = { ...profile, name: null, onboarded: false, society: null }

// 가짜 서버. 'GET /me'처럼 방법과 경로마다 줄 응답이고, 부를 때 읽으므로 시험 중에 바꿀 수 있다.
function serve(answers: Record<string, Answer>) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      const a = answers[key] ?? { status: 404, body: {} }
      return new Response(a.status === 204 ? null : JSON.stringify(a.body ?? {}), {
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

// 필수(이름, 몇 학기 차, 입학년도, 학회)를 채운다.
async function fillRequired(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByRole('textbox', { name: '이름' }), '홍길동')
  await user.type(screen.getByRole('textbox', { name: '몇 학기 차' }), '3')
  await pickOption(user, screen.getByRole('combobox', { name: '입학년도' }), '2025')
  await user.click(within(screen.getByRole('group', { name: '학회' })).getByRole('button', { name: 'ITIS' }))
}

// 옮길 때마다 '기록을 쓴 방법 주소'를 적는다. 창을 열고 닫는 것도 같은 주소로 옮기는 것이다.
function record(router: ReturnType<typeof createMemoryRouter>) {
  const moves: string[] = []
  let key = router.state.location.key
  router.subscribe(({ historyAction, location }) => {
    if (location.key === key) return
    key = location.key
    moves.push(`${historyAction} ${location.pathname}`)
  })
  return moves
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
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
  expect(screen.queryByRole('group', { name: '참여 목적' })).toBeNull()
  expect(screen.queryByRole('button', { name: '진로 탐색' })).toBeNull()
  // 접힌 버튼에 지금 모르는 프로그램 수(GET /api/programs/gain의 unknown_total). 처음 데이터라 그릴 때 이미 있다.
  const more = screen.getByRole('button', { name: /학점·어학·소득분위·장학금 입력하기/ })
  expect(more.textContent).toContain('입력하면 장학금의 지원 가능 여부를 알려드려요 · 지금 모르는 프로그램 15개')
  expect(screen.queryByRole('textbox', { name: '평균 학점' })).toBeNull()

  await user.click(more)
  // 누른 버튼이 사라지므로 초점을 안내로 옮긴다
  expect(document.activeElement).toBe(screen.getByText('성적·장학 정보는 다른 사람에게 보이지 않아요'))
  // 평균 학점과 직전 학기 이수학점은 두 줄이고, 이수학점 아래 안내가 칸의 설명으로 읽힌다
  expect(screen.getByRole('textbox', { name: '평균 학점' })).toBeTruthy()
  expect(screen.queryByRole('group', { name: /평균 학점/ })).toBeNull()
  const credits = screen.getByRole('textbox', { name: '직전 학기 이수학점' })
  expect(document.getElementById(credits.getAttribute('aria-describedby') ?? '')?.textContent).toBe(
    '바로 앞 학기에 들은 학점이에요. 지금까지 쌓은 총 학점이 아니에요',
  )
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

test('학적 아래에 필수 학회 칩 여섯이 있고, 학회를 고르지 않으면 시작하기를 누를 수 없다', async () => {
  const { user } = open({})
  await screenReady()
  const group = screen.getByRole('group', { name: '학회' })
  expect(within(group).getAllByRole('button').map((b) => b.textContent)).toEqual(['E-bizen', 'ITIS', 'SITA', 'X-ville', '한사랑', '무소속'])
  // 이름 뒤 빨간 별
  expect(document.getElementById(group.getAttribute('aria-labelledby')!)?.querySelector('.req')).toBeTruthy()
  await user.type(screen.getByRole('textbox', { name: '이름' }), '홍길동')
  await user.type(screen.getByRole('textbox', { name: '몇 학기 차' }), '3')
  await pickOption(user, screen.getByRole('combobox', { name: '입학년도' }), '2025')
  expect(start().disabled).toBe(true)
  await user.click(within(group).getByRole('button', { name: '무소속' }))
  expect(within(group).getByRole('button', { name: '무소속' }).getAttribute('aria-pressed')).toBe('true')
  expect(start().disabled).toBe(false)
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
  expect(calls.find((c) => c.key === 'PUT /me/consents/opt_info')?.body).toEqual({ me_id: profile.id, agreed: true })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  // 창이 돌려줄 '동의하기'가 사라졌으므로, 창이 닫힌 뒤 초점을 안내로 옮긴다
  await waitFor(() => expect(document.activeElement).toBe(note))
})

test('필수를 채워야 시작하기를 누를 수 있고, 누르면 온보딩을 저장하고 홈과 환영 인사다', async () => {
  const { answers, calls, router, user } = open({ 'POST /me/onboarding': { body: profile } })
  await screenReady()
  expect(start().disabled).toBe(true)
  await fillRequired(user)
  expect(start().disabled).toBe(false)

  await user.click(screen.getByRole('button', { name: '졸업예정' }))
  await user.click(within(screen.getByRole('group', { name: '관심 분야' })).getByRole('button', { name: '장학' }))
  await user.click(screen.getByRole('button', { name: /학점·어학·소득분위·장학금 입력하기/ }))
  await user.type(screen.getByRole('textbox', { name: '평균 학점' }), '3.8')
  await pickOption(user, screen.getByRole('combobox', { name: '소득분위' }), '3')
  await user.click(screen.getByRole('button', { name: '국가장학금' }))

  answers['GET /me'] = { body: profile }
  // 고르기 창을 열고 닫은 기록은 빼고, 시작하기를 누른 뒤의 이동만 본다
  const moves = record(router)
  await user.click(start())
  expect(await screen.findByText(notices.items[0].title)).toBeTruthy()
  expect(posted(calls).map((c) => c.body)).toEqual([
    {
      me_id: profile.id,
      name: '홍길동',
      academic_status: '졸업예정',
      grad_plan: nextGradPlan(),
      semester_now: 3,
      adm_year: 2025,
      society: 'ITIS',
      interests: ['sch'],
      gpa: 3.8,
      credits: null,
      langs: {},
      income: 3,
      scholarships: ['국가장학금'],
    },
  ])
  // 첫 탭으로 옮기기가 끝난 뒤 그 위에 환영 인사 창을 연다(shell 3-2절)
  const welcome = await screen.findByRole('dialog', { name: '환영 인사' })
  expect(within(welcome).getByRole('heading').textContent).toBe('국민대학교 경영정보학부\n학우님 환영합니다!')
  // 처음 절차를 마치면 뒤로 온보딩에 돌아오지 않는다(시안과-다른-것 61번). 창은 첫 탭 위에 기록 하나를 더한다.
  expect(moves).toEqual(['REPLACE /', 'PUSH /'])

  await user.click(within(welcome).getByRole('button', { name: '시작하기' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(moves.at(-1)).toBe('POP /')
})

test.each([
  ['터뜨리고', false, 1],
  ['움직임 줄이기면 터뜨리지 않는다', true, 0],
])('환영 인사 창이 열리면 폭죽을 %s', async (_, reduced, fired) => {
  // 화면 틀(Frame)이 창 폭을 지켜보므로 addEventListener도 둔다.
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: reduced && q === '(prefers-reduced-motion: reduce)',
    addEventListener: () => {},
    removeEventListener: () => {},
  }))
  // jsdom에는 그리기 판이 없어 아무것도 하지 않는 판을 준다.
  const getContext = vi
    .spyOn(HTMLCanvasElement.prototype, 'getContext')
    .mockReturnValue(new Proxy({}, { get: () => () => {} }) as never)
  const { answers, user } = open({ 'POST /me/onboarding': { body: profile } })
  await screenReady()
  await fillRequired(user)
  answers['GET /me'] = { body: profile }
  await user.click(start())
  await screen.findByRole('dialog', { name: '환영 인사' })
  expect(getContext).toHaveBeenCalledTimes(fired)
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
  // 다른 창에서 마친 것이라 환영 인사는 없다(6-6절)
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('다른 탭에서 계정이 바뀌었으면(409 account_changed) 토스트를 띄우고 화면 값은 그대로 둔다', async () => {
  const { router, user } = open({ 'POST /me/onboarding': { status: 409, body: { detail: { code: 'account_changed' } } } })
  await screenReady()
  await fillRequired(user)
  await user.click(start())
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect((screen.getByRole('textbox', { name: '이름' }) as HTMLInputElement).value).toBe('홍길동')
  expect(start().disabled).toBe(false)
  expect(router.state.location.pathname).toBe('/join') // already_onboarded처럼 첫 탭으로 가지 않는다
})

// 처음부터(F33 ②, account 3-5절, 6-9절)
const back = () => screen.getByRole('button', { name: '이전' })
const restartDialog = () => screen.findByRole('dialog', { name: '처음부터 다시 할까요?' })

test("'<'는 처음부터 확인 창을 열고, 취소하면 창만 닫는다", async () => {
  const { calls, user } = open({})
  await screenReady()
  await user.type(screen.getByRole('textbox', { name: '이름' }), '홍길동')
  await user.click(back())
  const dialog = await restartDialog()
  expect(within(dialog).getByText('지금까지 입력한 내용은 지워져요')).toBeTruthy()

  await user.click(within(dialog).getByRole('button', { name: '취소' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect((screen.getByRole('textbox', { name: '이름' }) as HTMLInputElement).value).toBe('홍길동')
  expect(calls.map((c) => c.key)).not.toContain('POST /me/restart')
})

test("'처음부터'면 계정을 지우고 로그인 처음 상태로 간다", async () => {
  const { answers, calls, router, user } = open({ 'POST /me/restart': { status: 204 } })
  const moves = record(router)
  await screenReady()
  await user.click(back())
  answers['GET /me'] = { status: 401, body: { detail: { code: 'not_logged_in' } } }
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  // 스플래시가 아니라 아이디를 적는 로그인 단계다
  expect(await screen.findByRole('heading', { name: /^구글 이메일로\s시작해요$/ })).toBeTruthy()
  expect(calls.map((c) => c.key)).toContain('POST /me/restart')
  expect(screen.queryByRole('dialog')).toBeNull()
  // 창을 닫은 뒤 온보딩의 기록을 바꿔 쓴다. 뒤로 지운 계정의 /join(가입 시간이 지났다는 토스트)으로 오지 않는다.
  expect(moves).toEqual(['PUSH /join', 'POP /join', 'REPLACE /login'])
  expect(screen.queryByText('인증 시간이 지났어요. 다시 인증해 주세요')).toBeNull()
})

test('다른 창에서 이미 온보딩을 마쳤으면(409) 첫 탭으로 간다', async () => {
  const { answers, router, user } = open({
    'POST /me/restart': { status: 409, body: { detail: { code: 'already_onboarded' } } },
  })
  const moves = record(router)
  await screenReady()
  await user.click(back())
  answers['GET /me'] = { body: profile }
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  expect(await screen.findByText(notices.items[0].title)).toBeTruthy()
  expect(moves).toEqual(['PUSH /join', 'POP /join', 'REPLACE /'])
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('로그인이 풀려 처음부터가 401이면 로그인으로 가고, 뒤로 온보딩에 오지 않는다', async () => {
  const unauthorized = { status: 401, body: { detail: { code: 'not_logged_in' } } }
  const { answers, router, user } = open({ 'POST /me/restart': unauthorized })
  const moves = record(router)
  await screenReady()
  await user.click(back())
  answers['GET /me'] = unauthorized
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  await screen.findByRole('button', { name: /이메일로 로그인/ })
  // 창의 기록만 바꿔 쓰면 아래에 온보딩 기록이 남는다(shell 4-3절)
  expect(moves).toEqual(['PUSH /join', 'POP /join', 'REPLACE /login'])
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('처음부터에 실패하면 공통 토스트를 띄우고 창을 그대로 둔다', async () => {
  const { router, user } = open({ 'POST /me/restart': { status: 500 } })
  await screenReady()
  await user.click(back())
  const dialog = await restartDialog()
  await user.click(within(dialog).getByRole('button', { name: '처음부터' }))
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  expect(within(dialog).getByRole('button', { name: '처음부터' }).hasAttribute('disabled')).toBe(false)
  expect(router.state.location.pathname).toBe('/join')
})

test('처음부터는 화면이 아는 내 계정 번호(me_id)를 싣는다(account 6-9절)', async () => {
  const { answers, calls, user } = open({ 'POST /me/restart': { status: 204 } })
  await screenReady()
  await user.click(back())
  answers['GET /me'] = { status: 401, body: { detail: { code: 'not_logged_in' } } }
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  await waitFor(() => expect(calls.filter((c) => c.key === 'POST /me/restart').map((c) => c.body)).toEqual([{ me_id: profile.id }]))
})

test('다른 탭에서 계정이 바뀌어 처음부터가 409 account_changed이면 알리고 창을 그대로 둔다. 첫 탭으로도 로그인으로도 가지 않는다', async () => {
  const { router, user } = open({ 'POST /me/restart': { status: 409, body: { detail: { code: 'account_changed' } } } })
  const moves = record(router)
  await screenReady()
  await user.click(back())
  const dialog = await restartDialog()
  await user.click(within(dialog).getByRole('button', { name: '처음부터' }))
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect(within(dialog).getByRole('button', { name: '처음부터' }).hasAttribute('disabled')).toBe(false)
  expect(router.state.location.pathname).toBe('/join')
  expect(moves).toEqual(['PUSH /join'])
})

// 그 요청의 응답을 release()를 부를 때까지 늦춘다. 처리하는 동안 휴대폰 뒤로로 창을 닫은 경우를 본다(base 7-5절).
function hold(key: string) {
  let release!: () => void
  const gate = new Promise<void>((resolve) => (release = resolve))
  const inner = globalThis.fetch
  vi.stubGlobal('fetch', async (input: string, init?: RequestInit) => {
    if (`${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}` === key) await gate
    return inner(input, init)
  })
  return release
}

test('처리하는 동안 뒤로 닫았다가 앞으로 다시 연 창은 끝나면 닫히고, 계정 지우기는 한 번만 나간다', async () => {
  const { answers, calls, router, user } = open({ 'POST /me/restart': { status: 204 } })
  const release = hold('POST /me/restart')
  const moves = record(router)
  await screenReady()
  await user.click(back())
  answers['GET /me'] = { status: 401, body: { detail: { code: 'not_logged_in' } } }
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  await act(() => router.navigate(-1))
  await act(() => router.navigate(1))
  await restartDialog()
  release()
  expect(await screen.findByRole('heading', { name: /^구글 이메일로\s시작해요$/ })).toBeTruthy()
  expect(calls.filter((c) => c.key === 'POST /me/restart')).toHaveLength(1)
  expect(moves.at(-1)).toBe('REPLACE /login')
})

test("처리하는 동안 뒤로 창을 닫아도 '시작하기'와 '<', '동의하기'는 잠겨 있고, 실패하면 풀린다", async () => {
  const { router, user } = open({ 'POST /me/restart': { status: 500 } }, false)
  const agree = () => screen.getByRole<HTMLButtonElement>('button', { name: '동의하기' })
  const release = hold('POST /me/restart')
  await screenReady()
  await fillRequired(user)
  await user.click(back())
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  await act(() => router.navigate(-1))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  // 계정 지우기와 온보딩 저장이 함께 나가지 않는다
  expect(start().disabled).toBe(true)
  expect((back() as HTMLButtonElement).disabled).toBe(true)
  // 동의 창이 열린 채 끝나면 창의 기록만 바뀌어 온보딩 기록이 남는다
  expect(agree().disabled).toBe(true)
  release()
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  await waitFor(() => expect(start().disabled).toBe(false))
  expect((back() as HTMLButtonElement).disabled).toBe(false)
  expect(agree().disabled).toBe(false)
})

// 시험의 라우터는 popstate를 듣지 않으므로 뒤로(POP)는 navigate(-1)로 한다.
test('휴대폰·브라우저 뒤로는 확인 창을 띄우지 않고 기록대로 간다', async () => {
  serve({ 'GET /me': { body: { ...before, consents: { opt_info: false } } }, 'GET /programs': { body: notices } })
  const router = createMemoryRouter(routes, { initialEntries: ['/login', '/join'], initialIndex: 1 })
  render(<App router={router} />)
  await screenReady()
  await act(() => router.navigate(-1))
  // 온보딩 전이라 /login은 맨 위 주소가 다시 온보딩으로 보낸다(shell 4-2절 갈래 3)
  await waitFor(() => expect(router.state.location.pathname).toBe('/join'))
  await screenReady()
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('온보딩을 마친 사이 로그인이 풀렸으면 환영 인사를 열지 않는다', async () => {
  const { answers, router, user } = open({ 'POST /me/onboarding': { body: profile } })
  await screenReady()
  await fillRequired(user)
  answers['GET /me'] = { status: 401, body: { detail: { code: 'not_logged_in' } } }
  // 고르기 창을 열고 닫은 기록은 빼고, 시작하기를 누른 뒤의 이동만 본다
  const moves = record(router)
  await user.click(start())
  // 스플래시를 그린 뒤라 Root의 효과까지 돈 뒤다. 창은 기록 하나를 더하므로, 열었다면 PUSH가 남는다.
  await screen.findByRole('button', { name: /이메일로 로그인/ })
  expect(moves).toEqual(['REPLACE /login'])
})

// 같은 /join의 졸업생 온보딩이 연 본문이나 이미 동의한 본문이 '앞으로'로 기록에서 열리면 '동의' 없이 '닫기'만 둔다(front.md F28 남은 것).
test.each([
  ['졸업생 온보딩의 경력 동의 본문', 'opt_career', false],
  ['이미 동의한 본문', 'opt_info', true],
])('%s이 기록으로 열리면 동의 버튼 없이 닫기만 둔다', async (_, kind, consent) => {
  const calls = serve({
    'GET /me': { body: { ...before, consents: { opt_info: consent } } },
    'GET /programs/gain': { body: { by_field: {}, unknown_total: 15 } },
    'GET /programs': { body: notices },
  })
  const state = { sheets: [{ name: 'terms', args: { kind, agree: true } }], load: LOAD }
  render(<App router={createMemoryRouter(routes, { initialEntries: [{ pathname: '/join', state }] })} />)
  const sheet = await screen.findByRole('dialog')
  expect(within(sheet).queryByRole('button', { name: '동의' })).toBeNull()
  expect(within(sheet).getByRole('button', { name: '닫기' })).toBeTruthy()
  expect(calls.filter((c) => c.key.startsWith('PUT'))).toEqual([])
})
