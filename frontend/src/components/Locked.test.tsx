import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createBrowserRouter, createMemoryRouter, RouterProvider } from 'react-router'
import { expect, test } from 'vitest'
import { Locked } from './Locked.tsx'

test('받은 글을 보이고, 누르면 받은 주소로 간다', async () => {
  const router = createMemoryRouter([
    { path: '/', element: <Locked text="본인정보를 입력하면 추천 정보를 받을 수 있어요!" to="/me" /> },
    { path: '/me', element: <p>마이페이지</p> },
  ])
  render(<RouterProvider router={router} />)
  await userEvent.click(screen.getByRole('link', { name: '본인정보를 입력하면 추천 정보를 받을 수 있어요!' }))
  expect(router.state.location.pathname).toBe('/me')
})

test('상위 화면으로 가면 지나온 기록을 비운다(shell 4-3절)', async () => {
  window.history.replaceState(null, '', '/')
  const router = createBrowserRouter([
    { path: '/', element: <p>처음</p> },
    { path: '/x', element: <Locked text="입력하기" to="/me" /> },
    { path: '/me', element: <p>마이페이지</p> },
  ])
  render(<RouterProvider router={router} />)
  await act(() => router.navigate('/x'))
  await userEvent.click(screen.getByRole('link', { name: '입력하기' }))
  await screen.findByText('마이페이지')
  expect((window.history.state as { idx: number }).idx).toBe(0)
  router.dispose()
})

test('Ctrl을 누르고 누르면 앱 안에서 옮기지 않는다(새 탭은 브라우저가 연다)', async () => {
  const router = createMemoryRouter([
    { path: '/', element: <Locked text="입력하기" to="/me" /> },
    { path: '/me', element: <p>마이페이지</p> },
  ])
  render(<RouterProvider router={router} />)
  fireEvent.click(screen.getByRole('link', { name: '입력하기' }), { ctrlKey: true })
  expect(router.state.location.pathname).toBe('/')
})
