import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, useLoaderData } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { Me, Share } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import share from '../../mocks/share.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { refreshWith, shouldReload } from '../shell/nav.ts'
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
function open(data: Share = SHARE, answer?: (method: string, path: string) => Response | undefined, me: Me = alumni as Me) {
  const calls = serve(data, answer)
  const onCountsChanged = vi.fn()
  function Screen() {
    const parts = { data: useLoaderData<Share>(), me, onCountsChanged }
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

// 제목 바로 밑, 첫 카드 위에 있는 안내 창(시안과-다른-것.md 83번 행을 시안 fbba794가 이어받음). 졸업생에게만 점수가 붙는다.
const follows = (a: Element, b: Element) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)

test('답을 기다리는 후배가 있으면 제목 밑 안내 창이 후배 수를 알리고, 졸업생에게는 최대 +8점과 포인트 UP을 더한다', async () => {
  open()
  await screen.findByText('진로를 어떻게 정하셨나요?')
  const notice = document.querySelector('.sn-notice')!
  expect(notice.querySelector('b')!.textContent).toBe('후배 2명이 선배님의 조언을 기다리고 있어요!')
  expect(notice.querySelector('small')!.textContent).toBe('24시간 내 답변 시 최대 +8점 적립')
  expect(notice.querySelector('.sn-notice-pill')!.textContent).toBe('포인트 UP')
  expect(notice.querySelector('svg.siren')).toBeTruthy()
  expect(follows(heading('답을 기다리는 후배')!, notice)).toBe(true)
  expect(follows(notice, card('진로를 어떻게 정하셨나요?'))).toBe(true)
})

test('재학생이 여는 경험 나누기의 안내 창은 점수와 포인트 UP 없이 안내만이다', async () => {
  open(SHARE, undefined, student as Me)
  await screen.findByText('진로를 어떻게 정하셨나요?')
  const notice = document.querySelector('.sn-notice')!
  expect(notice.querySelector('b')!.textContent).toBe('후배 2명이 선배님의 조언을 기다리고 있어요!')
  expect(notice.querySelector('small')).toBeNull()
  expect(notice.querySelector('.sn-notice-pill')).toBeNull()
})

test('후배가 없으면 안내 창이 없다', async () => {
  open({ ...SHARE, waiting: [] })
  await screen.findByText('지금 답을 기다리는 후배가 없어요')
  expect(document.querySelector('.sn-notice')).toBeNull()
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

// 넘기는 카드(3-13절, 시안 fbba794). 후배가 여럿이면 카드를 옆으로 넘기고, 남은 시간이 가장 적은 카드가 맨 앞이다.
const asked = (id: number, fast_until: string | null) => ({ ...SHARE.waiting[0], id, question: `질문 ${id}`, fast_until })
const THREE: Share = {
  ...SHARE,
  waiting: [asked(1, '2026-10-27T13:00:00+09:00'), asked(2, '2026-10-28T09:00:00+09:00'), asked(3, null)],
}
const questions = () => [...document.querySelectorAll('.sn-carousel > .sn-wait .sn-wait-q')].map((q) => q.textContent)
const dots = () => screen.getAllByRole('button', { name: /번째 후배 카드/ })
const pager = () => document.querySelector('.sn-pg')!.textContent
// jsdom은 배치를 하지 않아 카드 간격(300)과 밀린 만큼을 손으로 준다.
function slide(left: number) {
  const box = document.querySelector<HTMLElement>('.sn-carousel')!
  ;[...box.children].forEach((c, i) => Object.defineProperty(c, 'offsetLeft', { configurable: true, value: 20 + i * 300 }))
  Object.defineProperty(box, 'scrollLeft', { configurable: true, value: left })
  fireEvent.scroll(box)
  return box
}

test('후배가 여럿이면 카드를 옆으로 넘기는 상자에 담고, 제목 줄 오른쪽에 1/N과 점이 있다', async () => {
  open(THREE)
  await screen.findByText('질문 1')
  expect(questions()).toEqual(['질문 1', '질문 2', '질문 3'])
  const row = document.querySelector('.sn-h-row.first')!
  expect(row.querySelector('h2')!.textContent).toBe('답을 기다리는 후배3')
  expect(pager()).toBe('1/3')
  expect(dots().map((d) => d.getAttribute('aria-current'))).toEqual(['true', null, null])
})

test('후배가 한 명이면 넘기는 상자도 1/N도 점도 없다', async () => {
  open({ ...SHARE, waiting: [SHARE.waiting[0]] })
  await screen.findByText('진로를 어떻게 정하셨나요?')
  expect(document.querySelector('.sn-carousel')).toBeNull()
  expect(document.querySelector('.sn-pg')).toBeNull()
  expect(screen.queryAllByRole('button', { name: /번째 후배 카드/ })).toHaveLength(0)
  expect(document.querySelector('.urgent')).toBeNull()
})

test('남은 시간이 가장 적은 카드가 맨 앞이고 지났거나 없는 카드는 원래 순서대로 뒤에 간다', async () => {
  const [a, b, c] = THREE.waiting
  open({ ...SHARE, waiting: [c, b, asked(4, '2026-10-27T11:00:00+09:00'), a] })
  await screen.findByText('질문 1')
  expect(questions()).toEqual(['질문 1', '질문 2', '질문 3', '질문 4'])
})

test('여럿일 때 맨 앞 카드만 급한 카드이고 응답 상자도 붉다', async () => {
  open(THREE)
  await screen.findByText('질문 1')
  const [first, second] = [...document.querySelectorAll('.sn-carousel > .sn-wait')]
  expect(first.classList.contains('urgent')).toBe(true)
  expect(first.querySelector('.sn-fast')!.classList.contains('urgent')).toBe(true)
  expect(second.classList.contains('urgent')).toBe(false)
  expect(second.querySelector('.sn-fast')!.classList.contains('urgent')).toBe(false)
})

test('맨 앞 카드의 시간이 이미 지났으면 급한 카드가 없다', async () => {
  open({ ...SHARE, waiting: [asked(1, '2026-10-27T11:00:00+09:00'), asked(2, null)] })
  await screen.findByText('질문 1')
  expect(document.querySelector('.urgent')).toBeNull()
})

test('옆으로 넘기면 1/N과 점이 보이는 카드를 따라간다', async () => {
  open(THREE)
  await screen.findByText('질문 1')
  slide(300)
  expect(pager()).toBe('2/3')
  expect(dots().map((d) => d.getAttribute('aria-current'))).toEqual([null, 'true', null])
  // 끝까지 밀어도 카드 한 장 모자라게 멈추는 만큼은 반올림으로 마지막 카드다.
  slide(590)
  expect(pager()).toBe('3/3')
})

test('점을 누르면 그 카드로 옮긴다', async () => {
  open(THREE)
  await screen.findByText('질문 1')
  const box = slide(0)
  const scrollTo = vi.fn()
  box.scrollTo = scrollTo
  await userEvent.click(dots()[2])
  expect(scrollTo).toHaveBeenCalledWith({ left: 600, behavior: 'smooth' })
})

test('움직임 줄이기를 켠 사람은 점을 눌러도 부드럽게 밀지 않고 바로 옮긴다(base 7-10절)', async () => {
  // 화면 틀(Frame)이 창 폭을 지켜보므로 addEventListener도 둔다.
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: q === '(prefers-reduced-motion: reduce)',
    addEventListener: () => {},
    removeEventListener: () => {},
  }))
  open(THREE)
  await screen.findByText('질문 1')
  const box = slide(0)
  const scrollTo = vi.fn()
  box.scrollTo = scrollTo
  await userEvent.click(dots()[2])
  expect(scrollTo).toHaveBeenCalledWith({ left: 600, behavior: 'auto' })
})

