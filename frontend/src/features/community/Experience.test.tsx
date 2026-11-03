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
import seniors from '../../mocks/seniors.json'

// 상세의 선배 경험 카드(front.md F84, 시안 v2 expCard). 앱의 주소 표로 연다.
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
const REVIEWS = '/programs/41230/reviews'
const SENIORS = '/programs/41230/seniors'

function open(answers: Record<string, Answer>) {
  const calls = serve(answers)
  const router = createMemoryRouter(routes, { initialEntries: [PROGRAM] })
  render(<App router={router} />)
  return { calls, router }
}

// 카드의 추천 수·첫 리뷰는 참여 리뷰, 얼굴·응답 시간은 선배 목록에서 온다. 참여 리뷰로 옮기는 시험이 그 화면도 그린다.
const MORE = { [REVIEWS]: { body: reviews }, [SENIORS]: { body: seniors } }
const asStudent = (exp: unknown, more: Record<string, Answer> = {}) =>
  open({ '/me': { body: student }, [PROGRAM]: { body: program }, [EXPERIENCE]: { body: exp }, ...MORE, ...more })
const asAlumni = (exp: unknown, more: Record<string, Answer> = {}) =>
  open({ '/me': { body: alumni }, [PROGRAM]: { body: programAlumni }, [EXPERIENCE]: { body: exp }, ...MORE, ...more })
const title = () => screen.findByRole('heading', { level: 1, name: program.title })
const card = () => document.querySelector<HTMLElement>('.xp-card')!
const sum = () => card().querySelector<HTMLElement>('.xp-sum')
const quote = () => card().querySelector<HTMLElement>('.xp-q')
const empty = () => card().querySelector<HTMLElement>('.xp-empty')
const ask = () => card().querySelector<HTMLElement>('.xp-ask')
const who = () => card().querySelector<HTMLElement>('.xp-who')

// 받기
test('상세는 프로그램과 참여 경험을 함께 받고, 리뷰·사람이 있으면 프로그램을 기다리지 않고 참여 리뷰와 선배 목록도 받는다', async () => {
  let answer!: (a: { body: unknown }) => void
  const late = new Promise<{ body: unknown }>((resolve) => (answer = resolve))
  const { calls } = open({ '/me': { body: student }, [PROGRAM]: late, [EXPERIENCE]: { body: experience }, ...MORE })
  await waitFor(() => expect(calls).toContain(EXPERIENCE))
  expect(calls).toContain(PROGRAM)
  await waitFor(() => expect(calls).toEqual(expect.arrayContaining([REVIEWS, SENIORS])))
  answer({ body: program })
  await title()
  expect(sum()!.textContent).toBe('4.33명 중 2명이 추천리뷰 3개 모두 보기')
})

test.each([
  ['리뷰도 사람도 없으면 둘 다', experienceEmpty, []],
  ['리뷰만 없으면 참여 리뷰를', { ...experienceEmpty, people_count: 1 }, [SENIORS]],
  ['사람만 없으면 선배 목록을', { ...experience, people_count: 0 }, [REVIEWS]],
])('%s 부르지 않는다', async (_, exp, more) => {
  const { calls } = asStudent(exp)
  await title()
  expect(calls.filter((p) => p === REVIEWS || p === SENIORS)).toEqual(more)
})

