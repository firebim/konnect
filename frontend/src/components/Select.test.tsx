import { useState } from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test, vi } from 'vitest'
import { Select } from './Select.tsx'
import { pickOption, shown } from './selectTestUtils.ts'

// 고르기 칸(base 7-4절 창). 칸을 누르면 아래에서 올라오는 목록 창이 뜨고, 고르면 닫힌다.
const OPTIONS = [
  { value: 2, label: '2월' },
  { value: 8, label: '8월' },
]

type Extra = { value?: number; placeholder?: string; empty?: string; 'aria-required'?: boolean; 'aria-describedby'?: string }

function setup({ value: start, empty, ...rest }: Extra = {}) {
  const onChange = vi.fn()
  function Screen() {
    const [value, setValue] = useState<number | null>(start ?? null)
    const common = { title: '졸업 달', 'aria-label': '졸업 달', options: OPTIONS, value, ...rest }
    return (
      <main>
        {empty === undefined ? (
          <Select<number>
            {...common}
            onChange={(v) => {
              onChange(v)
              setValue(v)
            }}
          />
        ) : (
          <Select<number>
            {...common}
            empty={empty}
            onChange={(v) => {
              onChange(v)
              setValue(v)
            }}
          />
        )}
      </main>
    )
  }
  const router = createMemoryRouter([{ path: '/', element: <Screen /> }], { initialEntries: ['/'] })
  render(<RouterProvider router={router} />)
  return { router, onChange, user: userEvent.setup() }
}

const trigger = () => screen.getByRole('combobox', { name: '졸업 달' })
const labels = () => within(screen.getByRole('listbox')).getAllByRole('option').map((o) => o.textContent)

test('칸은 고른 값의 이름을 보이고, 누르면 목록 창이 열린다는 것을 알린다', () => {
  setup({ value: 8 })
  expect(shown(trigger())).toBe('8월')
  expect(trigger().getAttribute('aria-haspopup')).toBe('dialog')
  expect(trigger().getAttribute('aria-expanded')).toBe('false')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('고른 값이 없으면 흐린 자리표시를 보인다', () => {
  setup({ placeholder: '선택' })
  expect(shown(trigger())).toBe('선택')
  expect(trigger().className).toContain('unpicked')
})

test('목록 밖의 값(해가 바뀌어 사라진 연도)도 칸에는 그 값을 적는다', () => {
  setup({ value: 5 })
  expect(shown(trigger())).toBe('5')
})

test('누르면 제목이 있는 창에 선택지가 한 줄씩 뜨고, 고른 값만 선택됨이다', async () => {
  const { user } = setup({ value: 8 })
  await user.click(trigger())
  expect(screen.getByRole('dialog', { name: '졸업 달' })).toBeTruthy()
  expect(trigger().getAttribute('aria-expanded')).toBe('true')
  expect(labels()).toEqual(['2월', '8월'])
  expect(screen.getByRole('option', { name: '2월' }).getAttribute('aria-selected')).toBe('false')
  expect(screen.getByRole('option', { name: '8월' }).getAttribute('aria-selected')).toBe('true')
  // 고른 줄에 초점이 있어 키보드로도 바로 이어서 고를 수 있다
  expect(document.activeElement).toBe(screen.getByRole('option', { name: '8월' }))
})

test('고르면 창이 닫히고 그 값(숫자는 숫자 그대로)을 한 번 알리며 초점은 칸으로 돌아온다', async () => {
  const { user, onChange } = setup({ value: 8 })
  await pickOption(user, trigger(), '2월')
  expect(onChange).toHaveBeenCalledTimes(1)
  expect(onChange).toHaveBeenCalledWith(2)
  expect(shown(trigger())).toBe('2월')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(document.activeElement).toBe(trigger())
})

test('이미 고른 값을 다시 골라도 창은 닫히고 값은 알리지 않는다', async () => {
  const { user, onChange } = setup({ value: 8 })
  await pickOption(user, trigger(), '8월')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(onChange).not.toHaveBeenCalled()
  // 다른 값을 고르면 그때 한 번 알린다.
  await pickOption(user, trigger(), '2월')
  expect(onChange).toHaveBeenCalledTimes(1)
})

test('단추를 눌러도 초점이 오지 않는 브라우저(사파리)에서도 닫으면 초점이 칸으로 돌아온다', async () => {
  const { user } = setup({ value: 8 })
  fireEvent.click(trigger())
  await screen.findByRole('listbox')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull())
  expect(document.activeElement).toBe(trigger())
})

test('값은 목록 창이 닫힌 뒤에 알린다', async () => {
  const { user, onChange } = setup({ value: 8 })
  const dialogs: (HTMLElement | null)[] = []
  onChange.mockImplementation(() => dialogs.push(screen.queryByRole('dialog')))
  await pickOption(user, trigger(), '2월')
  expect(dialogs).toEqual([null])
})

test('키보드: Enter로 열고, 화살표·Home·End로 줄을 옮기며, Tab에는 한 줄만 걸린다', async () => {
  const { user, onChange } = setup({ value: 8 })
  trigger().focus()
  await user.keyboard('{Enter}')
  const rows = await screen.findAllByRole('option')
  // 고른 줄에서 시작한다.
  expect(document.activeElement).toBe(rows[1])
  expect(rows.map((r) => r.tabIndex)).toEqual([-1, 0])
  await user.keyboard('{ArrowUp}')
  expect(document.activeElement).toBe(rows[0])
  // 끝에서 더 가도 돌아가지 않는다.
  await user.keyboard('{ArrowUp}')
  expect(document.activeElement).toBe(rows[0])
  await user.keyboard('{End}')
  expect(document.activeElement).toBe(rows[1])
  await user.keyboard('{Home}')
  expect(document.activeElement).toBe(rows[0])
  expect(rows.map((r) => r.tabIndex)).toEqual([0, -1])
  await user.keyboard('{ArrowDown}{Enter}')
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull())
  expect(onChange).not.toHaveBeenCalled()
  await user.keyboard('{Enter}')
  await user.keyboard('{Home}{Enter}')
  await waitFor(() => expect(onChange).toHaveBeenCalledWith(2))
  expect(document.activeElement).toBe(trigger())
})

