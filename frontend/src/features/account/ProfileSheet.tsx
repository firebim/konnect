import { useEffect, useId, useState, type ReactNode } from 'react'
import { ApiError, api } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { AcademicStatus, College, GradPlan, LangType, Langs, Me } from '../../api/types.ts'
import { LoadError, Loading } from '../../components/Loading.tsx'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/buttons.css'
import { AdmYearField, NameField, SemesterStepper, StatusField } from './fields/Academic.tsx'
import { AlumAdmField, GradTermField } from './fields/Alumni.tsx'
import { CreditsField, GpaField, IncomeField, LangField, ScholarshipsField, TopikField } from './fields/Grades.tsx'
import { DeptField, interestKeys, IntlField, InterestsField, PurposesField } from './fields/Profile.tsx'
import { check, checkLang } from './validate.ts'

// 내 정보 항목 창(account 3-10절, 6-7절, 시안 konnect_ui.html:2424-2457, 3023). 연 쪽이 useSheet('profile').show({ item })로
// 열고, 항목 하나만 고친다. 고른 값은 창이 들고 있다가 닫힐 때(완료·바깥·Esc·휴대폰 뒤로) 바뀐 칸만 PATCH /api/me로 한 번
// 저장한다. 저장하기 전까지 연 쪽의 내 정보는 그대로라, 실패하면 저장 전 값이 남는다.

// 창이 들고 있는 값. 글자 칸(이름, 재학생 입학년도, 평균 학점, 직전 학기 이수학점)은 적은 글자 그대로이고,
// 졸업생 입학년도도 같은 adm_year 칸에 글자로 둔다.
type Draft = {
  name: string
  department: string | null
  is_intl: boolean
  academic_status: AcademicStatus
  grad_plan: GradPlan | null
  semesters_done: number
  adm_year: string
  gpa: string
  credits: string
  langs: Langs
  topik: number | null
  income: number | null
  scholarships: string[]
  interests: string[]
  purposes: string[]
  grad_year: number
  grad_term: 2 | 8
}

function draftOf(me: Me): Draft {
  const s = me.student
  const a = me.alumni
  return {
    name: me.name ?? '',
    department: me.department,
    is_intl: s?.is_intl ?? false,
    academic_status: s?.academic_status ?? '재학',
    grad_plan: s?.grad_plan ?? null,
    semesters_done: s?.semesters_done ?? 0,
    adm_year: String(s?.adm_year ?? a?.adm_year ?? ''),
    gpa: s?.gpa == null ? '' : String(s.gpa),
    credits: s?.credits == null ? '' : String(s.credits),
    langs: s?.langs ?? {},
    topik: s?.topik ?? null,
    income: s?.income ?? null,
    scholarships: s?.scholarships ?? [],
    interests: s?.interests ?? [],
    purposes: s?.purposes ?? [],
    grad_year: a?.grad_year ?? 0,
    grad_term: a?.grad_term ?? 2,
  }
}

// 6-7절의 보내는 모양. 비운 학점·이수학점은 null이다.
const num = (v: string) => (v ? +v : null)
const toPatch = (d: Draft) => ({ ...d, name: d.name.trim(), adm_year: +d.adm_year, gpa: num(d.gpa), credits: num(d.credits) })
export type Patch = Partial<ReturnType<typeof toPatch>>

type Put = (p: Partial<Draft>) => void
type Item = {
  title: string
  note?: string
  keys: (keyof Draft)[] // 이 창이 고치는 칸. 이 가운데 바뀐 칸만 보낸다
  ok?: (d: Draft) => boolean // 거짓이면 빨간 안내가 있는 것이고 '완료'가 흐리다
  field: (d: Draft, set: Put, start: Draft) => ReactNode // start는 열 때 값
}

const PREFS = '맞춤 추천에만 써요'

