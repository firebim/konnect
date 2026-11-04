import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider, useLoaderData } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { BoardPost, Me } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import konnect from '../../mocks/board-konnect.json'
import student from '../../mocks/profile.json'
import { askPush } from '../notify/push.ts'
import { refreshWith, shouldReload } from '../shell/nav.ts'
import { BoardPostPage } from './BoardPost.tsx'

// 채용 문의 창(front.md F73, 시안 v2 jobReq 3514·3840~3845, v2-1106 3-6절). 글 상세(F71)의 '문의하기'가 연다.
// 가짜 글 6은 송○○(2101) 선배의 채용 · 인턴 '[핀테크 스타트업] 서비스 기획 인턴 1명', 11/15(토) 마감이다.
vi.mock('../notify/push.ts', async (actual) => ({ ...(await actual<typeof import('../notify/push.ts')>()), askPush: vi.fn() }))

const ME = student as Me
const JOB = konnect.items.find((p) => p.id === 6) as BoardPost

beforeEach(() => {
  vi.mocked(askPush).mockClear()
})
afterEach(() => {
  vi.unstubAllGlobals()
})

type Call = { method: string; url: string; body?: unknown }
type Answer = { status?: number; body: unknown }
const json = (body: unknown, status = 200): Answer => ({ status, body })
const sent = json({ id: 9020, status: 'pending' }, 201)

// answer가 Promise를 돌려주면 그동안 보내는 중이다.
function open(data: BoardPost = JOB, answer: (c: Call) => Answer | Promise<Answer> = () => sent) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const c = { method: init?.method ?? 'GET', url: input.replace(/^.*\/api/, ''), body: init?.body && JSON.parse(String(init.body)) }
      calls.push(c)
      const a = await answer(c)
      return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter([{ path: '/board/:id', element: <BoardPostPage data={data} me={ME} /> }], { initialEntries: [`/board/${data.id}`] })
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { calls, posts: () => calls.filter((c) => c.method === 'POST') }
}

const button = (name: string) => screen.getByRole('button', { name })
const dialog = () => screen.getByRole('dialog')
const toastText = () => screen.getByRole('status').textContent
const field = (name: RegExp) => within(dialog()).getByRole('textbox', { name }) as HTMLTextAreaElement
const DID = /지금까지 해 온 것/
const WHY = /이 자리에 지원하고 싶은 이유/
const ASK = /궁금한 점/

async function fill(did: string, why: string, ask = '') {
  if (did) await userEvent.type(field(DID), did)
  if (why) await userEvent.type(field(WHY), why)
  if (ask) await userEvent.type(field(ASK), ask)
}
const send = () => userEvent.click(within(dialog()).getByRole('button', { name: '대화 요청 보내기' }))

test('문의하기를 누르면 v2 창: 제목, 안내, 공고 요약 → 해 온 것(필수 500자) → 지원 이유(필수 500자) → 궁금한 점(선택 300자)', async () => {
  open()
  await userEvent.click(button('문의하기'))
  const d = dialog()
  expect(d.getAttribute('aria-label') ?? within(d).getByRole('heading').textContent).toBe('송○○ 선배에게 대화 요청')
  expect(within(d).getByText('선배가 내 소개를 보고 수락하면 대화가 시작돼요')).toBeTruthy()
  const text = d.textContent!
  const order = ['채용 · 인턴', JOB.title, '11/15(토) 마감', '지금까지 해 온 것', '이 자리에 지원하고 싶은 이유', '궁금한 점 (선택)', '취소', '대화 요청 보내기']
  const at = order.map((s) => text.indexOf(s))
  expect(at.every((n) => n >= 0)).toBe(true)
  expect(at).toEqual([...at].sort((a, b) => a - b))
  expect(d.querySelector('.jr-sum .bd-cat.bd-job')?.textContent).toBe('채용 · 인턴')
  expect([field(DID), field(WHY), field(ASK)].map((f) => [f.maxLength, f.getAttribute('aria-required')])).toEqual([
    [500, 'true'],
    [500, 'true'],
    [300, null],
  ])
  expect(field(DID).placeholder).toBe('예: 학회에서 서비스 기획 프로젝트 2번, 데이터 분석 공모전 수상')
})