test('카드가 줄어도 1/N과 점은 남은 카드 안에 머문다', async () => {
  let loaded = 0
  const { router } = open(THREE, (_, path) => (path === '/share' && ++loaded > 1 ? json({ ...THREE, waiting: THREE.waiting.slice(0, 2) }) : undefined))
  await screen.findByText('질문 1')
  slide(590)
  expect(pager()).toBe('3/3')
  await act(() => refreshWith(() => router.revalidate()))
  await waitFor(() => expect(dots()).toHaveLength(2))
  expect(pager()).toBe('2/2')
  expect(dots()[1].getAttribute('aria-current')).toBe('true')
})

test('열어 둔 동안 맨 앞 카드의 시간이 지나도 순서는 그대로이고 급한 표시만 풀린다', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
  open({ ...SHARE, waiting: [asked(2, '2026-10-28T09:00:00+09:00'), asked(1, '2026-10-27T12:01:30+09:00')] })
  await screen.findByText('질문 1')
  expect(document.querySelector('.sn-carousel > .sn-wait')!.classList.contains('urgent')).toBe(true)
  await act(async () => void vi.advanceTimersByTime(120_000))
  expect(questions()).toEqual(['질문 1', '질문 2'])
  expect(document.querySelector('.urgent')).toBeNull()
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
  expect(calls).toContain(`POST /chat/9003/accept?me_id=${alumni.id}`)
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
    method === 'POST' ? json({ status: path.includes('/undo-decline') ? 'pending' : 'declined' }) : undefined,
  )
  await screen.findByText('진로를 어떻게 정하셨나요?')
  await userEvent.click(screen.getByRole('button', { name: '이번엔 다른 선배에게 넘길게요' }))
  const dialog = screen.getByRole('dialog', { name: '정말 거절하시겠습니까?' })
  expect(dialog.textContent).toContain("거절하면 후배에게는 '미수락'으로 보여요")
  await userEvent.click(within(dialog).getByRole('button', { name: '거절하기' }))
  expect((await screen.findByRole('status')).textContent).toBe('요청을 거절했어요 · 되돌리기')
  expect(calls).toContain(`POST /chat/9003/decline?me_id=${alumni.id}`)
  expect(onCountsChanged).toHaveBeenCalledTimes(1)
  // 창이 닫히는 옮기기와 겹쳐 두 번 받을 수 있어 수는 세지 않는다.
  await vi.waitFor(() => expect(loads(calls)).toBeGreaterThan(1))
  expect(screen.queryByRole('dialog')).toBeNull()
  const before = loads(calls)
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  await vi.waitFor(() => expect(loads(calls)).toBeGreaterThan(before))
  expect(calls).toContain(`POST /chat/9003/undo-decline?me_id=${alumni.id}`)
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

