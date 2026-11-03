import { useEffect, useId, useState, type ChangeEvent, type ReactNode } from 'react'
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

// 마이페이지 묶음 제목 앞 그림과 기록이 없을 때의 시계 그림(시안 10/25 최종안 GROUP_ICON·CLOCK_IC). 눈으로만 보여서 화면 읽기에서는 뺀다.
const gIc = (d: ReactNode) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {d}
  </svg>
)
export const GROUP_ICON: Record<string, ReactNode> = {
  활동: gIc(
    <>
      <path d="M9 6h11M9 12h11M9 18h11" />
      <path d="M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2" />
    </>,
  ),
  학적: gIc(
    <>
      <path d="M12 4L2 9l10 5 10-5-10-5z" />
      <path d="M6 11.5V16c0 1.5 2.7 3 6 3s6-1.5 6-3v-4.5" />
    </>,
  ),
  성적: gIc(<path d="M4 20V11M10 20V5M16 20v-7M21 20H3" />),
  장학: gIc(
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M14.5 9.2c-.5-.8-1.4-1.2-2.5-1.2-1.4 0-2.5.8-2.5 1.9 0 2.6 5 1.5 5 4.2 0 1.1-1.1 1.9-2.5 1.9-1.1 0-2-.4-2.5-1.2M12 6.5V8M12 16v1.5" />
    </>,
  ),
  관심: gIc(<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z" />),
  기록: gIc(
    <>
      <path d="M3 17l6-6 4 4 8-8" />
      <path d="M15 7h6v6" />
    </>,
  ),
  경력: gIc(
    <>
      <rect x="3" y="7" width="18" height="13" rx="2" />
      <path d="M8 7V5a2 2 0 012-2h4a2 2 0 012 2v2M3 13h18" />
    </>,
  ),
  알림: gIc(
    <>
      <path d="M6 9a6 6 0 0112 0c0 5 2 6.5 2 6.5H4S6 14 6 9z" />
      <path d="M10 19a2 2 0 004 0" />
    </>,
  ),
}
export const CLOCK_IC = gIc(
  <>
    <path d="M3.5 12a8.5 8.5 0 102.5-6M3.5 4.5V8H7" />
    <path d="M12 8v4.5l3 2" />
  </>,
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
  // 값을 바로 받는 고르기 칸(Select)은 이 함수로 바꾼다.
  const pick = (v: string) => {
    setTouched(true)
    onChange(v)
  }
  return {
    pick,
    input: {
      value,
      onChange: (e: ChangeEvent<HTMLInputElement>) => pick(e.target.value),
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
