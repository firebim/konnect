import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test, vi } from 'vitest'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { TERMS, type TermsKind } from './terms.ts'
import { TermsSheet, type TermsArgs, type TermsNext } from './TermsSheet.tsx'

// onAgree를 주지 않으면 바로 끝나는 가짜다. '정책'은 본문 창 아래에 깔리는 창(약관 및 정책 창 자리)이다.
function setup(args: TermsArgs, onAgree = vi.fn<(kind: string) => void | TermsNext | Promise<void | TermsNext>>()) {
  function Screen() {
    const terms = useSheet<TermsArgs>('terms')
    const policy = useSheet('policy')
    return (
      <main>
        <button onClick={() => terms.show(args)}>보기</button>
        <button onClick={() => policy.show()}>정책</button>
        <Sheet name="policy" title="약관 및 정책">
          <button onClick={() => terms.show(args)}>본문 보기</button>
        </Sheet>
        <Sheet name="info" title="평균 학점" />
        <TermsSheet name="terms" onAgree={onAgree} />
      </main>
    )
  }
  const router = createMemoryRouter([{ path: '/', element: <Screen /> }])
  render(<RouterProvider router={router} />)
  const user = userEvent.setup()
  return {
    router,
    onAgree,
    user,
    open: () => user.click(screen.getByRole('button', { name: '보기' })),
    agree: () => screen.getByRole('button', { name: '동의' }) as HTMLButtonElement,
    dialogs: () => screen.queryAllByRole('dialog').map((d) => d.getAttribute('aria-label')),
  }
}

// 처리가 끝나는 때를 시험이 정한다.
function pending() {
  let finish!: { resolve: (next?: TermsNext) => void; reject: (e: Error) => void }
  const onAgree = vi.fn(() => new Promise<void | TermsNext>((resolve, reject) => (finish = { resolve, reject })))
  return { onAgree, finish: () => finish }
}

test.each<[TermsKind, string]>([
  ['service', '서비스 이용약관'],
  ['opt_info', '지원 조건 판단용 정보 수집·이용 동의(선택)'],
  ['opt_career', '졸업생 경력 정보 수집·이용 동의(선택)'],
  ['alumni_share', '동문 정보 학과 제공 동의(선택)'],
])('%s 본문을 동의로 열면 제목은 문서 이름이고, 동의를 누르면 연 쪽의 일을 하고 닫는다', async (kind, title) => {
  const { onAgree, user, open } = setup({ kind, agree: true })
  await open()

  const dialog = screen.getByRole('dialog', { name: title })
  expect(within(dialog).getByRole('heading', { name: title })).toBeTruthy()
  expect(dialog.querySelector('.terms-text')!.innerHTML).toBe(TERMS[kind].body)
  expect(within(dialog).queryByRole('button', { name: '닫기' })).toBeNull()

  await user.click(within(dialog).getByRole('button', { name: '동의' }))

  expect(onAgree).toHaveBeenCalledExactlyOnceWith(kind)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('처리방침은 동의로 열어도 닫기만 있다', async () => {
  const { onAgree, user, open } = setup({ kind: 'privacy', agree: true })
  await open()

  const dialog = screen.getByRole('dialog', { name: 'Konnect팀 개인정보 처리방침' })
  expect(within(dialog).queryByRole('button', { name: '동의' })).toBeNull()
  await user.click(within(dialog).getByRole('button', { name: '닫기' }))

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onAgree).not.toHaveBeenCalled()
})

test('동의 없이 열면(가입한 뒤의 약관, 이미 동의한 [선택] 본문) 닫기만 있다', async () => {
  const { onAgree, user, open } = setup({ kind: 'opt_info' })
  await open()

  expect(screen.queryByRole('button', { name: '동의' })).toBeNull()
  await user.click(screen.getByRole('button', { name: '닫기' }))

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onAgree).not.toHaveBeenCalled()
})

