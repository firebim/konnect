import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { Me, SocietyRank } from '../../api/types.ts'
import rankEmpty from '../../mocks/rank-empty.json'
import rank from '../../mocks/rank.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import { loadRanking, RankingBoard } from './Ranking.tsx'

// 학회별 랭킹 본문(front.md F78·F90, v2-1106.md 3-2절·10절). 가짜 응답: ITIS 120점 1등, 내 학회 E-bizen 80점 2등.
afterEach(() => vi.unstubAllGlobals())

const DATA = rank as SocietyRank
const EMPTY = rankEmpty as SocietyRank
function open(data: SocietyRank, me: Me = student as Me) {
  // 시상대 아래 연락처 목록(F79)이 부르는 /contacts에는 빈 목록을 주고, 그 밖의 요청은 빈 값이다.
  const fetchMock = vi.fn(
    async (input: string) =>
      new Response(input.startsWith('/api/contacts') ? '{"items":[]}' : '{}', { status: 200, headers: { 'Content-Type': 'application/json' } }),
  )
  vi.stubGlobal('fetch', fetchMock)
  const router = createMemoryRouter(
    [
      { path: '/ranking', element: <RankingBoard data={data} me={me} /> },
    ],
    { initialEntries: ['/ranking'] },
  )
  const view = render(<RouterProvider router={router} />)
  return { fetchMock, view }
}

const pods = (view: { container: HTMLElement }) => [...view.container.querySelectorAll<HTMLElement>('.rk-pd')]

test("제목은 'Konnect Ranking'이고 점수 기준 버튼과 시즌 종료 D-day 알약만 시상대 위에 둔다", () => {
  const { view } = open(DATA)
  expect(screen.getByRole('heading', { name: 'Konnect Ranking' })).toBeTruthy()
  expect(screen.queryByText('학회별 경험 나눔 랭킹')).toBeNull()
  expect(screen.getByRole('button', { name: /점수 기준/ })).toBeTruthy()
  expect(screen.getByText('시즌 종료 D-124').className).toBe('rk-dday')
  // 시즌 이름·제목·진행 막대는 v2에 없다.
  expect(screen.queryByText(/시즌$/)).toBeNull()
  expect(screen.queryByRole('heading', { name: '이번 학기 최고의 학회' })).toBeNull()
  expect(screen.queryByText(/학기 \d+% 지남/)).toBeNull()
  expect(view.container.querySelector('.rk-hero [role="progressbar"]')).toBeNull()
  // 재학생·졸업생 탭은 시상대 아래 연락처 목록(F79)의 것이다. 랭킹 머리와 시상대에는 없다.
  expect(view.container.querySelectorAll('.rk-hero [role="tab"]')).toHaveLength(0)
  expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['재학생', '졸업생'])
})

test('시상대는 2등·1등·3등 순서이고 학회 이름·점수와 1st·2nd·3rd 등수만 보인다', () => {
  const view = open(DATA).view
  const text = pods(view).map((p) => p.textContent)
  expect(text).toHaveLength(3)
  expect(text[0]).toContain('E-bizen')
  expect(text[0]).toContain('80점')
  expect(text[1]).toContain('ITIS')
  expect(text[1]).toContain('120점')
  expect(text[2]).toContain('SITA')
  expect(pods(view).map((p) => p.querySelector('strong')!.textContent)).toEqual(['2nd', '1st', '3rd'])
  expect(pods(view).map((p) => p.querySelector('strong sup')!.textContent)).toEqual(['nd', 'st', 'rd'])
  expect(pods(view).map((p) => p.className)).toEqual(['rk-pd rk-pd2', 'rk-pd rk-pd1', 'rk-pd rk-pd3'])
  // 합산 인원·최고의 학회 이름표·도움 받은 후배 글은 v2에 없다.
  expect(screen.queryByText(/명 합산|최고의 학회|도움 받음/)).toBeNull()
})

test('왕관은 1등에만 있다', () => {
  const view = open(DATA).view
  const [second, first, third] = pods(view)
  expect(first.querySelector('.rk-crown')).not.toBeNull()
  for (const p of [second, third]) expect(p.querySelector('.rk-crown')).toBeNull()
})

test('점수가 모두 0이어도 시상대를 그린다', () => {
  const view = open(EMPTY).view
  const text = pods(view).map((p) => p.textContent)
  expect(text[1]).toContain('E-bizen')
  expect(text[1]).toContain('0점')
  expect(text[1]).toContain('1st')
})

test('학회 사진을 보이고 글자가 가장자리에 닿는 E-bizen만 안쪽에 맞춘다', () => {
  const view = open(DATA).view
  const imgs = pods(view).map((p) => p.querySelector('img')!)
  expect(imgs.every((i) => i.classList.contains('rk-pav') && i.classList.contains('rk-soc'))).toBe(true)
  expect(imgs.map((i) => i.classList.contains('fit'))).toEqual([true, false, false])
})

test('시상대는 눌러도 아무 창을 열지 않는다', async () => {
  const { view, fetchMock } = open(DATA)
  expect(within(view.container.querySelector('.rk-podium') as HTMLElement).queryAllByRole('button')).toHaveLength(0)
  await userEvent.click(pods(view)[1])
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(fetchMock.mock.calls.filter(([url]) => !url.startsWith('/api/contacts'))).toEqual([])
})

test('우리 학회 순위 카드와 그 두 버튼은 없다', () => {
  const view = open(DATA).view
  expect(screen.queryByTestId('rank-dock')).toBeNull()
  expect(screen.queryByText(/우리 학회 순위/)).toBeNull()
  expect(screen.queryByRole('button', { name: /리뷰 쓰기|답 기다리는 후배|경험 나누기/ })).toBeNull()
  expect(view.container.querySelector('.rk-me, [role="progressbar"]')).toBeNull()
})

test('점수 기준 창은 점수표와 v2 안내를 보이고 닫기로 닫는다', async () => {
  open(DATA)
  await userEvent.click(screen.getByRole('button', { name: /점수 기준/ }))
  const w = within(await screen.findByRole('dialog', { name: '점수 기준' }))
  expect(w.getAllByText('점수 기준')).toHaveLength(1)
  expect(w.getAllByRole('listitem').map((li) => li.textContent)).toEqual([
    '리뷰10점',
    '첫 리뷰 보너스5점',
    "리뷰의 '도움이 됐어요'5점",
    '응답 졸업생만3점',
    '24시간 안 응답 졸업생만2점',
    '응답 만족3점',
    '추천인 졸업생만5점',
  ])
  expect(w.getByText(/아직 리뷰가 없는 활동에 첫 리뷰를 쓰면 5점을 더 받아요/)).toBeTruthy()
  expect(w.getByText(/지난 학기 등수와 점수는 내 정보의 기록에 남아요/)).toBeTruthy()
  await userEvent.click(w.getByRole('button', { name: '닫기' }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: '점수 기준' })).toBeNull())
})

test('랭킹은 신분 없이 GET /api/rank로 받는다', async () => {
  const fetchMock = vi.fn(async () => new Response(JSON.stringify(DATA), { status: 200, headers: { 'Content-Type': 'application/json' } }))
  vi.stubGlobal('fetch', fetchMock)
  expect(await loadRanking()).toEqual(DATA)
  const url = String((fetchMock.mock.calls[0] as unknown[])[0])
  expect(url).toContain('/api/rank')
  expect(url).not.toContain('role=')
})

test('졸업생이 봐도 같은 순위다', () => {
  const view = open(DATA, alumni as Me).view
  expect(pods(view)).toHaveLength(3)
  expect(pods(view)[0].textContent).toContain('E-bizen')
})
