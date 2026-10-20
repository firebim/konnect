import { useEffect, useId, useState, type ChangeEvent } from 'react'
import '../../../styles/fields.css'

// 온보딩과 내 정보 항목 창의 칸이 같이 쓰는 조각(account 3-5절, 3-10절, 시안 konnect_ui.html:2074-2080).

// 필수 칸 이름 뒤의 빨간 별. 읽어 주는 이름에는 넣지 않고 칸에 aria-required를 단다.
export const REQ = (
  <i className="req" aria-hidden="true">
    *
  </i>
)

// 누르면 창이 열리는 줄 끝의 '>'(마이페이지, 약관 및 정책 창)
export const CHEV = (
  <svg className="chev" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <path d="M9 18l6-6-6-6" />
  </svg>
)

// 칩 묶음. 하나만 고르는 칸도 여러 개 고르는 칸도 고른 값을 picked에 넣고, 누른 값을 onPick으로 받아 연 쪽이 정한다.
export function Chips<T extends string | number>({
  options,
  picked,
  onPick,
  labelledBy,
  describedBy,
  label = String,
}: {
  options: readonly T[]
  picked: readonly T[]
  onPick: (v: T) => void
  labelledBy: string
  describedBy?: string
  label?: (v: T) => string
}) {
  return (
    <div className="chips" role="group" aria-labelledby={labelledBy} aria-describedby={describedBy}>
      {options.map((o) => (
        <button key={o} type="button" className="chip" aria-pressed={picked.includes(o)} onClick={() => onPick(o)}>
          {label(o)}
        </button>
      ))}
    </div>
  )
}

// 글자 칸·고르기의 값 검사. 손대기 전에는 안내를 보이지 않는다(온보딩은 빈 칸으로 열린다). 손댄 뒤에는 적는 대로 다시 본다.
// hint는 칸 아래 작은 글씨의 id다. 빨간 안내와 함께 칸의 설명으로 잇는다.
// shown이면 처음부터 안내를 보인다(어학 종류 칩을 눌러 막 생긴 빈 점수 칸, 경력의 '기타'를 골라 막 생긴 글자 칸).
export function useCheck(
  value: string,
  onChange: (v: string) => void,
  check: (v: string) => string | null,
  hint?: string,
  shown = false,
) {
  const [touched, setTouched] = useState(false)
  // 알림 칸을 빈 채로 먼저 그린 뒤 안내를 채워야 칩을 누른 순간에 읽힌다.
  useEffect(() => {
    if (shown) setTouched(true)
  }, [shown])
  const id = useId()
  const error = touched ? check(value) : null
  return {
    input: {
      value,
      onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
        setTouched(true)
        onChange(e.target.value)
      },
      'aria-invalid': !!error,
      'aria-describedby': [hint, error && id].filter(Boolean).join(' ') || undefined,
    },
    // 알림 칸은 비어 있어도 늘 그려 둔다. 처음부터 있어야 안내가 생길 때 읽히고, status라 적는 소리를 끊지 않는다.
    error: (
      <p className="field-err" id={id} role="status">
        {error}
      </p>
    ),
  }
}
