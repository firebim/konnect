import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, MemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ProgramItem } from '../../api/types.ts'
import { HomeRecommend } from './Recommend.tsx'

// 맞춤 추천 자리(front.md F14 ①, programs 3-1절). 오늘은 한국 날짜 2026-10-26이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

// 식별자 1부터 n개. 모두 교내활동·지원 가능이고 마감이 하루씩 늦다.
const items = (n: number, o: Partial<ProgramItem> = {}): ProgramItem[] =>
  Array.from({ length: n }, (_, i) => ({
    id: i + 1,
    title: `프로그램 ${i + 1}`,
    dept: '학생지원팀',
    category: 'club',
    summary: `요약 ${i + 1}`,
    info: `${i + 1}명 · 활동 인증서`,
    apply_start: null,
    apply_end: `2026-10-${28 + i}`,
    until_filled: false,
    posted_at: null,
    closed: false,
    views: 0,
    saved_count: 0,
    saved: false,
    notify: null,
    verdict: 'ok',
    reason: null,
    needs_original: false,
    original_blocked: false,
    ...o,
  }))

type Props = Parameters<typeof HomeRecommend>[0]
function open(props: Partial<Props> = {}) {
  const all: Props = { items: items(3), ready: true, query: '', interests: ['club'], purposes: [], ...props }
  const router = createMemoryRouter([
    { path: '/', element: <HomeRecommend {...all} /> },
    { path: '/programs/:id', element: <p>상세 화면</p> },
    { path: '/me', element: <p>마이페이지</p> },
  ])
  const view = render(<RouterProvider router={router} />)
  return { router, view }
}

const LOCK = '본인정보를 입력하면 추천 정보를 받을 수 있어요!'
const HINT = '관심 분야와 참여 목적을 고르면 맞는 프로그램을 추천해 드려요'

test('검색어가 있으면 자리를 통째로 숨긴다(본인정보 입력 전이어도)', () => {
  const { view } = open({ query: '장학', ready: false })
  expect(view.container.textContent).toBe('')
})

test('본인정보 입력 전이면 빗금 안내이고 누르면 /me로 간다', async () => {
  const { router } = open({ ready: false })
  expect(screen.queryByRole('heading', { name: '맞춤 추천' })).toBeNull()
  await userEvent.click(screen.getByRole('link', { name: LOCK }))
  expect(router.state.location.pathname).toBe('/me')
})

test('관심 분야와 참여 목적이 둘 다 비었으면 고르라는 카드다', () => {
  open({ interests: [], purposes: [] })
  expect(screen.getByRole('button', { name: HINT })).toBeTruthy()
  expect(screen.queryByRole('heading', { name: '맞춤 추천' })).toBeNull()
})

test('추천할 것이 없으면 제목·수정과 함께 숨는다', () => {
  const { view } = open({ interests: ['sch'] })
  expect(view.container.textContent).toBe('')
})

test("추천 카드는 이름표·D-day·제목·요약·인원·혜택·꼬리표를 보이고, 머리에 '맞춤 추천'과 '수정'이 있다", () => {
  open({ items: items(1), purposes: ['프로젝트 경험'] })
  expect(screen.getByRole('heading', { name: '맞춤 추천' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '수정' })).toBeTruthy()
  const link = screen.getByRole('link')
  expect(link.getAttribute('href')).toBe('/programs/1')
  expect(link.textContent).toBe('교내활동D-2프로그램 1요약 11명 · 활동 인증서#프로젝트경험 #관심분야 #지원가능 #마감2일전')
  expect(screen.getByRole('button', { name: '프로그램 1 관심 프로그램에 담기' })).toBeTruthy()
})

test('인원·혜택이 없으면 그 줄을 뺀다', () => {
  const { view } = open({ items: items(1, { info: null }) })
  expect(view.container.querySelectorAll('.rc-desc > *')).toHaveLength(1)
})

test('카드를 누르면 상세로 간다', async () => {
  const { router } = open()
  await userEvent.click(screen.getAllByRole('link')[0])
  expect(router.state.location.pathname).toBe('/programs/1')
})

