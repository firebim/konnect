import { useId, useRef, useState, type KeyboardEvent } from 'react'
import { Sheet, useSheet } from './Sheet.tsx'
import '../styles/select.css'

// 고르기 칸. 칸을 누르면 아래에서 올라오는 목록 창이 뜨고, 선택지를 누르면 값을 알리고 창이 닫힌다.
// 브라우저의 기본 목록(<select>)은 모양을 바꿀 수 없고 아이폰은 돌리는 휠이 떠서, 앱의 창(Sheet)으로 대신한다.
// 창은 브라우저 기록에 올라 휴대폰 뒤로가기로 닫히고, 다른 창 위에서도 열린다.
export type SelectOption<V extends string | number> = { value: V; label: string }

type Base<V extends string | number> = {
  options: readonly SelectOption<V>[]
  // 고른 값. 고른 것이 없으면 null이다.
  value: V | null
  // 창 제목
  title: string
  // 고른 값이 없을 때 칸에 보이는 흐린 글자
  placeholder?: string
  id?: string
  // 칸 모양을 더하는 클래스. 글자 칸 모양이면 'input'이다.
  className?: string
  'aria-label'?: string
  'aria-required'?: boolean
  'aria-describedby'?: string
  'aria-invalid'?: boolean
}

// empty는 목록 맨 앞에 두는 '값을 비우는 줄'의 이름이다('선택', '입력 안 함'). 줄을 두면 null을 알릴 수 있다.
export type SelectProps<V extends string | number> = Base<V> &
  ({ empty?: undefined; onChange: (value: V) => void } | { empty: string; onChange: (value: V | null) => void })

const CHECK = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
    <path d="M5 12l5 5L20 7" />
  </svg>
)

export function Select<V extends string | number>({ options, value, title, placeholder, empty, className, onChange, ...aria }: SelectProps<V>) {
  const name = `select${useId()}`
  const listId = useId()
  const sheet = useSheet(name)
  // 누른 선택지. 창이 닫힌 뒤에 알려서, 알린 값이 화면을 옮기거나 바꿔도 창을 닫는 기록 되돌리기와 겹치지 않는다.
  const picked = useRef<{ value: V | null } | null>(null)

  const rows: { value: V | null; label: string }[] = [...(empty === undefined ? [] : [{ value: null, label: empty }]), ...options]
  const current = rows.findIndex((r) => r.value === value)
  // Tab으로 들어가는 줄 하나. 열 때는 고른 줄(없으면 첫 줄)이고, 화살표로 옮기면 따라간다. 나머지 줄은 Tab에서 건너뛴다.
  const [tab, setTab] = useState(0)

  // 화살표·Home·End로 줄을 옮긴다. 줄이 많은 입학년도(1990~)를 Tab으로 하나씩 지나지 않게 한다.
  const move = (e: KeyboardEvent<HTMLElement>) => {
    const items = [...e.currentTarget.querySelectorAll<HTMLElement>('[role="option"]')]
    const at = items.indexOf(document.activeElement as HTMLElement)
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: items.length - 1 }[e.key]
    if (to === undefined) return
    e.preventDefault()
    items[Math.min(Math.max(to, 0), items.length - 1)]?.focus()
  }
  // 목록 밖의 값(해가 바뀌어 사라진 연도)도 칸에는 적는다.
  const text = current >= 0 && value !== null ? rows[current].label : value !== null ? String(value) : (placeholder ?? empty ?? '')
  const unpicked = value === null && placeholder !== undefined

  return (
    <>
      <button
        type="button"
        role="combobox"
        className={['select-btn', className, unpicked && 'unpicked'].filter(Boolean).join(' ')}
        aria-haspopup="dialog"
        aria-expanded={sheet.open}
        aria-controls={sheet.open ? listId : undefined}
        {...aria}
        onClick={(e) => {
          picked.current = null
          setTab(Math.max(current, 0))
          // 사파리와 아이폰은 단추를 눌러도 초점이 오지 않는다. 창이 닫힐 때 이 칸으로 돌아오도록 초점을 먼저 준다.
          e.currentTarget.focus()
          sheet.show()
        }}
      >
        {text}
      </button>
      <Sheet
        name={name}
        title={title}
        onClose={() => {
          const p = picked.current
          picked.current = null
          // 고른 줄을 다시 눌러 닫는 것은 값이 바뀐 것이 아니다. 알리면 호출한 곳이 딸린 값(업종 '기타' 글, 지난 졸업 시점)을 덮어쓴다.
          if (p && p.value !== value) (onChange as (v: V | null) => void)(p.value)
        }}
      >
        <div className="sel-list" role="listbox" id={listId} aria-label={title} onKeyDown={move}>
          {rows.map((r, i) => (
            <button
              key={r.value ?? ''}
              type="button"
              role="option"
              className="sel-opt"
              aria-selected={i === current}
              tabIndex={i === tab ? 0 : -1}
              onFocus={() => setTab(i)}
              // 고른 줄에 초점을 두어 목록이 길어도 그 줄이 보이고, 키보드로 이어서 고른다. 고른 것이 없으면 첫 줄이다.
              autoFocus={i === Math.max(current, 0)}
              onClick={() => {
                picked.current = { value: r.value }
                sheet.close()
              }}
            >
              {r.label}
              {i === current && CHECK}
            </button>
          ))}
        </div>
      </Sheet>
    </>
  )
}
