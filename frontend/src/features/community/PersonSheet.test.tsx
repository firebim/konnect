import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { Toaster } from '../../components/Toast.tsx'
import person from '../../mocks/person.json'
import { PersonSheet, usePersonSheet } from './PersonSheet.tsx'

// 사람 프로필 창(front.md F52, community 3-8절, 6-12절).
afterEach(() => vi.unstubAllGlobals())

// 가짜 서버는 늘 같은 답을 준다. 부른 주소는 calls에 남는다. from은 여는 곳(선배 목록 program_id, 대화방 request_id)이다.
function setup(answer: { status?: number; body?: unknown }, from?: { program_id?: number; request_id?: number }) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      calls.push(input)
      return new Response(JSON.stringify(answer.body ?? {}), {
        status: answer.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  function Screen() {
    const openPerson = usePersonSheet()
    return (
      <main>
        <button onClick={() => openPerson(2048, from)}>김선배 열기</button>
        <PersonSheet />
      </main>
    )
  }
  const router = createMemoryRouter([
    { path: '/', element: <Screen /> },
    { path: '/programs/:id', element: <p>상세</p> },
    { path: '/chat/:id', element: <p>대화방</p> },
  ])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  const user = userEvent.setup()
  return { calls, router, user, open: () => user.click(screen.getByRole('button', { name: '김선배 열기' })) }
}

const student = {
  ...person,
  person: { ...person.person, id: 1503, name: '이선배', role: 'student', department: '경영학부', adm_year: 2021 },
  career_line: '재직 중 · IT·플랫폼 · 기획',
  resp: { days: null, accept_rate: 50 },
  stats: { reviews: 2, helpful: 5, satisfied: 1 },
  score: 27,
  activities: [],
  recent_reviews: [],
  connected: false,
  button: { kind: 'request' },
}

const stats = () => within(screen.getByRole('dialog')).getAllByRole('listitem').map((li) => li.textContent)

test('선배 목록에서 열면 program_id와 함께 받고, 졸업생 프로필을 3-8절 모양으로 그린다', async () => {
  const { calls, open } = setup({ body: person }, { program_id: 41533 })
  await open()
  const dialog = await screen.findByRole('dialog', { name: '김선배 프로필' })
  expect(calls).toEqual(['/api/people/2048?program_id=41533'])
  const sheet = within(dialog)
  expect(sheet.getByText('김선배').textContent).toBe('김선배✓ 연결됨')
  // 프로필에서는 ' 졸업'을 붙이지 않는다(DIFF-315).
  sheet.getByText('경영정보학부 15학번 · 졸업생')
  sheet.getByText('보통 1일 안에 답해요 · 요청 수락률 92%')
  expect(stats()).toEqual(['1 리뷰', '1 도움이 됐어요', '3 응답', '2 24시간 안 응답', '2 응답 만족', '3 추천인', '49 점수'])
  sheet.getByRole('heading', { name: '참여한 활동' })
  sheet.getByRole('button', { name: '취업·인턴겨울방학 IT 기업 현장실습생 모집' })
  sheet.getByRole('heading', { name: '최근 리뷰' })
  sheet.getByText('5.0 · 겨울방학 IT 기업 현장실습생 모집')
  sheet.getByText('실무 데이터를 다뤄 본 경험이 취업 준비에 도움이 됐어요.')
  expect(sheet.getAllByRole('button').map((b) => b.textContent)).toEqual([
    '취업·인턴겨울방학 IT 기업 현장실습생 모집',
    '닫기',
    '대화하기',
  ])
})

test('재학생 프로필은 점수 칸이 넷이고, 경력 한 줄과 있는 응답 정보만 그리며, 빈 구역은 뺀다', async () => {
  const { calls, open } = setup({ body: student })
  await open()
  const sheet = within(await screen.findByRole('dialog', { name: '이선배 프로필' }))
  expect(calls).toEqual(['/api/people/2048'])
  expect(sheet.getByText('이선배').textContent).toBe('이선배')
  sheet.getByText('경영학부 21학번 · 재학생')
  sheet.getByText('재직 중 · IT·플랫폼 · 기획')
  sheet.getByText('요청 수락률 50%')
  expect(stats()).toEqual(['2 리뷰', '5 도움이 됐어요', '1 응답 만족', '27 점수'])
  expect(sheet.queryByRole('heading', { level: 3 })).toBeNull()
})

test('응답 정보가 없으면 그 줄을 두지 않는다', async () => {
  const { open } = setup({ body: { ...student, resp: null, career_line: null } })
  await open()
  const dialog = await screen.findByRole('dialog')
  expect(dialog.textContent).not.toMatch(/답해요|수락률|재직/)
})

test.each([
  ['request', '대화 요청', false, 'cta line'],
  ['request_locked', '대화 요청', true, 'cta'],
  ['pending', '수락 대기 중', true, 'cta'],
  ['declined', '미수락', true, 'cta'],
  ['blocked', '차단함', true, 'cta'],
  ['chat', '대화하기', false, 'cta'],
])('button.kind %s이면 오른쪽 버튼이 %s(잠김 %s)이다', async (kind, label, disabled, className) => {
  const { open } = setup({ body: { ...person, button: { kind, request_id: kind === 'chat' ? 9001 : null } } })
  await open()
  const sheet = within(await screen.findByRole('dialog'))
  const button = sheet.getByRole<HTMLButtonElement>('button', { name: label })
  expect(button.disabled).toBe(disabled)
  expect(button.className).toBe(className)
  expect(sheet.getByRole('button', { name: '닫기' }).className).toBe('cta weak')
})

test("졸업생이 보면(button.kind none) '닫기'만 둔다", async () => {
  const { open, user } = setup({ body: { ...person, button: { kind: 'none' } } })
  await open()
  const sheet = within(await screen.findByRole('dialog'))
  expect(sheet.getAllByRole('button').map((b) => b.textContent)).toEqual(['취업·인턴겨울방학 IT 기업 현장실습생 모집', '닫기'])
  await user.click(sheet.getByRole('button', { name: '닫기' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('참여한 활동을 누르면 창의 기록을 상세로 바꿔 쓴다. 상세에서 뒤로 오면 창은 닫혀 있다', async () => {
  const { open, user, router } = setup({ body: person })
  await open()
  await user.click(await screen.findByRole('button', { name: /겨울방학 IT 기업 현장실습생 모집/ }))
  screen.getByText('상세')
  expect(router.state.location.pathname).toBe('/programs/41533')
  await act(() => router.navigate(-1))
  screen.getByRole('button', { name: '김선배 열기' })
  expect(screen.queryByRole('dialog')).toBeNull()
})

test("'대화하기'를 누르면 그 대화방으로 간다", async () => {
  const { open, user, router } = setup({ body: person })
  await open()
  await user.click(await screen.findByRole('button', { name: '대화하기' }))
  screen.getByText('대화방')
  expect(router.state.location.pathname).toBe('/chat/9001')
})

test("404면 창을 열지 않고 토스트 '찾을 수 없는 사람이에요'", async () => {
  const { open } = setup({ status: 404, body: { detail: { code: 'person_not_found' } } })
  await open()
  await screen.findByText('찾을 수 없는 사람이에요')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('서버에 닿지 못하면 창을 열지 않고 공통 토스트', async () => {
  const { open } = setup({ status: 500 })
  await open()
  await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')
  expect(screen.queryByRole('dialog')).toBeNull()
})
