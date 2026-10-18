// 서버 호출은 모두 api()를 거친다(base 5-3절). 경로는 '/api' 뒤를 '/'로 시작해 쓴다. 예: api('GET', '/me')

// 2xx가 아닌 응답. 서버에 닿지 못했거나 15초 안에 답이 없거나 2xx 본문이 JSON이 아니면 status는 0이다.
export class ApiError extends Error {
  status: number
  code: string // detail.code. 없으면(422, JSON이 아닌 본문) 빈 글자
  detail: unknown // 받은 detail 그대로(422의 목록, 더 오는 칸). 없으면 null

  constructor(status: number, code: string, detail: unknown, options?: ErrorOptions) {
    super(`API 오류 ${status} ${code}`, options)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.detail = detail
  }
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

export async function api<T = unknown>(method: Method, path: `/${string}`, { body }: { body?: unknown } = {}): Promise<T> {
  // 주소 칸의 값(예: '..%2F')으로 다른 API를 부르지 못하게 경로 모양을 먼저 본다. 검색어 같은 값은 경로에 붙이지 않는다.
  if (!/^(\/[A-Za-z0-9_-]+)+$/.test(path)) throw new Error(`api 경로가 아니다: ${path}`)
  // 본문을 바꾸다 난 코드 실수가 '닿지 못함'으로 바뀌지 않게 try 밖에서 바꾼다.
  const json = body === undefined ? undefined : JSON.stringify(body)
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
      headers: json === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: json,
      signal: AbortSignal.timeout(15_000),
    })
  } catch (e) {
    throw new ApiError(0, '', null, { cause: e })
  }
  if (res.status === 204) return null as T // 204인 API는 api<null>로 부른다.
  if (res.ok) {
    // 200인데 본문이 JSON이 아니거나(HTML) 받다가 끊기면 닿지 못한 것으로 본다.
    return res.json().catch((e) => {
      throw new ApiError(0, '', null, { cause: e })
    })
  }
  const detail = await res.json().then(
    (b) => b?.detail ?? null,
    () => null,
  )
  throw new ApiError(res.status, typeof detail?.code === 'string' ? detail.code : '', detail)
}
