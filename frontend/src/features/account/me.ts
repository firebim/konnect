import { replace, type LoaderFunctionArgs } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { Me, Signup } from '../../api/types.ts'
import { toast } from '../../components/Toast.tsx'

export type ConsentKind = 'opt_info' | 'opt_career' | 'alumni_share'

// 다른 탭에서 계정이 바뀌어 요청의 me_id가 세션의 사용자와 어긋났다(account 6-7절·6-8절·6-9절). 서버는 아무것도 바꾸지 않았다.
export const ACCOUNT_CHANGED = '다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요'

// me_id를 싣는 요청의 오류 토스트. toastApiError와 같되 409 account_changed는 위 글이다.
export function toastMeError(err: unknown, text?: string) {
  if (err instanceof ApiError && err.code === 'account_changed') toast(ACCOUNT_CHANGED)
  else toastApiError(err, text)
}

// [선택] 동의를 저장한다(account 6-8절). meId는 화면이 아는 내 계정 번호이고, 서버는 세션의 사용자와 다르면 거절한다.
// 실패하면 6-8절 표의 토스트를 띄우고 그대로 던진다.
export async function saveConsent(meId: number, kind: ConsentKind, agreed: boolean) {
  try {
    await api('PUT', `/me/consents/${kind}`, { body: { me_id: meId, agreed } })
  } catch (e) {
    if (e instanceof ApiError && e.code === 'no_department') toast('학과가 없어 동문 정보 제공에 동의할 수 없어요')
    else toastMeError(e, e instanceof ApiError && e.code === 'bad_kind' ? '입력한 값을 확인해 주세요' : undefined)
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

// /login의 단계(account 3-1절·3-2절). restore는 가입 중 상태를 되살리는 로그인 단계다(DIFF-216).
export type LoginStep = 'splash' | 'login' | 'restore'

// joinLoader가 /login으로 보낼 때는 스플래시가 아니라 로그인 단계다(DIFF-218). loader가 보내는 옮기기에는 기록 상태를
// 실을 수 없어 여기에 적고, /login 화면(App.tsx의 LoginSteps)이 그 기록의 상태로 옮긴 뒤 지운다.
export const fromJoin: { step: Exclude<LoginStep, 'splash'> | null } = { step: null }

// 로그인 '다음'이 받은 PUT /api/signup 응답(6-4절). 곧이어 /join으로 옮길 때 joinLoader가 GET /api/signup 대신 한 번 쓰고
// 지운다(front.md F28). loader는 기록 상태를 읽지 못해 fromJoin처럼 여기에 적는다.
export const fromLogin: { signup: Signup | null } = { signup: null }

// /join(account 3-1절·8절, shell 4-2절 갈래 1·3). 로그인돼 있으면 온보딩이라 GET /api/signup을 부르지 않고 null이다.
// 로그인돼 있지 않으면 가입 중인지 묻는다. 가입 중이면 약관 동의, 30분이 지났으면 토스트와 로그인 처음 상태다.
export async function joinLoader({ request }: LoaderFunctionArgs): Promise<Signup | null> {
  const given = fromLogin.signup
  fromLogin.signup = null
  if (await fetchMe(request)) return null
  if (given) return given
  let signup: Signup
  try {
    signup = await api<Signup>('GET', '/signup')
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 401 && e.code === 'no_signup')) throw e
    toast('인증 시간이 지났어요. 다시 인증해 주세요')
    fromJoin.step = 'login'
    throw replace('/login')
  }
  // 신분을 고르기 전이면 약관 동의를 열 수 없다. 로그인 화면이 인증된 상태를 되살리므로 신분만 고르면 된다
  // (시안과-다른-것 70번).
  if (!signup.role) {
    fromJoin.step = 'restore'
    throw replace('/login')
  }
  return signup
}
