import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, MemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { BoardPost } from '../../api/types.ts'
import { pickOption } from '../../components/selectTestUtils.ts'
import { Toaster } from '../../components/Toast.tsx'
import { CAT_NAME } from '../community/Board.tsx'
import { BoardPicks, FavBoard, type PickCat } from './BoardPicks.tsx'

// 재학생 홈 맨 위 'Konnect Board' 슬라이드(front.md F80·F92, v2-1106 3-5절·11-5절, 시안 v2 boardRecCard·REC_CATS·home).
// 오늘은 한국 날짜 2026-10-26이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
  localStorage.clear()
})
afterEach(() => {
  vi.useRealTimers()
})

const AUTHOR = { id: 2048, name: '송○○', role: 'alumni', department: '경영정보학부', adm_year: 2012, photo_url: null } as const
const EVENT: BoardPost = {
  id: 1, cat: 'event', sub: '홈커밍', target: null, title: '경영정보학부 홈커밍데이', schedule: '11/6(목) 18:00 · 본부관 학술회의장',
  due: '2026-10-28', host: '경영정보학부 학생회', author: null, body: '홈커밍데이예요', created_at: '2026-10-25T10:00:00+09:00',
  reactions: 42, reacted: false, mine: false, request: null,
}
const JOB: BoardPost = {
  ...EVENT, id: 6, cat: 'job', sub: '인턴', target: 'student', title: '[핀테크 스타트업] 서비스 기획 인턴 1명', schedule: '11/15(토) 마감',
  due: null, host: null, author: AUTHOR, reactions: 14,
}
// 행사·채용을 번갈아 세 장
const THREE = [EVENT, JOB, { ...EVENT, id: 2, title: 'ITIS 현직자 특강', due: null }]

// cat: 고른 종류, onCat: 종류를 고르면 알린다, meId: 책갈피를 두는 사람 번호
function open(items: BoardPost[] = THREE, query = '', { cat = 'all' as PickCat, onCat = vi.fn(), meId = 1024 } = {}) {
  const router = createMemoryRouter([
    { path: '/', element: <BoardPicks items={items} query={query} cat={cat} onCat={onCat} meId={meId} /> },
    { path: '/board/:id', element: <p>글 상세</p> },
  ])
  const view = render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { router, view }
}
const slide = () => document.querySelector('.rec')

test('검색어가 있거나 글이 없으면 자리를 통째로 숨긴다', () => {
  const { view } = open(THREE, '장학')
  expect(slide()).toBeNull()
  view.unmount()
  open([])
  expect(slide()).toBeNull()
})

test("머리는 'Konnect Board'이고 맞춤 추천의 '수정'이 없다", () => {
  open()
  expect(screen.getByRole('region', { name: 'Konnect Board' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: '수정' })).toBeNull()
  expect(screen.queryByText('맞춤 추천')).toBeNull()
})

test('행사 카드는 종류 알약·D-day, 제목, 선, 일시·주최, #선후배행사 #○명참여 #세부 알약이고 카테고리 색을 따로 칠하지 않는다', () => {
  const { view } = open([EVENT])
  const link = screen.getByRole('link', { name: '경영정보학부 홈커밍데이 자세히 보기' })
  expect(link.getAttribute('href')).toBe('/board/1')
  expect(link.textContent).toBe('행사 · 홈커밍D-2경영정보학부 홈커밍데이11/6(목) 18:00 · 본부관 학술회의장경영정보학부 학생회#선후배행사#42명참여#홈커밍')
  expect(view.container.querySelector('.rc')!.getAttribute('style')).toBeNull()
  expect(view.container.querySelector('.rc-chip svg')).toBeTruthy()
  expect(view.container.querySelector('.rc-line')).toBeTruthy()
  expect([...view.container.querySelectorAll('.rc-hash span')].map((t) => t.textContent)).toEqual(['#선후배행사', '#42명참여', '#홈커밍'])
  // 한 장이면 카드 안 장 번호가 없다
  expect(view.container.querySelector('.rc-count')).toBeNull()
})

