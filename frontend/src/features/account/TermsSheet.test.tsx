import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test, vi } from 'vitest'
import { useSheet } from '../../components/Sheet.tsx'
import { TERMS, type TermsKind } from './terms.ts'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'

function setup(args: TermsArgs) {
  const onAgree = vi.fn()
  function Screen() {
    const sheet = useSheet<TermsArgs>('terms')
    return (
      <main>
        <button onClick={() => sheet.show(args)}>보기</button>
        <TermsSheet name="terms" onAgree={onAgree} />
      </main>
    )
  }
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: <Screen /> }])} />)
  const user = userEvent.setup()
  return { onAgree, user, open: () => user.click(screen.getByRole('button', { name: '보기' })) }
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

  const dialog = screen.getByRole('dialog', { name: '개인정보 처리방침' })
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

test('본문에 【확인 필요】 표시가 없다', () => {
  for (const { body } of Object.values(TERMS)) expect(body).not.toMatch(/확인 필요|【|】/)
})
