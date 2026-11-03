import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, useLoaderData } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { Me, Share } from '../../api/types.ts'
import share from '../../mocks/share.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import { shouldReload } from '../shell/nav.ts'
import { loadShare, ShareRequest } from './Share.tsx'

// 경험 나누기(졸업생 Request 탭, front.md F86, 시안 v2 senior·snTasks·taskListHtml, v2-1106.md 10-3). 오늘은 한국 시각 2026-10-27 12:00이다.
// 9003은 익명으로 온 대기 중 기타 질문(빠른 응답 안내 있음), 9001은 내 리뷰를 보고 온 수락된 실명 질문이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const SHARE: Share = {
  ...(share as Share),
  waiting: [
    share.waiting[0] as Share['waiting'][number],
    {
      id: 9001,
      status: 'accepted',
      program: { id: 41533, title: '겨울방학 IT 기업 현장실습생 모집', category: 'job', dept: '경영대학' },
      from_review: true,
      question: '면접은 몇 번 보셨어요?',
      asked_at: '2026-10-26T20:00:00+09:00',
      peer: { id: 1024, name: '이후배', role: 'student', department: '경영정보학부', adm_year: 2023, photo_url: null },
      fast_until: null,
    },
  ],
}

// 가짜 서버. 부른 요청을 calls에 남긴다. 따로 주지 않으면 GET /share는 data다.
function serve(data: Share, answer: (method: string, path: string) => Response | undefined = () => undefined) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const path = /\/api(\/.*)$/.exec(input)?.[1] ?? input
      calls.push(`${method} ${path}`)
      return answer(method, path) ?? (path === '/share' ? json(data) : json({}, 404))
    }),
  )
  return calls
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

// 화면 틀 없이 그린다. 다시 받기가 GET /share를 다시 부르는지 보려고 loader를 단다.
function open(data: Share = SHARE, answer?: (method: string, path: string) => Response | undefined, me: Me = alumni as Me) {
  const calls = serve(data, answer)
  const onCountsChanged = vi.fn()
  function Screen() {
    const parts = { data: useLoaderData<Share>(), me, onCountsChanged }
    return <ShareRequest {...parts} />
  }
  const router = createMemoryRouter(
    [
      { path: '/share', loader: loadShare, shouldRevalidate: shouldReload, Component: Screen },
      { path: '/chat/:id', element: <p>대화방</p> },
      { path: '/reviews/new', element: <p>리뷰 쓰기</p> },
      { path: '/reviews/:id', element: <p>리뷰</p> },
      { path: '/ranking', element: <p>랭킹</p> },
    ],
    { initialEntries: ['/share'] },
  )
  render(<RouterProvider router={router} />)
  return { calls, router, onCountsChanged }
}

const loads = (calls: string[]) => calls.filter((c) => c === 'GET /share').length
// 묶음 상자(ans 질문, rv 리뷰) 안의 줄들
const rows = (box: 'ans' | 'rv') => [...document.querySelectorAll<HTMLElement>(`.tk-box.${box} .tk-row`)]
const row = (text: string) => screen.getByText(text).closest<HTMLElement>('.tk-row')!
const part = (r: HTMLElement, cls: string) => r.querySelector(`.${cls}`)!
const titles = (box: 'ans' | 'rv') => rows(box).map((r) => part(r, 'tk-main').querySelector('b')!.textContent)

test('졸업생은 아래 메뉴가 있는 첫 탭이고 뒤로가 없다', async () => {
  serve(SHARE, (_, path) => (path === '/me' ? json(alumni) : undefined))
  render(<App router={createMemoryRouter(routes, { initialEntries: ['/share'] })} />)
  await screen.findByText('진로를 어떻게 정하셨나요?')
  expect(screen.getByRole('navigation', { name: '메뉴' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: '뒤로' })).toBeNull()
})

test('재학생은 뒤로와 제목 경험 나누기이고 아래 메뉴가 없으며, 내용은 같은 화면이다', async () => {
  serve(SHARE, (_, path) => (path === '/me' ? json(student) : undefined))
  render(<App router={createMemoryRouter(routes, { initialEntries: ['/share'] })} />)
  await screen.findByText('진로를 어떻게 정하셨나요?')
  expect(within(screen.getByRole('banner')).getByRole('heading', { name: '경험 나누기' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '뒤로' })).toBeTruthy()
  expect(screen.queryByRole('navigation', { name: '메뉴' })).toBeNull()
  expect(screen.getByRole('heading', { name: '후배 2명이 답을 기다려요' })).toBeTruthy()
})

