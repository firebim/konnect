import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import notices from '../../mocks/notices.json'
import profile from '../../mocks/profile.json'
import { ACCOUNT_CHANGED } from './me.ts'

// 학회 다시 묻는 창(front.md F76, v2-1106.md 3-1절, 시안 v2 askSociety). 온보딩을 마쳤는데 학회가 빈 사람이 앱을 열면 뜬다.
// hold를 주면 풀릴 때까지 답하지 않는다.
type Answer = { status?: number; body?: unknown; hold?: Promise<void> }
const empty = { ...profile, society: null }

// 가짜 서버. 'GET /me'처럼 방법과 경로마다 줄 응답이고, 부를 때 읽으므로 시험 중에 바꿀 수 있다.
function serve(answers: Record<string, Answer>) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      const a = answers[key] ?? { status: 404, body: {} }
      await a.hold
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

function open(answers: Record<string, Answer>) {
  answers = { 'GET /me': { body: empty }, 'GET /programs': { body: notices }, ...answers }
  const calls = serve(answers)
  const router = createMemoryRouter(routes, { initialEntries: ['/'] })
  render(<App router={router} />)
  return { answers, calls, router, user: userEvent.setup() }
}

const ask = () => screen.queryByRole('dialog', { name: '소속 학회를 골라 주세요' })
const SIX = ['E-bizen', 'ITIS', 'SITA', 'X-ville', '한사랑', '무소속']

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('학회가 빈 사람에게 안내·칩 여섯·저장이 있는 창이 뜨고 닫기 버튼은 없다. 고르기 전에는 저장을 누를 수 없다', async () => {
  open({})
  await waitFor(() => expect(ask()).toBeTruthy())
  const d = ask()!
  expect(within(d).getByRole('heading').textContent).toBe('소속 학회를 골라 주세요')
  expect(d.querySelector('.grip')).toBeNull()
  expect(within(d).getByText('고르면 Contact 연락처 목록과 프로필에 이름·학과·학번·학회가 보여요')).toBeTruthy()
  expect(within(d).getAllByRole('button').map((b) => b.textContent)).toEqual([...SIX, '저장'])
  expect(within(d).getByRole<HTMLButtonElement>('button', { name: '저장' }).disabled).toBe(true)
})

test('고르고 저장하면 PATCH /api/me에 me_id와 학회를 싣고, 토스트를 띄우고 닫은 뒤 내 정보를 다시 받는다', async () => {
  const { answers, calls, user } = open({ 'PATCH /me': { body: { ...profile, society: 'SITA' } } })
  await waitFor(() => expect(ask()).toBeTruthy())
  await user.click(within(ask()!).getByRole('button', { name: 'ITIS' }))
  await user.click(within(ask()!).getByRole('button', { name: 'SITA' }))
  expect(within(ask()!).getByRole('button', { name: 'SITA' }).getAttribute('aria-pressed')).toBe('true')
  answers['GET /me'] = { body: { ...profile, society: 'SITA' } }
  await user.click(within(ask()!).getByRole('button', { name: '저장' }))
  await waitFor(() => expect(ask()).toBeNull())
  expect(calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body)).toEqual([{ me_id: profile.id, society: 'SITA' }])
  expect(screen.getByText('학회를 저장했어요')).toBeTruthy()
  await waitFor(() => expect(calls.filter((c) => c.key === 'GET /me').length).toBeGreaterThanOrEqual(2))
})

test('저장하는 동안에는 다른 학회를 눌러도 고른 값이 바뀌지 않는다', async () => {
  let release!: () => void
  const hold = new Promise<void>((r) => (release = r))
  const { calls, user } = open({ 'PATCH /me': { body: { ...profile, society: 'ITIS' }, hold } })
  await waitFor(() => expect(ask()).toBeTruthy())
  await user.click(within(ask()!).getByRole('button', { name: 'ITIS' }))
  await user.click(within(ask()!).getByRole('button', { name: '저장' }))
  await user.click(within(ask()!).getByRole('button', { name: 'SITA' }))
  expect(within(ask()!).getByRole('button', { name: 'ITIS' }).getAttribute('aria-pressed')).toBe('true')
  expect(within(ask()!).getByRole('button', { name: 'SITA' }).getAttribute('aria-pressed')).toBe('false')
  release()
  await waitFor(() => expect(ask()).toBeNull())
  expect(calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body)).toEqual([{ me_id: profile.id, society: 'ITIS' }])
})

test('바깥을 누르거나 Esc로는 닫히지 않고, 휴대폰 뒤로 닫혀도 저장할 때까지 다시 뜬다', async () => {
  const { router, user } = open({})
  await waitFor(() => expect(ask()).toBeTruthy())
  await user.keyboard('{Escape}')
  expect(ask()).toBeTruthy()
  await user.click(document.querySelector('.scrim')!)
  expect(ask()).toBeTruthy()
  await act(() => router.navigate(-1))
  await waitFor(() => expect(ask()).toBeTruthy())
})

test('저장이 409 account_changed이면 알리고 창을 그대로 둔다', async () => {
  const { user } = open({ 'PATCH /me': { status: 409, body: { detail: { code: 'account_changed' } } } })
  await waitFor(() => expect(ask()).toBeTruthy())
  await user.click(within(ask()!).getByRole('button', { name: '무소속' }))
  await user.click(within(ask()!).getByRole('button', { name: '저장' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  expect(ask()).toBeTruthy()
  expect(within(ask()!).getByRole<HTMLButtonElement>('button', { name: '저장' }).disabled).toBe(false)
})

test.each([
  ['학회가 있으면', { ...profile, society: 'ITIS' }],
  ['서버가 학회 칸을 주지 않으면(서버 반영 전)', profile],
])('%s 창을 띄우지 않는다', async (_, me) => {
  open({ 'GET /me': { body: me } })
  expect(await screen.findByText(notices.items[0].title)).toBeTruthy()
  expect(ask()).toBeNull()
})
