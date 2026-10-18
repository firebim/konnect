import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { DDay } from './DDay.tsx'

// 오늘은 한국 날짜 2026-10-26이다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

// base 7-3절 표: 위에서부터 먼저 맞는 줄 하나. 카드의 회색은 'dday', 상세의 빨강 24px은 'row-dday big'이다.
test.each([
  ['1 마감 모름', null, false, '마감 확인 필요', 'dday', '마감 확인 필요', 'row-dday unknown'],
  ['1 마감 모름이면 closed여도', null, true, '마감 확인 필요', 'dday', '마감 확인 필요', 'row-dday unknown'],
  ['2 closed(당일 시각이 지남)', '2026-10-26T09:00', true, '지남', 'dday', '지남', 'row-dday big'],
  ['2 closed가 아닌데 n < 0', '2026-10-25', false, '지남', 'dday', '지남', 'row-dday big'],
  ['3 n = 0', '2026-10-26T18:00', false, '오늘 마감', 'dday today', 'D-DAY', 'row-dday big'],
  ['4 n = 1', '2026-10-27', false, 'D-1', 'dday soon', 'D-1', 'row-dday big'],
  ['4 n = 3', '2026-10-29', false, 'D-3', 'dday soon', 'D-3', 'row-dday big'],
  ['5 n = 4', '2026-10-30T18:00', false, 'D-4', 'dday', 'D-4', 'row-dday big'],
])('%s', (_name, end, closed, cardText, cardClass, detailText, detailClass) => {
  render(<DDay end={end} closed={closed} place="card" />)
  expect(screen.getByText(cardText).className).toBe(cardClass)
  render(<DDay end={end} closed={closed} place="detail" />)
  // 카드와 글이 같은 줄이 있어 상세는 마지막에 그린 것을 본다.
  expect(screen.getAllByText(detailText).at(-1)!.className).toBe(detailClass)
})