test('채용 카드는 종류 알약(D-day 없음), 제목, 마감·올린 사람, #동문채용 #세부 #대상○○ 알약이다', () => {
  const { view } = open([JOB])
  expect(screen.getByRole('link').textContent).toBe('채용 · 인턴[핀테크 스타트업] 서비스 기획 인턴 1명11/15(토) 마감송○○ · 12학번 졸업#동문채용#인턴#대상재학생')
  expect(view.container.querySelector('.rc-dday')).toBeNull()
})

test.each([
  ['2026-10-26', '오늘 마감', true],
  ['2026-10-29', 'D-3', true],
  ['2026-10-30', 'D-4', false],
])('D-day 알약: 마감 %s이면 %s이고 3일 이하는 강조한다(%s)', (due, text, soon) => {
  const { view } = open([{ ...EVENT, due }])
  const d = view.container.querySelector('.rc-dday')!
  expect(d.textContent).toBe(text)
  expect(d.classList.contains('soon')).toBe(soon)
})

test('마감이 지난 글은 D-day 알약이 없다', () => {
  const { view } = open([{ ...EVENT, due: '2026-10-25' }])
  expect(view.container.querySelector('.rc-dday')).toBeNull()
})

test('카드를 누르면 그 글의 상세로 간다', async () => {
  const { router } = open()
  await userEvent.click(screen.getAllByRole('link')[1])
  expect(router.state.location.pathname).toBe('/board/6')
})

test("하나면 화살표·점·장 번호가 없고, 둘 이상이면 '이전 글'·'다음 글'과 카드마다 오른쪽 아래 'i / 3'이 있다", () => {
  const { view } = open([EVENT])
  expect(screen.queryByRole('button', { name: '다음 글' })).toBeNull()
  expect(view.container.querySelector('.rec-foot')).toBeNull()
  view.unmount()
  open()
  expect(screen.getByRole('button', { name: '이전 글' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '다음 글' })).toBeTruthy()
  const counts = [...document.querySelectorAll('.rc-count')]
  expect(counts.map((c) => c.textContent)).toEqual(['1 / 3', '2 / 3', '3 / 3'])
  expect(counts.every((c) => c.getAttribute('aria-hidden') === 'true')).toBe(true)
  // 화면 읽기는 아래 줄의 숨긴 장 번호로 읽는다
  const live = document.querySelector('.rec-count')!
  expect(live.classList).toContain('sr-only')
  expect(live.textContent).toBe('1 / 3')
})

// 종류 고르기(v2 REC_CATS, rec-pick)
test("제목 옆 '보드 고르기'는 전체 보드·행사·채용·선후배 모임이고, 고르면 그 종류를 알린다", async () => {
  const onCat = vi.fn()
  open(THREE, '', { onCat })
  const pick = screen.getByRole('combobox', { name: '보드 고르기, 전체 보드' })
  expect(pick.textContent).toBe('전체 보드')
  await pickOption(userEvent, pick, '행사')
  expect(onCat).toHaveBeenCalledWith('event')
  await pickOption(userEvent, pick, '채용')
  expect(onCat).toHaveBeenLastCalledWith('job')
  await pickOption(userEvent, pick, '선후배 모임')
  expect(onCat).toHaveBeenLastCalledWith('mixer')
})

test('선후배 모임 카드: 종류 알약, 일시·올린 사람, #선후배모임 #○명참여 #학회회원, 누구나면 #누구나', () => {
  const M: BoardPost = { ...JOB, id: 41, cat: 'mixer', sub: 'ITIS', target: null, title: 'ITIS 모임', reactions: 6 }
  open([M, { ...M, id: 42, sub: '누구나', title: '커피챗', reactions: 9 }])
  const hash = (name: string) => [...screen.getByRole('link', { name: `${name} 자세히 보기` }).querySelectorAll('.rc-hash span')].map((s) => s.textContent)
  expect(screen.getByRole('link', { name: 'ITIS 모임 자세히 보기' }).querySelector('.rc-chip')!.textContent).toBe('선후배 모임 · ITIS')
  expect(hash('ITIS 모임')).toEqual(['#선후배모임', '#6명참여', '#ITIS회원'])
  expect(hash('커피챗')).toEqual(['#선후배모임', '#9명참여', '#누구나'])
})

