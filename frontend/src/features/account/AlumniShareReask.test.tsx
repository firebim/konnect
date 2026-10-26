import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { onUnauthorized } from '../../api/errors.ts'
import type { Me } from '../../api/types.ts'
import { LOAD, useSheet } from '../../components/Sheet.tsx'
import { Toaster } from '../../components/Toast.tsx'
import alumniJson from '../../mocks/profile-alumni.json'
import { AlumniShareReaskDialog } from './AlumniShareReask.tsx'
import { TERMS } from './terms.ts'

// 동문 정보 제공 다시 묻기 창(front.md F40, account 3-15절, DIFF-246).
const me = { ...(alumniJson as Me), department: '소프트웨어학부', alumni_share_reask: true }
const QUESTION = '소프트웨어학부 행사·동문 초청 안내를 위한 동문 정보 제공에 다시 동의할까요?'
const BODY = TERMS.alumni_share.title

// shell이 여는 대신 버튼으로 연다.
function Opener() {
  const { show } = useSheet('reask')
  return <button onClick={() => show()}>열기</button>
}

// 닫을 때 보내기 직전에 내 정보를 다시 받는 요청(front.md F40 남은 것 ①)
const GET_ME = { key: 'GET /me', body: undefined }

// 가짜 서버. status를 주면 그 상태로 답하고, hold를 주면 풀릴 때까지 답하지 않는다. who는 창에 주는 내 정보이고,
// now는 서버가 지금 주는 내 정보다.
function setup(status = 200, hold?: Promise<void>, who = me, now = me) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      calls.push({ key: `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`, body: init?.body && JSON.parse(init.body as string) })
      await hold
      const body = status === 200 ? now : status === 401 ? { detail: { code: 'not_logged_in' } } : {}
      return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const onClose = vi.fn()
  const router = createMemoryRouter([
    {
      path: '/',
      element: (
        <>
          <Opener />
          <AlumniShareReaskDialog me={who} onClose={onClose} />
        </>
      ),
    },
  ])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  const user = userEvent.setup()
  const open = async () => {
    await user.click(screen.getByRole('button', { name: '열기' }))
    return screen.getByRole('dialog', { name: QUESTION })
  }
  return { calls, onClose, user, open, router }
}

// 풀 때까지 기다리는 약속
function deferred() {
  let resolve!: () => void
  const promise = new Promise<void>((r) => (resolve = r))
  return { promise, resolve }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

test('새 학과 이름이 든 문장, 동의 본문 보기, 동의 안 함·동의', async () => {
  const { open, user, calls } = setup()
  const dialog = await open()
  expect(within(dialog).getByRole('button', { name: '동의 안 함' })).toBeTruthy()
  expect(within(dialog).getByRole('button', { name: '동의' })).toBeTruthy()

  // 본문 창을 동의하지 않고 닫으면 다시 묻기 창이다.
  await user.click(within(dialog).getByRole('button', { name: '동의 본문 보기' }))
  expect(screen.getByRole('dialog', { name: BODY })).toBeTruthy()
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog', { name: BODY })).toBeNull())
  expect(screen.getByRole('dialog', { name: QUESTION })).toBeTruthy()
  expect(calls).toEqual([])
})

// account 3-4절: 가입한 뒤 동의하지 않은 [선택] 본문에는 '동의'가 있고 바로 저장한다(PLAN-733, DIFF-225).
test('본문 창의 동의 → PUT {agreed: true} 한 번, 두 창을 닫고 onClose', async () => {
  const { open, user, calls, onClose } = setup()
  const dialog = await open()
  await user.click(within(dialog).getByRole('button', { name: '동의 본문 보기' }))
  await user.click(within(screen.getByRole('dialog', { name: BODY })).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onClose).toHaveBeenCalledOnce()
  expect(calls).toEqual([{ key: 'PUT /me/consents/alumni_share', body: { me_id: me.id, agreed: true } }])
})

test('본문 창의 동의로 저장하는 동안 뒤로 본문 창을 닫아도 이 창이 잠겨 다시 보내지 않는다', async () => {
  const wait = deferred()
  const { open, user, calls, onClose, router } = setup(200, wait.promise)
  const dialog = await open()
  await user.click(within(dialog).getByRole('button', { name: '동의 본문 보기' }))
  await user.click(within(screen.getByRole('dialog', { name: BODY })).getByRole('button', { name: '동의' }))
  await act(() => router.navigate(-1))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: BODY })).toBeNull())
  for (const name of ['동의 본문 보기', '동의 안 함', '동의'])
    expect((within(dialog).getByRole('button', { name }) as HTMLButtonElement).disabled).toBe(true)

  await act(async () => wait.resolve())
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onClose).toHaveBeenCalledOnce()
  expect(calls).toEqual([{ key: 'PUT /me/consents/alumni_share', body: { me_id: me.id, agreed: true } }])
})

test.each([
  ['동의', true, [], (user: UserEvent) => user.click(screen.getByRole('button', { name: '동의' }))],
  ['동의 안 함', false, [], (user: UserEvent) => user.click(screen.getByRole('button', { name: '동의 안 함' }))],
  ['바깥', false, [GET_ME], (user: UserEvent) => user.click(document.querySelector<HTMLElement>('.scrim')!)],
  ['Esc', false, [GET_ME], (user: UserEvent) => user.keyboard('{Escape}')],
])('%s → PUT alumni_share {agreed: %s} 한 번, 창을 닫고 onClose', async (_, agreed, before, act) => {
  const { open, user, calls, onClose } = setup()
  await open()
  await act(user)
  await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(calls).toEqual([...before, { key: 'PUT /me/consents/alumni_share', body: { me_id: me.id, agreed } }])
})

