import { act, render, screen, waitFor, within } from '@testing-library/react'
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

// 학회별 랭킹 본문(front.md F78, v2-1106.md 3-2절·4절). 가짜 응답: ITIS 120점 1등(후배 12명), 내 학회 E-bizen 80점 2등.
afterEach(() => vi.unstubAllGlobals())

const DATA = rank as SocietyRank
const EMPTY = rankEmpty as SocietyRank
const mine = (patch: Partial<SocietyRank['me']>): SocietyRank => ({ ...DATA, me: { ...DATA.me, ...patch } })

// jsdom에는 IntersectionObserver가 없다. 시험이 만든 관찰자를 잡아 두고 callback으로 겹침을 흉내 낸다.
let observer: { cb: (e: unknown[]) => void } | undefined
function stubObserver() {
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      constructor(cb: (e: unknown[]) => void) {
        observer = { cb }
      }
      observe() {}
      disconnect() {}
    },
  )
}
const overlap = (below: boolean) =>
  act(() => observer!.cb([{ isIntersecting: !below, boundingClientRect: { top: below ? 900 : 100 }, rootBounds: { bottom: 800 } }]))

function open(data: SocietyRank, me: Me = student as Me) {
  stubObserver()
  // 시상대 아래 연락처 목록(F79)이 부르는 /contacts에는 빈 목록을 주고, 그 밖의 요청은 빈 값이다.
  const fetchMock = vi.fn(
    async (input: string) =>
      new Response(input.startsWith('/api/contacts') ? '{"items":[]}' : '{}', { status: 200, headers: { 'Content-Type': 'application/json' } }),
  )
  vi.stubGlobal('fetch', fetchMock)
  const router = createMemoryRouter(
    [
      { path: '/ranking', element: <RankingBoard data={data} me={me} /> },
      { path: '/share', element: <p>경험 나누기 화면</p> },
    ],
    { initialEntries: ['/ranking'] },
  )
  const view = render(<RouterProvider router={router} />)
  return { fetchMock, view }
}

const pods = (view: { container: HTMLElement }) => [...view.container.querySelectorAll<HTMLElement>('.rk-pd')]
const dock = () => screen.getByTestId('rank-dock')

test('제목, 점수 기준, 시즌 머리를 그리고 신분 탭은 연락처 목록에만 있다', () => {
  const { view } = open(DATA)
  expect(screen.getByRole('heading', { name: '학회별 경험 나눔 랭킹' })).toBeTruthy()
  expect(screen.getByRole('button', { name: /점수 기준/ })).toBeTruthy()
  expect(screen.getByText('2026-2학기 시즌')).toBeTruthy()
  expect(screen.getByRole('heading', { name: '이번 학기 최고의 학회' })).toBeTruthy()
  expect(screen.getByText('시즌 종료 D-124')).toBeTruthy()
  expect(screen.getByText('학기 30% 지남')).toBeTruthy()
  // 재학생·졸업생 탭은 시상대 아래 연락처 목록(F79)의 것이다. 랭킹 머리와 시상대에는 없다.
  expect(view.container.querySelectorAll('.rk-hero [role="tab"]')).toHaveLength(0)
  expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['재학생', '졸업생'])
})

test('시상대는 2등·1등·3등 순서이고 학회 이름·합산 인원·등수·점수를 보인다', () => {
  const view = open(DATA).view
  const text = pods(view).map((p) => p.textContent)
  expect(text).toHaveLength(3)
  expect(text[0]).toContain('E-bizen')
  expect(text[0]).toContain('5명 합산')
  expect(text[0]).toContain('80점')
  expect(text[1]).toContain('ITIS')
  expect(text[1]).toContain('4명 합산')
  expect(text[1]).toContain('120점')
  expect(text[2]).toContain('SITA')
  expect(pods(view).map((p) => p.querySelector('strong')!.textContent)).toEqual(['2', '1', '3'])
  expect(pods(view).map((p) => p.className)).toEqual(['rk-pd rk-pd2', 'rk-pd rk-pd1', 'rk-pd rk-pd3'])
})

test('1등만 왕관·최고의 학회·도움 받은 후배 수를 보인다', () => {
  const view = open(DATA).view
  const [second, first, third] = pods(view)
  expect(first.querySelector('.rk-crown')).not.toBeNull()
  expect(within(first).getByText('최고의 학회')).toBeTruthy()
  expect(within(first).getByText('후배 12명이 도움 받음')).toBeTruthy()
  for (const p of [second, third]) {
    expect(p.querySelector('.rk-crown')).toBeNull()
    expect(within(p).queryByText('최고의 학회')).toBeNull()
    expect(within(p).queryByText(/도움 받음/)).toBeNull()
  }
})

