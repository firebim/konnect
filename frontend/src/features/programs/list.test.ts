import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ProgramItem } from '../../api/types.ts'
import { homeList, type Filter } from './list.ts'

// 오늘은 한국 날짜 2026-10-20이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-20T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

// 시험에 필요한 칸만 바꿔 쓰는 목록 줄(programs 6-2절)
const item = (id: number, over: Partial<ProgramItem> = {}): ProgramItem => ({
  id,
  title: `프로그램 ${id}`,
  dept: '학생지원팀',
  category: 'sch',
  summary: null,
  info: null,
  apply_start: null,
  apply_end: '2026-10-30',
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
  check_conds: [],
  ...over,
})
const filter = (over: Partial<Filter> = {}): Filter => ({ tab: 'all', cats: [], query: '', sort: 'due', ...over })
const ids = (items: ProgramItem[], over: Partial<Filter> = {}) => homeList(items, filter(over)).list.map((p) => p.id)

test('탭: 전체는 마감 전, 지원 가능은 마감 전이고 ok, 관심은 담은 것 전부', () => {
  const items = [
    item(1),
    item(2, { verdict: 'no' }),
    item(3, { verdict: 'need_info', saved: true }),
    item(4, { closed: true, saved: true, apply_end: '2026-10-15' }),
  ]
  expect(ids(items).sort()).toEqual([1, 2, 3])
  expect(ids(items, { tab: 'ok' })).toEqual([1])
  expect(ids(items, { tab: 'saved' })).toEqual([3, 4])
})

test('카테고리: 하나도 켜지 않으면 전부, 켜면 그 안만이고 카테고리 없는 줄은 빠진다', () => {
  const items = [item(1, { category: 'sch' }), item(2, { category: 'job' }), item(3, { category: 'intl' }), item(4, { category: null })]
  expect(ids(items).sort()).toEqual([1, 2, 3, 4])
  expect(ids(items, { cats: ['sch', 'job'] }).sort()).toEqual([1, 2])
  expect(ids(items, { cats: ['sch'] })).toEqual([1])
})

test('검색: 앞뒤 빈칸을 빼고 영문 대소문자를 가리지 않으며 제목·요약·부서·카테고리 이름에서 찾는다', () => {
  const items = [
    item(1, { title: 'Global Intern 모집', category: 'job' }),
    item(2, { title: '근로장학생', summary: '교내에서 INTERN처럼 일해요' }),
    item(3, { title: '교환학생', dept: '국제교류팀', category: 'intl' }),
    item(4, { title: '튜터 모집', category: 'acad' }),
    item(5, { title: '동아리', category: null }),
  ]
  expect(ids(items, { query: '  intern ' }).sort()).toEqual([1, 2])
  expect(ids(items, { query: '국제교류팀' })).toEqual([3])
  expect(ids(items, { query: '학사' })).toEqual([4])
  expect(ids(items, { query: '없는 말' })).toEqual([])
})

test('관심 탭에서 검색하면 마감이 지난 담은 것도 찾는다(DIFF-264)', () => {
  const items = [
    item(1, { title: '교환학생 선발', closed: true, saved: true, apply_end: '2026-10-15' }),
    item(2, { title: '교환학생 설명회' }),
  ]
  expect(ids(items, { tab: 'saved', query: '교환' })).toEqual([1])
  expect(ids(items, { tab: 'all', query: '교환' })).toEqual([2])
})

