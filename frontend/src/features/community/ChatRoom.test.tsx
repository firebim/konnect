import { act, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import userEvent from '@testing-library/user-event'
import { createBrowserRouter, createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { onUnauthorized } from '../../api/errors.ts'
import type { ChatMessage, ChatRoomData } from '../../api/types.ts'
import { toast, Toaster } from '../../components/Toast.tsx'
import anonEnded from '../../mocks/chat-room-anon-ended.json'
import chatRoom from '../../mocks/chat-room.json'
import media from '../../mocks/chat-room-media.json'
import withdrawn from '../../mocks/chat-room-withdrawn.json'
import person from '../../mocks/person.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { ChatRoom, loadChatRoom } from './ChatRoom.tsx'

// 대화방(front.md F55, community 3-11절, 4-11절, 6-15~6-17절). 오늘은 한국 날짜 2026-10-27이다.
// 가짜 응답: 9001은 내가 보낸 수락된 실명 방(김선배, 현장실습), 마지막 글 70105는 숨긴 글이다.
// 9005는 익명으로 온 기타 질문이고 상대가 나간 방이다. 9006은 상대가 탈퇴한 방이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
  me.id = 1024
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const ROOM = chatRoom as ChatRoomData
const ANON = anonEnded as ChatRoomData

// 화면 틀(Frame) 없이 그린다. 문의한 활동 줄이 상세로 가는지 보려고 메모리 라우터에 둔다.
// root는 앱처럼 내 정보(번호 1024)를 준다. hydrationData라서 처음부터 있다. 창을 여는 옮기기마다 다시 받으면 창이 한 박자 늦게 열려
// 열자마자 찾는 시험이 깨지므로, reload가 아니면 다시 받지 않는다. reload면 router.revalidate()가 loader의 값(me.id)을 받는다.
const me = { id: 1024 }
function open(data: ChatRoomData = ROOM, { reload = false } = {}) {
  const onBack = vi.fn()
  const onCountsChanged = vi.fn()
  const router = createMemoryRouter(
    [
      {
        id: 'root',
        path: '/',
        loader: () => ({ ...me }),
        shouldRevalidate: reload ? undefined : () => false,
        children: [
          { path: 'chat/:id', element: <ChatRoom data={data} onBack={onBack} onCountsChanged={onCountsChanged} /> },
          { path: 'programs/:id', element: <p>상세</p> },
          { path: 'programs/:id/seniors', element: <p>선배에게 질문하기</p> },
          { path: 'chat', element: <p>채팅 목록</p> },
          { path: 'people/:id', element: <p>프로필 화면</p> },
        ],
      },
    ],
    { initialEntries: [`/chat/${data.id}`], hydrationData: { loaderData: { root: { ...me } } } },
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
      calls.push({ method, path, body: init?.body instanceof Blob ? init.body : init?.body ? JSON.parse(String(init.body)) : undefined })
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

const msg = (id: number, mine: boolean, text: string, at: string, hidden = false): ChatMessage => ({ id, mine, text, at, hidden, kind: 'text', image_url: null })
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

test("Board 채용 글로 보낸 요청은 누를 수 없는 '채용 · {제목}' 줄이다(F73)", () => {
  open({ ...ROOM, program: null, board_post: { id: 6, title: '[핀테크 스타트업] 서비스 기획 인턴 1명' } })
  expect(screen.queryByRole('link')).toBeNull()
  expect(document.querySelector('.qa-topic')?.textContent).toBe('문의한 활동채용 · [핀테크 스타트업] 서비스 기획 인턴 1명')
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
  expect(calls).toEqual([{ method: 'POST', path: '/chat/9001/messages', body: { me_id: 1024, text: '서류는 언제 준비하셨어요?' } }])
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
  expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual(['POST /chat/9001/messages', 'GET /chat/9001?me_id=1024'])
})

// me_id(6-16절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 글이 새 계정의 방에 남지 않는다.
test('409 account_changed면 글을 입력 칸에 되돌리고 "다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요"다. 방은 다시 받지 않는다', async () => {
  pollTimers() // 3초 묻기가 끼어들어 부른 경로 목록을 흔들지 않게
  const calls = serve(() => json({ detail: { code: 'account_changed' } }, 409))
  open()
  await userEvent.type(input(), '고마워요{Enter}')
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  expect(texts('.qa-msg')).not.toContain('고마워요')
  expect(input().value).toBe('고마워요')
  expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual(['POST /chat/9001/messages'])
})

test('글의 me_id는 대화방이 붙을 때의 계정 번호다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 번호를 싣는다', async () => {
  const calls = serve((method) => (method === 'POST' ? json(msg(70106, true, '고마워요', '2026-10-27T12:00:00+09:00'), 201) : json({})))
  const { router } = open(ROOM, { reload: true })
  me.id = 2048
  await act(() => router.revalidate())
  await userEvent.type(input(), '고마워요{Enter}')
  await vi.waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ me_id: 1024, text: '고마워요' }))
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
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?me_id=1024&after=70105'])
  expect(await screen.findByText('새 글이에요')).toBeTruthy()
  expect(onCountsChanged).toHaveBeenCalledTimes(2)
  answer = json({}, 503)
  await tick(3_000)
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?me_id=1024&after=70105', '/chat/9001?me_id=1024&after=70106'])
  expect(screen.getByText('새 글이에요')).toBeTruthy()
})

// me_id(6-15절). 방을 받을 때마다 서버가 읽은 위치와 '보는 중'을 옮기므로 옛 탭의 묻기가 새 계정에 닿지 않게 한다.
test('대화방 loader는 내 번호를 me_id로 싣는다', async () => {
  const calls = serve(() => json(ROOM))
  await loadChatRoom('9001', 1024)
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?me_id=1024'])
})

test('묻기의 me_id는 대화방이 붙을 때의 계정 번호다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 번호를 싣는다', async () => {
  pollTimers()
  const calls = serve(() => json({ ...ROOM, messages: [] }))
  const { router } = open(ROOM, { reload: true })
  me.id = 2048
  await act(() => router.revalidate())
  await tick(3_000)
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?me_id=1024&after=70105'])
})

test('묻다가 409 account_changed면 토스트뿐이다. 더 묻지 않고, 돌아가지 않으며, 받은 글은 그대로다', async () => {
  pollTimers()
  const calls = serve(() => json({ detail: { code: 'account_changed' } }, 409))
  const { onBack } = open()
  await tick(3_000)
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  await tick(9_000)
  expect(calls).toHaveLength(1)
  expect(screen.getAllByText(ACCOUNT_CHANGED)).toHaveLength(1)
  expect(onBack).not.toHaveBeenCalled()
  expect(screen.getByText('직무 경험이 없어도 참가할 수 있을까요?')).toBeTruthy()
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
  expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual(['POST /chat/9001/messages', 'GET /chat/9001?me_id=1024&after=70105'])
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
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?me_id=1024&after=70105'])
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
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?me_id=1024&after=70105'])
  await act(async () => reply(json({ ...ROOM, messages: [msg(70106, false, '늦게 온 글', '2026-10-27T11:59:00+09:00')] })))
  expect(await screen.findByText('늦게 온 글')).toBeTruthy()
  await tick(3_000)
  expect(calls.map((c) => c.path)).toEqual(['/chat/9001?me_id=1024&after=70105', '/chat/9001?me_id=1024&after=70106'])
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

// 아래 줄과 도움이 됐어요(F55 ②, 3-11절, 6-17절). 대기 중·미수락 요청은 수락된 실명 방을 바꿔 만든다.
const WITHDRAWN = withdrawn as ChatRoomData
const ask = msg(70101, true, '직무 경험이 없어도 참가할 수 있을까요?', '2026-10-26T21:14:00+09:00')
const SENT: ChatRoomData = { ...ROOM, status: 'pending', can_thank: false, messages: [ask] }
const RECEIVED: ChatRoomData = { ...SENT, asker: false, messages: [{ ...ask, mine: false }] }
const bottom = () => document.querySelector('.qa-composer')?.textContent
const paths = (calls: { method: string; path: string }[]) => calls.map((c) => `${c.method} ${c.path}`)

test("상대가 탈퇴했으면 '상대가 탈퇴했어요'와 닫힌 입력 칸이다", () => {
  open(WITHDRAWN)
  expect(bottom()).toBe('상대가 탈퇴했어요')
  expect(screen.queryByRole('textbox')).toBeNull()
})

test("상대가 나갔거나 나를 차단했으면 '상대가 대화방을 나갔어요'와 닫힌 입력 칸이다", () => {
  open(ANON)
  expect(bottom()).toBe('상대가 대화방을 나갔어요')
  expect(screen.queryByRole('textbox')).toBeNull()
})

test("보낸 대기 중 요청은 '선배가 수락하면 대화가 시작돼요'다", () => {
  open(SENT)
  expect(bottom()).toBe('선배가 수락하면 대화가 시작돼요')
  expect(screen.queryByRole('textbox')).toBeNull()
})

test("보낸 미수락 요청은 '선배가 요청을 받지 않았어요'와 '다른 선배 보기'(→ 그 프로그램의 선배에게 질문하기)다", async () => {
  const { router } = open({ ...SENT, status: 'declined' })
  expect(bottom()).toContain('선배가 요청을 받지 않았어요')
  await userEvent.click(screen.getByRole('link', { name: '다른 선배 보기' }))
  expect(router.state.location.pathname).toBe('/programs/41533/seniors')
})

test("기타 질문의 미수락 요청에는 '다른 선배 보기'가 없다", () => {
  open({ ...SENT, status: 'declined', program: null })
  expect(bottom()).toBe('선배가 요청을 받지 않았어요')
})

test("받은 대기 중 요청은 '거절'과 '수락'이다. 수락하면 받은 방으로 바꾸고 토스트와 입력 칸이며 onCountsChanged다", async () => {
  const calls = serve(() => json({ ...RECEIVED, status: 'accepted' }))
  const { onCountsChanged } = open(RECEIVED)
  expect(screen.queryByRole('textbox')).toBeNull()
  expect(screen.getByRole('button', { name: '거절' })).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: '수락' }))
  expect(await screen.findByText('요청을 수락했어요')).toBeTruthy()
  expect(input()).toBeTruthy()
  expect(screen.queryByRole('button', { name: '수락' })).toBeNull()
  expect(paths(calls)).toEqual(['POST /chat/9001/accept?me_id=1024'])
  expect(onCountsChanged).toHaveBeenCalledTimes(2)
})

