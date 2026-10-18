import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { PlanProgram, PlanTask, Plans } from '../../api/types.ts'
import { calendarDot, dayPlans, monthPlans, monthWeeks, weekBars } from './calendar.ts'

// 한국 시각은 2026-10-25 00:30이다(UTC로는 아직 10-24).
beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-10-24T15:30:00Z'))
})

afterEach(() => {
  vi.useRealTimers()
})

// 담은 프로그램 한 줄. 제목은 가짜다.
const prog = (id: number, bar_start: string | null, bar_end: string | null): PlanProgram => ({
  id,
  title: `가짜 프로그램 ${id}`,
  category: 'club',
  bar_start,
  bar_end,
  closed: false,
})

const task = (program_id: number, no: number, date: string | null, done = false): PlanTask => ({
  program_id,
  no,
  date,
  text: `가짜 할 일 ${program_id}-${no}`,
  done,
  is_deadline: false,
})

// 2026년 10월의 주: 9/27~10/3, 10/4~10/10, 10/11~10/17, 10/18~10/24, 10/25~10/31
const oct = monthWeeks(2026, 10)

const lanes = (plans: Plans, week: string[]) =>
  weekBars(plans, week).bars.map((b) => `${b.task ? `할 일 ${b.task.program_id}-${b.task.no}` : b.program.id}:${b.lane}`)

test('그 달의 주는 일요일에 시작하고 앞뒤 달의 날로 채운다', () => {
  const sep = monthWeeks(2026, 9)
  expect(sep).toHaveLength(5)
  expect(sep[0]).toEqual(['2026-08-30', '2026-08-31', '2026-09-01', '2026-09-02', '2026-09-03', '2026-09-04', '2026-09-05'])
  expect(sep[4]).toEqual(['2026-09-27', '2026-09-28', '2026-09-29', '2026-09-30', '2026-10-01', '2026-10-02', '2026-10-03'])
  // 1일이 토요일이면 6주, 일요일에 시작하는 28일짜리 달은 4주다.
  expect(monthWeeks(2026, 8)).toHaveLength(6)
  expect(monthWeeks(2026, 2)).toHaveLength(4)
  expect(monthWeeks(2026, 2)[3][6]).toBe('2026-02-28')
})

test('막대는 주가 바뀌면 끊고 끊긴 쪽을 알린다', () => {
  const plans = { programs: [prog(1, '2026-10-14', '2026-10-20')], tasks: [] }
  expect(weekBars(plans, oct[2]).bars).toMatchObject([{ from: 3, to: 6, lane: 0, cutLeft: false, cutRight: true }])
  expect(weekBars(plans, oct[3]).bars).toMatchObject([{ from: 0, to: 2, lane: 0, cutLeft: true, cutRight: false }])
  expect(weekBars(plans, oct[4]).bars).toEqual([])
})

test('마감에 시각이 붙어도 막대는 마감일 칸에서 끝난다', () => {
  // 주 중간(목요일)과 주 끝(토요일)에 끝나는 막대
  const plans = { programs: [prog(9, '2026-10-20', '2026-10-22T18:00'), prog(10, '2026-10-21', '2026-10-24T18:00')], tasks: [] }
  expect(weekBars(plans, oct[3]).bars).toMatchObject([
    { from: 2, to: 4, cutRight: false },
    { from: 3, to: 6, cutRight: false },
  ])
})

test('먼저 시작한 것이 위, 같으면 긴 것이 위이고 앞 막대가 끝난 다음 날부터 같은 줄을 다시 쓴다', () => {
  const plans = {
    programs: [
      prog(1, '2026-10-20', '2026-10-21'),
      prog(2, '2026-10-18', '2026-10-19'),
      prog(3, '2026-10-18', '2026-10-22'),
      // 3번이 끝나는 날에 시작하므로 3번 줄을 쓰지 못한다.
      prog(4, '2026-10-22', '2026-10-24'),
    ],
    tasks: [],
  }
  expect(lanes(plans, oct[3])).toEqual(['3:0', '2:1', '1:1', '4:1'])
})