test("하나면 화살표·점·장 번호가 없고, 둘 이상이면 '이전 추천'·'다음 추천'과 '1 / 3'이 있다", () => {
  const { view } = open({ items: items(1) })
  expect(screen.queryByRole('button', { name: '다음 추천' })).toBeNull()
  expect(view.container.querySelector('.rec-foot')).toBeNull()
  view.unmount()
  open()
  expect(screen.getByRole('button', { name: '이전 추천' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '다음 추천' })).toBeTruthy()
  expect(screen.getByText((_, el) => el?.className === 'rec-count' && el.textContent === '1 / 3')).toBeTruthy()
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

test('추천이 바뀌면(담음) 첫 장부터 보인다(DIFF-279)', () => {
  const home = (list: ProgramItem[]) => (
    <MemoryRouter>
      <HomeRecommend items={list} ready query="" interests={['club']} purposes={[]} />
    </MemoryRouter>
  )
  const view = render(home(items(4)))
  swipe(1)
  expect(count()).toBe('2 / 3')
  // 머리는 그대로라 F41의 기준 창을 닫으면 초점이 '수정'으로 돌아갈 수 있다.
  const edit = screen.getByRole('button', { name: '수정' })
  view.rerender(home(items(4).map((p) => (p.id === 1 ? { ...p, saved: true } : p))))
  expect(count()).toBe('1 / 3')
  expect((document.querySelector('.rec-strip') as HTMLElement).scrollLeft).toBe(0)
  expect(screen.getByRole('button', { name: '수정' })).toBe(edit)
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

test("'다음 추천'·'이전 추천'은 이웃 장으로 미끄러지고, 움직임 줄이기면 바로 옮긴다", () => {
  carousel()
  fireEvent.click(screen.getByRole('button', { name: '다음 추천' }))
  expect(scrollTo).toHaveBeenLastCalledWith({ left: 300, behavior: 'smooth' })
  expect(count()).toBe('2 / 3')
  expect(dot()).toBe(1)
  media('(prefers-reduced-motion: reduce)')
  fireEvent.click(screen.getByRole('button', { name: '이전 추천' }))
  expect(scrollTo).toHaveBeenLastCalledWith({ left: 0, behavior: 'auto' })
  expect(count()).toBe('1 / 3')
})

test('끝에서 처음(처음에서 끝)으로는 0.45초 흐려졌다가 그 장이 나타난다', async () => {
  carousel()
  fireEvent.click(screen.getByRole('button', { name: '이전 추천' }))
  expect(strip().classList).toContain('out')
  expect(count()).toBe('1 / 3')
  await wait(450)
  expect(strip().classList).not.toContain('out')
  expect(strip().scrollLeft).toBe(600)
  expect(count()).toBe('3 / 3')
  fireEvent.click(screen.getByRole('button', { name: '다음 추천' }))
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
test('카드를 누르면 그 뒤로는 저절로 넘기지 않고, 담아서 추천이 바뀌어도 그대로다', async () => {
  vi.useFakeTimers({ now: new Date('2026-10-26T12:00:00+09:00') })
  const home = (list: ProgramItem[]) => (
    <MemoryRouter>
      <HomeRecommend items={list} ready query="" interests={['club']} purposes={[]} />
    </MemoryRouter>
  )
  const view = render(home(items(4)))
  fireEvent.click(strip())
  await wait(30000)
  expect(count()).toBe('1 / 3')
  view.rerender(home(items(4).map((p) => (p.id === 1 ? { ...p, saved: true } : p))))
  await wait(30000)
  expect(strip().classList).not.toContain('out')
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
  fireEvent.click(screen.getByRole('button', { name: '다음 추천' }))
  await wait(30000)
  expect(count()).toBe('2 / 3')
})

test('흐려지는 중에 화살표를 누르면 예약한 장으로 가지 않고 누른 쪽으로 가며, 그 장 번호는 읽는다', async () => {
  carousel()
  swipe(1)
  await wait(10000)
  expect(strip().classList).toContain('out')
  expect(live()).toBe('off')
  fireEvent.click(screen.getByRole('button', { name: '이전 추천' }))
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
