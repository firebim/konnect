import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, useLoaderData } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { Me, Share } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import share from '../../mocks/share.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import { shouldReload } from '../shell/nav.ts'
import { loadShare, ShareMyRank, ShareMyReviews, ShareReviewTodo, ShareWaiting } from './Share.tsx'

// 경험 나누기(front.md F57 ①, community 3-13절, shell 3-8절). 오늘은 한국 시각 2026-10-27 12:00이다.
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

// 화면 틀 없이 네 부품을 그린다. 다시 받기가 GET /share를 다시 부르는지 보려고 loader를 단다.
function open(data: Share = SHARE, answer?: (method: string, path: string) => Response | undefined) {
  const calls = serve(data, answer)
  const onCountsChanged = vi.fn()
  function Screen() {
    const parts = { data: useLoaderData<Share>(), me: alumni as Me, onCountsChanged }
    return (
      <>
        <ShareWaiting {...parts} />
        <ShareReviewTodo {...parts} />
        <ShareMyReviews {...parts} />
        <ShareMyRank {...parts} />
      </>
    )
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
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { calls, router, onCountsChanged }
}

const loads = (calls: string[]) => calls.filter((c) => c === 'GET /share').length
const card = (text: string) => screen.getByText(text).closest<HTMLElement>('.sn-wait')!
const heading = (text: string) => screen.getAllByRole('heading').find((h) => h.textContent!.startsWith(text))

test('졸업생은 아래 메뉴가 있는 첫 탭이고 뒤로가 없다', async () => {
  serve(SHARE, (_, path) => (path === '/me' ? json(alumni) : undefined))
  render(<App router={createMemoryRouter(routes, { initialEntries: ['/share'] })} />)
  await screen.findByText('진로를 어떻게 정하셨나요?')
  expect(screen.getByRole('navigation', { name: '메뉴' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: '뒤로' })).toBeNull()
})

test('재학생은 뒤로와 제목 경험 나누기이고 아래 메뉴가 없다', async () => {
  serve(SHARE, (_, path) => (path === '/me' ? json(student) : undefined))
  render(<App router={createMemoryRouter(routes, { initialEntries: ['/share'] })} />)
  await screen.findByText('진로를 어떻게 정하셨나요?')
  expect(within(screen.getByRole('banner')).getByRole('heading', { name: '경험 나누기' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '뒤로' })).toBeTruthy()
  expect(screen.queryByRole('navigation', { name: '메뉴' })).toBeNull()
})

test('답을 기다리는 후배 카드는 주제·내 리뷰 이름표, 질문, 보낸 사람과 받은 시각이다', async () => {
  open()
  await screen.findByText('진로를 어떻게 정하셨나요?')
  expect(heading('답을 기다리는 후배')!.textContent).toBe('답을 기다리는 후배2')
  const anon = card('진로를 어떻게 정하셨나요?')
  expect(anon.querySelector('.sn-tags')!.textContent).toBe('기타 질문')
  expect(anon.querySelector('.sn-wait-from')!.textContent).toBe('익명 후배 · 3시간 전')
  expect(anon.querySelector('.sn-wait-from svg')).toBeTruthy()
  const named = card('면접은 몇 번 보셨어요?')
  expect(named.querySelector('.sn-tags')!.textContent).toBe('겨울방학 IT 기업 현장실습생 모집내 리뷰를 보고 질문했어요')
  expect(named.querySelector('.sn-wait-from')!.textContent).toBe('이후배 · 경영정보학부 23학번 · 어제')
})

test('빠른 응답 안내는 fast_until까지 남은 시간과 지난 시간 막대이고, 대기 중이면 넘기기 버튼이 있다', async () => {
  open()
  await screen.findByText('진로를 어떻게 정하셨나요?')
  const anon = card('진로를 어떻게 정하셨나요?')
  expect(anon.querySelector('.sn-fast-top')!.textContent).toBe('24시간 안에 답하면 +2점20시간 남음')
  // 받은 지 3시간 13분 지났다.
  expect(anon.querySelector<HTMLElement>('.sn-fast-bar i')!.style.width).toBe('13%')
  expect(within(anon).getByRole('button', { name: '이번엔 다른 선배에게 넘길게요' })).toBeTruthy()
  const named = card('면접은 몇 번 보셨어요?')
  expect(named.querySelector('.sn-fast')).toBeNull()
  expect(within(named).queryByRole('button', { name: '이번엔 다른 선배에게 넘길게요' })).toBeNull()
})

test('1시간 안 남았으면 분으로 세고, 지났으면 안내를 숨긴다', async () => {
  const at = (fast_until: string, id: number) => ({ ...SHARE.waiting[0], id, question: `질문 ${id}`, fast_until })
  open({ ...SHARE, waiting: [at('2026-10-27T12:30:00+09:00', 1), at('2026-10-27T11:59:00+09:00', 2)] })
  await screen.findByText('질문 1')
  expect(card('질문 1').querySelector('.sn-fast-top small')!.textContent).toBe('30분 남음')
  expect(card('질문 2').querySelector('.sn-fast')).toBeNull()
})

test('기기 시계가 늦어 24시간보다 많이 남으면 24시간 남음이고 막대는 비어 있다', async () => {
  open({ ...SHARE, waiting: [{ ...SHARE.waiting[0], fast_until: '2026-10-28T12:30:00+09:00' }] })
  await screen.findByText('진로를 어떻게 정하셨나요?')
  const anon = card('진로를 어떻게 정하셨나요?')
  expect(anon.querySelector('.sn-fast-top small')!.textContent).toBe('24시간 남음')
  expect(anon.querySelector<HTMLElement>('.sn-fast-bar i')!.style.width).toBe('0%')
})

test('화면을 열어 둔 동안 1분마다 다시 세고, 지나면 안내를 숨긴다', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
  open({ ...SHARE, waiting: [{ ...SHARE.waiting[0], fast_until: '2026-10-27T12:01:30+09:00' }] })
  await screen.findByText('2분 남음')
  await act(async () => void vi.advanceTimersByTime(60_000))
  expect(screen.getByText('1분 남음')).toBeTruthy()
  await act(async () => void vi.advanceTimersByTime(60_000))
  expect(document.querySelector('.sn-fast')).toBeNull()
})

