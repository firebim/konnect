import { replace, type LoaderFunctionArgs } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import type { Me, Signup } from '../../api/types.ts'
import { toast } from '../../components/Toast.tsx'
import { loadGain } from '../programs/gain.ts'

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

// 온보딩의 처음 데이터: '지금 모르는 프로그램 N개'(account 3-5절). opt_info에 동의한 재학생만 보이므로 그때만 받는다.
// 덧붙이는 수라 받지 못해도 온보딩을 막지 않고 0처럼 그 부분을 뺀다.
export type Onboarding = { unknown: number }

// /join(account 3-1절·8절, shell 4-2절 갈래 1·3). 로그인돼 있으면 온보딩이라 GET /api/signup을 부르지 않는다.
// 로그인돼 있지 않으면 가입 중인지 묻는다. 가입 중이면 약관 동의, 30분이 지났으면 토스트와 로그인 처음 상태다.
export async function joinLoader({ request }: LoaderFunctionArgs): Promise<Signup | Onboarding> {
  const me = await fetchMe(request)
  if (me) {
    const gain = me.role === 'student' && me.consents.opt_info ? await loadGain().catch(() => null) : null
    return { unknown: gain?.unknown_total ?? 0 }
  }
  let signup: Signup
  try {
    signup = await api<Signup>('GET', '/signup')
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 401 && e.code === 'no_signup')) throw e
    toast('인증 시간이 지났어요. 다시 인증해 주세요')
    throw replace('/login')
  }
  // 신분을 고르기 전이면 약관 동의를 열 수 없다. 로그인 화면이 인증된 상태를 되살리므로 신분만 고르면 된다
  // (시안과-다른-것 70번).
  if (!signup.role) throw replace('/login')
  return signup
}
