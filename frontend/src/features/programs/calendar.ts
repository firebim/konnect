import type { PlanProgram, PlanTask, Plans } from '../../api/types.ts'
import { CATEGORIES } from '../../lib/category.ts'
import { daysLeft } from '../../lib/date.ts'
import { mineOn, type MyCalItem } from '../../lib/myCal.ts'

// 달력과 두 일정 창의 내용을 GET /api/me/plans로 화면에서 센다(programs 3-8, 3-9절).
// 날짜는 'YYYY-MM-DD' 글자라 글자 비교가 곧 날짜 비교다.

// 한 주에 그리는 줄 수. 넘친 것은 '+N'으로 센다(PLAN-315).
const MAX_LANES = 3

// 그 달의 주(일요일 시작). 첫 주와 끝 주의 빈칸은 앞뒤 달의 날이다.
export function monthWeeks(year: number, month: number): string[][] {
  const first = new Date(Date.UTC(year, month - 1, 1)).getUTCDay()
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate()
  const day = (n: number) => new Date(Date.UTC(year, month - 1, n)).toISOString().slice(0, 10)
  return Array.from({ length: Math.ceil((first + days) / 7) }, (_, w) =>
    Array.from({ length: 7 }, (_, d) => day(1 - first + w * 7 + d)),
  )
}

// 카테고리를 못 정했으면 회색이다(DIFF-262).
export const hasCat = (p: PlanProgram) => CATEGORIES.some((c) => c.key === p.category)

export type TaskItem = { task: PlanTask; program: PlanProgram }

// 날짜를 모르는 할 일은 그리지 않는다(DIFF-289).
function datedTasks(plans: Plans): TaskItem[] {
  const byId = new Map(plans.programs.map((p) => [p.id, p]))
  return plans.tasks.filter((t) => t.date !== null).map((task) => ({ task, program: byId.get(task.program_id)! }))
}

// 막대가 from~to에 걸치는지. 마감을 모르면 막대가 없다(DIFF-289).
const overlaps = (p: PlanProgram, from: string, to: string) => p.bar_start !== null && p.bar_start <= to && p.bar_end! >= from

type ProgSpan = { program: PlanProgram; task: PlanTask | null; start: string; end: string }
type MineSpan = { mine: MyCalItem; start: string; end: string }

// 한 주(7일)의 막대와 할 일. from·to는 그 주의 칸 번호(0이 일요일), more는 칸마다 가려진 일정 수다.
// mine은 직접 추가한 일정·할 일이다(F93). 하루짜리라 할 일처럼 그리고 같은 줄을 나눠 쓴다(시안 v2 barsForRow의 it.m).
export function weekBars(plans: Plans, week: string[], myCal: MyCalItem[] = []) {
  const [first, last] = [week[0], week[6]]
  const inWeek = (s: { start: string }) => first <= s.start && s.start <= last
  // 할 일은 그 날짜 하루짜리이고 막대와 같은 줄을 나눠 쓴다. 마감에 시각이 붙어도 막대는 마감일 칸까지다.
  const spans: (ProgSpan | MineSpan)[] = [
    ...plans.programs
      .filter((p) => overlaps(p, first, last))
      .map((program) => ({ program, task: null, start: program.bar_start!, end: program.bar_end!.slice(0, 10) })),
    ...datedTasks(plans).map(({ program, task }) => ({ program, task, start: task.date!, end: task.date! })).filter(inWeek),
    ...myCal.map((mine) => ({ mine, start: mine.date, end: mine.date })).filter(inWeek),
  ]
  const segs = spans
    .map((s) => ({
      ...s,
      from: s.start < first ? 0 : week.indexOf(s.start),
      to: s.end > last ? 6 : week.indexOf(s.end),
      lane: -1,
      cutLeft: s.start < first,
      cutRight: s.end > last,
    }))
    // 먼저 시작한 것이 위, 같으면 긴 것이 위
    .sort((a, b) => a.from - b.from || b.to - b.from - (a.to - a.from))
  // 줄마다 마지막 막대가 끝난 칸. 그다음 칸부터 같은 줄을 다시 쓴다.
  const laneEnds: number[] = []
  for (const s of segs) {
    const free = laneEnds.findIndex((end) => end < s.from)
    s.lane = free >= 0 ? free : laneEnds.length < MAX_LANES ? laneEnds.length : -1
    if (s.lane >= 0) laneEnds[s.lane] = s.to
  }
  const hidden = segs.filter((s) => s.lane < 0)
  const placed = segs.filter((s) => s.lane >= 0)
  return {
    bars: placed.filter((s) => 'program' in s),
    mine: placed.filter((s) => 'mine' in s),
    more: week.map((_, col) => hidden.filter((s) => s.from <= col && col <= s.to).length),
  }
}

// 날짜별 일정 창: 그날 할 일과 막대 시작 ≤ 그날 ≤ 마감인 프로그램
export function dayPlans(plans: Plans, date: string) {
  return {
    tasks: datedTasks(plans).filter((t) => t.task.date === date),
    programs: plans.programs.filter((p) => overlaps(p, date, date)),
  }
}

// 그 달 전체 일정 창: 날짜별 할 일(직접 추가한 것은 mine)과 그 달에 걸친 프로그램(마감이 빠른 순)
export function monthPlans(plans: Plans, year: number, month: number, myCal: MyCalItem[] = []) {
  const dates = monthWeeks(year, month).flat().filter((d) => +d.slice(5, 7) === month)
  const tasks = datedTasks(plans)
  return {
    days: dates
      .map((date) => ({ date, tasks: tasks.filter((t) => t.task.date === date), mine: mineOn(myCal, date) }))
      .filter((d) => d.tasks.length || d.mine.length),
    programs: plans.programs
      .filter((p) => overlaps(p, dates[0], dates[dates.length - 1]))
      .sort((a, b) => daysLeft(a.bar_end!) - daysLeft(b.bar_end!)),
  }
}

// 달력 메뉴 점: 한국 시간 오늘·내일에 끝내지 않은 할 일이 있으면 켠다.
export const calendarDot = (plans: Plans) =>
  plans.tasks.some((t) => !t.done && t.date !== null && [0, 1].includes(daysLeft(t.date)))
