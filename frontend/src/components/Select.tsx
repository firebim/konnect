import { useId, useRef } from 'react'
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
  // 목록 밖의 값(해가 바뀌어 사라진 연도)도 칸에는 적는다.
  const text = current >= 0 && value !== null ? rows[current].label : value !== null ? String(value) : (placeholder ?? empty ?? '')
  const unpicked = value === null && placeholder !== undefined

  return (
    <>
      <button
        type="button"
        role="combobox"
        className={['select-btn', className, unpicked && 'unpicked'].filter(Boolean).join(' ')}
        aria-haspopup="listbox"
        aria-expanded={sheet.open}
        aria-controls={sheet.open ? listId : undefined}
        {...aria}
        onClick={() => {
          picked.current = null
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
          if (p) (onChange as (v: V | null) => void)(p.value)
        }}
      >
        <div className="sel-list" role="listbox" id={listId} aria-label={title}>
          {rows.map((r, i) => (
            <button
              key={r.value ?? ''}
              type="button"
              role="option"
              className="sel-opt"
              aria-selected={i === current}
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
