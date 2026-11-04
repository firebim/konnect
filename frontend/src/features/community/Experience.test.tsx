import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import experienceEmpty from '../../mocks/experience-empty.json'
import experience from '../../mocks/experience.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import programAlumni from '../../mocks/program-alumni.json'
import program from '../../mocks/program.json'
import reviews from '../../mocks/reviews.json'

// 상세 제목 아래 참여 경험 한 줄(front.md F47·F67, 시안 v2 detail의 revLine). 앱의 주소 표로 연다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-19T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown } | Promise<{ status?: number; body: unknown }>

// 가짜 서버. 경로마다 줄 응답이고 없는 경로는 404다. 부른 경로는 calls에 남는다.
function serve(answers: Record<string, Answer>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = /\/api(\/[^?]*)/.exec(input)?.[1] ?? input
      calls.push(path)
      const a = (await answers[path]) ?? { status: 404, body: {} }
      return new Response(JSON.stringify(a.body), {
        status: a.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return calls
}

const PROGRAM = '/programs/41230'
const EXPERIENCE = '/programs/41230/experience'

function open(answers: Record<string, Answer>) {
  const calls = serve(answers)
  const router = createMemoryRouter(routes, { initialEntries: [PROGRAM] })
  render(<App router={router} />)
  return { calls, router }
}

// 참여 리뷰로 옮기는 시험이 그 화면을 그리도록 참여 리뷰 응답도 둔다.
const REVIEWS_ANSWER = { '/programs/41230/reviews': { body: reviews } }
const asStudent = (exp: unknown) =>
  open({ '/me': { body: student }, [PROGRAM]: { body: program }, [EXPERIENCE]: { body: exp }, ...REVIEWS_ANSWER })
const asAlumni = (exp: unknown) =>
  open({ '/me': { body: alumni }, [PROGRAM]: { body: programAlumni }, [EXPERIENCE]: { body: exp }, ...REVIEWS_ANSWER })
const title = () => screen.findByRole('heading', { level: 1, name: program.title })
const row = () => document.querySelector<HTMLElement>('.rev-row')!
// 왼쪽(참여 리뷰로)과 오른쪽(선배 목록으로) 링크
const left = () => row().querySelectorAll<HTMLElement>('.rev-line')[0]
const right = () => row().querySelectorAll<HTMLElement>('.rev-line')[1]

// 받기
test('상세는 프로그램과 참여 경험을 함께 받는다(하나가 끝나기 전에 둘 다 부른다)', async () => {
  let answer!: (a: { body: unknown }) => void
  const late = new Promise<{ body: unknown }>((resolve) => (answer = resolve))
  const { calls } = open({ '/me': { body: student }, [PROGRAM]: late, [EXPERIENCE]: { body: experience } })
  await waitFor(() => expect(calls).toContain(EXPERIENCE))
  expect(calls).toContain(PROGRAM)
  answer({ body: program })
  await title()
  expect(row().textContent).toBe('4.3 · 리뷰 3선배 2명에게 질문')
})

test.each([
  ['참여 경험', { [PROGRAM]: { body: program }, [EXPERIENCE]: { status: 500, body: {} } }],
  ['프로그램', { [PROGRAM]: { status: 500, body: {} }, [EXPERIENCE]: { body: experience } }],
])('%s을 받지 못하면(500) 화면 전체가 불러오지 못했다는 안내와 다시 시도다', async (_, answers) => {
  open({ '/me': { body: student }, ...answers })
  expect(await screen.findByText('프로그램을 불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '다시 시도' })).toBeTruthy()
  expect(screen.queryByRole('heading', { level: 1, name: program.title })).toBeNull()
  expect(document.querySelector('.rev-row')).toBeNull()
})

test('참여 경험이 404 program_not_found면 찾을 수 없는 화면이다', async () => {
  open({ '/me': { body: student }, [PROGRAM]: { body: program }, [EXPERIENCE]: { status: 404, body: { detail: { code: 'program_not_found' } } } })
  expect(await screen.findByRole('heading', { name: '찾을 수 없는 화면이에요' })).toBeTruthy()
})

// 자리(shell 3-4절, v2 detail): 한 줄은 제목과 모집 기간 사이이고 아래쪽 참여 경험 묶음은 없다
test.each([
  ['재학생', asStudent, ['공지 요약', '대신 이건 지원할 수 있어요', '준비할 것']],
  ['졸업생', asAlumni, ['공지 요약']],
])('%s: 참여 경험 한 줄은 제목 바로 아래 한 번뿐이고 참여 경험 구역이 없다', async (_, as, heads) => {
  as(experience)
  await title()
  const top = [...document.querySelector('.detail-top')!.children].map((e) => e.className)
  expect(top.indexOf('rev-row')).toBe(top.indexOf('title') + 1)
  expect(top[top.indexOf('rev-row') + 1]).toBe('label')
  expect([...document.querySelectorAll('.detail h2')].map((h) => h.textContent)).toEqual(heads)
  expect(screen.queryByText('참여 경험')).toBeNull()
  expect(document.querySelectorAll('.rev-row')).toHaveLength(1)
  // 평점·리뷰·선배는 이 한 줄에만 있다(아래 묶음의 '만족도'·팁·'질문하기'·'보기'가 없다)
  expect(screen.queryByText(experience.tip, { exact: false })).toBeNull()
  expect(screen.queryByRole('link', { name: /^(질문하기|보기|리뷰 모두 보기)$/ })).toBeNull()
})

// 한 줄의 글(v2 revLine)
test('재학생: 왼쪽은 별과 평균(소수 한 자리) · 리뷰 N과 ›, 화면 읽기는 만족도로 읽는다. 오른쪽은 선배 N명에게 질문과 ›이다', async () => {
  asStudent({ ...experience, score_avg: 5 })
  await title()
  const l = screen.getByRole('link', { name: '만족도 5.0 · 리뷰 3' })
  expect(l).toBe(left())
  expect(l.textContent).toBe('5.0 · 리뷰 3')
  expect(l.querySelector('.rv-star svg')).toBeTruthy()
  expect(l.querySelector('svg.chev')).toBeTruthy()
  expect(right().textContent).toBe('선배 2명에게 질문')
  expect(right().querySelector('svg.chev')).toBeTruthy()
  // 둘 사이는 화면 읽기가 건너뛰는 세로선이다
  expect(left().nextElementSibling?.className).toBe('rev-sep')
  expect(left().nextElementSibling?.getAttribute('aria-hidden')).toBe('true')
})

test.each([
  ['재학생', '리뷰가 없으면 왼쪽은 아직 리뷰가 없어요', { ...experienceEmpty, people_count: 1 }, '아직 리뷰가 없어요', '선배 1명에게 질문'],
  ['재학생', '선배가 없으면 오른쪽과 세로선을 뺀다', { ...experience, people_count: 0 }, '4.3 · 리뷰 3', undefined],
  ['재학생', '리뷰도 선배도 없으면 왼쪽만', experienceEmpty, '아직 리뷰가 없어요', undefined],
  ['졸업생', '오른쪽은 경험한 사람 N명', experience, '4.3 · 리뷰 3', '경험한 사람 2명'],
  ['졸업생', '리뷰가 없으면 왼쪽은 리뷰 쓰기', { ...experienceEmpty, people_count: 1 }, '리뷰 쓰기', '경험한 사람 1명'],
  ['졸업생', '리뷰도 사람도 없으면 리뷰 쓰기만', experienceEmpty, '리뷰 쓰기', undefined],
])('%s 한 줄: %s', async (who, _, exp, l, r) => {
  if (who === '재학생') asStudent(exp)
  else asAlumni(exp)
  await title()
  expect(left().textContent).toBe(l)
  expect(left().querySelector('.rv-star')).toBe(exp.review_count ? left().firstElementChild : null)
  expect(right()?.textContent).toBe(r)
  expect(row().querySelector('.rev-sep')).toBe(r ? left().nextElementSibling : null)
})

// 이동(shell 3-4절): 새 기록을 쌓고, 뒤로 가면 상세다. 선배 화면은 생기기 전이라 빈 자리다.
const REVIEWS = '/programs/41230/reviews'
const SENIORS = '/programs/41230/seniors'

test.each([
  ['재학생', '왼쪽', REVIEWS, experience, left],
  ['재학생', '왼쪽(리뷰 없음)', REVIEWS, experienceEmpty, left],
  ['재학생', '오른쪽', SENIORS, experience, right],
  ['졸업생', '왼쪽', REVIEWS, experience, left],
  ['졸업생', '왼쪽(리뷰 쓰기)', REVIEWS, experienceEmpty, left],
  ['졸업생', '오른쪽', SENIORS, experience, right],
])('%s %s → %s 새 기록, 뒤로 가면 상세', async (who, _, to, exp, target) => {
  const { router } = who === '재학생' ? asStudent(exp) : asAlumni(exp)
  await title()
  await userEvent.click(target())
  await waitFor(() => expect(router.state.location.pathname).toBe(to))
  expect(router.state.historyAction).toBe('PUSH')
  // 참여 리뷰 화면이나 빈 자리 화면이 그려져 상세가 사라진다.
  await waitFor(() => expect(screen.queryByRole('heading', { level: 1, name: program.title })).toBeNull())
  // 위쪽 줄 제목은 찾을 수 없는 화면에서도 남아, 참여 리뷰 화면 안의 프로그램 제목으로 본다.
  if (to === REVIEWS) expect(screen.getByRole('heading', { level: 2, name: reviews.program.title })).toBeTruthy()
  await act(() => router.navigate(-1))
  expect(await title()).toBeTruthy()
})