test('숨긴 글이면 질문 자리에 흐린 운영팀이 숨긴 메시지예요다', async () => {
  open({ ...SHARE, waiting: [{ ...SHARE.waiting[0], question: '' }] })
  expect((await screen.findByText('운영팀이 숨긴 메시지예요')).className).toBe('sn-wait-q sn-hidden')
})

test('후배가 없으면 회색 안내이고 제목 옆 수가 없다', async () => {
  open({ ...SHARE, waiting: [] })
  await screen.findByText('지금 답을 기다리는 후배가 없어요')
  expect(heading('답을 기다리는 후배')!.textContent).toBe('답을 기다리는 후배')
})

test('대기 중 요청의 답변하기는 수락하고 대화방이며 onCountsChanged다', async () => {
  const { calls, router, onCountsChanged } = open(SHARE, (method) => (method === 'POST' ? json({}) : undefined))
  await screen.findByText('진로를 어떻게 정하셨나요?')
  await userEvent.click(within(card('진로를 어떻게 정하셨나요?')).getByRole('button', { name: '답변하기' }))
  await screen.findByText('대화방')
  expect(router.state.location.pathname).toBe('/chat/9003')
  expect(calls).toContain('POST /chat/9003/accept')
  expect(onCountsChanged).toHaveBeenCalled()
})

