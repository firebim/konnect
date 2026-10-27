import type { ReactElement } from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect } from 'vitest'

// Select(고르기 칸)를 다루는 시험이 같이 쓰는 도우미. 칸을 눌러 목록 창을 열고, 선택지를 눌러 고르고, 창이 닫힐 때까지 기다린다.
// userEvent.setup()의 결과도 userEvent 자체도 받도록 쓰는 두 메서드만 적는다.
type User = { click: (el: Element) => Promise<void>; keyboard: (keys: string) => Promise<unknown> }

// 목록 창은 브라우저 기록을 쓰므로(base 7-4절) 칸만 그리는 시험도 Router 안에서 그린다.
export const renderWithRouter = (ui: ReactElement) => render(ui, { wrapper: MemoryRouter })

// 칸에 보이는 글자. 고른 값의 이름이거나 자리표시다.
export const shown = (trigger: HTMLElement) => trigger.textContent

export async function pickOption(user: User, trigger: HTMLElement, option: string) {
  await user.click(trigger)
  await user.click(await screen.findByRole('option', { name: option }))
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull())
  // 고른 값은 창이 닫힌 뒤 effect에서 알리므로(Select.tsx), 그 알림과 화면 바뀜까지 끝낸 뒤 돌려준다.
  await act(async () => {})
}

// 칸을 눌러 열린 목록의 선택지 이름을 차례로 읽고 창을 닫는다.
export async function optionLabels(user: User, trigger: HTMLElement) {
  await user.click(trigger)
  const labels = (await screen.findAllByRole('option')).map((o) => o.textContent)
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull())
  return labels
}
