import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { BoardList, Me } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import credits from '../../mocks/board-credits.json'
import creditsEmpty from '../../mocks/board-credits-empty.json'
import empty from '../../mocks/board-empty.json'
import konnect from '../../mocks/board-konnect.json'
import news from '../../mocks/board-news.json'
import alumni from '../../mocks/profile-alumni.json'
import { BoardPage } from './Board.tsx'

// 졸업생 Board 목록과 반응(front.md F70, 시안 v2 board·boardCard·BOARD_REACT, v2-1106 3-4절·4절).
// 가짜 응답은 v2 BOARD와 같은 내용이고 올린 때는 2026-11-02(한국 날짜)를 오늘로 둔 값이다.
const ME = alumni as Me
const KONNECT = konnect as BoardList
const NEWS = news as BoardList

beforeEach(() => {
  // 날짜만 고정한다(userEvent가 쓰는 타이머는 그대로).
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-02T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }
const json = (body: unknown, status = 200): Answer => ({ status, body })

// 가짜 서버. 부른 방법과 주소(쿼리 포함)를 calls에 남기고, answer가 그 요청의 응답을 정한다.
// 전달합니다의 졸업 정보(GET /board/credits)는 grads가 답한다(처음은 빈 값이라 칸이 없다).
function open(
  data: BoardList,
  answer: (method: string, url: string) => Answer | Promise<Answer> = () => json(NEWS),
  grads: unknown = creditsEmpty,
) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const url = input.replace(/^.*\/api/, '')
      calls.push(`${method} ${url}`)
      const a = url === '/board/credits' ? json(grads) : await answer(method, url)
      return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter(
    [
      { path: '/board', element: <BoardPage data={data} me={ME} /> },
      { path: '/board/:id', element: <p>글 상세</p> },
    ],
    { initialEntries: ['/board'] },
  )
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { calls, router }
}

const cards = () => screen.getAllByRole('article')
const card = (title: string) => cards().find((c) => c.textContent?.includes(title))!
const chip = (name: string) => screen.getByRole('button', { name })
const toastText = () => screen.getByRole('status').textContent

test('Konnect Board는 v2 문구·칩이고 카드가 받은 순서대로다', () => {
  open(KONNECT)
  expect(screen.getByRole('tab', { name: 'Konnect Board' }).getAttribute('aria-selected')).toBe('true')
  expect(screen.getByRole('tab', { name: '전달합니다' }).getAttribute('aria-selected')).toBe('false')
  expect(screen.getByText('선후배가 함께하는 행사와 동문이 올린 채용 공고예요')).toBeTruthy()
  const chips = within(screen.getByRole('group')).getAllByRole('button')
  expect(chips.map((c) => c.textContent)).toEqual(['전체', '행사', '채용'])
  expect(chip('전체').getAttribute('aria-pressed')).toBe('true')
  expect(cards()).toHaveLength(9)
  expect(within(cards()[0]).getByText('[핀테크 스타트업] 서비스 기획 인턴 1명')).toBeTruthy()
  expect(screen.getByRole('button', { name: '＋ 글쓰기' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '카카오톡으로 공유' })).toBeTruthy()
})

test('채용 카드: 종류·세부, 제목, 일시, 고용 형태·대상 태그, 내용, 올린 사람·오늘, 관심 있어요', () => {
  open(KONNECT)
  const c = within(card('서비스 기획 인턴'))
  expect(c.getByText('채용 · 인턴')).toBeTruthy()
  expect(c.getByText('11/15(토) 마감')).toBeTruthy()
  expect(c.getByText('인턴')).toBeTruthy()
  expect(c.getByText('대상 재학생')).toBeTruthy()
  expect(c.getByText(/^3개월 인턴/)).toBeTruthy()
  expect(c.getByText('송○○ · 12학번 졸업 · 오늘')).toBeTruthy()
  expect(c.getByRole('button', { name: '관심 있어요 14' }).getAttribute('aria-pressed')).toBe('false')
  // 사용자 글에는 마감 날짜(due)가 없어 D-day가 없다.
  expect(c.queryByText(/^D-/)).toBeNull()
})