test('수락된 대화의 답변하기와 질문 부분은 묻지 않고 대화방이다', async () => {
  const { calls, router } = open()
  await screen.findByText('면접은 몇 번 보셨어요?')
  await userEvent.click(within(card('면접은 몇 번 보셨어요?')).getByRole('button', { name: '답변하기' }))
  expect(router.state.location.pathname).toBe('/chat/9001')
  await router.navigate(-1)
  await userEvent.click(await screen.findByText('진로를 어떻게 정하셨나요?'))
  expect(router.state.location.pathname).toBe('/chat/9003')
  expect(calls.filter((c) => c.startsWith('POST'))).toEqual([])
})

test('수락이 실패하면 공통 저장 실패 토스트이고, 409면 다시 받는다', async () => {
  let status = 503
  const { calls, router } = open(SHARE, (method) => (method === 'POST' ? json({ detail: { code: 'not_pending' } }, status) : undefined))
  await screen.findByText('진로를 어떻게 정하셨나요?')
  const answer = () => userEvent.click(within(card('진로를 어떻게 정하셨나요?')).getByRole('button', { name: '답변하기' }))
  await answer()
  expect((await screen.findByRole('status')).textContent).toBe('저장하지 못했어요. 다시 시도해 주세요')
  expect(router.state.location.pathname).toBe('/share')
  status = 409
  await answer()
  await vi.waitFor(() => expect(loads(calls)).toBeGreaterThan(1))
  expect(router.state.location.pathname).toBe('/share')
})

test('넘기기는 요청 거절 확인 창을 거쳐 거절하고, 다시 받으며 onCountsChanged와 되돌리기 토스트다', async () => {
  const { calls, onCountsChanged } = open(SHARE, (method, path) =>
    method === 'POST' ? json({ status: path.endsWith('/undo-decline') ? 'pending' : 'declined' }) : undefined,
  )
  await screen.findByText('진로를 어떻게 정하셨나요?')
  await userEvent.click(screen.getByRole('button', { name: '이번엔 다른 선배에게 넘길게요' }))
  const dialog = screen.getByRole('dialog', { name: '정말 거절하시겠습니까?' })
  expect(dialog.textContent).toContain("거절하면 후배에게는 '미수락'으로 보여요")
  await userEvent.click(within(dialog).getByRole('button', { name: '거절하기' }))
  expect((await screen.findByRole('status')).textContent).toBe('요청을 거절했어요 · 되돌리기')
  expect(calls).toContain('POST /chat/9003/decline')
  expect(onCountsChanged).toHaveBeenCalledTimes(1)
  // 창이 닫히는 옮기기와 겹쳐 두 번 받을 수 있어 수는 세지 않는다.
  await vi.waitFor(() => expect(loads(calls)).toBeGreaterThan(1))
  expect(screen.queryByRole('dialog')).toBeNull()
  const before = loads(calls)
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  await vi.waitFor(() => expect(loads(calls)).toBeGreaterThan(before))
  expect(calls).toContain('POST /chat/9003/undo-decline')
  expect(onCountsChanged).toHaveBeenCalledTimes(2)
})

