import { StrictMode, useState } from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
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
  // 뒤 화면은 inert로 막는다. aria-modal을 달면 창 밖(body)의 토스트를 화면 읽기가 숨긴다(F4 재리뷰).
  expect(dialog.hasAttribute('aria-modal')).toBe(false)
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

  // act로 감싸야 닫힌 뒤의 useEffect(onClose, 스크롤 잠금 풀기)까지 돈 뒤에 본다. 느린 CI에서는 늦게 돈다.
  await act(() => router.navigate(-1))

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

  await act(() => router.navigate(-1))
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
  const parentClick = vi.fn()
  function Screen() {
    const terms = useSheet('terms')
    const body = useSheet('body')
    return (
      <main onClick={parentClick}>
        <button onClick={() => terms.show()}>약관 및 정책</button>
        <Sheet name="terms" title="약관 및 정책" onClose={onClose.terms}>
          <button onClick={() => body.show()}>본문 보기</button>
          <button onClick={() => terms.swap('body')}>바꿔 열기</button>
          <button onClick={() => terms.goTo('/c')}>다른 화면</button>
        </Sheet>
        <Sheet name="body" title="약관 본문" onClose={onClose.body}>
          <input aria-label="찾을 낱말" autoFocus />
        </Sheet>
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
  // 앱처럼 #root 안에 그린다(창은 그 밖 body에 그린다).
  const root = document.body.appendChild(Object.assign(document.createElement('div'), { id: 'root' }))
  render(<RouterProvider router={router} />, { container: root })
  const user = userEvent.setup()
  return {
    router,
    onClose,
    parentClick,
    root,
    user,
    openTerms: () => user.click(screen.getByRole('button', { name: '약관 및 정책' })),
    openBody: () => user.click(screen.getByRole('button', { name: '본문 보기' })),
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

  await act(() => router.navigate(-1))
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

// ── F3 ① 리뷰에서 나온 것 ──

test('같은 창이 기록에 두 번 들어가도 Esc를 누를 때마다 하나씩 닫힌다', async () => {
  function Twice() {
    const sheet = useSheet('demo')
    return (
      <>
        <button
          onClick={() => {
            sheet.show()
            sheet.show()
          }}
        >
          두 번 열기
        </button>
        <Sheet name="demo" title="데모 창" />
      </>
    )
  }
  const router = createMemoryRouter([{ path: '/b', element: <Twice /> }], { initialEntries: ['/b'] })
  render(<RouterProvider router={router} />)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: '두 번 열기' }))

  await user.keyboard('{Escape}')
  await user.keyboard('{Escape}')

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('이미 열린 창을 또 열면 무시한다(두 번 빨리 누름)', async () => {
  const { router, user } = setup()
  await user.dblClick(screen.getByRole('button', { name: '열기' }))

  expect(router.state.location.state.sheets).toHaveLength(1)
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('열린 채 화면이 사라지면(뒤로 두 칸) onClose(back)를 한 번 부른다', async () => {
  const { router, onClose, user } = setup()
  await user.click(screen.getByRole('button', { name: '열기' }))

  await router.navigate(-2)

  await screen.findByText('앞 화면')
  await waitFor(() => expect(onClose.mock.calls).toEqual([['back']]))
  expect(document.documentElement.style.overflow).toBe('')
})

test('StrictMode에서 열린 창을 늦게 그려도 onClose는 닫힐 때 한 번만 불린다', async () => {
  const onClose = vi.fn()
  function Late() {
    const sheet = useSheet('late')
    const [drawn, setDrawn] = useState(false)
    return (
      <>
        <button onClick={() => sheet.show()}>열기</button>
        <button onClick={() => setDrawn(true)}>그리기</button>
        {drawn && <Sheet name="late" title="늦게 그린 창" onClose={onClose} />}
      </>
    )
  }
  const router = createMemoryRouter([{ path: '/', element: <Late /> }])
  render(
    <StrictMode>
      <RouterProvider router={router} />
    </StrictMode>,
  )
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: '열기' }))
  await user.click(screen.getByRole('button', { name: '그리기' }))
  await screen.findByRole('dialog')
  await act(() => Promise.resolve())
  expect(onClose).not.toHaveBeenCalled()

  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onClose.mock.calls).toEqual([['esc']])
  expect(document.documentElement.style.overflow).toBe('')
})

test('창 위의 창에서 아래 창의 바깥을 눌러도 아무것도 닫지 않는다', async () => {
  const { onClose, user, openTerms, openBody } = setupNested()
  await openTerms()
  await openBody()

  await user.click(document.querySelectorAll<HTMLElement>('.scrim')[0])

  expect(openDialogs()).toEqual(['약관 및 정책', '약관 본문'])
  expect(onClose.terms).not.toHaveBeenCalled()
  expect(onClose.body).not.toHaveBeenCalled()
})

