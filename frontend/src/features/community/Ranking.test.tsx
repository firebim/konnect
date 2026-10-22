import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { Me, Rank } from '../../api/types.ts'
import rankEmpty from '../../mocks/rank-empty.json'
import rank from '../../mocks/rank.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import { RankingBoard } from './Ranking.tsx'

// 랭킹 본문(front.md F58 ①, community 3-15절). 가짜 응답(6-19절): 졸업생 랭킹 5명, 1등 박졸업(후배 23명), 3등이 나(김선배).
afterEach(() => vi.unstubAllGlobals())

const DATA = rank as Rank
const STUDENT_DATA: Rank = { ...DATA, role: 'student', podium: [], list: [], total: 0 }

function open(data: Rank, me: Me, fetchBody: unknown = STUDENT_DATA) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      calls.push(input)
      return new Response(JSON.stringify(fetchBody), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter(
    [
      { path: '/ranking', element: <RankingBoard data={data} me={me} /> },
      { path: '/me', element: <p>마이페이지</p> },
    ],
    { initialEntries: ['/ranking'] },
  )
  render(<RouterProvider router={router} />)
  return calls
}

test('제목, 점수 기준, 탭(내 신분이 먼저), 시즌 머리를 그린다', () => {
  open(DATA, alumni as Me)
  expect(screen.getByRole('heading', { name: '경험 나눔 랭킹' })).toBeTruthy()
  expect(screen.getByRole('button', { name: /점수 기준/ })).toBeTruthy()
  expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['졸업생', '재학생'])
  expect(screen.getByRole('tab', { name: '졸업생' }).getAttribute('aria-selected')).toBe('true')
  expect(screen.getByText('2026-2학기 시즌')).toBeTruthy()
  expect(screen.getByText('시즌 종료 D-124')).toBeTruthy()
  expect(screen.getByText('학기 30% 지남')).toBeTruthy()
})

test('재학생은 재학생 탭이 앞이다', () => {
  open({ ...DATA, role: 'student' }, student as Me)
  expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['재학생', '졸업생'])
})

test('시상대는 2등·1등·3등 순서이고 1등만 후배 수를 보인다', () => {
  open(DATA, alumni as Me)
  const pods = screen.getAllByRole('button', { name: /^[123]등 / })
  expect(pods.map((b) => b.getAttribute('aria-label'))).toEqual(['2등 최동문 프로필 보기', '1등 박졸업 프로필 보기', '3등 김선배(나)'])
  expect(within(pods[1]).getByText('후배 23명이 도움 받음')).toBeTruthy()
  expect(within(pods[1]).getByText('86점')).toBeTruthy()
  expect(within(pods[0]).queryByText(/도움 받음/)).toBeNull()
})

test('4위부터 목록은 칭호와 등수 변화(▲ 오름, ▼ 내림)를 보인다', () => {
  open(DATA, alumni as Me)
  expect(screen.getByText('4위부터')).toBeTruthy()
  const rows = screen.getAllByRole('button', { name: /^4등 / })
  expect(rows).toHaveLength(2)
  expect(within(rows[0]).getByText('첫 리뷰')).toBeTruthy()
  expect(within(rows[0]).getByText('▲ 1')).toBeTruthy()
  expect(within(rows[1]).getByText('▼ 1')).toBeTruthy()
})

test('내 줄이 목록에 있으면 (나)를 붙이고 누르면 마이페이지로 간다', async () => {
  const mine = { ...DATA.list[0], me: true }
  open({ ...DATA, list: [mine] }, alumni as Me)
  expect(screen.getByText('정동문 (나)')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: /^4등 / }))
  expect(await screen.findByText('마이페이지')).toBeTruthy()
})

test('아무도 없으면 안내를 보이고 4위부터 제목은 없다', () => {
  open(rankEmpty as Rank, alumni as Me)
  expect(screen.getByText('아직 랭킹에 오른 사람이 없어요')).toBeTruthy()
  expect(screen.queryByText('4위부터')).toBeNull()
})

test('탭을 바꾸면 그 신분으로 다시 받는다', async () => {
  const calls = open(DATA, alumni as Me)
  await userEvent.click(screen.getByRole('tab', { name: '재학생' }))
  await waitFor(() => expect(screen.getByRole('tab', { name: '재학생' }).getAttribute('aria-selected')).toBe('true'))
  expect(calls[0]).toContain('/api/rank?role=student')
  expect(await screen.findByText('아직 랭킹에 오른 사람이 없어요')).toBeTruthy()
})
