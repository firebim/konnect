import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { ApiError, api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import { useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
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

const LOCKED = '인증번호를 5번 틀려서 10분 뒤에 다시 할 수 있어요'

// 그림은 시안의 것이다(konnect_ui.html:1954).
const BACK = (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M15 18l-6-6 6-6" />
  </svg>
)

// 로그인(account 3-2절, 시안 konnect_ui.html:2500-2510, 2551-2555). /login에서 스플래시의 시작 버튼 뒤 단계다.
// 인증과 재학생·졸업생 고르기는 F27이 더한다.
export function Login({ onBack }: { onBack: () => void }) {
  const terms = useSheet<TermsArgs>('terms')
  const [id, setId] = useState('')
  const [sentTo, setSentTo] = useState('') // 인증번호를 보낸 아이디
  const [code, setCode] = useState('')
  const [lock, setLock] = useState<{ id: string; until: string } | null>(null) // 5번 틀려 잠긴 아이디와 풀리는 시각(6-2절)
  const idRef = useRef<HTMLInputElement>(null)
  const codeRef = useRef<HTMLInputElement>(null)
  const sending = useRef(false)

  // 인증번호 칸과 잠금은 칸에 적힌 아이디가 보낸·잠긴 아이디일 때만 보인다. 다른 주소로 인증되지 않고(DIFF-215와 같은 뜻),
  // 잠금은 그 이메일의 것이기 때문이다(4-2절). 되돌려 적으면 다시 보인다. 같은 메일함인지는 서버처럼 정리한 주소로 본다(4-1절).
  // 검사에 걸리는 값은 어느 아이디와도 같지 않다(서버도 검사를 통과한 값만 정리한다).
  const current = checkEmailId(id)
  const typed = current.error ? null : mailbox(current.id)
  const sent = sentTo !== '' && typed === mailbox(sentTo)
  const locked = lock !== null && typed === mailbox(lock.id)

  // 풀리는 시각이 되면 칸과 다시 받기를 다시 켠다.
  useEffect(() => {
    if (!lock) return
    const t = setTimeout(() => setLock(null), Date.parse(lock.until) - Date.now())
    return () => clearTimeout(t)
  }, [lock])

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
      if (!idRef.current) return
      if (e instanceof ApiError && e.code === 'locked') setLock({ id: checked.id, until: (e.detail as { until: string }).until })
      else if (e instanceof ApiError && Object.hasOwn(SEND_ERROR, e.code)) toast(SEND_ERROR[e.code])
      else toastApiError(e)
      return
    } finally {
      sending.current = false
    }
    if (!idRef.current) return
    // 다시 받으면 이전 인증 결과를 지운다(PLAN-507). 열린 칸에 초점을 옮기려고 바로 그린다.
    // 기다리는 동안 아이디를 고쳤으면 칸은 닫힌 채다(위의 sent).
    flushSync(() => {
      setSentTo(checked.id)
      setCode('')
    })
    codeRef.current?.focus()
    toast('인증번호를 보냈어요')
  }

  // 안내는 화면 읽기 프로그램이 읽도록 늘 그려 둔 알림 칸에 쓰고 칸과 잇는다(fields/common.tsx의 useCheck와 같다).
  // 잠기면 누른 버튼이 초점을 잃지 않게 disabled 대신 aria-disabled로 흐린다.
  return (
    <main className="login">
      <div className="bar-top">
        <button type="button" className="icon-btn back" aria-label="이전" onClick={onBack}>
          {BACK}
        </button>
      </div>
      <div className="ob-body">
        <div>
          <h1 className="title">{'구글 이메일로\n시작해요'}</h1>
          <p className="lede">구글 이메일 아이디를 적어 주세요. 메일로 받은 인증번호를 넣으면 로그인돼요</p>
        </div>
        {/* 아이디 칸에서 Enter도 보낸다(PLAN-507). */}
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
              onChange={(e) => setId(e.target.value)}
            />
            <span className="mail-domain">@gmail.com</span>
          </div>
          {/* 인증번호 칸이 아직 없으면 잠금 안내는 아이디 칸 아래다(6-2절). */}
          <p className="code-msg no" id="mailIdMsg" role="status">
            {!sent && locked && LOCKED}
          </p>
          <button type="submit" className={sent ? 'cta sm mail-send' : 'cta'} aria-disabled={locked}>
            {sent ? '인증번호 다시 받기' : '인증번호 받기'}
          </button>
        </form>
        {sent && (
          <div className="field">
            <label htmlFor="mailCode">인증번호</label>
            <div className="mail-box">
              <input
                ref={codeRef}
                className="input"
                id="mailCode"
                inputMode="numeric"
                maxLength={6}
                autoComplete="one-time-code"
                placeholder="6자리 숫자"
                aria-describedby="mailCodeMsg"
                value={code}
                disabled={locked}
                onChange={(e) => setCode(e.target.value)}
              />
            </div>
            <p className={locked ? 'code-msg no' : 'label'} id="mailCodeMsg" role="status">
              {locked ? LOCKED : `${sentTo}@gmail.com(으)로 보냈어요. 메일이 안 보이면 스팸함도 확인해 주세요`}
            </p>
          </div>
        )}
      </div>
      <div className="foot">
        <button type="button" className="cta" disabled>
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
