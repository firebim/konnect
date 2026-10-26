import { useState } from 'react'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { Me, Rank } from '../../api/types.ts'
import person from '../../mocks/person.json'
import rankEmpty from '../../mocks/rank-empty.json'
import rank from '../../mocks/rank.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import { RankingBoard } from './Ranking.tsx'

// 랭킹 본문(front.md F58 ①, community 3-15절). 가짜 응답(6-19절): 졸업생 랭킹 5명, 1등 박졸업(후배 23명), 3등이 나(김선배).
afterEach(() => vi.unstubAllGlobals())

const DATA = rank as Rank
const STUDENT_DATA: Rank = { ...DATA, role: 'student', podium: [], list: [], total: 0 }
// 내 프로필(3등 김선배). 나 자신은 연결됨도 대화 버튼도 없다(서버가 button.kind를 none으로 준다).
const OWN_PROFILE = { ...person, connected: false, button: { kind: 'none', request_id: null } }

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

function open(data: Rank, me: Me, fetchBody: unknown = STUDENT_DATA) {
  const calls: string[] = []
  stubObserver()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      calls.push(input)
      const body = input.includes('/api/people/') ? OWN_PROFILE : fetchBody
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter(
    [
      { path: '/ranking', element: <RankingBoard data={data} me={me} /> },
      { path: '/me', element: <p>마이페이지</p> },
      { path: '/share', element: <p>경험 나누기</p> },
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
  expect(pods.map((b) => b.getAttribute('aria-label'))).toEqual(['2등 최동문 프로필 보기, 55점, 친절한 답변왕', '1등 박졸업 프로필 보기, 86점, 최고의 길잡이', '3등 김선배(나), 49점, 성실한 답변러'])
  expect(within(pods[1]).getByText('후배 23명이 도움 받음')).toBeTruthy()
  expect(within(pods[1]).getByText('86점')).toBeTruthy()
  expect(within(pods[0]).queryByText(/도움 받음/)).toBeNull()
})

test('4위부터 목록은 칭호와 등수 변화(▲ 오름, ▼ 내림)를 보인다', () => {
  open(DATA, alumni as Me)
  expect(screen.getByText('4위부터')).toBeTruthy()
  const rows = screen.getAllByRole('button', { name: /^4/ })
  expect(rows).toHaveLength(2)
  expect(within(rows[0]).getByText('첫 리뷰')).toBeTruthy()
  expect(within(rows[0]).getByText('▲ 1')).toBeTruthy()
  expect(within(rows[1]).getByText('▼ 1')).toBeTruthy()
  // 줄 안의 글자(등수 변화 포함)를 그대로 읽는다
  expect(rows[0].getAttribute('aria-label')).toBeNull()
  expect(rows[0].textContent).toContain('▲ 1')
})

// 내 줄도 다른 사람처럼 프로필 창을 연다(마이페이지로 가지 않는다). 내 창에는 대화 버튼이 없다(서버가 button.kind를 none으로 준다).
test('내 줄이 목록에 있으면 (나)를 붙이고 누르면 다른 사람처럼 프로필 창을 연다', async () => {
  const mine = { ...DATA.list[0], me: true }
  const calls = open({ ...DATA, list: [mine] }, alumni as Me)
  expect(screen.getByText('정동문 (나)')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: /^4/ }))
  await waitFor(() => expect(calls.some((c) => c.includes(`/api/people/${mine.person.id}`))).toBe(true))
  const w = within(await screen.findByRole('dialog', { name: '김선배 프로필' }))
  expect(w.queryByText('✓ 연결됨')).toBeNull()
  expect(w.queryByRole('button', { name: /대화/ })).toBeNull()
  expect(screen.queryByText('마이페이지')).toBeNull()
})

