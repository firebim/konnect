import { act, render as rtlRender, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ProgramItem } from '../../api/types.ts'
import notices from '../../mocks/notices.json'
import lockedNotices from '../../mocks/notices-locked.json'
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
  needs_original: false,
  original_blocked: false,
  check_conds: [],
  ...o,
})

const card = (c: HTMLElement) => c.querySelector('.pcard')!

// 결정 2026-10-26-card-verdict-wording: 카드와 상세가 같은 말을 쓰고, 기호는 지원 가능의 ✓만 둔다.
// 지원 불가 카드만 회색이다(PLAN-859, 시안과-다른-것 91번).
// 정보 입력 필요는 파랑(정보만 넣으면 풀린다), 담당자 문의·원문 확인 필요는 주황(학생이 직접 알아본다)(10/26 사용자, 시안과-다른-것 99번)
test.each([
  ['ok', false, 'st-badge ok', '지원 가능', false],
  ['need_info', false, 'st-badge info', '정보 입력 필요', false],
  ['check', false, 'st-badge check', '담당자 문의 필요', false],
  ['check', true, 'st-badge check', '원문 확인 필요', false],
  ['no_conds', false, 'st-badge check', '원문 확인 필요', false],
  ['no', false, 'st-badge no', '지원 불가', true],
  ['applies', false, 'st-badge ok', '나에게 해당', false],
] as const)('verdict %s(원문 못 읽음 %s) → %s "%s", 흐림 %s', (verdict, original, cls, text, off) => {
  const { container } = render(<NoticeCard item={item({ verdict, needs_original: original })} showSaved={false} />)
  const badge = container.querySelector('.st-badge')!
  expect(badge.className).toBe(cls)
  expect(badge.textContent).toBe(text)
  expect(badge.querySelector('svg, i') !== null).toBe(verdict === 'ok')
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

// 결정 2026-10-24-fewer-check-verdicts: 안내 공지는 지원 상태 줄이 없다.
test('verdict guide(안내 공지) → 지원 상태 줄이 없다', () => {
  const { container } = render(<NoticeCard item={item({ verdict: 'guide' })} showSaved={false} />)
  expect(container.querySelector('.pc-status, .st-badge')).toBeNull()
  expect(container.querySelector('.row-hit')!.hasAttribute('aria-describedby')).toBe(false)
  expect(card(container).classList.contains('off')).toBe(false)
})

// 담당자 문의 필요 알약의 이유 말풍선(시안 v2 checkBadge·checkWhy, F92B). 서버가 check_conds로 준 조건 이름을 셋까지 보인다.
// 눌러도 Tab으로 와도 열리도록 알약이 초점을 받고(tabindex 0), 말풍선은 알약의 설명(aria-describedby)이다
test('담당자 문의 필요 알약에 조건 이름을 보이는 말풍선이 붙는다', () => {
  const { container } = render(
    <NoticeCard item={item({ verdict: 'check', check_conds: ['경영정보 교과목 이수', '학과장 추천'] })} showSaved={false} />,
  )
  const badge = container.querySelector('.st-badge')!
  expect(badge.className).toBe('st-badge check has-tip')
  expect(badge.getAttribute('tabindex')).toBe('0')
  const tip = screen.getByRole('tooltip', { hidden: true })
  expect(badge.getAttribute('aria-describedby')).toBe(tip.id)
  expect(tip.className).toBe('st-tip')
  expect(tip.textContent).toBe('경영정보 교과목 이수 · 학과장 추천 조건은 내 정보로 판단할 수 없어요. 담당자에게 확인해 보세요')
})

// 말풍선은 Esc로 닫는다(WCAG 1.4.13 닫기). 마우스나 초점을 옮기지 않고 닫히고, 마우스를 다시 올리거나 Tab으로 다시 오면 다시 뜬다.
// jsdom은 :hover·:focus CSS를 계산하지 않아 닫힘은 'esc' 클래스로 본다(card.css가 그 클래스를 숨긴다)
const checkCard = () => {
  const { container } = render(<NoticeCard item={item({ verdict: 'check', check_conds: ['가'] })} showSaved={false} />)
  return { badge: container.querySelector<HTMLElement>('.st-badge')!, tip: screen.getByRole('tooltip', { hidden: true }) }
}

test('말풍선은 마우스를 올린 채 Esc를 누르면 닫히고 마우스를 다시 올리면 다시 뜬다', async () => {
  const { badge, tip } = checkCard()
  await userEvent.hover(badge)
  expect(tip.className).toBe('st-tip')
  await userEvent.keyboard('{Escape}')
  expect(tip.className).toBe('st-tip esc')
  await userEvent.unhover(badge)
  await userEvent.hover(badge)
  expect(tip.className).toBe('st-tip')
})

test('말풍선은 초점이 알약에 있을 때 Esc로 닫혀도 초점은 그대로이고 Tab으로 다시 오면 다시 뜬다', async () => {
  const { badge, tip } = checkCard()
  act(() => badge.focus())
  await userEvent.keyboard('{Escape}')
  expect(tip.className).toBe('st-tip esc')
  expect(document.activeElement).toBe(badge)
  act(() => badge.blur())
  act(() => badge.focus())
  expect(tip.className).toBe('st-tip')
})

test('말풍선은 조건 이름을 셋까지 보이고 나머지는 외 N개로 줄인다', () => {
  render(<NoticeCard item={item({ verdict: 'check', check_conds: ['가', '나', '다', '라', '마'] })} showSaved={false} />)
  expect(screen.getByRole('tooltip', { hidden: true }).textContent).toBe(
    '가 · 나 · 다 외 2개 조건은 내 정보로 판단할 수 없어요. 담당자에게 확인해 보세요',
  )
})

test('카드마다 말풍선 id가 달라 서로 다른 알약을 설명한다', () => {
  const { container } = render(
    <>
      <NoticeCard item={item({ id: 1, verdict: 'check', check_conds: ['가'] })} showSaved={false} />
      <NoticeCard item={item({ id: 2, verdict: 'check', check_conds: ['나'] })} showSaved={false} />
    </>,
  )
  const ids = [...container.querySelectorAll('.st-badge')].map((b) => b.getAttribute('aria-describedby'))
  expect(new Set(ids).size).toBe(2)
  expect(container.querySelectorAll(`#${CSS.escape(ids[1]!)}`)[0].textContent).toContain('나 조건')
})

// 조건 이름이 없거나(서버가 빈 목록) 이름이 '원문 확인 필요'인 알약, 다른 판정의 알약에는 말풍선이 없다
test.each([
  ['check', false, []],
  ['check', true, ['원문 확인 필요']],
  ['no_conds', false, []],
  ['need_info', false, []],
  ['ok', false, []],
  ['no', false, []],
] as const)('verdict %s(원문 못 읽음 %s) 알약에는 말풍선이 없다', (verdict, original, check_conds) => {
  const { container } = render(
    <NoticeCard item={item({ verdict, needs_original: original, check_conds: [...check_conds] })} showSaved={false} />,
  )
  const badge = container.querySelector('.st-badge')!
  expect(container.querySelector('.st-tip')).toBeNull()
  expect(badge.getAttribute('tabindex')).toBeNull()
  expect(badge.className).not.toContain('has-tip')
})

// 가짜 응답도 서버처럼 확인 필요 줄에만 조건 이름을 준다(programs 6-2절 check_conds). 이름이 없으면 가짜 모드 화면에서 말풍선을 볼 수 없다
test.each([
  ['notices.json', notices.items],
  ['notices-locked.json', lockedNotices.items],
])('%s의 check_conds는 확인 필요 줄에만 있다', (_, items) => {
  expect(items.filter((i) => i.verdict === 'check').every((i) => i.check_conds.length > 0)).toBe(true)
  expect(items.filter((i) => i.verdict !== 'check').every((i) => i.check_conds.length === 0)).toBe(true)
})
