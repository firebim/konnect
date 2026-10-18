import { afterEach, expect, test, vi } from 'vitest'
import { api, ApiError } from './client.ts'

// 서버 대신 fetch가 돌려줄 응답(또는 닿지 못함)을 정한다.
function stubFetch(result: Response | Error) {
  const fetch = vi.fn(async () => {
    if (result instanceof Error) throw result
    return result
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.restoreAllMocks()
})

test('주소는 앞부분 뒤에 api와 경로를 붙인다', async () => {
  vi.stubEnv('BASE_URL', '/konnect/')
  const fetch = stubFetch(json(200, {}))
  await api('GET', '/programs')
  expect(fetch).toHaveBeenCalledWith('/konnect/api/programs', expect.anything())
})

test('쿠키가 함께 가고 본문은 JSON으로 주고받는다', async () => {
  const fetch = stubFetch(json(200, { ok: true }))
  const res = await api('POST', '/auth/code', { body: { email_id: 'konnect.sample01' } })
  expect(res).toEqual({ ok: true })
  expect(fetch).toHaveBeenCalledWith('/api/auth/code', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: '{"email_id":"konnect.sample01"}',
    signal: expect.any(AbortSignal),
  })
})

test('204는 빈 값이다', async () => {
  stubFetch(new Response(null, { status: 204 }))
  expect(await api<null>('POST', '/auth/logout', { body: {} })).toBeNull()
})

test('경로가 /글자 모양이 아니면 서버를 부르지 않고 오류를 던진다', async () => {
  const fetch = stubFetch(json(200, {}))
  await expect(api('POST', '/programs/../me/restart')).rejects.toThrow('api 경로')
  await expect(api('GET', '/programs/1?x=1')).rejects.toThrow('api 경로')
  // @ts-expect-error 앞의 '/'가 없으면 자료형 검사에서도 걸린다.
  await expect(api('GET', 'me')).rejects.toThrow('api 경로')
  expect(fetch).not.toHaveBeenCalled()
})

test('15초 안에 답이 없으면 status가 0이고 원래 오류를 cause로 붙인다', async () => {
  const timeout = vi.spyOn(AbortSignal, 'timeout')
  const aborted = new DOMException('signal timed out', 'TimeoutError')
  // jsdom의 DOMException은 Error가 아니라서 stubFetch 대신 바로 거절한다.
  const fetch = vi.fn().mockRejectedValue(aborted)
  vi.stubGlobal('fetch', fetch)
  const err = await api('GET', '/me').catch((e) => e)
  expect(timeout).toHaveBeenCalledWith(15_000)
  expect(fetch).toHaveBeenCalledWith('/api/me', expect.objectContaining({ signal: timeout.mock.results[0]?.value }))
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 0, code: '', detail: null, cause: aborted })
})

test('본문이 JSON이 아닌 200은 status가 0이다', async () => {
  stubFetch(new Response('<html>점검 중</html>', { status: 200 }))
  const err = await api('GET', '/me').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 0, code: '', detail: null })
})

test('본문을 JSON으로 바꾸지 못하는 코드 실수는 닿지 못함으로 바꾸지 않는다', async () => {
  const fetch = stubFetch(json(200, {}))
  await expect(api('PATCH', '/me', { body: { gpa: 1n } })).rejects.toThrow(TypeError)
  expect(fetch).not.toHaveBeenCalled()
})

test('query는 값이 null·undefined인 칸을 빼고 주소 뒤에 붙인다', async () => {
  // 세 번 부르므로 응답을 매번 새로 만든다(본문은 한 번만 읽힌다).
  const fetch = vi.fn(async (_url: string, _init?: RequestInit) => json(200, {}))
  vi.stubGlobal('fetch', fetch)
  await api('GET', '/programs', { query: { tab: 'saved', q: null, category: undefined } })
  await api('GET', '/programs/pick', { query: { q: '해외 연수', page: 2 } })
  await api('GET', '/programs', { query: { q: null } })
  expect(fetch.mock.calls.map((c) => c[0])).toEqual([
    '/api/programs?tab=saved',
    '/api/programs/pick?q=%ED%95%B4%EC%99%B8+%EC%97%B0%EC%88%98&page=2',
    '/api/programs',
  ])
})

test.each([
  ['File', new File(['png'], 'me.png', { type: 'image/png' })],
  ['Blob', new Blob(['jpg'], { type: 'image/jpeg' })],
  ['FormData', new FormData()],
])('%s 본문은 바꾸지 않고 보내고 Content-Type을 붙이지 않는다', async (_, body) => {
  const fetch = stubFetch(json(200, {}))
  await api('PUT', '/me/photo', { body })
  expect(fetch).toHaveBeenCalledWith('/api/me/photo', expect.objectContaining({ body, headers: undefined }))
})

test.each(['not_logged_in', 'no_signup'])('401 %s도 다른 오류처럼 ApiError만 던진다', async (code) => {
  stubFetch(json(401, { detail: { code } }))
  const err = await api('GET', '/signup').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 401, code, detail: { code } })
})

test('오류 응답은 상태 코드와 detail.code, 더 오는 칸을 가진 ApiError다', async () => {
  const detail = { code: 'too_soon', resend_at: '2026-10-26T14:20:00+09:00' }
  stubFetch(json(429, { detail }))
  const err = await api('POST', '/auth/code').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 429, code: 'too_soon', detail })
})

test('422는 code가 빈 글자이고 detail 목록을 그대로 둔다', async () => {
  const detail = [{ loc: ['body', 'gpa'], msg: 'Input should be less than or equal to 4.5', type: 'less_than_equal' }]
  stubFetch(json(422, { detail }))
  const err = await api('PATCH', '/me', { body: { gpa: 4.6 } }).catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 422, code: '', detail })
})

test('본문이 JSON이 아닌 500대는 code가 빈 글자다', async () => {
  stubFetch(new Response('<html>502 Bad Gateway</html>', { status: 502 }))
  const err = await api('GET', '/me').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 502, code: '', detail: null })
})

test('서버에 닿지 못하면 status가 0이다', async () => {
  stubFetch(new TypeError('Failed to fetch'))
  const err = await api('GET', '/me').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 0, code: '', detail: null })
})
