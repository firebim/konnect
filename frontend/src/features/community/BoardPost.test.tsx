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
import mine from '../../mocks/board-post-mine.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import { BoardPostPage } from './BoardPost.tsx'

// Board 글 상세(front.md F71·F87, 시안 v2 post·boardPeople·boardWatcher, v2-1106 3-4절·4절·10-2·10-3). 오늘은 2026-11-02(한국 날짜)다.
const ME = alumni as Me // 김선배
const STUDENT = student as Me
const posts = [...konnect.items, ...news.items] as BoardPost[]
const post = (id: number) => posts.find((p) => p.id === id)!
const JOB = post(7) // 채용 · 계약직, 대상 졸업생, 유○○ 18학번, 반응 8, 어제 올림
const STUDENT_JOB = post(6) // 채용 · 인턴, 대상 재학생, 송○○ 12학번, 반응 14, 오늘 올림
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

function open(data: BoardPost, answer: (method: string, url: string) => Answer = () => json({}), me = ME) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const url = input.replace(/^.*\/api/, '')
      calls.push(`${method} ${url}`)
      const a = answer(method, url)
      // 204는 본문이 없어야 한다.
      if (a.status === 204) return new Response(null, { status: 204 })
      return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter(
    [
      { path: '/board/:id', element: <BoardPostPage data={data} me={me} /> },
      { path: '/chat/:id', element: <p>대화방</p> },
      { path: '/board', element: <p>Board 목록</p> },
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
// 제목 아래 반응한 사람 얼굴의 글자(글자 없는 동그라미는 '')
const faces = () => [...screen.getByRole('main').querySelectorAll('.bd-people i')].map((i) => i.textContent)

test('채용 글: 종류·세부 → 제목 → 올린 사람 → 얼굴·반응 수 → 정보 → 내용 → 찜하기·문의하기', () => {
  open(JOB)
  const main = screen.getByRole('main')
  const text = main.textContent!
  const order = ['채용 · 계약직', JOB.title, '유○○ · 18학번 졸업', '8명이 찜했어요', '정보', '내용', JOB.body, '찜하기', '문의하기']
  const at = order.map((s) => text.indexOf(s))
  expect(at.every((n) => n >= 0)).toBe(true)
  expect(at).toEqual([...at].sort((a, b) => a - b))
  expect(screen.getByRole('heading', { level: 1, name: JOB.title })).toBeTruthy()
  expect(info()).toEqual(['마감: 11/22(토) 마감', '고용 형태: 계약직', '대상: 졸업생', '올린 사람: 유○○ · 18학번 졸업', '올린 날: 1일 전'])
  expect(button('찜하기').getAttribute('aria-pressed')).toBe('false')
  expect(screen.queryByText(/^D-/)).toBeNull()
  expect(screen.queryByRole('button', { name: '카카오톡으로 공유' })).toBeNull()
})

test('행사 글: D-day, 일시·장소, 주최, ○일 전, 카카오톡으로 공유 창', async () => {
  open(EVENT)
  expect(screen.getByText('행사 · 홈커밍')).toBeTruthy()
  expect(screen.getByText('D-4')).toBeTruthy()
  expect(screen.getByText('42명이 참여해요')).toBeTruthy()
  // 얼굴은 실명 없이 글자 없는 동그라미 3개다(10-3).
  expect(faces()).toEqual(['', '', ''])
  expect(info()).toEqual(['일시·장소: 11/6(목) 18:00 · 본부관 학술회의장', '주최: 경영정보학부 학생회', '올린 날: 1일 전'])
  expect(screen.queryByRole('button', { name: '문의하기' })).toBeNull()
  await userEvent.click(button('카카오톡으로 공유'))
  expect(within(screen.getByRole('dialog')).getByRole('button', { name: '카카오톡으로 보내기' })).toBeTruthy()
})

test('경조사·모임 글은 올린 사람이고 일시가 없으면 그 줄이 없다', () => {
  open({ ...post(12), schedule: null })
  expect(screen.getByText('경조사 · 부고')).toBeTruthy()
  expect(info()).toEqual(['올린 사람: 장○○ · 14학번 졸업', '올린 날: 오늘'])
  expect(button('위로해요')).toBeTruthy()
  expect(screen.getByText('24명이 위로해요')).toBeTruthy()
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
  const router = createMemoryRouter([{ path: '/board/:id', element: <Host /> }], { initialEntries: ['/board/7'] })
  render(<RouterProvider router={router} />)
  expect(button('수락 대기 중')).toBeTruthy()
  await userEvent.click(button('다시 받기'))
  expect(button('대화하기')).toBeTruthy()
  expect(screen.getByText('20명이 찜했어요')).toBeTruthy()
})

test.each([
  ['성공', 200, { reactions: 9, reacted: true }],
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
  const router = createMemoryRouter([{ path: '/board/:id', element: <Host /> }], { initialEntries: ['/board/7'] })
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  await userEvent.click(button('찜하기'))
  expect(button('9명 찜함')).toBeTruthy()
  await userEvent.click(button('다시 받기'))
  expect(button('찜하기').getAttribute('aria-pressed')).toBe('false')
  answer()
  await vi.waitFor(() => expect(vi.mocked(fetch)).toHaveBeenCalledTimes(1))
  await new Promise((r) => setTimeout(r, 0))
  expect(button('찜하기').getAttribute('aria-pressed')).toBe('false')
  expect(screen.getByText('20명이 찜했어요')).toBeTruthy()
})

test('반응을 누르면 PUT이고 버튼이 N명 참여 중, 맨 앞 얼굴이 내 이름 첫 글자다. 다시 누르면 DELETE이고 취소 안내가 뜬다', async () => {
  const { calls } = open(EVENT, (method) => json(method === 'PUT' ? { reactions: 43, reacted: true } : { reactions: 42, reacted: false }))
  await userEvent.click(button('참여하기'))
  expect(button('43명 참여 중').getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByText('43명이 참여해요')).toBeTruthy()
  expect(faces()).toEqual(['김', '', ''])
  expect(calls).toContain(`PUT /board/1/reaction?me_id=${ME.id}`)
  await userEvent.click(button('43명 참여 중'))
  expect(button('참여하기').getAttribute('aria-pressed')).toBe('false')
  expect(faces()).toEqual(['', '', ''])
  expect(calls).toContain(`DELETE /board/1/reaction?me_id=${ME.id}`)
  await vi.waitFor(() => expect(toastText()).toBe('참여를 취소했어요'))
})

test('얼굴은 반응 수만큼(3개까지)이다', () => {
  open({ ...EVENT, reactions: 1, reacted: true })
  expect(faces()).toEqual(['김'])
  cleanup()
  open({ ...EVENT, reactions: 0 })
  expect(faces()).toEqual([])
  expect(screen.getByText('0명이 참여해요')).toBeTruthy()
})

test('경조사 반응: 누른 뒤 버튼은 N명이 축하해요다', async () => {
  open(post(11), () => json({ reactions: 37, reacted: true }))
  await userEvent.click(button('축하해요'))
  expect(button('37명이 축하해요').getAttribute('aria-pressed')).toBe('true')
})

test('대상 재학생 채용을 보는 졸업생은 반응 버튼 없이 후배 N명이 찜했어요이고 문의하기는 있다', () => {
  open(STUDENT_JOB)
  expect(screen.getByText('후배 14명이 찜했어요')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /찜/ })).toBeNull()
  expect(button('문의하기')).toBeTruthy()
})

