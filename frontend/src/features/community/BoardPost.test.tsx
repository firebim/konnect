import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createBrowserRouter, createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { useState } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { BoardPost, Me } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import konnect from '../../mocks/board-konnect.json'
import news from '../../mocks/board-news.json'
import alumni from '../../mocks/profile-alumni.json'
import { BoardPostPage } from './BoardPost.tsx'

// Board 글 상세(front.md F71, 시안 v2 post, v2-1106 3-4절·4절). 오늘은 2026-11-02(한국 날짜)다.
const ME = alumni as Me
const posts = [...konnect.items, ...news.items] as BoardPost[]
const post = (id: number) => posts.find((p) => p.id === id)!
const JOB = post(6) // 채용 · 인턴, 송○○ 12학번, 반응 14, 오늘 올림
const EVENT = post(1) // 행사 · 홈커밍, 11/6 마감, 반응 42, 어제 올림

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-02T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }
const json = (body: unknown, status = 200): Answer => ({ status, body })

function open(data: BoardPost, answer: (method: string, url: string) => Answer = () => json({})) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const url = input.replace(/^.*\/api/, '')
      calls.push(`${method} ${url}`)
      const a = answer(method, url)
      return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter(
    [
      { path: '/board/:id', element: <BoardPostPage data={data} me={ME} /> },
      { path: '/chat/:id', element: <p>대화방</p> },
    ],
    { initialEntries: [`/board/${data.id}`] },
  )
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { calls, router }
}

const info = () => {
  const dl = screen.getByRole('main').querySelector('dl')!
  return [...dl.querySelectorAll('dt')].map((dt) => `${dt.textContent}: ${dt.nextElementSibling?.textContent}`)
}
const button = (name: string) => screen.getByRole('button', { name })
const toastText = () => screen.getByRole('status').textContent

test('채용 글: 종류·세부 → 제목 → 올린 사람·반응 수 → 정보 → 내용 → 반응·문의하기', () => {
  open(JOB)
  const main = screen.getByRole('main')
  const text = main.textContent!
  const order = ['채용 · 인턴', JOB.title, '송○○ · 12학번 졸업 · 14명이 관심 있어요', '정보', '내용', JOB.body, '관심 있어요 14', '문의하기']
  const at = order.map((s) => text.indexOf(s))
  expect(at.every((n) => n >= 0)).toBe(true)
  expect(at).toEqual([...at].sort((a, b) => a - b))
  expect(screen.getByRole('heading', { level: 1, name: JOB.title })).toBeTruthy()
  expect(info()).toEqual(['마감: 11/15(토) 마감', '고용 형태: 인턴', '대상: 재학생', '올린 사람: 송○○ · 12학번 졸업', '올린 날: 오늘'])
  expect(screen.queryByText(/^D-/)).toBeNull()
  expect(screen.queryByRole('button', { name: '카카오톡으로 공유' })).toBeNull()
})

test('행사 글: D-day, 일시·장소, 주최, ○일 전, 카카오톡으로 공유 창', async () => {
  open(EVENT)
  expect(screen.getByText('행사 · 홈커밍')).toBeTruthy()
  expect(screen.getByText('D-4')).toBeTruthy()
  expect(screen.getByText('경영정보학부 학생회 · 42명이 함께 가요')).toBeTruthy()
  expect(info()).toEqual(['일시·장소: 11/6(목) 18:00 · 본부관 학술회의장', '주최: 경영정보학부 학생회', '올린 날: 1일 전'])
  expect(screen.queryByRole('button', { name: '문의하기' })).toBeNull()
  await userEvent.click(button('카카오톡으로 공유'))
  expect(within(screen.getByRole('dialog')).getByRole('button', { name: '카카오톡으로 보내기' })).toBeTruthy()
})

test('경조사·모임 글은 올린 사람이고 일시가 없으면 그 줄이 없다', () => {
  open({ ...post(12), schedule: null })
  expect(screen.getByText('경조사 · 부고')).toBeTruthy()
  expect(info()).toEqual(['올린 사람: 장○○ · 14학번 졸업', '올린 날: 오늘'])
  expect(button('위로해요 24')).toBeTruthy()
  expect(button('카카오톡으로 공유')).toBeTruthy()
})

test('지난 행사는 D-day를 보이지 않는다', () => {
  open({ ...EVENT, due: '2026-11-01' })
  expect(screen.queryByText(/^D-/)).toBeNull()
})

test('보낸 문의가 대기·미수락이면 v2 상태 글로 잠기고, 수락이면 대화하기로 대화방에 간다', async () => {
  const { router } = open({ ...JOB, request: { id: 9010, status: 'pending' } })
  expect((button('수락 대기 중') as HTMLButtonElement).disabled).toBe(true)
  expect(screen.queryByRole('button', { name: '문의하기' })).toBeNull()
  router.dispose()
  cleanup()

  open({ ...JOB, request: { id: 9010, status: 'declined' } })
  expect((button('미수락') as HTMLButtonElement).disabled).toBe(true)
  cleanup()

  const accepted = open({ ...JOB, request: { id: 9010, status: 'accepted' } })
  await userEvent.click(button('대화하기'))
  expect(accepted.router.state.location.pathname).toBe('/chat/9010')
})