// 3-10절 표. 졸업생 경력은 [선택] 동의 흐름과 함께 ②에서 더한다(front.md F35).
const ITEMS = {
  name: {
    title: '이름',
    note: '리뷰와 대화에 보이는 이름이에요',
    keys: ['name'],
    ok: (d) => !check.name(d.name),
    field: (d, set) => <NameField value={d.name} onChange={(name) => set({ name })} />,
  },
  // 신분을 바꾸면 새 신분에 없는 관심 분야를 지워 함께 보낸다(3-10절). 열 때 값에서 거르므로 되돌리면 관심 분야도 돌아온다.
  is_intl: {
    title: '신분',
    keys: ['is_intl', 'interests'],
    field: (d, set, start) => (
      <IntlField
        value={d.is_intl}
        onChange={(is_intl) => set({ is_intl, interests: start.interests.filter((k) => interestKeys(is_intl).includes(k)) })}
      />
    ),
  },
  department: {
    title: '학과',
    keys: ['department'],
    field: (d, set) => <DeptItem value={d.department} onChange={(department) => set({ department })} />,
  },
  academic_status: {
    title: '학사 상태',
    keys: ['academic_status', 'grad_plan'],
    field: (d, set) => (
      <StatusField
        status={d.academic_status}
        gradPlan={d.grad_plan}
        onChange={(academic_status, grad_plan) => set({ academic_status, grad_plan })}
      />
    ),
  },
  semesters_done: {
    title: '이수 학기',
    note: '마친 학기 수예요. 학년은 여기서 계산돼요',
    keys: ['semesters_done'],
    field: (d, set) => <SemesterStepper value={d.semesters_done} onChange={(semesters_done) => set({ semesters_done })} />,
  },
  adm_year: {
    title: '입학년도',
    note: '신입생·편입생 대상 프로그램을 가릴 때 써요',
    keys: ['adm_year'],
    ok: (d) => !check.admYear(d.adm_year),
    field: (d, set) => <AdmYearField value={d.adm_year} onChange={(adm_year) => set({ adm_year })} />,
  },
  gpa: {
    title: '평균 학점',
    keys: ['gpa'],
    ok: (d) => !check.gpa(d.gpa),
    field: (d, set) => <GpaField value={d.gpa} onChange={(gpa) => set({ gpa })} />,
  },
  credits: {
    title: '직전 학기 이수학점',
    note: '장학금 가운데 직전 학기 이수학점 기준이 있는 것을 가릴 때 써요',
    keys: ['credits'],
    ok: (d) => !check.credits(d.credits),
    field: (d, set) => <CreditsField value={d.credits} onChange={(credits) => set({ credits })} />,
  },
  langs: {
    title: '어학 성적',
    keys: ['langs'],
    ok: (d) => Object.entries(d.langs).every(([t, v]) => !checkLang(t as LangType, v ?? '')),
    field: (d, set) => <LangField value={d.langs} onChange={(langs) => set({ langs })} />,
  },
  topik: {
    title: 'TOPIK',
    keys: ['topik'],
    field: (d, set) => <TopikField value={d.topik} onChange={(topik) => set({ topik })} />,
  },
  income: {
    title: '소득분위',
    note: '선택 입력이에요. 소득 기준이 있는 장학금을 가릴 때만 쓰고, 다른 사람에게 보이지 않아요',
    keys: ['income'],
    field: (d, set) => <IncomeField value={d.income} onChange={(income) => set({ income })} />,
  },
  scholarships: {
    title: '기존 수혜 장학금',
    note: '같이 받을 수 없는 장학금을 가릴 때 써요. 다른 사람에게 보이지 않아요',
    keys: ['scholarships'],
    field: (d, set) => <ScholarshipsField value={d.scholarships} onChange={(scholarships) => set({ scholarships })} />,
  },
  interests: {
    title: '관심 분야',
    note: PREFS,
    keys: ['interests'],
    field: (d, set) => <InterestsField intl={d.is_intl} value={d.interests} onChange={(interests) => set({ interests })} />,
  },
  purposes: {
    title: '참여 목적',
    note: PREFS,
    keys: ['purposes'],
    field: (d, set) => <PurposesField value={d.purposes} onChange={(purposes) => set({ purposes })} />,
  },
  // 홈 맞춤 추천의 '수정'과 고르라는 안내 카드에서만 연다(programs 3-1절). 안내는 DIFF-211이다.
  rec: {
    title: '맞춤 추천 기준',
    note: `${PREFS}. 관심 분야에 맞는 프로그램을 먼저, 참여 목적만 맞는 프로그램을 그다음에 추천해요`,
    keys: ['interests', 'purposes'],
    field: (d, set) => (
      <>
        <InterestsField intl={d.is_intl} value={d.interests} onChange={(interests) => set({ interests })} />
        <PurposesField value={d.purposes} onChange={(purposes) => set({ purposes })} />
      </>
    ),
  },
  alum_adm: {
    title: '입학년도',
    keys: ['adm_year'],
    field: (d, set) => (
      <AlumAdmField value={+d.adm_year || null} grad={d.grad_year} onChange={(y) => set({ adm_year: String(y) })} />
    ),
  },
  alum_grad: {
    title: '졸업 시기',
    keys: ['grad_year', 'grad_term'],
    field: (d, set) => (
      <GradTermField
        year={d.grad_year}
        term={d.grad_term}
        adm={+d.adm_year}
        onChange={(grad_year, grad_term) => set({ grad_year, grad_term })}
      />
    ),
  },
} satisfies Record<string, Item>

