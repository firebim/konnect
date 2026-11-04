import { useId } from 'react'
import type { PlanTask, Plans } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { daysLeft, formatDate, relDay } from '../../lib/date.ts'
import { monthPlans } from './calendar.ts'
import { MineRow, ProgramRow, TaskRow, type MineProps } from './DaySheet.tsx'

type Props = { plans: Plans; ym: string; onToggle: (task: PlanTask) => void } & MineProps

// 그 달 전체 일정 창(programs 3-9절, 시안 konnect_ui.html:2980-2990). 달력의 '목록으로 보기'가 보고 있는 달(ym)로 연다.
// 날짜마다 직접 추가한 일정·할 일(F93)이 그날 할 일보다 앞이고, 할 일 수에는 내 할 일도 센다(시안 v2 calPopHtml).
export function MonthSheet({ plans, ym, onToggle, myCal, onMineToggle, onMineDelete }: Props) {
  const { goTo } = useSheet('calMonth')
  const id = useId()
  const month = +ym.slice(5, 7)
  const { days, programs } = monthPlans(plans, +ym.slice(0, 4), month, myCal)
  const todos = days.reduce((n, d) => n + d.tasks.length + d.mine.filter((m) => m.kind === 'todo').length, 0)
  return (
    <Sheet name="calMonth" variant="blur" title={`${month}월 전체 일정`}>
      <h2 className="cal-pop-title">
        {month}월 전체 <small>할 일 {todos}개</small>
      </h2>
      <div className="cal-pop-card month">
        {!days.length && !programs.length && <p className="pop-none">이 달은 일정이 없어요</p>}
        {days.map(({ date, tasks, mine }) => (
          // 날짜가 여럿이라 제목으로 두어 날짜 단위로 건너뛰고, 할 일 줄을 그 날짜 이름의 묶음에 넣어 Tab으로 들어가도 날짜를 읽는다.
          <div key={date} role="group" aria-labelledby={`${id}-${date}`}>
            <h3 id={`${id}-${date}`} className="pop-date">
              {formatDate(date)}
              {[0, 1].includes(daysLeft(date)) && <> <small>{relDay(date)}</small></>}
            </h3>
            {mine.map((m) => (
              <MineRow key={m.id} item={m} onMineToggle={onMineToggle} onMineDelete={onMineDelete} />
            ))}
            {tasks.map((t) => (
              <TaskRow key={`${t.program.id}-${t.task.no}`} {...t} onToggle={onToggle} />
            ))}
          </div>
        ))}
        {programs.length > 0 && <h3 className="pop-sub">{month}월에 모집 중인 프로그램</h3>}
        {programs.map((p) => (
          <ProgramRow key={p.id} program={p} goTo={goTo} />
        ))}
      </div>
    </Sheet>
  )
}