test.each([
  ['둘 다 빔', '', ''],
  ['지원 이유 빔', '기획 프로젝트', ''],
  ['공백만', ' ', '  '],
])('필수 칸이 비면(%s) v2 토스트이고 보내지 않는다', async (_, did, why) => {
  const { posts } = open()
  await userEvent.click(button('문의하기'))
  await fill(did, why, '궁금해요')
  await send()
  expect(toastText()).toBe('해 온 것과 지원하고 싶은 이유를 적어 주세요')
  expect(posts()).toEqual([])
  expect(dialog()).toBeTruthy()
})

test('보내면 v2 3811대로 한 글로 묶어 POST /chat(board_post_id, anon: false), v2 토스트, 창이 닫히고 버튼은 수락 대기 중이다', async () => {
  const { posts } = open()
  await userEvent.click(button('문의하기'))
  await fill(' 기획 프로젝트 2번 ', '핀테크 기획을 해 보고 싶어요', '하는 일이 궁금해요')
  await send()
  expect(posts()).toEqual([
    {
      method: 'POST',
      url: '/chat',
      body: {
        me_id: ME.id,
        to_user: 2101,
        program_id: null,
        board_post_id: 6,
        anon: false,
        question: '[해 온 것]\n기획 프로젝트 2번\n\n[지원하고 싶은 이유]\n핀테크 기획을 해 보고 싶어요\n\n[궁금한 점]\n하는 일이 궁금해요',
      },
    },
  ])
  expect(toastText()).toBe('송○○ 선배에게 대화 요청을 보냈어요')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect((button('수락 대기 중') as HTMLButtonElement).disabled).toBe(true)
  expect(vi.mocked(askPush).mock.calls).toEqual([['chat', ME.id]])
})

test('궁금한 점이 비면 그 묶음 없이 보낸다', async () => {
  const { posts } = open()
  await userEvent.click(button('문의하기'))
  await fill('기획 프로젝트', '해 보고 싶어요', '   ')
  await send()
  expect((posts()[0].body as { question: string }).question).toBe('[해 온 것]\n기획 프로젝트\n\n[지원하고 싶은 이유]\n해 보고 싶어요')
})

test("내 글이면 창을 열지 않고 '내가 올린 공고예요'다", async () => {
  const { calls } = open({ ...JOB, mine: true })
  await userEvent.click(button('문의하기'))
  expect(toastText()).toBe('내가 올린 공고예요')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(calls).toEqual([])
})