test('화면은 큰 문장 → 참여했던 활동 추가하기 → 답변을 기다리는 질문 → 회색 띠 → 리뷰를 기다리는 활동 차례다', async () => {
  open()
  const hero = (await screen.findByRole('heading', { name: '후배 2명이 답을 기다려요' })).closest<HTMLElement>('.tk-hero')!
  expect(hero.querySelector('p')!.textContent).toBe('선배님의 답변 하나하나가 후배들에게 큰 도움이 돼요')
  const add = within(hero).getByRole('button', { name: '참여했던 활동 추가하기' })
  expect(add.querySelector('svg.plus-c')).toBeTruthy()
  const order = [...document.querySelectorAll('.tk-hero, .tk-sec h3, hr.tk-gap')].map((e) => (e.tagName === 'H3' ? e.textContent : e.className))
  expect(order).toEqual(['tk-hero', '답변을 기다리는 질문', 'tk-gap', '리뷰를 기다리는 활동'])
  // 질문 묶음 제목 옆에는 빠른 답변 보너스 알약이 있다.
  expect(screen.getByText('하루 안에 답하면 ⚡ 2점 더!').className).toBe('tk-bonus')
})

test('기다리는 질문이 없으면 큰 문장이 바뀌고 보너스 알약이 없으며, 둘째 줄은 리뷰를 기다리는 활동 수다', async () => {
  open({ ...SHARE, waiting: [] })
  await screen.findByRole('heading', { name: '지금은 기다리는 질문이 없어요' })
  expect(document.querySelector('.tk-hero p')!.textContent).toBe('참여한 활동 1개에 리뷰를 남겨 보세요')
  expect(screen.queryByText(/하루 안에 답하면/)).toBeNull()
})

test('질문도 리뷰를 기다리는 활동도 없으면 활동을 더하라는 둘째 줄이고, 두 상자 모두 처리할 일이 없어요다', async () => {
  open({ ...SHARE, waiting: [], todo: [] })
  await screen.findByRole('heading', { name: '지금은 기다리는 질문이 없어요' })
  expect(document.querySelector('.tk-hero p')!.textContent).toBe('참여했던 활동을 더하면 후배 질문을 받을 수 있어요')
  expect([...document.querySelectorAll('.tk-box')].map((b) => b.textContent)).toEqual(['처리할 일이 없어요', '처리할 일이 없어요'])
})

test('질문 줄은 첫 글자 동그라미(익명은 자물쇠)·새 요청 표시, 질문, 보낸 사람 · 주제와 오른쪽 점수다', async () => {
  open()
  await screen.findByText('진로를 어떻게 정하셨나요?')
  // 익명 대기 중 질문: 자물쇠, 새 요청, fast_until까지 20시간 47분 남아 +5점과 '20시간 안'
  const anon = row('진로를 어떻게 정하셨나요?')
  expect(part(anon, 'tk-av').querySelector('svg.lock')).toBeTruthy()
  expect(part(anon, 'tk-av').className).toBe('tk-av new')
  // 새 요청은 화면 읽기 프로그램이 줄(링크) 이름 맨 앞에서 읽는다.
  expect(screen.getByRole('link', { name: /^새 요청\s*진로를 어떻게 정하셨나요\?/ })).toBe(anon)
  expect(screen.getByRole('link', { name: /^면접은 몇 번 보셨어요\?/ })).toBe(row('면접은 몇 번 보셨어요?'))
  expect(part(anon, 'tk-main').querySelector('small')!.textContent).toBe('익명 후배 · 기타 질문')
  expect(part(anon, 'tk-side').textContent).toBe('⚡ +5점20시간 안')
  // 실명 수락된 질문: 이름 첫 글자, 새 요청 아님, fast_until이 없어 +3점만
  const named = row('면접은 몇 번 보셨어요?')
  expect(part(named, 'tk-av').textContent).toBe('이')
  expect(part(named, 'tk-av').className).toBe('tk-av')
  expect(part(named, 'tk-main').querySelector('small')!.textContent).toBe('이후배 · 겨울방학 IT 기업 현장실습생 모집')
  expect(part(named, 'tk-side').textContent).toBe('⚡ +3점')
})

test('숨긴 글이면 질문 자리에 운영팀이 숨긴 메시지예요다', async () => {
  open({ ...SHARE, waiting: [{ ...SHARE.waiting[0], question: '' }] })
  expect(await screen.findByText('운영팀이 숨긴 메시지예요')).toBeTruthy()
})

// 빠른 답변까지 남은 시간이 짧은 것부터, 없거나 지난 것은 원래 순서대로 뒤에 간다.
const asked = (id: number, fast_until: string | null) => ({ ...SHARE.waiting[0], id, question: `질문 ${id}`, fast_until })

