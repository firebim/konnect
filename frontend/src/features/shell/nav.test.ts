import type { LoaderFunctionArgs, ShouldRevalidateFunctionArgs } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../../api/client.ts'
import { appPath, guard, shouldReload } from './nav.ts'

const args = {} as LoaderFunctionArgs

afterEach(() => {
  vi.unstubAllEnvs()
})

// React Router는 주소를 맞출 때 %를 풀고 대소문자를 가리지 않으며 끝의 '/'를 무시한다(F7 ① 리뷰).
test.each([
  ['/LOGIN', '/login'],
  ['/%6Cogin', '/login'],
  ['/login//', '/login'],
  ['/Calendar/', '/calendar'],
  ['/', '/'],
  ['/%E0%A4%A', '/%e0%a4%a'],
])('appPath: %s → %s', (pathname, path) => {
  expect(appPath(new URL(pathname, 'http://localhost'))).toBe(path)
})

test('appPath: 하위 경로를 대소문자 없이 뗀다', () => {
  vi.stubEnv('BASE_URL', '/konnect/')
  expect(appPath(new URL('http://localhost/KONNECT/Calendar'))).toBe('/calendar')
  expect(appPath(new URL('http://localhost/konnect'))).toBe('/')
})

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

function reload(from: string, to: string, defaultShouldRevalidate = false, reloading = false) {
  return shouldReload(
    {
      currentUrl: new URL(from, 'http://localhost'),
      nextUrl: new URL(to, 'http://localhost'),
      defaultShouldRevalidate,
    } as ShouldRevalidateFunctionArgs,
    reloading,
  )
}

test('shouldReload: 다시 받기 중이면 같은 주소라도 다시 받는다', () => {
  expect(reload('/programs/1', '/programs/1', true, true)).toBe(true)
  expect(reload('/', '/', false, true)).toBe(true)
})

test('shouldReload: 처음 절차에 들어가거나 나오면 다시 받는다', () => {
  expect(reload('/login', '/')).toBe(true)
  expect(reload('/', '/login')).toBe(true)
  expect(reload('/join', '/login')).toBe(true)
})

// React Router는 같은 주소로 기록을 더해도(창 열기) 기본값이 true다.
test('shouldReload: 같은 주소(창 열기)와 물음 칸 tab만 바뀔 때는 다시 받지 않는다', () => {
  expect(reload('/programs/1', '/programs/1', true)).toBe(false)
  expect(reload('/join', '/join', true)).toBe(false)
  expect(reload('/', '/?tab=saved', true)).toBe(false)
  expect(reload('/chat?tab=req', '/chat', true)).toBe(false)
})

test('shouldReload: 그 밖은 React Router 기본값이다', () => {
  expect(reload('/?q=a', '/?q=b', true)).toBe(true)
  expect(reload('/programs/1', '/programs/2')).toBe(false)
  expect(reload('/programs/1', '/programs/2', true)).toBe(true)
})
