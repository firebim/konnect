import { useRef, useState, type CSSProperties } from 'react'
import { api } from '../../api/client.ts'
import type { PlanProgram, Plans } from '../../api/types.ts'
import { CATEGORIES } from '../../lib/category.ts'
import { today } from '../../lib/date.ts'
import { monthWeeks, weekBars } from './calendar.ts'
import '../../styles/calendar.css'

// 달력 주소의 처음 데이터(programs 8절). shell이 그 주소의 loader에서 부른다(front.md F20 ②).
export const loadPlans = () => api<Plans>('GET', '/me/plans')

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토']

// 보던 달('YYYY-MM')과 활동명은 앱 안에서 다른 화면에 다녀와도 지키고, 앱을 새로 열면 이번 달·켜짐이다(programs 3-8절).
let keptMonth: string | null = null
let keptNames = true

// 카테고리를 못 정했으면 회색이다(DIFF-262).
const hasCat = (p: PlanProgram) => CATEGORIES.some((c) => c.key === p.category)

// 달력 화면 안의 카드(programs 3-8절, 8절 CalendarCard, 시안 konnect_ui.html:2688-2703). 화면 틀은 shell이 그린다.
// 칸을 눌러 여는 날짜별 일정 창은 F21, 목록으로 보기는 F22가 단다.
export function CalendarCard({ data: plans }: { data: Plans }) {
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

  return (
    <>
      <div className="cal-card">
        <div className="week-range">
          <div className="cal-title">
            <label className="cal-pick">
              <select aria-label="연도 고르기" value={year} onChange={(e) => go(+e.target.value, month)}>
                {Array.from({ length: thisYear - 2024 }, (_, i) => 2025 + i).map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </select>
              년
            </label>
            <label className="cal-pick">
              <select aria-label="월 고르기" value={month} onChange={(e) => go(year, +e.target.value)}>
                {Array.from({ length: 12 }, (_, i) => (
                  <option key={i} value={i + 1}>
                    {i + 1}
                  </option>
                ))}
              </select>
              월
            </label>
          </div>
          <div className="cal-tools">
            {!onThisMonth && (
              <button
                type="button"
                className="text-btn"
                onClick={() => {
                  // 누른 버튼이 사라지므로 초점을 옆의 활동명 스위치로 옮긴다. 월 고르기로 옮기면 아이폰에서 목록이 열릴 수 있다.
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
            <button type="button" className="text-btn">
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
            <Week key={week[0]} plans={plans} week={week} month={month} today={now} names={names} />
          ))}
        </div>
      </div>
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
function Week({ plans, week, month, today, names }: { plans: Plans; week: string[]; month: number; today: string; names: boolean }) {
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
              aria-label={`${m}월 ${d}일 일정 보기`}>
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
