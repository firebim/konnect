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

// 졸업 예정 시점의 처음 값: 오늘 뒤에 오는 가장 가까운 2월이나 8월(DIFF-228). 이번 달은 치지 않는다.
export function nextGradPlan(): GradPlan {
  const [year, month] = today().split('-').map(Number)
  return month < 2 ? { year, term: 2 } : month < 8 ? { year, term: 8 } : { year: year + 1, term: 2 }
}

// 해가 바뀌어 저장된 연도가 목록 밖이거나 시점이 비었으면 보이는 값으로 맞춘다. 내 정보 항목 창은 연 값을 이것으로 맞춰 둔다.
export function fitGradPlan(gradPlan: GradPlan | null): GradPlan {
  const year = thisYear()
  const plan = gradPlan ?? nextGradPlan()
  return { ...plan, year: Math.min(Math.max(plan.year, year), year + 3) }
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
  // 달만 바꿔도 보이는 연도로 보낸다. 손대지 않으면 연 쪽의 값은 그대로라, 졸업예정인데 비어 있는 값으로 열지 않는 것은
  // 연 쪽이 맡는다.
  const shown = fitGradPlan(gradPlan)
  return (
    <div className="field">
      <span className="label" id={id}>
        학사상태{REQ}
      </span>
      <Chips
        options={STATUSES}
        picked={[status]}
        labelledBy={id}
        onPick={(s) => onChange(s, s === '졸업예정' ? shown : null)}
      />
      {status === '졸업예정' && (
        <div className="field">
          <span className="label">졸업 예정 시점</span>
          {/* 연도는 올해부터 3년 뒤까지(DIFF-227) */}
          <div className="input-row">
            <select
              className="input"
              aria-label="졸업 예정 연도"
              value={shown.year}
              onChange={(e) => onChange(status, { ...shown, year: +e.target.value })}
            >
              {[year, year + 1, year + 2, year + 3].map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
            <select
              className="input"
              aria-label="졸업 예정 달"
              value={shown.term}
              onChange={(e) => onChange(status, { ...shown, term: +e.target.value as GradPlan['term'] })}
            >
              <option value={2}>2월</option>
              <option value={8}>8월</option>
            </select>
          </div>
        </div>
      )}
    </div>
  )
}

// 온보딩의 '몇 학기 차 / 입학년도' 한 줄. 값은 적은 글자 그대로다.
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
  const a = useCheck(adm, onAdm, check.admYear)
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
        <input className="input" inputMode="numeric" maxLength={4} placeholder="예: 2023" aria-label="입학년도" aria-required {...a.input} />
        <span className="unit">년</span>
      </div>
      {s.error}
      {a.error}
      <p className="label" id={hint}>
        휴학 중이면 돌아가서 다닐 학기를 적어 주세요
      </p>
    </div>
  )
}

// 내 정보 항목 창의 재학생 입학년도(3-10절 표). 안내는 창이 제목 아래에 둔다.
export function AdmYearField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const id = useId()
  const c = useCheck(value, onChange, check.admYear)
  return (
    <div className="field">
      <label htmlFor={id}>입학년도{REQ}</label>
      <div className="input-row">
        <input className="input" id={id} inputMode="numeric" maxLength={4} placeholder="예: 2023" aria-required {...c.input} />
        <span className="unit">년</span>
      </div>
      {c.error}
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
