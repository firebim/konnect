import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import { onUnauthorized } from '../../api/errors.ts'
import type { Judgement, Me, ProgramItem } from '../../api/types.ts'
import { pickOption } from '../../components/selectTestUtils.ts'
import experienceEmpty from '../../mocks/experience-empty.json'
import profile from '../../mocks/profile.json'
import program from '../../mocks/program.json'

// 상세 '입력하기'와 홈 '수정'을 항목 창에 잇기(front.md F41, programs 3-1·3-5·4-4·8절, account 8절).
// 앱의 주소 표로 연다. 오늘은 한국 날짜 2026-10-19다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-19T12:00:00+09:00'))
})
// 값을 바꾼 창을 연 채 끝나면, 가짜 fetch를 거둔 뒤 정리하며 창이 닫혀 저장이 실패하고 그 토스트가 다음 시험에 남는다.
// 그래서 그런 시험은 끝에서 처음 값으로 되돌린다(undo).
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body?: unknown }

// 가짜 서버. '방법 경로'마다 응답이고, 함수면 부를 때 불러 그 값(약속이면 풀린 값)을 준다. 없는 경로는 404다.
function serve(answers: Record<string, Answer | (() => Answer | Promise<Answer>)>) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method ?? 'GET'} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      // 상세는 참여 경험도 함께 받는다(front.md F47). 따로 주지 않으면 리뷰가 없는 값이다.
      const got = answers[key] ?? (/^GET \/programs\/\d+\/experience$/.test(key) ? { body: experienceEmpty } : undefined)
      const a = (typeof got === 'function' ? await got() : got) ?? { status: 404, body: {} }
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return (key: string) => calls.filter((c) => c.key === key).map((c) => c.body)
}

function open(path: string) {
  render(<App router={createMemoryRouter(routes, { initialEntries: [path] })} />)
  return userEvent.setup()
}

const student = profile as Me
// 소득분위를 비워 둔 재학생. 상세(mocks/program.json)는 소득분위를 묻는다.
const noIncome: Me = { ...student, student: { ...student.student!, income: null } }
const JUDGE = 'POST /programs/41230/judge'
const pill = () => document.querySelector('.verdict-pill')?.textContent
const ALT = '대신 이건 지원할 수 있어요'
// 소득분위를 넣으면 지원 가능이 되는 판정(6-6절 모양)
const ok: Judgement = {
  verdict: 'ok',
  reason: null,
  conds: [{ label: '소득 8분위 이하', state: 'pass', tone: 'any', tip: '소득 5분위' }],
  asks: [],
  alt: null,
}

async function askIncome(me: Me, judge: Answer | (() => Answer | Promise<Answer>) = { body: ok }) {
  const sent = serve({ 'GET /me': { body: me }, 'GET /programs/41230': { body: program }, [JUDGE]: judge, 'PATCH /me': { body: me } })
  const user = open('/programs/41230')
  await user.click(await screen.findByRole('button', { name: '입력하기' }))
  return { sent, user }
}
const income = () => within(screen.getByRole('dialog')).getByRole('combobox', { name: '소득분위' })
const undo = (user: ReturnType<typeof userEvent.setup>) => pickOption(user, income(), '입력 안 함')

test("상세 '입력하기'는 그 칸의 항목 창이고, 고를 때마다 판정을 물어 판정 줄과 대신 지원을 바꾼다", async () => {
  const { sent, user } = await askIncome(noIncome)
  expect(screen.getByRole('dialog').getAttribute('aria-label')).toBe('소득분위')
  expect(pill()).toBe('지원 불가')

  await pickOption(user, income(), '5')
  await waitFor(() => expect(pill()).toBe('지원 가능'))
  expect(sent(JUDGE)).toEqual([{ me_id: student.id, income: 5 }])
  expect(screen.queryByText('소득분위를 알려주시면 판단할 수 있어요')).toBeNull()
  expect(screen.queryByText(ALT)).toBeNull()
  // 묻기만 하고 저장하지 않는다(DEC-510)
  expect(sent('PATCH /me')).toEqual([])

  // 처음 값으로 되돌리면 묻지 않고 받은 판정으로 돌아간다
  await pickOption(user, income(), '입력 안 함')
  await waitFor(() => expect(pill()).toBe('지원 불가'))
  expect(sent(JUDGE)).toHaveLength(1)
  expect(screen.getByText(ALT)).toBeTruthy()
})

