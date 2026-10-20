import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { Me } from '../../api/types.ts'
import { useSheet } from '../../components/Sheet.tsx'
import { Toaster } from '../../components/Toast.tsx'
import alumniJson from '../../mocks/profile-alumni.json'
import { AlumniShareReaskDialog } from './AlumniShareReask.tsx'
import { TERMS } from './terms.ts'

// 동문 정보 제공 다시 묻기 창(front.md F40, account 3-15절, DIFF-246).
const me = { ...(alumniJson as Me), department: '소프트웨어학부', alumni_share_reask: true }
const QUESTION = '소프트웨어학부 행사·동문 초청 안내를 위한 동문 정보 제공에 다시 동의할까요?'

// shell이 여는 대신 버튼으로 연다.
function Opener() {
  const { show } = useSheet('reask')
  return <button onClick={() => show()}>열기</button>
}

// 가짜 서버. status를 주면 그 상태로 답한다.
function setup(status = 200) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      calls.push({ key: `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`, body: init?.body && JSON.parse(init.body as string) })
      return new Response(JSON.stringify(status === 200 ? me : {}), { status, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const onClose = vi.fn()
  const router = createMemoryRouter([
    {
      path: '/',
      element: (
        <>
          <Opener />
          <AlumniShareReaskDialog me={me} onClose={onClose} />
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
  return { calls, onClose, user, open }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

test('새 학과 이름이 든 문장, 동의 본문 보기, 동의 안 함·동의', async () => {
  const { open, user, calls } = setup()
  const dialog = await open()
  expect(within(dialog).getByRole('button', { name: '동의 안 함' })).toBeTruthy()
  expect(within(dialog).getByRole('button', { name: '동의' })).toBeTruthy()

  // 본문은 읽기만 하고 닫으면 다시 묻기 창이다.
  await user.click(within(dialog).getByRole('button', { name: '동의 본문 보기' }))
  const body = screen.getByRole('dialog', { name: TERMS.alumni_share.title })
  expect(within(body).queryByRole('button', { name: '동의' })).toBeNull()
  await user.click(within(body).getByRole('button', { name: '닫기' }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: TERMS.alumni_share.title })).toBeNull())
  expect(screen.getByRole('dialog', { name: QUESTION })).toBeTruthy()
  expect(calls).toEqual([])
})

test.each([
  ['동의', true, (user: UserEvent) => user.click(screen.getByRole('button', { name: '동의' }))],
  ['동의 안 함', false, (user: UserEvent) => user.click(screen.getByRole('button', { name: '동의 안 함' }))],
  ['바깥', false, (user: UserEvent) => user.click(document.querySelector<HTMLElement>('.scrim')!)],
  ['Esc', false, (user: UserEvent) => user.keyboard('{Escape}')],
])('%s → PUT alumni_share {agreed: %s} 한 번, 창을 닫고 onClose', async (_, agreed, act) => {
  const { open, user, calls, onClose } = setup()
  await open()
  await act(user)
  await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(calls).toEqual([{ key: 'PUT /me/consents/alumni_share', body: { agreed } }])
})

test('저장하지 못하면 토스트와 창을 그대로 둔다', async () => {
  const { open, user, onClose } = setup(500)
  await open()
  await user.click(screen.getByRole('button', { name: '동의' }))
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  expect(screen.getByRole('dialog', { name: QUESTION })).toBeTruthy()
  expect(onClose).not.toHaveBeenCalled()
})