test('고른 종류가 칸에 보인다', () => {
  open([JOB], '', { cat: 'job' })
  expect(screen.getByRole('combobox', { name: '보드 고르기, 채용' }).textContent).toBe('채용')
})

// 책갈피(v2 recSaved, v2-1106 11-5절): 이 기기에만 사람마다 둔다.
test("책갈피를 누르면 '글을 저장했어요', 다시 누르면 '저장을 취소했어요'이고 localStorage에만 둔다", async () => {
  vi.stubGlobal('fetch', vi.fn())
  open()
  const save = screen.getByRole('button', { name: '경영정보학부 홈커밍데이 저장' })
  expect(save.getAttribute('aria-pressed')).toBe('false')
  await userEvent.click(save)
  expect(save.getAttribute('aria-pressed')).toBe('true')
  expect(save.getAttribute('aria-label')).toBe('경영정보학부 홈커밍데이 저장 취소')
  await vi.waitFor(() => expect(screen.getByRole('status').textContent).toBe('글을 저장했어요'))
  expect(JSON.parse(localStorage.getItem('konnect:rec-saved:1024')!)).toEqual([1])
  await userEvent.click(save)
  expect(save.getAttribute('aria-pressed')).toBe('false')
  await vi.waitFor(() => expect(screen.getByRole('status').textContent).toBe('저장을 취소했어요'))
  expect(JSON.parse(localStorage.getItem('konnect:rec-saved:1024')!)).toEqual([])
  expect(fetch).not.toHaveBeenCalled()
})

test('저장한 책갈피는 다시 열어도 채워져 있고, 다른 사람 번호에는 보이지 않는다', () => {
  localStorage.setItem('konnect:rec-saved:1024', JSON.stringify([6]))
  const { view } = open()
  expect(screen.getByRole('button', { name: '[핀테크 스타트업] 서비스 기획 인턴 1명 저장 취소' }).getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByRole('button', { name: '경영정보학부 홈커밍데이 저장' }).getAttribute('aria-pressed')).toBe('false')
  view.unmount()
  open(THREE, '', { meId: 7 })
  expect(screen.getByRole('button', { name: '[핀테크 스타트업] 서비스 기획 인턴 1명 저장' }).getAttribute('aria-pressed')).toBe('false')
})

// 1차 리뷰(F92): 다시 그리지 않고 사람 번호만 바뀌어도 앞 사람의 책갈피를 보이거나 옮겨 적지 않는다.
test('같은 화면에서 사람 번호가 바뀌면 그 사람의 책갈피를 읽고, 누르면 그 사람 칸에만 적는다', async () => {
  localStorage.setItem('konnect:rec-saved:1024', JSON.stringify([6]))
  const picks = (meId: number) => (
    <MemoryRouter>
      <BoardPicks items={THREE} query="" cat="all" onCat={() => {}} meId={meId} />
    </MemoryRouter>
  )
  const view = render(picks(1024))
  expect(screen.getAllByRole('button', { pressed: true })).toHaveLength(1)
  view.rerender(picks(7))
  expect(screen.queryAllByRole('button', { pressed: true })).toHaveLength(0)
  await userEvent.click(screen.getByRole('button', { name: '경영정보학부 홈커밍데이 저장' }))
  expect(JSON.parse(localStorage.getItem('konnect:rec-saved:7')!)).toEqual([1])
  expect(JSON.parse(localStorage.getItem('konnect:rec-saved:1024')!)).toEqual([6])
})

test('localStorage가 망가졌으면 빈 책갈피로 시작한다', () => {
  localStorage.setItem('konnect:rec-saved:1024', '{망가짐')
  open()
  expect(screen.queryAllByRole('button', { pressed: true })).toHaveLength(0)
})

