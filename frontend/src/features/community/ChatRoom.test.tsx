import { act, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { onUnauthorized } from '../../api/errors.ts'
import type { ChatMessage, ChatRoomData } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import anonEnded from '../../mocks/chat-room-anon-ended.json'
import chatRoom from '../../mocks/chat-room.json'
import person from '../../mocks/person.json'
import { ChatRoom } from './ChatRoom.tsx'

// 대화방(front.md F55 ①, community 3-11절, 4-11절, 6-15·6-16절). 오늘은 한국 날짜 2026-10-27이다.
// 가짜 응답: 9001은 내가 보낸 수락된 실명 방(김선배, 현장실습), 마지막 글 70105는 숨긴 글이다.
// 9005는 익명으로 온 기타 질문이고 상대가 나간 방이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const ROOM = chatRoom as ChatRoomData
const ANON = anonEnded as ChatRoomData

// 화면 틀(Frame) 없이 그린다. 문의한 활동 줄이 상세로 가는지 보려고 메모리 라우터에 둔다.
function open(data: ChatRoomData = ROOM) {
  const onBack = vi.fn()
  const onCountsChanged = vi.fn()
  const router = createMemoryRouter(
    [
      { path: '/chat/:id', element: <ChatRoom data={data} onBack={onBack} onCountsChanged={onCountsChanged} /> },
      { path: '/programs/:id', element: <p>상세</p> },
    ],
    { initialEntries: [`/chat/${data.id}`] },
  )
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { router, onBack, onCountsChanged }
}

// 가짜 서버. 부른 경로와 물음 칸을 calls에 남긴다.
function serve(answer: (method: string, path: string) => Response | Promise<Response>) {
  const calls: { method: string; path: string; body?: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const path = /\/api(\/.*)$/.exec(input)?.[1] ?? input
      calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined })
      return answer(method, path)
    }),
  )
  return calls
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const tick = (ms: number) => act(async () => void vi.advanceTimersByTime(ms))
const pollTimers = () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
}

const msg = (id: number, mine: boolean, text: string, at: string, hidden = false): ChatMessage => ({ id, mine, text, at, hidden })
const texts = (sel: string) => [...document.querySelectorAll(sel)].map((e) => e.textContent)
const input = () => screen.getByRole('textbox', { name: '메시지 입력' }) as HTMLInputElement

test("위쪽 줄은 뒤로와 상대 이름이고, 그 아래 '문의한 활동' 줄을 누르면 프로그램 상세다", async () => {
  const { router, onBack } = open()
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('김선배')
  expect(screen.queryByText(/^익명으로/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: '뒤로' }))
  expect(onBack).toHaveBeenCalledOnce()
  const topic = screen.getByRole('link', { name: /문의한 활동/ })
  expect(topic.textContent).toContain('겨울방학 IT 기업 현장실습생 모집')
  await userEvent.click(topic)
  expect(router.state.location.pathname).toBe('/programs/41533')
})

test("받은 익명 질문은 '익명 후배'와 '문의 들어온 활동', 누를 수 없는 '기타 질문', 익명 안내다", () => {
  open(ANON)
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('익명 후배')
  expect(screen.queryByRole('link')).toBeNull()
  expect(document.querySelector('.qa-topic')?.textContent).toBe('문의 들어온 활동기타 질문')
  expect(screen.getByText('익명으로 온 질문이에요')).toBeTruthy()
})

test("내가 보낸 익명 질문은 '익명으로 질문하고 있어요'이고, 실명 방에는 익명 안내가 없다", () => {
  open({ ...ROOM, anon: true })
  expect(screen.getByText('익명으로 질문하고 있어요')).toBeTruthy()
})