test.each([
  ['바깥', (user: ReturnType<typeof userEvent.setup>) => user.click(document.querySelector('.scrim')!)],
  ['Esc', (user: ReturnType<typeof userEvent.setup>) => user.keyboard('{Escape}')],
])('%s을 눌러 닫으면 값을 바꾸지 않는다', async (_, close) => {
  const { user, onChange } = setup({ value: 8 })
  await user.click(trigger())
  await close(user)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onChange).not.toHaveBeenCalled()
  expect(shown(trigger())).toBe('8월')
})

test('휴대폰 뒤로가기로 닫아도 값을 바꾸지 않고, 앞 화면으로 가 버리지 않는다', async () => {
  const { user, router, onChange } = setup({ value: 8 })
  await user.click(trigger())
  await act(() => router.navigate(-1))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(onChange).not.toHaveBeenCalled()
  expect(router.state.location.pathname).toBe('/')
  expect(screen.getByRole('combobox', { name: '졸업 달' })).toBeTruthy()
})

test('고르고 나면 기록이 늘지 않는다(창을 열며 더한 기록이 닫으며 빠진다)', async () => {
  const { user, router } = setup({ value: 8 })
  const before = router.state.location.key
  await pickOption(user, trigger(), '2월')
  expect(router.state.location.pathname).toBe('/')
  expect(router.state.historyAction).toBe('POP')
  expect(router.state.location.key).toBe(before)
})

test('empty를 주면 맨 앞에 되돌리는 줄이 생기고, 고르면 null을 알린다', async () => {
  const { user, onChange } = setup({ value: 8, empty: '입력 안 함' })
  await user.click(trigger())
  expect(labels()).toEqual(['입력 안 함', '2월', '8월'])
  await user.click(screen.getByRole('option', { name: '입력 안 함' }))
  await waitFor(() => expect(onChange).toHaveBeenCalledWith(null))
  // 값이 비면 칸에는 되돌리는 줄의 이름이 보이고, 자리표시가 없으니 흐리지 않다
  await waitFor(() => expect(shown(trigger())).toBe('입력 안 함'))
  expect(trigger().className).not.toContain('unpicked')
})

test('값이 비어 있을 때는 되돌리는 줄이 선택됨이다', async () => {
  const { user } = setup({ empty: '입력 안 함' })
  await user.click(trigger())
  expect(screen.getByRole('option', { name: '입력 안 함' }).getAttribute('aria-selected')).toBe('true')
})

test('empty가 없으면 한 번 고른 값을 비우는 줄이 없다', async () => {
  const { user } = setup({ value: 8, placeholder: '선택' })
  await user.click(trigger())
  expect(labels()).toEqual(['2월', '8월'])
})

test('필수 표시와 설명을 칸에 단다', () => {
  setup({ 'aria-required': true, 'aria-describedby': 'x' })
  expect(trigger().getAttribute('aria-required')).toBe('true')
  expect(trigger().getAttribute('aria-describedby')).toBe('x')
})

test('<label for>로 이름을 붙여도 칸이 찾아진다', () => {
  const router = createMemoryRouter(
    [
      {
        path: '/',
        element: (
          <>
            <label htmlFor="adm">입학년도</label>
            <Select id="adm" title="입학년도" options={[{ value: '2023', label: '2023' }]} value="2023" onChange={() => {}} />
          </>
        ),
      },
    ],
    { initialEntries: ['/'] },
  )
  render(<RouterProvider router={router} />)
  expect(screen.getByRole('combobox', { name: '입학년도' })).toBeTruthy()
})

test('다른 창 위에서도 열려, 고르면 위 창만 닫는다', async () => {
  const user = userEvent.setup()
  const onChange = vi.fn()
  const { Sheet, useSheet } = await import('./Sheet.tsx')
  function Screen() {
    const outer = useSheet('outer')
    return (
      <main>
        <button onClick={() => outer.show()}>바깥 창 열기</button>
        <Sheet name="outer" title="바깥 창">
          <Select title="졸업 달" aria-label="졸업 달" options={OPTIONS} value={8} onChange={onChange} />
        </Sheet>
      </main>
    )
  }
  const router = createMemoryRouter([{ path: '/', element: <Screen /> }], { initialEntries: ['/'] })
  render(<RouterProvider router={router} />)
  await user.click(screen.getByRole('button', { name: '바깥 창 열기' }))
  await pickOption(user, screen.getByRole('combobox', { name: '졸업 달' }), '2월')
  expect(onChange).toHaveBeenCalledWith(2)
  expect(screen.getByRole('dialog', { name: '바깥 창' })).toBeTruthy()
  expect(screen.queryByRole('dialog', { name: '졸업 달' })).toBeNull()
})