test('늦게 온 앞 응답은 버린다', async () => {
  let release = (_: Answer) => {}
  const late = new Promise<Answer>((r) => (release = r))
  const answers = [() => late, () => ({ body: ok })]
  const { sent, user } = await askIncome(noIncome, () => answers.shift()!())
  await pickOption(user, income(), '9')
  await pickOption(user, income(), '5')
  await waitFor(() => expect(pill()).toBe('지원 가능'))
  await act(async () => {
    release({ body: { ...ok, verdict: 'no', reason: '소득 9분위 · 8분위 이하 대상' } })
    await new Promise((r) => setTimeout(r, 20))
  })
  expect(pill()).toBe('지원 가능')
  expect(sent(JUDGE)).toHaveLength(2)
  await undo(user)
})

// 담기 값을 얹은 상세는 그릴 때마다 새 객체라 받은 상세로 견줘야 한다(F17 ②와 합침).
test('담기를 바꾼 뒤에도 고른 값의 판정이 보인다', async () => {
  const sent = serve({
    'GET /me': { body: noIncome },
    'GET /programs/41230': { body: { ...program, saved: false, notify: null, saved_count: 13 } },
    'PUT /programs/41230/save': { body: { saved: true, notify: true, saved_count: 14 } },
    [JUDGE]: { body: ok },
  })
  const user = open('/programs/41230')
  await user.click(await screen.findByRole('button', { name: '찜하고 달력에 추가하기' }))
  await waitFor(() => expect(sent('PUT /programs/41230/save')).toHaveLength(1))
  await user.click(screen.getByRole('button', { name: '입력하기' }))
  await pickOption(user, income(), '5')
  await waitFor(() => expect(pill()).toBe('지원 가능'))
  await undo(user)
  // '찜하고 달력에 추가했어요' 토스트가 다음 시험에 남지 않게 닫힐 때(1.8초)까지 기다린다.
  await waitFor(() => expect(document.querySelector('.toast')).toBeNull(), { timeout: 3000 })
})

test('판정을 묻지 못하면 판정을 그대로 두고 토스트도 없다(DIFF-285)', async () => {
  const { sent, user } = await askIncome(noIncome, { status: 500, body: { code: 'server_error' } })
  await pickOption(user, income(), '5')
  await waitFor(() => expect(sent(JUDGE)).toHaveLength(1))
  expect(pill()).toBe('지원 불가')
  expect(screen.getByText('소득분위를 알려주시면 판단할 수 있어요')).toBeTruthy()
  expect(document.querySelector('.toast')).toBeNull()
  await undo(user)
})

test('판정을 물을 때 로그인이 풀렸으면 로그인으로 보낸다(base 5-3절)', async () => {
  const { user } = await askIncome(noIncome, { status: 401, body: { detail: { code: 'not_logged_in' } } })
  const toLogin = vi.fn()
  onUnauthorized(toLogin)
  await pickOption(user, income(), '5')
  await waitFor(() => expect(toLogin).toHaveBeenCalledOnce())
  await undo(user)
})

test('판정을 물을 때 로그인 풀림이 아닌 401이면 토스트도 없다(DIFF-285)', async () => {
  const { sent, user } = await askIncome(noIncome, { status: 401 })
  await pickOption(user, income(), '5')
  await waitFor(() => expect(sent(JUDGE)).toHaveLength(1))
  expect(document.querySelector('.toast')).toBeNull()
  await undo(user)
})

test("고른 값으로 '입력하기' 줄이 없어지면 창을 닫을 때 초점은 상세 위로 간다(DIFF-304)", async () => {
  const { user } = await askIncome(noIncome)
  await pickOption(user, income(), '5')
  await waitFor(() => expect(pill()).toBe('지원 가능'))
  await user.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(document.activeElement?.className).toBe('detail-top'))
})

