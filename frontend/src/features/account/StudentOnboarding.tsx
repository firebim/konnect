import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { AcademicStatus, GradPlan, LangType, Langs, Me } from '../../api/types.ts'
import { useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/buttons.css'
import '../../styles/onboarding.css'
import { NameField, SemAdmField, StatusField } from './fields/Academic.tsx'
import { GpaCreditsField, IncomeField, LangField, ScholarshipsField } from './fields/Grades.tsx'
import { InterestsField, PurposesField } from './fields/Profile.tsx'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'
import { check, checkLang } from './validate.ts'

// 재학생 온보딩(account 3-5절, 6-6절, 시안 konnect_ui.html:2593-2607). 칸은 빈 채로 열고, 신분과 학과는 묻지 않는다.

const CHEV = (
  <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <path d="M9 18l6-6-6-6" />
  </svg>
)

// 글자 칸은 적은 글자 그대로 들고 있다가 보낼 때 숫자로 바꾼다.
const EMPTY = {
  name: '',
  academic_status: '재학' as AcademicStatus,
  grad_plan: null as GradPlan | null,
  sem: '',
  adm: '',
  interests: [] as string[],
  purposes: [] as string[],
  gpa: '',
  credits: '',
  langs: {} as Langs,
  income: null as number | null,
  scholarships: [] as string[],
}

export function StudentOnboarding({ me }: { me: Me }) {
  const navigate = useNavigate()
  const terms = useSheet<TermsArgs>('terms')
  const [f, setF] = useState(EMPTY)
  const set = (patch: Partial<typeof EMPTY>) => setF((prev) => ({ ...prev, ...patch }))
  const [agreed, setAgreed] = useState(me.consents.opt_info === true)
  const [open, setOpen] = useState(false)
  const [unknown, setUnknown] = useState(0)
  const [busy, setBusy] = useState(false)

  // 지금 모르는 프로그램 수(programs 6-7절). 받지 못하면 0처럼 그 부분을 뺀다.
  useEffect(() => {
    if (!me.consents.opt_info) return
    api<{ unknown_total: number }>('GET', '/programs/gain').then(
      (g) => setUnknown(g.unknown_total),
      () => {},
    )
  }, [me.consents.opt_info])

  // 필수(이름, 몇 학기 차, 입학년도)가 차고, 적은 선택 칸도 범위 안이어야 보낸다(범위 밖이면 서버가 422로 거절한다).
  const ready = [
    check.name(f.name),
    check.semesterNow(f.sem),
    check.admYear(f.adm),
    check.gpa(f.gpa),
    check.credits(f.credits),
    ...Object.entries(f.langs).map(([t, v]) => checkLang(t as LangType, v ?? '')),
  ].every((e) => e === null)

  // '동의'(본문 창)가 저장되면 그 자리에 칸을 펼친다. 실패하면 토스트를 띄우고 본문 창을 그대로 둔다.
  async function agree() {
    try {
      await api('PUT', '/me/consents/opt_info', { body: { agreed: true } })
    } catch (e) {
      toastApiError(e)
      throw e
    }
    setAgreed(true)
    setOpen(true)
  }

  // 마치면 홈이다. 처음 절차를 마친 뒤 뒤로 온보딩에 돌아오지 않게 기록을 바꿔 쓴다(시안과-다른-것 61번).
  // /join을 떠나므로 맨 위 주소가 내 정보를 다시 받는다(shell 4-4절). 옮기는 동안은 잠가 둔다.
  async function submit() {
    setBusy(true)
    try {
      await api('POST', '/me/onboarding', {
        body: {
          name: f.name.trim(),
          academic_status: f.academic_status,
          grad_plan: f.grad_plan,
          semester_now: +f.sem,
          adm_year: +f.adm,
          interests: f.interests,
          purposes: f.purposes,
          gpa: f.gpa ? +f.gpa : null,
          credits: f.credits ? +f.credits : null,
          langs: f.langs,
          income: f.income,
          scholarships: f.scholarships,
        },
      })
      navigate('/', { replace: true })
    } catch (e) {
      setBusy(false)
      // 다른 창에서 이미 마쳤으면 첫 탭이다. 동의하지 않은 칸(403)과 범위 밖 값(422)은 같은 토스트다(6-6절).
      if (e instanceof ApiError && e.status === 409) navigate('/', { replace: true })
      else if (e instanceof ApiError && (e.status === 403 || e.status === 422)) toast('입력한 값을 확인해 주세요')
      else toastApiError(e, SAVE_FAILED)
    }
  }

  return (
    <main className="onboarding">
      <div className="bar-top">
        <div className="progress" aria-hidden="true">
          <div style={{ width: '100%' }} />
        </div>
      </div>
      <div className="ob-body">
        <div>
          <h1 className="title">{'기본 정보를\n알려주세요'}</h1>
          <p className="lede">공지마다 다른 지원 자격을 대신 따져 드려요</p>
        </div>
        <h2 className="ob-sub first">학적</h2>
        <NameField value={f.name} onChange={(name) => set({ name })} />
        <StatusField
          status={f.academic_status}
          gradPlan={f.grad_plan}
          onChange={(academic_status, grad_plan) => set({ academic_status, grad_plan })}
        />
        <SemAdmField sem={f.sem} adm={f.adm} onSem={(sem) => set({ sem })} onAdm={(adm) => set({ adm })} />

        <h2 className="ob-sub">
          관심 <small>(선택)</small>
        </h2>
        <p className="label ob-note">맞춤 추천에만 써요</p>
        <InterestsField intl={false} value={f.interests} onChange={(interests) => set({ interests })} />
        <PurposesField value={f.purposes} onChange={(purposes) => set({ purposes })} />

        <h2 className="ob-sub">
          지원 조건 정보 <small>(선택)</small>
        </h2>
        {!agreed ? (
          <div className="opt-off">
            <p>동의하면 프로그램 지원 가능 여부도 알려 드려요</p>
            <button type="button" className="text-btn" onClick={() => terms.show({ kind: 'opt_info', agree: true })}>
              동의하기
            </button>
          </div>
        ) : open ? (
          <>
            <p className="label ob-note">성적·장학 정보는 다른 사람에게 보이지 않아요</p>
            <GpaCreditsField
              gpa={f.gpa}
              credits={f.credits}
              onGpa={(gpa) => set({ gpa })}
              onCredits={(credits) => set({ credits })}
            />
            <LangField value={f.langs} onChange={(langs) => set({ langs })} />
            <IncomeField value={f.income} onChange={(income) => set({ income })} hint="소득 기준이 있는 장학금을 가릴 때만 써요" />
            <ScholarshipsField
              value={f.scholarships}
              onChange={(scholarships) => set({ scholarships })}
              hint="받았거나 받고 있는 장학금을 모두 골라 주세요. 같이 받을 수 없는 장학금을 가릴 때 써요"
            />
          </>
        ) : (
          <button type="button" className="ob-more" onClick={() => setOpen(true)}>
            <span>
              <b>학점·어학·소득분위·장학금 입력하기</b>
              <small>입력하면 장학금의 지원 가능 여부를 알려드려요{unknown > 0 && ` · 지금 모르는 프로그램 ${unknown}개`}</small>
            </span>
            {CHEV}
          </button>
        )}
      </div>
      <div className="foot">
        <button className="cta" disabled={!ready || busy} onClick={submit}>
          시작하기
        </button>
      </div>
      <TermsSheet name="terms" onAgree={agree} />
    </main>
  )
}
