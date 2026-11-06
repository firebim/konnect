import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ChatData, ChatRow, Me } from '../../api/types.ts'
import chat from '../../mocks/chat.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import { ChatList } from './ChatList.tsx'

// 채팅 목록(front.md F54, community 3-10절, 4-11절). 오늘은 한국 날짜 2026-10-27이다.
// 가짜 응답(6-14절): 대화 9001(김선배, 안 읽은 글 1), 받은 요청 9003(익명, 기타 질문), 보낸 요청 9004(이선배, 미수락).
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const DATA = chat as ChatData
const room = DATA.rooms[0]

// 화면 틀(Frame) 없이 그린다. 탭은 주소의 물음 칸이라 메모리 라우터에 둔다.
function open(data: ChatData = DATA, { path = '/chat', me = student as Me, onOpenRoom = vi.fn() } = {}) {
  const router = createMemoryRouter([{ path: '/chat', element: <ChatList data={data} me={me} onOpenRoom={onOpenRoom} /> }], {
    initialEntries: [path],
  })
  render(<RouterProvider router={router} />)
  return { router, onOpenRoom }
}

const tab = (name: RegExp) => screen.getByRole('tab', { name })
const rows = () => screen.queryAllByRole('button')

test('탭은 전체·안읽음·요청 {n}이고 처음은 전체다. 요청 수는 받은 요청과 보낸 요청의 줄 수다', () => {
  open()
  expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['전체', '안읽음', '요청 2'])
  expect(tab(/^전체/).getAttribute('aria-selected')).toBe('true')
})

test('대화 줄은 이름, 카테고리 색 주제 이름표, 마지막 글, 오늘이면 시각, 안 읽은 수다. 안 읽었으면 굵다', () => {
  open()
  const row = screen.getByRole('button', { name: /^김선배/ })
  expect(row.textContent).toContain('겨울방학 IT 기업 현장실습생 모집')
  expect(row.querySelector('.ch-topic')?.classList.contains('cat-job')).toBe(true)
  expect(row.querySelector('.ch-last')?.textContent).toBe(room.last.text)
  expect(row.querySelector('.ch-last')?.classList.contains('unread')).toBe(true)
  expect(row.querySelector('time')?.textContent).toBe('오전 9:12')
  expect(within(row).getByRole('img', { name: '안 읽은 글 1개' }).textContent).toBe('1')
  expect(row.querySelector('.av-def svg')).toBeTruthy()
})

test("내 글이면 앞에 '나: ', 숨긴 글이면 '운영팀이 숨긴 메시지예요', 다 읽었으면 굵지 않고 수가 없다. 어제는 '어제'다", () => {
  const mine: ChatRow = { ...room, id: 1, unread: 0, last: { ...room.last, mine: true, at: '2026-10-26T20:00:00+09:00' } }
  const hidden: ChatRow = { ...room, id: 2, unread: 0, last: { ...room.last, mine: true, hidden: true } }
  open({ ...DATA, rooms: [mine, hidden], received: [] })
  const [a, b] = rows()
  expect(a.querySelector('.ch-last')?.textContent).toBe(`나: ${room.last.text}`)
  expect(a.querySelector('.ch-last')?.classList.contains('unread')).toBe(false)
  expect(a.querySelector('time')?.textContent).toBe('어제')
  expect(within(a).queryByRole('img')).toBeNull()
  expect(b.querySelector('.ch-last')?.textContent).toBe('운영팀이 숨긴 메시지예요')
})

test("마지막 글이 사진이면 '사진', 링크면 '링크'다. 내 글이면 앞에 '나: '이고 숨긴 사진은 '운영팀이 숨긴 메시지예요'다(F95)", () => {
  const photo: ChatRow = { ...room, id: 1, last_kind: 'image', last: { ...room.last, text: '' } }
  const link: ChatRow = { ...room, id: 2, last_kind: 'link', last: { ...room.last, mine: true, text: 'https://www.kookmin.ac.kr' } }
  const hidden: ChatRow = { ...room, id: 3, last_kind: 'image', last: { ...room.last, text: '', hidden: true } }
  open({ ...DATA, rooms: [photo, link, hidden], received: [] })
  expect(rows().map((r) => r.querySelector('.ch-last')?.textContent)).toEqual(['사진', '나: 링크', '운영팀이 숨긴 메시지예요'])
})

