import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { Splash } from './Splash.tsx'

afterEach(() => vi.unstubAllEnvs())

// 스플래시(account 3-1절). 처리방침 창을 열려면 라우터가 있어야 한다.
function setup(onStart?: () => void) {
  const router = createMemoryRouter([{ path: '/', element: <Splash onStart={onStart} /> }])
  render(<RouterProvider router={router} />)
}

test('불러오는 동안은 그림, 문구, 막대이고 시작 버튼이 없다', () => {
  setup()
  expect(screen.getByRole('img', { name: 'Konnect' })).toBeTruthy()
  expect(screen.getByText('흩어진 공지와 경험을 하나로 잇다')).toBeTruthy()
  expect(screen.getByRole('progressbar')).toBeTruthy()
  expect(screen.queryByRole('button', { name: '이메일로 로그인' })).toBeNull()
  expect(screen.queryByRole('link', { name: '구글로 시작하기' })).toBeNull()
})

test('다 받으면 막대 자리에 구글로 시작하기와 이메일로 로그인과 엠블럼이고, 이메일로 로그인은 연 쪽의 일을 한다', async () => {
  const onStart = vi.fn()
  setup(onStart)
  expect(screen.queryByRole('progressbar')).toBeNull()
  expect(screen.getByRole('img', { name: '국민대학교 엠블럼' })).toBeTruthy()
  expect(screen.getByText('with Kookmin University MIS')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: '이메일로 로그인' }))
  expect(onStart).toHaveBeenCalledOnce()
})

// 구글로 시작하기는 서버의 /api/auth/google로 가는 링크다(결정 2026-10-25-google-oauth-login). 이메일로 로그인과 달리 onStart를 부르지 않는다.
test('구글로 시작하기는 서버의 구글 로그인으로 가는 링크이고 시작 단계를 바꾸지 않는다', async () => {
  const onStart = vi.fn()
  setup(onStart)
  const link = screen.getByRole('link', { name: '구글로 시작하기' })
  expect(link.getAttribute('href')).toBe('/api/auth/google')
  link.addEventListener('click', (e) => e.preventDefault()) // jsdom은 이동하지 않지만 오류 로그를 막는다
  await userEvent.click(link)
  expect(onStart).not.toHaveBeenCalled()
})

test('교수님 서버처럼 주소 앞부분이 있으면 링크에도 붙는다', () => {
  vi.stubEnv('BASE_URL', '/konnect/')
  setup(vi.fn())
  expect(screen.getByRole('link', { name: '구글로 시작하기' }).getAttribute('href')).toBe('/konnect/api/auth/google')
})

test('개인정보 처리방침은 본문 창을 닫기로 연다', async () => {
  setup(vi.fn())
  await userEvent.click(screen.getByRole('button', { name: '개인정보 처리방침' }))
  const dialog = screen.getByRole('dialog', { name: 'Konnect팀 개인정보 처리방침' })
  expect(within(dialog).getByRole('button', { name: '닫기' })).toBeTruthy()
  expect(within(dialog).queryByRole('button', { name: '동의' })).toBeNull()
})
