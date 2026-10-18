import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { toast } from '../components/Toast.tsx'
import { ApiError } from './client.ts'
import { onUnauthorized, SAVE_FAILED, toastApiError } from './errors.ts'

vi.mock('../components/Toast.tsx', () => ({ toast: vi.fn() }))

beforeEach(() => {
  vi.mocked(toast).mockClear()
})

// console 감시(spyOn)는 시험이 실패해도 다음 시험 전에 풀린다.
afterEach(() => {
  vi.restoreAllMocks()
})

const CONNECTION = '연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요'
const OTHER_4XX = '요청을 처리하지 못했어요. 다시 시도해 주세요'

test.each([
  ['서버에 닿지 못함', new ApiError(0, '', null), CONNECTION],
  ['500대', new ApiError(503, '', null), CONNECTION],
  ['화면이 고르지 않은 코드 있는 500대', new ApiError(502, 'mail_failed', { code: 'mail_failed' }), CONNECTION],
  ['422', new ApiError(422, '', [{ loc: ['body', 'gpa'], input: 4.6 }]), '입력한 값을 확인해 주세요'],
  ['not_logged_in이 아닌 401', new ApiError(401, 'no_signup', { code: 'no_signup' }), OTHER_4XX],
])('%s는 공통 문구 토스트다', (_, err, text) => {
  toastApiError(err)
  expect(toast).toHaveBeenCalledOnce()
  expect(toast).toHaveBeenCalledWith(text)
})

test.each([400, 403, 404, 409, 429])('화면이 고르지 않은 그 밖의 %i는 공통 문구 토스트다', (status) => {
  toastApiError(new ApiError(status, 'some_code', { code: 'some_code' }))
  expect(toast).toHaveBeenCalledOnce()
  expect(toast).toHaveBeenCalledWith(OTHER_4XX)
})

test('401 not_logged_in은 토스트를 띄우지 않는다', () => {
  toastApiError(new ApiError(401, 'not_logged_in', { code: 'not_logged_in' }))
  expect(toast).not.toHaveBeenCalled()
})

test('422의 detail(보낸 값)을 console에 찍지 않는다', () => {
  const logs = (['log', 'info', 'warn', 'error', 'debug'] as const).map((k) => vi.spyOn(console, k))
  toastApiError(new ApiError(422, '', [{ loc: ['body', 'gpa'], input: 4.6 }]))
  for (const log of logs) expect(log).not.toHaveBeenCalled()
})

test('ApiError가 아닌 오류(코드 실수)는 토스트로 감추지 않고 다시 던진다', () => {
  const bug = new TypeError('x is undefined')
  expect(() => toastApiError(bug)).toThrow(bug)
  expect(toast).not.toHaveBeenCalled()
})

const notLoggedIn = () => new ApiError(401, 'not_logged_in', { code: 'not_logged_in' })

test('맡긴 함수가 없으면 401 not_logged_in에도 아무것도 하지 않는다', async () => {
  // 앞 시험이 맡긴 함수가 남지 않게 모듈을 새로 불러온다.
  vi.resetModules()
  const fresh = await import('./errors.ts')
  const { ApiError: FreshApiError } = await import('./client.ts')
  const { toast: freshToast } = await import('../components/Toast.tsx')
  expect(() => fresh.toastApiError(new FreshApiError(401, 'not_logged_in', null))).not.toThrow()
  expect(freshToast).not.toHaveBeenCalled()
})

test('401 not_logged_in은 토스트 없이 맡긴 함수를 한 번 부른다', () => {
  const toLogin = vi.fn()
  onUnauthorized(toLogin)
  toastApiError(notLoggedIn())
  expect(toLogin).toHaveBeenCalledOnce()
  expect(toast).not.toHaveBeenCalled()
})

test.each([
  ['서버에 닿지 못함', new ApiError(0, '', null)],
  ['500', new ApiError(500, '', null)],
  ['422', new ApiError(422, '', [])],
  ['409', new ApiError(409, 'not_saved', { code: 'not_saved' })],
])('두 번째 값을 주면 %s도 그 문구다', (_, err) => {
  toastApiError(err, SAVE_FAILED)
  expect(toast).toHaveBeenCalledOnce()
  expect(toast).toHaveBeenCalledWith('저장하지 못했어요. 다시 시도해 주세요')
})

test('두 번째 값을 줘도 401 not_logged_in은 맡긴 함수다', () => {
  const toLogin = vi.fn()
  onUnauthorized(toLogin)
  toastApiError(notLoggedIn(), SAVE_FAILED)
  expect(toLogin).toHaveBeenCalledOnce()
  expect(toast).not.toHaveBeenCalled()
})