test('질문은 빠른 답변 남은 시간이 짧은 것부터이고, 없거나 지난 것은 원래 순서대로 뒤에 간다', async () => {
  open({
    ...SHARE,
    waiting: [asked(1, null), asked(2, '2026-10-28T09:00:00+09:00'), asked(3, '2026-10-27T11:00:00+09:00'), asked(4, '2026-10-27T12:30:00+09:00'), asked(5, null)],
  })
  await screen.findByText('질문 1')
  expect(titles('ans')).toEqual(['질문 4', '질문 2', '질문 1', '질문 3', '질문 5'])
  expect(rows('ans').map((r) => part(r, 'tk-side').textContent)).toEqual(['⚡ +5점30분 안', '⚡ +5점21시간 안', '⚡ +3점', '⚡ +3점', '⚡ +3점'])
})

test('기기 시계가 늦어 24시간보다 많이 남아도 24시간 안이다', async () => {
  open({ ...SHARE, waiting: [asked(1, '2026-10-29T12:00:00+09:00')] })
  await screen.findByText('질문 1')
  expect(part(rows('ans')[0], 'tk-side').textContent).toBe('⚡ +5점24시간 안')
})

test('화면을 열어 둔 동안 1분마다 다시 세고, 지나면 +3점이다', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
  open({ ...SHARE, waiting: [asked(1, '2026-10-27T12:01:30+09:00')] })
  await screen.findByText('2분 안')
  await act(async () => void vi.advanceTimersByTime(60_000))
  expect(screen.getByText('1분 안')).toBeTruthy()
  await act(async () => void vi.advanceTimersByTime(60_000))
  expect(part(rows('ans')[0], 'tk-side').textContent).toBe('⚡ +3점')
})

test('질문 줄을 누르면 그 대화방이고, 누르기만 해서는 수락하지 않는다', async () => {
  const { router, calls } = open()
  await screen.findByText('진로를 어떻게 정하셨나요?')
  await userEvent.click(row('진로를 어떻게 정하셨나요?'))
  await screen.findByText('대화방')
  expect(router.state.location.pathname).toBe('/chat/9003')
  expect(calls.filter((c) => c.startsWith('POST'))).toEqual([])
})

const todo = (id: number, saved_count: number, review_count: number) => ({
  program: { id, title: `활동 ${id}`, category: 'club', dept: '경영대학' },
  saved_count,
  review_count,
})

test('리뷰 줄은 연필, 활동 이름, 후배 N명이 기다려요 · 카테고리이고 리뷰가 있으면 +10점이다', async () => {
  open()
  await screen.findByText('2026 하계 해외 단기 연수 참가자 모집')
  const r = row('2026 하계 해외 단기 연수 참가자 모집')
  expect(part(r, 'tk-av').querySelector('svg')).toBeTruthy()
  expect(part(r, 'tk-av').textContent).toBe('')
  expect(part(r, 'tk-main').querySelector('small')!.textContent).toBe('후배 14명이 기다려요 · 국제교류')
  expect(part(r, 'tk-side').textContent).toBe('⚡ +10점')
})

test('리뷰가 아직 없는 활동은 +15점과 첫 리뷰이고, 점수 높은 것·기다리는 후배가 많은 것부터다', async () => {
  open({ ...SHARE, todo: [todo(1, 30, 2), todo(2, 1, 0), todo(3, 5, 0), todo(4, 40, 1)] })
  await screen.findByText('활동 1')
  expect(titles('rv')).toEqual(['활동 3', '활동 2', '활동 4', '활동 1'])
  expect(rows('rv').map((r) => part(r, 'tk-side').textContent)).toEqual(['⚡ +15점첫 리뷰', '⚡ +15점첫 리뷰', '⚡ +10점', '⚡ +10점'])
})

test('리뷰 줄을 누르면 그 활동의 리뷰 쓰기다', async () => {
  const { router } = open()
  await screen.findByText('2026 하계 해외 단기 연수 참가자 모집')
  await userEvent.click(row('2026 하계 해외 단기 연수 참가자 모집'))
  await screen.findByText('리뷰 쓰기')
  expect(router.state.location.pathname + router.state.location.search).toBe('/reviews/new?program=30122')
})

test('묶음마다 상자에 담고(넘치면 상자 안에서 스크롤) 줄을 모두 그린다', async () => {
  open({ ...SHARE, todo: [todo(1, 1, 1), todo(2, 1, 1), todo(3, 1, 1), todo(4, 1, 1)] })
  await screen.findByText('활동 4')
  expect([...document.querySelectorAll('.tk-sec > .tk-box')].map((b) => b.className)).toEqual(['tk-box ans', 'tk-box rv'])
  expect(rows('rv')).toHaveLength(4)
})

