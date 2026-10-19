import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createBrowserRouter, RouterProvider } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'

afterEach(() => {
  vi.restoreAllMocks()
})

// 새로고침하면 앞 기록은 옛 문서의 것이라 돌아가면 popstate 없이 그 주소를 처음부터 연다(shell 4-3절, F8 ① 재리뷰).
// 그래서 앱이 이번에 열린 기록보다 앞으로는 돌아가지 않는다. 앱을 새로 여는 것을 흉내 내려고 모듈을 다시 불러온다.
test('새로고침한 기록에서 상위 화면으로 가면 앞 문서로 돌아가지 않고 지금 기록을 바꿔 쓴다', async () => {
  window.history.replaceState({ usr: null, key: 'k', idx: 2 }, '', '/x')
  vi.resetModules()
  const { useGoRoot } = await import('./history.ts')
  const go = vi.spyOn(window.history, 'go')
  function Go() {
    const goRoot = useGoRoot()
    return (
      <button type="button" onClick={() => goRoot('/me')}>
        가기
      </button>
    )
  }
  const router = createBrowserRouter([
    { path: '/x', element: <Go /> },
    { path: '/me', element: <p>마이페이지</p> },
  ])
  render(<RouterProvider router={router} />)
  await userEvent.click(screen.getByRole('button', { name: '가기' }))
  expect(await screen.findByText('마이페이지')).toBeTruthy()
  expect(go).not.toHaveBeenCalled()
  expect((window.history.state as { idx: number }).idx).toBe(2)
  router.dispose()
})
