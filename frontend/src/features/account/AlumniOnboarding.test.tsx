import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import { pickOption, shown } from '../../components/selectTestUtils.ts'
import { LOAD } from '../../components/Sheet.tsx'
import alumni from '../../mocks/profile-alumni.json'

// 졸업생 온보딩(front.md F34, account 3-6절, 6-6절). 온보딩 전 내 정보로 /join을 열어 본다.
type Answer = { status?: number; body?: unknown }
type Consents = { opt_career: boolean; alumni_share: boolean }
const before = { ...alumni, name: null, onboarded: false, society: null }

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

function open(answers: Record<string, Answer>, consents: Consents = { opt_career: true, alumni_share: false }) {
  answers = { 'GET /me': { body: { ...before, consents } }, ...answers }
  const calls = serve(answers)
  const router = createMemoryRouter(routes, { initialEntries: ['/join'] })
  render(<App router={router} />)
  return { answers, calls, router, user: userEvent.setup() }
}

// 제목은 두 줄이다
const screenReady = () => screen.findByRole('heading', { name: /^학적 정보를\s알려주세요$/ })
const start = () => screen.getByRole<HTMLButtonElement>('button', { name: '시작하기' })
const posted = (calls: { key: string; body: unknown }[]) => calls.filter((c) => c.key === 'POST /me/onboarding')

// 필수(이름, 입학년도, 졸업년도, 학회)를 채운다.
async function fillRequired(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByRole('textbox', { name: '이름' }), '김선배')
  await pickOption(user, screen.getByRole('combobox', { name: '입학년도' }), '2015')
  await pickOption(user, screen.getByRole('combobox', { name: '졸업년도' }), '2021')
  await user.click(within(screen.getByRole('group', { name: '학회' })).getByRole('button', { name: '한사랑' }))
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

test('이름·입학년도·졸업년도와 경력, 맨 아래 추천인이 있고, 졸업 달은 묻지 않는다', async () => {
  open({})
  await screenReady()
  expect(screen.getByText("후배에게 '경영정보학부 22학번'처럼 보여요")).toBeTruthy()
  expect(screen.getByRole('textbox', { name: '이름' })).toBeTruthy()
  expect(shown(screen.getByRole('combobox', { name: '입학년도' }))).toBe('선택')
  expect(shown(screen.getByRole('combobox', { name: '졸업년도' }))).toBe('선택')
  expect(screen.queryByRole('combobox', { name: '졸업 달' })).toBeNull()
  expect(screen.getByRole('heading', { name: '경력' })).toBeTruthy()
  expect(screen.getByText('지금 무엇을 하고 있나요 (선택)')).toBeTruthy()
  // 동문 정보 제공에 동의하지 않았으면 연차·이전 경력 자리에 안내다
  expect(screen.getByText('연차·이전 경력은 동문 정보 학과 제공에도 동의하면 입력할 수 있어요')).toBeTruthy()
  expect(screen.getByRole('heading', { name: '추천인 (선택)' })).toBeTruthy()
})

