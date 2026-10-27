import { useId, useRef } from 'react'
import type { Career, CareerPart, CareerStatus } from '../../../api/types.ts'
import { Select as ListSelect } from '../../../components/Select.tsx'
import { toast } from '../../../components/Toast.tsx'
import { check, thisYear } from '../validate.ts'
import { Chips, REQ, useCheck } from './common.tsx'

// 졸업생 학적과 경력 칸(account 3-6절, 3-10절 표, 4-6절, 시안 konnect_ui.html:2125-2146, 2446-2453, 2514-2518).
// 값은 연 쪽(온보딩·내 정보 항목 창)이 들고 있다.

// to년부터 from년까지 내림차순(최근 해부터)
const desc = (to: number, from: number) => Array.from({ length: to - from + 1 }, (_, i) => to - i)

// 고르기 칸. 처음에는 흐린 '선택'이다. 필수 칸은 고른 뒤 '선택'으로 되돌리지 못하고, 아니면 '선택'이 null이다.
function Select<T extends string | number>({
  options,
  value,
  onChange,
  required = false,
  ...rest
}: {
  options: readonly T[]
  value: T | null
  onChange: (v: T | null) => void
  required?: boolean
  title: string
  id?: string
  'aria-label'?: string
}) {
  const common = {
    ...rest,
    className: 'input',
    placeholder: '선택',
    'aria-required': required || undefined,
    options: options.map((o) => ({ value: o, label: String(o) })),
    value,
  }
  // 필수가 아니면 목록 맨 앞에 값을 비우는 '선택' 줄이 있다.
  return required ? <ListSelect {...common} onChange={onChange} /> : <ListSelect {...common} empty="선택" onChange={onChange} />
}

function YearField({
  label,
  years,
  value,
  onChange,
}: {
  label: string
  years: number[]
  value: number | null
  onChange: (v: number) => void
}) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>
        {label}
        {REQ}
      </label>
      <div className="input-row">
        <Select id={id} title={label} options={years} value={value} onChange={(v) => v !== null && onChange(v)} required />
        <span className="unit">년</span>
      </div>
    </div>
  )
}

// 입학년도는 1980년~작년, 졸업 연도는 입학년도 다음 해~올해다. 거꾸로 고르지 못하게 서로 거른다.
const admYears = (grad: number | null) => desc((grad ?? thisYear()) - 1, 1980)
const gradYears = (adm: number | null) => desc(thisYear(), (adm ?? 1980) + 1)

// 온보딩과 내 정보 항목 창의 졸업생 입학년도
export function AlumAdmField({ value, grad, onChange }: { value: number | null; grad: number | null; onChange: (v: number) => void }) {
  return <YearField label="입학년도" years={admYears(grad)} value={value} onChange={onChange} />
}

// 온보딩의 졸업년도. 졸업 달은 묻지 않는다(3-6절).
export function AlumGradField({ value, adm, onChange }: { value: number | null; adm: number | null; onChange: (v: number) => void }) {
  return <YearField label="졸업년도" years={gradYears(adm)} value={value} onChange={onChange} />
}

// 내 정보 항목 창의 졸업 시기: 연도와 2월·8월
export function GradTermField({
  year,
  term,
  adm,
  onChange,
}: {
  year: number
  term: 2 | 8
  adm: number
  onChange: (year: number, term: 2 | 8) => void
}) {
  const id = useId()
  return (
    <div className="field" role="group" aria-labelledby={id}>
      <span className="label" id={id}>
        졸업 시기{REQ}
      </span>
      <div className="input-row">
        <Select title="졸업 연도" aria-label="졸업 연도" options={gradYears(adm)} value={year} onChange={(y) => y !== null && onChange(y, term)} required />
        <ListSelect
          className="input"
          title="졸업 달"
          aria-label="졸업 달"
          options={[
            { value: 2, label: '2월' },
            { value: 8, label: '8월' },
          ]}
          value={term}
          onChange={(t) => onChange(year, t)}
        />
      </div>
    </div>
  )
}

