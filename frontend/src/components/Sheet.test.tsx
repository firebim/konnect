import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, ScrollRestoration, type InitialEntry } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test, vi } from 'vitest'
import { Sheet, useSheet, type SheetProps } from './Sheet.tsx'

// 앞 화면 '/a'에서 '/b'로 온 상태. 창을 닫다가 앞 화면으로 가 버리면 '/a'가 보인다.
function setup(props: Partial<SheetProps> = {}) {
  const onClose = vi.fn()
  function Screen() {
    const sheet = useSheet<string>('demo')
    return (
      <main>
        <button onClick={() => sheet.show('넘긴 값')}>열기</button>
        <Sheet name="demo" title="데모 창" onClose={onClose} {...props}>
          <p>{sheet.args}</p>
          <button onClick={sheet.close}>완료</button>
        </Sheet>
      </main>
    )
  }
  const router = createMemoryRouter(
    [
      { path: '/a', element: <p>앞 화면</p> },
      { path: '/b', element: <Screen /> },
    ],
    { initialEntries: ['/a', '/b'], initialIndex: 1 },
  )
  render(<RouterProvider router={router} />)
  return { router, onClose, user: userEvent.setup() }
}

type User = ReturnType<typeof userEvent.setup>
const scrim = () => document.querySelector<HTMLElement>('.scrim')!

test('열면 같은 주소에 기록을 하나 더하고, 제목을 이름으로 읽는 창이 뜬다', async () => {
  const { router, user } = setup()
  expect(screen.queryByRole('dialog')).toBeNull()

  await user.click(screen.getByRole('button', { name: '열기' }))

  const dialog = screen.getByRole('dialog', { name: '데모 창' })
  expect(dialog.getAttribute('aria-modal')).toBe('true')
  expect(screen.getByRole('heading', { name: '데모 창' })).toBeTruthy()
  expect(screen.getByText('넘긴 값')).toBeTruthy()
  expect(router.state.location.pathname).toBe('/b')
  expect(router.state.historyAction).toBe('PUSH')
  expect(router.state.location.state).toEqual({
    sheets: [{ name: 'demo', args: '넘긴 값' }],
    load: expect.any(String),
  })
})

test.each([
  ['scrim', '바깥', (user: User) => user.click(scrim())],
  ['esc', 'Esc', (user: User) => user.keyboard('{Escape}')],
  ['close', '완료 버튼', (user: User) => user.click(screen.getByRole('button', { name: '완료' }))],
] as const)('%s: %s으로 닫으면 기록을 빼고 같은 화면에 남는다', async (reason, _how, act) => {
  const { router, onClose, user } = setup()
  await user.click(screen.getByRole('button', { name: '열기' }))

  await act(user)

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onClose).toHaveBeenCalledOnce()
  expect(onClose).toHaveBeenCalledWith(reason)
  expect(router.state.location.pathname).toBe('/b')
  expect(router.state.historyAction).toBe('POP')
})

test('back: 브라우저 뒤로는 창만 닫는다', async () => {
  const { router, onClose, user } = setup()
  await user.click(screen.getByRole('button', { name: '열기' }))

  await router.navigate(-1)

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onClose).toHaveBeenCalledOnce()
  expect(onClose).toHaveBeenCalledWith('back')
  expect(router.state.location.pathname).toBe('/b')
})

test('locked이면 바깥·Esc로 닫히지 않고, 뒤로는 닫힌다', async () => {
  const { router, onClose, user } = setup({ locked: true })
  await user.click(screen.getByRole('button', { name: '열기' }))

  await user.click(scrim())
  await user.keyboard('{Escape}')
  expect(screen.getByRole('dialog')).toBeTruthy()
  expect(onClose).not.toHaveBeenCalled()

  await router.navigate(-1)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onClose).toHaveBeenCalledWith('back')
})

test('열면 초점이 창 안으로 가고, 닫으면 연 버튼으로 돌아온다', async () => {
  const { user } = setup()
  const opener = screen.getByRole('button', { name: '열기' })
  await user.click(opener)

  expect(screen.getByRole('dialog').contains(document.activeElement)).toBe(true)

  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(document.activeElement).toBe(opener)
})

test('창이 열린 동안 뒤 화면은 스크롤되지 않는다', async () => {
  const { user } = setup()
  await user.click(screen.getByRole('button', { name: '열기' }))
  expect(document.documentElement.style.overflow).toBe('hidden')

  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(document.documentElement.style.overflow).toBe('')
})

test('기본은 손잡이와 제목이 있는 창이다', async () => {
  const { user } = setup()
  await user.click(screen.getByRole('button', { name: '열기' }))

  const dialog = screen.getByRole('dialog')
  expect(dialog.className).toBe('sheet')
  expect(dialog.querySelector('.grip')).not.toBeNull()
  expect(scrim().className).toBe('scrim')
})

test.each([
  ['blur', 'sheet-blur', 'scrim blur'],
  ['pop', 'sheet-pop', 'scrim'],
] as const)('%s는 제목을 그리지 않고 이름으로만 읽는다', async (variant, dialogClass, scrimClass) => {
  const { user } = setup({ variant })
  await user.click(screen.getByRole('button', { name: '열기' }))

  const dialog = screen.getByRole('dialog', { name: '데모 창' })
  expect(dialog.className).toBe(dialogClass)
  expect(scrim().className).toBe(scrimClass)
  expect(screen.queryByRole('heading')).toBeNull()
  expect(dialog.querySelector('.grip')).toBeNull()
})

