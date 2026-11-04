import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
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

// 졸업생 Board 목록과 반응(front.md F70·F87, 시안 v2 board·boardCard·BOARD_REACT·boardWatcher, v2-1106 3-4절·4절·10-2).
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
// 반응 아이콘의 모양(시안 v2 I.starLine·I.star·I.check)
const STAR_LINE_D = 'M12 3.2l2.7 5.6 6.1.8-4.5 4.3 1.1 6.1L12 17.1l-5.4 2.9 1.1-6.1-4.5-4.3 6.1-.8z'
const STAR_D = 'M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z'
const CHECK_D = 'M5 12l5 5L20 7'

test('Konnect Board는 v2 문구·칩이고 카드가 받은 순서대로다', () => {
  open(KONNECT)
  expect(screen.getByRole('tab', { name: 'Konnect Board' }).getAttribute('aria-selected')).toBe('true')
  expect(screen.getByRole('tab', { name: '전달합니다' }).getAttribute('aria-selected')).toBe('false')
  // 탭 아래 안내 문구는 없고 검색칸이 있다(v2 board).
  expect(screen.queryByText('선후배가 함께하는 행사와 동문이 올린 채용 공고예요')).toBeNull()
  const chips = within(screen.getByRole('group')).getAllByRole('button')
  expect(chips.map((c) => c.textContent)).toEqual(['전체', '행사', '채용'])
  expect(chip('전체').getAttribute('aria-pressed')).toBe('true')
  expect(cards()).toHaveLength(9)
  expect(within(cards()[0]).getByText('[핀테크 스타트업] 서비스 기획 인턴 1명')).toBeTruthy()
  expect(screen.getByRole('button', { name: '＋ 글쓰기' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '카카오톡으로 공유' })).toBeTruthy()
})

test('채용 카드: 종류·세부, 제목, 일시, 고용 형태·대상 태그, 내용, 올린 사람·오늘', () => {
  open(KONNECT)
  const c = within(card('서비스 기획 인턴'))
  expect(c.getByText('채용 · 인턴')).toBeTruthy()
  expect(c.getByText('11/15(토) 마감')).toBeTruthy()
  expect(c.getByText('인턴')).toBeTruthy()
  expect(c.getByText('대상 재학생')).toBeTruthy()
  expect(c.getByText(/^3개월 인턴/)).toBeTruthy()
  expect(c.getByText('송○○ · 12학번 졸업 · 오늘')).toBeTruthy()
  // 사용자 글에는 마감 날짜(due)가 없어 D-day가 없다.
  expect(c.queryByText(/^D-/)).toBeNull()
})

test('졸업생이 보는 채용 카드: 대상 졸업생 글은 찜하기(빈 별), 대상 재학생 글은 버튼 대신 초록 알약 후배 N명이 찜했어요', () => {
  open(KONNECT)
  const mine = within(card('데이터 분석 계약직'))
  const b = mine.getByRole('button', { name: '찜하기 8' })
  expect(b.getAttribute('aria-pressed')).toBe('false')
  expect(b.querySelector('svg path')?.getAttribute('d')).toBe(STAR_LINE_D)
  const c = within(card('서비스 기획 인턴'))
  expect(c.queryByRole('button', { name: /찜/ })).toBeNull()
  expect(c.getByText('후배 14명이 찜했어요').className).toBe('bd-picked')
})

test('행사 카드: D-day와 주최, ○일 전, 참여하기(사람+ 아이콘)', () => {
  open(KONNECT)
  const c = within(card('경영정보학부 홈커밍데이'))
  expect(c.getByText('행사 · 홈커밍')).toBeTruthy()
  expect(c.getByText('D-4')).toBeTruthy()
  expect(c.getByText('11/6(목) 18:00 · 본부관 학술회의장')).toBeTruthy()
  expect(c.getByText('경영정보학부 학생회 · 1일 전')).toBeTruthy()
  expect(c.getByRole('button', { name: '참여하기 42' }).querySelector('svg circle')).toBeTruthy()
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
  expect(await screen.findByRole('button', { name: '경조사' })).toBeTruthy()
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
  expect(await screen.findByRole('button', { name: '경조사' })).toBeTruthy()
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
  // 전환 탭 → 크레딧 → 검색칸 → 칩 순서(v2 board).
  expect(screen.getByRole('tablist').nextElementSibling).toBe(box)
  expect(box.nextElementSibling!.contains(screen.getByRole('searchbox'))).toBe(true)
  expect(box.nextElementSibling!.nextElementSibling!.contains(screen.getByRole('group'))).toBe(true)
  await userEvent.click(screen.getByRole('tab', { name: 'Konnect Board' }))
  await waitFor(() => expect(screen.queryByRole('region', { name: /졸업 정보/ })).toBeNull())
})

