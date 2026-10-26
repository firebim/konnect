import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ProgramItem } from '../../api/types.ts'
import { recommend } from './recommend.ts'

// 오늘은 한국 시각 2026-10-25다.
beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-10-25T03:00:00Z'))
})

afterEach(() => {
  vi.useRealTimers()
})

// 마감 전·지원 가능·담지 않은 교내활동 한 줄. 제목·부서는 가짜다.
function row(id: number, fields: Partial<ProgramItem> = {}): ProgramItem {
  return {
    id,
    title: `가짜 프로그램 ${id}`,
    dept: '가짜 부서',
    category: 'club',
    summary: null,
    info: null,
    apply_start: null,
    apply_end: '2026-11-20',
    until_filled: false,
    posted_at: '2026-10-20',
    closed: false,
    views: 0,
    saved_count: 0,
    saved: false,
    notify: null,
    verdict: 'ok',
    reason: null,
    needs_original: false,
    original_blocked: false,
    ...fields,
  }
}

const ids = (list: ReturnType<typeof recommend>) => list.map((r) => r.item.id)

test('대상은 마감 전·지원 가능·담지 않은 것이다', () => {
  const items = [
    row(1),
    row(2, { closed: true }),
    row(3, { verdict: 'no' }),
    row(4, { verdict: 'need_info' }),
    row(5, { verdict: 'check' }),
    row(6, { saved: true, notify: true }),
    row(7, { category: null }),
  ]
  expect(ids(recommend(items, ['club']))).toEqual([1])
})

test('closed가 아직 false여도 마감일이 지났으면 뺀다(화면을 자정 너머 열어 둔 경우)', () => {
  const items = [row(1, { apply_end: '2026-10-24' }), row(2, { apply_end: '2026-10-24T18:00' }), row(3)]
  expect(ids(recommend(items, ['club']))).toEqual([3])
})

test('관심 분야가 맞지 않으면 빼고, 관심 분야가 비었으면 없다', () => {
  const items = [row(1, { category: 'sch' }), row(2, { category: 'club' })]
  expect(ids(recommend(items, ['club']))).toEqual([2])
  expect(recommend(items, [])).toEqual([])
})

test('관심 분야가 맞는 것만 마감이 빠른 순으로 최대 3개다', () => {
  const items = [
    row(1, { category: 'job' }), // 관심 분야가 아니라 빠진다
    row(2, { category: 'club', apply_end: '2026-11-10' }),
    row(3, { category: 'acad', apply_end: '2026-11-05' }),
    row(4, { category: 'club', apply_end: '2026-10-26' }),
    row(5, { category: 'club', apply_end: '2026-12-01' }), // 마감이 늦어 넷째라 빠진다
  ]
  expect(ids(recommend(items, ['club', 'acad']))).toEqual([4, 3, 2])
})

test('마감을 모르면 맨 뒤다', () => {
  const items = [
    row(1, { apply_end: null }),
    row(2, { apply_end: '2026-11-03' }),
    row(3, { apply_end: '2026-10-28T18:00' }),
  ]
  expect(ids(recommend(items, ['club']))).toEqual([3, 2, 1])
})

test('마감일이 같거나 둘 다 모르면 목록에 온 순서를 지킨다', () => {
  const items = [
    row(1, { apply_end: null }),
    row(2, { apply_end: '2026-11-03' }),
    row(3, { apply_end: null }),
    row(4, { apply_end: '2026-11-03' }),
  ]
  expect(ids(recommend(items, ['club']))).toEqual([2, 4, 1])
})

test('꼬리표는 #관심분야, #지원가능, 마감 순이다', () => {
  const [first] = recommend([row(1, { apply_end: '2026-10-30' })], ['club'])
  expect(first.tags).toEqual(['#관심분야', '#지원가능', '#마감5일전'])
})

test.each([
  ['2026-10-25T18:00', '#오늘마감'],
  ['2026-10-26', '#마감1일전'],
  ['2026-11-01', '#마감7일전'],
  ['2026-11-02', null],
  [null, null],
])('마감 %s의 마감 꼬리표는 %s다', (applyEnd, want) => {
  const [first] = recommend([row(1, { apply_end: applyEnd })], ['club'])
  expect(first.tags).toEqual(want ? ['#관심분야', '#지원가능', want] : ['#관심분야', '#지원가능'])
})