test('창 위의 창은 쌓인 순서대로 겹치고, 둘이 함께 닫혀도 뒤 화면 스크롤 잠금이 풀린다', async () => {
  const { router, openTerms, openBody } = setupNested()
  await openTerms()
  await openBody()

  const layers = [...document.querySelectorAll<HTMLElement>('.sheet-layer')]
  const z = (label: string) =>
    Number(layers.find((l) => l.querySelector(`[aria-label="${label}"]`))!.style.zIndex)
  expect(z('약관 본문')).toBeGreaterThan(z('약관 및 정책'))

  await act(() => router.navigate(-2))
  await waitFor(() => expect(openDialogs()).toEqual([]))
  expect(document.documentElement.style.overflow).toBe('')
})

test('창이 열린 동안 뒤 화면(#root)은 inert이고, 모두 닫히면 풀린다', async () => {
  const { router, root, user, openTerms, openBody } = setupNested()
  await openTerms()
  expect(root.hasAttribute('inert')).toBe(true)
  await openBody()

  await router.navigate(-1)
  await waitFor(() => expect(openDialogs()).toEqual(['약관 및 정책']))
  expect(root.hasAttribute('inert')).toBe(true)

  await user.keyboard('{Escape}')
  await waitFor(() => expect(openDialogs()).toEqual([]))
  expect(root.hasAttribute('inert')).toBe(false)
})

test('창 위에 창을 열면 아래 창은 inert이고, 위 창을 닫으면 풀린다', async () => {
  const { user, openTerms, openBody } = setupNested()
  await openTerms()
  await openBody()
  const inert = (label: string) =>
    document.querySelector(`[role="dialog"][aria-label="${label}"]`)!.closest('.sheet-layer')!.hasAttribute('inert')
  expect(inert('약관 및 정책')).toBe(true)
  expect(inert('약관 본문')).toBe(false)

  await user.keyboard('{Escape}')
  await waitFor(() => expect(openDialogs()).toEqual(['약관 및 정책']))
  expect(inert('약관 및 정책')).toBe(false)
})

test('글자를 조합하는 중이거나 이미 처리한 Esc로는 닫지 않는다', async () => {
  const { user } = setup()
  await user.click(screen.getByRole('button', { name: '열기' }))

  fireEvent.keyDown(document, { key: 'Escape', isComposing: true })
  const handled = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true })
  handled.preventDefault()
  document.dispatchEvent(handled)

  await act(() => Promise.resolve())
  expect(screen.getByRole('dialog')).toBeTruthy()
})

test('창 안의 클릭은 창을 그린 부모로 올라가지 않는다', async () => {
  const { parentClick, user, openTerms } = setupNested()
  await openTerms()
  parentClick.mockClear()

  await user.click(screen.getByRole('button', { name: '본문 보기' }))

  expect(parentClick).not.toHaveBeenCalled()
})

test('창 안 입력칸이 스스로 초점을 받으면 그대로 두고, 닫으면 연 버튼으로 돌아간다', async () => {
  const { user, openTerms, openBody } = setupNested()
  await openTerms()
  const opener = screen.getByRole('button', { name: '본문 보기' })
  await openBody()

  expect(document.activeElement).toBe(screen.getByRole('textbox', { name: '찾을 낱말' }))

  await user.keyboard('{Escape}')
  await waitFor(() => expect(openDialogs()).toEqual(['약관 및 정책']))
  expect(document.activeElement).toBe(opener)
})

test('show는 그사이 바뀐 주소에 기록을 더한다', async () => {
  let firstShow: (() => unknown) | undefined
  function Keep() {
    const sheet = useSheet('demo')
    firstShow ??= sheet.show
    return <Sheet name="demo" title="데모 창" />
  }
  const router = createMemoryRouter([{ path: '/b', element: <Keep /> }], { initialEntries: ['/b'] })
  render(<RouterProvider router={router} />)
  await act(() => router.navigate('/b?tab=2'))

  await act(async () => {
    firstShow!()
  })

  expect(router.state.location.search).toBe('?tab=2')
  expect(screen.getByRole('dialog')).toBeTruthy()
})

// args는 기록에 복제되므로 JSON 값만 받는다. 자료형 검사(npm run build)가 이 줄을 본다.
type Show = ReturnType<typeof useSheet>['show']
// @ts-expect-error 함수는 기록에 넣을 수 없다
const fnArgs: Parameters<Show> = [() => {}]
void fnArgs