test('뒤로 닫으면 동의 안 함과 같다', async () => {
  const { open, calls, onClose, router } = setup()
  await open()
  await act(() => router.navigate(-1))
  await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
  expect(calls).toEqual([GET_ME, { key: 'PUT /me/consents/alumni_share', body: { me_id: me.id, agreed: false } }])
})

// 창을 연 뒤 다른 탭에서 답했거나 다른 계정으로 로그인했으면, 닫을 때 그 계정의 동의를 거두지 않는다(front.md F40 남은 것 ①).
// 보내지 않아도 onClose로 내 정보를 다시 받아 화면을 지금 계정에 맞춘다.
test.each([
  ['다른 계정이 로그인해 있으면', { ...me, id: me.id + 1 }],
  ['다른 탭에서 이미 답했으면', { ...me, alumni_share_reask: false }],
])('닫을 때 %s 내 정보만 받고 PUT은 보내지 않으며, 창을 닫고 onClose', async (_, now) => {
  const { open, user, calls, onClose } = setup(200, undefined, me, now)
  await open()
  await user.keyboard('{Escape}')
  await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(calls).toEqual([GET_ME])
})

test('닫을 때 내 정보를 받지 못하면 토스트만 띄우고 보내지 않는다', async () => {
  const { open, user, calls, onClose } = setup(500)
  await open()
  await user.keyboard('{Escape}')
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  expect(calls).toEqual([GET_ME])
  expect(onClose).not.toHaveBeenCalled()
})

// 401 뒤 다시 로그인하고 '앞으로'로 새로 그려진 창은 이미 답한 계정일 수 있다. 다시 묻지 않고 동의를 바꾸지 않는다(DIFF-246).
test('alumni_share_reask가 거짓이면 열려도 보내지 않고 바로 닫는다', async () => {
  const { user, calls, onClose } = setup(200, undefined, { ...me, alumni_share_reask: false })
  await user.click(screen.getByRole('button', { name: '열기' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(calls).toEqual([])
  expect(onClose).not.toHaveBeenCalled()
})

// 실제 브라우저에서는 뒤로 가기가 늦게 끝나 저절로 닫히기 전에 버튼을 누를 틈이 있다. 본문 창 아래에서는 닫히지 않아 잠긴 것을 볼 수 있다.
test('alumni_share_reask가 거짓이면 기록에서 열린 본문 창에 동의가 없고 아래 창의 버튼도 잠기며, 닫아도 보내지 않는다', async () => {
  const { user, calls, router } = setup(200, undefined, { ...me, alumni_share_reask: false })
  const sheets = [{ name: 'reask' }, { name: 'reaskTerms', args: { kind: 'alumni_share', agree: true } }]
  await act(() => router.navigate('/', { state: { sheets, load: LOAD } }))
  const body = screen.getByRole('dialog', { name: BODY })
  expect(within(body).queryByRole('button', { name: '동의' })).toBeNull()
  const below = screen.getByRole('dialog', { name: QUESTION, hidden: true })
  for (const name of ['동의 본문 보기', '동의 안 함', '동의'])
    expect((within(below).getByRole('button', { name, hidden: true }) as HTMLButtonElement).disabled).toBe(true)
  await user.click(within(body).getByRole('button', { name: '닫기' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(calls).toEqual([])
})

// 로그인이 풀린 뒤 닫으면(창이 화면과 함께 사라지는 경우도 같다) 로그인으로 보내고 PUT은 나가지 않는다.
test('닫을 때 내 정보가 401이면 로그인으로 보내고 보내지 않는다', async () => {
  const toLogin = vi.fn()
  onUnauthorized(toLogin)
  const { open, user, calls, onClose } = setup(401)
  await open()
  await user.keyboard('{Escape}')
  await waitFor(() => expect(toLogin).toHaveBeenCalledOnce())
  expect(calls).toEqual([GET_ME])
  expect(onClose).not.toHaveBeenCalled()
})

test('저장하는 동안 뒤로 닫아도 다시 보내지 않고, 저장이 끝난 뒤 onClose', async () => {
  const wait = deferred()
  const { open, user, calls, onClose, router } = setup(200, wait.promise)
  await open()
  await user.click(screen.getByRole('button', { name: '동의' }))
  await act(() => router.navigate(-1))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onClose).not.toHaveBeenCalled()

  await act(async () => wait.resolve())
  await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
  expect(calls).toEqual([{ key: 'PUT /me/consents/alumni_share', body: { me_id: me.id, agreed: true } }])
})

test('저장하는 동안 동의 본문 보기도 잠기고, 저장하면 창을 닫는다', async () => {
  const wait = deferred()
  const { open, user, onClose } = setup(200, wait.promise)
  const dialog = await open()
  await user.click(within(dialog).getByRole('button', { name: '동의' }))
  expect((within(dialog).getByRole('button', { name: '동의 본문 보기' }) as HTMLButtonElement).disabled).toBe(true)

  await act(async () => wait.resolve())
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onClose).toHaveBeenCalledOnce()
})

test('저장하지 못하면 토스트와 창을 그대로 둔다', async () => {
  const { open, user, onClose } = setup(500)
  await open()
  await user.click(screen.getByRole('button', { name: '동의' }))
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  expect(screen.getByRole('dialog', { name: QUESTION })).toBeTruthy()
  expect(onClose).not.toHaveBeenCalled()
})
