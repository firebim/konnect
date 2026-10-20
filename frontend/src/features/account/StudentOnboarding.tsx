import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { AcademicStatus, GradPlan, LangType, Langs, Me } from '../../api/types.ts'
import { ConfirmDialog } from '../../components/ConfirmDialog.tsx'
import { useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/buttons.css'
import '../../styles/onboarding.css'
import '../../styles/shell.css' // 뒤로 버튼(.icon-btn.back)
import { NameField, SemAdmField, StatusField } from './fields/Academic.tsx'
import { GpaCreditsField, IncomeField, LangField, ScholarshipsField } from './fields/Grades.tsx'
import { InterestsField, PurposesField } from './fields/Profile.tsx'
import { openLoginStep } from './me.ts'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'
import { check, checkLang } from './validate.ts'

// 재학생 온보딩(account 3-5절, 6-6절, 시안 konnect_ui.html:2593-2607). 칸은 빈 채로 열고, 신분과 학과는 묻지 않는다.

// 그림은 시안의 것이다(konnect_ui.html:1954).
const BACK = (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M15 18l-6-6 6-6" />
  </svg>
)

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

// unknown은 지금 모르는 프로그램 수(/join의 처음 데이터)다. 마치면 onOnboarded로 shell이 첫 탭으로 옮긴다(account 8절).
export function StudentOnboarding({ me, unknown, onOnboarded }: { me: Me; unknown: number; onOnboarded: () => void }) {
  const navigate = useNavigate()
  const terms = useSheet<TermsArgs>('terms')
  const restart = useSheet('restart')
  const [f, setF] = useState(EMPTY)
  const set = (patch: Partial<typeof EMPTY>) => setF((prev) => ({ ...prev, ...patch }))
  const [agreed, setAgreed] = useState(me.consents.opt_info === true)
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)

  // 펼치면 누른 버튼('입력하기')이나 동의 창이 초점을 돌려줄 '동의하기'가 사라지므로 초점을 안내로 옮긴다.
  // 동의 창이 열려 있는 동안은 뒤 화면에 초점을 둘 수 없어 창이 닫힌 뒤에 옮긴다.
  const note = useRef<HTMLParagraphElement>(null)
  useEffect(() => {
    if (open && !terms.open) note.current?.focus()
  }, [open, terms.open])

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
      onOnboarded()
    } catch (e) {
      // 다른 창에서 이미 마쳤으면 환영 인사 없이 첫 탭이다(6-6절). 옮기는 동안 잠가 둔다.
      if (e instanceof ApiError && e.code === 'already_onboarded') return navigate('/', { replace: true })
      setBusy(false)
      // 동의하지 않은 칸과 범위 밖 값은 같은 토스트다(6-6절). 표에 없는 403(cross_site 등)은 저장하지 못한 것이다.
      if (e instanceof ApiError && (e.code === 'consent_required' || e.status === 422)) toast('입력한 값을 확인해 주세요')
      else toastApiError(e, SAVE_FAILED)
    }
  }

  // '처음부터'(account 3-5절, 6-9절): 막 만든 계정을 지우고 로그인 처음 상태로 간다. 다른 창에서 이미 마쳤으면(409) 첫 탭이다.
  // 휴대폰·브라우저 뒤로는 이 창을 띄우지 않고 기록대로 간다(DIFF-349).
  // 창을 닫은 뒤 온보딩의 기록을 갈 곳으로 바꿔 쓴다. 창의 기록만 바꿔 쓰면 아래에 온보딩 기록이 남아, 뒤로 오면
  // 지운 계정의 /join이 열린다(shell 4-3절). 처리하는 동안 뒤로 닫혔다가 앞으로 다시 열린 창도 여기서 닫는다.
  // 옮기기는 한 번만 한다. 다시 옮기면 loginLoader가 로그인 단계 표시를 다 쓴 뒤라 스플래시가 열린다.
  const [leaveTo, setLeaveTo] = useState<string>()
  const left = useRef(false)
  useEffect(() => {
    if (!leaveTo || left.current) return
    if (restart.open) restart.close()
    else {
      left.current = true
      navigate(leaveTo, { replace: true })
    }
  })
  // 처리하는 동안 뒤로 창이 닫혀도 '<'와 '시작하기', '동의하기'를 잠가 둔다. 계정 지우기가 두 번 나가거나 온보딩 저장과
  // 함께 나가지 않게 하고(base 7-5절), 동의 창이 열린 채 옮겨 온보딩 기록이 남지 않게 한다. 옮기는 동안에도 잠가 둔다.
  async function startOver() {
    setBusy(true)
    try {
      await api<null>('POST', '/me/restart')
      openLoginStep()
      setLeaveTo('/login')
    } catch (e) {
      // 로그인이 풀렸으면(401) 다른 401처럼 로그인이지만, toastApiError에 맡기면 창의 기록만 바꿔 쓴다.
      if (e instanceof ApiError && e.status === 401 && e.code === 'not_logged_in') return setLeaveTo('/login')
      if (!(e instanceof ApiError && e.code === 'already_onboarded')) {
        setBusy(false)
        toastApiError(e)
        throw e
      }
      setLeaveTo('/')
    }
  }

  return (
    <main className="onboarding">
      <div className="bar-top">
        <button type="button" className="icon-btn back" aria-label="이전" disabled={busy} onClick={() => restart.show()}>
          {BACK}
        </button>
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
            <button
              type="button"
              className="text-btn"
              disabled={busy}
              onClick={() => terms.show({ kind: 'opt_info', agree: true })}
            >
              동의하기
            </button>
          </div>
        ) : open ? (
          <>
            <p className="label ob-note" tabIndex={-1} ref={note}>
              성적·장학 정보는 다른 사람에게 보이지 않아요
            </p>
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
      <ConfirmDialog
        name="restart"
        title="처음부터 다시 할까요?"
        message="지금까지 입력한 내용은 지워져요"
        confirmLabel="처음부터"
        danger
        onConfirm={startOver}
      />
    </main>
  )
}