test('기타 질문은 회색 이름표이고, 탈퇴한 상대는 탈퇴한 사용자다', () => {
  open({ ...DATA, rooms: [{ ...room, program: null }, { ...room, id: 2, peer: null, ended: 'withdrawn' }] })
  const [etc, gone] = rows()
  expect(etc.querySelector('.ch-topic')?.textContent).toBe('기타 질문')
  expect(etc.querySelector('.ch-topic')?.classList.contains('plain')).toBe(true)
  expect(gone.querySelector('.ch-name')?.textContent).toBe('탈퇴한 사용자')
})

test("Board 채용 글로 보낸 요청은 '채용 · {제목}' 회색 이름표다(F73)", () => {
  open({ ...DATA, rooms: [{ ...room, program: null, board_post: { id: 6, title: '[핀테크 스타트업] 서비스 기획 인턴 1명' } }] })
  const topic = rows()[0].querySelector('.ch-topic')
  expect(topic?.textContent).toBe('채용 · [핀테크 스타트업] 서비스 기획 인턴 1명')
  expect(topic?.classList.contains('plain')).toBe(true)
})

test('안읽음 탭은 안 읽은 글이 있는 대화만이고, 탭을 바꾸면 주소의 물음 칸을 바꿔 쓴다', async () => {
  const read: ChatRow = { ...room, id: 2, unread: 0, peer: { ...(room.peer as object), name: '박선배' } as ChatRow['peer'] }
  const { router } = open({ ...DATA, rooms: [room, read], received: [] })
  expect(rows()).toHaveLength(2)
  await userEvent.click(tab(/^안읽음/))
  expect(router.state.location.search).toBe('?tab=unread')
  expect(router.state.historyAction).toBe('REPLACE')
  expect(rows().map((r) => r.querySelector('.ch-name')?.textContent)).toEqual(['김선배'])
  await userEvent.click(tab(/^전체/))
  expect(router.state.location.search).toBe('')
  expect(rows()).toHaveLength(2)
})

test('전체 탭에는 수락된 대화와 받은 요청이 마지막 글이 최근인 순으로 함께 나오고, 보낸 요청은 나오지 않는다', () => {
  const older: ChatRow = {
    ...room,
    id: 1,
    unread: 0,
    peer: { ...(room.peer as object), name: '박선배' } as ChatRow['peer'],
    last: { ...room.last, at: '2026-10-26T20:00:00+09:00' },
  }
  const oldReq: ChatRow = { ...DATA.received[0], id: 2, last: { ...DATA.received[0].last, at: '2026-10-26T10:00:00+09:00' } }
  open({ ...DATA, rooms: [room, older], received: [DATA.received[0], oldReq], sent: [DATA.sent[0]] })
  // 대화 9:12, 요청 8:47, 대화 어제 20:00, 요청 어제 10:00
  expect(rows().map((r) => r.querySelector('.ch-name')?.textContent)).toEqual(['김선배', '익명 후배', '박선배', '익명 후배'])
})

test("요청 탭은 '받은 요청'(받은 시각)과 '보낸 요청'('대기 중'·'미수락')이다", () => {
  const pending: ChatRow = { ...DATA.sent[0], id: 9005, status: 'pending' }
  open({ ...DATA, sent: [pending, DATA.sent[0]] }, { path: '/chat?tab=req' })
  expect(tab(/^요청/).getAttribute('aria-selected')).toBe('true')
  expect(screen.getAllByRole('heading').map((h) => h.textContent)).toEqual(['받은 요청', '보낸 요청'])
  const [got, wait, no] = rows()
  expect(got.querySelector('.ch-name')?.textContent).toBe('익명 후배')
  expect(got.querySelector('.ch-topic')?.textContent).toBe('기타 질문')
  expect(got.querySelector('.ch-meta')?.textContent).toBe('오전 8:47')
  expect(wait.querySelector('.ch-meta')?.textContent).toBe('대기 중')
  expect(no.querySelector('.ch-name')?.textContent).toBe('이선배')
  expect(no.querySelector('.ch-topic')?.classList.contains('cat-intl')).toBe(true)
  expect(no.querySelector('.ch-meta')?.textContent).toBe('미수락')
})

