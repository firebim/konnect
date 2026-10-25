import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test } from 'vitest'
import type { RankHistoryList } from '../../api/types.ts'
import rankHistoryEmpty from '../../mocks/rank-history-empty.json'
import rankHistoryJson from '../../mocks/rank-history.json'
import { RankHistory, SeniorEntry } from './MyPageParts.tsx'

// 마이페이지의 경험 나누기 입구와 기록(front.md F60, community 3-18절, 6-20절). 배치는 shell이다.
const rankHistory = rankHistoryJson as RankHistoryList

function at(ui: ReactNode) {
  const router = createMemoryRouter(
    [
      { path: '/me', element: ui },
      { path: '/share', element: <h1>경험 나누기 화면</h1> },
    ],
    { initialEntries: ['/me'] },
  )
  render(<RouterProvider router={router} />)
  return router
}

const entry = () => screen.getByRole('button', { name: /^경험 나누기/ })

test('답을 기다리는 후배가 있으면 그 수를 글과 동그라미로 보인다', () => {
  at(<SeniorEntry waiting={2} />)
  expect(entry().textContent).toContain('답을 기다리는 후배가 2명 있어요')
  expect(screen.getByText('2')).toBeTruthy()
})

test('답을 기다리는 후배가 없으면 안내 글이고 동그라미가 없다', () => {
  at(<SeniorEntry waiting={0} />)
  expect(entry().textContent).toBe('경험 나누기참여한 활동의 리뷰와 후배 질문을 모아 봐요')
})

test('받기 전(null)이면 수 자리가 –다', () => {
  at(<SeniorEntry waiting={null} />)
  expect(screen.getByText('–')).toBeTruthy()
  expect(entry().textContent).toContain('참여한 활동의 리뷰와 후배 질문을 모아 봐요')
})

test.each([
  [2, '2'],
  [null, '–'],
])('수 자리(%s)는 글에 이미 있거나 값이 아니라 화면 읽기에서 뺀다', (waiting, shown) => {
  at(<SeniorEntry waiting={waiting} />)
  expect(screen.getByText(shown).getAttribute('aria-hidden')).toBe('true')
})

test('입구를 누르면 경험 나누기를 기록에 쌓는다', async () => {
  const router = at(<SeniorEntry waiting={1} />)
  await userEvent.click(entry())
  expect(await screen.findByRole('heading', { name: '경험 나누기 화면' })).toBeTruthy()
  expect(router.state.historyAction).toBe('PUSH')
})

test('기록은 학기마다 랭킹, 신분과 인원, 등수와 점수다', () => {
  render(<RankHistory data={rankHistory} />)
  expect(screen.getByRole('heading', { level: 2, name: '기록' })).toBeTruthy()
  expect(screen.getByText('2026-2학기 랭킹')).toBeTruthy()
  expect(screen.getByText('재학생 236명 중')).toBeTruthy()
  expect(screen.getByText('18등 · 95점')).toBeTruthy()
})

test('졸업생 시즌의 기록은 졸업생 인원이다', () => {
  render(<RankHistory data={{ items: [{ season: '2026-1학기', role: 'alumni', rank: 3, total: 41, score: 120 }] }} />)
  expect(screen.getByText('졸업생 41명 중')).toBeTruthy()
  expect(screen.getByText('3등 · 120점')).toBeTruthy()
})

test('기록 제목 앞에 그림이 있고, 기록이 없으면 안내 줄 왼쪽에 파란 네모 안 시계 그림이 있다', () => {
  const { unmount } = render(<RankHistory data={rankHistory} />)
  expect(screen.getByRole('heading', { level: 2, name: '기록' }).querySelector('svg')).toBeTruthy()
  expect(document.querySelector('.set-row.empty')).toBeNull()
  unmount()
  render(<RankHistory data={rankHistoryEmpty} />)
  const row = document.querySelector('.set-row.empty')!
  expect(row.querySelector('.set-empty-ic svg')).toBeTruthy()
  expect(row.textContent).toBe('지난 학기 기록이 없어요학기가 끝나면 그 학기의 랭킹 등수와 점수가 여기에 남아요')
})

test('기록이 없으면 안내다', () => {
  render(<RankHistory data={rankHistoryEmpty} />)
  expect(screen.getByText('지난 학기 기록이 없어요')).toBeTruthy()
  expect(screen.getByText('학기가 끝나면 그 학기의 랭킹 등수와 점수가 여기에 남아요')).toBeTruthy()
})