test('대상 재학생 채용을 보는 재학생은 찜하기다', () => {
  open(STUDENT_JOB, undefined, STUDENT)
  expect(screen.getByText('14명이 찜했어요')).toBeTruthy()
  expect(button('찜하기')).toBeTruthy()
})

test('반응이 403 not_target이면 되돌리고 공통 토스트다', async () => {
  open(JOB, () => json({ detail: { code: 'not_target' } }, 403))
  await userEvent.click(button('찜하기'))
  await vi.waitFor(() => expect(toastText()).toBe('요청을 처리하지 못했어요. 다시 시도해 주세요'))
  expect(button('찜하기').getAttribute('aria-pressed')).toBe('false')
})

test('반응을 저장하지 못하면 되돌리고 저장 실패 토스트다', async () => {
  open(EVENT, () => json({ detail: { code: 'post_not_found' } }, 404))
  await userEvent.click(button('참여하기'))
  await vi.waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(button('참여하기').getAttribute('aria-pressed')).toBe('false')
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
  expect(await screen.findByRole('heading', { level: 1, name: STUDENT_JOB.title })).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'Konnect Board' })).toBeTruthy()
  expect(calls).toContain('/board/6')
})

test('Notice 글의 위쪽 줄 제목은 Notice다', async () => {
  openApp('/board/12')
  expect(await screen.findByRole('heading', { name: 'Notice' })).toBeTruthy()
})

