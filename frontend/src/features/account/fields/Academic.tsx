import { useId } from 'react'
import type { AcademicStatus, GradPlan } from '../../../api/types.ts'
import { today } from '../../../lib/date.ts'
import { check, thisYear } from '../validate.ts'
import { Chips, REQ, useCheck } from './common.tsx'

// 학적 칸(account 3-5절, 3-10절 표, 시안 konnect_ui.html:1581, 2082-2101, 2430). 값은 연 쪽(온보딩·내 정보 항목 창)이 들고 있다.

export function NameField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const id = useId()
  const c = useCheck(value, onChange, check.name)
  return (
    <div className="field">
      <label htmlFor={id}>이름{REQ}</label>
      <input className="input" id={id} autoComplete="name" maxLength={20} placeholder="예: 홍길동" aria-required {...c.input} />
      {c.error}
    </div>
  )
}

const STATUSES: readonly AcademicStatus[] = ['재학', '휴학', '졸업예정']
const TERMS: readonly GradPlan['term'][] = [2, 8]

// 졸업 예정 시점의 처음 값: 오늘 뒤에 오는 가장 가까운 2월이나 8월(DIFF-228). 이번 달은 치지 않는다.
export function nextGradPlan(): GradPlan {
  const [year, month] = today().split('-').map(Number)
  return month < 2 ? { year, term: 2 } : month < 8 ? { year, term: 8 } : { year: year + 1, term: 2 }
}

// 졸업예정이 아니면 졸업 예정 시점은 null이다(서버도 비운다, 4-6절).
export function StatusField({
  status,
  gradPlan,
  onChange,
}: {
  status: AcademicStatus
  gradPlan: GradPlan | null
  onChange: (status: AcademicStatus, gradPlan: GradPlan | null) => void
}) {
  const id = useId()
  const year = thisYear()
  // 이미 지난 시점은 고르지 못한다. 첫 시점이 올해 8월이면 올해는 8월뿐이다.
  const first = nextGradPlan()
  const years = Array.from({ length: year + 3 - first.year + 1 }, (_, i) => first.year + i)
  const terms = (y: number) => (y === first.year ? TERMS.filter((t) => t >= first.term) : TERMS)
  // 해가 바뀌어 저장된 시점이 목록 밖이거나 시점이 비었으면 보이는 값으로 맞춘다. 달만 바꿔도 보이는 시점으로 보낸다.
  // 손대지 않으면 연 쪽의 값은 그대로라, 졸업예정인데 비어 있는 값으로 열지 않는 것은 연 쪽이 맡는다.
  const plan = gradPlan ?? first
  const shownYear = Math.min(Math.max(plan.year, first.year), year + 3)
  const shown = { year: shownYear, term: terms(shownYear).includes(plan.term) ? plan.term : first.term }
  return (
    <div className="field">
      <span className="label" id={id}>
        학사상태{REQ}
      </span>
      <Chips
        options={STATUSES}
        picked={[status]}
        labelledBy={id}
        // 이미 고른 칩을 다시 누르면 아무것도 바꾸지 않는다(지난 시점을 올해로 옮겨 저장하지 않게, account 3-16절)
        onPick={(s) => s !== status && onChange(s, s === '졸업예정' ? shown : null)}
      />
      {status === '졸업예정' && (
        <div className="field">
          <span className="label">졸업 예정 시점</span>
          {/* 연도는 첫 시점의 해부터 올해로부터 3년 뒤까지(DIFF-227) */}
          <div className="input-row">
            <select
              className="input"
              aria-label="졸업 예정 연도"
              value={shown.year}
              onChange={(e) => {
                const y = +e.target.value
                onChange(status, { year: y, term: terms(y).includes(shown.term) ? shown.term : first.term })
              }}
            >
              {years.map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
            <select
              className="input"
              aria-label="졸업 예정 달"
              value={shown.term}
              onChange={(e) => onChange(status, { ...shown, term: +e.target.value as GradPlan['term'] })}
            >
              {terms(shown.year).map((t) => (
                <option key={t} value={t}>
                  {t}월
                </option>
              ))}
            </select>
          </div>
        </div>
      )}
    </div>
  )
}

// 재학생 입학년도 고르기: 올해부터 1990년까지, 최신 연도가 위. 처음엔 흐린 '선택'이고 고른 뒤에는 되돌리지 못한다.
function AdmSelect({ value, onChange, ...rest }: { value: string; onChange: (v: string) => void; id?: string; 'aria-label'?: string }) {
  const year = thisYear()
  return (
    <select
      className={value ? 'input' : 'input unpicked'}
      value={value}
      aria-required
      onChange={(e) => onChange(e.target.value)}
      {...rest}
    >
      <option value="" disabled hidden>
        선택
      </option>
      {Array.from({ length: year - 1990 + 1 }, (_, i) => year - i).map((y) => (
        <option key={y}>{y}</option>
      ))}
    </select>
  )
}

// 온보딩의 '몇 학기 차 / 입학년도' 한 줄. 학기는 적은 글자 그대로이고, 입학년도는 고른 연도다.
export function SemAdmField({
  sem,
  adm,
  onSem,
  onAdm,
}: {
  sem: string
  adm: string
  onSem: (v: string) => void
  onAdm: (v: string) => void
}) {
  const id = useId()
  const hint = useId()
  const s = useCheck(sem, onSem, check.semesterNow, hint)
  return (
    <div className="field" role="group" aria-labelledby={id}>
      <span className="label" id={id}>
        몇 학기 차 / 입학년도{REQ}
      </span>
      <div className="input-row sem-adm">
        <input className="input sem" inputMode="numeric" maxLength={1} placeholder="예: 5" aria-label="몇 학기 차" aria-required {...s.input} />
        <span className="unit">학기</span>
        <span className="slash" aria-hidden="true">
          /
        </span>
        <AdmSelect aria-label="입학년도" value={adm} onChange={onAdm} />
        <span className="unit">년</span>
      </div>
      {s.error}
      <p className="label" id={hint}>
        휴학 중이면 돌아가서 다닐 학기를 적어 주세요
      </p>
    </div>
  )
}

// 내 정보 항목 창의 재학생 입학년도(3-10절 표). 안내는 창이 제목 아래에 둔다.
export function AdmYearField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>입학년도{REQ}</label>
      <div className="input-row">
        <AdmSelect id={id} value={value} onChange={onChange} />
        <span className="unit">년</span>
      </div>
    </div>
  )
}

// 내 정보의 이수 학기 0~8. 끝에서는 버튼을 흐리게만 해 초점이 빠지지 않게 한다.
export function SemesterStepper({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const step = (d: number) => {
    if (value + d >= 0 && value + d <= 8) onChange(value + d)
  }
  return (
    <div className="stepper">
      <button type="button" aria-label="한 학기 줄이기" aria-disabled={value <= 0} onClick={() => step(-1)}>
        −
      </button>
      <b aria-live="polite">
        {value}
        <small>학기</small>
      </b>
      <button type="button" aria-label="한 학기 늘리기" aria-disabled={value >= 8} onClick={() => step(1)}>
        +
      </button>
    </div>
  )
}
