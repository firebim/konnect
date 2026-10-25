import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { ApiError, api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { Signup } from '../../api/types.ts'
import { LoadError } from '../../components/Loading.tsx'
import { useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import { formatDate } from '../../lib/date.ts'
import '../../styles/buttons.css'
import '../../styles/fields.css'
import '../../styles/login.css'
import '../../styles/shell.css' // 뒤로 버튼(.icon-btn.back)
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'

// 아이디 검사의 토스트(account 3-2절). 코드는 서버의 400과 같다(6-2절).
const ID_ERROR = {
  email_kookmin: '국민대학교 메일 대신 구글 이메일 아이디를 적어 주세요',
  email_empty: '구글 이메일 아이디를 적어 주세요',
  email_has_at: '@ 앞의 아이디만 적어 주세요',
  email_invalid: '구글 이메일 아이디를 확인해 주세요',
}
type IdError = keyof typeof ID_ERROR

// 3-2절 5단계: '+' 앞은 영문·숫자·점, '+' 뒤는 영문·숫자·`.`·`_`·`-`
const ID = /^[A-Za-z0-9.]+(\+[A-Za-z0-9._-]*)?$/

function idError(s: string): IdError | null {
  if (/@kookmin\.ac\.kr$/i.test(s)) return 'email_kookmin'
  if (!s) return 'email_empty'
  if (/[@\s]/.test(s)) return 'email_has_at'
  // 점이 맨 앞·맨 끝이거나 이어지면 Gmail SMTP가 거절할 수 있다. 64자는 메일 주소 규칙의 아이디 상한이다.
  if (!ID.test(s) || s.startsWith('.') || s.endsWith('.') || s.includes('..') || s.length > 64) return 'email_invalid'
  return null
}

// 아이디 검사(account 3-2절). 서버의 normalize_email(backend/konnect/account/email.py)과 같은 순서·같은 코드로 가른다.
// id는 앞뒤 빈칸과 붙여 넣은 '@gmail.com'을 뗀 값이다(1단계). 검사에 걸려도 칸에는 이 값을 둔다.
export function checkEmailId(text: string): { id: string; error: IdError | null } {
  const id = text.trim().replace(/@gmail\.com$/i, '')
  return { id, error: idError(id) }
}

// 같은 메일함의 아이디(4-1절): 소문자로 바꾸고 '+'부터 지운 뒤 점을 지운다.
const mailbox = (id: string) => id.toLowerCase().split('+')[0].replaceAll('.', '')

// POST /api/auth/code의 오류 중 토스트인 것(6-2절). locked는 칸 아래 글이다.
const SEND_ERROR: Record<string, string> = {
  ...ID_ERROR,
  signup_closed: '아직 가입을 받지 않아요. 10월 26일부터 가입할 수 있어요',
  too_soon: '잠시 뒤에 다시 받아 주세요',
  mail_failed: '메일을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요',
}

// 가입을 아직 받지 않을 때의 글. 서버가 준 열리는 날(open_at)을 쓰고, 없으면 옛 문구다.
const closed = (openAt?: string) =>
  openAt ? `아직 가입을 받지 않아요. ${formatDate(openAt.slice(0, 10))}부터 가입할 수 있어요` : SEND_ERROR.signup_closed
const openAtOf = (e: ApiError) => (e.detail as { open_at?: string } | null)?.open_at
const terminated = (until: string) => `이용 계약이 해지되어 ${formatDate(until)}까지 다시 가입할 수 없어요`

// 구글 계정 로그인이 /login?error=<코드>로 돌려보낸 오류(결정 2026-10-25-google-oauth-login). 아는 코드만 보여 준다.
export type GoogleError = { code: string; open_at?: string; until?: string }
const GOOGLE_ERROR: Record<string, string> = {
  google_failed: '구글 로그인에 실패했어요. 다시 시도해 주세요',
  google_denied: '구글 로그인을 취소했어요',
  email_unverified: '구글이 확인하지 않은 이메일이라 쓸 수 없어요. 다른 구글 계정으로 시도해 주세요',
  account_mismatch: '이 이메일은 다른 구글 계정으로 가입돼 있어요. 가입한 구글 계정으로 들어와 주세요',
  in_app_browser: '카카오톡 같은 앱 안에서는 구글 로그인이 안 돼요. 크롬이나 사파리로 열거나 아래에서 인증번호로 시작해 주세요',
}
// 주소에 실려 온 날짜는 날짜 모양이고 있는 날일 때만 쓴다. 아니면 "NaN년…"이 뜨거나 formatDate가 다른 날로 굴린다(account 6-13절).
const day = (v?: string) => (v && /^\d{4}-\d{2}-\d{2}/.test(v) && !Number.isNaN(Date.parse(v.slice(0, 10))) ? v.slice(0, 10) : undefined)
function googleMessage({ code, open_at, until }: GoogleError) {
  if (code === 'signup_closed') return closed(day(open_at))
  const end = day(until)
  if (code === 'terminated' && end) return terminated(end)
  return Object.hasOwn(GOOGLE_ERROR, code) ? GOOGLE_ERROR[code] : '로그인하지 못했어요. 다시 시도해 주세요'
}

const LOCKED = '인증번호를 5번 틀려서 10분 뒤에 다시 할 수 있어요'
const OK = '✓ 인증되었습니다.'
const EXPIRED = '인증 시간이 지났어요. 다시 인증해 주세요'

// POST /api/auth/verify의 오류 중 칸 아래 글인 것(6-3절). terminated는 날짜를 넣는다.
const VERIFY_ERROR: Record<string, string> = {
  code_mismatch: '✕ 인증번호를 확인해주세요.',
  code_expired: '인증번호가 만료됐어요. 다시 받아 주세요',
  use_google: '이 계정은 구글로 가입했어요. 이전 화면의 "구글로 시작하기"로 들어와 주세요', // 구글로 가입한 계정은 구글로만 들어온다
}

type Role = 'student' | 'alumni'
const ROLES: [Role, string, string][] = [
  ['student', '재학생', '휴학생·졸업예정자도 재학생이에요'],
  ['alumni', '졸업생', '참여했던 활동의 리뷰를 남기고 후배 질문에 답해요'],
]

// 그림은 시안의 것이다(konnect_ui.html:1954).
const BACK = (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M15 18l-6-6 6-6" />
  </svg>
)

// 로그인(account 3-2절, 시안 konnect_ui.html:2500-2510, 2551-2555). /login에서 스플래시의 시작 버튼 뒤 단계다.
// 이미 가입한 이메일로 인증하면 onLoggedIn, 처음 가입은 신분을 골라 '다음'을 누르면 onNext다(account 8절).
// restore면 약관 동의에서 뒤로 온 것이거나 구글 로그인으로 처음 온 것이라 가입 중 상태를 되살린다(DIFF-216).
// 이 화면은 이메일 인증번호 쪽이다. 구글로 시작하기는 스플래시(Splash.tsx)에 있고 서버의 /api/auth/google로 이동한다.
// 이미 가입한 구글 계정은 서버가 로그인시켜 /로 돌려보내고, 처음이면 /login?signup=1(restore)이다. Gmail이 아닌 주소는 인증번호 칸 없이
// 신분 고르기만 보이고, Gmail은 아이디 칸과 인증됨으로 되살아나 인증번호 칸이 (비어 있는 채) 보인다. 거기서 '인증번호 다시 받기'를 누르면 구글 가입이 버려지고 인증번호 가입이 된다.
// 못 이으면 /login?error=<코드>(googleError)로 돌려보낸다.
export function Login({
  onBack,
  onLoggedIn,
  onNext,
  restore = false,
  googleError,
}: {
  onBack: () => void
  onLoggedIn?: () => void
  onNext?: (signup: Signup) => void
  restore?: boolean
  googleError?: GoogleError
}) {
  const terms = useSheet<TermsArgs>('terms')
  const [id, setId] = useState('')
  const [sentTo, setSentTo] = useState('') // 인증번호를 보낸 아이디
  const [code, setCode] = useState('')
  const [lock, setLock] = useState<{ id: string; until: string } | null>(null) // 5번 틀려 잠긴 아이디와 풀리는 시각(6-2절)
  const [result, setResult] = useState<string | null>(null) // 인증 결과. OK면 인증됨, 그 밖은 칸 아래 오류 글
  const [role, setRole] = useState<Role | null>(null)
  const idRef = useRef<HTMLInputElement>(null)
  const codeRef = useRef<HTMLInputElement>(null)
  const sendRef = useRef<HTMLButtonElement>(null)
  const sending = useRef(false)
  const busy = useRef(false) // 확인·다음을 기다리는 중
  // 다시 받거나 인증을 풀면 올린다. 그 전에 보낸 확인·다음의 응답은 늦게 와도 버린다. 다른 주소로 가입되지 않게 한다(DIFF-215).
  const round = useRef(0)
  const rolesRef = useRef<HTMLDivElement>(null)
  // 열릴 때의 값만 본다. '다음'은 /join으로 가기 전에 이 기록을 restore로 바꿔 쓰는데, 그때 다시 받지 않는다.
  const [restoring] = useState(restore)
  const [tries, setTries] = useState(0) // 되살리기의 '다시 시도'
  const [failed, setFailed] = useState(false) // 되살릴 값을 받지 못함(서버에 닿지 못함·500대)
  const [google, setGoogle] = useState<string | null>(null) // 구글로 인증된 Gmail이 아닌 주소(학교·회사 구글 계정). Gmail은 아래 아이디 칸으로 되살린다
  // 화면을 떠났는지. 구글 계정으로 되살리면 아이디 칸이 없으므로 칸이 아니라 이 값으로 본다.
  const mounted = useRef(true)
  const googleShown = useRef(false)
  const googleUrl = `${import.meta.env.BASE_URL}api/auth/google`

  // 인증번호 칸과 잠금은 칸에 적힌 아이디가 보낸·잠긴 아이디일 때만 보인다. 다른 주소로 인증되지 않고(DIFF-215와 같은 뜻),
  // 잠금은 그 이메일의 것이기 때문이다(4-2절). 되돌려 적으면 다시 보인다. 같은 메일함인지는 서버처럼 정리한 주소로 본다(4-1절).
  // 검사에 걸리는 값은 어느 아이디와도 같지 않다(서버도 검사를 통과한 값만 정리한다).
  const current = checkEmailId(id)
  const typed = current.error ? null : mailbox(current.id)
  const sent = sentTo !== '' && typed === mailbox(sentTo)
  const locked = lock !== null && typed === mailbox(lock.id)
  const verified = google !== null || (sent && result === OK)

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  // 구글 로그인이 못 이은 이유를 한 번 알린다.
  useEffect(() => {
    if (!googleError || googleShown.current) return
    googleShown.current = true
    toast(googleMessage(googleError))
  }, [googleError])

  // 풀리는 시각이 되면 칸과 다시 받기를 다시 켠다.
  useEffect(() => {
    if (!lock) return
    const t = setTimeout(() => setLock(null), Date.parse(lock.until) - Date.now())
    return () => clearTimeout(t)
  }, [lock])

  // 약관 동의에서 뒤로 오면 아이디, 인증됨, 고른 신분을 되살린다. 30분이 지났으면 처음 상태와 토스트다(DIFF-216~218).
  // 받지 못하면 그 자리에 안내와 '다시 시도'이고 공통 토스트는 띄우지 않는다(shell 4-5절).
  useEffect(() => {
    if (!restoring) return
    api<Signup>('GET', '/signup').then(
      (s) => {
        if (!mounted.current) return
        const back = s.sent_to.replace(/@gmail\.com$/i, '')
        if (back === s.sent_to) setGoogle(s.sent_to)
        else {
          setId(back)
          setSentTo(back)
          setResult(OK)
        }
        setRole(s.role)
      },
      (e: unknown) => {
        if (!mounted.current) return
        if (e instanceof ApiError && e.code === 'no_signup') toast(EXPIRED)
        else setFailed(true)
      },
    )
  }, [restoring, tries])

  // 보낸 아이디와 인증 결과, 고른 신분을 지운다. 다시 받아 인증해야 한다.
  function unsend() {
    round.current++
    setSentTo('')
    setCode('')
    setResult(null)
    setRole(null)
  }

  async function send() {
    if (sending.current || locked) return
    const checked = checkEmailId(id)
    setId(checked.id)
    if (checked.error) {
      toast(ID_ERROR[checked.error])
      idRef.current?.focus()
      return
    }
    sending.current = true
    try {
      await api('POST', '/auth/code', { body: { email_id: checked.id } })
    } catch (e) {
      // 기다리는 동안 화면을 떠났으면 아무것도 하지 않는다(성공 길은 아래).
      if (!mounted.current) return
      if (e instanceof ApiError && e.code === 'locked') setLock({ id: checked.id, until: (e.detail as { until: string }).until })
      else if (e instanceof ApiError && e.code === 'signup_closed') toast(closed(openAtOf(e)))
      else if (e instanceof ApiError && Object.hasOwn(SEND_ERROR, e.code)) toast(SEND_ERROR[e.code])
      else toastApiError(e)
      return
    } finally {
      sending.current = false
    }
    if (!mounted.current) return
    // 다시 받으면 이전 인증 결과를 지운다(PLAN-507). 열린 칸에 초점을 옮기려고 바로 그린다.
    // 기다리는 동안 아이디를 고쳤으면 칸은 닫힌 채다(위의 sent).
    round.current++
    flushSync(() => {
      setSentTo(checked.id)
      setCode('')
      setResult(null)
      setRole(null)
    })
    codeRef.current?.focus()
    toast('인증번호를 보냈어요')
  }

  // 인증번호 확인(3-2절, 6-3절). 6자리를 다 넣거나 칸에서 Enter면 부른다.
  async function verify(value: string) {
    if (busy.current || locked || result === OK) return
    busy.current = true
    const at = round.current
    let res: { result: 'member' | 'new' }
    try {
      res = await api('POST', '/auth/verify', { body: { email_id: sentTo, code: value } })
    } catch (e) {
      if (!mounted.current || at !== round.current) return
      if (e instanceof ApiError && e.code === 'locked') {
        // 칸이 흐려지며(disabled) 초점을 잃으므로 흐린 다시 받기로 옮긴다.
        flushSync(() => {
          setLock({ id: sentTo, until: (e.detail as { until: string }).until })
          setResult(null)
        })
        sendRef.current?.focus()
      } else if (e instanceof ApiError && e.code === 'terminated') {
        setResult(terminated((e.detail as { until: string }).until))
      } else if (e instanceof ApiError && Object.hasOwn(VERIFY_ERROR, e.code)) {
        setResult(VERIFY_ERROR[e.code])
        // 틀리면 칸의 글자를 골라 둔 채 초점을 둔다(시안 konnect_ui.html:2501).
        if (e.code === 'code_mismatch') codeRef.current?.select()
      } else if (e instanceof ApiError && e.code === 'signup_closed') toast(closed(openAtOf(e)))
      else toastApiError(e)
      return
    } finally {
      busy.current = false
    }
    if (!mounted.current) return
    // 이미 가입한 이메일이면 서버가 이미 로그인시켰으므로 다시 받은 뒤 늦게 왔어도 간다.
    if (res.result === 'member') onLoggedIn?.()
    else if (at === round.current) {
      // 열린 고르기가 보이게 스크롤한다(시안 konnect_ui.html:2501). jsdom에는 scrollIntoView가 없다.
      flushSync(() => setResult(OK))
      rolesRef.current?.scrollIntoView?.({ block: 'nearest', behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
    }
  }

  // '다음'(3-2절, 6-4절). 고른 신분을 가입 중 상태에 적고, 받은 응답을 약관 동의에 넘긴다.
  async function next() {
    if (busy.current) return
    busy.current = true
    const at = round.current
    let signup: Signup
    try {
      signup = await api<Signup>('PUT', '/signup', { body: { role } })
    } catch (e) {
      if (!mounted.current || at !== round.current) return
      if (e instanceof ApiError && e.code === 'no_signup') {
        // 누른 '다음'이 흐려져(disabled) 초점을 잃으므로 처음 칸으로 옮긴다. 구글 계정이었으면 칸이 아직 없어 바로 그린 뒤 옮긴다.
        flushSync(() => {
          setId('')
          setGoogle(null)
          unsend()
        })
        toast(EXPIRED)
        idRef.current?.focus()
      } else if (e instanceof ApiError && e.code === 'bad_role') toast('입력한 값을 확인해 주세요')
      else toastApiError(e)
      return
    } finally {
      busy.current = false
    }
    if (mounted.current && at === round.current) onNext?.(signup)
  }

  // 인증번호 칸 아래 글: 잠금, 인증 결과, 보냈다는 안내 순서다.
  const codeMsg = locked ? LOCKED : (result ?? `${sentTo}@gmail.com(으)로 보냈어요. 메일이 안 보이면 스팸함도 확인해 주세요`)
  const codeMsgClass = locked ? 'code-msg no' : result === OK ? 'code-msg ok' : result ? 'code-msg no' : 'label'

  const top = (
    <div className="bar-top">
      <button type="button" className="icon-btn back" aria-label="이전" onClick={onBack}>
        {BACK}
      </button>
    </div>
  )
  if (failed)
    return (
      <main className="login">
        {top}
        <LoadError
          onRetry={() => {
            setFailed(false)
            setTries((n) => n + 1)
            // 누른 버튼이 사라지므로 초점을 화면 자리로 옮긴다(ScreenError와 같다).
            document.getElementById('screen')?.focus()
          }}
        />
      </main>
    )

  // 안내는 화면 읽기 프로그램이 읽도록 늘 그려 둔 알림 칸에 쓰고 칸과 잇는다(fields/common.tsx의 useCheck와 같다).
  // 잠기면 누른 버튼이 초점을 잃지 않게 disabled 대신 aria-disabled로 흐린다.
  return (
    <main className="login">
      {top}
      <div className="ob-body">
        <div>
          <h1 className="title">{'구글 이메일로\n시작해요'}</h1>
          {google === null && <p className="lede">구글 이메일 아이디를 적어 주세요. 메일로 받은 인증번호를 넣으면 로그인돼요</p>}
        </div>
        {google !== null && (
          <div className="google-done">
            <p className="code-msg ok" role="status">
              {OK}
            </p>
            <p className="google-mail">{google}</p>
            <a className="login-switch" href={googleUrl}>
              다른 구글 계정으로
            </a>
          </div>
        )}
        {/* 아이디 칸에서 Enter도 보낸다(PLAN-507). */}
        {google === null && (
          <form
            className="field"
            onSubmit={(e) => {
              e.preventDefault()
              void send()
            }}
          >
            <label htmlFor="mailId">구글 이메일</label>
            <div className="mail-box">
              <input
                ref={idRef}
                className="input"
                id="mailId"
                type="text"
                inputMode="email"
                autoComplete="username"
                autoCapitalize="off"
                spellCheck={false}
                placeholder="아이디"
                aria-describedby="mailIdMsg"
                value={id}
                onChange={(e) => {
                  setId(e.target.value)
                  // 인증된 뒤 고치면 인증을 풀고 다시 받아 인증한다. 다른 주소로 가입되지 않게 한다(DIFF-215).
                  if (result === OK) unsend()
                }}
              />
              <span className="mail-domain">@gmail.com</span>
            </div>
            {/* 인증번호 칸이 아직 없으면 잠금 안내는 아이디 칸 아래다(6-2절). */}
            <p className="code-msg no" id="mailIdMsg" role="status">
              {!sent && locked && LOCKED}
            </p>
            <button ref={sendRef} type="submit" className={sent ? 'cta sm mail-send' : 'cta'} aria-disabled={locked}>
              {sent ? '인증번호 다시 받기' : '인증번호 받기'}
            </button>
          </form>
        )}
        {sent && (
          // 인증번호 칸에서 Enter도 바로 확인한다(시안 konnect_ui.html:3429).
          <form
            className="field"
            onSubmit={(e) => {
              e.preventDefault()
              void verify(code)
            }}
          >
            <label htmlFor="mailCode">인증번호</label>
            <div className="mail-box">
              <input
                ref={codeRef}
                className="input"
                id="mailCode"
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder="6자리 숫자"
                aria-describedby="mailCodeMsg"
                value={code}
                disabled={locked}
                readOnly={result === OK}
                onChange={(e) => {
                  // 숫자만 남기고 6자리가 되면 바로 확인한다. 고치기 시작하면 앞 결과 글을 지운다(시안 konnect_ui.html:3410-3413).
                  // 6자리는 숫자로 센다(maxLength는 붙여 넣은 '123 456'을 자른다). 숫자가 그대로면 같은 번호를 다시 확인하지 않는다.
                  const v = e.target.value.replace(/\D/g, '')
                  if (v.length > 6 || v === code) return
                  setCode(v)
                  setResult(null)
                  if (v.length === 6) void verify(v)
                }}
              />
            </div>
            <p className={codeMsgClass} id="mailCodeMsg" role="status">
              {codeMsg}
            </p>
          </form>
        )}
        {verified && (
          <div ref={rolesRef} className="role-checks" role="radiogroup" aria-label="재학생·졸업생">
            {ROLES.map(([value, name, hint]) => (
              <label key={value} className="role-check">
                <input type="radio" name="role" checked={role === value} onChange={() => setRole(value)} />
                <span className="radio" />
                <span>
                  <b>{name}</b>
                  <small>{hint}</small>
                </span>
              </label>
            ))}
          </div>
        )}
      </div>
      <div className="foot">
        <button type="button" className="cta" disabled={!verified || !role} onClick={() => void next()}>
          다음
        </button>
        <button type="button" className="login-privacy" onClick={() => terms.show({ kind: 'privacy' })}>
          개인정보 처리방침
        </button>
      </div>
      <TermsSheet name="terms" />
    </main>
  )
}