const count = () => document.querySelector('.rec-count')?.textContent
const dot = () => [...document.querySelectorAll('.rec-dots span')].findIndex((d) => d.className === 'on')
// 카드 줄을 i번째 장까지 민다. jsdom은 배치를 하지 않아 카드 위치를 300px 간격으로 정해 준다.
function swipe(to: number) {
  const strip = document.querySelector('.rec-strip') as HTMLElement
  for (const [i, c] of [...strip.children].entries()) Object.defineProperty(c, 'offsetLeft', { value: i * 300 })
  strip.scrollLeft = to * 300
  fireEvent.scroll(strip)
}

test('손으로 밀면 붙은 장을 따라 점과 장 번호가 바뀐다', () => {
  open()
  swipe(2)
  expect(count()).toBe('3 / 3')
  expect(dot()).toBe(2)
})

// 넘기기(front.md F14 ②). 시계를 모두 가짜로 바꿔 10초·0.45초·0.7초를 센다.
// jsdom에는 요소의 scrollTo와 matchMedia가 없어 브라우저처럼 만들어 둔다.
const scrollTo = vi.fn(function (this: HTMLElement, o: ScrollToOptions) {
  this.scrollLeft = o.left ?? 0
  fireEvent.scroll(this)
})
const media = (...on: string[]) => vi.stubGlobal('matchMedia', (q: string) => ({ matches: on.includes(q) }))
function carousel() {
  vi.useFakeTimers({ now: new Date('2026-10-26T12:00:00+09:00') })
  HTMLElement.prototype.scrollTo = scrollTo as never
  open()
  swipe(0)
}
afterEach(() => {
  vi.unstubAllGlobals()
  scrollTo.mockClear()
})
const strip = () => document.querySelector('.rec-strip') as HTMLElement
const live = () => document.querySelector('.rec-count')?.getAttribute('aria-live')
const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms))

test("'다음 글'·'이전 글'은 이웃 장으로 미끄러지고, 움직임 줄이기면 바로 옮긴다", () => {
  carousel()
  fireEvent.click(screen.getByRole('button', { name: '다음 글' }))
  expect(scrollTo).toHaveBeenLastCalledWith({ left: 300, behavior: 'smooth' })
  expect(count()).toBe('2 / 3')
  expect(dot()).toBe(1)
  media('(prefers-reduced-motion: reduce)')
  fireEvent.click(screen.getByRole('button', { name: '이전 글' }))
  expect(scrollTo).toHaveBeenLastCalledWith({ left: 0, behavior: 'auto' })
  expect(count()).toBe('1 / 3')
})

test('끝에서 처음(처음에서 끝)으로는 0.45초 흐려졌다가 그 장이 나타난다', async () => {
  carousel()
  fireEvent.click(screen.getByRole('button', { name: '이전 글' }))
  expect(strip().classList).toContain('out')
  expect(count()).toBe('1 / 3')
  await wait(450)
  expect(strip().classList).not.toContain('out')
  expect(strip().scrollLeft).toBe(600)
  expect(count()).toBe('3 / 3')
  fireEvent.click(screen.getByRole('button', { name: '다음 글' }))
  await wait(450)
  expect(strip().scrollLeft).toBe(0)
  expect(count()).toBe('1 / 3')
  expect(scrollTo).not.toHaveBeenCalled()
})

test('10초 만지지 않으면 흐려졌다 다음 장이고, 마지막 다음은 첫 장이다. 저절로 넘기는 동안은 장 번호를 읽지 않는다', async () => {
  carousel()
  expect(live()).toBe('polite')
  await wait(9500)
  expect(strip().classList).not.toContain('out')
  await wait(500)
  expect(strip().classList).toContain('out')
  expect(live()).toBe('off')
  await wait(450)
  expect(count()).toBe('2 / 3')
  expect(live()).toBe('off')
  await wait(700)
  expect(live()).toBe('polite')
  swipe(2)
  await wait(11000)
  expect(count()).toBe('1 / 3')
})