test('날짜가 바뀌면 구분선, 같은 날 이어 쓴 글은 첫 글에만 사진·이름, 같은 분이면 마지막 글에만 시각이다', () => {
  const at = (day: number, time: string) => `2026-10-${day}T${time}:00+09:00`
  open({
    ...ROOM,
    messages: [
      msg(1, false, '첫 줄\n둘째 줄 https://example.com', at(26, '21:40')),
      msg(2, false, '같은 분', at(26, '21:40')),
      msg(3, false, '다른 분', at(26, '21:41')),
      msg(4, true, '내 글', at(26, '21:41')),
      msg(5, false, '', at(27, '09:12'), true),
      msg(6, false, '다음 날', at(27, '09:13')),
    ],
  })
  expect(texts('.qa-day')).toEqual(['10월 26일(월)', '10월 27일(화)'])
  // 글은 쓴 그대로(줄바꿈 유지)이고 주소를 링크로 바꾸지 않는다.
  expect(texts('.qa-msg')).toEqual(['첫 줄\n둘째 줄 https://example.com', '같은 분', '다른 분', '내 글', '다음 날'])
  expect(screen.queryByRole('link', { name: /example/ })).toBeNull()
  // 숨긴 글은 말풍선 대신 가운데 글이고, 그 뒤 상대 글은 다시 사진·이름을 둔다.
  expect(texts('.qa-hidden')).toEqual(['운영팀이 숨긴 메시지예요'])
  expect(texts('.qa-name')).toEqual(['김선배', '김선배'])
  expect(document.querySelectorAll('.qa-line .av-def')).toHaveLength(2)
  expect([...document.querySelectorAll('.qa-line')].map((l) => l.querySelector('time')?.textContent ?? '')).toEqual([
    '',
    '오후 9:40',
    '오후 9:41',
    '오후 9:41',
    '오전 9:13',
  ])
  expect(document.querySelector('.qa-line.me')?.textContent).toContain('내 글')
})

test('끝난 대화에는 입력 칸이 없다(아래 줄은 F55 ②)', () => {
  open(ANON)
  expect(screen.queryByRole('textbox')).toBeNull()
})

test('Enter로 보내면 글이 먼저 보이고 POST …/messages로 저장한다. 1,000자까지이고 빈 글은 보내지 않는다', async () => {
  let reply!: (r: Response) => void
  const calls = serve(() => new Promise((resolve) => (reply = resolve)))
  open()
  expect(input().maxLength).toBe(1000)
  await userEvent.type(input(), '   {Enter}')
  expect(calls).toEqual([])
  await userEvent.clear(input())
  await userEvent.type(input(), '서류는 언제 준비하셨어요?{Enter}')
  expect(texts('.qa-line.me .qa-msg')).toContain('서류는 언제 준비하셨어요?')
  expect(input().value).toBe('')
  expect(calls).toEqual([{ method: 'POST', path: '/chat/9001/messages', body: { text: '서류는 언제 준비하셨어요?' } }])
  await act(async () => reply(json(msg(70106, true, '서류는 언제 준비하셨어요?', '2026-10-27T12:00:00+09:00'), 201)))
  expect(texts('.qa-msg').filter((t) => t === '서류는 언제 준비하셨어요?')).toHaveLength(1)
})

test('보내지 못하면 글을 말풍선에서 지우고 입력 칸에 되돌리며 저장 실패 토스트다', async () => {
  serve(() => json({}, 503))
  open()
  await userEvent.type(input(), '고마워요{Enter}')
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  expect(texts('.qa-msg')).not.toContain('고마워요')
  expect(input().value).toBe('고마워요')
})

test('409 room_closed면 방을 다시 받는다', async () => {
  const calls = serve((method) =>
    method === 'POST' ? json({ detail: { code: 'room_closed' } }, 409) : json({ ...ROOM, ended: 'left' }),
  )
  open()
  await userEvent.type(input(), '고마워요{Enter}')
  await vi.waitFor(() => expect(screen.queryByRole('textbox')).toBeNull())
  expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual(['POST /chat/9001/messages', 'GET /chat/9001'])
})

test('열면 읽음이 바뀌어 onCountsChanged를 부르고, 3초마다 마지막 글 뒤의 새 글만 물어 붙인다. 받지 못하면 가진 값을 둔다', async () => {
  pollTimers()
  let answer = json({ ...ROOM, messages: [msg(70106, false, '새 글이에요', '2026-10-27T11:59:00+09:00')] })
  const calls = serve(() => answer)
  const { onCountsChanged } = open()
  expect(onCountsChanged).toHaveBeenCalledOnce()
  await tick(2_999)
  expect(calls).toEqual([])
  await tick(1)
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?after=70105'])
  expect(await screen.findByText('새 글이에요')).toBeTruthy()
  expect(onCountsChanged).toHaveBeenCalledTimes(2)
  answer = json({}, 503)
  await tick(3_000)
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?after=70105', '/chat/9001?after=70106'])
  expect(screen.getByText('새 글이에요')).toBeTruthy()
})