const STATUSES: readonly CareerStatus[] = ['재직 중', '창업 또는 프리랜서', '취업 준비 중', '대학원 진학', '기타']
export const working = (s: CareerStatus | null) => s === '재직 중' || s === '창업 또는 프리랜서'
// 업종과 고르면 아래에 보일 예시
const INDUSTRIES: Record<string, string> = {
  'IT·플랫폼': '네이버, 카카오, 토스, 배달의민족 같은 서비스 기업',
  'IT 서비스·SI·컨설팅': '삼성SDS, LG CNS, 시스템 구축 기업',
  금융: '은행, 증권, 보험, 카드, 핀테크',
  '경영·전략 컨설팅': '전략, 회계법인, 경영 자문',
  '제조·전자·자동차': '반도체, 전자, 자동차, 화학',
  '유통·소비재·커머스': '백화점, 이커머스, 식품, 화장품, 패션',
  '미디어·콘텐츠·엔터': '방송, 게임, 광고대행사, 출판',
  '공공기관·공기업': '공기업, 정부기관, 공공 연구소',
  스타트업: '업종과 따로 표시하고 싶을 때',
  '교육·연구': '에듀테크, 학교, 연구기관',
  기타: '',
}
// 직무와 고르면 아래에 보일 설명
const JOBS: Record<string, string> = {
  기획: '서비스·상품 기획, PM/PO, 전략기획',
  데이터: '데이터 분석, 데이터 엔지니어, AI·머신러닝',
  개발: '프론트엔드, 백엔드, 앱, 인프라·보안',
  'IT 컨설팅·시스템': 'ERP·CRM 구축, IT 컨설팅, 시스템 운영',
  디자인: 'UX·UI, 브랜드·그래픽',
  마케팅: '퍼포먼스·그로스, 브랜드 마케팅, 콘텐츠',
  '영업·사업개발': 'B2B 영업, 제휴, 해외영업',
  경영지원: '인사(HR), 재무·회계, 총무, 법무',
  '금융 전문직': '투자·IB, 리스크관리, 자산운용, 애널리스트',
  'SCM·구매·물류': '구매, 물류, 생산관리',
  기타: '',
}
const YEARS = ['1~3년 차', '4~7년 차', '8년 차 이상']
const NO_PART: CareerPart = { industry: null, industry_etc: null, jobs: [], job_etc: null }

// '기타'를 고르면 나오는 글자 칸. 반드시 적어야 하는 칸이 빈 채로 생기므로 처음부터 안내를 보인다(3-10절).
function EtcInput({ label, placeholder, value, onChange }: { label: string; placeholder: string; value: string | null; onChange: (v: string) => void }) {
  const c = useCheck(value ?? '', onChange, check.etc, undefined, true)
  return (
    <>
      <input className="input" aria-label={label} placeholder={placeholder} maxLength={30} aria-required {...c.input} />
      {c.error}
    </>
  )
}

// 업종·직무(지금 경력과 이전 경력이 같이 쓴다). '기타'를 고르지 않게 되면 적은 글도 지운다.
function PartFields<P extends CareerPart>({ value, onChange }: { value: P; onChange: (v: P) => void }) {
  const ind = useId()
  const job = useId()
  const pickJob = (j: string) => {
    if (value.jobs.includes(j)) onChange({ ...value, jobs: value.jobs.filter((x) => x !== j), job_etc: j === '기타' ? null : value.job_etc })
    else if (value.jobs.length < 2) onChange({ ...value, jobs: [...value.jobs, j] })
    else toast('직무는 2개까지 고를 수 있어요')
  }
  return (
    <>
      <div className="field">
        <label htmlFor={ind}>업종</label>
        <Select id={ind} title="업종" options={Object.keys(INDUSTRIES)} value={value.industry} onChange={(v) => onChange({ ...value, industry: v, industry_etc: null })} />
        {value.industry === '기타' ? (
          <EtcInput label="기타 업종" placeholder="업종을 적어 주세요" value={value.industry_etc} onChange={(v) => onChange({ ...value, industry_etc: v })} />
        ) : (
          value.industry && <p className="label">예: {INDUSTRIES[value.industry]}</p>
        )}
      </div>
      <div className="field">
        <span className="label" id={job}>
          직무 (최대 2개)
        </span>
        <Chips options={Object.keys(JOBS)} picked={value.jobs} onPick={pickJob} labelledBy={job} />
        {value.jobs
          .filter((j) => j !== '기타')
          .map((j) => (
            <p key={j} className="label">
              {j}: {JOBS[j]}
            </p>
          ))}
        {value.jobs.includes('기타') && (
          <EtcInput label="기타 직무" placeholder="직무를 적어 주세요" value={value.job_etc} onChange={(v) => onChange({ ...value, job_etc: v })} />
        )}
      </div>
    </>
  )
}

