import type { LoaderFunctionArgs, ShouldRevalidateFunctionArgs } from 'react-router'
import { expect, test } from 'vitest'
import { ApiError } from '../../api/client.ts'
import { guard, shouldReload } from './nav.ts'

const args = {} as LoaderFunctionArgs

test('guard: loader의 401 not_logged_in은 /login으로 바꿔 쓰는 응답이 된다', async () => {
  const loader = guard(async () => {
    throw new ApiError(401, 'not_logged_in', { code: 'not_logged_in' })
  })
  const res = await loader(args).catch((e: unknown) => e)
  expect(res).toBeInstanceOf(Response)
  expect((res as Response).headers.get('Location')).toBe('/login')
  expect((res as Response).headers.get('X-Remix-Replace')).toBe('true')
})

test('guard: 그 밖의 오류와 값은 그대로다', async () => {
  const err = new ApiError(500, '', null)
  await expect(
    guard(async () => {
      throw err
    })(args),
  ).rejects.toBe(err)
  await expect(guard(async () => 7)(args)).resolves.toBe(7)
})

function reload(from: string, to: string, defaultShouldRevalidate = false) {
  return shouldReload({
    currentUrl: new URL(from, 'http://localhost'),
    nextUrl: new URL(to, 'http://localhost'),
    defaultShouldRevalidate,
  } as ShouldRevalidateFunctionArgs)
}

test('shouldReload: 처음 절차에 들어가거나 나오면 다시 받는다', () => {
  expect(reload('/login', '/')).toBe(true)
  expect(reload('/', '/login')).toBe(true)
  expect(reload('/join', '/login')).toBe(true)
})

test('shouldReload: 그 밖은 React Router 기본값이다', () => {
  expect(reload('/programs/1', '/programs/2')).toBe(false)
  expect(reload('/programs/1', '/programs/2', true)).toBe(true)
})