test('필수를 채우고 경력이 올바라야 시작하기를 누를 수 있고, 누르면 경험 나누기와 환영 인사(선배님)다', async () => {
  const { answers, calls, router, user } = open({ 'POST /me/onboarding': { body: alumni } })
  await screenReady()
  expect(start().disabled).toBe(true)
  await fillRequired(user)
  expect(start().disabled).toBe(false)

  await user.click(screen.getByRole('button', { name: '재직 중' }))
  await pickOption(user, screen.getByRole('combobox', { name: '업종' }), '기타')
  // '기타'를 고르고 적지 않았으면 막힌다
  expect(start().disabled).toBe(true)
  await user.type(screen.getByRole('textbox', { name: '기타 업종' }), ' 핀테크 ')
  expect(start().disabled).toBe(false)
  await user.click(screen.getByRole('button', { name: '기획' }))

  answers['GET /me'] = { body: alumni }
  // 고르기 창을 열고 닫은 기록은 빼고, 시작하기를 누른 뒤의 이동만 본다
  const moves = record(router)
  await user.click(start())
  const welcome = await screen.findByRole('dialog', { name: '환영 인사' })
  expect(within(welcome).getByRole('heading').textContent).toBe('국민대학교 경영정보학부\n선배님 환영합니다!')
  // 졸업 달은 보내지 않고, 추천인을 고르지 않았으면 null이다
  expect(posted(calls).map((c) => c.body)).toEqual([
    {
      me_id: alumni.id,
      name: '김선배',
      adm_year: 2015,
      grad_year: 2021,
      society: '한사랑',
      career: { status: '재직 중', industry: '기타', industry_etc: '핀테크', jobs: ['기획'], job_etc: null, years: null, prev: null },
      referrer_id: null,
    },
  ])
  // 졸업생 첫 탭으로 바로 간다. 홈을 거치면 졸업생에게 403인 홈 목록을 받는다.
  expect(moves).toEqual(['REPLACE /share', 'PUSH /share'])
  expect(calls.map((c) => c.key)).not.toContain('GET /programs')
})

test('졸업년도 아래에 필수 학회 칩 여섯이 있고, 학회를 고르지 않으면 시작하기를 누를 수 없다', async () => {
  const { user } = open({})
  await screenReady()
  const group = screen.getByRole('group', { name: '학회' })
  expect(within(group).getAllByRole('button').map((b) => b.textContent)).toEqual(['E-bizen', 'ITIS', 'SITA', 'X-ville', '한사랑', '무소속'])
  expect(document.getElementById(group.getAttribute('aria-labelledby')!)?.querySelector('.req')).toBeTruthy()
  // v2 순서: 졸업년도 → 학회 → 경력
  const grad = screen.getByRole('combobox', { name: '졸업년도' })
  const career = screen.getByRole('heading', { name: '경력' })
  expect(grad.compareDocumentPosition(group) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(group.compareDocumentPosition(career) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  await user.type(screen.getByRole('textbox', { name: '이름' }), '김선배')
  await pickOption(user, screen.getByRole('combobox', { name: '입학년도' }), '2015')
  await pickOption(user, screen.getByRole('combobox', { name: '졸업년도' }), '2021')
  expect(start().disabled).toBe(true)
  await user.click(within(group).getByRole('button', { name: 'E-bizen' }))
  expect(start().disabled).toBe(false)
})

test('경력 정보 수집에 동의하지 않았으면 안내와 동의하기이고, 동의하면 그 자리에 경력 칸이 펼쳐진다', async () => {
  const consents = { opt_career: false, alumni_share: false }
  const { calls, user } = open({ 'PUT /me/consents/opt_career': { body: { ...before, consents } } }, consents)
  await screenReady()
  expect(screen.getByText('졸업생 경력 정보 수집에 동의하지 않아 받지 않아요')).toBeTruthy()
  expect(screen.queryByText('지금 무엇을 하고 있나요 (선택)')).toBeNull()

  await user.click(screen.getByRole('button', { name: '동의하기' }))
  const sheet = await screen.findByRole('dialog', { name: '졸업생 경력 정보 수집·이용 동의(선택)' })
  await user.click(within(sheet).getByRole('button', { name: '동의' }))
  expect(await screen.findByText('지금 무엇을 하고 있나요 (선택)')).toBeTruthy()
  expect(calls.find((c) => c.key === 'PUT /me/consents/opt_career')?.body).toEqual({ me_id: alumni.id, agreed: true })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  // 창이 돌려줄 '동의하기'가 사라졌으므로, 창이 닫힌 뒤 초점을 경력 제목으로 옮긴다
  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('heading', { name: '경력' })))
})

test('경력 정보 수집에 동의하지 않았으면 경력은 null로 보낸다', async () => {
  const { answers, calls, user } = open({ 'POST /me/onboarding': { body: alumni } }, { opt_career: false, alumni_share: false })
  await screenReady()
  await fillRequired(user)
  answers['GET /me'] = { body: alumni }
  await user.click(start())
  await screen.findByRole('dialog', { name: '환영 인사' })
  expect(posted(calls)[0].body).toMatchObject({ career: null, referrer_id: null })
})