test('시상대의 내 자리도 프로필 창을 연다', async () => {
  const mine = DATA.podium.find((p) => p.me)!
  const calls = open(DATA, alumni as Me)
  await userEvent.click(screen.getByRole('button', { name: /^3등 김선배\(나\)/ }))
  await waitFor(() => expect(calls.some((c) => c.includes(`/api/people/${mine.person.id}`))).toBe(true))
  const w = within(await screen.findByRole('dialog', { name: '김선배 프로필' }))
  expect(w.queryByRole('button', { name: /대화/ })).toBeNull()
  expect(screen.queryByText('마이페이지')).toBeNull()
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

function Host() {
  const [data, setData] = useState(DATA)
  return (
    <>
      <button onClick={() => setData(rankEmpty as Rank)}>다시 받음</button>
      <RankingBoard data={data} me={alumni as Me} />
    </>
  )
}

const dock = () => screen.getByTestId('rank-dock')

test('내 순위 카드: 신분, 인원, 등수와 점수, 다음 목표를 보인다', () => {
  open(DATA, alumni as Me)
  const d = within(dock())
  expect(d.getByText('내 순위 · 졸업생 5명 중')).toBeTruthy()
  expect(d.getByText('3등')).toBeTruthy()
  expect(d.getByText('49점')).toBeTruthy()
  expect(d.getByText('2등까지 6점')).toBeTruthy()
  expect(d.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('89')
})

test('1등이면 지금 1등이에요, 0점이면 안내만 있고 목표 글은 없다', () => {
  const first = { ...DATA.me, rank: 1, goal_rank: null, goal_left: null, progress: 100 }
  open({ ...DATA, me: first }, alumni as Me)
  expect(within(dock()).getByText('지금 1등이에요')).toBeTruthy()
})

test('0점이면 등수 자리에 안내를 보인다', () => {
  open(rankEmpty as Rank, alumni as Me)
  const d = within(dock())
  expect(d.getByText('리뷰를 쓰면 랭킹에 올라요')).toBeTruthy()
  expect(d.queryByText(/등까지/)).toBeNull()
  expect(d.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('0')
})

test('버튼은 답 기다리는 후배가 있으면 그 수를, 없으면 경험 나누기를 보이고 둘 다 경험 나누기로 간다', async () => {
  open(DATA, alumni as Me)
  expect(within(dock()).getByRole('button', { name: '답 기다리는 후배 1명' })).toBeTruthy()
  await userEvent.click(within(dock()).getByRole('button', { name: '리뷰 쓰기 +10점' }))
  expect(await screen.findByText('경험 나누기')).toBeTruthy()
})

test('두 버튼 왼쪽에 그림이 있다: 리뷰 쓰기는 배지, 답 기다리는 후배(경험 나누기)는 말풍선이고 화면 읽기에서는 뺀다', () => {
  open(DATA, alumni as Me)
  const write = within(dock()).getByRole('button', { name: '리뷰 쓰기 +10점' })
  const wait = within(dock()).getByRole('button', { name: '답 기다리는 후배 1명' })
  expect(write.firstElementChild!.getAttribute('class')).toBe('badge-ic')
  expect(wait.firstElementChild!.getAttribute('class')).toBe('bubble-ic')
  for (const b of [write, wait]) expect(b.firstElementChild!.getAttribute('aria-hidden')).toBe('true')
})

test('후배가 없으면 두 번째 버튼은 경험 나누기다', () => {
  open({ ...DATA, me: { ...DATA.me, waiting: 0 } }, alumni as Me)
  expect(within(dock()).getByRole('button', { name: '경험 나누기' })).toBeTruthy()
})

test('내 순위는 보고 있는 탭과 관계없이 내 신분이다', async () => {
  open(DATA, alumni as Me)
  await userEvent.click(screen.getByRole('tab', { name: '재학생' }))
  await screen.findByText('아직 랭킹에 오른 사람이 없어요')
  expect(within(dock()).getByText('내 순위 · 졸업생 5명 중')).toBeTruthy()
})

test('시상대와 겹치는 동안 카드가 숨고 지나면 다시 보인다', () => {
  open(DATA, alumni as Me)
  overlap(true)
  expect(dock().hasAttribute('inert')).toBe(true)
  overlap(false)
  expect(dock().hasAttribute('inert')).toBe(false)
})

test('점수 기준 창은 점수표와 안내를 보이고 닫기로 닫는다', async () => {
  open(DATA, alumni as Me)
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
  expect(w.getByText(/마이페이지의 기록에 남아요/)).toBeTruthy()
  await userEvent.click(w.getByRole('button', { name: '닫기' }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: '점수 기준' })).toBeNull())
})

test('다시 받은 값이 오면(다시 받기) 목록이 그 값으로 바뀐다', async () => {
  stubObserver()
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: <Host /> }])} />)
  expect(screen.getByText('4위부터')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: '다시 받음' }))
  expect(screen.queryByText('4위부터')).toBeNull()
})