// 시안과-다른-것 77번: 화면을 누르기만 하는 사람도 멈출 수 있게 한다.
test('카드 줄을 누르면 그 뒤로는 저절로 넘기지 않는다', async () => {
  carousel()
  fireEvent.click(strip())
  await wait(30000)
  expect(count()).toBe('1 / 3')
})

test('손가락을 댄 채 카드 줄을 옆으로 밀면 그 뒤로는 저절로 넘기지 않는다', async () => {
  carousel()
  fireEvent.touchStart(strip())
  swipe(1)
  fireEvent.touchEnd(strip())
  await wait(30000)
  expect(count()).toBe('2 / 3')
})

// PC 마우스로 끌어 넘기는 것도 손가락으로 민 것과 같다(10/26 QA). jsdom에는 포인터 잡기가 없어 손으로 둔다.
test('마우스로 카드 줄을 끌어 넘기면 그 뒤로는 저절로 넘기지 않는다', async () => {
  carousel()
  // 카드 3장(300px 간격)이 한 장 폭(300px) 줄에 있다.
  Object.defineProperty(strip(), 'scrollWidth', { value: 900 })
  Object.defineProperty(strip(), 'clientWidth', { value: 300 })
  strip().setPointerCapture = vi.fn()
  const mouse = { pointerType: 'mouse', pointerId: 1, button: 0, buttons: 1 }
  fireEvent.pointerDown(strip(), { ...mouse, clientX: 400 })
  fireEvent.pointerMove(strip(), { ...mouse, clientX: 100 })
  fireEvent.scroll(strip())
  fireEvent.pointerUp(strip(), { ...mouse, clientX: 100 })
  expect(scrollTo).toHaveBeenLastCalledWith({ left: 300, behavior: 'smooth' })
  expect(count()).toBe('2 / 3')
  await wait(30000)
  expect(count()).toBe('2 / 3')
})

test('카드에 손가락을 대고 페이지를 세로로 내리기만 하면 멈추지 않는다', async () => {
  carousel()
  fireEvent.pointerDown(strip(), { pointerType: 'touch' })
  fireEvent.touchStart(strip())
  fireEvent.pointerCancel(strip(), { pointerType: 'touch' })
  fireEvent.touchEnd(strip())
  await wait(10500)
  expect(count()).toBe('2 / 3')
})

test('휠·트랙패드로 밀면 멈추지 않고 다시 10초를 센다', async () => {
  carousel()
  await wait(8000)
  swipe(1)
  await wait(8000)
  expect(strip().classList).not.toContain('out')
  expect(count()).toBe('2 / 3')
  await wait(2200)
  expect(strip().classList).toContain('out')
})

test('화살표를 누르면 그 뒤로는 저절로 넘기지 않는다', async () => {
  carousel()
  fireEvent.click(screen.getByRole('button', { name: '다음 글' }))
  await wait(30000)
  expect(count()).toBe('2 / 3')
})

test('흐려지는 중에 화살표를 누르면 예약한 장으로 가지 않고 누른 쪽으로 가며, 그 장 번호는 읽는다', async () => {
  carousel()
  swipe(1)
  await wait(10000)
  expect(strip().classList).toContain('out')
  expect(live()).toBe('off')
  fireEvent.click(screen.getByRole('button', { name: '이전 글' }))
  expect(strip().classList).not.toContain('out')
  expect(live()).toBe('polite')
  expect(count()).toBe('1 / 3')
  await wait(1000)
  expect(count()).toBe('1 / 3')
  expect(strip().scrollLeft).toBe(0)
})

