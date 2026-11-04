import { useEffect, useId, useRef, useState } from 'react'
import { SOCIETIES, type College, type Society } from '../../../api/types.ts'
import { CATEGORIES } from '../../../lib/category.ts'
import { Chips, REQ } from './common.tsx'

// 학과·신분·관심 분야 칸(account 3-5절, 3-10절 표, 4-6절, 시안 konnect_ui.html:1321-1326, 2087, 2092-2093, 2426).
// 값은 연 쪽(온보딩·내 정보 항목 창)이 들고 있다.

const toggle = <T,>(list: readonly T[], v: T): T[] => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v])

// 학과는 목록에서만 고른다. 검색 칸은 목록을 거르기만 한다. 목록은 GET /api/departments(6-11절)이고 연 쪽이 다 받은 뒤에
// 이 칸을 그린다(빈 목록이면 '검색 결과가 없어요'가 보인다).
// 시안은 검색 칸을 누를 때만 뜨는 상자인데, 목록을 늘 보인다(시안과-다른-것 73번).
export function DeptField({
  value,
  colleges,
  onChange,
}: {
  value: string | null
  colleges: readonly College[]
  onChange: (v: string) => void
}) {
  const id = useId()
  const [q, setQ] = useState('')
  const list = useRef<HTMLDivElement>(null)
  // 열 때 지금 학과를 상자 가운데에 둔다. 상자는 다섯 줄쯤만 보여서 뒤쪽 단과대학의 학과는 가려져 있다.
  // scrollIntoView는 바깥의 창·문서까지 움직이므로 상자의 scrollTop만 맞춘다. 앞쪽 학과면 브라우저가 0에서 멈춘다.
  useEffect(() => {
    const box = list.current
    const picked = box?.querySelector('[aria-pressed="true"]')
    if (!box || !picked) return
    const b = box.getBoundingClientRect()
    const p = picked.getBoundingClientRect()
    box.scrollTop += p.top - b.top - (b.height - p.height) / 2
  }, [])
  const query = q.trim().toLowerCase()
  const hit = (s: string) => s.toLowerCase().includes(query)
  const groups = colleges
    .map((c) => ({ college: c.college, departments: hit(c.college) ? c.departments : c.departments.filter(hit) }))
    .filter((c) => c.departments.length)
  return (
    <div className="field">
      <label htmlFor={id}>학과</label>
      <input
        className="input"
        id={id}
        autoComplete="off"
        placeholder="학과를 검색하세요"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <div className="combo-list" ref={list}>
        {groups.map((c) => (
          <div key={c.college} className="combo-group" role="group" aria-label={c.college}>
            <span className="combo-group-label" aria-hidden="true">
              {c.college}
            </span>
            {c.departments.map((d) => (
              <button key={d} type="button" className="combo-item" aria-pressed={d === value} onClick={() => onChange(d)}>
                {d}
              </button>
            ))}
          </div>
        ))}
        {/* 알림 칸은 늘 그려 둬야 결과가 없어질 때 읽힌다(common.tsx useCheck와 같다) */}
        <p className="combo-empty" role="status">
          {groups.length ? '' : '검색 결과가 없어요'}
        </p>
      </div>
    </div>
  )
}

// 신분(student.is_intl): false는 내국인, true는 유학생. 내 정보 항목 창에서만 쓰고(온보딩은 묻지 않는다, 3-5절)
// 창 제목이 '신분'이라 칩만 보인다(시안 konnect_ui.html:2426). 이름은 읽어 주기만 한다.
export function IntlField({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) {
  const id = useId()
  return (
    <div className="field">
      <span id={id} hidden>
        신분
      </span>
      <Chips
        options={['내국인', '유학생']}
        picked={[value ? '유학생' : '내국인']}
        labelledBy={id}
        onPick={(v) => onChange(v === '유학생')}
      />
    </div>
  )
}

// 관심 분야의 카테고리 키. 내국인은 '한국어·문화'가 없고, 유학생은 '국제교류'가 없다(PLAN-406, 4-6절).
export const interestKeys = (intl: boolean): string[] =>
  CATEGORIES.filter((c) => c.key !== (intl ? 'intl' : 'kor')).map((c) => c.key)

export const catName = (key: string) => CATEGORIES.find((c) => c.key === key)?.name ?? key

export function InterestsField({
  intl,
  value,
  onChange,
}: {
  intl: boolean
  value: readonly string[]
  onChange: (v: string[]) => void
}) {
  const id = useId()
  const keys = interestKeys(intl)
  return (
    <div className="field">
      <span className="label" id={id}>
        관심 분야
      </span>
      {/* 지금 신분에 없는 키는 서버가 거절하므로(4-6절) 고를 때 뺀다 */}
      <Chips
        options={keys}
        picked={value}
        labelledBy={id}
        label={catName}
        onPick={(k) =>
          onChange(
            toggle(
              value.filter((v) => keys.includes(v)),
              k,
            ),
          )
        }
      />
    </div>
  )
}

// 소속 학회(v2-1106.md 3-1절, 시안 v2 F.society). 하나만 고르는 필수 칸이다. 온보딩과 학회 다시 묻는 창이 쓴다.
export function SocietyField({ value, onChange }: { value: Society | null; onChange: (v: Society) => void }) {
  const id = useId()
  return (
    <div className="field">
      <span className="label" id={id}>
        학회{REQ}
      </span>
      <Chips options={SOCIETIES} picked={value ? [value] : []} labelledBy={id} onPick={onChange} />
    </div>
  )
}

// 한 줄 소개(40자)·희망 진로(30자) 칸(v2-1106.md 3-1절, 시안 v2 PF.intro·PF.wish). 비워도 된다. 내 정보 항목 창이 쓴다.
export function ProfileTextField({
  label,
  max,
  placeholder,
  value,
  onChange,
}: {
  label: string
  max: number
  placeholder: string
  value: string
  onChange: (v: string) => void
}) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input className="input" id={id} maxLength={max} placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}
