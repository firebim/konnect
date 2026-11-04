import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, test } from 'vitest'
import type { RankHistoryList } from '../../api/types.ts'
import rankHistoryEmpty from '../../mocks/rank-history-empty.json'
import rankHistoryJson from '../../mocks/rank-history.json'
import { MyActs, RankHistory } from './MyPageParts.tsx'

// 마이페이지의 내 활동과 기록(front.md F60·F89, community 3-18절, 6-20절). 배치는 shell이다.
const rankHistory = rankHistoryJson as RankHistoryList

function at(ui: ReactNode) {
  const router = createMemoryRouter(
    [
      { path: '/me', element: ui },
      { path: '/share', element: <h1>경험 나누기 화면</h1> },
      { path: '/me/reviews', element: <h1>내 리뷰 화면</h1> },
    ],
    { initialEntries: ['/me'] },
  )
  render(<RouterProvider router={router} />)
  return router
}

// MY PAGE '내 활동' 묶음(front.md F89, 시안 v2 myActsHtml). 내 리뷰(재학생·졸업생)와 경험 나누기(재학생만).
const entry = () => screen.getByRole('button', { name: /^경험 나누기/ })
const mine = () => screen.getByRole('button', { name: /^내 리뷰/ })

test('재학생 내 활동은 제목 앞 그림과 내 리뷰 수, 경험 나누기 줄이다', () => {
  at(<MyActs role="student" reviews={2} waiting={0} />)
  const h = screen.getByRole('heading', { level: 2, name: '내 활동' })
  expect(h.querySelector('svg')).toBeTruthy()
  expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['내 리뷰2개', '경험 나누기참여한 활동의 리뷰와 후배 질문을 모아 봐요'])
})

test('졸업생 내 활동은 내 리뷰 줄 하나이고 경험 나누기가 없다', () => {
  at(<MyActs role="alumni" reviews={0} waiting={3} />)
  expect(mine().textContent).toBe('내 리뷰0개')
  expect(screen.queryByRole('button', { name: /^경험 나누기/ })).toBeNull()
})

test('내 리뷰 수를 받기 전(null)이면 수 자리가 –다', () => {
  at(<MyActs role="student" reviews={null} waiting={0} />)
  expect(mine().textContent).toBe('내 리뷰–')
})

test('답을 기다리는 후배가 있으면 그 수를 글과 동그라미로 보인다', () => {
  at(<MyActs role="student" reviews={0} waiting={2} />)
  expect(entry().textContent).toContain('답을 기다리는 후배가 2명 있어요')
  expect(screen.getByText('2').className).toBe('sn-count')
})

test('답을 기다리는 후배가 없으면 안내 글이고 동그라미가 없다', () => {
  at(<MyActs role="student" reviews={0} waiting={0} />)
  expect(entry().textContent).toBe('경험 나누기참여한 활동의 리뷰와 후배 질문을 모아 봐요')
  expect(document.querySelector('.sn-count')).toBeNull()
})

test('받기 전(null)이면 수 자리가 –다', () => {
  at(<MyActs role="student" reviews={0} waiting={null} />)
  expect(entry().querySelector('.sn-count.none')!.textContent).toBe('–')
  expect(entry().textContent).toContain('참여한 활동의 리뷰와 후배 질문을 모아 봐요')
})

test.each([
  [2, '2'],
  [null, '–'],
])('수 자리(%s)는 글에 이미 있거나 값이 아니라 화면 읽기에서 뺀다', (waiting, shown) => {
  at(<MyActs role="student" reviews={0} waiting={waiting} />)
  expect(entry().querySelector('.sn-count')!.textContent).toBe(shown)
  expect(entry().querySelector('.sn-count')!.getAttribute('aria-hidden')).toBe('true')
})

test.each([
  ['내 리뷰', mine, '내 리뷰 화면'],
  ['경험 나누기', entry, '경험 나누기 화면'],
])('%s 줄을 누르면 그 화면을 기록에 쌓는다', async (_, row, name) => {
  const router = at(<MyActs role="student" reviews={1} waiting={1} />)
  await userEvent.click(row())
  expect(await screen.findByRole('heading', { name })).toBeTruthy()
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
