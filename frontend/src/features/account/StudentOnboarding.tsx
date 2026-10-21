import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { AcademicStatus, GradPlan, LangType, Langs, Me } from '../../api/types.ts'
import { useSheet } from '../../components/Sheet.tsx'
import { NameField, SemAdmField, StatusField } from './fields/Academic.tsx'
import { GpaCreditsField, IncomeField, LangField, ScholarshipsField } from './fields/Grades.tsx'
import { InterestsField, PurposesField } from './fields/Profile.tsx'
import { Onboarding } from './Onboarding.tsx'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'
import type { TermsKind } from './terms.ts'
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

// unknown은 지금 모르는 프로그램 수(/join의 처음 데이터)다. home은 첫 탭 주소이고, 마치면 onOnboarded로 shell이 첫 탭으로
// 옮긴다(account 8절).
export function StudentOnboarding({
  me,
  unknown,
  home,
  onOnboarded,
}: {
  me: Me
  unknown: number
  home: string
  onOnboarded: () => void
}) {
  const terms = useSheet<TermsArgs>('terms')
  const [f, setF] = useState(EMPTY)
  const set = (patch: Partial<typeof EMPTY>) => setF((prev) => ({ ...prev, ...patch }))
  const [agreed, setAgreed] = useState(me.consents.opt_info === true)
  const [open, setOpen] = useState(false)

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
  // 다른 kind의 본문(같은 /join의 졸업생 온보딩 창 기록)은 agreeable이 막지만, 여기서도 opt_info로 저장하지 않는다.
  async function agree(kind: Exclude<TermsKind, 'privacy'>) {
    if (kind !== 'opt_info') return
    try {
      await api('PUT', '/me/consents/opt_info', { body: { agreed: true } })
    } catch (e) {
      toastApiError(e)
      throw e
    }
    setAgreed(true)
    setOpen(true)
  }

  return (
    <Onboarding
      title={'기본 정보를\n알려주세요'}
      lede="공지마다 다른 지원 자격을 대신 따져 드려요"
      ready={ready}
      body={{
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
      }}
      home={home}
      onOnboarded={onOnboarded}
    >
      {(busy) => (
        <>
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
          <TermsSheet name="terms" onAgree={agree} agreeable={agreed ? [] : ['opt_info']} />
        </>
      )}
    </Onboarding>
  )
}