test('수락이 409 not_pending이면(이미 처리됨) 방을 다시 받는다', async () => {
  const calls = serve((method) =>
    method === 'POST' ? json({ detail: { code: 'not_pending' } }, 409) : json({ ...RECEIVED, status: 'accepted' }),
  )
  open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '수락' }))
  expect(await screen.findByRole('textbox', { name: '메시지 입력' })).toBeTruthy()
  expect(paths(calls)).toEqual(['POST /chat/9001/accept?me_id=1024', 'GET /chat/9001?me_id=1024'])
})

test("거절하면 확인 창을 거쳐 POST …/decline, 창을 닫고 onBack, 토스트 '요청을 거절했어요'와 '되돌리기'(→ undo-decline)다", async () => {
  pollTimers()
  const calls = serve((_, path) => json({ status: path.includes('/undo-decline') ? 'pending' : 'declined' }))
  const { onBack, onCountsChanged } = open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  const dialog = screen.getByRole('dialog', { name: '정말 거절하시겠습니까?' })
  expect(dialog.textContent).toContain("거절하면 후배에게는 '미수락'으로 보여요")
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  await vi.waitFor(() => expect(onBack).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('status').textContent).toBe('요청을 거절했어요 · 되돌리기')
  expect(onCountsChanged).toHaveBeenCalledTimes(2)
  // 돌아가는 동안 더 묻지 않는다(거절한 방이 404여도 두 번 돌아가지 않게).
  await tick(9_000)
  expect(paths(calls)).toEqual(['POST /chat/9001/decline?me_id=1024'])
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(paths(calls)).toEqual(['POST /chat/9001/decline?me_id=1024', 'POST /chat/9001/undo-decline?me_id=1024'])
  await vi.waitFor(() => expect(onCountsChanged).toHaveBeenCalledTimes(3))
  expect(onBack).toHaveBeenCalledOnce()
})

test("되돌리기가 409 too_late면(60초 지남) '되돌리지 못했어요'다", async () => {
  serve((_, path) =>
    path.includes('/undo-decline') ? json({ detail: { code: 'too_late' } }, 409) : json({ status: 'declined' }),
  )
  open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  await userEvent.click(await screen.findByRole('button', { name: '되돌리기' }))
  expect(await screen.findByText('되돌리지 못했어요')).toBeTruthy()
})

test('거절이 409 not_pending이면 창을 닫고 방을 다시 받으며 돌아가지 않는다', async () => {
  const calls = serve((method) =>
    method === 'POST' ? json({ detail: { code: 'not_pending' } }, 409) : json({ ...RECEIVED, status: 'accepted' }),
  )
  const { onBack } = open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  expect(await screen.findByRole('textbox', { name: '메시지 입력' })).toBeTruthy()
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(paths(calls)).toEqual(['POST /chat/9001/decline?me_id=1024', 'GET /chat/9001?me_id=1024'])
  expect(onBack).not.toHaveBeenCalled()
})

test("보낸 쪽은 마지막 글이 상대 글이면 '도움이 됐어요'다. 누르면 POST …/thanks, 토스트, 그 자리가 인사를 전했다는 글이다", async () => {
  const calls = serve(() => json({ thanked: true }))
  open()
  await userEvent.click(screen.getByRole('button', { name: '도움이 됐어요' }))
  expect(await screen.findByText('선배에게 고마움을 전했어요')).toBeTruthy()
  expect(screen.queryByRole('button', { name: '도움이 됐어요' })).toBeNull()
  expect(screen.getByText('도움이 됐다고 인사를 전했어요')).toBeTruthy()
  expect(paths(calls)).toEqual(['POST /chat/9001/thanks?me_id=1024'])
})

test("내가 글을 보내 마지막 글이 내 글이면 '도움이 됐어요'가 바로 없어진다", async () => {
  serve(() => new Promise(() => {}))
  open()
  await userEvent.type(input(), '고마워요{Enter}')
  expect(screen.queryByRole('button', { name: '도움이 됐어요' })).toBeNull()
})

test('도움이 됐어요가 409 cannot_thank면 방을 다시 받는다', async () => {
  const calls = serve((method) =>
    method === 'POST' ? json({ detail: { code: 'cannot_thank' } }, 409) : json({ ...ROOM, can_thank: false }),
  )
  open()
  await userEvent.click(screen.getByRole('button', { name: '도움이 됐어요' }))
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: '도움이 됐어요' })).toBeNull())
  expect(paths(calls)).toEqual(['POST /chat/9001/thanks?me_id=1024', 'GET /chat/9001?me_id=1024'])
})