test('없는 글(404)이나 숫자가 아닌 주소는 찾을 수 없는 화면이다', async () => {
  openApp('/board/999')
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  cleanup()
  const calls = openApp('/board/abc')
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(calls).not.toContain('/board/abc')
})

// 선후배 모임(v2-1106 12-2절, 시안 v2 post). ME의 학회는 E-bizen, STUDENT의 학회는 ITIS다.
const MIXER = post(21) // 선후배 모임 · ITIS, 반응 6

test('다른 학회 모임은 막힌 버튼과 참여 조건 줄이고 반응을 보내지 않는다', async () => {
  const { calls } = open(MIXER)
  const off = screen.getByRole('button', { name: 'ITIS 회원만 참여할 수 있어요' }) as HTMLButtonElement
  expect(off.disabled).toBe(true)
  expect(off.className).toBe('cta weak')
  expect(screen.queryByRole('button', { name: '참여하기' })).toBeNull()
  const row = [...document.querySelectorAll('dt')].find((d) => d.textContent === '참여 조건')!
  expect(row.nextElementSibling!.textContent).toBe('ITIS 회원')
  expect(calls).toEqual([])
})

test('내 학회 모임과 누구나 모임은 참여하기다. 누구나는 참여 조건이 누구나다', () => {
  open(MIXER, undefined, STUDENT)
  expect(screen.getByRole('button', { name: '참여하기' })).toBeTruthy()
  cleanup()
  open(post(22))
  expect(screen.getByRole('button', { name: '참여하기' })).toBeTruthy()
  const row = [...document.querySelectorAll('dt')].find((d) => d.textContent === '참여 조건')!
  expect(row.nextElementSibling!.textContent).toBe('누구나')
})

test('학회를 옮겼어도 이미 누른 모임은 취소할 수 있다', async () => {
  const { calls } = open({ ...MIXER, reacted: true }, () => json({ reactions: 5, reacted: false }))
  await userEvent.click(screen.getByRole('button', { name: '6명 참여 중' }))
  expect(calls).toEqual(['DELETE /board/21/reaction?me_id=2048'])
})

test('다른 종류에는 참여 조건 줄이 없다', () => {
  open(EVENT)
  expect([...document.querySelectorAll('dt')].map((d) => d.textContent)).not.toContain('참여 조건')
})

test('학회를 옮긴 사람이 상세에서 참여를 취소해 버튼이 막히면 초점이 공유 버튼으로 간다', async () => {
  open({ ...MIXER, reacted: true }, () => json({ reactions: 5, reacted: false }))
  await userEvent.click(screen.getByRole('button', { name: '6명 참여 중' }))
  expect((screen.getByRole('button', { name: 'ITIS 회원만 참여할 수 있어요' }) as HTMLButtonElement).disabled).toBe(true)
  expect(document.activeElement).toBe(screen.getByRole('button', { name: '카카오톡으로 공유' }))
})

// 글 상세의 저장 버튼. 홈 슬라이드 책갈피와 같은 저장이라 ★관심 탭 '저장한 Board 글'에 모인다(v2-1106 11-5절, 12-5절).
const savedIds = () => JSON.parse(localStorage.getItem(`konnect:rec-saved:${STUDENT.id}`)!)

test('재학생은 글 상세에서 저장하고 취소하며, 슬라이드 책갈피와 같은 곳에 남고 서버에는 보내지 않는다', async () => {
  localStorage.clear()
  const { calls } = open(EVENT, undefined, STUDENT)
  await userEvent.click(button(`${EVENT.title} 저장`))
  expect(button(`${EVENT.title} 저장 취소`).getAttribute('aria-pressed')).toBe('true')
  expect(savedIds()).toEqual([EVENT.id])
  expect(toastText()).toBe('글을 저장했어요')
  await userEvent.click(button(`${EVENT.title} 저장 취소`))
  expect(button(`${EVENT.title} 저장`).getAttribute('aria-pressed')).toBe('false')
  expect(savedIds()).toEqual([])
  expect(toastText()).toBe('저장을 취소했어요')
  expect(calls).toEqual([])
})

test('재학생이 이미 저장한 글은 저장된 모양으로 열린다', () => {
  localStorage.setItem(`konnect:rec-saved:${STUDENT.id}`, JSON.stringify([EVENT.id]))
  open(EVENT, undefined, STUDENT)
  expect(button(`${EVENT.title} 저장 취소`).getAttribute('aria-pressed')).toBe('true')
})