// 약관 및 정책 창 위에 본문 창을 여는 화면(account 3-11절 모양). 앞 화면 '/a'에서 '/b?tab=1'로 왔다.
function setupNested(entries: InitialEntry[] = ['/a', '/b?tab=1']) {
  const onClose = { terms: vi.fn(), body: vi.fn() }
  function Screen() {
    const terms = useSheet('terms')
    const body = useSheet('body')
    return (
      <main>
        <button onClick={() => terms.show()}>약관 및 정책</button>
        <Sheet name="terms" title="약관 및 정책" onClose={onClose.terms}>
          <button onClick={() => body.show()}>본문 보기</button>
          <button onClick={() => terms.swap('body')}>바꿔 열기</button>
          <button onClick={() => terms.goTo('/c')}>다른 화면</button>
        </Sheet>
        <Sheet name="body" title="약관 본문" onClose={onClose.body} />
      </main>
    )
  }
  const router = createMemoryRouter(
    [
      { path: '/a', element: <p>앞 화면</p> },
      {
        path: '/b',
        element: (
          <>
            <Screen />
            <ScrollRestoration />
          </>
        ),
      },
      { path: '/c', element: <p>다른 화면</p> },
    ],
    { initialEntries: entries, initialIndex: entries.length - 1 },
  )
  render(<RouterProvider router={router} />)
  const user = userEvent.setup()
  return {
    router,
    onClose,
    user,
    openTerms: () => user.click(screen.getByRole('button', { name: '약관 및 정책' })),
  }
}

const openDialogs = () => screen.queryAllByRole('dialog').map((d) => d.getAttribute('aria-label'))
const topScrim = () => [...document.querySelectorAll<HTMLElement>('.scrim')].at(-1)!

test('열고 닫아도 주소와 스크롤 위치가 그대로다', async () => {
  vi.spyOn(window, 'scrollY', 'get').mockReturnValue(300)
  const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  const { router, user, openTerms } = setupNested()
  scrollTo.mockClear()

  await openTerms()
  await user.keyboard('{Escape}')
  await waitFor(() => expect(openDialogs()).toEqual([]))

  const { pathname, search } = router.state.location
  expect(pathname + search).toBe('/b?tab=1')
  expect(scrollTo).not.toHaveBeenCalledWith(0, 0)
  vi.restoreAllMocks()
})

test('창 위에 창을 열면 뒤로·Esc·바깥은 맨 위 창만 닫는다', async () => {
  const { router, onClose, user, openTerms } = setupNested()
  await openTerms()
  const openBody = () => user.click(screen.getByRole('button', { name: '본문 보기' }))

  await openBody()
  expect(openDialogs()).toEqual(['약관 및 정책', '약관 본문'])
  await router.navigate(-1)
  await waitFor(() => expect(openDialogs()).toEqual(['약관 및 정책']))

  await openBody()
  await user.keyboard('{Escape}')
  await waitFor(() => expect(openDialogs()).toEqual(['약관 및 정책']))

  await openBody()
  await user.click(topScrim())
  await waitFor(() => expect(openDialogs()).toEqual(['약관 및 정책']))

  expect(onClose.body.mock.calls).toEqual([['back'], ['esc'], ['scrim']])
  expect(onClose.terms).not.toHaveBeenCalled()
  expect(router.state.location.pathname).toBe('/b')
})

test('swap은 기록을 더하지 않고 맨 위 창을 바꾼다', async () => {
  const { router, onClose, user, openTerms } = setupNested()
  await openTerms()

  await user.click(screen.getByRole('button', { name: '바꿔 열기' }))

  await waitFor(() => expect(openDialogs()).toEqual(['약관 본문']))
  expect(router.state.historyAction).toBe('REPLACE')
  expect(onClose.terms).toHaveBeenCalledWith('swap')

  await router.navigate(-1)
  await waitFor(() => expect(openDialogs()).toEqual([]))
  expect(router.state.location.pathname).toBe('/b')
  expect(onClose.body).toHaveBeenCalledWith('back')
})

test('goTo로 다른 화면에 갔다가 뒤로 오면 창은 닫혀 있다', async () => {
  const { router, onClose, user, openTerms } = setupNested()
  await openTerms()

  await user.click(screen.getByRole('button', { name: '다른 화면' }))

  await screen.findByText('다른 화면')
  expect(onClose.terms).toHaveBeenCalledWith('goTo')

  await router.navigate(-1)
  await screen.findByRole('button', { name: '약관 및 정책' })
  expect(openDialogs()).toEqual([])
})

test('새로고침 전에 연 창의 기록(load가 다름)에서는 창을 열지 않는다', async () => {
  const before = { sheets: [{ name: 'terms' }], load: '새로고침 전' }
  const { router, user, openTerms } = setupNested(['/a', '/b', { pathname: '/b', state: before }])
  await screen.findByRole('button', { name: '약관 및 정책' })
  expect(openDialogs()).toEqual([])

  await openTerms()
  expect(router.state.location.state.sheets).toEqual([{ name: 'terms' }])

  await user.keyboard('{Escape}')
  await waitFor(() => expect(openDialogs()).toEqual([]))
  expect(router.state.location.pathname).toBe('/b')
})