test('마우스가 있는 기기에서 마우스가 카드 위에 있거나, 키보드 초점이 그 안에 있거나, 움직임 줄이기면 저절로 넘기지 않는다', async () => {
  carousel()
  const stage = document.querySelector('.rec-stage') as HTMLElement
  // 화면을 누르는 기기는 손가락을 뗀 뒤에도 :hover가 남으므로 보지 않는다.
  fireEvent.mouseOver(stage)
  await wait(10500)
  expect(count()).toBe('2 / 3')
  media('(hover: hover)')
  fireEvent.mouseOver(stage)
  await wait(20000)
  expect(count()).toBe('2 / 3')
  fireEvent.mouseOut(stage)
  // 키보드로 옮긴 초점이어야 :focus-visible이 맞는다(jsdom도 직전 입력을 본다).
  fireEvent.keyDown(document.body, { key: 'Tab' })
  screen.getAllByRole('link')[1].focus()
  await wait(20000)
  expect(count()).toBe('2 / 3')
  ;(document.activeElement as HTMLElement).blur()
  media('(prefers-reduced-motion: reduce)')
  await wait(20000)
  expect(count()).toBe('2 / 3')
  vi.unstubAllGlobals()
  await wait(10500)
  expect(count()).toBe('3 / 3')
})

// 1차 리뷰(F80): 흐려지기 시작한 뒤(0.45초 안)에 사람이 손을 대면 예약한 장으로 옮기지 않는다.
test('흐려지는 중에 키보드 초점이 카드로 오면 예약한 장으로 옮기지 않아 그 카드가 밀려나지 않는다', async () => {
  carousel()
  await wait(10000)
  expect(strip().classList).toContain('out')
  fireEvent.keyDown(document.body, { key: 'Tab' })
  screen.getAllByRole('link')[0].focus()
  await wait(1000)
  expect(strip().classList).not.toContain('out')
  expect(strip().scrollLeft).toBe(0)
  expect(count()).toBe('1 / 3')
})

test('흐려지는 중에 휠로 다른 장까지 밀면 예약한 장으로 되돌리지 않는다', async () => {
  carousel()
  await wait(10000)
  expect(strip().classList).toContain('out')
  swipe(2)
  await wait(1000)
  expect(strip().classList).not.toContain('out')
  expect(strip().scrollLeft).toBe(600)
  expect(count()).toBe('3 / 3')
})

test('화살표로 미끄러지는 중에 휠로 밀면 그 뒤로는 밀린 장을 따라간다', () => {
  carousel()
  // 미끄러지는 중이라 아직 도착하지 않았다
  scrollTo.mockImplementationOnce(() => {})
  fireEvent.click(screen.getByRole('button', { name: '다음 글' }))
  expect(count()).toBe('2 / 3')
  fireEvent.wheel(strip())
  swipe(2)
  expect(count()).toBe('3 / 3')
})

// 홈 ★관심 탭 맨 위 '저장한 Board 글'(시안 v2 favBoardHtml, v2-1106 12-5절). 슬라이드 책갈피와 같은 저장이고 글은 번호로 다시 받는다.
function serveSaved(posts: Record<number, BoardPost | number>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = input.replace(/^.*\/api/, '')
      calls.push(url)
      const got = posts[Number(url.split('/').pop())]
      return typeof got === 'number'
        ? new Response(JSON.stringify({ code: 'post_not_found' }), { status: got, headers: { 'Content-Type': 'application/json' } })
        : Response.json(got)
    }),
  )
  return calls
}
const openFav = (meId = 1024) =>
  render(
    <>
      <RouterProvider
        router={createMemoryRouter(
          [
            { path: '/', element: (<><BoardPicks items={THREE} query="" cat="all" onCat={() => {}} meId={meId} /><FavBoard meId={meId} /></>) },
            { path: '/board/:id', element: <p>글 상세</p> },
          ],
          { initialEntries: ['/'] },
        )}
      />
      <Toaster />
    </>,
  )
const favBox = () => screen.findByRole('region', { name: '저장한 Board 글' })

