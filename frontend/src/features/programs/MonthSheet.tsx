import { useId } from 'react'
import type { PlanTask, Plans } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { daysLeft, formatDate, relDay } from '../../lib/date.ts'
import { monthPlans } from './calendar.ts'
import { ProgramRow, TaskRow } from './DaySheet.tsx'

type Props = { plans: Plans; ym: string; onToggle: (task: PlanTask) => void }

// 그 달 전체 일정 창(programs 3-9절, 시안 konnect_ui.html:2980-2990). 달력의 '목록으로 보기'가 보고 있는 달(ym)로 연다.
export function MonthSheet({ plans, ym, onToggle }: Props) {
  const { goTo } = useSheet('calMonth')
  const id = useId()
  const month = +ym.slice(5, 7)
  const { days, programs } = monthPlans(plans, +ym.slice(0, 4), month)
  return (
    <Sheet name="calMonth" variant="blur" title={`${month}월 전체 일정`}>
      <h2 className="cal-pop-title">
        {month}월 전체 <small>할 일 {days.reduce((n, d) => n + d.tasks.length, 0)}개</small>
      </h2>
      <div className="cal-pop-card month">
        {!days.length && !programs.length && <p className="pop-none">이 달은 일정이 없어요</p>}
        {days.map(({ date, tasks }) => (
          // 날짜가 여럿이라 제목으로 두어 날짜 단위로 건너뛰고, 할 일 줄을 그 날짜 이름의 묶음에 넣어 Tab으로 들어가도 날짜를 읽는다.
          <div key={date} role="group" aria-labelledby={`${id}-${date}`}>
            <h3 id={`${id}-${date}`} className="pop-date">
              {formatDate(date)}
              {[0, 1].includes(daysLeft(date)) && <> <small>{relDay(date)}</small></>}
            </h3>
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
