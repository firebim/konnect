import { act, render, screen, waitFor, within } from '@testing-library/react'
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

// 상세의 리뷰 한 줄과 참여 경험(front.md F47, community 3-1절, shell 3-4절). 앱의 주소 표로 연다.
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
const section = () => screen.getByRole('heading', { level: 2, name: '참여 경험' }).closest('section')!
const line = () => document.querySelector<HTMLElement>('.rev-line')!

// 받기
test('상세는 프로그램과 참여 경험을 함께 받는다(하나가 끝나기 전에 둘 다 부른다)', async () => {
  let answer!: (a: { body: unknown }) => void
  const late = new Promise<{ body: unknown }>((resolve) => (answer = resolve))
  const { calls } = open({ '/me': { body: student }, [PROGRAM]: late, [EXPERIENCE]: { body: experience } })
  await waitFor(() => expect(calls).toContain(EXPERIENCE))
  expect(calls).toContain(PROGRAM)
  answer({ body: program })
  await title()
  expect(line().textContent).toBe('4.3 · 리뷰 3개 · 경험한 선배 2명')
})

test.each([
  ['참여 경험', { [PROGRAM]: { body: program }, [EXPERIENCE]: { status: 500, body: {} } }],
  ['프로그램', { [PROGRAM]: { status: 500, body: {} }, [EXPERIENCE]: { body: experience } }],
])('%s을 받지 못하면(500) 화면 전체가 불러오지 못했다는 안내와 다시 시도다', async (_, answers) => {
  open({ '/me': { body: student }, ...answers })
  expect(await screen.findByText('프로그램을 불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '다시 시도' })).toBeTruthy()
  expect(screen.queryByRole('heading', { level: 1, name: program.title })).toBeNull()
  expect(screen.queryByText('참여 경험')).toBeNull()
})

test('참여 경험이 404 program_not_found면 찾을 수 없는 화면이다', async () => {
  open({ '/me': { body: student }, [PROGRAM]: { body: program }, [EXPERIENCE]: { status: 404, body: { detail: { code: 'program_not_found' } } } })
  expect(await screen.findByRole('heading', { name: '찾을 수 없는 화면이에요' })).toBeTruthy()
})

// 자리(shell 3-4절)
test('리뷰 한 줄은 제목과 모집 기간 사이, 참여 경험은 준비할 것 아래 마지막 구역이다(재학생)', async () => {
  asStudent(experience)
  await title()
  const top = [...document.querySelector('.detail-top')!.children].map((e) => e.className)
  expect(top.indexOf('rev-line')).toBe(top.indexOf('title') + 1)
  expect(top[top.indexOf('rev-line') + 1]).toBe('label')
  const heads = [...document.querySelectorAll('.detail h2')].map((h) => h.textContent)
  expect(heads).toEqual(['공지 요약', '대신 이건 지원할 수 있어요', '준비할 것', '참여 경험'])
  expect(section().previousElementSibling?.className).toBe('band')
})

test('졸업생 상세에도 리뷰 한 줄이 제목 아래, 참여 경험이 공지 요약 아래에 있다', async () => {
  asAlumni(experience)
  await title()
  const top = [...document.querySelector('.detail-top')!.children].map((e) => e.className)
  expect(top.indexOf('rev-line')).toBe(top.indexOf('title') + 1)
  expect([...document.querySelectorAll('.detail h2')].map((h) => h.textContent)).toEqual(['공지 요약', '참여 경험'])
})

// 리뷰 한 줄(community 3-1절)
test('재학생 리뷰 한 줄은 별과 평균(소수 한 자리) · 리뷰 수 · 경험한 선배 수와 끝의 ›이고 화면 읽기는 만족도로 읽는다', async () => {
  asStudent({ ...experience, score_avg: 5 })
  await title()
  const link = screen.getByRole('link', { name: '만족도 5.0 · 리뷰 3개 · 경험한 선배 2명' })
  expect(link).toBe(line())
  expect(link.textContent).toBe('5.0 · 리뷰 3개 · 경험한 선배 2명')
  expect(link.querySelector('.rv-star svg')).toBeTruthy()
  expect(link.querySelector('svg.chev')).toBeTruthy()
})

test.each([
  ['리뷰가 없으면 앞 두 칸 대신 아직 리뷰가 없어요', { ...experienceEmpty, people_count: 1 }, '아직 리뷰가 없어요 · 경험한 선배 1명'],
  ['선배가 없으면 경험한 선배 칸을 뺀다', { ...experience, people_count: 0 }, '4.3 · 리뷰 3개'],
  ['리뷰도 선배도 없으면', experienceEmpty, '아직 리뷰가 없어요'],
])('재학생 리뷰 한 줄: %s', async (_, exp, text) => {
  asStudent(exp)
  await title()
  expect(line().textContent).toBe(text)
  expect(line().querySelector('.rv-star')).toBe(exp.review_count ? line().firstElementChild : null)
})

test('졸업생 리뷰 한 줄은 경험한 사람 수다', async () => {
  asAlumni(experience)
  await title()
  expect(line().textContent).toBe('4.3 · 리뷰 3개 · 경험한 사람 2명')
})

// 참여 경험(community 3-1절)
test('재학생 참여 경험: 리뷰 모두 보기, 만족도 · 리뷰 수와 따옴표 안 팁 한 줄, 경험한 선배 수와 질문하기', async () => {
  asStudent(experience)
  await title()
  const box = within(section())
  expect(box.getByRole('link', { name: '리뷰 모두 보기' })).toBeTruthy()
  expect([...section().querySelectorAll('dt')].map((d) => d.textContent)).toEqual(['리뷰', '선배'])
  const [review, senior] = section().querySelectorAll('dd')
  expect(review.textContent).toBe(`만족도 4.3 · 3개“${experience.tip}”`)
  expect(review.querySelector('.kv-quote')?.textContent).toBe(`“${experience.tip}”`)
  expect(senior.className).toBe('kv-flex')
  expect(senior.querySelector('span')?.textContent).toBe('경험한 선배 2명')
  expect(box.getByRole('link', { name: '질문하기', description: '경험한 선배 2명' })).toBeTruthy()
})

test('팁이 있는 리뷰가 없으면 따옴표 줄을 뺀다', async () => {
  asStudent({ ...experience, tip: null })
  await title()
  const review = section().querySelector('dd')!
  expect(review.textContent).toBe('만족도 4.3 · 3개')
  expect(review.querySelector('.kv-quote')).toBeNull()
})

test('재학생 참여 경험이 비면 리뷰 쓰기, 회색 아직 없어요, 회색 아직 연결할 선배가 없어요이고 질문하기가 없다', async () => {
  asStudent(experienceEmpty)
  await title()
  const box = within(section())
  expect(box.getByRole('link', { name: '리뷰 쓰기' })).toBeTruthy()
  expect(box.queryByRole('link', { name: '리뷰 모두 보기' })).toBeNull()
  expect(box.getByText('아직 없어요').className).toBe('kv-none')
  expect(box.getByText('아직 연결할 선배가 없어요').className).toBe('kv-none')
  expect(box.queryByRole('link', { name: '질문하기' })).toBeNull()
})

test('졸업생 참여 경험: 경험한 사람 칸은 {m}명과 보기, 없으면 아직 없어요', async () => {
  asAlumni(experience)
  await title()
  const box = within(section())
  expect([...section().querySelectorAll('dt')].map((d) => d.textContent)).toEqual(['리뷰', '경험한 사람'])
  expect(section().querySelectorAll('dd')[1].querySelector('span')?.textContent).toBe('2명')
  expect(box.getByRole('link', { name: '보기', description: '경험한 사람 2명' })).toBeTruthy()
  expect(box.queryByRole('link', { name: '질문하기' })).toBeNull()
})

test('졸업생 참여 경험이 비면 두 칸 모두 아직 없어요이고 보기가 없다', async () => {
  asAlumni(experienceEmpty)
  await title()
  const box = within(section())
  expect(box.getByRole('link', { name: '리뷰 쓰기' })).toBeTruthy()
  expect(box.getAllByText('아직 없어요').map((e) => e.className)).toEqual(['kv-none', 'kv-none'])
  expect(box.queryByRole('link', { name: '보기' })).toBeNull()
})

// 이동(shell 3-4절): 새 기록을 쌓고, 뒤로 가면 상세다. 선배 화면은 생기기 전이라 빈 자리다.
const REVIEWS = '/programs/41230/reviews'
const SENIORS = '/programs/41230/seniors'

const link = (name: string) => () => within(section()).getByRole('link', { name })

test.each([
  ['재학생', '리뷰 한 줄', REVIEWS, experience, line],
  ['재학생', '리뷰 모두 보기', REVIEWS, experience, link('리뷰 모두 보기')],
  ['재학생', '리뷰 쓰기', REVIEWS, experienceEmpty, link('리뷰 쓰기')],
  ['재학생', '질문하기', SENIORS, experience, link('질문하기')],
  ['졸업생', '리뷰 한 줄', REVIEWS, experience, line],
  ['졸업생', '보기', SENIORS, experience, link('보기')],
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