// 물은 판정은 물을 때의 상세에만 쓴다. 그래도 되는 까닭: '동의' 뒤 항목 창을 바꿔 여는 것도 주소를 옮기는 일이라
// 상세를 다시 받은 뒤에야 열리므로, 다시 받는 동안 고를 수 없다.
test("'동의' 뒤 항목 창은 상세를 다시 받은 뒤 열리고, 고른 값의 판정이 보인다", async () => {
  const noInfo: Me = { ...noIncome, consents: { opt_info: false } }
  // 처음 받기만 바로 주고, 다시 받기는 release까지 기다린다.
  let release = () => {}
  const gate = new Promise<void>((r) => (release = r))
  let loads = 0
  serve({
    'GET /me': { body: noInfo },
    'GET /programs/41230': async () => {
      if (loads++) await gate
      return { body: program }
    },
    'PUT /me/consents/opt_info': { body: noInfo },
    [JUDGE]: { body: ok },
  })
  const user = open('/programs/41230')
  await user.click(await screen.findByRole('button', { name: '입력하기' }))
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(loads).toBeGreaterThan(1))
  expect(screen.getByRole('dialog').getAttribute('aria-label')).toBe('지원 조건 판단용 정보 수집·이용 동의(선택)')
  release()
  await waitFor(() => expect(screen.getByRole('dialog').getAttribute('aria-label')).toBe('소득분위'))
  await pickOption(user, income(), '5')
  await waitFor(() => expect(pill()).toBe('지원 가능'))
  await undo(user)
})

test('창을 닫아 저장하면 상세를 다시 받는다', async () => {
  const { sent, user } = await askIncome(noIncome)
  await pickOption(user, income(), '5')
  await user.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(sent('GET /programs/41230')).toHaveLength(2))
  expect(sent('PATCH /me')).toEqual([{ me_id: student.id, income: 5 }])
})

test("동의하지 않았으면 '입력하기'가 동의 창을 먼저 열고, '동의'가 저장되면 상세를 다시 받는다", async () => {
  const noInfo: Me = { ...noIncome, consents: { opt_info: false } }
  const sent = serve({
    'GET /me': { body: noInfo },
    'GET /programs/41230': { body: program },
    'PUT /me/consents/opt_info': { body: noInfo },
  })
  const user = open('/programs/41230')
  await user.click(await screen.findByRole('button', { name: '입력하기' }))
  const consent = screen.getByRole('dialog')
  expect(consent.getAttribute('aria-label')).toBe('지원 조건 판단용 정보 수집·이용 동의(선택)')
  await user.click(within(consent).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(screen.getByRole('dialog').getAttribute('aria-label')).toBe('소득분위'))
  // 다시 받는 중에 창을 바꿔 열면 한 번 더 받는다(shell 4-4절 규칙 1)
  await waitFor(() => expect(sent('GET /programs/41230').length).toBeGreaterThan(1))
})

// 홈 목록: 교내활동 하나와 장학 하나. 둘 다 지원 가능이다.
const item = (id: number, category: string): ProgramItem => ({
  id,
  title: `프로그램 ${id}`,
  dept: '학생지원팀',
  category,
  summary: `요약 ${id}`,
  info: null,
  apply_start: null,
  apply_end: `2026-10-2${id}`,
  until_filled: false,
  posted_at: null,
  closed: false,
  views: 0,
  saved_count: 0,
  saved: false,
  notify: null,
  verdict: 'ok',
  reason: null,
  needs_original: false,
  original_blocked: false,
})
const home = { profile_ready: true, items: [item(1, 'club'), item(2, 'sch')] }
// 가짜 응답(profile.json)에는 옛 참여 목적이 남아 있다. 관심 분야가 비었으면 참여 목적이 있어도 고르라는 카드다.
const withPrefs = (interests: string[]): Me => ({ ...student, student: { ...student.student!, interests } })
const recTitles = () => [...document.querySelectorAll('.rc-title')].map((e) => e.textContent)

