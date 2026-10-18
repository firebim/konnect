import { replace, type LoaderFunctionArgs } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import type { Me, Signup } from '../../api/types.ts'
import { toast } from '../../components/Toast.tsx'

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

// /join(account 3-1절·8절, shell 4-2절 갈래 1·3). 로그인돼 있으면 온보딩이라 GET /api/signup을 부르지 않고 null이다.
// 로그인돼 있지 않으면 가입 중인지 묻는다. 가입 중이면 약관 동의, 30분이 지났으면 토스트와 로그인 처음 상태다.
export async function joinLoader({ request }: LoaderFunctionArgs): Promise<Signup | null> {
  if (await fetchMe(request)) return null
  try {
    return await api<Signup>('GET', '/signup')
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 401 && e.code === 'no_signup')) throw e
    toast('인증 시간이 지났어요. 다시 인증해 주세요')
    throw replace('/login')
  }
}