test("받은 쪽에는 '도움이 됐어요'가 없고, 인사를 받았으면 '후배가 도움이 됐다고 인사를 전했어요'다", () => {
  open({ ...ROOM, asker: false, can_thank: false, thanked: true })
  expect(screen.queryByRole('button', { name: '도움이 됐어요' })).toBeNull()
  expect(screen.getByText('후배가 도움이 됐다고 인사를 전했어요')).toBeTruthy()
})

// 리뷰 뒤(F55 ②): 실패 문구, 창이 열린 동안의 묻기와 404, 초점.
test('수락·거절·도움이 됐어요가 실패하면(503) 공통 저장 실패 토스트이고 거절 창은 그대로다', async () => {
  serve(() => json({}, 503))
  open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '수락' }))
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  await vi.waitFor(() => expect(screen.getByRole('button', { name: '거절하기' })).toHaveProperty('disabled', false))
  expect(screen.getByRole('dialog', { name: '정말 거절하시겠습니까?' })).toBeTruthy()
  expect(screen.getByRole('status').textContent).toBe('저장하지 못했어요. 다시 시도해 주세요')
})

test('되돌리기가 too_late 말고 실패하면 공통 저장 실패 토스트다', async () => {
  serve((_, path) => (path.includes('/undo-decline') ? json({}, 503) : json({ status: 'declined' })))
  open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  await userEvent.click(await screen.findByRole('button', { name: '되돌리기' }))
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
})

test('거절 창이 열린 동안은 묻지 않는다', async () => {
  pollTimers()
  const calls = serve(() => json({ ...RECEIVED, messages: [] }))
  open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await tick(9_000)
  expect(calls).toEqual([])
})

test('묻는 중에 거절 창을 열었고 그 묻기가 404면, 창이 닫힌 뒤 한 번만 돌아간다', async () => {
  pollTimers()
  let reply!: (r: Response) => void
  serve(() => new Promise((resolve) => (reply = resolve)))
  const { onBack } = open(RECEIVED)
  await tick(3_000)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await act(async () => reply(json({ detail: { code: 'room_not_found' } }, 404)))
  expect(onBack).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: '취소' }))
  await vi.waitFor(() => expect(onBack).toHaveBeenCalledOnce())
  await tick(9_000)
  expect(onBack).toHaveBeenCalledOnce()
})

test('거절이 404면(지워진 방) 창을 닫은 뒤 돌아가고 거절 토스트는 없다', async () => {
  serve(() => json({ detail: { code: 'room_not_found' } }, 404))
  const { onBack } = open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  await vi.waitFor(() => expect(onBack).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.queryByText(/요청을 거절했어요/)).toBeNull()
})

test("'수락'을 누르면 버튼이 사라지므로 초점을 글 목록으로 옮긴다", async () => {
  serve(() => json({ ...RECEIVED, status: 'accepted' }))
  open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '수락' }))
  await screen.findByText('요청을 수락했어요')
  expect(document.activeElement).toBe(screen.getByRole('region', { name: '대화' }))
})

test("'도움이 됐어요'를 누르면 초점을 글 목록으로 옮긴다", async () => {
  serve(() => json({ thanked: true }))
  open()
  await userEvent.click(screen.getByRole('button', { name: '도움이 됐어요' }))
  await screen.findByText('선배에게 고마움을 전했어요')
  expect(document.activeElement).toBe(screen.getByRole('region', { name: '대화' }))
})

// 상대 이름과 첫 글 옆 사진은 상대 프로필 화면(/people/{id})으로 간다(front.md F94, v2-1106.md 11-4절). 방 번호를 물음 칸으로 달고 간다.
const profileButtons = () => screen.queryAllByRole('button', { name: /프로필 보기$/ })

test('내가 보낸 요청이면 위쪽 이름과 첫 글 옆 사진이 버튼이고, 누르면 방 번호와 함께 프로필 화면으로 간다(F94)', async () => {
  const calls = serve(() => json(person))
  const { router } = open()
  const name = within(screen.getByRole('heading', { level: 1 })).getByRole('button', { name: '김선배 프로필 보기' })
  expect(name.textContent).toBe('김선배')
  // 이어 쓴 글에는 사진이 없어 첫 글 옆 사진 하나와 이름 하나다
  expect(profileButtons()).toHaveLength(2)
  expect(document.querySelector('.qa-line:not(.me) .qa-av-btn .qa-av')).toBeTruthy()
  await userEvent.click(name)
  expect(router.state.location.pathname + router.state.location.search).toBe('/people/2048?request_id=9001')
  // 사람 프로필 창은 열지 않는다
  expect(calls.some((c) => c.path.startsWith('/people'))).toBe(false)
})

test('실명으로 받은 요청이어도 첫 글 옆 사진을 누르면 프로필 화면으로 간다', async () => {
  const { router } = open({ ...ROOM, asker: false })
  expect(within(screen.getByRole('heading', { level: 1 })).getByRole('button').textContent).toBe('김선배')
  await userEvent.click(document.querySelector<HTMLButtonElement>('.qa-av-btn')!)
  expect(router.state.location.pathname + router.state.location.search).toBe('/people/2048?request_id=9001')
})

test('익명으로 온 요청이면 이름과 사진에 버튼이 없다', () => {
  open({ ...ANON, ended: null })
  const h1 = screen.getByRole('heading', { level: 1 })
  expect(h1.textContent).toBe('익명 후배')
  expect(within(h1).queryByRole('button')).toBeNull()
  expect(profileButtons()).toHaveLength(0)
  expect(document.querySelector('.qa-av')).toBeTruthy()
})

test("내가 보낸 요청이어도 상대가 탈퇴했으면 이름과 사진은 버튼이 아니다", () => {
  open({ ...ROOM, peer: null, ended: 'withdrawn' })
  const h1 = screen.getByRole('heading', { level: 1 })
  expect(h1.textContent).toBe('탈퇴한 사용자')
  expect(within(h1).queryByRole('button')).toBeNull()
  expect(profileButtons()).toHaveLength(0)
})

// 대화방 메뉴 창과 확인 창(F56, community 3-12절, 6-17절).
const more = () => screen.getByRole('button', { name: '더 보기' })
const menuItems = () => within(screen.getByRole('dialog', { name: '대화방 메뉴' })).getAllByRole('button').map((b) => b.textContent)
const noContent = () => new Response(null, { status: 204 })

