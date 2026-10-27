import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import student from '../../mocks/profile.json'
import reviewsEmpty from '../../mocks/reviews-empty.json'
import reviews from '../../mocks/reviews.json'

// 참여 리뷰(front.md F48 ①, community 3-2절). 앱의 주소 표로 연다.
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

const PAGE = '/programs/41533/reviews'

function open(body: unknown, { status = 200, path = PAGE } = {}) {
  const calls = serve({ '/me': { body: student }, [PAGE]: { status, body } })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return { calls, router }
}

const cards = () => document.querySelectorAll<HTMLAnchorElement>('.rv-card')
const where = (router: ReturnType<typeof open>['router']) => router.state.location.pathname + router.state.location.search

test('제목과 프로그램, 요약(평균·별·리뷰 수·추천), 안내를 보인다', async () => {
  const { calls } = open(reviews)
  expect(await screen.findByRole('heading', { level: 1, name: '참여 리뷰' })).toBeTruthy()
  expect(calls).toContain(PAGE)
  expect(screen.getByRole('heading', { level: 2, name: '겨울방학 IT 기업 현장실습생 모집' })).toBeTruthy()
  expect(screen.getByText('경영대학')).toBeTruthy()
  const hero = document.querySelector('.rv-hero')!
  // 별은 평균을 반올림한 수만큼 채운다.
  expect(within(hero as HTMLElement).getByRole('img', { name: '만족도 4.3점' }).querySelectorAll('.on')).toHaveLength(4)
  expect(hero.textContent).toBe('4.3리뷰 3개 · 참여자 3명 중 2명이 추천')
  expect(screen.getByText('리뷰는 참여자 개인의 경험이에요. 자격 요건과 일정은 공지 원문에서 확인하세요.')).toBeTruthy()
})

test('평균은 화면과 화면 읽기 모두 소수 한 자리다', async () => {
  open({ ...reviews, score_avg: 13 / 3 })
  const hero = await screen.findByRole('img', { name: '만족도 4.3점' })
  expect(hero.closest('.rv-hero')!.querySelector('b')!.textContent).toBe('4.3')
})

test('참여 시기가 비어 있는 카드는 참여 시기 글자를 그리지 않는다', async () => {
  const items = reviews.items.map((r, i) => (i === 0 ? { ...r, term: '' } : r))
  open({ ...reviews, items })
  await screen.findByRole('heading', { level: 1, name: '참여 리뷰' })
  const [first, second] = cards()
  expect(first.querySelector('.rv-term')).toBeNull()
  expect(within(first).getByText('내 리뷰')).toBeTruthy()
  expect(second.querySelector('.rv-term')!.textContent).toBe('2024 겨울방학 참가')
})

test('카드는 참여 시기, 내 리뷰 이름표, 별, 본문, 쓴 사람이고 순서는 받은 그대로다', async () => {
  open(reviews)
  await screen.findByRole('heading', { level: 1, name: '참여 리뷰' })
  const [mine, alum, gone] = cards()
  expect(within(mine).getByText('2025 겨울방학 참가')).toBeTruthy()
  expect(within(mine).getByText('내 리뷰')).toBeTruthy()
  expect(within(mine).getByRole('img', { name: '만족도 4점' }).querySelectorAll('.on')).toHaveLength(4)
  expect(within(mine).getByText('기업 과제를 팀으로 풀었어요. 중간 발표가 두 번 있었어요.')).toBeTruthy()
  // 내 리뷰는 이름 자리에 '내가 작성', 졸업생은 ' 졸업', 탈퇴한 사람은 '탈퇴한 사용자'만이다.
  expect(mine.querySelector('.exp-by')!.textContent).toBe('내가 작성 · 경영정보학부 23학번')
  expect(alum.querySelector('.exp-by')!.textContent).toBe('김선배 · 경영정보학부 15학번 졸업')
  expect(gone.querySelector('.exp-by')!.textContent).toBe('탈퇴한 사용자')
  expect(within(alum).queryByText('내 리뷰')).toBeNull()
  // 참여 인증은 11/6 전까지 없다.
  expect(screen.queryByText('✓ 참여 인증')).toBeNull()
})

test('참여 인증을 받은 리뷰에는 ✓ 참여 인증을 붙인다', async () => {
  open({ ...reviews, items: reviews.items.map((r) => ({ ...r, verified: r.id === 501 })) })
  await screen.findByRole('heading', { level: 1, name: '참여 리뷰' })
  expect(within(cards()[1]).getByText('✓ 참여 인증')).toBeTruthy()
  expect(screen.getAllByText('✓ 참여 인증')).toHaveLength(1)
})

test('카드를 누르면 그 리뷰다', async () => {
  const { router } = open(reviews)
  await screen.findByRole('heading', { level: 1, name: '참여 리뷰' })
  await userEvent.click(cards()[1])
  expect(where(router)).toBe('/reviews/501')
})

test('내 리뷰가 있으면 아래 버튼은 흐린 내 리뷰 수정하기이고 수정으로 간다', async () => {
  const { router } = open(reviews)
  const edit = await screen.findByRole('link', { name: '내 리뷰 수정하기' })
  expect(edit.className).toContain('weak')
  expect(screen.queryByRole('link', { name: '리뷰 쓰기' })).toBeNull()
  await userEvent.click(edit)
  expect(where(router)).toBe('/reviews/502/edit')
})

test('내 리뷰가 숨긴 리뷰뿐이면 흐린 내 리뷰 보기이고 리뷰로 간다', async () => {
  const { router } = open({ ...reviews, my_review_id: 498, my_review_hidden: true, items: reviews.items.filter((r) => !r.mine) })
  const view = await screen.findByRole('link', { name: '내 리뷰 보기' })
  expect(view.className).toContain('weak')
  expect(screen.queryByRole('link', { name: '내 리뷰 수정하기' })).toBeNull()
  await userEvent.click(view)
  expect(where(router)).toBe('/reviews/498')
})

test('리뷰가 없으면 빈 상태와 리뷰 쓰기이고, 요약·안내는 없다', async () => {
  const { router } = open(reviewsEmpty)
  expect(await screen.findByText('아직 리뷰가 없어요')).toBeTruthy()
  expect(screen.getByText('이 프로그램에 참여했다면 첫 리뷰를 남겨 보세요')).toBeTruthy()
  expect(document.querySelector('.rv-hero')).toBeNull()
  expect(screen.queryByText(/리뷰는 참여자 개인의 경험이에요/)).toBeNull()
  const write = screen.getByRole('link', { name: '리뷰 쓰기' })
  expect(write.className).not.toContain('weak')
  await userEvent.click(write)
  expect(where(router)).toBe('/reviews/new?program=41533')
})

test('없는 프로그램(404)이면 찾을 수 없는 화면이다', async () => {
  open({ detail: { code: 'program_not_found' } }, { status: 404 })
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
})

test('숫자가 아닌 식별자는 묻지 않고 찾을 수 없는 화면이다', async () => {
  const { calls } = open(reviews, { path: '/programs/abc/reviews' })
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(calls).not.toContain('/programs/abc/reviews')
})

test('받지 못하면(500) 불러오지 못했다는 안내와 다시 시도다', async () => {
  open({}, { status: 500 })
  expect(await screen.findByText('불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '다시 시도' })).toBeTruthy()
})