// 추천인 칸(front.md F59, community 3-19절). 고른 사람 번호를 referrer_id로 보낸다.
const REF = { id: 3001, name: '김선배', department: '경영정보학부', adm_year: 2012 }

async function findReferrer(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByRole('textbox', { name: '추천인 입학년도' }), '2012')
  await user.type(screen.getByRole('textbox', { name: '추천인 이름' }), '김선배')
  await user.click(screen.getByRole('button', { name: '찾기' }))
}

test('추천인을 찾아 한 명이면 그 사람 번호를 referrer_id로 보낸다', async () => {
  const { answers, calls, user } = open({
    'POST /referrers/search': { body: { items: [REF], left: 9 } },
    'POST /me/onboarding': { body: alumni },
  })
  await screenReady()
  await fillRequired(user)
  await findReferrer(user)
  await screen.findByText('✓ 김선배 · 경영정보학부 12학번 졸업')
  answers['GET /me'] = { body: alumni }
  await user.click(start())
  await screen.findByRole('dialog', { name: '환영 인사' })
  expect(posted(calls)[0].body).toMatchObject({ referrer_id: 3001 })
})

test('추천인 찾기 요청에는 내 계정 번호를 me_id로 싣는다', async () => {
  const { calls, user } = open({ 'POST /referrers/search': { body: { items: [REF], left: 9 } } })
  await screenReady()
  await findReferrer(user)
  await screen.findByText('✓ 김선배 · 경영정보학부 12학번 졸업')
  expect(calls.find((c) => c.key === 'POST /referrers/search')?.body).toEqual({ me_id: alumni.id, adm_year: 2012, name: '김선배' })
})

test('여럿을 찾고 고르지 않았거나 고른 뒤 칸을 고쳤으면 referrer_id는 null이다', async () => {
  const { answers, calls, user } = open({
    'POST /referrers/search': { body: { items: [REF, { ...REF, id: 3002, department: '경영학부' }], left: 8 } },
    'POST /me/onboarding': { body: alumni },
  })
  await screenReady()
  await fillRequired(user)
  await findReferrer(user)
  await user.click(await screen.findByRole('button', { name: '김선배 · 경영학부 12학번 졸업' }))
  expect(screen.getByText('✓ 김선배 · 경영학부 12학번 졸업')).toBeTruthy()
  // 고른 뒤 칸을 고치면 고른 사람이 지워진다. 다시 찾되 고르지 않는다
  await user.type(screen.getByRole('textbox', { name: '추천인 이름' }), '님')
  await user.click(screen.getByRole('button', { name: '찾기' }))
  await screen.findByRole('button', { name: '김선배 · 경영정보학부 12학번 졸업' })
  answers['GET /me'] = { body: alumni }
  await user.click(start())
  await screen.findByRole('dialog', { name: '환영 인사' })
  expect(posted(calls)[0].body).toMatchObject({ referrer_id: null })
})

test('동문 정보 제공에도 동의하면 연차와 이전 경력을 받는다', async () => {
  const { answers, calls, user } = open({
    'PUT /me/consents/alumni_share': { body: before },
    'POST /me/onboarding': { body: alumni },
  })
  await screenReady()
  await fillRequired(user)
  await user.click(screen.getByRole('button', { name: '재직 중' }))
  await user.click(screen.getByRole('button', { name: '동의하기' }))
  const sheet = await screen.findByRole('dialog', { name: '동문 정보 학과 제공 동의(선택)' })
  await user.click(within(sheet).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(calls.find((c) => c.key === 'PUT /me/consents/alumni_share')?.body).toEqual({ me_id: alumni.id, agreed: true })
  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('heading', { name: '경력' })))

  await user.click(screen.getByRole('button', { name: '4~7년 차' }))
  await user.click(screen.getByRole('button', { name: '+ 이전 경력 추가 (선택)' }))
  await pickOption(user, screen.getAllByRole('combobox', { name: '업종' })[1], '금융')
  answers['GET /me'] = { body: alumni }
  await user.click(start())
  await screen.findByRole('dialog', { name: '환영 인사' })
  expect(posted(calls)[0].body).toMatchObject({
    career: {
      status: '재직 중',
      years: '4~7년 차',
      prev: { industry: '금융', industry_etc: null, jobs: [], job_etc: null },
    },
  })
})

