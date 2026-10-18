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

test('버튼을 누르면 토스트를 닫고 그 일을 한다', () => {
  const undo = vi.fn()
  act(() => toast('관심 프로그램에서 뺐어요', { label: '되돌리기', onClick: undo }))
  fireEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(undo).toHaveBeenCalledOnce()
  expect(status().textContent).toBe('')
})
