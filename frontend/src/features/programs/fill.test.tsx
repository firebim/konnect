import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { Judgement, Me, ProgramItem } from '../../api/types.ts'
import profile from '../../mocks/profile.json'
import program from '../../mocks/program.json'

// 상세 '입력하기'와 홈 '수정'을 항목 창에 잇기(front.md F41, programs 3-1·3-5·4-4·8절, account 8절).
// 앱의 주소 표로 연다. 오늘은 한국 날짜 2026-10-19다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-19T12:00:00+09:00'))
})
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
      const got = answers[key]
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

test("상세 '입력하기'는 그 칸의 항목 창이고, 고를 때마다 판정을 물어 판정 줄과 대신 지원을 바꾼다", async () => {
  const { sent, user } = await askIncome(noIncome)
  expect(screen.getByRole('dialog').getAttribute('aria-label')).toBe('소득분위')
  expect(pill()).toBe('지원 불가')

  await user.selectOptions(income(), '5')
  await waitFor(() => expect(pill()).toBe('지원 가능'))
  expect(sent(JUDGE)).toEqual([{ income: 5 }])
  expect(screen.queryByText('소득분위를 알려주시면 판단할 수 있어요')).toBeNull()
  expect(screen.queryByText(ALT)).toBeNull()
  // 묻기만 하고 저장하지 않는다(DEC-510)
  expect(sent('PATCH /me')).toEqual([])

  // 처음 값으로 되돌리면 묻지 않고 받은 판정으로 돌아간다
  await user.selectOptions(income(), '입력 안 함')
  await waitFor(() => expect(pill()).toBe('지원 불가'))
  expect(sent(JUDGE)).toHaveLength(1)
  expect(screen.getByText(ALT)).toBeTruthy()
})

test('늦게 온 앞 응답은 버린다', async () => {
  let release = (_: Answer) => {}
  const late = new Promise<Answer>((r) => (release = r))
  const answers = [() => late, () => ({ body: ok })]
  const { sent, user } = await askIncome(noIncome, () => answers.shift()!())
  await user.selectOptions(income(), '9')
  await user.selectOptions(income(), '5')
  await waitFor(() => expect(pill()).toBe('지원 가능'))
  await act(async () => {
    release({ body: { ...ok, verdict: 'no', reason: '소득 9분위 · 8분위 이하 대상' } })
    await new Promise((r) => setTimeout(r, 20))
  })
  expect(pill()).toBe('지원 가능')
  // 창을 연 채 끝나면 시험이 끝난 뒤 저장이 실패해 토스트가 다음 시험에 남는다.
  await user.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(sent('GET /programs/41230')).toHaveLength(2))
})

test('판정을 묻지 못하면 판정을 그대로 두고 토스트도 없다(DIFF-285)', async () => {
  const { sent, user } = await askIncome(noIncome, { status: 500, body: { code: 'server_error' } })
  await user.selectOptions(income(), '5')
  await waitFor(() => expect(sent(JUDGE)).toHaveLength(1))
  expect(pill()).toBe('지원 불가')
  expect(screen.getByText('소득분위를 알려주시면 판단할 수 있어요')).toBeTruthy()
  expect(document.querySelector('.toast')).toBeNull()
})

test('창을 닫아 저장하면 상세를 다시 받는다', async () => {
  const { sent, user } = await askIncome(noIncome)
  await user.selectOptions(income(), '5')
  await user.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(sent('GET /programs/41230')).toHaveLength(2))
  expect(sent('PATCH /me')).toEqual([{ income: 5 }])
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
  posted_at: null,
  closed: false,
  views: 0,
  saved_count: 0,
  saved: false,
  notify: null,
  verdict: 'ok',
  reason: null,
})
const home = { profile_ready: true, items: [item(1, 'club'), item(2, 'sch')] }
const withPrefs = (interests: string[], purposes: string[]): Me => ({ ...student, student: { ...student.student!, interests, purposes } })
const recTitles = () => [...document.querySelectorAll('.rc-title')].map((e) => e.textContent)

test("홈 '수정'은 맞춤 추천 기준 창이고, 고를 때마다 서버에 묻지 않고 추천을 다시 계산하며, 저장하면 목록을 다시 받는다", async () => {
  const me = withPrefs(['club'], [])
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
  expect(sent('PATCH /me')).toEqual([{ interests: ['club', 'sch'] }])
})

test('고르라는 카드도 맞춤 추천 기준 창을 열고, 고르면 그 자리에 추천이 보인다', async () => {
  serve({ 'GET /me': { body: withPrefs([], []) }, 'GET /programs': { body: home } })
  const user = open('/')
  await user.click(await screen.findByRole('button', { name: /관심 분야와 참여 목적을 고르면/ }))
  const sheet = screen.getByRole('dialog')
  expect(sheet.getAttribute('aria-label')).toBe('맞춤 추천 기준')
  await user.click(within(sheet).getByRole('button', { name: '교내활동' }))
  expect(recTitles()).toEqual(['프로그램 1'])
})
