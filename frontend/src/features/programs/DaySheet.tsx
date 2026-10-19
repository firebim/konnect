import { useEffect, useRef, useState, type CSSProperties, type PointerEvent } from 'react'
import type { PlanProgram, PlanTask, Plans } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { addDays, formatDate, formatRange, relDay, today } from '../../lib/date.ts'
import { dayPlans, hasCat, type TaskItem } from './calendar.ts'

// 그림은 시안의 것이다(konnect_ui.html:1954-1955).
const svg = { viewBox: '0 0 24 24', 'aria-hidden': true, fill: 'none', stroke: 'currentColor', strokeLinecap: 'round', strokeLinejoin: 'round' } as const
const BACK = <svg {...svg} strokeWidth="2"><path d="M15 18l-6-6 6-6" /></svg>
const CHECK = <svg {...svg} strokeWidth="3"><path d="M5 12l5 5L20 7" /></svg>

const color = (p: PlanProgram) => ({ '--f': hasCat(p) ? `var(--f-${p.category})` : 'var(--line)' }) as CSSProperties

// 할 일 줄과 프로그램 줄은 그 달 전체 일정 창(MonthSheet)도 쓴다.
export const TaskRow = ({ task, program, onToggle }: TaskItem & { onToggle: (task: PlanTask) => void }) => (
  <button type="button" role="checkbox" aria-checked={task.done} className="pop-item" onClick={() => onToggle(task)}>
    <span className="pop-sq chk" style={color(program)}>{CHECK}</span>
    <span className="pop-main">
      <b>{task.text}</b>
      <small>
        {program.title}
        {task.is_deadline && <> · <em>모집 마감</em></>}
      </small>
    </span>
  </button>
)

// 창의 기록을 상세 주소로 바꿔 쓴다. 상세에서 뒤로 오면 창은 닫혀 있다(base DEC-571).
export const ProgramRow = ({ program, goTo }: { program: PlanProgram; goTo: (to: string) => void }) => (
  <button type="button" className="pop-item" onClick={() => goTo(`/programs/${program.id}`)}>
    <span className="pop-sq" style={color(program)} />
    <span className="pop-main">
      <b>{program.title}</b>
      <small>{formatRange(program.bar_start, program.bar_end)}</small>
    </span>
  </button>
)

type Props = { plans: Plans; onToggle: (task: PlanTask) => void }

// 날짜별 일정 창(programs 3-9절, 시안 konnect_ui.html:2958-2998, 809-849). 달력 칸이 show({ date })로 연다.
export function DaySheet(props: Props) {
  const { args } = useSheet<{ date: string }>('calDay')
  return (
    <Sheet name="calDay" variant="blur" title={args ? `${formatDate(args.date)} 일정` : ''}>
      {args && <Day date={args.date} {...props} />}
    </Sheet>
  )
}