test("홈 '수정'은 맞춤 추천 기준 창이고, 고를 때마다 서버에 묻지 않고 추천을 다시 계산하며, 저장하면 목록을 다시 받는다", async () => {
  const me = withPrefs(['club'])
  const sent = serve({ 'GET /me': { body: me }, 'GET /programs': { body: home }, 'PATCH /me': { body: me } })
  const user = open('/')
  await user.click(await screen.findByRole('button', { name: '수정' }))
  const sheet = screen.getByRole('dialog')
  expect(sheet.getAttribute('aria-label')).toBe('맞춤 추천 기준')
  expect(recTitles()).toEqual(['프로그램 1'])

  await user.click(within(sheet).getByRole('button', { name: '장학' }))
  expect(recTitles()).toEqual(['프로그램 1', '프로그램 2'])
  expect(sent('GET /programs')).toHaveLength(1)

  await user.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(sent('GET /programs')).toHaveLength(2))
  expect(sent('PATCH /me')).toEqual([{ me_id: student.id, interests: ['club', 'sch'] }])
})

// 연 버튼(고르라는 카드)이 추천으로 바뀌어 없어지므로 닫으면 초점은 맞춤 추천 자리다(DIFF-304).
test('고르라는 카드도 맞춤 추천 기준 창을 열고, 고르면 그 자리에 추천이 보인다', async () => {
  const me = withPrefs([])
  serve({ 'GET /me': { body: me }, 'GET /programs': { body: home }, 'PATCH /me': { body: me } })
  const user = open('/')
  await user.click(await screen.findByRole('button', { name: /관심 분야를 고르면/ }))
  const sheet = screen.getByRole('dialog')
  expect(sheet.getAttribute('aria-label')).toBe('맞춤 추천 기준')
  await user.click(within(sheet).getByRole('button', { name: '교내활동' }))
  expect(recTitles()).toEqual(['프로그램 1'])
  await user.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(document.activeElement?.className).toBe('home-rec'))
})

test("고르다가 '수정'이 없어지면 창을 닫을 때 초점은 맞춤 추천 자리로 간다(DIFF-304)", async () => {
  const me = withPrefs(['club'])
  serve({ 'GET /me': { body: me }, 'GET /programs': { body: home }, 'PATCH /me': { body: me } })
  const user = open('/')
  await user.click(await screen.findByRole('button', { name: '수정' }))
  // 하나뿐인 관심 분야를 끄면 고르라는 카드로 바뀐다
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: '교내활동' }))
  expect(recTitles()).toEqual([])
  await user.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(document.activeElement?.className).toBe('home-rec'))
})

// me_id(programs 6-6절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭이 새 계정의 정보로 판정을 받지 않는다.
test('판정의 me_id는 상세가 붙을 때의 계정 번호다. 저장 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 번호를 싣는다', async () => {
  let got = 0
  const sent = serve({
    'GET /me': () => ({ body: { ...noIncome, id: noIncome.id + got++ } }),
    'GET /programs/41230': { body: program },
    [JUDGE]: { body: ok },
    'PATCH /me': { body: noIncome },
  })
  const user = open('/programs/41230')
  await user.click(await screen.findByRole('button', { name: '입력하기' }))
  await pickOption(user, income(), '5')
  await waitFor(() => expect(sent(JUDGE)).toHaveLength(1))
  await user.click(screen.getByRole('button', { name: '완료' })) // 저장한 뒤 내 정보를 다시 받는다(번호가 바뀐다)
  await waitFor(() => expect(sent('GET /me')).toHaveLength(2))
  await user.click(await screen.findByRole('button', { name: '입력하기' }))
  await pickOption(user, income(), '6')
  await waitFor(() => expect(sent(JUDGE)).toHaveLength(2))
  expect(sent(JUDGE)).toEqual([
    { me_id: noIncome.id, income: 5 },
    { me_id: noIncome.id, income: 6 },
  ])
  await undo(user)
})

test('판정을 물을 때 409 account_changed여도 판정을 그대로 두고 토스트도 없다(DIFF-285)', async () => {
  const { sent, user } = await askIncome(noIncome, { status: 409, body: { detail: { code: 'account_changed' } } })
  await pickOption(user, income(), '5')
  await waitFor(() => expect(sent(JUDGE)).toHaveLength(1))
  expect(pill()).toBe('지원 불가')
  expect(document.querySelector('.toast')).toBeNull()
  await undo(user)
})
