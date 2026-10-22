import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'

// 내 리뷰(front.md F48 ②, community 3-6절 '내 리뷰'). 앱의 주소 표로 연다.
afterEach(() => {
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }

// 가짜 서버. 경로마다 줄 응답이고 없는 경로는 404다. 부른 경로는 calls에 남는다.
function serve(answers: Record<string, Answer>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = /\/api(\/[^?]*)/.exec(input)?.[1] ?? input
      calls.push(path)
      const a = answers[path] ?? { status: 404, body: {} }
      return Response.json(a.body, { status: a.status ?? 200 })
    }),
  )
  return calls
}

const PAGE = '/me/reviews'
const program = (id: number, title: string) => ({ id, title, category: 'job', dept: '경영대학' })
const mine = {
  items: [
    { id: 502, program: program(41533, '겨울방학 IT 기업 현장실습생 모집'), term: '2025 겨울방학 참가', score: 4, verified: false, hidden: false, body: '기업 과제를 팀으로 풀었어요.' },
    { id: 498, program: program(41200, '여름 데이터 분석 캠프'), term: '2024 여름방학 참가', score: 2, verified: false, hidden: true, body: '일정이 자주 바뀌었어요.' },
  ],
}

function open(body: unknown, { status = 200, me = student as unknown } = {}) {
  const calls = serve({ '/me': { body: me }, [PAGE]: { status, body } })
  const router = createMemoryRouter(routes, { initialEntries: [PAGE] })
  render(<App router={router} />)
  return { calls, router }
}

const cards = () => document.querySelectorAll<HTMLAnchorElement>('.rv-card')

test('카드는 맨 위 프로그램 제목, 참여 시기, 별, 본문, 내가 작성이고 순서는 받은 그대로다', async () => {
  const { calls } = open(mine)
  await screen.findByText('겨울방학 IT 기업 현장실습생 모집')
  expect(calls).toContain(PAGE)
  expect(within(screen.getByRole('banner')).getByRole('heading', { name: '내 리뷰' })).toBeTruthy()
  const [first, second] = cards()
  expect(first.firstElementChild!.textContent).toBe('겨울방학 IT 기업 현장실습생 모집')
  expect(second.firstElementChild!.textContent).toBe('여름 데이터 분석 캠프')
  expect(within(first).getByText('2025 겨울방학 참가')).toBeTruthy()
  expect(within(first).getByRole('img', { name: '만족도 4점' }).querySelectorAll('.on')).toHaveLength(4)
  expect(within(first).getByText('기업 과제를 팀으로 풀었어요.')).toBeTruthy()
  // 쓴 사람 줄은 내 정보로 만든다. '내 리뷰' 이름표는 없다.
  expect(first.querySelector('.exp-by')!.textContent).toBe('내가 작성 · 경영정보학부 23학번')
  expect(screen.queryByText('내 리뷰', { selector: '.rv-card *' })).toBeNull()
})

test('졸업생이면 쓴 사람 줄에 졸업을 붙인다', async () => {
  open(mine, { me: alumni })
  await screen.findByText('겨울방학 IT 기업 현장실습생 모집')
  expect(cards()[0].querySelector('.exp-by')!.textContent).toBe('내가 작성 · 경영정보학부 15학번 졸업')
})

const HIDDEN = '운영팀이 숨긴 리뷰예요 · 다른 사람에게 보이지 않아요'

test('숨긴 리뷰에만 숨김 이름표를 붙인다', async () => {
  open(mine)
  await screen.findByText('겨울방학 IT 기업 현장실습생 모집')
  expect(within(cards()[1]).getByText(HIDDEN)).toBeTruthy()
  expect(screen.getAllByText(HIDDEN)).toHaveLength(1)
})

test('카드를 누르면 그 리뷰다', async () => {
  const { router } = open(mine)
  await screen.findByText('겨울방학 IT 기업 현장실습생 모집')
  await userEvent.click(cards()[1])
  expect(router.state.location.pathname).toBe('/reviews/498')
})

test('쓴 리뷰가 없으면 빈 상태다', async () => {
  open({ items: [] })
  expect(await screen.findByText('아직 작성한 리뷰가 없어요')).toBeTruthy()
  expect(screen.getByText('참여한 프로그램의 상세 화면에서 리뷰를 남길 수 있어요')).toBeTruthy()
  expect(cards()).toHaveLength(0)
})

test('받지 못하면(500) 불러오지 못했다는 안내와 다시 시도다', async () => {
  open({}, { status: 500 })
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '다시 시도' })).toBeTruthy()
})