test('창을 닫았다 다시 열면 칸이 비어 있다', async () => {
  open()
  await userEvent.click(button('문의하기'))
  await fill('기획', '이유')
  await userEvent.click(within(dialog()).getByRole('button', { name: '취소' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  await userEvent.click(button('문의하기'))
  expect([field(DID).value, field(WHY).value]).toEqual(['', ''])
})

test('보내는 동안 다시 눌러도 한 번만 보낸다', async () => {
  let done!: () => void
  const { posts } = open(JOB, () => new Promise((r) => (done = () => r(sent))))
  await userEvent.click(button('문의하기'))
  await fill('기획', '이유')
  await send()
  await send()
  expect(posts()).toHaveLength(1)
  done()
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('보내는 중에 취소하고 다시 연 창은 앞 요청이 끝나도 닫히지 않는다', async () => {
  let done!: () => void
  open(JOB, () => new Promise((r) => (done = () => r(sent))))
  await userEvent.click(button('문의하기'))
  await fill('기획', '이유')
  await send()
  await userEvent.click(within(dialog()).getByRole('button', { name: '취소' }))
  await userEvent.click(button('문의하기'))
  done()
  await vi.waitFor(() => expect(toastText()).toBe('송○○ 선배에게 대화 요청을 보냈어요'))
  expect(dialog()).toBeTruthy()
})

test.each([
  ['400 self', 400, 'self', '입력한 값을 확인해 주세요'],
  ['400 bad_topic', 400, 'bad_topic', '입력한 값을 확인해 주세요'],
  ['422', 422, 'validation', '입력한 값을 확인해 주세요'],
  ['409 account_changed', 409, 'account_changed', '다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요'],
  ['503', 503, 'server_error', '저장하지 못했어요. 다시 시도해 주세요'],
])('%s면 토스트이고 창과 적은 글이 그대로다', async (_, status, code, text) => {
  open(JOB, () => json({ detail: { code } }, status))
  await userEvent.click(button('문의하기'))
  await fill('기획', '이유')
  await send()
  await vi.waitFor(() => expect(toastText()).toBe(text))
  expect(field(DID).value).toBe('기획')
  expect(button('문의하기')).toBeTruthy()
})

test.each([
  ['409 already_requested', 409, 'already_requested', '이미 이 공고로 요청했어요'],
  ['404 post_not_found', 404, 'post_not_found', '요청을 처리하지 못했어요. 다시 시도해 주세요'],
])('%s면 토스트이고 창을 닫는다', async (_, status, code, text) => {
  open(JOB, () => json({ detail: { code } }, status))
  await userEvent.click(button('문의하기'))
  await fill('기획', '이유')
  await send()
  await vi.waitFor(() => expect(toastText()).toBe(text))
  expect(screen.queryByRole('dialog')).toBeNull()
})

// 보내는 동안 같은 화면의 데이터가 바뀌는 것(다시 받기, 다른 글)을 부모가 새 값을 넘기는 것으로 흉내 낸다(BoardPost.test와 같다).
test.each([
  ['같은 글을 다시 받아 수락됨', { ...JOB, request: { id: 9011, status: 'accepted' as const } }, '대화하기'],
  ['다른 글', { ...konnect.items.find((p) => p.id === 7), request: null } as BoardPost, '문의하기'],
])('보내는 동안 %s으로 바뀌면 늦게 온 응답이 그 값을 덮어쓰지 않는다', async (_, next, after) => {
  let done!: () => void
  vi.stubGlobal(
    'fetch',
    vi.fn(
      () =>
        new Promise<Response>((r) => {
          done = () => r(new Response(JSON.stringify(sent.body), { status: 201, headers: { 'Content-Type': 'application/json' } }))
        }),
    ),
  )
  function Host() {
    const [d, setD] = useState<BoardPost>(JOB)
    return (
      <>
        <button type="button" onClick={() => setD(next)}>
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
  await userEvent.click(button('문의하기'))
  await fill('기획', '이유')
  await send()
  await userEvent.click(within(dialog()).getByRole('button', { name: '취소' }))
  await userEvent.click(button('다시 받기'))
  done()
  await vi.waitFor(() => expect(toastText()).toBe('송○○ 선배에게 대화 요청을 보냈어요'))
  expect(button(after)).toBeTruthy()
  expect(screen.queryByRole('button', { name: '수락 대기 중' })).toBeNull()
})

// 주소 표(App.tsx)처럼 loader와 shouldReload를 단 글 상세. 같은 주소에서는 다시 받기(refreshWith) 때만 loader를 다시 부른다.
// answer는 POST /chat의 응답이고, stored가 참이 된 뒤 받은 글에는 서버에 저장된 요청이 있다.
function openLoaded(answer: () => Promise<Answer>) {
  const server = { stored: false, after: 0 }
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => {
      const a = await answer()
      if ((a.status ?? 200) < 300) server.stored = true
      return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const loader = () => {
    if (!server.stored) return { ...JOB }
    server.after += 1
    return { ...JOB, request: { id: 9020, status: 'pending' } }
  }
  function Screen() {
    return <BoardPostPage data={useLoaderData<BoardPost>()} me={ME} />
  }
  const router = createMemoryRouter([{ path: '/board/:id', loader, shouldRevalidate: shouldReload, Component: Screen }], {
    initialEntries: ['/board/6'],
  })
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { server, router }
}

test('보내는 동안 같은 글을 요청 없이 다시 받았으면, 보낸 뒤 그 글을 다시 받아 서버의 요청 상태로 그린다', async () => {
  let done!: () => void
  const { server, router } = openLoaded(() => new Promise((r) => (done = () => r(sent))))
  await userEvent.click(await screen.findByRole('button', { name: '문의하기' }))
  await fill('기획', '이유')
  await send()
  await act(() => refreshWith(() => router.revalidate()))
  done()
  await vi.waitFor(() => expect(toastText()).toBe('송○○ 선배에게 대화 요청을 보냈어요'))
  await vi.waitFor(() => expect(server.after).toBeGreaterThan(0))
  expect(await screen.findByRole('button', { name: '수락 대기 중' })).toBeTruthy()
})

test('409 already_requested면 창을 닫고 글을 다시 받아 서버의 요청 상태로 그린다', async () => {
  const { server } = openLoaded(async () => {
    // 다른 기기에서 이미 보낸 요청이 서버에 있다.
    server.stored = true
    return json({ detail: { code: 'already_requested' } }, 409)
  })
  await userEvent.click(await screen.findByRole('button', { name: '문의하기' }))
  await fill('기획', '이유')
  await send()
  await vi.waitFor(() => expect(toastText()).toBe('이미 이 공고로 요청했어요'))
  expect(await screen.findByRole('button', { name: '수락 대기 중' })).toBeTruthy()
})