test('행사 카드: D-day와 주최, ○일 전, 함께 가요', () => {
  open(KONNECT)
  const c = within(card('경영정보학부 홈커밍데이'))
  expect(c.getByText('행사 · 홈커밍')).toBeTruthy()
  expect(c.getByText('D-4')).toBeTruthy()
  expect(c.getByText('11/6(목) 18:00 · 본부관 학술회의장')).toBeTruthy()
  expect(c.getByText('경영정보학부 학생회 · 1일 전')).toBeTruthy()
  expect(c.getByRole('button', { name: '함께 가요 42' })).toBeTruthy()
  // 행사에는 고용 형태·대상 태그가 없다.
  expect(c.queryByText(/^대상 /)).toBeNull()
})

test('칩을 고르면 그 종류만 보이고 전달합니다로 바꾸면 그 목록을 받고 칩은 전체로 돌아간다', async () => {
  const { calls } = open(KONNECT)
  await userEvent.click(chip('채용'))
  expect(cards()).toHaveLength(4)
  expect(cards().every((c) => c.textContent?.startsWith('채용 ·'))).toBe(true)
  await userEvent.click(chip('행사'))
  expect(cards()).toHaveLength(5)

  await userEvent.click(screen.getByRole('tab', { name: '전달합니다' }))
  expect(await screen.findByText('졸업·경조사·모임 소식을 동문에게 전해요')).toBeTruthy()
  expect(calls).toContain('GET /board?tab=news')
  expect(screen.getByRole('tab', { name: '전달합니다' }).getAttribute('aria-selected')).toBe('true')
  const chips = within(screen.getByRole('group')).getAllByRole('button')
  expect(chips.map((c) => c.textContent)).toEqual(['전체', '경조사', '모임'])
  expect(chip('전체').getAttribute('aria-pressed')).toBe('true')
  expect(cards()).toHaveLength(5)
  await userEvent.click(chip('모임'))
  expect(cards()).toHaveLength(3)
})

test('전달합니다를 받는 동안 앞 게시판의 칩을 눌러도 받은 뒤에는 전체다', async () => {
  let arrive: (a: Answer) => void = () => {}
  open(KONNECT, () => new Promise<Answer>((resolve) => (arrive = resolve)))
  await userEvent.click(screen.getByRole('tab', { name: '전달합니다' }))
  await userEvent.click(chip('행사'))
  arrive(json(NEWS))
  expect(await screen.findByText('졸업·경조사·모임 소식을 동문에게 전해요')).toBeTruthy()
  expect(chip('전체').getAttribute('aria-pressed')).toBe('true')
  expect(cards()).toHaveLength(5)
})

test('전달합니다 맨 위(칩 위)에만 졸업 정보 엔딩 크레딧이 있다', async () => {
  const { calls } = open(KONNECT, () => json(NEWS), credits)
  expect(screen.queryByRole('region', { name: /졸업 정보/ })).toBeNull()
  await userEvent.click(screen.getByRole('tab', { name: '전달합니다' }))
  const box = await screen.findByRole('region', { name: '2026년 졸업 정보' })
  expect(calls).toContain('GET /board/credits')
  expect(within(box).getByRole('heading', { name: '2026년 졸업을 축하합니다' })).toBeTruthy()
  // 안내 한 줄 → 크레딧 → 칩 순서(v2 board).
  expect(screen.getByText('졸업·경조사·모임 소식을 동문에게 전해요').nextElementSibling).toBe(box)
  expect(box.nextElementSibling!.contains(screen.getByRole('group'))).toBe(true)
  await userEvent.click(screen.getByRole('tab', { name: 'Konnect Board' }))
  await waitFor(() => expect(screen.queryByRole('region', { name: /졸업 정보/ })).toBeNull())
})