test('같은 화면에서 계정이 바뀌면 새 계정의 저장 상태를 보이고 새 계정에 저장한다', async () => {
  localStorage.clear()
  localStorage.setItem(`konnect:rec-saved:${STUDENT.id}`, JSON.stringify([EVENT.id]))
  const OTHER = { ...STUDENT, id: STUDENT.id + 1 }
  // 내 정보를 다시 받아 번호가 바뀌는 것을 부모가 새 값을 넘기는 것으로 흉내 낸다.
  function Host() {
    const [me, setMe] = useState<Me>(STUDENT)
    return (
      <>
        <button type="button" onClick={() => setMe(OTHER)}>
          계정 바꾸기
        </button>
        <BoardPostPage data={EVENT} me={me} />
      </>
    )
  }
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: <Host /> }])} />)
  expect(button(`${EVENT.title} 저장 취소`)).toBeTruthy()
  await userEvent.click(button('계정 바꾸기'))
  expect(button(`${EVENT.title} 저장`).getAttribute('aria-pressed')).toBe('false')
  await userEvent.click(button(`${EVENT.title} 저장`))
  expect(JSON.parse(localStorage.getItem(`konnect:rec-saved:${OTHER.id}`)!)).toEqual([EVENT.id])
  expect(savedIds()).toEqual([EVENT.id])
})

test('졸업생에게는 저장 버튼이 없다(★관심이 반응한 글이라 모아 볼 곳이 없다)', () => {
  open(EVENT)
  expect(screen.queryByRole('button', { name: `${EVENT.title} 저장` })).toBeNull()
})

// 내 글 고치기·지우기(front.md F105, v2-1106 13절). 내 글은 mocks/board-post-mine.json(행사 · 특강 · 대상 누구나).
const MINE = mine as BoardPost
const menuBtn = () => screen.getByRole('button', { name: '내 글 메뉴' })
const dialog = () => screen.getByRole('dialog')
const field = (name: string) => within(dialog()).getByRole('textbox', { name }) as HTMLInputElement | HTMLTextAreaElement
const inDialog = (name: string) => within(dialog()).getByRole('button', { name })

test('⋯ 내 글 메뉴는 내 글 상세에만 있고 고치기·지우기를 보인다', async () => {
  open(MINE)
  await userEvent.click(menuBtn())
  expect(within(dialog()).getByRole('heading', { name: '내 글 메뉴' })).toBeTruthy()
  expect(inDialog('고치기')).toBeTruthy()
  expect(inDialog('지우기')).toBeTruthy()
  cleanup()
  open(EVENT)
  expect(screen.queryByRole('button', { name: '내 글 메뉴' })).toBeNull()
  cleanup()
  open(EVENT, undefined, STUDENT)
  expect(screen.queryByRole('button', { name: '내 글 메뉴' })).toBeNull()
})

test('고치기: 글의 값으로 채우고 종류·세부·대상은 글자 한 줄과 안내만이다', async () => {
  open(MINE)
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('고치기'))
  expect(within(dialog()).getByRole('heading', { name: '글 고치기' })).toBeTruthy()
  expect(within(dialog()).getByText('행사 · 특강 · 대상 누구나')).toBeTruthy()
  expect(within(dialog()).getByText('종류·세부·대상은 고칠 수 없어요. 바꾸려면 글을 지우고 다시 올려 주세요')).toBeTruthy()
  expect(within(dialog()).queryByRole('group')).toBeNull() // 종류 칩이 없다
  expect(field('제목').value).toBe(MINE.title)
  expect(field('일시·장소').value).toBe(MINE.schedule)
  expect(field('내용').value).toBe(MINE.body)
  expect(inDialog('저장하기')).toBeTruthy()
})

test('고치기: 제목이나 내용이 비면 토스트이고 보내지 않는다', async () => {
  const { calls } = open(MINE)
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('고치기'))
  await userEvent.clear(field('제목'))
  await userEvent.click(inDialog('저장하기'))
  expect(toastText()).toBe('제목과 내용을 적어 주세요')
  expect(calls).toEqual([])
})

