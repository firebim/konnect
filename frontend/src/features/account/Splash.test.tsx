import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test, vi } from 'vitest'
import { Splash } from './Splash.tsx'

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
  expect(screen.queryByRole('button', { name: '구글 이메일로 시작하기' })).toBeNull()
})

test('다 받으면 막대 자리에 시작 버튼과 엠블럼이고, 누르면 연 쪽의 일을 한다', async () => {
  const onStart = vi.fn()
  setup(onStart)
  expect(screen.queryByRole('progressbar')).toBeNull()
  expect(screen.getByRole('img', { name: '국민대학교 엠블럼' })).toBeTruthy()
  expect(screen.getByText('with Kookmin University MIS')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: '구글 이메일로 시작하기' }))
  expect(onStart).toHaveBeenCalledOnce()
})

test('개인정보 처리방침은 본문 창을 닫기로 연다', async () => {
  setup(vi.fn())
  await userEvent.click(screen.getByRole('button', { name: '개인정보 처리방침' }))
  const dialog = screen.getByRole('dialog', { name: 'Konnect팀 개인정보 처리방침' })
  expect(within(dialog).getByRole('button', { name: '닫기' })).toBeTruthy()
  expect(within(dialog).queryByRole('button', { name: '동의' })).toBeNull()
})
