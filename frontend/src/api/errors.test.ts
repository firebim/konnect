import { beforeEach, expect, test, vi } from 'vitest'
import { toast } from '../components/Toast.tsx'
import { ApiError } from './client.ts'
import { toastApiError } from './errors.ts'

vi.mock('../components/Toast.tsx', () => ({ toast: vi.fn() }))

beforeEach(() => {
  vi.mocked(toast).mockClear()
})

const CONNECTION = '연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요'
const OTHER_4XX = '요청을 처리하지 못했어요. 다시 시도해 주세요'

test.each([
  ['서버에 닿지 못함', new ApiError(0, '', null), CONNECTION],
  ['500대', new ApiError(503, '', null), CONNECTION],
  ['화면이 고르지 않은 코드 있는 500대', new ApiError(502, 'mail_failed', { code: 'mail_failed' }), CONNECTION],
  ['422', new ApiError(422, '', [{ loc: ['body', 'gpa'], input: 4.6 }]), '입력한 값을 확인해 주세요'],
  ['그 밖의 4xx', new ApiError(409, 'no_department', { code: 'no_department' }), OTHER_4XX],
  ['not_logged_in이 아닌 401', new ApiError(401, 'no_signup', { code: 'no_signup' }), OTHER_4XX],
])('%s는 공통 문구 토스트다', (_, err, text) => {
  toastApiError(err)
  expect(toast).toHaveBeenCalledOnce()
  expect(toast).toHaveBeenCalledWith(text)
})

test('401 not_logged_in은 토스트를 띄우지 않는다', () => {
  toastApiError(new ApiError(401, 'not_logged_in', { code: 'not_logged_in' }))
  expect(toast).not.toHaveBeenCalled()
})

test('422의 detail(보낸 값)을 console에 찍지 않는다', () => {
  const logs = (['log', 'info', 'warn', 'error', 'debug'] as const).map((k) => vi.spyOn(console, k))
  toastApiError(new ApiError(422, '', [{ loc: ['body', 'gpa'], input: 4.6 }]))
  for (const log of logs) expect(log).not.toHaveBeenCalled()
  vi.restoreAllMocks()
})

test('ApiError가 아닌 오류(코드 실수)는 토스트로 감추지 않고 다시 던진다', () => {
  const bug = new TypeError('x is undefined')
  expect(() => toastApiError(bug)).toThrow(bug)
  expect(toast).not.toHaveBeenCalled()
})
