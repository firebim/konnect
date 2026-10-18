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
  })
})

test('204는 빈 값이다', async () => {
  stubFetch(new Response(null, { status: 204 }))
  expect(await api('DELETE', '/programs/41290/save')).toBeNull()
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
