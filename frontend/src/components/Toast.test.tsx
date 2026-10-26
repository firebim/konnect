import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Toaster, toast } from './Toast.tsx'

const status = () => screen.getByRole('status')
const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms))

beforeEach(() => {
  vi.useFakeTimers()
  render(<Toaster />)
})

afterEach(() => {
  // 앞 시험의 토스트가 다음 시험에 남지 않게 닫고 끝낸다.
  act(() => vi.runOnlyPendingTimers())
  vi.useRealTimers()
})

test('버튼이 없으면 1.8초 뒤 닫힌다', () => {
  act(() => toast('저장했어요'))
  expect(status().textContent).toBe('저장했어요')
  wait(1799)
  expect(status().textContent).toBe('저장했어요')
  wait(1)
  expect(status().textContent).toBe('')
})

test('한 번에 하나이고 새 토스트가 앞의 것을 바로 바꾼다', () => {
  act(() => toast('하나'))
  wait(1000)
  act(() => toast('둘'))
  expect(screen.getAllByRole('status')).toHaveLength(1)
  expect(status().textContent).toBe('둘')
  // 시간은 새 토스트부터 다시 센다.
  wait(1000)
  expect(status().textContent).toBe('둘')
  wait(800)
  expect(status().textContent).toBe('')
})

test("버튼이 붙으면 '{글} · {버튼}' 모양이고 4초 뒤 닫힌다", () => {
  act(() => toast('관심 프로그램에서 뺐어요', { label: '되돌리기', onClick: () => {} }))
  expect(status().textContent).toBe('관심 프로그램에서 뺐어요 · 되돌리기')
  wait(3999)
  expect(status().textContent).toBe('관심 프로그램에서 뺐어요 · 되돌리기')
  wait(1)
  expect(status().textContent).toBe('')
})

test('세 번째 값 오래를 주면 버튼이 없어도 4초 뒤 닫힌다', () => {
  act(() => toast('구글 로그인에 실패했어요. 다시 시도해 주세요', undefined, true))
  wait(3999)
  expect(status().textContent).toBe('구글 로그인에 실패했어요. 다시 시도해 주세요')
  wait(1)
  expect(status().textContent).toBe('')
})

test('버튼을 누르면 토스트를 닫고 그 일을 한다', () => {
  const undo = vi.fn()
  act(() => toast('관심 프로그램에서 뺐어요', { label: '되돌리기', onClick: undo }))
  fireEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(undo).toHaveBeenCalledOnce()
  expect(status().textContent).toBe('')
})

test('같은 글이 다시 와도 새 토스트로 그린다(화면 읽기가 다시 읽는다)', () => {
  act(() => toast('저장했어요'))
  const first = status().firstElementChild
  act(() => toast('저장했어요'))
  expect(status().textContent).toBe('저장했어요')
  expect(status().firstElementChild).not.toBe(first)
})

test('창이 화면에 inert를 걸어도 누를 수 있게 토스트 자리를 body 바로 아래에 그린다', () => {
  const undo = vi.fn()
  // 창 부품은 열린 동안 화면(#root)에 inert를 건다. 여기서는 Toaster를 그린 화면이 그 자리다.
  for (const el of document.body.children) if (el !== status()) el.setAttribute('inert', '')
  act(() => toast('관심 프로그램에서 뺐어요', { label: '되돌리기', onClick: undo }))
  expect(status().parentElement).toBe(document.body)
  const button = screen.getByRole('button', { name: '되돌리기' })
  // jsdom은 inert를 처리하지 않으므로 inert가 걸린 조상이 없는지 본다.
  expect(button.closest('[inert]')).toBeNull()
  fireEvent.click(button)
  expect(undo).toHaveBeenCalledOnce()
})

// 토스트를 띄운 버튼(담기)과 토스트 밖의 다른 버튼을 그린다.
function buttons() {
  render(
    <>
      <button type="button">담기</button>
      <button type="button">다른 버튼</button>
    </>,
  )
  const opener = screen.getByRole('button', { name: '담기' })
  opener.focus()
  act(() => toast('관심 프로그램에서 뺐어요', { label: '되돌리기', onClick: () => {} }))
  return { opener, undo: screen.getByRole('button', { name: '되돌리기' }), other: screen.getByRole('button', { name: '다른 버튼' }) }
}

test('토스트 안의 버튼을 눌러 닫으면 초점을 띄우기 전 자리로 돌려준다', () => {
  const { opener, undo } = buttons()
  undo.focus()
  fireEvent.click(undo)
  expect(document.activeElement).toBe(opener)
})

test('초점이 토스트 안에 있을 때 시간이 끝나 닫혀도 초점을 돌려준다', () => {
  const { opener, undo } = buttons()
  undo.focus()
  wait(4000)
  expect(document.activeElement).toBe(opener)
})

test('초점이 토스트 밖에 있었으면 닫혀도 그대로 둔다', () => {
  const { other } = buttons()
  other.focus()
  wait(4000)
  expect(document.activeElement).toBe(other)
})
