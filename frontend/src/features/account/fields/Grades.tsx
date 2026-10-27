import { useId, type InputHTMLAttributes } from 'react'
import type { LangType, Langs } from '../../../api/types.ts'
import { Select } from '../../../components/Select.tsx'
import { check, checkLang } from '../validate.ts'
import { Chips, useCheck } from './common.tsx'

// 성적과 장학 칸(account 3-5절, 3-10절 표, 4-6절, 시안 konnect_ui.html:1328-1333, 2075-2108, 2112).
// [선택] 지원 조건 판단용 정보(opt_info)로 받는 칸이라 필수 별이 없다. 값은 연 쪽이 들고 있고, 학점·이수학점은 적은 글자 그대로다.

type Field<T> = { value: T; onChange: (v: T) => void }

// 이름과 단위가 붙은 숫자 칸 하나
function NumField({
  label,
  unit,
  check,
  shown,
  hint,
  value,
  onChange,
  ...input
}: Field<string> & { label: string; unit: string; check: (v: string) => string | null; shown?: boolean; hint?: string } & Pick<
    InputHTMLAttributes<HTMLInputElement>,
    'inputMode' | 'maxLength' | 'placeholder'
  >) {
  const id = useId()
  const hintId = useId()
  const c = useCheck(value, onChange, check, hint ? hintId : undefined, shown)
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="input-row">
        <input className="input" id={id} {...input} {...c.input} />
        <span className="unit">{unit}</span>
      </div>
      {c.error}
      {hint && (
        <p className="label" id={hintId}>
          {hint}
        </p>
      )}
    </div>
  )
}

// 평균 학점과 직전 학기 이수학점. 내 정보 항목 창은 안내를 창 제목 아래에 두고, 온보딩은 칸 아래에 hint로 둔다.
type Extra = Hint & Pick<InputHTMLAttributes<HTMLInputElement>, 'placeholder'>
export const GpaField = (p: Field<string> & Extra) => (
  <NumField label="평균 학점" unit="/ 4.5" inputMode="decimal" maxLength={4} check={check.gpa} {...p} />
)
export const CreditsField = (p: Field<string> & Extra) => (
  <NumField label="직전 학기 이수학점" unit="학점" inputMode="numeric" maxLength={2} placeholder="예: 18" check={check.credits} {...p} />
)

export const LANG_TYPES: readonly LangType[] = ['TOEIC', 'TOEFL iBT', 'IELTS', 'TOEIC Speaking', 'OPIc']
// 고르기로 받는 성적. 처음엔 '선택'이다.
const LANG_PICK = {
  IELTS: { unit: '밴드', options: ['4.0', '4.5', '5.0', '5.5', '6.0', '6.5', '7.0', '7.5', '8.0', '8.5', '9.0'] },
  OPIc: { unit: '등급', options: ['AL', 'IH', 'IM3', 'IM2', 'IM1', 'IL', 'NH', 'NM', 'NL'] },
}

function PickRow({
  label,
  unit,
  options,
  check,
  value,
  onChange,
}: Field<string> & { label: string; unit: string; options: string[]; check: (v: string) => string | null }) {
  const id = useId()
  const c = useCheck(value, onChange, check, undefined, true)
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="input-row">
        <Select
          className="input"
          id={id}
          title={label}
          placeholder="선택"
          empty="선택"
          options={options.map((o) => ({ value: o, label: o }))}
          value={value || null}
          onChange={(v) => c.pick(v ?? '')}
          aria-invalid={c.input['aria-invalid']}
          aria-describedby={c.input['aria-describedby']}
        />
        <span className="unit">{unit}</span>
      </div>
      {c.error}
    </div>
  )
}

// 어학 성적. 종류 칩을 여러 개 고르고, 고른 종류마다 칩 순서대로 점수 줄을 둔다. 칩을 다시 누르면 그 종류를 지운다.
// 막 고른 종류의 점수는 비어 있고 바로 빨간 안내를 보인다. 적거나 골라야 저장된다(시안의 예시 점수는 채우지 않는다).
export function LangField({ value, onChange }: Field<Langs>) {
  const id = useId()
  const picked = LANG_TYPES.filter((t) => t in value)
  const pick = (t: LangType) => {
    const { [t]: _, ...rest } = value
    onChange(t in value ? rest : { ...value, [t]: '' })
  }
  return (
    <div className="field">
      <span className="label" id={id}>
        어학 성적
      </span>
      <Chips options={LANG_TYPES} picked={picked} labelledBy={id} onPick={pick} />
      {picked.map((t) => {
        const row = {
          label: t,
          check: (v: string) => checkLang(t, v),
          value: value[t] ?? '',
          onChange: (v: string) => onChange({ ...value, [t]: v }),
        }
        return t === 'IELTS' || t === 'OPIc' ? (
          <PickRow key={t} {...row} {...LANG_PICK[t]} />
        ) : (
          <NumField key={t} {...row} unit="점" inputMode="numeric" maxLength={3} shown />
        )
      })}
    </div>
  )
}

// TOPIK. 0은 '아직 없어요'이고, 아무것도 고르지 않은 null은 입력 안 함이다(4-6절).
const TOPIK: readonly number[] = [0, 1, 2, 3, 4, 5, 6]

export function TopikField({ value, onChange }: { value: number | null; onChange: (v: number) => void }) {
  const id = useId()
  return (
    <div className="field">
      <span className="label" id={id}>
        한국어능력(TOPIK)
      </span>
      <Chips
        options={TOPIK}
        picked={value === null ? [] : [value]}
        labelledBy={id}
        onPick={onChange}
        label={(n) => (n ? `${n}급` : '아직 없어요')}
      />
    </div>
  )
}

// hint는 온보딩이 칸 아래에 두는 작은 안내다(시안 konnect_ui.html:2095, 2108). 내 정보 항목 창은 안내를 창 제목 아래에 둔다.
type Hint = { hint?: string }

export function IncomeField({ value, onChange, hint }: Field<number | null> & Hint) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>소득분위</label>
      <div className="input-row">
        <Select
          className="input"
          id={id}
          title="소득분위"
          empty="입력 안 함"
          options={[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => ({ value: n, label: String(n) }))}
          value={value}
          aria-describedby={hint && `${id}-hint`}
          onChange={onChange}
        />
        <span className="unit">분위</span>
      </div>
      {hint && (
        <p className="label" id={`${id}-hint`}>
          {hint}
        </p>
      )}
    </div>
  )
}

const SCHOLARSHIPS: readonly string[] = ['국가장학금', '교내 성적장학금', '교내 근로장학금', '외부 장학금']

export function ScholarshipsField({ value, onChange, hint }: Field<string[]> & Hint) {
  const id = useId()
  return (
    <div className="field">
      <span className="label" id={id}>
        기존 수혜 장학금
      </span>
      <Chips
        options={SCHOLARSHIPS}
        picked={value}
        labelledBy={id}
        describedBy={hint && `${id}-hint`}
        onPick={(s) => onChange(value.includes(s) ? value.filter((x) => x !== s) : [...value, s])}
      />
      {hint && (
        <p className="label" id={`${id}-hint`}>
          {hint}
        </p>
      )}
    </div>
  )
}
