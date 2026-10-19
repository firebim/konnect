import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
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
    posted_at: null,
    closed: false,
    views: 0,
    saved_count: 0,
    saved: false,
    notify: null,
    verdict: 'ok',
    reason: null,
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