test('탭 건수는 켠 카테고리와 검색어 안에서, 카테고리 건수는 고른 탭과 검색어 안에서 센다', () => {
  const items = [
    item(1, { category: 'sch', title: '장학 A' }),
    item(2, { category: 'sch', verdict: 'no', title: '장학 B' }),
    item(3, { category: 'job', saved: true, title: '인턴 A' }),
    item(4, { category: 'job', title: '인턴 B' }),
    item(5, { category: 'sch', closed: true, saved: true, title: '장학 C' }),
  ]
  const sch = homeList(items, filter({ cats: ['sch'] }))
  expect(sch.tabCounts).toEqual({ all: 2, ok: 1, saved: 1 })
  // 켜지 않은 job도 고른 탭(전체) 안의 건수를 보인다.
  expect(sch.catCounts).toEqual({ sch: 2, job: 2, intl: 0, club: 0, acad: 0, kor: 0 })

  const savedA = homeList(items, filter({ tab: 'saved', query: 'a' }))
  expect(savedA.tabCounts).toEqual({ all: 2, ok: 2, saved: 1 })
  expect(savedA.catCounts).toEqual({ sch: 0, job: 1, intl: 0, club: 0, acad: 0, kor: 0 })
})

test('마감순: 마감이 빠른 것, 같은 날이면 시각이 있는 것, 같으면 게시일이 늦은 것 먼저이고 마감을 모르면 맨 뒤', () => {
  const items = [
    item(1, { apply_end: null }),
    item(2, { apply_end: '2026-10-30' }),
    item(3, { apply_end: '2026-10-30T18:00' }),
    item(4, { apply_end: '2026-10-28' }),
    item(5, { apply_end: '2026-10-30', posted_at: '2026-10-22' }),
    item(6, { apply_end: '2026-10-30', posted_at: null }),
  ]
  expect(ids(items)).toEqual([4, 3, 5, 2, 6, 1])
  // 모두 같으면 식별자가 큰(나중에 모은) 것 먼저
  expect(ids([item(7), item(8)])).toEqual([8, 7])
})

test('최신순: 시작일이 늦은 것 먼저, 시작일을 모르면 게시일로 대신하고 둘 다 모르면 맨 뒤, 같으면 마감순', () => {
  const items = [
    item(1, { apply_start: '2026-10-20' }),
    item(2, { apply_start: '2026-10-25' }),
    item(3, { posted_at: '2026-10-22' }),
    item(4, { posted_at: null }),
    item(5, { apply_start: '2026-10-20', apply_end: '2026-10-25' }),
  ]
  expect(ids(items, { sort: 'new' })).toEqual([2, 3, 5, 1, 4])
})

test('인기순: 조회 수가 많은 것 먼저, 같으면 마감순', () => {
  const items = [item(1, { views: 10 }), item(2, { views: 50 }), item(3, { views: 10, apply_end: '2026-10-27' })]
  expect(ids(items, { sort: 'popular' })).toEqual([2, 3, 1])
})

test('관심 탭은 마감이 지난 것을 늘 맨 뒤에, 그 안에서는 마감이 늦은 것 먼저(DIFF-263)', () => {
  const items = [
    item(1, { saved: true, closed: true, apply_end: '2026-10-10', views: 999 }),
    item(2, { saved: true, closed: true, apply_end: '2026-10-15' }),
    item(3, { saved: true, apply_end: '2026-11-20', views: 5 }),
    item(4, { saved: true, apply_end: '2026-10-28' }),
    // 남기는 기간이 지난 마감 모름은 마감이 가장 늦은 것으로 본다(DIFF-261).
    item(5, { saved: true, closed: true, apply_end: null }),
  ]
  expect(ids(items, { tab: 'saved' })).toEqual([4, 3, 5, 2, 1])
  expect(ids(items, { tab: 'saved', sort: 'popular' })).toEqual([3, 4, 5, 2, 1])
})

test('화면을 자정 너머 열어 두어 closed가 아닌데 마감일이 지난 것도 마감이 지난 것으로 본다(base 7-3 표 2번 줄)', () => {
  const items = [
    item(1, { saved: true, apply_end: '2026-10-19' }),
    item(2, { saved: true }),
    item(3, { saved: true, apply_end: '2026-10-19T18:00' }),
  ]
  const all = homeList(items, filter())
  expect(all.list.map((p) => p.id)).toEqual([2])
  expect(all.tabCounts).toEqual({ all: 1, ok: 1, saved: 3 })
  expect(ids(items, { tab: 'saved' })).toEqual([2, 1, 3])
})
