import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import asker from '../../mocks/person-asker.json'
import person from '../../mocks/person.json'
import student from '../../mocks/profile.json'

// 대화방에서 여는 사람 프로필 화면(front.md F94, v2-1106.md 11-4절, 시안 v2 user). 앱의 주소 표로 연다. 오늘은 2026-10-29다.
afterEach(() => {
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }

// 가짜 서버. 경로마다 줄 응답이고 없는 경로는 404다. 부른 주소(물음 칸 포함)는 calls에 남는다.
function serve(answers: Record<string, Answer>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = /\/api(\/.*)$/.exec(input)?.[1] ?? input
      calls.push(url)
      const a = answers[url.split('?')[0]] ?? { status: 404, body: { detail: { code: 'person_not_found' } } }
      return Response.json(a.body, { status: a.status ?? 200 })
    }),
  )
  return calls
}

function open(path: string, answers: Record<string, Answer>) {
  const calls = serve({ '/me': { body: student }, ...answers })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return { calls, router }
}

const sections = () => [...document.querySelectorAll('main.up section.section')].map((s) => s.querySelector('h2')!.textContent)

test('사진과 숫자 세 칸 → 이름·소개·학적 → 정보 → 나에게 문의한 활동 → 참여한 활동 → 쓴 리뷰 순이다', async () => {
  const { calls } = open('/people/1031', { '/people/1031': { body: asker } })
  expect(await screen.findByRole('heading', { level: 1, name: '프로필' })).toBeTruthy()
  expect(calls).toContain('/people/1031')
  const stats = [...document.querySelectorAll('.up-stats > div')].map((d) => d.textContent)
  expect(stats).toEqual(['2쓴 리뷰', '3도움이 됐어요', '0답변'])
  expect(screen.getByRole('heading', { level: 2, name: '박후배' })).toBeTruthy()
  expect(screen.queryByText('✓ 연결됨')).toBeNull()
  expect(document.querySelector('.up-intro')!.textContent).toBe('데이터 분석 직무를 준비하고 있어요')
  expect(document.querySelector('.up-sub')!.textContent).toBe('경영정보학부 24학번 · 재학생')
  const kv = [...document.querySelectorAll('.kv dt, .kv dd')].map((e) => e.textContent)
  expect(kv).toEqual(['학년', '3학년', '소속 학회', 'SITA', '희망 진로', '데이터 분석가'])
  expect(sections()).toEqual(['정보', '나에게 문의한 활동', '참여한 활동', '쓴 리뷰 2개'])
  const cards = [...document.querySelectorAll<HTMLAnchorElement>('.rv-card')]
  expect(cards.map((c) => c.getAttribute('href'))).toEqual(['/reviews/511', '/reviews/507'])
  expect(within(cards[0]).getByText('추천해요')).toBeTruthy()
  expect(within(cards[0]).getByText('출국 전 비자 서류를 일찍 챙기세요.')).toBeTruthy()
  expect(within(cards[1]).getByText('추천 안 해요')).toBeTruthy()
  expect(cards[1].querySelector('.exp-tip')).toBeNull()
})

test('졸업생은 학년이 졸업생, 경력 칸이고 응답 정보가 보인다. 대화방에서 연 연결된 사람은 연결됨이다', async () => {
  const { calls } = open('/people/2048?request_id=9001', { '/people/2048': { body: person } })
  expect(await screen.findByRole('heading', { level: 2, name: /김선배/ })).toBeTruthy()
  expect(calls).toContain('/people/2048?request_id=9001')
  expect(screen.getByText('✓ 연결됨')).toBeTruthy()
  expect(document.querySelector('.up-sub')!.textContent).toBe('경영정보학부 15학번 · 졸업생')
  expect(screen.getByText('보통 1일 안에 답해요 · 요청 수락률 92%')).toBeTruthy()
  const kv = [...document.querySelectorAll('.kv dt, .kv dd')].map((e) => e.textContent)
  expect(kv).toEqual(['학년', '졸업생', '소속 학회', 'ITIS', '경력', '입력 안 함'])
  // 문의한 활동이 없으면 그 구역이 없다
  expect(sections()).toEqual(['정보', '참여한 활동', '쓴 리뷰 1개'])
})

test('값이 없으면 입력 안 함·아직 참여한 활동이 없어요·아직 쓴 리뷰가 없어요다', async () => {
  const empty = { ...asker, society: null, intro: null, wish: null, activities: [], reviews: [], asked: [], recent_reviews: [] }
  open('/people/1031', { '/people/1031': { body: empty } })
  expect(await screen.findByText('아직 참여한 활동이 없어요')).toBeTruthy()
  expect(screen.getByText('아직 쓴 리뷰가 없어요')).toBeTruthy()
  expect(sections()).toEqual(['정보', '참여한 활동', '쓴 리뷰 0개'])
  const dd = [...document.querySelectorAll('.kv dd')].map((e) => e.textContent)
  expect(dd).toEqual(['3학년', '입력 안 함', '입력 안 함'])
})

test('참여한 활동과 나에게 문의한 활동을 누르면 프로그램 상세로 간다', async () => {
  const { router } = open('/people/1031', { '/people/1031': { body: asker } })
  const acts = await screen.findAllByRole('button', { name: /겨울방학 IT 기업 현장실습생 모집|2026 하계 해외 단기 연수/ })
  expect(acts).toHaveLength(2)
  await userEvent.click(acts[1])
  expect(router.state.location.pathname).toBe('/programs/30122')
})

test("없는 사람(404)은 '프로필을 찾을 수 없어요'다", async () => {
  open('/people/9999', {})
  expect(await screen.findByText('프로필을 찾을 수 없어요')).toBeTruthy()
})

test("숫자가 아닌 번호는 부르지 않고 '프로필을 찾을 수 없어요'다", async () => {
  const { calls } = open('/people/abc', {})
  expect(await screen.findByText('프로필을 찾을 수 없어요')).toBeTruthy()
  expect(calls.some((c) => c.startsWith('/people'))).toBe(false)
})

test('S73 전 서버처럼 reviews·asked 칸이 없어도 화면이 멈추지 않고 빈 구역으로 보인다', async () => {
  const { reviews: _r, asked: _a, ...old } = asker
  open('/people/1031', { '/people/1031': { body: old } })
  expect(await screen.findByText('아직 쓴 리뷰가 없어요')).toBeTruthy()
  expect(sections()).toEqual(['정보', '참여한 활동', '쓴 리뷰 0개'])
})