// 경력 값이 4-6절에 맞는지. '기타'를 골랐으면 적은 글이 1~30자여야 한다. 연 쪽이 '완료'·'시작하기'를 흐리게 두는 데 쓴다.
const partOk = (p: CareerPart) =>
  (p.industry !== '기타' || !check.etc(p.industry_etc ?? '')) && (!p.jobs.includes('기타') || !check.etc(p.job_etc ?? ''))
export const careerOk = (c: Career | null): boolean => !c || (partOk(c) && (!c.prev || partOk(c.prev)))

// 경력의 '기타' 글은 앞뒤 공백을 빼고, 빈 이전 경력과 빈 경력은 null로 보낸다(4-6절, 6-5절).
const trimEtc = <P extends CareerPart>(p: P): P => ({ ...p, industry_etc: p.industry_etc?.trim() ?? null, job_etc: p.job_etc?.trim() ?? null })
export function cleanCareer(c: Career | null): Career | null {
  const prev = c?.prev && (c.prev.industry || c.prev.jobs.length) ? trimEtc(c.prev) : null
  return c && (c.status || prev) ? { ...trimEtc(c), prev } : null
}

// 경력 칸(온보딩과 경력 항목 창이 같이 쓴다). share는 alumni_share 동의다. 연차·이전 경력은 그때만 받고,
// 아니면 그 자리에 안내와 '동의하기'를 둔다(4-5절, DIFF-231). '동의하기'로 동문 정보 제공 본문 창을 여는 것은 연 쪽이 한다.
// locked면 '동의하기'를 잠근다(온보딩이 처음부터를 처리하는 동안).
export function CareerField({
  value,
  share,
  onChange,
  onAgreeShare,
  locked,
}: {
  value: Career | null
  share: boolean
  onChange: (v: Career | null) => void
  onAgreeShare: () => void
  locked?: boolean
}) {
  const c: Career = value ?? { ...NO_PART, status: null, years: null, prev: null }
  // 지금 상태도 이전 경력도 없으면 다른 칸도 비어 있다. 빈 경력은 null이다(6-5절).
  const emit = (v: Career) => onChange(v.status || v.prev ? v : null)
  const statusId = useId()
  const yearsId = useId()
  const prevId = useId()
  // 이전 경력을 더하거나 지우면 누른 버튼이 사라진다. 새로 생긴 것(제목, 추가 버튼)으로 초점을 옮긴다.
  const moved = useRef(false)
  const focusIfMoved = (el: HTMLElement | null) => {
    if (el && moved.current) {
      moved.current = false
      el.focus()
    }
  }
  const setPrev = (prev: CareerPart | null) => {
    moved.current = true
    emit({ ...c, prev })
  }
  return (
    <div className="career">
      <div className="field">
        <span className="label" id={statusId}>
          지금 무엇을 하고 있나요 (선택)
        </span>
        {/* 일하지 않는 상태면 업종·직무·연차를 받지 않으므로 지운다(4-6절) */}
        <Chips
          options={STATUSES}
          picked={c.status ? [c.status] : []}
          labelledBy={statusId}
          onPick={(s) => emit(working(s) ? { ...c, status: s } : { ...c, ...NO_PART, status: s, years: null })}
        />
      </div>
      {working(c.status) && <PartFields value={c} onChange={emit} />}
      {!share ? (
        <div className="opt-off">
          <p>연차·이전 경력은 동문 정보 학과 제공에도 동의하면 입력할 수 있어요</p>
          <button type="button" className="text-btn" disabled={locked} onClick={onAgreeShare}>
            동의하기
          </button>
        </div>
      ) : (
        <>
          {working(c.status) && (
            <div className="field">
              <span className="label" id={yearsId}>
                연차
              </span>
              <Chips options={YEARS} picked={c.years ? [c.years] : []} labelledBy={yearsId} onPick={(y) => emit({ ...c, years: y })} />
            </div>
          )}
          {c.prev ? (
            <div className="career" role="group" aria-labelledby={prevId}>
              <div className="ob-sub">
                <h3 id={prevId} tabIndex={-1} ref={focusIfMoved}>
                  이전 경력 (선택)
                </h3>
                <button type="button" className="text-btn" aria-label="이전 경력 지우기" onClick={() => setPrev(null)}>
                  지우기
                </button>
              </div>
              <PartFields value={c.prev} onChange={(p) => emit({ ...c, prev: p })} />
            </div>
          ) : (
            <button type="button" className="text-btn add-prev" ref={focusIfMoved} onClick={() => setPrev(NO_PART)}>
              + 이전 경력 추가 (선택)
            </button>
          )}
        </>
      )}
    </div>
  )
}