test.each([
  ['500', { status: 500 }, '저장하지 못했어요. 다시 시도해 주세요'],
  ['403 consent_required', { status: 403, body: { detail: { code: 'consent_required', consent: 'alumni_share' } } }, '입력한 값을 확인해 주세요'],
  ['422', { status: 422, body: { detail: [] } }, '입력한 값을 확인해 주세요'],
  ['400 bad_referrer', { status: 400, body: { detail: { code: 'bad_referrer' } } }, '추천인을 다시 확인해 주세요'],
])('%s면 토스트 "%s"를 띄우고 화면 값은 그대로 둔다', async (_, answer, message) => {
  const { router, user } = open({ 'POST /me/onboarding': answer })
  await screenReady()
  await fillRequired(user)
  await user.click(start())
  expect(await screen.findByText(message)).toBeTruthy()
  expect((screen.getByRole('textbox', { name: '이름' }) as HTMLInputElement).value).toBe('김선배')
  expect(start().disabled).toBe(false)
  expect(router.state.location.pathname).toBe('/join')
})

test('이미 온보딩을 마쳤으면(409) 환영 인사 없이 첫 탭(경험 나누기)으로 바로 간다', async () => {
  const { answers, calls, router, user } = open({
    'POST /me/onboarding': { status: 409, body: { detail: { code: 'already_onboarded' } } },
  })
  await screenReady()
  await fillRequired(user)
  answers['GET /me'] = { body: alumni }
  // 고르기 창을 열고 닫은 기록은 빼고, 시작하기를 누른 뒤의 이동만 본다
  const moves = record(router)
  await user.click(start())
  await waitFor(() => expect(router.state.location.pathname).toBe('/share'))
  expect(screen.queryByRole('dialog')).toBeNull()
  // 홈을 거치면 졸업생에게 403인 홈 목록을 받는다
  expect(moves).toEqual(['REPLACE /share'])
  expect(calls.map((c) => c.key)).not.toContain('GET /programs')
})

// 동의를 저장하는 동안 휴대폰 뒤로로 본문 창이 먼저 닫혀도, 저장되면 사라진 '동의하기' 대신 경력 제목에 초점을 둔다.
test('동의 창이 먼저 닫혀도 동의가 저장되면 초점을 경력 제목으로 옮긴다', async () => {
  const consents = { opt_career: false, alumni_share: false }
  const { router, user } = open({ 'PUT /me/consents/opt_career': { body: { ...before, consents } } }, consents)
  const release = hold('PUT /me/consents/opt_career')
  await screenReady()
  await user.click(screen.getByRole('button', { name: '동의하기' }))
  const sheet = await screen.findByRole('dialog', { name: '졸업생 경력 정보 수집·이용 동의(선택)' })
  await user.click(within(sheet).getByRole('button', { name: '동의' }))
  await act(() => router.navigate(-1))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  release()
  expect(await screen.findByText('지금 무엇을 하고 있나요 (선택)')).toBeTruthy()
  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('heading', { name: '경력' })))
})

// 처음부터는 재학생 온보딩과 같다(F33 ②). 재학생 시험이 갈래를 다 보고, 여기서는 졸업생에게도 있는지만 본다.
const back = () => screen.getByRole<HTMLButtonElement>('button', { name: '이전' })
const restartDialog = () => screen.findByRole('dialog', { name: '처음부터 다시 할까요?' })