export type ProfileItem = keyof typeof ITEMS
export type ProfileArgs = { item: ProfileItem }

// 학과 목록(6-11절)은 창이 열릴 때 받는다. 받는 동안과 실패했을 때는 그 자리에 둔다(base 7-8절).
function DeptItem({ value, onChange }: { value: string | null; onChange: (v: string) => void }) {
  // undefined는 받는 중, null은 실패
  const [colleges, setColleges] = useState<College[] | null>()
  const [tries, setTries] = useState(0)
  useEffect(() => {
    let live = true
    api<College[]>('GET', '/departments').then(
      (c) => live && setColleges(c),
      (e: unknown) => {
        if (!(e instanceof ApiError)) throw e
        // 로그인이 풀렸으면 다시 시도 대신 로그인으로 보낸다(base 5-3절).
        if (e.status === 401) toastApiError(e)
        else if (live) setColleges(null)
      },
    )
    return () => {
      live = false
    }
  }, [tries])
  if (colleges === undefined) return <Loading />
  if (colleges === null)
    return (
      <LoadError
        onRetry={() => {
          setColleges(undefined)
          setTries((t) => t + 1)
        }}
      />
    )
  return <DeptField value={value} colleges={colleges} onChange={onChange} />
}

type Edit = { item: ProfileItem; start: Draft; draft: Draft }

// 칩은 껐다 켜면 맨 뒤로 가므로 순서는 견주지 않는다. 목록은 정렬하고, 어학 성적·졸업 예정 시점은 키를 정렬한다.
const norm = (v: unknown): unknown =>
  Array.isArray(v) ? [...v].sort() : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).sort()) : v
const same = (a: unknown, b: unknown) => JSON.stringify(norm(a)) === JSON.stringify(norm(b))

// onSaved는 저장에 성공하면 보낸 칸과 함께 부른다. 연 쪽은 내 정보를 다시 받고, 신분(is_intl)이 있으면 홈 걸러 보기를
// 비운다(programs 3-3절. account는 programs를 부르지 않는다, 모듈 지도).
export function ProfileSheet({ me, onSaved }: { me: Me; onSaved?: (saved: Patch) => void }) {
  const { open, args, close } = useSheet<ProfileArgs>('profile')
  // 열릴 때마다 지금 내 정보로 새로 채운다. 닫힌 뒤에도 저장(onClose)이 읽도록 남겨 둔다.
  // 지난 졸업 예정 시점은 학사 상태 칸이 올해로 맞춰 보이기만 하고, 고치지 않으면 저장하지 않는다(졸업생으로 바꾸기를 묻는 데
  // 쓴다, 3-16절).
  const [wasOpen, setWasOpen] = useState(false)
  const [edit, setEdit] = useState<Edit>()
  if (open !== wasOpen) {
    setWasOpen(open)
    if (args) {
      const start = draftOf(me)
      setEdit({ item: args.item, start, draft: start })
    }
  }
  const item: Item | undefined = edit && ITEMS[edit.item]
  const ok = !edit || !item?.ok || item.ok(edit.draft)
  const set: Put = (p) => setEdit((e) => e && { ...e, draft: { ...e.draft, ...p } })
  const noteId = useId()

  async function save() {
    if (!edit || !item) return
    // 올바르지 않은 값이면 '완료'가 흐려 바깥·Esc·뒤로로만 닫힌다(3-10절).
    if (!ok) return toast('올바르지 않은 값이라 저장하지 않았어요')
    const before = toPatch(edit.start)
    const after = toPatch(edit.draft)
    const body: Patch = Object.fromEntries(item.keys.filter((k) => !same(before[k], after[k])).map((k) => [k, after[k]]))
    if (!Object.keys(body).length) return
    try {
      await api('PATCH', '/me', { body })
    } catch (e) {
      // 6-7절 표. 그 밖의 실패는 저장하지 못한 것이다(3-10절).
      if (e instanceof ApiError && e.code === 'not_allowed') toast('바꿀 수 없는 항목이에요')
      else toastApiError(e, e instanceof ApiError && e.status === 422 ? '입력한 값을 확인해 주세요' : SAVE_FAILED)
      return
    }
    onSaved?.(body)
  }

  return (
    <Sheet name="profile" title={item?.title ?? ''} describedBy={item?.note && noteId} onClose={save}>
      {edit && item && (
        <>
          {item.note && (
            <p className="label" id={noteId}>
              {item.note}
            </p>
          )}
          <div className="pf-body">{item.field(edit.draft, set, edit.start)}</div>
          <button className="cta" disabled={!ok} onClick={close}>
            완료
          </button>
        </>
      )}
    </Sheet>
  )
}