test('요청이 한쪽뿐이면 그 제목만 둔다', () => {
  open({ ...DATA, received: [] }, { path: '/chat?tab=req' })
  expect(screen.getAllByRole('heading').map((h) => h.textContent)).toEqual(['보낸 요청'])
})

const EMPTY: ChatData = { rooms: [], received: [], sent: [] }

test('빈 상태: 전체는 재학생·졸업생 안내가 다르고, 안읽음·요청도 따로다. 요청이 없으면 탭은 요청이다', async () => {
  open(EMPTY)
  expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['전체', '안읽음', '요청'])
  expect(screen.getByText('아직 대화가 없어요')).toBeTruthy()
  expect(screen.getByText('프로그램 상세에서 선배에게 질문을 보내 보세요')).toBeTruthy()
  await userEvent.click(tab(/^안읽음/))
  expect(screen.getByText('안 읽은 글이 없어요')).toBeTruthy()
  await userEvent.click(tab(/^요청/))
  expect(screen.getByText('기다리는 요청이 없어요')).toBeTruthy()
  expect(screen.queryAllByRole('heading')).toHaveLength(0)
})

test('졸업생의 빈 전체 탭은 후배 질문 안내다', () => {
  open(EMPTY, { me: alumni as Me })
  expect(screen.getByText('아직 대화가 없어요')).toBeTruthy()
  expect(screen.getByText('후배가 질문을 보내면 여기에 모여요')).toBeTruthy()
})

test('줄을 누르면 onOpenRoom에 대화 번호를 넘기고 스스로 옮기지 않는다', async () => {
  const { router, onOpenRoom } = open(DATA, { path: '/chat?tab=req' })
  await userEvent.click(screen.getByRole('button', { name: /^이선배/ }))
  expect(onOpenRoom).toHaveBeenCalledWith(9004)
  expect(router.state.location.pathname).toBe('/chat')
})

test('탭은 고른 것만 Tab 키로 오고 왼쪽·오른쪽 화살표로 옆 탭을 고른다', async () => {
  const { router } = open()
  expect(screen.getAllByRole('tab').map((t) => t.tabIndex)).toEqual([0, -1, -1])
  tab(/^전체/).focus()
  await userEvent.keyboard('{ArrowLeft}')
  expect(document.activeElement).toBe(tab(/^요청/))
  expect(router.state.location.search).toBe('?tab=req')
  await userEvent.keyboard('{ArrowRight}')
  expect(document.activeElement).toBe(tab(/^전체/))
  expect(router.state.location.search).toBe('')
})

// 주기적으로 묻기(4-11절). 가짜 서버가 부른 경로를 calls에 남긴다.
function serve(answer: () => Response) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      calls.push(/\/api(\/[^?]*)/.exec(input)?.[1] ?? input)
      return answer()
    }),
  )
  return calls
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const tick = (ms: number) => act(async () => void vi.advanceTimersByTime(ms))

test('앱이 보이는 동안 10초마다 다시 묻고 받은 값으로 그린다. 받지 못하면 가진 값을 둔다', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
  let answer = json({ ...DATA, rooms: [{ ...room, unread: 3 }] })
  const calls = serve(() => answer)
  open()
  await tick(9_999)
  expect(calls).toEqual([])
  await tick(1)
  expect(calls).toEqual(['/chat'])
  expect(await screen.findByRole('img', { name: '안 읽은 글 3개' })).toBeTruthy()
  answer = json({}, 503)
  await tick(10_000)
  expect(calls).toHaveLength(2)
  expect(screen.getByRole('img', { name: '안 읽은 글 3개' })).toBeTruthy()
})

test('앱이 보이지 않으면 묻지 않고, 다시 보이면 바로 묻는다', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
  const calls = serve(() => json(EMPTY))
  let hidden = true
  vi.spyOn(document, 'hidden', 'get').mockImplementation(() => hidden)
  open()
  await tick(30_000)
  expect(calls).toEqual([])
  hidden = false
  await act(async () => void document.dispatchEvent(new Event('visibilitychange')))
  expect(calls).toEqual(['/chat'])
  expect(await screen.findByText('아직 대화가 없어요')).toBeTruthy()
})