test('마감을 모르면 막대가 없고 할 일은 날짜가 있는 것만 그 날짜 칸에 그린다', () => {
  const plans = { programs: [prog(5, null, null)], tasks: [task(5, 1, '2026-10-20'), task(5, 2, null)] }
  expect(weekBars(plans, oct[3]).bars).toMatchObject([{ from: 2, to: 2, lane: 0, task: { no: 1 } }])
})

test('한 주가 3줄을 넘으면 넘친 날짜 칸에 가려진 수를 센다', () => {
  const plans = {
    programs: [prog(6, '2026-10-18', '2026-10-21'), prog(7, '2026-10-20', '2026-10-23'), prog(8, '2026-10-20', '2026-10-20')],
    tasks: [task(6, 1, '2026-10-20')],
  }
  const week = weekBars(plans, oct[3])
  expect(lanes(plans, oct[3])).toEqual(['6:0', '7:1', '8:2'])
  expect(week.more).toEqual([0, 0, 1, 0, 0, 0, 0])
})

test('그날 일정은 그날 할 일과 막대 시작 ≤ 그날 ≤ 마감인 프로그램이다', () => {
  const plans = {
    programs: [prog(1, '2026-10-20', '2026-10-30'), prog(2, null, null)],
    tasks: [task(1, 1, '2026-10-30'), task(2, 1, '2026-10-20'), task(2, 2, null)],
  }
  const day = (date: string) => {
    const p = dayPlans(plans, date)
    return { tasks: p.tasks.map((t) => `${t.program.id}-${t.task.no}`), programs: p.programs.map((x) => x.id) }
  }
  expect(day('2026-10-20')).toEqual({ tasks: ['2-1'], programs: [1] })
  expect(day('2026-10-30')).toEqual({ tasks: ['1-1'], programs: [1] })
  expect(day('2026-10-31')).toEqual({ tasks: [], programs: [] })
})

test('그 달 일정은 날짜별 할 일과 그 달에 걸친 프로그램을 마감이 빠른 순으로 준다', () => {
  const plans = {
    programs: [
      prog(2, '2026-10-20', '2026-10-30'),
      prog(1, '2026-09-28', '2026-10-02'),
      prog(3, '2026-11-01', '2026-11-05'),
      prog(4, null, null),
    ],
    tasks: [
      task(2, 1, '2026-10-30'),
      task(4, 1, '2026-10-05'),
      task(2, 2, '2026-10-30'),
      task(1, 1, '2026-09-30'),
      task(4, 2, null),
      task(3, 1, '2026-11-02'),
    ],
  }
  const month = monthPlans(plans, 2026, 10)
  expect(month.days.map((d) => [d.date, d.tasks.map((t) => `${t.program.id}-${t.task.no}`)])).toEqual([
    ['2026-10-05', ['4-1']],
    ['2026-10-30', ['2-1', '2-2']],
  ])
  expect(month.programs.map((p) => p.id)).toEqual([1, 2])
})

test('달력 점은 한국 시간 오늘·내일에 끝내지 않은 할 일이 있으면 켠다', () => {
  const dot = (...tasks: PlanTask[]) => calendarDot({ programs: [prog(1, null, null)], tasks })
  expect(dot(task(1, 1, '2026-10-25'))).toBe(true)
  expect(dot(task(1, 1, '2026-10-26'))).toBe(true)
  expect(dot(task(1, 1, '2026-10-25', true), task(1, 2, '2026-10-26', true))).toBe(false)
  // UTC로는 아직 오늘인 10-24는 한국 시간으로 어제다.
  expect(dot(task(1, 1, '2026-10-24'), task(1, 2, '2026-10-27'), task(1, 3, null))).toBe(false)
})