// me_id(6-17절). 새 계정이 그 방의 실제 상대여도 옛 탭의 수락·거절이 통과하지 못한다. 계정이 바뀐 409는 다시 받지 않고 토스트만 띄운다.
test('수락이 409 account_changed면 토스트뿐이고 다시 받지 않으며 대화방으로 가지 않는다', async () => {
  const { calls, router } = open(SHARE, (method) => (method === 'POST' ? json({ detail: { code: 'account_changed' } }, 409) : undefined))
  await screen.findByText('진로를 어떻게 정하셨나요?')
  await userEvent.click(within(card('진로를 어떻게 정하셨나요?')).getByRole('button', { name: '답변하기' }))
  expect((await screen.findByRole('status')).textContent).toBe(ACCOUNT_CHANGED)
  expect(loads(calls)).toBe(1)
  expect(router.state.location.pathname).toBe('/share')
})

test('거절이 409 account_changed면 토스트를 띄우고 창이 그대로이며 다시 받지 않는다', async () => {
  const { calls } = open(SHARE, (method) => (method === 'POST' ? json({ detail: { code: 'account_changed' } }, 409) : undefined))
  await screen.findByText('진로를 어떻게 정하셨나요?')
  await userEvent.click(screen.getByRole('button', { name: '이번엔 다른 선배에게 넘길게요' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  expect((await screen.findByRole('status')).textContent).toBe(ACCOUNT_CHANGED)
  await vi.waitFor(() => expect(screen.getByRole('button', { name: '거절하기' })).toHaveProperty('disabled', false))
  expect(screen.getByRole('dialog', { name: '정말 거절하시겠습니까?' })).toBeTruthy()
  expect(loads(calls)).toBe(1)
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

// 리뷰를 기다리는 활동이 둘 이상이면 처음 하나만 보이고 제목 줄 오른쪽 '전체보기'로 모두 본다(시안 fbba794).
const TWO_TODO: Share = {
  ...SHARE,
  todo: [SHARE.todo[0], { ...SHARE.todo[0], program: { ...SHARE.todo[0].program, id: 30123, title: '교환학생 파견 설명회' } }],
}
const todoTitles = () => [...document.querySelectorAll('.sn-todo-main b')].map((b) => b.textContent)

test('활동이 둘 이상이면 처음 하나만 보이고 전체보기를 누르면 모두, 접기를 누르면 다시 하나다', async () => {
  open(TWO_TODO)
  await screen.findByText('2026 하계 해외 단기 연수 참가자 모집')
  expect(heading('리뷰를 기다리는 활동')!.textContent).toBe('리뷰를 기다리는 활동2')
  expect(todoTitles()).toEqual(['2026 하계 해외 단기 연수 참가자 모집'])
  await userEvent.click(screen.getByRole('button', { name: '전체보기' }))
  expect(todoTitles()).toEqual(['2026 하계 해외 단기 연수 참가자 모집', '교환학생 파견 설명회'])
  await userEvent.click(screen.getByRole('button', { name: '접기' }))
  expect(todoTitles()).toEqual(['2026 하계 해외 단기 연수 참가자 모집'])
  expect(screen.getByRole('button', { name: '전체보기' })).toBeTruthy()
})

test('활동이 하나이거나 없으면 전체보기가 없다', async () => {
  open()
  await screen.findByText('2026 하계 해외 단기 연수 참가자 모집')
  expect(screen.queryByRole('button', { name: /전체보기|접기/ })).toBeNull()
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

test('내가 준 별점은 노란 별 배지이고 읽는 글에는 내가 준 별점이 붙으며, 카드에는 화살표가 없다', async () => {
  open()
  await screen.findByText('겨울방학 IT 기업 현장실습생 모집', { selector: '.sn-done b' })
  const star = document.querySelector('.sn-done-head .sn-star')!
  expect(star.querySelector('svg')).toBeTruthy()
  expect(star.querySelector('b')!.textContent).toBe('5.0')
  expect(star.querySelector('.sr-only')!.textContent).toBe('내가 준 별점 ')
  expect(document.querySelector('.sn-done .chev')).toBeNull()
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


// 참여했던 활동 추가하기(F57 ②, 3-13절 ②, 3-14절). 창 안의 일은 ActivitiesSheet.test.tsx가 본다.
const ACTIVITIES = { items: [{ program: { id: 30122, title: '2026 하계 해외 단기 연수 참가자 모집', category: 'intl', dept: '국제교류팀' }, picked: true, auto: false }] }
const PICKS = { items: [{ id: 41520, title: '데이터 분석 공모전', category: 'club', dept: '경영대학', posted_at: '2026-09-01' }] }
const activityApi = (_: string, path: string) =>
  path === '/me/activities' ? json(ACTIVITIES) : path.startsWith('/programs/pick') ? json(PICKS) : undefined
const catNames = () =>
  within(screen.getByRole('group', { name: '카테고리' }))
    .getAllByRole('button')
    .map((b) => b.textContent)

test('리뷰를 기다리는 활동 카드 맨 아래 참여했던 활동 추가하기는 참여한 활동 추가 창을 연다', async () => {
  open(SHARE, activityApi)
  const add = await screen.findByRole('button', { name: '참여했던 활동 추가하기' })
  expect(add.closest('.sn-todos')).toBeTruthy()
  expect(add.querySelector('svg.plus-c')).toBeTruthy()
  await userEvent.click(add)
  const dialog = await screen.findByRole('dialog', { name: '참여했던 활동' })
  await within(dialog).findByText('데이터 분석 공모전')
  // 졸업생은 한국어·문화를 고를 수 없다(programs 4-2절).
  expect(catNames()).not.toContain('한국어·문화')
})

test('활동이 없을 때도 참여했던 활동 추가하기가 있다', async () => {
  open({ ...SHARE, todo: [], done: [], has_activities: false }, activityApi)
  await screen.findByText('참여한 활동이 아직 없어요. 아래에서 참여했던 프로그램을 골라 주세요')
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