test('동의 처리가 끝날 때까지 동의를 잠그고 바깥·Esc로 닫히지 않으며, 두 번 눌러도 한 번만 부른다. 끝나면 닫힌다', async () => {
  const { onAgree, finish } = pending()
  const { user, open, agree } = setup({ kind: 'opt_info', agree: true }, onAgree)
  await open()

  await user.dblClick(agree())
  expect(onAgree).toHaveBeenCalledOnce()
  expect(agree().disabled).toBe(true)
  await user.click(document.querySelector<HTMLElement>('.scrim')!)
  await user.keyboard('{Escape}')
  expect(screen.getByRole('dialog')).toBeTruthy()

  finish().resolve()

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('동의 처리가 실패하면 창을 그대로 두고 동의를 다시 풀어 준다', async () => {
  const error = vi.spyOn(console, 'error').mockImplementation(() => {})
  const { onAgree, finish } = pending()
  const { user, open, agree } = setup({ kind: 'opt_info', agree: true }, onAgree)
  await open()
  await user.click(agree())

  finish().reject(new Error('실패'))

  await waitFor(() => expect(agree().disabled).toBe(false))
  expect(screen.getByRole('dialog')).toBeTruthy()
  error.mockRestore()
})

test('동의 처리가 다음 창을 돌려주면 본문 창을 그 창으로 바꿔 연다. 뒤로 가면 본문 창 없이 앞 화면이다', async () => {
  const { onAgree, finish } = pending()
  const { router, user, open, agree, dialogs } = setup({ kind: 'opt_info', agree: true }, onAgree)
  await open()
  await user.click(agree())

  finish().resolve({ sheet: 'info' })

  await waitFor(() => expect(dialogs()).toEqual(['평균 학점']))
  await router.navigate(-1)
  await waitFor(() => expect(dialogs()).toEqual([]))
})

test('동의 처리를 기다리는 동안 뒤로 닫혔으면, 끝난 뒤 아래 창을 바꾸거나 닫지 않는다', async () => {
  const { onAgree, finish } = pending()
  const { router, user, agree, dialogs } = setup({ kind: 'opt_info', agree: true }, onAgree)
  await user.click(screen.getByRole('button', { name: '정책' }))
  await user.click(screen.getByRole('button', { name: '본문 보기' }))
  await user.click(agree())

  await router.navigate(-1)
  await waitFor(() => expect(dialogs()).toEqual(['약관 및 정책']))
  finish().resolve({ sheet: 'info' })

  await waitFor(() => expect(onAgree.mock.results[0].value).resolves.toEqual({ sheet: 'info' }))
  // 잘못 바꿔 열면 기록이 바뀐 뒤에 다시 그려진다. 그만큼 기다린 뒤 본다.
  await new Promise((resolve) => setTimeout(resolve, 50))
  expect(dialogs()).toEqual(['약관 및 정책'])
})

test('동의 처리를 기다리는 동안 뒤로 닫고 다시 열어도 끝날 때까지 잠겨 있고, 끝나면 다시 연 창이 풀린다', async () => {
  const { onAgree, finish } = pending()
  const { router, user, agree, dialogs } = setup({ kind: 'opt_info', agree: true }, onAgree)
  await user.click(screen.getByRole('button', { name: '정책' }))
  await user.click(screen.getByRole('button', { name: '본문 보기' }))
  await user.click(agree())
  await router.navigate(-1)
  await waitFor(() => expect(dialogs()).toEqual(['약관 및 정책']))

  await user.click(screen.getByRole('button', { name: '본문 보기' }))
  await user.click(agree())
  expect(onAgree).toHaveBeenCalledOnce()
  expect(agree().disabled).toBe(true)

  finish().resolve()
  await waitFor(() => expect(agree().disabled).toBe(false))
  expect(dialogs()).toEqual(['약관 및 정책', '지원 조건 판단용 정보 수집·이용 동의(선택)'])
})

test('본문에 【확인 필요】 표시가 없다', () => {
  for (const { body } of Object.values(TERMS)) expect(body).not.toMatch(/확인 필요|【|】/)
})

// 선택 정보에 동의하지 않은 학생의 판정은 카드와 상세 모두 '정보 입력 필요'다(결정 2026-10-26-card-verdict-wording)
test("본문은 동의하지 않을 때의 판정을 화면과 같은 '정보 입력 필요'라고 쓴다", () => {
  for (const kind of ['privacy', 'opt_info'] as const) {
    expect(TERMS[kind].body).toContain("'정보 입력 필요'로 안내")
    expect(TERMS[kind].body).not.toContain('담당자 문의 필요')
  }
})

// 연 화면이 동의를 저장하며 agreeable에서 그 kind를 빼도, 닫힐 때까지 잠긴 '동의'를 둔다(창이 닫히기 전에 '닫기'로 바뀌어 보이지 않게).
test('처리 중에 agreeable에서 빠져도 닫힐 때까지 잠긴 동의를 둔다', async () => {
  const { onAgree, finish } = pending()
  function Screen() {
    const terms = useSheet<TermsArgs>('terms')
    const [agreed, setAgreed] = useState(false)
    return (
      <main>
        <button onClick={() => terms.show({ kind: 'opt_info', agree: true })}>보기</button>
        <TermsSheet
          name="terms"
          agreeable={agreed ? [] : ['opt_info']}
          onAgree={() => {
            setAgreed(true)
            return onAgree()
          }}
        />
      </main>
    )
  }
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: <Screen /> }])} />)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: '보기' }))
  await user.click(screen.getByRole('button', { name: '동의' }))
  expect(screen.queryByRole('button', { name: '닫기' })).toBeNull()
  expect((screen.getByRole('button', { name: '동의' }) as HTMLButtonElement).disabled).toBe(true)
  finish().resolve()
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})