test("대화 중이면 '더 보기' → 대화방 메뉴 창('신고하기', '차단하기', 빨간 '대화방 나가기', '닫기')이다", async () => {
  open()
  await userEvent.click(more())
  expect(menuItems()).toEqual(['신고하기', '차단하기', '대화방 나가기', '닫기'])
  expect(screen.getByRole('button', { name: '대화방 나가기' }).className).toContain('danger')
  await userEvent.click(screen.getByRole('button', { name: '닫기' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test.each([
  ['상대가 나감·나를 차단', ANON],
  ['상대가 탈퇴', WITHDRAWN],
])("끝난 대화(%s)의 메뉴는 '신고하기'와 '대화방 나가기'만이다", async (_, data) => {
  open(data)
  await userEvent.click(more())
  expect(menuItems()).toEqual(['신고하기', '대화방 나가기', '닫기'])
})

test.each([
  ['보낸 대기 중', SENT],
  ['보낸 미수락', { ...SENT, status: 'declined' } as ChatRoomData],
  ['받은 대기 중', RECEIVED],
])("%s 요청에는 '더 보기'가 없다", (_, data) => {
  open(data)
  expect(screen.queryByRole('button', { name: '더 보기' })).toBeNull()
})

// 신고 사유 창(front.md F96, 시안 v2 qaReport·REPORT_REASONS, v2-1106 11-3절). 메뉴의 '신고하기'가 메뉴 창을 이 창으로 바꿔 연다.
const REPORT = '신고 사유를 골라 주세요'
const reportSheet = () => screen.getByRole('dialog', { name: REPORT })
const reasons = () => within(reportSheet()).getAllByRole('radio') as HTMLInputElement[]
const reportSend = () => within(reportSheet()).getByRole('button', { name: '신고하기' }) as HTMLButtonElement
const etc = () => within(reportSheet()).queryByRole('textbox', { name: '기타 사유' }) as HTMLTextAreaElement | null
// 메뉴 창이 열린 뒤 '신고하기' → 사유 고르기 → 신고하기
async function report(reason = '스팸·광고', detail = '') {
  await userEvent.click(await screen.findByRole('button', { name: '신고하기' }))
  await screen.findByRole('dialog', { name: REPORT }) // 창을 여는 옮기기가 늦으면 한 박자 기다린다
  await userEvent.click(within(reportSheet()).getByRole('radio', { name: reason }))
  if (detail) await userEvent.type(etc()!, detail)
  await userEvent.click(reportSend())
}

test("'신고하기' → 신고 사유 창(여섯 사유, 고르기 전에는 '신고하기'가 흐림)이고 아직 보내지 않는다", async () => {
  const calls = serve(noContent)
  open()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  expect(screen.queryByRole('dialog', { name: '대화방 메뉴' })).toBeNull()
  expect(reportSheet().textContent).toContain('운영팀이 대화 내용을 확인할게요')
  expect(within(reportSheet()).getByRole('radiogroup', { name: '신고 사유' })).toBeTruthy()
  expect(reasons().map((r) => r.labels?.[0].textContent)).toEqual(['욕설·비방', '성희롱·불쾌한 표현', '스팸·광고', '개인정보 요구', '사기·금전 요구', '기타'])
  expect(reasons().some((r) => r.checked)).toBe(false)
  expect(reportSend().disabled).toBe(true)
  expect(reportSend().className).toContain('danger')
  expect(etc()).toBeNull()
  expect(paths(calls)).toEqual([])
})

test("사유를 고르면 '신고하기'가 켜지고 '기타'를 고르면 300자 칸이 나와 초점을 받는다. 다른 사유로 바꾸면 칸이 사라진다", async () => {
  open()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  await userEvent.click(screen.getByRole('radio', { name: '욕설·비방' }))
  expect(reportSend().disabled).toBe(false)
  expect(etc()).toBeNull()
  await userEvent.click(screen.getByRole('radio', { name: '기타' }))
  expect(etc()!.maxLength).toBe(300)
  expect(etc()!.placeholder).toBe('어떤 점이 문제였는지 적어 주세요')
  expect(document.activeElement).toBe(etc())
  await userEvent.click(screen.getByRole('radio', { name: '개인정보 요구' }))
  expect(etc()).toBeNull()
})

test("'취소'는 창을 닫고 보내지 않는다. 다시 열면 고른 사유가 비어 있다", async () => {
  const calls = serve(noContent)
  open()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  await userEvent.click(screen.getByRole('radio', { name: '기타' }))
  await userEvent.type(etc()!, '이상해요')
  await userEvent.click(within(reportSheet()).getByRole('button', { name: '취소' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  expect(reasons().some((r) => r.checked)).toBe(false)
  expect(etc()).toBeNull()
  expect(paths(calls)).toEqual([])
})

test("신고하면 사유 키와 빈 detail을 실어 POST …/report, 창을 닫고 토스트 '신고를 접수했어요. 운영팀이 확인할게요'다. 대화는 그대로다", async () => {
  const calls = serve(noContent)
  open()
  await userEvent.click(more())
  await report('스팸·광고')
  expect(await screen.findByText('신고를 접수했어요. 운영팀이 확인할게요')).toBeTruthy()
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull()) // 창은 기록을 한 칸 되돌려 닫혀 토스트보다 늦을 수 있다
  expect(input()).toBeTruthy()
  expect(paths(calls)).toEqual(['POST /chat/9001/report?me_id=1024'])
  expect(calls[0].body).toEqual({ me_id: 1024, reason: 'spam', detail: '' })
})

test.each([
  ['욕설·비방', 'abuse'],
  ['성희롱·불쾌한 표현', 'harass'],
  ['개인정보 요구', 'privacy'],
  ['사기·금전 요구', 'fraud'],
])("'%s'는 reason '%s'로 보낸다", async (name, key) => {
  const calls = serve(noContent)
  open()
  await userEvent.click(more())
  await report(name)
  await vi.waitFor(() => expect(calls).toHaveLength(1))
  expect(calls[0].body).toEqual({ me_id: 1024, reason: key, detail: '' })
})

test("'기타'는 적은 내용을 앞뒤 공백을 빼고 detail로 보낸다", async () => {
  const calls = serve(noContent)
  open()
  await userEvent.click(more())
  await report('기타', '  계속 다른 앱으로 오라고 해요 ')
  await vi.waitFor(() => expect(calls).toHaveLength(1))
  expect(calls[0].body).toEqual({ me_id: 1024, reason: 'other', detail: '계속 다른 앱으로 오라고 해요' })
})

test("'기타'를 골랐다가 다른 사유로 바꾸면 적은 내용은 보내지 않는다", async () => {
  const calls = serve(noContent)
  open()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  await userEvent.click(screen.getByRole('radio', { name: '기타' }))
  await userEvent.type(etc()!, '적다가 말았어요')
  await userEvent.click(screen.getByRole('radio', { name: '사기·금전 요구' }))
  await userEvent.click(reportSend())
  await vi.waitFor(() => expect(calls).toHaveLength(1))
  expect(calls[0].body).toEqual({ me_id: 1024, reason: 'fraud', detail: '' })
})

test.each([
  ['비어 있으면', ''],
  ['공백뿐이면', '   '],
])("'기타'의 칸이 %s 보내지 않고 칸에 초점을 두며 토스트 '어떤 점이 문제였는지 적어 주세요'다", async (_, detail) => {
  const calls = serve(noContent)
  open()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  await userEvent.click(screen.getByRole('radio', { name: '기타' }))
  if (detail) await userEvent.type(etc()!, detail)
  await userEvent.click(reportSend())
  expect(await screen.findByText('어떤 점이 문제였는지 적어 주세요')).toBeTruthy()
  expect(document.activeElement).toBe(etc())
  expect(reportSheet()).toBeTruthy()
  expect(paths(calls)).toEqual([])
})

test('끝난 대화방(상대가 나감)에서도 같은 신고 사유 창이다', async () => {
  const calls = serve(noContent)
  open(ANON)
  await userEvent.click(more())
  await report('욕설·비방')
  expect(await screen.findByText('신고를 접수했어요. 운영팀이 확인할게요')).toBeTruthy()
  expect(paths(calls)).toEqual(['POST /chat/9005/report?me_id=1024'])
  expect(calls[0].body).toEqual({ me_id: 1024, reason: 'abuse', detail: '' })
})

test('보내는 동안은 다시 눌러도 한 번만 보내고 창을 닫지 못한다', async () => {
  let done = () => {}
  const calls = serve(() => new Promise((ok) => (done = () => ok(noContent()))))
  open()
  await userEvent.click(more())
  await report('스팸·광고')
  await userEvent.click(reportSend())
  await userEvent.keyboard('{Escape}')
  expect(reportSheet()).toBeTruthy()
  expect(reportSend().disabled).toBe(true)
  expect(paths(calls)).toEqual(['POST /chat/9001/report?me_id=1024'])
  done()
  expect(await screen.findByText('신고를 접수했어요. 운영팀이 확인할게요')).toBeTruthy()
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test("'차단하기' → 차단 확인 창(실명 방) → POST …/block, 채팅 목록으로 가고 토스트 '차단했어요'다", async () => {
  const calls = serve(noContent)
  const { router, onBack, onCountsChanged } = open()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '차단하기' }))
  // 메뉴 창은 확인 창으로 바뀐다.
  const dialog = screen.getByRole('dialog')
  expect(dialog.getAttribute('aria-label')).toBe('이 사람을 차단할까요?')
  expect(dialog.textContent).toContain(
    '차단하면 이 사람과의 실명 대화방이 모두 지워지고 어느 활동으로도 서로 대화를 요청할 수 없어요. 되돌릴 수 없어요',
  )
  await userEvent.click(within(dialog).getByRole('button', { name: '차단하기' }))
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/chat'))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('status').textContent).toBe('차단했어요')
  expect(paths(calls)).toEqual(['POST /chat/9001/block?me_id=1024'])
  expect(onCountsChanged).toHaveBeenCalledTimes(2)
  expect(onBack).not.toHaveBeenCalled()
})

test("익명으로 온 질문의 방은 '이 대화방을 차단할까요?'와 그 방만 지워진다는 안내다", async () => {
  open({ ...ANON, ended: null })
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '차단하기' }))
  expect(screen.getByRole('dialog', { name: '이 대화방을 차단할까요?' }).textContent).toContain(
    '차단하면 이 대화방만 지워지고, 이 질문을 보낸 사람은 익명으로 다시 요청할 수 없어요. 되돌릴 수 없어요',
  )
})

test('내가 익명으로 보낸 방의 차단 확인 창은 실명 방과 같다', async () => {
  open({ ...ROOM, anon: true })
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '차단하기' }))
  expect(screen.getByRole('dialog', { name: '이 사람을 차단할까요?' })).toBeTruthy()
})

