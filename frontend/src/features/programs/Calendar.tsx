import { useRef, useState, type CSSProperties } from 'react'
import { api } from '../../api/client.ts'
import type { PlanTask, Plans } from '../../api/types.ts'
import { Select } from '../../components/Select.tsx'
import { useSheet } from '../../components/Sheet.tsx'
import { today } from '../../lib/date.ts'
import { hasCat, monthWeeks, weekBars } from './calendar.ts'
import { DaySheet } from './DaySheet.tsx'
import { MonthSheet } from './MonthSheet.tsx'
import { useTaskChecks } from './tasks.ts'
import '../../styles/calendar.css'

// 달력 주소의 처음 데이터(programs 8절). shell이 그 주소의 loader에서 부른다(front.md F20 ②).
export const loadPlans = () => api<Plans>('GET', '/me/plans')

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토']

// 보던 달('YYYY-MM')과 활동명은 앱 안에서 다른 화면에 다녀와도 지키고, 앱을 새로 열면 이번 달·켜짐이다(programs 3-8절).
let keptMonth: string | null = null
let keptNames = true

// 달력 화면 안의 카드(programs 3-8절, 8절 CalendarCard, 시안 konnect_ui.html:2688-2703). 화면 틀은 shell이 그린다.
// onCountsChanged: 준비할 일 체크 뒤 shell이 달력 메뉴 점을 다시 센다(shell 4-6절). shell이 넘기기 전(F22 ②)에는 없다.
export function CalendarCard({ data, onCountsChanged }: { data: Plans; onCountsChanged?: () => void }) {
  // 준비할 일 체크는 창과 뒤의 달력에 함께 보이므로 받은 데이터를 여기서 들고 바꾼다.
  const [plans, setPlans] = useState(data)
  const daySheet = useSheet<{ date: string }>('calDay')
  const monthSheet = useSheet('calMonth')
  const now = today()
  const [ym, setYm] = useState(() => keptMonth ?? now.slice(0, 7))
  const [dir, setDir] = useState('')
  const [names, setNames] = useState(keptNames)
  const namesSwitch = useRef<HTMLButtonElement>(null)
  const [year, month] = [+ym.slice(0, 4), +ym.slice(5, 7)]
  const thisYear = +now.slice(0, 4)

  // 앞 달이면 왼쪽에서, 뒤 달이면 오른쪽에서 넘어온다(시안 konnect_ui.html:3405-3407).
  const go = (y: number, m: number) => {
    const next = `${y}-${String(m).padStart(2, '0')}`
    setDir(next > ym ? 'dir-next' : next < ym ? 'dir-prev' : '')
    keptMonth = next
    setYm(next)
  }
  const onThisMonth = ym === now.slice(0, 7)

  // 준비할 일 체크(tasks.ts). 그 할 일이 다시 추출되어 없으면(task_not_found) 달력을 다시 받는다.
  const check = useTaskChecks(() => loadPlans().then(setPlans), onCountsChanged)
  const shown = { ...plans, tasks: plans.tasks.map((t) => check.merge(t.program_id, t)) }
  const toggle = (task: PlanTask) => check.toggle(task.program_id, task)

  return (
    <>
      <div className="cal-card">
        <div className="week-range">
          <div className="cal-title">
            <label className="cal-pick">
              <Select
                className="cal-pick-btn"
                title="연도 고르기"
                aria-label="연도 고르기"
                options={Array.from({ length: thisYear - 2024 }, (_, i) => ({ value: 2025 + i, label: String(2025 + i) }))}
                value={year}
                onChange={(y) => go(y, month)}
              />
              년
            </label>
            <label className="cal-pick">
              <Select
                className="cal-pick-btn"
                title="월 고르기"
                aria-label="월 고르기"
                options={Array.from({ length: 12 }, (_, i) => ({ value: i + 1, label: String(i + 1) }))}
                value={month}
                onChange={(m) => go(year, m)}
              />
              월
            </label>
          </div>
          <div className="cal-tools">
            {!onThisMonth && (
              <button
                type="button"
                className="text-btn"
                onClick={() => {
                  // 누른 버튼이 사라지므로 초점을 옆의 활동명 스위치로 옮긴다.
                  namesSwitch.current?.focus()
                  go(+now.slice(0, 4), +now.slice(5, 7))
                }}
              >
                오늘
              </button>
            )}
            <label className="cal-names">
              활동명
              <button
                ref={namesSwitch}
                type="button"
                className="switch sm"
                role="switch"
                aria-checked={names}
                aria-label="활동명 보기"
                onClick={() => {
                  keptNames = !names
                  setNames(keptNames)
                }}
              />
            </label>
            <button type="button" className="text-btn" onClick={() => monthSheet.show()}>
              목록으로 보기
            </button>
          </div>
        </div>
        {/* 달이 바뀌면 key로 새로 그려 넘어오는 움직임을 다시 튼다. */}
        <div key={ym} className={`cal-month ${dir} ${names ? 'names' : ''}`}>
          <div className="week-days">
            {WEEKDAYS.map((w, i) => (
              <span key={w} className={`wd-label ${i === 0 ? 'sun' : ''} ${onThisMonth && i === new Date(`${now}T00:00Z`).getUTCDay() ? 'on' : ''}`}>
                {w}
              </span>
            ))}
          </div>
          {monthWeeks(year, month).map((week) => (
            <Week key={week[0]} plans={shown} week={week} month={month} today={now} names={names} onOpen={(date) => daySheet.show({ date })} />
          ))}
        </div>
      </div>
      <DaySheet plans={shown} onToggle={toggle} />
      <MonthSheet plans={shown} ym={ym} onToggle={toggle} />
      {plans.programs.length === 0 && (
        <div className="cal-empty">
          <p>담은 프로그램이 없어요</p>
          {/* DIFF-273 */}
          <p>홈에서 관심 프로그램을 담으면 모집 기간과 준비할 일이 달력에 보여요</p>
        </div>
      )}
    </>
  )
}

