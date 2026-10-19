import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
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