test('고치기: PATCH로 세 칸과 me_id만 보내고 창이 닫히며 상세가 고친 값이고 토스트가 뜬다', async () => {
  const { calls } = open(MINE, (method) => (method === 'PATCH' ? json({ ...MINE, title: '새 제목', schedule: null, body: '새 내용' }) : json({})))
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('고치기'))
  await userEvent.clear(field('제목'))
  await userEvent.type(field('제목'), '새 제목')
  await userEvent.clear(field('일시·장소'))
  await userEvent.clear(field('내용'))
  await userEvent.type(field('내용'), '새 내용')
  await userEvent.click(inDialog('저장하기'))
  expect(calls).toEqual([`PATCH /board/${MINE.id}?me_id=${ME.id}`])
  const sent = vi.mocked(fetch).mock.calls.find((c) => c[1]?.method === 'PATCH')![1]!.body as string
  expect(JSON.parse(sent)).toEqual({ title: '새 제목', schedule: '', body: '새 내용' })
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('heading', { level: 1, name: '새 제목' })).toBeTruthy()
  expect(screen.getByText('새 내용')).toBeTruthy()
  expect(toastText()).toBe('글을 고쳤어요')
})

test('고친 응답은 제목·일시·내용만 반영하고 그 사이 누른 반응 상태는 덮어쓰지 않는다', async () => {
  open(MINE, (method) => (method === 'PATCH' ? json({ ...MINE, title: '새 제목', reactions: 9, reacted: true }) : json({})))
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('고치기'))
  await userEvent.click(inDialog('저장하기'))
  expect(await screen.findByRole('heading', { level: 1, name: '새 제목' })).toBeTruthy()
  expect(screen.getByText('0명이 참여해요')).toBeTruthy()
})

test('고치기가 실패하면 창을 그대로 두고 저장 실패 토스트다', async () => {
  open(MINE, (method) => (method === 'PATCH' ? json({ code: 'x' }, 500) : json({})))
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('고치기'))
  await userEvent.click(inDialog('저장하기'))
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  expect(dialog()).toBeTruthy()
})

test('고치다가 그 글이 이미 없으면(404) 창을 닫고 이전 화면으로 돌아간다', async () => {
  const { router } = open(MINE, (method) => (method === 'PATCH' ? json({ code: 'post_not_found' }, 404) : json({})))
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('고치기'))
  await userEvent.click(inDialog('저장하기'))
  await screen.findByText('Board 목록')
  expect(router.state.location.pathname).toBe('/board')
})

test('지우기: 확인 창에서 취소하면 그대로이고, 확인하면 DELETE 뒤 이전 화면으로 돌아가며 저장한 번호에서도 빠진다', async () => {
  localStorage.setItem(`konnect:rec-saved:${ME.id}`, JSON.stringify([MINE.id, 5]))
  const { calls, router } = open(MINE, () => json(null, 204))
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('지우기'))
  expect(within(dialog()).getByRole('heading', { name: '글을 지울까요?' })).toBeTruthy()
  await userEvent.click(inDialog('취소'))
  expect(calls).toEqual([])
  expect(router.state.location.pathname).toBe(`/board/${MINE.id}`)

  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('지우기'))
  await userEvent.click(inDialog('지우기'))
  await screen.findByText('Board 목록')
  expect(calls).toEqual([`DELETE /board/${MINE.id}?me_id=${ME.id}`])
  expect(toastText()).toBe('글을 지웠어요')
  expect(JSON.parse(localStorage.getItem(`konnect:rec-saved:${ME.id}`)!)).toEqual([5])
})

test('지우기가 실패하면 저장 실패 토스트이고 창이 남으며, 계정이 바뀌었으면(409) 계정 토스트이고 화면을 다시 받지 않는다', async () => {
  const first = open(MINE, () => json({ code: 'x' }, 500))
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('지우기'))
  await userEvent.click(inDialog('지우기'))
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  expect(dialog()).toBeTruthy()
  expect(first.calls).toEqual([`DELETE /board/${MINE.id}?me_id=${ME.id}`])
  cleanup()

  const second = open(MINE, () => json({ detail: { code: 'account_changed' } }, 409))
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('지우기'))
  await userEvent.click(inDialog('지우기'))
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect(second.calls).toEqual([`DELETE /board/${MINE.id}?me_id=${ME.id}`])
})

test('지우다가 그 글이 이미 없으면(404) 토스트 없이 이전 화면으로 돌아간다', async () => {
  const { router } = open(MINE, () => json({ code: 'post_not_found' }, 404))
  const before = screen.queryByRole('status')?.textContent // 앞 시험의 토스트가 남아 있을 수 있다
  await userEvent.click(menuBtn())
  await userEvent.click(inDialog('지우기'))
  await userEvent.click(inDialog('지우기'))
  await screen.findByText('Board 목록')
  expect(router.state.location.pathname).toBe('/board')
  expect(screen.queryByRole('status')?.textContent).toBe(before)
})
