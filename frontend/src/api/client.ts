// 서버 호출은 모두 api()를 거친다(base 5-3절). 경로는 '/api' 뒤를 '/'로 시작해 쓴다. 예: api('GET', '/me')

// 2xx가 아닌 응답. 서버에 닿지 못하면 status는 0이다.
export class ApiError extends Error {
  status: number
  code: string // detail.code. 없으면(422, JSON이 아닌 본문) 빈 글자
  detail: unknown // 받은 detail 그대로(422의 목록, 더 오는 칸). 없으면 null

  constructor(status: number, code: string, detail: unknown) {
    super(`API 오류 ${status} ${code}`)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.detail = detail
  }
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

export async function api<T = unknown>(method: Method, path: string, { body }: { body?: unknown } = {}): Promise<T> {
  let res: Response
  // 가짜 응답(src/mocks/)은 켰을 때만 불러 운영 빌드의 기본 묶음에 넣지 않는다. 값은 글자라 'true'만 켠다.
  if (import.meta.env.VITE_USE_MOCKS === 'true') {
    const { mockApi } = await import('../mocks/index.ts')
    return mockApi(method, path, body) as T
  }
  try {
    // 같은 출처라 로그인 쿠키가 그대로 간다.
    res = await fetch(`${import.meta.env.BASE_URL}api${path}`, {
      method,
      credentials: 'same-origin',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, '', null)
  }
  if (res.ok) return res.status === 204 ? (null as T) : res.json()
  const detail = await res.json().then(
    (b) => b?.detail ?? null,
    () => null,
  )
  throw new ApiError(res.status, typeof detail?.code === 'string' ? detail.code : '', detail)
}