test('같은 글을 다시 받으면 새 값(문의 상태·반응 수)으로 그린다', async () => {
  // 다시 받기(shell 4-4절)로 같은 주소의 데이터가 바뀌는 것을 부모가 새 값을 넘기는 것으로 흉내 낸다.
  function Host() {
    const [d, setD] = useState<BoardPost>({ ...JOB, request: { id: 9010, status: 'pending' } })
    return (
      <>
        <button type="button" onClick={() => setD({ ...JOB, reactions: 20, request: { id: 9010, status: 'accepted' } })}>
          다시 받기
        </button>
        <BoardPostPage data={d} me={ME} />
      </>
    )
  }
  const router = createMemoryRouter([{ path: '/board/:id', element: <Host /> }], { initialEntries: ['/board/6'] })
  render(<RouterProvider router={router} />)
  expect(button('수락 대기 중')).toBeTruthy()
  await userEvent.click(button('다시 받기'))
  expect(button('대화하기')).toBeTruthy()
  expect(button('관심 있어요 20')).toBeTruthy()
})

test.each([
  ['성공', 200, { reactions: 15, reacted: true }],
  ['실패', 500, { detail: { code: 'server_error' } }],
])('반응을 저장하는 동안 같은 글을 다시 받으면 앞 요청의 %s 응답이 새 값을 덮어쓰지 않는다', async (_, status, body) => {
  let answer!: () => void
  vi.stubGlobal(
    'fetch',
    vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          answer = () => resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))
        }),
    ),
  )
  function Host() {
    const [d, setD] = useState<BoardPost>(JOB)
    return (
      <>
        <button type="button" onClick={() => setD({ ...JOB, reactions: 20 })}>
          다시 받기
        </button>
        <BoardPostPage data={d} me={ME} />
      </>
    )
  }
  const router = createMemoryRouter([{ path: '/board/:id', element: <Host /> }], { initialEntries: ['/board/6'] })
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  await userEvent.click(button('관심 있어요 14'))
  expect(button('관심 있어요 15')).toBeTruthy()
  await userEvent.click(button('다시 받기'))
  expect(button('관심 있어요 20').getAttribute('aria-pressed')).toBe('false')
  answer()
  await vi.waitFor(() => expect(vi.mocked(fetch)).toHaveBeenCalledTimes(1))
  await new Promise((r) => setTimeout(r, 0))
  expect(button('관심 있어요 20').getAttribute('aria-pressed')).toBe('false')
})

test('반응을 누르면 PUT, 다시 누르면 DELETE이고 버튼과 위 줄의 숫자가 바로 바뀐다', async () => {
  const { calls } = open(EVENT, (method) => json(method === 'PUT' ? { reactions: 43, reacted: true } : { reactions: 42, reacted: false }))
  await userEvent.click(button('함께 가요 42'))
  expect(button('함께 가요 43').getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByText('경영정보학부 학생회 · 43명이 함께 가요')).toBeTruthy()
  expect(calls).toContain(`PUT /board/1/reaction?me_id=${ME.id}`)
  await userEvent.click(button('함께 가요 43'))
  expect(button('함께 가요 42').getAttribute('aria-pressed')).toBe('false')
  expect(calls).toContain(`DELETE /board/1/reaction?me_id=${ME.id}`)
})

test('반응을 저장하지 못하면 되돌리고 저장 실패 토스트다', async () => {
  open(EVENT, () => json({ detail: { code: 'post_not_found' } }, 404))
  await userEvent.click(button('함께 가요 42'))
  await vi.waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(button('함께 가요 42').getAttribute('aria-pressed')).toBe('false')
})

// 주소 표(App.tsx)로 연다. 위쪽 줄 제목은 그 글의 게시판이고, 없는 글이면 찾을 수 없는 화면이다.
function openApp(path: string) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const p = /\/api(\/[^?]*)/.exec(input)?.[1] ?? input
      calls.push(p)
      const found = p.startsWith('/board/') && posts.find((x) => `/board/${x.id}` === p)
      const res = p === '/me' ? json(alumni) : found ? json(found) : json({ detail: { code: 'post_not_found' } }, 404)
      return new Response(JSON.stringify(res.body), { status: res.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  window.history.replaceState(null, '', path)
  render(<App router={createBrowserRouter(routes)} />)
  return calls
}

test('/board/{번호}는 그 글을 받고 위쪽 줄 제목이 Konnect Board다', async () => {
  const calls = openApp('/board/6')
  expect(await screen.findByRole('heading', { level: 1, name: JOB.title })).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'Konnect Board' })).toBeTruthy()
  expect(calls).toContain('/board/6')
})

test('전달합니다 글의 위쪽 줄 제목은 전달합니다다', async () => {
  openApp('/board/12')
  expect(await screen.findByRole('heading', { name: '전달합니다' })).toBeTruthy()
})

test('없는 글(404)이나 숫자가 아닌 주소는 찾을 수 없는 화면이다', async () => {
  openApp('/board/999')
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  cleanup()
  const calls = openApp('/board/abc')
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(calls).not.toContain('/board/abc')
})