// 한 주 줄: 날짜 칸 위에 막대 줄을 겹친다. 막대는 누르는 대상이 아니고, 칸 어디를 눌러도 그날 칸이 눌린다(시안 konnect_ui.html:1919).
function Week({ plans, week, month, today, names, onOpen }: { plans: Plans; week: string[]; month: number; today: string; names: boolean; onOpen: (date: string) => void }) {
  const { bars, more } = weekBars(plans, week)
  const over = more.some((n) => n > 0)
  const lanes = over ? 3 : Math.max(0, ...bars.map((b) => b.lane + 1))
  return (
    <div className="cal-row">
      <div className="week-days">
        {week.map((day, i) => {
          const [m, d] = [+day.slice(5, 7), +day.slice(8, 10)]
          const cls = `wd ${i === 0 ? 'sun' : ''}`
          return m === month ? (
            <button key={day} type="button" className={`${cls} ${day === today ? 'today' : ''}`}
              aria-current={day === today ? 'date' : undefined}
              aria-label={`${m}월 ${d}일 일정 보기`} onClick={() => onOpen(day)}>
              <b>{d}</b>
            </button>
          ) : (
            // 앞뒤 달의 날은 누를 수 없고 화면 읽기에서도 뺀다.
            <div key={day} className={`${cls} pad`} aria-hidden="true">
              <b>{d}</b>
            </div>
          )
        })}
      </div>
      <div className={`lane-strip ${over ? 'over' : ''}`} style={{ '--lanes': lanes } as CSSProperties} aria-hidden="true">
        {bars.map((b) => (
          <span
            key={b.task ? `t${b.program.id}-${b.task.no}` : b.program.id}
            className={`cal-bar ${hasCat(b.program) ? '' : 'nocat'} ${b.task ? `task ${b.task.done ? 'done' : ''}` : `${b.cutLeft ? 'cl' : ''} ${b.cutRight ? 'cr' : ''}`}`}
            style={{ '--f': hasCat(b.program) ? `var(--f-${b.program.category})` : 'var(--line)', '--from': b.from, '--to': b.to, '--lane': b.lane } as CSSProperties}
          >
            {b.task && <i />}
            {names && (b.task ? b.task.text : b.program.title)}
          </span>
        ))}
        {more.map((n, i) =>
          n > 0 ? (
            <span key={i} className="cal-more" style={{ '--from': i } as CSSProperties}>
              +{n}
            </span>
          ) : null,
        )}
      </div>
    </div>
  )
}
