import { useId, useRef, useState, type CSSProperties } from 'react'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import { CAL_COLORS, type CalColor, type MyCalItem } from '../../lib/myCal.ts'
import '../../styles/board.css' // .bw-in
import '../../styles/fields.css' // .field·.chips·.input

type Args = { date: string }
export type NewItem = Omit<MyCalItem, 'id' | 'done'>

// 그림은 시안 v2의 것이다(I.check).
const CHECK = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
    <path d="M5 12l5 5L20 7" />
  </svg>
)
const KINDS = { event: '일정', todo: '할 일' } as const

export const useCalAdd = () => useSheet<Args>('calAdd').show

// 일정·할 일 추가 창(F93, 시안 v2 calAdd). 달력의 ＋(오늘)나 날짜 창의 '이 날에 추가'(그 날)가 연다. 칸은 창 안에만 있어 열 때마다 비어 있다.
// onAdd가 거절하면(100개가 참) 창을 그대로 둔다. years는 달력에서 고를 수 있는 처음·마지막 해다.
export function CalAddSheet({ years, onAdd }: { years: [number, number]; onAdd: (item: NewItem) => boolean }) {
  const { args, close } = useSheet<Args>('calAdd')
  return (
    <Sheet name="calAdd" title="일정·할 일 추가">
      {args && <Form start={args.date} years={years} close={close} onAdd={onAdd} />}
    </Sheet>
  )
}

function Form({ start, years, close, onAdd }: { start: string; years: [number, number]; close: () => void; onAdd: (item: NewItem) => boolean }) {
  const [kind, setKind] = useState<NewItem['kind']>('event')
  const [title, setTitle] = useState('')
  const [date, setDate] = useState(start)
  const [time, setTime] = useState('')
  const [color, setColor] = useState<CalColor>('mine')
  const titleRef = useRef<HTMLInputElement>(null)
  const dateRef = useRef<HTMLInputElement>(null)
  const id = useId()
  const [min, max] = [`${years[0]}-01-01`, `${years[1]}-12-31`]
  const todo = kind === 'todo'

  function save() {
    if (!title.trim()) {
      titleRef.current?.focus()
      return toast('제목을 적어 주세요')
    }
    // 달력에서 고를 수 없는 해는 넣어도 보이지 않고 지울 수도 없으므로 받지 않는다.
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date < min || date > max) {
      dateRef.current?.focus()
      return toast('날짜를 골라 주세요')
    }
    if (onAdd({ kind, title: title.trim(), date, time: todo ? '' : time, color })) close()
  }

  return (
    <>
      <div className="field">
        <span className="label" id={`${id}-kind`}>
          종류
        </span>
        <div className="chips" role="group" aria-labelledby={`${id}-kind`}>
          {(Object.keys(KINDS) as (keyof typeof KINDS)[]).map((k) => (
            <button key={k} type="button" className="chip" aria-pressed={kind === k} onClick={() => setKind(k)}>
              {KINDS[k]}
            </button>
          ))}
        </div>
      </div>
      <div className="field">
        <label htmlFor={`${id}-title`}>제목</label>
        <input
          ref={titleRef}
          id={`${id}-title`}
          className="input bw-in"
          maxLength={40}
          autoFocus
          placeholder={todo ? '예: 자기소개서 초안 쓰기' : '예: 학회 정기 모임'}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>
      <div className="cal-add-row">
        <div className="field">
          <label htmlFor={`${id}-date`}>날짜</label>
          <input ref={dateRef} id={`${id}-date`} className="input bw-in" type="date" min={min} max={max} value={date} onChange={(e) => setDate(e.target.value)} />
        </div>
        {!todo && (
          <div className="field">
            <label htmlFor={`${id}-time`}>시간 (선택)</label>
            <input id={`${id}-time`} className="input bw-in" type="time" value={time} onChange={(e) => setTime(e.target.value)} />
          </div>
        )}
      </div>
      <div className="field">
        <span className="label" id={`${id}-color`}>
          색상
        </span>
        <div className="cal-colors" role="radiogroup" aria-labelledby={`${id}-color`}>
          {CAL_COLORS.map(([k, name, cat]) => (
            <button
              key={k}
              type="button"
              className="cal-color"
              role="radio"
              style={{ '--f': `var(--f-${k})` } as CSSProperties}
              aria-checked={color === k}
              aria-label={`${name}${cat ? ` (${cat} 색)` : ''}`}
              title={`${name}${cat ? ` · ${cat}` : ''}`}
              onClick={() => setColor(k)}
            >
              {CHECK}
            </button>
          ))}
        </div>
      </div>
      <div className="confirm-actions">
        <button type="button" className="cta weak" onClick={close}>
          취소
        </button>
        <button type="button" className="cta" onClick={save}>
          추가
        </button>
      </div>
    </>
  )
}