test("'대화방 나가기' → 나가기 확인 창 → POST …/leave, 채팅 목록으로 가고 토스트 '대화방에서 나갔어요'다", async () => {
  const calls = serve(noContent)
  const { router } = open(ANON)
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '대화방 나가기' }))
  const dialog = screen.getByRole('dialog', { name: '대화방에서 나갈까요?' })
  expect(dialog.textContent).toContain('나가면 내 화면에서 대화가 지워져요. 상대의 대화방에는 남아요. 되돌릴 수 없어요')
  expect(within(dialog).getByRole('button', { name: '나가기' }).className).toContain('danger')
  await userEvent.click(within(dialog).getByRole('button', { name: '나가기' }))
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/chat'))
  expect(screen.getByRole('status').textContent).toBe('대화방에서 나갔어요')
  expect(paths(calls)).toEqual(['POST /chat/9005/leave?me_id=1024'])
})

test('신고·나가기가 실패하면(503) 공통 저장 실패 토스트이고 신고 사유 창·나가기 확인 창은 그대로다', async () => {
  serve(() => json({}, 503))
  const { router } = open()
  await userEvent.click(more())
  await report()
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  await vi.waitFor(() => expect(reportSend().disabled).toBe(false))
  expect(within(reportSheet()).getByRole('radio', { name: '스팸·광고' })).toHaveProperty('checked', true)
  await userEvent.click(within(reportSheet()).getByRole('button', { name: '취소' }))
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '대화방 나가기' }))
  await userEvent.click(screen.getByRole('button', { name: '나가기' }))
  await vi.waitFor(() => expect(screen.getByRole('button', { name: '나가기' })).toHaveProperty('disabled', false))
  expect(screen.getByRole('dialog', { name: '대화방에서 나갈까요?' })).toBeTruthy()
  expect(router.state.location.pathname).toBe('/chat/9001')
})

test('차단이 404면(지워진 방) 창을 닫은 뒤 돌아가고 차단 토스트는 없다', async () => {
  serve(() => json({ detail: { code: 'room_not_found' } }, 404))
  const { onBack } = open()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '차단하기' }))
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: '차단하기' }))
  await vi.waitFor(() => expect(onBack).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.queryByText('차단했어요')).toBeNull()
})

test('신고가 404면(지워진 방) 저장 실패 토스트 없이 돌아간다', async () => {
  serve(() => json({ detail: { code: 'room_not_found' } }, 404))
  const { onBack } = open()
  // 앞 시험의 토스트가 남아 있을 수 있어 새 토스트가 뜨는지를 이 토스트로 본다.
  act(() => toast('앞 토스트'))
  await userEvent.click(more())
  await report()
  await vi.waitFor(() => expect(onBack).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('status').textContent).toBe('앞 토스트')
})

// me_id(6-17절). 차단·나가기는 본문이 없어 쿼리로 싣는다. 신고는 쿼리와 본문(v2-1106 11-3절)에 함께 싣는다. 409 account_changed는 방을 다시 받지 않고 토스트만 띄운다.
test('409 account_changed면 신고는 토스트 "다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요"뿐이고 신고 사유 창을 그대로 두며 방을 다시 받지 않는다', async () => {
  pollTimers() // 3초 묻기가 끼어들어 부른 경로 목록을 흔들지 않게
  const calls = serve(() => json({ detail: { code: 'account_changed' } }, 409))
  const { onBack } = open()
  await userEvent.click(more())
  await report()
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  expect(reportSheet()).toBeTruthy()
  expect(paths(calls)).toEqual(['POST /chat/9001/report?me_id=1024'])
  expect(onBack).not.toHaveBeenCalled()
})

