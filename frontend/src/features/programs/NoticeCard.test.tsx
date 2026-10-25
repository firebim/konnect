import { render as rtlRender, screen } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ProgramItem } from '../../api/types.ts'
import { NoticeCard } from './NoticeCard.tsx'

// 카드는 상세로 가는 링크라 라우터 안에서 그린다.
const render = (ui: ReactElement) => rtlRender(ui, { wrapper: MemoryRouter })

// 오늘은 한국 날짜 2026-10-26이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

const item = (o: Partial<ProgramItem> = {}): ProgramItem => ({
  id: 41230,
  title: '교내 근로장학생 추가 모집',
  dept: '학생지원팀',
  category: 'sch',
  summary: '학기 중 교내에서 일하고 장학금을 받아요',
  info: null,
  apply_start: '2026-10-20',
  apply_end: '2026-10-30T18:00',
  until_filled: false,
  posted_at: '2026-10-19',
  closed: false,
  views: 128,
  saved_count: 14,
  saved: false,
  notify: null,
  verdict: 'ok',
  reason: null,
  ...o,
})

const card = (c: HTMLElement) => c.querySelector('.pcard')!

// 정보 입력 필요와 확인 필요는 카드에서 '담당자 문의 필요' 하나다(DIFF-050). 지원 불가 카드만 회색이다(PLAN-859, 시안과-다른-것 91번).
test.each([
  ['ok', 'st-badge ok', '지원 가능', false],
  ['need_info', 'st-badge check', '?담당자 문의 필요', false],
  ['check', 'st-badge check', '?담당자 문의 필요', false],
  ['no', 'st-badge no', '지원 불가', true],
] as const)('verdict %s → %s "%s", 흐림 %s', (verdict, cls, text, off) => {
  const { container } = render(<NoticeCard item={item({ verdict })} showSaved={false} />)
  const badge = container.querySelector('.st-badge')!
  expect(badge.className).toBe(cls)
  expect(badge.textContent).toBe(text)
  expect(card(container).classList.contains('off')).toBe(off)
})

// 이유 줄이 있으면 지원 불가 알약만 다른 카드보다 한 줄 위로 올라가 보였다. 이유는 상세의 조건 칩에서 본다(10/26 사용자, 시안과-다른-것 91번)
test('지원 불가 카드에는 reason 줄이 없다', () => {
  const { container } = render(
    <NoticeCard item={item({ verdict: 'no', reason: '나의 학년 4학년 · 1~3학년 대상' })} showSaved={false} />,
  )
  expect(container.querySelector('.st-why')).toBeNull()
  expect(container.textContent).not.toContain('1~3학년 대상')
})

test('카드 누름 자리의 화면 읽기 설명은 지원 상태 줄이다', () => {
  render(<NoticeCard item={item({ verdict: 'no', reason: '1~3학년 대상' })} showSaved={false} />)
  expect(screen.getByRole('link', { name: /교내 근로장학생 추가 모집/, description: '지원 불가' })).toBeTruthy()
})

test('카테고리·D-day·제목·요약', () => {
  const { container } = render(<NoticeCard item={item()} showSaved={false} />)
  expect(screen.getByText('장학').className).toBe('cat-word cat-sch')
  expect(screen.getByText('D-4').className).toBe('dday')
  expect(screen.getByText('교내 근로장학생 추가 모집')).toBeTruthy()
  expect(container.querySelector('.row-sub')!.textContent).toBe('학기 중 교내에서 일하고 장학금을 받아요')
})

test('카테고리가 null이면 이름표 자리가 비고, 요약이 null이면 그 줄이 빈다(DIFF-262, DIFF-280)', () => {
  const { container } = render(<NoticeCard item={item({ category: null, summary: null })} showSaved={false} />)
  expect(container.querySelector('.cat-word')).toBeNull()
  expect(container.querySelector('.row-sub')!.textContent).toBe('')
})

test.each([
  ['마감 모름', { apply_end: null }, '마감 확인 필요'],
  ['마감 날짜 없이 채용 시까지', { apply_end: null, until_filled: true }, '채용 시 마감'],
  ['마감 지남(관심 탭)', { apply_end: '2026-10-15', closed: true, saved: true }, '지남'],
])('D-day 자리: %s → %s(DIFF-261, DIFF-275)', (_name, o, text) => {
  render(<NoticeCard item={item(o)} showSaved={false} />)
  expect(screen.getByText(text).className).toBe('dday')
})

test.each([
  [false, '조회 128명'],
  [true, '조회 128명, 담은 인원 14명'],
])('아래 줄: 관심 탭 %s → 화면 읽기 "%s"', (showSaved, name) => {
  render(<NoticeCard item={item()} showSaved={showSaved} />)
  expect(screen.getByRole('img', { name }).textContent).toBe(showSaved ? '128담은 인원 14' : '128')
})

test.each([
  [false, '교내 근로장학생 추가 모집 관심 프로그램에 담기', 'pc-star'],
  [true, '교내 근로장학생 추가 모집 담기 해제', 'pc-star on'],
])('별: 담음 %s → 이름 "%s"', (saved, name, cls) => {
  render(<NoticeCard item={item({ saved })} showSaved={false} />)
  const star = screen.getByRole('button', { name })
  expect(star.getAttribute('aria-pressed')).toBe(String(saved))
  expect(star.className).toBe(cls)
})

// 결정 2026-10-24-fewer-check-verdicts: 조건 없는 공지는 회색 '공지에 지원 조건 없음', 안내 공지는 지원 상태 줄이 없다.
test('verdict no_conds → 회색 "공지에 지원 조건 없음", 흐리지 않음', () => {
  const { container } = render(<NoticeCard item={item({ verdict: 'no_conds' })} showSaved={false} />)
  const badge = container.querySelector('.st-badge')!
  expect(badge.className).toBe('st-badge none')
  expect(badge.textContent).toBe('–공지에 지원 조건 없음')
  expect(card(container).classList.contains('off')).toBe(false)
})

test('verdict applies(조건을 모두 충족한 안내 공지) → 초록 "나에게 해당", 흐리지 않음', () => {
  const { container } = render(<NoticeCard item={item({ verdict: 'applies' })} showSaved={false} />)
  const badge = container.querySelector('.st-badge')!
  expect(badge.className).toBe('st-badge ok')
  expect(badge.textContent).toBe('나에게 해당')
  expect(card(container).classList.contains('off')).toBe(false)
})

test('verdict guide(안내 공지) → 지원 상태 줄이 없다', () => {
  const { container } = render(<NoticeCard item={item({ verdict: 'guide' })} showSaved={false} />)
  expect(container.querySelector('.pc-status, .st-badge')).toBeNull()
  expect(container.querySelector('.row-hit')!.hasAttribute('aria-describedby')).toBe(false)
  expect(card(container).classList.contains('off')).toBe(false)
})
