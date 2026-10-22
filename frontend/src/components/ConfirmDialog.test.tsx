import type { ReactNode } from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createBrowserRouter, createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test, vi } from 'vitest'
import { ConfirmDialog } from './ConfirmDialog.tsx'
import { useSheet } from './Sheet.tsx'

// 처리가 끝나는 때를 시험이 정한다.
function setup(
  danger = false,
  message: ReactNode = '나가면 대화 내용이 지워지고 되돌릴 수 없어요',
  chatLoader?: () => Promise<null>,
) {
  let finish!: { resolve: (to?: string | { root: string }) => void; reject: (e: Error) => void }
  const onConfirm = vi.fn(
    () => new Promise<void | string | { root: string }>((resolve, reject) => (finish = { resolve, reject })),
  )
  function Screen() {
    const sheet = useSheet('leave')
    return (
      <main>
        <button onClick={() => sheet.show()}>나가기 묻기</button>
        <ConfirmDialog
          name="leave"
          title="대화방에서 나갈까요?"
          message={message}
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
      { path: '/chat', element: <p>채팅 목록</p>, loader: chatLoader },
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

test('처리하는 동안 뒤로 눌러 닫혔어도 주소를 돌려주면 지금 기록을 그 화면으로 바꿔 쓴다', async () => {
  const { router, open, user, ok, finish } = setup()
  await open()
  await user.click(ok())
  await router.navigate(-1)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

  finish().resolve('/chat')

  await screen.findByText('채팅 목록')
  expect(router.state.historyAction).toBe('REPLACE')
  await router.navigate(-1)
  await screen.findByText('앞 화면')
})

test('성공한 뒤 가는 화면을 불러오는 동안에도 버튼이 잠겨 있어 두 번 처리하지 않는다', async () => {
  let arrive: (() => void) | undefined
  const { open, user, ok, cancel, onConfirm, finish } = setup(
    false,
    undefined,
    () => new Promise<null>((resolve) => (arrive = () => resolve(null))),
  )
  await open()
  await user.click(ok())

  finish().resolve('/chat')
  await waitFor(() => expect(arrive).toBeDefined())
  await user.click(ok())

  expect(onConfirm).toHaveBeenCalledOnce()
  expect(ok().disabled).toBe(true)
  expect(cancel().disabled).toBe(true)
  arrive!()
  await screen.findByText('채팅 목록')
})

test('처리하는 동안 뒤로 닫고 다시 연 창도, 주소를 돌려주면 가는 화면을 불러오는 동안 잠겨 있다', async () => {
  let arrive: (() => void) | undefined
  const { router, open, user, ok, onConfirm, finish } = setup(
    false,
    undefined,
    () => new Promise<null>((resolve) => (arrive = () => resolve(null))),
  )
  await open()
  await user.click(ok())
  await router.navigate(-1)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  await open()

  finish().resolve('/chat')
  await waitFor(() => expect(arrive).toBeDefined())
  await user.click(ok())

  expect(onConfirm).toHaveBeenCalledOnce()
  expect(ok().disabled).toBe(true)
  arrive!()
  await screen.findByText('채팅 목록')
})

test('onConfirm이 { root }를 돌려주면 지나온 기록을 비우고 그 상위 화면으로 간다(shell 4-3절)', async () => {
  window.history.replaceState(null, '', '/a')
  function Screen() {
    const sheet = useSheet('leave')
    return (
      <main>
        <button onClick={() => sheet.show()}>나가기 묻기</button>
        <ConfirmDialog name="leave" title="대화방에서 나갈까요?" message="" confirmLabel="나가기" onConfirm={async () => ({ root: '/chat' })} />
      </main>
    )
  }
  const router = createBrowserRouter([
    { path: '/a', element: <p>앞 화면</p> },
    { path: '/', element: <Screen /> },
    { path: '/chat', element: <p>채팅 목록</p> },
  ])
  render(<RouterProvider router={router} />)
  await act(() => router.navigate('/'))
  await userEvent.click(screen.getByRole('button', { name: '나가기 묻기' }))
  await userEvent.click(screen.getByRole('button', { name: '나가기' }))
  await screen.findByText('채팅 목록')
  expect((window.history.state as { idx: number }).idx).toBe(0)
  expect(screen.queryByRole('dialog')).toBeNull()
  router.dispose()
})

test('성공해서 닫힌 뒤 다시 열면 버튼이 풀려 있다', async () => {
  const { open, user, ok, cancel, finish } = setup()
  await open()
  await user.click(ok())
  finish().resolve()
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

  await open()

  expect(ok().disabled).toBe(false)
  expect(cancel().disabled).toBe(false)
})

test('처리하는 동안 뒤로 닫고 다시 열어도 처리가 끝날 때까지 잠겨 있고, 끝나면 다시 연 창은 그대로 풀린다', async () => {
  const { router, open, user, ok, onConfirm, finish } = setup()
  await open()
  await user.click(ok())
  await router.navigate(-1)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

  await open()
  await user.click(ok())
  expect(onConfirm).toHaveBeenCalledOnce()
  expect(ok().disabled).toBe(true)

  finish().resolve()
  await waitFor(() => expect(ok().disabled).toBe(false))
  expect(screen.getByRole('dialog')).toBeTruthy()
})

test('처리하는 동안 뒤로 닫혔다가 끝난 뒤 다시 열면 버튼이 풀려 있다', async () => {
  const { router, open, user, ok, onConfirm, finish } = setup()
  await open()
  await user.click(ok())
  await router.navigate(-1)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  finish().resolve()
  await waitFor(() => expect(onConfirm.mock.results[0].value).resolves.toBeUndefined())

  await open()

  expect(ok().disabled).toBe(false)
})

test('처리하는 동안 화면이 바뀌어 창이 사라졌으면, 성공한 뒤 뒤로 가지 않는다', async () => {
  const { router, open, user, ok, onConfirm, finish } = setup()
  await open()
  await user.click(ok())

  await router.navigate('/chat')
  await screen.findByText('채팅 목록')
  finish().resolve()

  await waitFor(() => expect(onConfirm.mock.results[0].value).resolves.toBeUndefined())
  expect(router.state.location.pathname).toBe('/chat')
})

test('처리하는 동안 화면이 바뀌어 창이 사라졌으면, { root }를 돌려줘도 그 화면으로 가지 않는다', async () => {
  const { router, open, user, ok, onConfirm, finish } = setup()
  await open()
  await user.click(ok())

  await router.navigate('/chat')
  await screen.findByText('채팅 목록')
  finish().resolve({ root: '/a' })

  await waitFor(() => expect(onConfirm.mock.results[0].value).resolves.toEqual({ root: '/a' }))
  expect(router.state.location.pathname).toBe('/chat')
})

test('실패하면 오류를 콘솔에 남긴다', async () => {
  const error = vi.spyOn(console, 'error').mockImplementation(() => {})
  const { open, user, ok, finish } = setup()
  await open()
  await user.click(ok())

  const e = new Error('실패')
  finish().reject(e)

  await waitFor(() => expect(error).toHaveBeenCalledWith(e))
  error.mockRestore()
})

test('안내에 문단 여럿을 넣을 수 있다', async () => {
  const { open } = setup(
    true,
    <>
      <p>탈퇴하면 리뷰와 대화가 모두 지워져요</p>
      <p>되돌릴 수 없어요</p>
    </>,
  )
  await open()

  const first = screen.getByText('탈퇴하면 리뷰와 대화가 모두 지워져요')
  expect(first.parentElement!.tagName).not.toBe('P')
  expect(screen.getByText('되돌릴 수 없어요')).toBeTruthy()
})