test('저장한 글을 늦게 올린 것부터 종류·제목·일시로 보이고, 숫자는 보이는 글 수다', async () => {
  const [a, b] = THREE
  localStorage.setItem('konnect:rec-saved:1024', JSON.stringify([a.id, b.id, 999]))
  const older = { ...a, created_at: '2026-10-01T10:00:00+09:00' }
  const newer = { ...b, created_at: '2026-10-20T10:00:00+09:00', schedule: null }
  const calls = serveSaved({ [a.id]: older, [b.id]: newer, 999: 404 })
  openFav()
  const box = await favBox()
  await waitFor(() => expect(within(box).getAllByRole('listitem')).toHaveLength(2))
  expect(calls.sort()).toEqual([`/board/${a.id}`, `/board/${b.id}`, '/board/999'].sort())
  expect(within(box).getByRole('heading').textContent).toBe('저장한 Board 글2')
  const rows = within(box).getAllByRole('listitem')
  expect(rows[0].textContent).toContain(newer.title)
  expect(rows[1].textContent).toContain(older.title)
  expect(rows[1].textContent).toContain(`${CAT_NAME[older.cat]} · ${older.sub}`)
  expect(rows[1].textContent).toContain(older.schedule!)
  expect(rows[0].querySelector('small')).toBeNull() // 일시가 없으면 그 줄이 없다
})

test('줄을 누르면 글 상세로 간다', async () => {
  localStorage.setItem('konnect:rec-saved:1024', JSON.stringify([THREE[0].id]))
  serveSaved({ [THREE[0].id]: THREE[0] })
  openFav()
  const box = await favBox()
  await userEvent.click(within(box).getByRole('link', { name: new RegExp(THREE[0].title.replace(/[[\]]/g, '.')) }))
  expect(await screen.findByText('글 상세')).toBeTruthy()
})

test('저장 칸의 책갈피로 취소하면 칸에서 빠지고 슬라이드 책갈피도 꺼진다. 슬라이드에서 저장하면 칸에 든다', async () => {
  const [a, b] = THREE
  localStorage.setItem('konnect:rec-saved:1024', JSON.stringify([a.id]))
  serveSaved({ [a.id]: a, [b.id]: b })
  openFav()
  const box = await favBox()
  const inBox = (name: string) => within(box).getByRole('button', { name: `${name} 저장 취소` })
  await waitFor(() => expect(inBox(a.title).getAttribute('aria-pressed')).toBe('true'))
  const slides = document.querySelector<HTMLElement>('.rec')!
  await userEvent.click(inBox(a.title))
  expect(screen.getByRole('status').textContent).toBe('저장을 취소했어요')
  expect(screen.queryByRole('region', { name: '저장한 Board 글' })).toBeNull()
  expect(within(slides).getByRole('button', { name: `${a.title} 저장` }).getAttribute('aria-pressed')).toBe('false')
  expect(JSON.parse(localStorage.getItem('konnect:rec-saved:1024')!)).toEqual([])
  await userEvent.click(within(slides).getByRole('button', { name: `${b.title} 저장` }))
  expect(within(await favBox()).getByText(b.title)).toBeTruthy()
})

test('저장한 글이 없거나 받지 못하면 칸이 없다', async () => {
  const calls = serveSaved({ 5: 500 })
  const { unmount } = openFav()
  await new Promise((r) => setTimeout(r, 0))
  expect(calls).toEqual([])
  expect(screen.queryByRole('region', { name: '저장한 Board 글' })).toBeNull()
  unmount()
  localStorage.setItem('konnect:rec-saved:1024', JSON.stringify([5]))
  openFav()
  await waitFor(() => expect(calls).toEqual(['/board/5']))
  await new Promise((r) => setTimeout(r, 0))
  expect(screen.queryByRole('region', { name: '저장한 Board 글' })).toBeNull()
})

test('저장 칸에서 취소하면 초점이 다음 글의 책갈피로 간다(마지막 줄이면 앞 줄)', async () => {
  const [a, b] = THREE
  localStorage.setItem('konnect:rec-saved:1024', JSON.stringify([a.id, b.id]))
  serveSaved({ [a.id]: { ...a, created_at: '2026-10-20T10:00:00+09:00' }, [b.id]: { ...b, created_at: '2026-10-01T10:00:00+09:00' } })
  openFav()
  const box = await favBox()
  await waitFor(() => expect(within(box).getAllByRole('listitem')).toHaveLength(2))
  await userEvent.click(within(box).getByRole('button', { name: `${a.title} 저장 취소` }))
  expect(document.activeElement).toBe(within(box).getByRole('button', { name: `${b.title} 저장 취소` }))
})