// 전날·그날·다음 날 카드를 나란히 두고 가운데를 보인다. 넘기면 이웃 카드로 미끄러진 뒤 그날로 바꾼다.
function Day({ date, plans, onToggle }: Props & { date: string }) {
  const { swap, goTo } = useSheet('calDay')
  // 미끄러지는 방향은 그날에 붙인다. 날이 바뀌면 새 카드 줄(key)이 가운데에서 다시 시작한다.
  const [slide, setSlide] = useState({ date, dir: 0 })
  const sliding = slide.date === date ? slide.dir : 0
  const [dx, setDx] = useState(0)
  const drag = useRef<{ x: number; y: number; dx: number; moved: boolean } | null>(null)
  const dragged = useRef(false)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)

  const move = (dir: number) => {
    if (sliding) return
    // 카드 줄을 새로 그리면 그 안의 초점이 빠지므로 창으로 옮긴다.
    const active = document.activeElement
    if (active?.closest('.cal-pop-track')) active.closest<HTMLElement>('[role="dialog"]')?.focus()
    setSlide({ date, dir })
    // 움직임 줄이기면 미끄러지지 않으므로 기다리지 않는다.
    timer.current = setTimeout(() => swap('calDay', { date: addDays(date, dir) }), window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 0 : 220)
  }
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') move(e.key === 'ArrowRight' ? 1 : -1)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  })

  // 가로로 8px 넘게 움직이면 끌기로 보고 카드 줄이 손가락을 따라간다. 세로 몸짓은 카드 안 스크롤로 둔다(touch-action).
  // 카드 폭의 20%를 넘기고 놓으면 넘기고, 덜 밀었으면 제자리다. 끈 직후(50ms)의 클릭(체크·상세 이동)은 무시한다.
  const onMove = (e: PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    if (!d) return
    const [x, y] = [e.clientX - d.x, e.clientY - d.y]
    if (!d.moved) {
      if (Math.abs(x) < 8) return
      if (Math.abs(y) > Math.abs(x)) {
        drag.current = null
        return
      }
      d.moved = true
    }
    d.dx = x
    setDx(x)
  }
  const onEnd = (e: PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    drag.current = null
    if (!d?.moved) return
    // 키보드로 누른 클릭은 pointerdown 없이 오므로 시간으로 푼다.
    dragged.current = true
    setTimeout(() => {
      dragged.current = false
    }, 50)
    if (Math.abs(d.dx) > e.currentTarget.offsetWidth * 0.2) move(d.dx < 0 ? 1 : -1)
    setDx(0)
  }
  const offset = sliding ? (sliding > 0 ? 'calc(-200% - 20px)' : '0px') : `calc(-100% - 10px + ${dx}px)`

  return (
    <>
      {/* 넘기면 화면 읽기가 새 날짜를 읽어 준다. */}
      <h2 className="cal-pop-title" aria-live="polite">
        {formatDate(date)} <small>{relDay(date)}</small>
      </h2>
      <div className="cal-pop-view">
        <div
          key={date}
          className="cal-pop-track"
          style={{ transform: `translateX(${offset})`, transition: dx ? 'none' : undefined }}
          onPointerDown={(e) => (drag.current = { x: e.clientX, y: e.clientY, dx: 0, moved: false })}
          onPointerMove={onMove}
          onPointerUp={onEnd}
          onPointerCancel={onEnd}
          onPointerLeave={onEnd}
          onClickCapture={(e) => {
            if (dragged.current) e.stopPropagation()
          }}
        >
          {[-1, 0, 1].map((k) => {
            const day = addDays(date, k)
            const { tasks, programs } = dayPlans(plans, day)
            return (
              // 이웃 날 카드는 밀 때만 보이고 누르거나 읽을 수 없다.
              <div key={day} className="cal-pop-card" aria-hidden={k !== 0 || undefined} inert={k !== 0}>
                {!tasks.length && !programs.length && <p className="pop-none">이 날은 일정이 없어요</p>}
                {tasks.length > 0 && <p className="pop-sub">준비할 일</p>}
                {tasks.map((t) => (
                  <TaskRow key={`${t.program.id}-${t.task.no}`} {...t} onToggle={onToggle} />
                ))}
                {programs.length > 0 && <p className="pop-sub">모집 중인 프로그램</p>}
                {programs.map((p) => (
                  <ProgramRow key={p.id} program={p} goTo={goTo} />
                ))}
              </div>
            )
          })}
        </div>
        <button type="button" className="pop-nav" aria-label="전날" onClick={() => move(-1)}>
          {BACK}
        </button>
        <button type="button" className="pop-nav next" aria-label="다음 날" onClick={() => move(1)}>
          {BACK}
        </button>
      </div>
      {date !== today() && (
        <button
          type="button"
          className="cal-pop-foot"
          onClick={(e) => {
            // 누른 버튼이 사라지므로 초점을 창으로 옮긴다. 넘어가는 중이면 그 넘기기는 취소한다.
            e.currentTarget.closest<HTMLElement>('[role="dialog"]')?.focus()
            clearTimeout(timer.current)
            swap('calDay', { date: today() })
          }}
        >
          {BACK}오늘로 돌아가기
        </button>
      )}
    </>
  )
}