test('거절이 409면 창을 닫고 다시 받으며, 503이면 저장 실패 토스트이고 창이 그대로다', async () => {
  let status = 503
  const { calls } = open(SHARE, (method) => (method === 'POST' ? json({ detail: { code: 'not_pending' } }, status) : undefined))
  await screen.findByText('진로를 어떻게 정하셨나요?')
  await userEvent.click(screen.getByRole('button', { name: '이번엔 다른 선배에게 넘길게요' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  expect((await screen.findByRole('status')).textContent).toBe('저장하지 못했어요. 다시 시도해 주세요')
  await vi.waitFor(() => expect(screen.getByRole('button', { name: '거절하기' })).toHaveProperty('disabled', false))
  status = 409
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  await vi.waitFor(() => expect(loads(calls)).toBeGreaterThan(1))
})

test('리뷰를 기다리는 활동은 후배 수·리뷰 수와 리뷰 쓰기(+10점)이다', async () => {
  open()
  await screen.findByText('2026 하계 해외 단기 연수 참가자 모집')
  expect(heading('리뷰를 기다리는 활동')!.textContent).toBe('리뷰를 기다리는 활동1')
  const row = screen.getByText('2026 하계 해외 단기 연수 참가자 모집').closest<HTMLElement>('.sn-todo')!
  expect(row.querySelector('small')!.textContent).toBe('후배 14명이 리뷰를 기다려요 · 리뷰 3개')
  const write = within(row).getByRole('link', { name: /리뷰 쓰기/ })
  expect(write.textContent).toBe('리뷰 쓰기+10점')
})

test('리뷰 쓰기는 그 프로그램의 리뷰 쓰기 주소다', async () => {
  const { router } = open()
  await userEvent.click(await screen.findByRole('link', { name: /리뷰 쓰기/ }))
  expect(router.state.location.pathname + router.state.location.search).toBe('/reviews/new?program=30122')
})

test('리뷰를 모두 썼거나 활동이 없으면 각자 안내다', async () => {
  open({ ...SHARE, todo: [] })
  await screen.findByText('참여한 활동의 리뷰를 모두 썼어요. 참여했던 활동이 더 있다면 추가해 주세요')
  expect(heading('리뷰를 기다리는 활동')!.textContent).toBe('리뷰를 기다리는 활동')
})

test('참여한 활동이 없으면 활동을 고르라는 안내다', async () => {
  open({ ...SHARE, todo: [], done: [], has_activities: false })
  await screen.findByText('참여한 활동이 아직 없어요. 아래에서 참여했던 프로그램을 골라 주세요')
})

test('내가 쓴 리뷰는 별점과 조회수·도움돼요·받은 질문이고 누르면 그 리뷰다', async () => {
  const { router } = open()
  await screen.findByText('겨울방학 IT 기업 현장실습생 모집', { selector: '.sn-done b' })
  expect(heading('내가 쓴 리뷰')!.textContent).toBe('내가 쓴 리뷰1')
  const done = document.querySelector<HTMLAnchorElement>('.sn-done')!
  expect(done.querySelector('.sn-done-head small')!.textContent).toBe('내가 준 별점 5.0')
  expect([...done.querySelectorAll('.sn-tiles > span')].map((t) => t.textContent)).toEqual(['41조회수', '1도움돼요', '2받은 질문'])
  await userEvent.click(done)
  expect(router.state.location.pathname).toBe('/reviews/501')
})

test('쓴 리뷰가 없으면 내가 쓴 리뷰 구역이 없다', async () => {
  open({ ...SHARE, done: [] })
  await screen.findByText('진로를 어떻게 정하셨나요?')
  expect(heading('내가 쓴 리뷰')).toBeUndefined()
})

test('내 순위는 등수·점수·목표와 막대이고 누르면 랭킹이다', async () => {
  const { router } = open()
  const rank = (await screen.findByText('내 순위')).closest<HTMLAnchorElement>('a')!
  expect(rank.querySelector('.sn-rank-top')!.textContent).toBe('내 순위3등49점2등까지 6점')
  expect(within(rank).getByRole('progressbar').getAttribute('aria-valuenow')).toBe('89')
  await userEvent.click(rank)
  expect(router.state.location.pathname).toBe('/ranking')
})

test('1등이면 목표 자리에 지금 1등이에요이다', async () => {
  open({ ...SHARE, my_rank: { ...SHARE.my_rank, rank: 1, goal_rank: null, goal_left: null } })
  expect((await screen.findByText('내 순위')).parentElement!.textContent).toBe('내 순위1등49점지금 1등이에요')
})

test('0점이면 등수 자리에 리뷰를 쓰면 랭킹에 올라요이고 점수가 없다', async () => {
  open({ ...SHARE, my_rank: { ...SHARE.my_rank, rank: null, score: 0, goal_rank: null, goal_left: null, progress: 0 } })
  expect((await screen.findByText('내 순위')).parentElement!.textContent).toBe('내 순위리뷰를 쓰면 랭킹에 올라요')
})