test('보내기 응답으로 붙인 내 글은 다음 묻기의 기준이 아니다. 그 사이 온 상대 글을 놓치지 않는다', async () => {
  pollTimers()
  const at = '2026-10-27T12:00:00+09:00'
  const calls = serve((method) =>
    method === 'POST'
      ? json(msg(70107, true, '고마워요', at), 201)
      : json({ ...ROOM, messages: [msg(70106, false, '그 사이 온 글', at), msg(70107, true, '고마워요', at)] }),
  )
  open()
  await userEvent.type(input(), '고마워요{Enter}')
  await vi.waitFor(() => expect(calls).toHaveLength(1))
  await tick(3_000)
  expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual(['POST /chat/9001/messages', 'GET /chat/9001?after=70105'])
  expect(await screen.findByText('그 사이 온 글')).toBeTruthy()
  expect(texts('.qa-msg').slice(-2)).toEqual(['그 사이 온 글', '고마워요'])
})

test('받은 상태가 바뀌면 따라간다(상대가 나가면 입력 칸이 없어진다)', async () => {
  pollTimers()
  serve(() => json({ ...ROOM, ended: 'left', messages: [] }))
  open()
  await tick(3_000)
  await vi.waitFor(() => expect(screen.queryByRole('textbox')).toBeNull())
})

test('앱이 보이지 않으면 묻지 않고, 다시 보이면 바로 묻는다', async () => {
  pollTimers()
  const calls = serve(() => json({ ...ROOM, messages: [] }))
  let hidden = true
  vi.spyOn(document, 'hidden', 'get').mockImplementation(() => hidden)
  open()
  await tick(30_000)
  expect(calls).toEqual([])
  hidden = false
  await act(async () => void document.dispatchEvent(new Event('visibilitychange')))
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?after=70105'])
})

test('열면 글 목록의 맨 아래이고, 새 글은 맨 아래를 보고 있을 때만 따라간다', async () => {
  pollTimers()
  let id = 70106
  serve(() => json({ ...ROOM, messages: [msg(id++, false, '새 글', '2026-10-27T11:59:00+09:00')] }))
  // 글 목록은 높이 1,000 가운데 400이 보인다. scrollTop은 사람이 옮긴 위치다.
  let top = 0
  vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockReturnValue(1000)
  vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(400)
  vi.spyOn(Element.prototype, 'scrollTop', 'get').mockImplementation(() => top)
  const set = vi.spyOn(Element.prototype, 'scrollTop', 'set').mockImplementation((v: number) => void (top = v))
  open()
  const list = document.querySelector('.qa-scroll')!
  expect(set).toHaveBeenLastCalledWith(1000)
  set.mockClear()
  // 위로 올려 보고 있으면 따라가지 않는다.
  top = 100
  list.dispatchEvent(new Event('scroll'))
  await tick(3_000)
  expect(await screen.findByText('새 글')).toBeTruthy()
  expect(set).not.toHaveBeenCalled()
  // 맨 아래로 돌아오면 따라간다.
  top = 600
  list.dispatchEvent(new Event('scroll'))
  await tick(3_000)
  await vi.waitFor(() => expect(screen.getAllByText('새 글')).toHaveLength(2))
  expect(set).toHaveBeenLastCalledWith(1000)
})

test('앞 묻기가 끝나지 않았으면 다음 묻기를 건너뛰고, 늦게 온 응답도 붙인다', async () => {
  pollTimers()
  let reply!: (r: Response) => void
  const calls = serve(() => new Promise((resolve) => (reply = resolve)))
  open()
  await tick(3_000)
  await tick(3_000)
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?after=70105'])
  await act(async () => reply(json({ ...ROOM, messages: [msg(70106, false, '늦게 온 글', '2026-10-27T11:59:00+09:00')] })))
  expect(await screen.findByText('늦게 온 글')).toBeTruthy()
  await tick(3_000)
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?after=70105', '/chat/9001?after=70106'])
})

