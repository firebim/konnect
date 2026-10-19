import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { LoadError, Loading } from './Loading.tsx'

test('불러오는 중', () => {
  render(<Loading />)
  expect(screen.getByText('불러오는 중이에요')).toBeTruthy()
})

test("받은 문구와 '다시 시도'. 누르면 받은 함수가 불린다", async () => {
  const retry = vi.fn()
  render(<LoadError text="프로그램을 불러오지 못했어요" onRetry={retry} />)
  expect(screen.getByRole('alert').textContent).toBe('프로그램을 불러오지 못했어요')
  await userEvent.click(screen.getByRole('button', { name: '다시 시도' }))
  expect(retry).toHaveBeenCalledOnce()
})

test('문구를 받지 않으면 "불러오지 못했어요"', () => {
  render(<LoadError onRetry={() => {}} />)
  expect(screen.getByText('불러오지 못했어요')).toBeTruthy()
})
