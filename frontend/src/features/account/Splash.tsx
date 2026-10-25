import { useSheet } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import '../../styles/splash.css'
import emblem from './kmu-emblem.png'
import splash from './konnect-splash-light.jpg'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'

// 스플래시(account 3-1절, 시안 konnect_ui.html:2543-2546). onStart가 없으면 불러오는 중(1초 동안 차는 막대)이고,
// 있으면 막대 자리에 '구글로 시작하기'(서버의 구글 로그인으로 가는 링크)와 회색 '이메일로 로그인'(onStart, 로그인 단계로)이다.
// 앱을 열 때는 shell이 불러오는 중으로, /login의 첫 화면은 두 버튼으로 그린다.
export function Splash({ onStart }: { onStart?: () => void }) {
  return (
    <main className="splash">
      <div className="splash-frame">
        <img className="splash-img" src={splash} alt="Konnect" />
        <p className="splash-tag">흩어진 공지와 경험을 하나로 잇다</p>
        {!onStart && (
          <div className="splash-load" role="progressbar" aria-label="불러오는 중">
            <div />
          </div>
        )}
      </div>
      {onStart && <Start onStart={onStart} />}
    </main>
  )
}

// 처리방침은 로그인하지 않아도 늘 볼 수 있어야 한다(DIFF-119). 동의 대상이 아니라 '닫기'로 연다.
function Start({ onStart }: { onStart: () => void }) {
  const terms = useSheet<TermsArgs>('terms')
  return (
    <div className="splash-login">
      <a className="cta google-btn" href={`${import.meta.env.BASE_URL}api/auth/google`}>
        <GoogleG />
        구글로 시작하기
      </a>
      <button className="splash-email" onClick={onStart}>
        이메일로 로그인
      </button>
      <p className="splash-with">
        <img src={emblem} alt="국민대학교 엠블럼" />
        with Kookmin University MIS
      </p>
      <button className="splash-privacy" onClick={() => terms.show({ kind: 'privacy' })}>
        개인정보 처리방침
      </button>
      <TermsSheet name="terms" />
    </div>
  )
}

// 구글 G 그림(시안 konnect_ui.html:2494)
export function GoogleG() {
  return (
    <svg className="g-logo" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  )
}