test.each([
  ['차단하기', '이 사람을 차단할까요?', 'block'],
  ['대화방 나가기', '대화방에서 나갈까요?', 'leave'],
])("409 account_changed면 '%s'는 토스트를 띄우고 확인 창을 그대로 두며 방을 다시 받지 않고 이동하지 않는다", async (menu, title, path) => {
  pollTimers()
  const calls = serve(() => json({ detail: { code: 'account_changed' } }, 409))
  const { router, onBack, onCountsChanged } = open()
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: menu }))
  const dialog = screen.getByRole('dialog', { name: title })
  await userEvent.click(within(dialog).getByRole('button', { name: menu === '차단하기' ? '차단하기' : '나가기' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  await vi.waitFor(() => expect(within(dialog).getByRole('button', { name: menu === '차단하기' ? '차단하기' : '나가기' })).toHaveProperty('disabled', false))
  expect(screen.getByRole('dialog', { name: title })).toBeTruthy()
  expect(paths(calls)).toEqual([`POST /chat/9001/${path}?me_id=1024`])
  expect(router.state.location.pathname).toBe('/chat/9001')
  expect([onBack, onCountsChanged].map((f) => f.mock.calls.length)).toEqual([0, 1]) // 열 때 한 번뿐이다
})

// 수락·거절·되돌리기·도움이 됐어요도 같다. 새 계정이 그 방의 실제 상대여도 옛 탭의 버튼이 통과하지 못한다(10/29 리뷰).
test('409 account_changed면 수락은 토스트뿐이고 방을 다시 받지 않으며 버튼이 그대로다', async () => {
  pollTimers()
  const calls = serve(() => json({ detail: { code: 'account_changed' } }, 409))
  open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '수락' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  expect(paths(calls)).toEqual(['POST /chat/9001/accept?me_id=1024'])
  expect(screen.getByRole('button', { name: '수락' })).toBeTruthy()
})

test('409 account_changed면 거절은 토스트를 띄우고 확인 창을 그대로 두며 방을 다시 받지 않고 돌아가지 않는다', async () => {
  pollTimers()
  const calls = serve(() => json({ detail: { code: 'account_changed' } }, 409))
  const { onBack } = open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  await vi.waitFor(() => expect(screen.getByRole('button', { name: '거절하기' })).toHaveProperty('disabled', false))
  expect(screen.getByRole('dialog', { name: '정말 거절하시겠습니까?' })).toBeTruthy()
  expect(paths(calls)).toEqual(['POST /chat/9001/decline?me_id=1024'])
  expect(onBack).not.toHaveBeenCalled()
})

test('409 account_changed면 도움이 됐어요는 토스트뿐이고 방을 다시 받지 않으며 버튼이 그대로다', async () => {
  pollTimers()
  const calls = serve(() => json({ detail: { code: 'account_changed' } }, 409))
  open()
  await userEvent.click(screen.getByRole('button', { name: '도움이 됐어요' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  expect(paths(calls)).toEqual(['POST /chat/9001/thanks?me_id=1024'])
  expect(screen.getByRole('button', { name: '도움이 됐어요' })).toBeTruthy()
})

test("되돌리기가 409 account_changed면 '저장하지 못했어요'가 아니라 계정이 바뀌었다는 토스트다", async () => {
  serve((_, path) => (path.includes('/undo-decline') ? json({ detail: { code: 'account_changed' } }, 409) : json({ status: 'declined' })))
  open(RECEIVED)
  await userEvent.click(screen.getByRole('button', { name: '거절' }))
  await userEvent.click(screen.getByRole('button', { name: '거절하기' }))
  await userEvent.click(await screen.findByRole('button', { name: '되돌리기' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
})

test('수락의 me_id는 대화방이 붙을 때의 계정 번호다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 번호를 싣는다', async () => {
  const calls = serve(() => json({ ...RECEIVED, status: 'accepted' }))
  const { router } = open(RECEIVED, { reload: true })
  me.id = 2048
  await act(() => router.revalidate())
  await userEvent.click(screen.getByRole('button', { name: '수락' }))
  await vi.waitFor(() => expect(paths(calls)).toContain('POST /chat/9001/accept?me_id=1024'))
})

test('신고의 me_id는 대화방이 붙을 때의 계정 번호다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 번호를 싣는다', async () => {
  const calls = serve(noContent)
  const { router } = open(ROOM, { reload: true })
  me.id = 2048
  await act(() => router.revalidate())
  await userEvent.click(more())
  await report() // 창을 여는 옮기기가 root를 다시 받아 한 박자 늦게 열린다
  await vi.waitFor(() => expect(paths(calls)).toContain('POST /chat/9001/report?me_id=1024'))
  expect(calls.find((c) => c.path.includes('/report'))?.body).toEqual({ me_id: 1024, reason: 'spam', detail: '' })
})

test('차단·나가기 뒤 채팅 목록으로 가면 지나온 기록을 비운다(shell 4-3절, DIFF-351)', async () => {
  serve(noContent)
  window.history.replaceState(null, '', '/a')
  const router = createBrowserRouter([
    { path: '/a', element: <p>앞 화면</p> },
    { path: '/chat/:id', element: <ChatRoom data={ROOM} onBack={vi.fn()} onCountsChanged={vi.fn()} /> },
    { path: '/chat', element: <p>채팅 목록</p> },
  ])
  render(<RouterProvider router={router} />)
  await act(() => router.navigate('/chat/9001'))
  await userEvent.click(more())
  await userEvent.click(screen.getByRole('button', { name: '대화방 나가기' }))
  await userEvent.click(screen.getByRole('button', { name: '나가기' }))
  await screen.findByText('채팅 목록')
  expect((window.history.state as { idx: number }).idx).toBe(0)
  router.dispose()
})

test('메뉴 창과 확인 창이 열린 동안은 묻지 않는다', async () => {
  pollTimers()
  const calls = serve(() => json({ ...ROOM, messages: [] }))
  open()
  await userEvent.click(more())
  await tick(9_000)
  await userEvent.click(screen.getByRole('button', { name: '대화방 나가기' }))
  await tick(9_000)
  expect(calls).toEqual([])
})

// 아이폰 사파리는 키보드가 열려도 화면 높이(100dvh)를 줄이지 않고 입력 칸을 보이려고 창 전체를 밀어 올린다(10/26 QA).
// 보이는 칸(visualViewport)이 줄면 대화방을 그 높이로 맞추고 밀린 창을 되돌린다. jsdom에는 visualViewport가 없어 가짜를 둔다.
test('키보드가 열려 보이는 칸이 줄면 대화방을 그 높이로 맞추고 밀어 올린 창을 되돌린다. 손가락으로 확대한 동안은 맞추지 않는다', () => {
  const vv = Object.assign(new EventTarget(), { height: 800, offsetTop: 0, scale: 1 })
  Object.defineProperty(window, 'visualViewport', { value: vv, configurable: true })
  const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  const scrollY = Object.getOwnPropertyDescriptor(window, 'scrollY')
  const resize = () => act(() => void vv.dispatchEvent(new Event('resize')))
  try {
    const { unmount } = render(
      <RouterProvider
        router={createMemoryRouter([{ path: '/chat/:id', element: <ChatRoom data={ROOM} onBack={vi.fn()} onCountsChanged={vi.fn()} /> }], {
          initialEntries: [`/chat/${ROOM.id}`],
        })}
      />,
    )
    const room = document.querySelector<HTMLElement>('.qa-room')!
    expect(room.style.height).toBe('800px')
    expect(room.style.top).toBe('')
    // 창이 밀려 올라갔다(scrollY). 되돌리고 줄어든 높이로 맞춘다.
    Object.defineProperty(window, 'scrollY', { value: 300, configurable: true })
    vv.height = 450
    resize()
    expect(room.style.height).toBe('450px')
    expect(scrollTo).toHaveBeenCalledWith(0, 0)
    // 창 대신 보이는 칸이 내려가 있으면(offsetTop) 대화방을 그만큼 내린다.
    Object.defineProperty(window, 'scrollY', { value: 0, configurable: true })
    scrollTo.mockClear()
    vv.offsetTop = 300
    act(() => void vv.dispatchEvent(new Event('scroll')))
    expect([room.style.height, room.style.top]).toEqual(['450px', '300px'])
    expect(scrollTo).not.toHaveBeenCalled()
    // 손가락으로 확대한 동안은 맞추지도 창을 되돌리지도 않는다.
    Object.defineProperty(window, 'scrollY', { value: 300, configurable: true })
    vv.scale = 2
    resize()
    expect([room.style.height, room.style.top]).toEqual(['', ''])
    expect(scrollTo).not.toHaveBeenCalled()
    // 떠나면 듣기를 그만둔다.
    vv.scale = 1
    unmount()
    resize()
    expect(scrollTo).not.toHaveBeenCalled()
  } finally {
    Reflect.deleteProperty(window, 'visualViewport')
    if (scrollY) Object.defineProperty(window, 'scrollY', scrollY)
    else Reflect.deleteProperty(window, 'scrollY')
  }
})

// 키보드로 글 목록이 줄어도 scroll이 일어나지 않아, 맨 아래를 보고 있었으면 맨 아래에 다시 둔다(3-11절). 올려 보던 중이면 그대로다.
test('보이는 칸이 줄면 맨 아래를 보던 글 목록만 맨 아래로 다시 둔다', () => {
  const vv = Object.assign(new EventTarget(), { height: 800, offsetTop: 0, scale: 1 })
  Object.defineProperty(window, 'visualViewport', { value: vv, configurable: true })
  try {
    open()
    const list = screen.getByRole('region', { name: '대화' })
    Object.defineProperty(list, 'scrollHeight', { value: 2000, configurable: true })
    Object.defineProperty(list, 'clientHeight', { value: 300, configurable: true })
    let top = 1700 // jsdom은 스크롤하지 않아 위치를 손으로 둔다
    Object.defineProperty(list, 'scrollTop', { get: () => top, set: (v: number) => void (top = v), configurable: true })
    act(() => void list.dispatchEvent(new Event('scroll')))
    vv.height = 450
    act(() => void vv.dispatchEvent(new Event('resize')))
    expect(list.scrollTop).toBe(2000)
    list.scrollTop = 500 // 올려 본다
    act(() => void list.dispatchEvent(new Event('scroll')))
    vv.height = 400
    act(() => void vv.dispatchEvent(new Event('resize')))
    expect(list.scrollTop).toBe(500)
  } finally {
    Reflect.deleteProperty(window, 'visualViewport')
  }
})

test('넓은 화면(채팅 목록 옆)의 대화방은 보이는 칸에 맞추지 않는다. 창이 목록과 함께 스크롤하기 때문이다', () => {
  const vv = Object.assign(new EventTarget(), { height: 450, scale: 1 })
  Object.defineProperty(window, 'visualViewport', { value: vv, configurable: true })
  const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  try {
    render(
      <RouterProvider
        router={createMemoryRouter([{ path: '/chat/:id', element: <ChatRoom data={ROOM} wide onBack={vi.fn()} onCountsChanged={vi.fn()} /> }], {
          initialEntries: [`/chat/${ROOM.id}`],
        })}
      />,
    )
    act(() => void vv.dispatchEvent(new Event('resize')))
    expect(document.querySelector<HTMLElement>('.qa-room')!.style.height).toBe('')
    expect(scrollTo).not.toHaveBeenCalled()
  } finally {
    Reflect.deleteProperty(window, 'visualViewport')
  }
})

// 입력 칸 왼쪽 ＋ 메뉴로 사진·링크 보내기(front.md F95, v2-1106.md 11-2절). 가짜 응답 chat-room-media는 글·링크·사진·숨긴 사진이다.
describe('사진·링크', () => {
  const plus = () => screen.getByRole('button', { name: '사진·링크 보내기' })
  const menu = () => screen.queryByRole('group', { name: '사진·링크 보내기' })
  const fileInput = () => document.querySelector<HTMLInputElement>('.qa-composer input[type=file]')!
  const SMALL = new Blob(['small'], { type: 'image/jpeg' })
  const png = new File(['big'], 'a.png', { type: 'image/png' })
  const sent = (id: number, kind: 'image' | 'link', text: string): ChatMessage => ({
    ...msg(id, true, text, '2026-10-27T12:00:00+09:00'),
    kind,
    image_url: kind === 'image' ? `/api/chat/9001/messages/${id}/image` : null,
  })
  const openLink = async () => {
    await userEvent.click(plus())
    await userEvent.click(within(menu()!).getByRole('button', { name: '링크' }))
    return screen.getByRole('dialog', { name: '링크 보내기' })
  }

  // jsdom은 그림을 그리지 못하므로 4032×3024 사진을 그렸다고 보고 그린 크기와 형식·품질만 남긴다. 결과는 늘 SMALL이다(ReviewEdit 시험과 같다).
  let drawn: number[][]
  let encoded: unknown[][]
  beforeEach(() => {
    drawn = []
    encoded = []
    vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width: 4032, height: 3024, close() {} })))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      fillRect() {},
      drawImage: (_: unknown, _x: number, _y: number, w: number, h: number) => drawn.push([w, h]),
    } as never)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done, ...args) => {
      encoded.push(args)
      done(SMALL)
    })
  })

  test('글은 글자, 링크는 도메인 굵게·주소 밑줄의 새 탭 링크, 사진은 그림, 숨긴 사진은 운영팀이 숨긴 메시지다', () => {
    open(media as ChatRoomData)
    const link = screen.getByRole('link', { name: /www\.kookmin\.ac\.kr/ })
    expect(link.className).toBe('qa-link')
    expect(link.getAttribute('href')).toBe('https://www.kookmin.ac.kr/user/kmuNews/notice/index.do')
    expect(link.getAttribute('target')).toBe('_blank')
    expect(link.getAttribute('rel')).toBe('noopener noreferrer')
    expect(link.querySelector('b')?.textContent).toBe('www.kookmin.ac.kr')
    expect(link.querySelector('small')?.textContent).toBe('https://www.kookmin.ac.kr/user/kmuNews/notice/index.do')
    const img = screen.getByRole('img', { name: '보낸 사진' })
    expect(img.className).toBe('qa-img')
    expect(img.getAttribute('src')).toBe(`${import.meta.env.BASE_URL}api/chat/9001/messages/70103/image`)
    expect(img.closest('.qa-msg')?.classList.contains('pic')).toBe(true)
    expect(screen.getByText('운영팀이 숨긴 메시지예요')).toBeTruthy()
    expect(screen.getByText('직무 경험이 없어도 참가할 수 있을까요?')).toBeTruthy()
  })

  test('링크 글의 주소가 http·https가 아니면 링크로 만들지 않고 글자로 둔다', () => {
    open({ ...ROOM, messages: [{ ...msg(1, false, 'javascript:alert(1)', '2026-10-27T09:00:00+09:00'), kind: 'link' }] })
    expect(screen.queryByRole('link', { name: /alert/ })).toBeNull()
    expect(screen.getByText('javascript:alert(1)')).toBeTruthy()
  })

  test('＋를 누르면 위로 사진·링크 메뉴가 열리고 ＋가 돈다(aria-expanded). 다른 곳을 누르거나 Esc거나 ＋를 다시 누르면 닫힌다', async () => {
    open()
    expect(plus().getAttribute('aria-expanded')).toBe('false')
    expect(menu()).toBeNull()
    await userEvent.click(plus())
    expect(plus().getAttribute('aria-expanded')).toBe('true')
    expect(within(menu()!).getAllByRole('button').map((b) => b.textContent)).toEqual(['사진', '링크'])
    await userEvent.click(input())
    expect(menu()).toBeNull()
    await userEvent.click(plus())
    await userEvent.keyboard('{Escape}')
    expect(menu()).toBeNull()
    expect(plus().getAttribute('aria-expanded')).toBe('false')
    await userEvent.click(plus())
    await userEvent.click(plus())
    expect(menu()).toBeNull()
  })

  test("'링크' → 주소 창(type=url). https://를 빼고 적어도 붙여 POST …/messages에 kind link로 보내고 창을 닫는다", async () => {
    const calls = serve(() => json(sent(70110, 'link', 'https://kookmin.ac.kr/a'), 201))
    open()
    const dialog = await openLink()
    expect(menu()).toBeNull()
    const box = within(dialog).getByLabelText('주소') as HTMLInputElement
    expect(box.type).toBe('url')
    expect(box.maxLength).toBe(500)
    await userEvent.type(box, 'kookmin.ac.kr/a')
    await userEvent.click(within(dialog).getByRole('button', { name: '보내기' }))
    await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(calls).toEqual([{ method: 'POST', path: '/chat/9001/messages', body: { me_id: 1024, kind: 'link', text: 'https://kookmin.ac.kr/a' } }])
    expect(screen.getByRole('link', { name: /kookmin\.ac\.kr/ }).getAttribute('href')).toBe('https://kookmin.ac.kr/a')
  })

  test.each([
    ['', '보낼 링크를 적어 주세요'],
    ['javascript:alert(1)', '링크 주소를 확인해 주세요'],
    ['localhost', '링크 주소를 확인해 주세요'],
  ])("주소 '%s'는 보내지 않고 '%s'이며 창은 그대로다", async (typed, said) => {
    const calls = serve(() => json({}, 500))
    open()
    const dialog = await openLink()
    if (typed) await userEvent.type(within(dialog).getByLabelText('주소'), typed)
    await userEvent.click(within(dialog).getByRole('button', { name: '보내기' }))
    expect(await screen.findByText(said)).toBeTruthy()
    expect(calls).toEqual([])
    expect(screen.getByRole('dialog', { name: '링크 보내기' })).toBeTruthy()
  })

  test('키보드로 ＋를 열면 초점은 ＋에 남고 Tab으로 사진·링크에 닿는다. 메뉴에서 Esc로 닫으면 초점이 ＋로 돌아온다', async () => {
    open()
    plus().focus()
    await userEvent.keyboard('{Enter}')
    expect(menu()).toBeTruthy()
    expect(document.activeElement).toBe(plus())
    await userEvent.tab()
    expect(document.activeElement?.textContent).toBe('사진')
    await userEvent.tab()
    expect(document.activeElement?.textContent).toBe('링크')
    await userEvent.keyboard('{Escape}')
    expect(menu()).toBeNull()
    expect(document.activeElement).toBe(plus())
  })

  test('링크를 보내는 동안에는 보내기를 다시 눌러도 한 번만 보낸다', async () => {
    let reply!: (r: Response) => void
    const calls = serve(() => new Promise((resolve) => (reply = resolve)))
    open()
    const dialog = await openLink()
    await userEvent.type(within(dialog).getByLabelText('주소'), 'https://kookmin.ac.kr')
    await userEvent.click(within(dialog).getByRole('button', { name: '보내기' }))
    await userEvent.click(within(dialog).getByRole('button', { name: '보내기' }))
    await userEvent.type(within(dialog).getByLabelText('주소'), '{Enter}')
    expect(calls).toHaveLength(1)
    await act(async () => reply(json(sent(70112, 'link', 'https://kookmin.ac.kr/'), 201)))
    await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(calls).toHaveLength(1)
  })

  test('링크 보내기가 실패하면 저장 실패 토스트이고 창과 적은 주소가 그대로다', async () => {
    serve(() => json({}, 503))
    open()
    const dialog = await openLink()
    await userEvent.type(within(dialog).getByLabelText('주소'), 'https://kookmin.ac.kr')
    await userEvent.click(within(dialog).getByRole('button', { name: '보내기' }))
    expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
    const box = within(screen.getByRole('dialog', { name: '링크 보내기' })).getByLabelText('주소') as HTMLInputElement
    expect(box.value).toBe('https://kookmin.ac.kr')
  })

  test("'사진' → 파일 고르기. JPEG가 아닌 것도 긴 변 1280px JPEG(품질 0.8)로 다시 그려 POST …/image로 보내고 그림이 보인다", async () => {
    const calls = serve(() => json(sent(70111, 'image', ''), 201))
    open()
    expect(fileInput().accept).toBe('image/*')
    await userEvent.click(plus())
    const click = vi.spyOn(fileInput(), 'click')
    await userEvent.click(within(menu()!).getByRole('button', { name: '사진' }))
    expect(click).toHaveBeenCalled()
    expect(menu()).toBeNull()
    await userEvent.upload(fileInput(), png)
    await vi.waitFor(() => expect(screen.getByRole('img', { name: '보낸 사진' })).toBeTruthy())
    expect(drawn).toEqual([[1280, 960]])
    expect(encoded).toEqual([['image/jpeg', 0.8]])
    expect(calls).toEqual([{ method: 'POST', path: '/chat/9001/image?me_id=1024', body: SMALL }])
    expect(screen.getByRole('img', { name: '보낸 사진' }).getAttribute('src')).toBe(`${import.meta.env.BASE_URL}api/chat/9001/messages/70111/image`)
    // 같은 파일을 다시 고를 수 있게 값을 비운다
    expect(fileInput().value).toBe('')
  })

  test("이미지 파일이 아니면 '이미지 파일만 보낼 수 있어요'이고 보내지 않는다", async () => {
    const calls = serve(() => json({}, 500))
    open()
    await userEvent.setup({ applyAccept: false }).upload(fileInput(), new File(['x'], 'a.txt', { type: 'text/plain' }))
    expect(await screen.findByText('이미지 파일만 보낼 수 있어요')).toBeTruthy()
    expect(calls).toEqual([])
  })

  test("다시 그리지 못하는 사진이면 '이미지 파일만 보낼 수 있어요'이고 보내지 않는다", async () => {
    const calls = serve(() => json({}, 500))
    vi.stubGlobal('createImageBitmap', vi.fn(async () => Promise.reject(new Error('broken'))))
    open()
    await userEvent.upload(fileInput(), png)
    expect(await screen.findByText('이미지 파일만 보낼 수 있어요')).toBeTruthy()
    expect(calls).toEqual([])
  })

  test.each([
    [503, 'server_error', '저장하지 못했어요. 다시 시도해 주세요'],
    [429, 'too_many', '요청을 처리하지 못했어요. 다시 시도해 주세요'],
  ])('사진 보내기가 %s면 그에 맞는 토스트이고 그림은 없다', async (status, code, said) => {
    serve(() => json({ detail: { code } }, status))
    open()
    await userEvent.upload(fileInput(), png)
    expect(await screen.findByText(said)).toBeTruthy()
    expect(screen.queryByRole('img', { name: '보낸 사진' })).toBeNull()
  })

  test('보내기가 409 room_closed면 방을 다시 받는다', async () => {
    const calls = serve((method) => (method === 'POST' ? json({ detail: { code: 'room_closed' } }, 409) : json({ ...ROOM, ended: 'left' })))
    open()
    await userEvent.upload(fileInput(), png)
    await vi.waitFor(() => expect(screen.getByText('상대가 대화방을 나갔어요')).toBeTruthy())
    expect(calls.map((c) => c.method)).toEqual(['POST', 'GET'])
  })
})