test('전달합니다의 반응 이름: 결혼 축하해요, 부고 위로해요(회색 카드), 모임 참여할래요', async () => {
  open(KONNECT)
  await userEvent.click(screen.getByRole('tab', { name: '전달합니다' }))
  await screen.findByText('졸업·경조사·모임 소식을 동문에게 전해요')
  expect(within(card('결혼합니다')).getByRole('button', { name: '축하해요 36' })).toBeTruthy()
  expect(within(card('부친상')).getByRole('button', { name: '위로해요 24' })).toBeTruthy()
  expect(card('부친상').className).toContain('mourn')
  expect(card('결혼합니다').className).not.toContain('mourn')
  expect(within(card('송년 모임')).getByRole('button', { name: '참여할래요 12' })).toBeTruthy()
})

test('다른 게시판을 받지 못하면 지금 게시판을 그대로 두고 토스트다', async () => {
  open(KONNECT, () => json({}, 500))
  await userEvent.click(screen.getByRole('tab', { name: '전달합니다' }))
  await vi.waitFor(() => expect(toastText()).toBe('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요'))
  expect(screen.getByRole('tab', { name: 'Konnect Board' }).getAttribute('aria-selected')).toBe('true')
  expect(cards()).toHaveLength(9)
})

test('글이 없으면 v2 빈 목록 문구다', () => {
  open(empty as BoardList)
  expect(screen.queryAllByRole('article')).toHaveLength(0)
  expect(screen.getByText('아직 올라온 글이 없어요. 첫 글을 올려 보세요')).toBeTruthy()
})

test('반응을 누르면 PUT, 다시 누르면 DELETE이고 숫자가 바로 바뀐다', async () => {
  const { calls } = open(KONNECT, (method) => json(method === 'PUT' ? { reactions: 43, reacted: true } : { reactions: 42, reacted: false }))
  const c = within(card('경영정보학부 홈커밍데이'))
  await userEvent.click(c.getByRole('button', { name: '함께 가요 42' }))
  expect(c.getByRole('button', { name: '함께 가요 43' }).getAttribute('aria-pressed')).toBe('true')
  expect(calls).toContain(`PUT /board/1/reaction?me_id=${ME.id}`)
  await userEvent.click(c.getByRole('button', { name: '함께 가요 43' }))
  expect(c.getByRole('button', { name: '함께 가요 42' }).getAttribute('aria-pressed')).toBe('false')
  expect(calls).toContain(`DELETE /board/1/reaction?me_id=${ME.id}`)
})

test('반응 숫자는 받은 값으로 맞춘다', async () => {
  open(KONNECT, () => json({ reactions: 50, reacted: true }))
  const c = within(card('경영정보학부 홈커밍데이'))
  await userEvent.click(c.getByRole('button', { name: '함께 가요 42' }))
  expect(await c.findByRole('button', { name: '함께 가요 50' })).toBeTruthy()
})

test('반응을 저장하지 못하면 되돌리고 저장 실패 토스트다', async () => {
  open(KONNECT, () => json({ detail: { code: 'post_not_found' } }, 404))
  const c = within(card('경영정보학부 홈커밍데이'))
  await userEvent.click(c.getByRole('button', { name: '함께 가요 42' }))
  await vi.waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(c.getByRole('button', { name: '함께 가요 42' }).getAttribute('aria-pressed')).toBe('false')
})

test('반응이 409 account_changed면 되돌리고 계정 토스트다', async () => {
  open(KONNECT, () => json({ detail: { code: 'account_changed' } }, 409))
  const c = within(card('경영정보학부 홈커밍데이'))
  await userEvent.click(c.getByRole('button', { name: '함께 가요 42' }))
  await vi.waitFor(() => expect(toastText()).toBe('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요'))
  expect(c.getByRole('button', { name: '함께 가요 42' })).toBeTruthy()
})

test('카드 위쪽을 누르면 글 상세 주소로 간다', async () => {
  const { router } = open(KONNECT)
  await userEvent.click(screen.getByRole('button', { name: '경영정보학부 홈커밍데이 자세히 보기' }))
  expect(router.state.location.pathname).toBe('/board/1')
})
