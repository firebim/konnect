import { useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { Signup } from '../../api/types.ts'
import { LOAD, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/buttons.css'
import '../../styles/onboarding.css' // 약관 동의도 온보딩과 같은 틀이다(시안 .ob-body)
import '../../styles/shell.css' // 뒤로 버튼(.icon-btn.back)
import '../../styles/terms.css'
import { CHEV } from './fields/common.tsx'
import { BACK } from './Onboarding.tsx'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'
import type { TermsKind } from './terms.ts'

// 약관 동의(account 3-3절, 6-4절, 시안 konnect_ui.html:2557-2575). 가입 중(계정을 만들기 전)의 /join이다.

// 그림은 시안의 것이다(konnect_ui.html:1955).
const CHECK = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M5 12l5 5L20 7" />
  </svg>
)

const NO_DEPT = '학과가 없어 동문 정보 제공에 동의할 수 없어요'
const EXPIRED = '인증 시간이 지났어요. 다시 인증해 주세요'
const MISMATCH = '이미 가입된 계정과 맞지 않아요. 가입한 구글 계정으로 다시 로그인해 주세요'

// 열쇠는 POST /api/signup의 agreements 이름이다. doc은 '보기 >'로 여는 본문이다.
type Key = 'age14' | 'service' | 'opt_info' | 'opt_career' | 'alumni_share'
type Line = { key: Key; req?: boolean; label: string; sub?: string; doc?: Exclude<TermsKind, 'privacy'> }

function linesOf({ role, department }: Signup): Line[] {
  const required: Line[] = [
    { key: 'age14', req: true, label: '만 14세 이상이에요' },
    { key: 'service', req: true, label: '서비스 이용약관', doc: 'service' },
  ]
  if (role !== 'alumni') return [...required, { key: 'opt_info', label: '지원 조건 판단용 정보 수집', sub: '(학점·어학·소득분위·장학금)', doc: 'opt_info' }]
  return [
    ...required,
    { key: 'opt_career', label: '졸업생 경력 정보 수집', sub: '(재직 상태·업종·직무)', doc: 'opt_career' },
    // 줄 이름은 실제로 받는 학과다(DIFF-136).
    {
      key: 'alumni_share',
      label: `${department ?? '학과'} 행사·동문 초청 안내를 위한 동문 정보 제공`,
      sub: '동의하면 학과의 홈커밍·동문 모임·특강·멘토링 초청 소식을 이메일로 받아요',
      doc: 'alumni_share',
    },
  ]
}

// signup은 GET /api/signup(로그인에서 왔으면 PUT 응답)이다. onBack은 로그인 단계로, onAgreed는 계정이 생긴 뒤
// shell이 로그인 단계의 기록까지 비우고 온보딩을 연다(account 8절, shell 4-3절).
export function Terms({ signup, onBack, onAgreed }: { signup: Signup; onBack: () => void; onAgreed: () => Promise<void> }) {
  const navigate = useNavigate()
  // 온보딩의 창('terms')과 이름을 달리한다. 같은 /join이라 가입한 뒤 '앞으로'로 이 화면의 창 기록에 오면 온보딩이
  // 그 창을 그 값으로 열기 때문이다(F28 보안 리뷰).
  const terms = useSheet<TermsArgs>('signupTerms')
  const lines = linesOf(signup)
  const [on, setOn] = useState<Partial<Record<Key, boolean>>>({})
  const [busy, setBusy] = useState(false)
  // 학과가 없으면 받는 곳을 정할 수 없어 동문 정보 줄을 켤 수 없다(DIFF-226). 전체 동의는 그 줄을 빼고 센다.
  const blocked = (k: Key) => k === 'alumni_share' && !signup.department
  const open = lines.filter((l) => !blocked(l.key)).map((l) => l.key)
  const allOn = open.every((k) => on[k])

  function set(k: Key, value: boolean) {
    if (value && blocked(k)) return toast(NO_DEPT)
    setOn((prev) => ({ ...prev, [k]: value }))
  }

  async function submit() {
    setBusy(true)
    try {
      await api('POST', '/signup', { body: { agreements: Object.fromEntries(lines.map((l) => [l.key, on[l.key] === true])) } })
    } catch (e) {
      setBusy(false)
      const code = e instanceof ApiError ? e.code : null
      if (code === 'no_signup') {
        toast(EXPIRED)
        return void navigate('/login', { replace: true, state: { step: 'login', load: LOAD } })
      }
      if (code === 'account_mismatch') {
        // 구글 가입 중에 다른 구글 계정이 이 이메일을 차지했다. 스플래시에서 구글 계정 고르기부터 다시 시작한다(account 3-2절).
        toast(MISMATCH, undefined, true)
        return void navigate('/login', { replace: true, state: { step: 'splash', load: LOAD } })
      }
      if (code === 'role_missing') return onBack()
      if (code === 'no_department') return toast(NO_DEPT)
      return toastApiError(e, code === 'bad_role' || code === 'bad_consent' ? '입력한 값을 확인해 주세요' : undefined)
    }
    // 옮기기가 끝날 때까지 잠가 둔다. 첫 기록이면 같은 /join으로 바꿔 써서 불러오는 중이 나오지 않는다(front.md F28).
    // 풀지 않는다. 옮기다 데이터를 받지 못해도 React Router가 오류 화면으로 바꿔 이 화면은 사라진다.
    await onAgreed()
  }

  return (
    <main className="onboarding">
      <div className="bar-top">
        <button type="button" className="icon-btn back" aria-label="이전" disabled={busy} onClick={onBack}>
          {BACK}
        </button>
      </div>
      <div className="ob-body">
        <div>
          <h1 className="title">{'약관에\n동의해 주세요'}</h1>
          <p className="lede">학적·성적처럼 지원 자격을 따질 정보를 받기 전에 먼저 동의를 받아요</p>
        </div>
        <div className="agree-box">
          <button
            type="button"
            className="agree-hit agree-all"
            role="checkbox"
            aria-checked={allOn}
            onClick={() => setOn(Object.fromEntries(open.map((k) => [k, !allOn])))}
          >
            <span className="check-box">{CHECK}</span>전체 동의하기
          </button>
          <hr className="agree-hr" />
          {lines.map(({ key, req, label, sub, doc }) => (
            <div className="agree-line" key={key}>
              <button
                type="button"
                className="agree-hit"
                role="checkbox"
                aria-checked={on[key] === true}
                aria-disabled={blocked(key) || undefined}
                onClick={() => set(key, !on[key])}
              >
                <span className="check-box">{CHECK}</span>
                <span>
                  <b className={req ? 'req-tag' : 'opt-tag'}>[{req ? '필수' : '선택'}]</b> {label}
                  {sub && <small>{sub}</small>}
                </span>
              </button>
              {doc && (
                <button type="button" className="view-link" aria-label={`${label} 보기`} onClick={() => terms.show({ kind: doc, agree: true })}>
                  보기{CHEV}
                </button>
              )}
            </div>
          ))}
          <button type="button" className="view-link priv-link" onClick={() => terms.show({ kind: 'privacy' })}>
            개인정보 처리방침 보기{CHEV}
          </button>
        </div>
      </div>
      <div className="foot">
        <button className="cta" disabled={!on.age14 || !on.service || busy} onClick={submit}>
          동의하고 시작하기
        </button>
      </div>
      {/* 본문 창의 '동의'는 화면의 체크만 켠다. 저장은 '동의하고 시작하기' 때다(3-4절). */}
      <TermsSheet name="signupTerms" onAgree={(k) => set(k, true)} />
    </main>
  )
}
