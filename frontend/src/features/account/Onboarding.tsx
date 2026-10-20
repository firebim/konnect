import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import { ConfirmDialog } from '../../components/ConfirmDialog.tsx'
import { useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/buttons.css'
import '../../styles/onboarding.css'
import '../../styles/shell.css' // 뒤로 버튼(.icon-btn.back)
import { openLoginStep } from './me.ts'

// 재학생·졸업생 온보딩이 같이 쓰는 틀(account 3-5절·3-6절, 6-6절, 6-9절): '<'와 처음부터 확인 창, 진행 막대, 제목,
// '시작하기'. 칸은 children이 그리고, 처리하는 동안(busy)에는 동의 창을 여는 버튼을 잠근다.

// 그림은 시안의 것이다(konnect_ui.html:1954).
const BACK = (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M15 18l-6-6 6-6" />
  </svg>
)

// ready는 '시작하기'를 누를 수 있는지, body는 POST /api/me/onboarding에 보낼 값이다.
// 마치면 onOnboarded로 shell이 첫 탭으로 옮긴다(account 8절).
export function Onboarding({
  title,
  lede,
  ready,
  body,
  onOnboarded,
  children,
}: {
  title: string
  lede: string
  ready: boolean
  body: unknown
  onOnboarded: () => void
  children: (busy: boolean) => ReactNode
}) {
  const navigate = useNavigate()
  const restart = useSheet('restart')
  const [busy, setBusy] = useState(false)

  // /join을 떠나므로 맨 위 주소가 내 정보를 다시 받는다(shell 4-4절). 옮기는 동안은 잠가 둔다.
  async function submit() {
    setBusy(true)
    try {
      await api('POST', '/me/onboarding', { body })
      onOnboarded()
    } catch (e) {
      // 다른 창에서 이미 마쳤으면 환영 인사 없이 첫 탭이다(6-6절). 졸업생은 맨 위 주소가 경험 나누기로 보낸다(shell 4-2절 갈래 5).
      // 옮기는 동안 잠가 둔다.
      if (e instanceof ApiError && e.code === 'already_onboarded') return navigate('/', { replace: true })
      setBusy(false)
      // 동의하지 않은 칸과 범위 밖 값은 같은 토스트다(6-6절). 표에 없는 403(cross_site 등)은 저장하지 못한 것이다.
      if (e instanceof ApiError && (e.code === 'consent_required' || e.status === 422)) toast('입력한 값을 확인해 주세요')
      else if (e instanceof ApiError && e.code === 'bad_referrer') toast('추천인을 다시 확인해 주세요')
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
          <h1 className="title">{title}</h1>
          <p className="lede">{lede}</p>
        </div>
        {children(busy)}
      </div>
      <div className="foot">
        <button className="cta" disabled={!ready || busy} onClick={submit}>
          시작하기
        </button>
      </div>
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