test('도움 받은 후배가 0명이면 1등도 그 줄을 빼고, 점수가 모두 0이어도 시상대를 그린다', () => {
  const view = open(EMPTY).view
  const text = pods(view).map((p) => p.textContent)
  expect(text[1]).toContain('E-bizen')
  expect(text[1]).toContain('0점')
  expect(text[1]).toContain('최고의 학회')
  expect(screen.queryByText(/도움 받음/)).toBeNull()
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

test('내 학회 카드: 등수, 학회와 점수, 위 학회까지 남은 점수, 진행 막대와 학회 사진을 보인다', () => {
  open(DATA)
  const d = within(dock())
  expect(d.getByText('우리 학회 순위 · 학회 5개 중')).toBeTruthy()
  expect(d.getByText('2등')).toBeTruthy()
  expect(d.getByText('E-bizen · 80점')).toBeTruthy()
  expect(d.getByText('1등까지 40점')).toBeTruthy()
  const bar = d.getByRole('progressbar')
  expect(bar.getAttribute('aria-valuenow')).toBe('67')
  expect(bar.className).toContain('tier2')
  const img = dock().querySelector('img')!
  expect(img.classList.contains('rk-me-av') && img.classList.contains('rk-soc') && img.classList.contains('fit')).toBe(true)
})

test('위 학회가 없으면 지금 1등이에요와 100을 보인다', () => {
  open(mine({ society: 'ITIS', rank: 1, score: 120, goal_rank: null, goal_left: null, progress: 100 }))
  const d = within(dock())
  expect(d.getByText('지금 1등이에요')).toBeTruthy()
  expect(d.queryByText(/등까지/)).toBeNull()
  expect(d.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('100')
})

test('4등 이하는 막대에 등수 색을 주지 않는다', () => {
  open(mine({ society: '한사랑', rank: 4, score: 20, goal_rank: 3, goal_left: 25, progress: 44 }))
  expect(within(dock()).getByText('3등까지 25점')).toBeTruthy()
  expect(within(dock()).getByRole('progressbar').className).toBe('rk-bar light')
})

test.each([
  ['무소속', '무소속'],
  [null, '학회 미입력'],
  ['', '학회 미입력'],
])('학회가 %j이면 순위 없이 보이고 목표 글은 없다', (society, shown) => {
  open(mine({ society, rank: null, score: null, goal_rank: null, goal_left: null, progress: null }))
  const d = within(dock())
  expect(d.getByText('순위 없음')).toBeTruthy()
  expect(d.getByText(shown)).toBeTruthy()
  expect(d.queryByText(/등까지|지금 1등/)).toBeNull()
  expect(d.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('0')
  expect(dock().querySelector('.rk-soc')).toBeNull()
})

test('버튼은 답 기다리는 후배가 있으면 그 수를, 없으면 경험 나누기를 보이고 둘 다 경험 나누기로 간다', async () => {
  open(DATA)
  expect(within(dock()).getByRole('button', { name: '답 기다리는 후배 1명' })).toBeTruthy()
  await userEvent.click(within(dock()).getByRole('button', { name: '리뷰 쓰기 +10점' }))
  expect(await screen.findByText('경험 나누기 화면')).toBeTruthy()
})

test('후배가 없으면 두 번째 버튼은 경험 나누기다', () => {
  open(mine({ waiting: 0 }))
  expect(within(dock()).getByRole('button', { name: '경험 나누기' })).toBeTruthy()
})

test('두 버튼 왼쪽에 그림이 있다: 리뷰 쓰기는 배지, 답 기다리는 후배(경험 나누기)는 말풍선이고 화면 읽기에서는 뺀다', () => {
  open(DATA)
  const write = within(dock()).getByRole('button', { name: '리뷰 쓰기 +10점' })
  const wait = within(dock()).getByRole('button', { name: '답 기다리는 후배 1명' })
  expect(write.firstElementChild!.getAttribute('class')).toBe('badge-ic')
  expect(wait.firstElementChild!.getAttribute('class')).toBe('bubble-ic')
  for (const b of [write, wait]) expect(b.firstElementChild!.getAttribute('aria-hidden')).toBe('true')
})

test('시상대와 겹치는 동안 카드가 숨고 지나면 다시 보인다', () => {
  open(DATA)
  overlap(true)
  expect(dock().hasAttribute('inert')).toBe(true)
  overlap(false)
  expect(dock().hasAttribute('inert')).toBe(false)
})

test('점수 기준 창은 점수표와 v2 안내를 보이고 닫기로 닫는다', async () => {
  open(DATA)
  await userEvent.click(screen.getByRole('button', { name: /점수 기준/ }))
  const w = within(await screen.findByRole('dialog', { name: '점수 기준' }))
  expect(w.getAllByRole('listitem').map((li) => li.textContent)).toEqual([
    '리뷰10점',
    "리뷰의 '도움이 됐어요'5점",
    '응답 졸업생만3점',
    '24시간 안 응답 졸업생만2점',
    '응답 만족3점',
    '추천인 졸업생만5점',
  ])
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
  expect(within(dock()).getByText('E-bizen · 80점')).toBeTruthy()
})