test('전달합니다의 반응 이름: 결혼 축하해요, 부고 위로해요(회색 카드), 모임 참여하기', async () => {
  open(KONNECT)
  await userEvent.click(screen.getByRole('tab', { name: '전달합니다' }))
  await screen.findByRole('button', { name: '경조사' })
  expect(within(card('결혼합니다')).getByRole('button', { name: '축하해요 36' })).toBeTruthy()
  expect(within(card('부친상')).getByRole('button', { name: '위로해요 24' })).toBeTruthy()
  expect(card('부친상').className).toContain('mourn')
  expect(card('결혼합니다').className).not.toContain('mourn')
  expect(within(card('송년 모임')).getByRole('button', { name: '참여하기 12' })).toBeTruthy()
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

test('반응을 누르면 PUT(아이콘은 ✓), 다시 누르면 DELETE이고 숫자가 바로 바뀌며 취소 안내가 뜬다', async () => {
  const { calls } = open(KONNECT, (method) => json(method === 'PUT' ? { reactions: 43, reacted: true } : { reactions: 42, reacted: false }))
  const c = within(card('경영정보학부 홈커밍데이'))
  await userEvent.click(c.getByRole('button', { name: '참여하기 42' }))
  const on = c.getByRole('button', { name: '참여하기 43' })
  expect(on.getAttribute('aria-pressed')).toBe('true')
  expect(on.querySelector('svg path')?.getAttribute('d')).toBe(CHECK_D)
  expect(calls).toContain(`PUT /board/1/reaction?me_id=${ME.id}`)
  await userEvent.click(c.getByRole('button', { name: '참여하기 43' }))
  expect(c.getByRole('button', { name: '참여하기 42' }).getAttribute('aria-pressed')).toBe('false')
  expect(calls).toContain(`DELETE /board/1/reaction?me_id=${ME.id}`)
  await vi.waitFor(() => expect(toastText()).toBe('참여를 취소했어요'))
})

test('찜한 채용은 채운 별이고, 취소하면 찜을 취소했어요', async () => {
  open(KONNECT, (method) => json(method === 'PUT' ? { reactions: 9, reacted: true } : { reactions: 8, reacted: false }))
  const c = within(card('데이터 분석 계약직'))
  await userEvent.click(c.getByRole('button', { name: '찜하기 8' }))
  expect(c.getByRole('button', { name: '찜하기 9' }).querySelector('svg path')?.getAttribute('d')).toBe(STAR_D)
  await userEvent.click(c.getByRole('button', { name: '찜하기 9' }))
  await vi.waitFor(() => expect(toastText()).toBe('찜을 취소했어요'))
})

test('반응이 403 not_target이면 되돌리고 공통 토스트다', async () => {
  open(KONNECT, () => json({ detail: { code: 'not_target' } }, 403))
  const c = within(card('데이터 분석 계약직'))
  await userEvent.click(c.getByRole('button', { name: '찜하기 8' }))
  await vi.waitFor(() => expect(toastText()).toBe('요청을 처리하지 못했어요. 다시 시도해 주세요'))
  expect(c.getByRole('button', { name: '찜하기 8' }).getAttribute('aria-pressed')).toBe('false')
})

test('반응 숫자는 받은 값으로 맞춘다', async () => {
  open(KONNECT, () => json({ reactions: 50, reacted: true }))
  const c = within(card('경영정보학부 홈커밍데이'))
  await userEvent.click(c.getByRole('button', { name: '참여하기 42' }))
  expect(await c.findByRole('button', { name: '참여하기 50' })).toBeTruthy()
})

test('반응을 저장하지 못하면 되돌리고 저장 실패 토스트다', async () => {
  open(KONNECT, () => json({ detail: { code: 'post_not_found' } }, 404))
  const c = within(card('경영정보학부 홈커밍데이'))
  await userEvent.click(c.getByRole('button', { name: '참여하기 42' }))
  await vi.waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(c.getByRole('button', { name: '참여하기 42' }).getAttribute('aria-pressed')).toBe('false')
})

test('반응이 409 account_changed면 되돌리고 계정 토스트다', async () => {
  open(KONNECT, () => json({ detail: { code: 'account_changed' } }, 409))
  const c = within(card('경영정보학부 홈커밍데이'))
  await userEvent.click(c.getByRole('button', { name: '참여하기 42' }))
  await vi.waitFor(() => expect(toastText()).toBe('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요'))
  expect(c.getByRole('button', { name: '참여하기 42' })).toBeTruthy()
})

test('카드 위쪽을 누르면 글 상세 주소로 간다', async () => {
  const { router } = open(KONNECT)
  await userEvent.click(screen.getByRole('button', { name: '경영정보학부 홈커밍데이 자세히 보기' }))
  expect(router.state.location.pathname).toBe('/board/1')
})

// 검색칸(v2 board·boardListHtml): 제목·내용·올린 사람·종류·세부·태그에서 찾고, 칠 때마다 목록만 다시 그린다.
const box = () => screen.getByRole('searchbox', { name: '게시글 검색' })

test('두 탭 모두 전환 탭 아래에 검색칸이 있고 처음엔 지우기 버튼이 없다', async () => {
  open(KONNECT)
  expect(screen.getByRole('tablist').nextElementSibling!.contains(box())).toBe(true)
  expect(box().getAttribute('placeholder')).toBe('제목, 내용, 올린 사람으로 검색')
  expect(screen.queryByRole('button', { name: '검색어 지우기' })).toBeNull()
  await userEvent.click(screen.getByRole('tab', { name: '전달합니다' }))
  await screen.findByRole('button', { name: '경조사' })
  expect(box()).toBeTruthy()
})

test('제목·내용·올린 사람·종류·세부·태그에서 찾고 칠 때마다 목록이 바뀐다', async () => {
  open(KONNECT)
  await userEvent.type(box(), '홈커')
  expect(cards()).toHaveLength(1) // 제목(와 세부)
  expect(card('홈커밍데이')).toBeTruthy()
  await userEvent.clear(box())
  expect(cards()).toHaveLength(9)
  await userEvent.type(box(), '송○○') // 올린 사람
  expect(cards().map((c) => c.textContent)).toSatisfy((l: string[]) => l.length > 0 && l.every((t) => t.includes('송○○')))
  await userEvent.clear(box())
  await userEvent.type(box(), '인턴') // 세부·태그·제목
  expect(card('서비스 기획 인턴')).toBeTruthy()
  await userEvent.clear(box())
  await userEvent.type(box(), '졸업생') // 태그의 대상
  expect(cards().length).toBeGreaterThan(0)
  expect(cards().length).toBeLessThan(9)
  await userEvent.clear(box())
  await userEvent.type(box(), '경영정보학부 학생회') // 행사의 주최
  expect(cards()).toHaveLength(1)
})

test('종류 이름과 대소문자 없이도 찾고, 칩과 함께 걸린다', async () => {
  open(KONNECT)
  await userEvent.type(box(), '채용')
  expect(cards()).toHaveLength(4)
  await userEvent.click(chip('행사'))
  expect(screen.queryAllByRole('article')).toHaveLength(0)
  expect(screen.getByText("'채용'에 맞는 글이 없어요")).toBeTruthy()
  await userEvent.clear(box())
  await userEvent.type(box(), 'itis')
  expect(cards()).toHaveLength(1)
})

test('맞는 글이 없으면 검색어를 넣은 v2 문구이고 앞뒤 공백은 뺀다. 검색어가 공백뿐이면 거르지 않는다', async () => {
  open(KONNECT)
  await userEvent.type(box(), '  없는말  ')
  expect(screen.getByText("'없는말'에 맞는 글이 없어요")).toBeTruthy()
  await userEvent.clear(box())
  await userEvent.type(box(), '   ')
  expect(cards()).toHaveLength(9)
})

test('지우기 버튼은 검색어를 지우고 입력칸에 초점을 돌려 준다', async () => {
  open(KONNECT)
  await userEvent.type(box(), '홈커밍')
  await userEvent.click(screen.getByRole('button', { name: '검색어 지우기' }))
  expect((box() as HTMLInputElement).value).toBe('')
  expect(document.activeElement).toBe(box())
  expect(cards()).toHaveLength(9)
  expect(screen.queryByRole('button', { name: '검색어 지우기' })).toBeNull()
})

test('게시판을 바꿔도 검색어는 남고, 새 게시판의 글에서 찾는다', async () => {
  open(KONNECT)
  await userEvent.type(box(), '모임')
  await userEvent.click(screen.getByRole('tab', { name: '전달합니다' }))
  await screen.findByRole('button', { name: '경조사' })
  expect((box() as HTMLInputElement).value).toBe('모임')
  expect(cards().length).toBeGreaterThan(0)
  expect(cards().every((c) => c.textContent?.includes('모임'))).toBe(true)
})

test('목록 글이 없을 때(검색어 없음)의 문구는 그대로다', () => {
  open(empty as BoardList)
  expect(screen.getByText('아직 올라온 글이 없어요. 첫 글을 올려 보세요')).toBeTruthy()
})

// 시험 환경은 .css를 ?raw로 불러도 빈 글을 주므로 파일을 직접 읽는다(GradCredits.test.tsx와 같다).
test('글씨 크기: 졸업생 카드의 D-day는 재학생 카드(13px)와 같고, 크레딧 이름 17px 600·학회 13px #B5BCC6이다(v2)', () => {
  const css = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '../../styles/board.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
  expect(css).toContain('.bd-due{margin-left:auto;font-size:13px;font-weight:800;color:var(--urgent)}')
  expect(css).toContain('.bd-cr-track p{margin:0;padding:3px 0;font-size:17px;font-weight:600;letter-spacing:.02em}')
  expect(css).toContain('.bd-cr-track .bd-cr-soc{margin-top:16px;font-size:13px;font-weight:700;letter-spacing:.14em;color:#B5BCC6;text-transform:uppercase}')
  expect(css).not.toContain('.bd-lede')
})