test('묻다가 404면(다른 기기에서 나감 등) 나가기처럼 채팅 목록으로 돌아가고 더 묻지 않는다', async () => {
  pollTimers()
  const calls = serve(() => json({ detail: { code: 'room_not_found' } }, 404))
  const { onBack } = open()
  await tick(3_000)
  await vi.waitFor(() => expect(onBack).toHaveBeenCalledOnce())
  await tick(9_000)
  expect(calls).toHaveLength(1)
  expect(onBack).toHaveBeenCalledOnce()
})

test('묻다가 401 not_logged_in이면 로그인으로 보낸다', async () => {
  pollTimers()
  const toLogin = vi.fn()
  onUnauthorized(toLogin)
  serve(() => json({ detail: { code: 'not_logged_in' } }, 401))
  open()
  await tick(3_000)
  await vi.waitFor(() => expect(toLogin).toHaveBeenCalledOnce())
})

test('보내지 못했을 때 그 사이 입력 칸에 쓴 글이 있으면 실패한 글을 그 앞에 붙인다', async () => {
  let reply!: (r: Response) => void
  serve(() => new Promise((resolve) => (reply = resolve)))
  open()
  await userEvent.type(input(), '첫 글{Enter}')
  await userEvent.type(input(), '둘째')
  await act(async () => reply(json({}, 503)))
  expect(input().value).toBe('첫 글 둘째')
})

test('위로 올려 보고 있어도 내가 보낸 글은 맨 아래로 따라간다', async () => {
  serve(() => new Promise(() => {}))
  let top = 0
  vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockReturnValue(1000)
  vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(400)
  vi.spyOn(Element.prototype, 'scrollTop', 'get').mockImplementation(() => top)
  const set = vi.spyOn(Element.prototype, 'scrollTop', 'set').mockImplementation((v: number) => void (top = v))
  open()
  top = 100
  document.querySelector('.qa-scroll')!.dispatchEvent(new Event('scroll'))
  set.mockClear()
  await userEvent.type(input(), '고마워요{Enter}')
  expect(set).toHaveBeenLastCalledWith(1000)
})

test('글 목록은 키보드로 닿는 영역이다', () => {
  open()
  expect(screen.getByRole('region', { name: '대화' }).tabIndex).toBe(0)
})

test('화면이 다시 그려져 onCountsChanged가 다른 함수가 되어도 열 때 한 번만 부른다', async () => {
  const counted = vi.fn()
  function Host() {
    const [n, setN] = useState(0)
    return (
      <>
        <button type="button" onClick={() => setN(n + 1)}>다시 그리기</button>
        <ChatRoom data={ROOM} onBack={() => {}} onCountsChanged={() => counted(n)} />
      </>
    )
  }
  const router = createMemoryRouter([{ path: '/', element: <Host /> }])
  render(<RouterProvider router={router} />)
  await userEvent.click(screen.getByRole('button', { name: '다시 그리기' }))
  expect(counted.mock.calls).toEqual([[0]])
})

test("내가 보낸 요청이면 상대 이름이 글자 버튼이고, 누르면 request_id와 함께 사람 프로필 창이 열린다(F52)", async () => {
  const calls = serve(() => json(person))
  const { router } = open()
  const name = within(screen.getByRole('heading', { level: 1 })).getByRole('button', { name: '김선배' })
  await userEvent.click(name)
  await screen.findByRole('dialog', { name: '김선배 프로필' })
  expect(calls.map((c) => c.path)).toEqual(['/people/2048?request_id=9001'])
  // 이 방의 '대화하기'는 창만 닫는다.
  await userEvent.click(screen.getByRole('button', { name: '대화하기' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(router.state.location.pathname).toBe('/chat/9001')
})

test('실명으로 받은 요청이어도 이름은 글자만이다', () => {
  open({ ...ROOM, asker: false })
  const h1 = screen.getByRole('heading', { level: 1 })
  expect(h1.textContent).toBe('김선배')
  expect(within(h1).queryByRole('button')).toBeNull()
})

test("내가 보낸 요청이어도 상대가 탈퇴했으면 이름은 글자만이다", () => {
  open({ ...ROOM, peer: null, ended: 'withdrawn' })
  const h1 = screen.getByRole('heading', { level: 1 })
  expect(h1.textContent).toBe('탈퇴한 사용자')
  expect(within(h1).queryByRole('button')).toBeNull()
})
