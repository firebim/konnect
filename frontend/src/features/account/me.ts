import { replace, type LoaderFunctionArgs } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { Me, Signup } from '../../api/types.ts'
import { toast } from '../../components/Toast.tsx'

export type ConsentKind = 'opt_info' | 'opt_career' | 'alumni_share'

// [선택] 동의를 저장한다(account 6-8절). 실패하면 6-8절 표의 토스트를 띄우고 그대로 던진다.
export async function saveConsent(kind: ConsentKind, agreed: boolean) {
  try {
    await api('PUT', `/me/consents/${kind}`, { body: { agreed } })
  } catch (e) {
    if (e instanceof ApiError && e.code === 'no_department') toast('학과가 없어 동문 정보 제공에 동의할 수 없어요')
    else toastApiError(e, e instanceof ApiError && e.code === 'bad_kind' ? '입력한 값을 확인해 주세요' : undefined)
    throw e
  }
}

// 한 번 옮길 때 그 주소의 loader들은 같은 request를 받는다. 맨 위 주소와 /join이 함께 돌아도 GET /api/me는 한 번이다.
const meOf = new WeakMap<Request, Promise<Me | null>>()

// GET /api/me. 로그인돼 있지 않으면(401 not_logged_in) null이다(account 8절).
export function fetchMe(request: Request): Promise<Me | null> {
  let me = meOf.get(request)
  if (!me) {
    me = api<Me>('GET', '/me').catch((e: unknown) => {
      if (e instanceof ApiError && e.status === 401 && e.code === 'not_logged_in') return null
      throw e
    })
    meOf.set(request, me)
  }
  return me
}

// joinLoader가 /login으로 보낼 때는 스플래시가 아니라 로그인 단계(처음 상태)다(DIFF-218). loader가 보내는 옮기기에는
// 기록 상태를 실을 수 없어 여기에 적고, loginLoader가 읽고 지운다.
let toLoginStep = false

// 온보딩의 '처음부터'도 /login을 로그인 단계(처음 상태)로 연다(account 3-5절).
export function openLoginStep() {
  toLoginStep = true
}

// /login(account 3-1절·3-2절). 첫 화면은 스플래시의 시작 버튼이다(DIFF-223).
export function loginLoader(): 'splash' | 'login' {
  const step = toLoginStep ? 'login' : 'splash'
  toLoginStep = false
  return step
}

// /join(account 3-1절·8절, shell 4-2절 갈래 1·3). 로그인돼 있으면 온보딩이라 GET /api/signup을 부르지 않고 null이다.
// 로그인돼 있지 않으면 가입 중인지 묻는다. 가입 중이면 약관 동의, 30분이 지났으면 토스트와 로그인 처음 상태다.
export async function joinLoader({ request }: LoaderFunctionArgs): Promise<Signup | null> {
  if (await fetchMe(request)) return null
  let signup: Signup
  try {
    signup = await api<Signup>('GET', '/signup')
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 401 && e.code === 'no_signup')) throw e
    toast('인증 시간이 지났어요. 다시 인증해 주세요')
    toLoginStep = true
    throw replace('/login')
  }
  // 신분을 고르기 전이면 약관 동의를 열 수 없다. 로그인 화면이 인증된 상태를 되살리므로 신분만 고르면 된다
  // (시안과-다른-것 70번).
  if (!signup.role) {
    toLoginStep = true
    throw replace('/login')
  }
  return signup
}
