import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test, vi } from 'vitest'
import { ConfirmDialog } from './ConfirmDialog.tsx'
import { useSheet } from './Sheet.tsx'

// 처리가 끝나는 때를 시험이 정한다.
function setup(danger = false) {
  let finish!: { resolve: (to?: string) => void; reject: (e: Error) => void }
  const onConfirm = vi.fn(
    () => new Promise<void | string>((resolve, reject) => (finish = { resolve, reject })),
  )
  function Screen() {
    const sheet = useSheet('leave')
    return (
      <main>
        <button onClick={() => sheet.show()}>나가기 묻기</button>
        <ConfirmDialog
          name="leave"
          title="대화방에서 나갈까요?"
          message="나가면 대화 내용이 지워지고 되돌릴 수 없어요"
          confirmLabel="나가기"
          danger={danger}
          onConfirm={onConfirm}
        />
      </main>
    )
  }
  // 앞 화면 '/a'에서 '/'로 온 상태
  const router = createMemoryRouter(
    [
      { path: '/a', element: <p>앞 화면</p> },
      { path: '/', element: <Screen /> },
      { path: '/chat', element: <p>채팅 목록</p> },
    ],
    { initialEntries: ['/a', '/'], initialIndex: 1 },
  )
  render(<RouterProvider router={router} />)
  const user = userEvent.setup()
  return {
    router,
    onConfirm,
    finish: () => finish,
    user,
    open: () => user.click(screen.getByRole('button', { name: '나가기 묻기' })),
    cancel: () => screen.getByRole('button', { name: '취소' }) as HTMLButtonElement,
    ok: () => screen.getByRole('button', { name: '나가기' }) as HTMLButtonElement,
  }
}

test('제목, 안내, 취소와 실행 버튼을 그린다. 위험하면 실행 버튼이 빨갛다', async () => {
  const { open, ok, cancel } = setup(true)
  await open()

  expect(screen.getByRole('dialog', { name: '대화방에서 나갈까요?' })).toBeTruthy()
  expect(screen.getByText('나가면 대화 내용이 지워지고 되돌릴 수 없어요')).toBeTruthy()
  expect(cancel().className).toBe('cta weak')
  expect(ok().className).toBe('cta danger')
})

test('위험하지 않으면 실행 버튼은 보통 버튼이다', async () => {
  const { open, ok } = setup()
  await open()
  expect(ok().className).toBe('cta')
})

test('취소는 창을 닫고 처리하지 않는다', async () => {
  const { open, user, cancel, onConfirm } = setup()
  await open()

  await user.click(cancel())

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onConfirm).not.toHaveBeenCalled()
})

test('처리하는 동안 두 버튼이 잠기고 바깥·Esc로 닫히지 않는다. 성공하면 닫힌다', async () => {
  const { open, user, ok, cancel, onConfirm, finish } = setup()
  await open()

  await user.dblClick(ok())
  expect(onConfirm).toHaveBeenCalledOnce()
  expect(ok().disabled).toBe(true)
  expect(cancel().disabled).toBe(true)
  await user.click(document.querySelector<HTMLElement>('.scrim')!)
  await user.keyboard('{Escape}')
  expect(screen.getByRole('dialog')).toBeTruthy()

  finish().resolve()

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('실패하면 창을 그대로 두고 버튼을 다시 풀어 준다', async () => {
  const { open, user, ok, cancel, finish } = setup()
  await open()
  await user.click(ok())

  finish().reject(new Error('실패'))

  await waitFor(() => expect(ok().disabled).toBe(false))
  expect(cancel().disabled).toBe(false)
  expect(screen.getByRole('dialog')).toBeTruthy()
})

test('처리하는 동안 뒤로 눌러 닫혔으면, 성공한 뒤 앞 화면으로 가지 않는다', async () => {
  const { router, open, user, ok, onConfirm, finish } = setup()
  await open()
  await user.click(ok())

  await router.navigate(-1)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  finish().resolve()

  await waitFor(() => expect(onConfirm.mock.results[0].value).resolves.toBeUndefined())
  expect(router.state.location.pathname).toBe('/')
})

test('onConfirm이 주소를 돌려주면 닫는 대신 그 화면으로 가고, 뒤로 오면 창은 닫혀 있다', async () => {
  const { router, open, user, ok, finish } = setup()
  await open()
  await user.click(ok())

  finish().resolve('/chat')

  await screen.findByText('채팅 목록')
  expect(router.state.historyAction).toBe('REPLACE')
  await router.navigate(-1)
  await screen.findByRole('button', { name: '나가기 묻기' })
  expect(screen.queryByRole('dialog')).toBeNull()
})