test.each([
  ['참여 경험', { [PROGRAM]: { body: program }, [EXPERIENCE]: { status: 500, body: {} } }],
  ['프로그램', { [PROGRAM]: { status: 500, body: {} }, [EXPERIENCE]: { body: experience }, ...MORE }],
  ['참여 리뷰', { [PROGRAM]: { body: program }, [EXPERIENCE]: { body: experience }, ...MORE, [REVIEWS]: { status: 500, body: {} } }],
  ['선배 목록', { [PROGRAM]: { body: program }, [EXPERIENCE]: { body: experience }, ...MORE, [SENIORS]: { status: 500, body: {} } }],
])('%s을 받지 못하면(500) 화면 전체가 불러오지 못했다는 안내와 다시 시도다', async (_, answers) => {
  open({ '/me': { body: student }, ...answers })
  expect(await screen.findByText('프로그램을 불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '다시 시도' })).toBeTruthy()
  expect(screen.queryByRole('heading', { level: 1, name: program.title })).toBeNull()
  expect(document.querySelector('.xp-card')).toBeNull()
})

test('참여 경험이 404 program_not_found면 찾을 수 없는 화면이다', async () => {
  open({ '/me': { body: student }, [PROGRAM]: { body: program }, [EXPERIENCE]: { status: 404, body: { detail: { code: 'program_not_found' } } } })
  expect(await screen.findByRole('heading', { name: '찾을 수 없는 화면이에요' })).toBeTruthy()
})

// 자리(v2 detail): 제목 아래 한 줄은 없고, 머리 바로 다음 구역이 카드이며 그 아래가 공지 요약이다
test.each([
  ['재학생', asStudent, ['선배 경험', '공지 요약', '대신 이건 지원할 수 있어요', '준비할 것']],
  ['졸업생', asAlumni, ['참여 경험', '공지 요약']],
])('%s: 카드는 머리 아래 첫 구역 한 번뿐이고 제목 아래 한 줄이 없다', async (_, as, heads) => {
  as(experience)
  await title()
  expect([...document.querySelectorAll('.detail h2')].map((h) => h.textContent)).toEqual(heads)
  expect(document.querySelector('.rev-row')).toBeNull()
  expect(document.querySelectorAll('.xp-card')).toHaveLength(1)
  const top = document.querySelector('.detail-top')!
  expect(top.nextElementSibling?.className).toBe('band')
  expect(top.nextElementSibling?.nextElementSibling?.contains(card())).toBe(true)
  // 모집 기간은 제목 바로 아래다
  const kids = [...top.children].map((e) => e.className)
  expect(kids[kids.indexOf('title') + 1]).toBe('label')
})

// 위쪽: 평점 줄과 첫 리뷰 한 줄(v2 xp-sum·xp-q)
test('평점 줄은 별·평균(소수 한 자리)·N명 중 M명이 추천·리뷰 N개 모두 보기 ›이고, 화면 읽기는 만족도로 읽는다', async () => {
  asStudent({ ...experience, score_avg: 5 }, { [REVIEWS]: { body: { ...reviews, score_avg: 5 } } })
  await title()
  const l = screen.getByRole('link', { name: '만족도 5.0 · 3명 중 2명이 추천 · 리뷰 3개 모두 보기' })
  expect(l).toBe(sum())
  expect(l.getAttribute('href')).toBe(REVIEWS)
  expect(l.querySelector('b')!.textContent).toBe('5.0')
  expect(l.querySelector('b svg')).toBeTruthy()
  expect(l.querySelector('small')!.textContent).toBe('3명 중 2명이 추천')
  expect(l.querySelector('.xp-more')!.textContent).toBe('리뷰 3개 모두 보기')
  expect(l.querySelector('.xp-more svg.chev')).toBeTruthy()
})

test('참여 리뷰를 받았으면 평점 줄의 평균·리뷰 수·추천 수는 모두 그 응답 하나의 값이다(두 요청 사이에 리뷰가 늘어도 맞는다)', async () => {
  asStudent({ ...experience, review_count: 1, score_avg: 4 }, { [REVIEWS]: { body: { ...reviews, review_count: 2, score_avg: 4.5, recommend_count: 2 } } })
  await title()
  expect(sum()!.textContent).toBe('4.52명 중 2명이 추천리뷰 2개 모두 보기')
  expect(sum()!.getAttribute('aria-label')).toBe('만족도 4.5 · 2명 중 2명이 추천 · 리뷰 2개 모두 보기')
})

test('첫 리뷰 본문 한 줄은 참여 리뷰 목록의 첫 리뷰이고 누르면 그 리뷰다', async () => {
  asStudent(experience)
  await title()
  // 넘치면 …(한 줄 말줄임은 CSS가 본문 칸에 건다)
  expect(quote()!.querySelector('span')!.textContent).toBe(reviews.items[0].body)
  expect(quote()!.getAttribute('href')).toBe(`/reviews/${reviews.items[0].id}`)
})

test('받은 참여 리뷰 목록이 비었으면 첫 리뷰 줄을 뺀다', async () => {
  asStudent(experience, { [REVIEWS]: { body: { ...reviews, items: [] } } })
  await title()
  expect(sum()).toBeTruthy()
  expect(quote()).toBeNull()
})

test.each([
  ['재학생', asStudent],
  ['졸업생', asAlumni],
])('%s: 리뷰가 없으면 위쪽은 아직 리뷰가 없어요와 첫 리뷰 권유이고 누르면 참여 리뷰다', async (_, as) => {
  as({ ...experienceEmpty, people_count: 1 })
  await title()
  expect(sum()).toBeNull()
  expect(quote()).toBeNull()
  expect(empty()!.querySelector('b')!.textContent).toBe('아직 리뷰가 없어요')
  expect(empty()!.querySelector('small')!.textContent).toBe('이 프로그램에 참여했다면 첫 리뷰를 남겨 보세요')
  expect(empty()!.getAttribute('href')).toBe(REVIEWS)
})

// 아래쪽: 경험한 사람(v2 xp-sn)
test('재학생: 아래쪽은 얼굴 셋(사진 없으면 기본 아이콘)·선배 N명·보통 응답 시간과 작은 질문하기(→ 선배에게 질문하기)다', async () => {
  asStudent(experience)
  await title()
  const faces = who()!.querySelectorAll('.xp-avs .xp-av')
  expect(faces).toHaveLength(3)
  // 이름 첫 글자를 쓰지 않는다(community DIFF-010)
  expect([...faces].map((f) => f.textContent)).toEqual(['', '', ''])
  expect(who()!.querySelector('.xp-avs')!.getAttribute('aria-hidden')).toBe('true')
  // 인원은 받은 선배 목록의 줄 수다(가짜 응답은 다섯 줄)
  expect(who()!.querySelector('b')!.textContent).toBe(`선배 ${seniors.items.length}명`)
  // 응답 일수가 있는 사람(1일·2일)의 평균을 반올림한다
  expect(who()!.querySelector('small')!.textContent).toBe('보통 2일 안에 답해요')
  const a = screen.getByRole('link', { name: '선배에게 질문하기' })
  expect(a).toBe(ask())
  expect(a.textContent).toBe('질문하기')
  expect(a.getAttribute('href')).toBe(SENIORS)
})

test('졸업생: 아래쪽은 경험한 사람 N명과 보기(→ 함께 경험한 사람)다', async () => {
  asAlumni(experience)
  await title()
  expect(who()!.querySelector('b')!.textContent).toBe(`경험한 사람 ${seniors.items.length}명`)
  const a = screen.getByRole('link', { name: '함께 경험한 사람 보기' })
  expect(a.textContent).toBe('보기')
  expect(a.getAttribute('href')).toBe(SENIORS)
})

test('선배가 하나면 얼굴도 하나이고, 응답 일수가 아무에게도 없으면 보통 응답 시간 줄을 뺀다', async () => {
  asStudent({ ...experience, people_count: 1 }, { [SENIORS]: { body: { ...seniors, items: [{ ...seniors.items[1], resp: null }] } } })
  await title()
  expect(who()!.querySelectorAll('.xp-av')).toHaveLength(1)
  expect(who()!.querySelector('b')!.textContent).toBe('선배 1명')
  expect(who()!.querySelector('small')).toBeNull()
})

test('참여 경험을 받은 뒤 사람이 줄어도 인원·얼굴·아래쪽은 모두 받은 선배 목록 하나를 따른다', async () => {
  asStudent({ ...experience, people_count: 2 }, { [SENIORS]: { body: { ...seniors, items: seniors.items.slice(0, 1) } } })
  await title()
  expect(who()!.querySelector('b')!.textContent).toBe('선배 1명')
  expect(who()!.querySelectorAll('.xp-av')).toHaveLength(1)
})

test('받은 선배 목록이 비었으면 참여 경험의 인원이 있어도 아래쪽을 두지 않는다', async () => {
  asStudent({ ...experience, people_count: 1 }, { [SENIORS]: { body: { ...seniors, items: [] } } })
  await title()
  expect(card().querySelector('.xp-sn')).toBeNull()
  expect(sum()).toBeTruthy()
})

test.each([
  ['재학생', asStudent],
  ['졸업생', asAlumni],
])('%s: 경험한 사람이 없으면 아래쪽을 두지 않는다', async (_, as) => {
  as({ ...experience, people_count: 0 })
  await title()
  expect(card().querySelector('.xp-sn')).toBeNull()
  expect(sum()).toBeTruthy()
})

// 이동(shell 3-4절): 새 기록을 쌓고, 뒤로 가면 상세다.
test.each([
  ['재학생', '평점 줄', REVIEWS, experience, sum],
  ['재학생', '리뷰 없음', REVIEWS, experienceEmpty, empty],
  ['재학생', '질문하기', SENIORS, experience, ask],
  ['졸업생', '평점 줄', REVIEWS, experience, sum],
  ['졸업생', '보기', SENIORS, experience, ask],
  ['재학생', '첫 리뷰', `/reviews/${reviews.items[0].id}`, experience, quote],
])('%s %s → %s 새 기록, 뒤로 가면 상세', async (role, _, to, exp, target) => {
  const { router } = role === '재학생' ? asStudent(exp) : asAlumni(exp)
  await title()
  await userEvent.click(target()!)
  await waitFor(() => expect(router.state.location.pathname).toBe(to))
  expect(router.state.historyAction).toBe('PUSH')
  // 옮긴 화면(참여 리뷰·선배 목록·리뷰, 받지 못하면 빈 자리)이 그려져 상세가 사라진다.
  await waitFor(() => expect(screen.queryByRole('heading', { level: 1, name: program.title })).toBeNull())
  // 위쪽 줄 제목은 찾을 수 없는 화면에서도 남아, 참여 리뷰 화면 안의 프로그램 제목으로 본다.
  if (to === REVIEWS) expect(screen.getByRole('heading', { level: 2, name: reviews.program.title })).toBeTruthy()
  await act(() => router.navigate(-1))
  expect(await title()).toBeTruthy()
})
