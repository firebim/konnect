import { useId, useState } from 'react'
import type { College } from '../../../api/types.ts'
import { CATEGORIES } from '../../../lib/category.ts'
import { Chips } from './common.tsx'

// 학과·신분·관심 분야·참여 목적 칸(account 3-5절, 3-10절 표, 4-6절, 시안 konnect_ui.html:1321-1326, 2087, 2092-2093, 2426).
// 값은 연 쪽(온보딩·내 정보 항목 창)이 들고 있다.

const toggle = <T,>(list: readonly T[], v: T): T[] => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v])

// 학과는 목록에서만 고른다. 검색 칸은 목록을 거르기만 한다. 목록은 GET /api/departments(6-11절)이고 연 쪽이 받아 넘긴다.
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
      <div className="combo-list">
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

// 신분(student.is_intl): false는 내국인, true는 유학생
export function IntlField({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) {
  const id = useId()
  return (
    <div className="field">
      <span className="label" id={id}>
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

const catName = (key: string) => CATEGORIES.find((c) => c.key === key)?.name ?? key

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
  return (
    <div className="field">
      <span className="label" id={id}>
        관심 분야
      </span>
      <Chips
        options={interestKeys(intl)}
        picked={value}
        labelledBy={id}
        label={catName}
        onPick={(k) => onChange(toggle(value, k))}
      />
    </div>
  )
}

const PURPOSES = ['진로 탐색', '프로젝트 경험', '취업 준비', '해외 경험', '장학·생활비', '전공 심화']

export function PurposesField({ value, onChange }: { value: readonly string[]; onChange: (v: string[]) => void }) {
  const id = useId()
  return (
    <div className="field">
      <span className="label" id={id}>
        참여 목적
      </span>
      <Chips options={PURPOSES} picked={value} labelledBy={id} onPick={(p) => onChange(toggle(value, p))} />
    </div>
  )
}