test('v2에 없는 넘기는 카드·경광등 안내 창·넘기기·내가 쓴 리뷰·내 순위는 없다', async () => {
  open()
  await screen.findByText('진로를 어떻게 정하셨나요?')
  for (const gone of ['내 순위', '내가 쓴 리뷰', '이번엔 다른 선배에게 넘길게요', '답변하기', '포인트 UP', '전체보기']) expect(screen.queryByText(gone)).toBeNull()
  expect(document.querySelector('.sn-carousel, .sn-notice, .siren, .sn-rank, .sn-done')).toBeNull()
})

// 참여했던 활동 추가하기(맨 위 큰 문장 아래, 3-14절). 창 안의 일은 ActivitiesSheet.test.tsx가 본다.
const ACTIVITIES = { items: [{ program: { id: 30122, title: '2026 하계 해외 단기 연수 참가자 모집', category: 'intl', dept: '국제교류팀' }, picked: true, auto: false }] }
const PICKS = { items: [{ id: 41520, title: '데이터 분석 공모전', category: 'club', dept: '경영대학', posted_at: '2026-09-01' }] }
const activityApi = (_: string, path: string) =>
  path === '/me/activities' ? json(ACTIVITIES) : path.startsWith('/programs/pick') ? json(PICKS) : undefined
const catNames = () =>
  within(screen.getByRole('group', { name: '카테고리' }))
    .getAllByRole('button')
    .map((b) => b.textContent)

test('참여했던 활동 추가하기는 참여한 활동 추가 창을 연다', async () => {
  open(SHARE, activityApi)
  const add = await screen.findByRole('button', { name: '참여했던 활동 추가하기' })
  await userEvent.click(add)
  const dialog = await screen.findByRole('dialog', { name: '참여했던 활동' })
  await within(dialog).findByText('데이터 분석 공모전')
  // 졸업생은 한국어·문화를 고를 수 없다(programs 4-2절).
  expect(catNames()).not.toContain('한국어·문화')
})

test('활동이 없을 때도 참여했던 활동 추가하기가 있다', async () => {
  open({ ...SHARE, todo: [], done: [], has_activities: false }, activityApi)
  await screen.findByRole('heading', { name: '후배 2명이 답을 기다려요' })
  expect(screen.getByRole('button', { name: '참여했던 활동 추가하기' })).toBeTruthy()
})

test('창에서 활동을 바꿔 저장하면 경험 나누기를 다시 받고 onCountsChanged다', async () => {
  const { calls, onCountsChanged } = open(SHARE, (method, path) => (method === 'PUT' ? json(ACTIVITIES) : activityApi(method, path)))
  await userEvent.click(await screen.findByRole('button', { name: '참여했던 활동 추가하기' }))
  const dialog = await screen.findByRole('dialog', { name: '참여했던 활동' })
  await userEvent.click(await within(dialog).findByRole('button', { name: /데이터 분석 공모전/ }))
  await userEvent.click(within(dialog).getByRole('button', { name: '완료' }))
  await vi.waitFor(() => expect(loads(calls)).toBeGreaterThan(1))
  expect(calls).toContain('PUT /me/activities')
  // 저장 요청에는 이 화면이 아는 내 번호가 me_id로 실린다(6-10절).
  const put = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === 'PUT')
  expect(JSON.parse(put?.[1]?.body as string)).toMatchObject({ me_id: alumni.id })
  expect(onCountsChanged).toHaveBeenCalledTimes(1)
})

test('바꾸지 않고 닫으면 다시 받지 않는다', async () => {
  const { calls, onCountsChanged } = open(SHARE, activityApi)
  await userEvent.click(await screen.findByRole('button', { name: '참여했던 활동 추가하기' }))
  const dialog = await screen.findByRole('dialog', { name: '참여했던 활동' })
  await within(dialog).findByText('데이터 분석 공모전')
  await userEvent.click(within(dialog).getByRole('button', { name: '완료' }))
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(loads(calls)).toBe(1)
  expect(onCountsChanged).not.toHaveBeenCalled()
})

test('유학생 재학생이 열면 한국어·문화 칩도 있다', async () => {
  const intl = { ...student, student: { ...student.student, is_intl: true } }
  serve(SHARE, (method, path) => (path === '/me' ? json(intl) : activityApi(method, path)))
  render(<App router={createMemoryRouter(routes, { initialEntries: ['/share'] })} />)
  await userEvent.click(await screen.findByRole('button', { name: '참여했던 활동 추가하기' }))
  await within(await screen.findByRole('dialog', { name: '참여했던 활동' })).findByText('데이터 분석 공모전')
  expect(catNames()).toContain('한국어·문화')
})