test("'<' → '처음부터'면 계정을 지우고 로그인 처음 상태로 간다", async () => {
  const { answers, calls, router, user } = open({ 'POST /me/restart': { status: 204 } })
  const moves = record(router)
  await screenReady()
  await user.click(back())
  answers['GET /me'] = { status: 401, body: { detail: { code: 'not_logged_in' } } }
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  expect(await screen.findByRole('heading', { name: /^구글 이메일로\s시작해요$/ })).toBeTruthy()
  expect(calls.map((c) => c.key)).toContain('POST /me/restart')
  expect(moves).toEqual(['PUSH /join', 'POP /join', 'REPLACE /login'])
})

test("'처음부터'는 화면이 아는 내 계정 번호(me_id)를 싣는다(account 6-9절)", async () => {
  const { answers, calls, user } = open({ 'POST /me/restart': { status: 204 } })
  await screenReady()
  await user.click(back())
  answers['GET /me'] = { status: 401, body: { detail: { code: 'not_logged_in' } } }
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  await waitFor(() => expect(calls.filter((c) => c.key === 'POST /me/restart').map((c) => c.body)).toEqual([{ me_id: alumni.id }]))
})

test("다른 창에서 이미 온보딩을 마쳐 '처음부터'가 409면 첫 탭(경험 나누기)으로 바로 간다", async () => {
  const { answers, calls, router, user } = open({
    'POST /me/restart': { status: 409, body: { detail: { code: 'already_onboarded' } } },
  })
  const moves = record(router)
  await screenReady()
  await user.click(back())
  answers['GET /me'] = { body: alumni }
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  await waitFor(() => expect(moves).toEqual(['PUSH /join', 'POP /join', 'REPLACE /share']))
  expect(calls.map((c) => c.key)).not.toContain('GET /programs')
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

// 동의 창이 열린 채 끝나면 창의 기록만 바뀌어 온보딩 기록이 남는다
test.each([
  ['경력 정보 수집', { opt_career: false, alumni_share: false }],
  ['동문 정보 제공', { opt_career: true, alumni_share: false }],
])("처리하는 동안 뒤로 창을 닫아도 '시작하기'와 '<', %s의 '동의하기'는 잠겨 있고, 실패하면 풀린다", async (_, consents) => {
  const { router, user } = open({ 'POST /me/restart': { status: 500 } }, consents)
  const agree = () => screen.getByRole<HTMLButtonElement>('button', { name: '동의하기' })
  const release = hold('POST /me/restart')
  await screenReady()
  await fillRequired(user)
  await user.click(back())
  await user.click(within(await restartDialog()).getByRole('button', { name: '처음부터' }))
  await act(() => router.navigate(-1))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(start().disabled).toBe(true)
  expect(back().disabled).toBe(true)
  expect(agree().disabled).toBe(true)
  release()
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  await waitFor(() => expect(start().disabled).toBe(false))
  expect(back().disabled).toBe(false)
  expect(agree().disabled).toBe(false)
})

// 같은 /join의 재학생 온보딩이 연 본문이나 이미 동의한 본문이 '앞으로'로 기록에서 열리면 '동의' 없이 '닫기'만 둔다(front.md F28 남은 것).
test.each([
  ['재학생 온보딩의 [선택] 동의 본문', 'opt_info', { opt_career: false, alumni_share: false }],
  ['이미 동의한 경력 본문', 'opt_career', { opt_career: true, alumni_share: false }],
  ['이미 동의한 동문 정보 제공 본문', 'alumni_share', { opt_career: true, alumni_share: true }],
])('%s이 기록으로 열리면 동의 버튼 없이 닫기만 둔다', async (_, kind, consents) => {
  const calls = serve({ 'GET /me': { body: { ...before, consents } } })
  const state = { sheets: [{ name: 'terms', args: { kind, agree: true } }], load: LOAD }
  render(<App router={createMemoryRouter(routes, { initialEntries: [{ pathname: '/join', state }] })} />)
  const sheet = await screen.findByRole('dialog')
  expect(within(sheet).queryByRole('button', { name: '동의' })).toBeNull()
  expect(within(sheet).getByRole('button', { name: '닫기' })).toBeTruthy()
  expect(calls.filter((c) => c.key.startsWith('PUT'))).toEqual([])
})
