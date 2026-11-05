import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, useParams } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { BoardPost, Me } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import konnect from '../../mocks/board-konnect.json'
import people from '../../mocks/board-people.json'
import news from '../../mocks/board-news.json'
import alumni from '../../mocks/profile-alumni.json'
import { BoardPostPage } from './BoardPost.tsx'

// 참여자 명단(front.md F103, 시안 v2 boardPeople·bpListHtml, v2-1106 12-3절).
const ME = alumni as Me
const posts = [...konnect.items, ...news.items] as BoardPost[]
const post = (id: number, over: Partial<BoardPost> = {}) => ({ ...posts.find((p) => p.id === id)!, ...over })
const EVENT = post(1) // 행사, 반응 42
const JOB = post(7) // 채용, 대상 졸업생, 반응 8
const WEDDING = posts.find((p) => p.sub === '결혼')!
const FUNERAL = posts.find((p) => p.sub === '부고')!

afterEach(() => vi.unstubAllGlobals())

function open(data: BoardPost, answer: () => { status: number; body: unknown } = () => ({ status: 200, body: people })) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      calls.push(input.replace(/^.*\/api/, ''))
      const a = answer()
      return new Response(JSON.stringify(a.body), { status: a.status, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter([{ path: '/board/:id', element: <BoardPostPage data={data} me={ME} /> }], {
    initialEntries: [`/board/${data.id}`],
  })
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return calls
}

const line = () => document.querySelector<HTMLElement>('.bd-people')!
const openList = async () => {
  await userEvent.click(line())
  await screen.findByRole('dialog')
}
const rows = () => [...document.querySelectorAll('.bp-row')].map((r) => `${r.querySelector('b')!.textContent} / ${r.querySelector('small')!.textContent}`)
const search = (who = '참여자') => screen.getByRole('searchbox', { name: `${who} 검색` })

test('참여하기 글은 내 글이 아니어도 줄이 버튼이다', () => {
  open(EVENT)
  expect(line().tagName).toBe('BUTTON')
  expect(line().textContent).toBe('42명이 참여해요')
  expect(line().querySelector('svg')).not.toBeNull()
})

test('반응이 0명이면 참여하기 글도 버튼이 아니다', () => {
  open(post(1, { reactions: 0 }))
  expect(line().tagName).toBe('P')
})

test.each<[string, BoardPost, string]>([
  ['채용', JOB, '찜한 사람'],
  ['결혼', WEDDING, '축하한 사람'],
  ['부고', FUNERAL, '위로한 사람'],
])('%s은 내 글일 때만 버튼이고 창 제목이 반응에 맞다', async (_, p, who) => {
  open({ ...p, mine: false, reactions: 3 })
  expect(line().tagName).toBe('P')
  cleanup()
  open({ ...p, mine: true, reactions: 3 })
  expect(line().tagName).toBe('BUTTON')
  await openList()
  expect(within(screen.getByRole('dialog')).getByRole('heading').textContent).toBe(`${who} 4명`)
})

test('누르면 GET /board/{id}/people을 받아 창을 연다. 한 줄에 가린 이름·학번·재학/졸업·학회이고 내 줄은 (나)다', async () => {
  const calls = open(EVENT)
  await openList()
  expect(calls).toEqual(['/board/1/people'])
  expect(within(screen.getByRole('dialog')).getByRole('heading').textContent).toBe('참여자 4명')
  expect(rows()).toEqual([
    '김선배 (나) / 12학번 졸업 · E-bizen',
    '이○○ / 21학번 재학 · ITIS',
    '박○○ / 15학번 졸업 · SITA',
    // 학번과 학회는 빈 값일 수 있다(12-3절)
    '정○○ / 재학 · 무소속',
  ])
  expect([...document.querySelectorAll('.bp-row i')].map((i) => i.textContent)).toEqual(['김', '이', '박', '정'])
  expect(calls).toHaveLength(1)
})

test('검색칸이 이름·학번·재학/졸업·학회로 목록만 줄이고 대소문자를 가리지 않는다', async () => {
  const calls = open(EVENT)
  await openList()
  expect((search() as HTMLInputElement).placeholder).toBe('이름, 학번, 학회로 검색')
  const hits = async (q: string) => {
    await userEvent.clear(search())
    await userEvent.type(search(), q)
    return rows().map((r) => r.split(' / ')[0])
  }
  expect(await hits('이○')).toEqual(['이○○'])
  expect(await hits('15학번')).toEqual(['박○○'])
  expect(await hits('재학')).toEqual(['이○○', '정○○'])
  expect(await hits('e-biz')).toEqual(['김선배 (나)'])
  expect(await hits('무소속')).toEqual(['정○○'])
  // 제목의 수는 그대로이고 다시 받지 않는다
  expect(within(screen.getByRole('dialog')).getByRole('heading').textContent).toBe('참여자 4명')
  expect(calls).toHaveLength(1)
})

test('맞는 사람이 없으면 v2 안내 글이고, 앞뒤 공백은 뺀다', async () => {
  open(EVENT)
  await openList()
  await userEvent.type(search(), ' 없는말 ')
  expect(document.querySelector('.bp-list .bd-empty')!.textContent).toBe("'없는말'에 맞는 사람이 없어요")
})

test('닫았다 다시 열면 검색칸이 비어 있고 초점이 줄로 돌아온다', async () => {
  open(EVENT)
  await openList()
  await userEvent.type(search(), '이○')
  await userEvent.click(screen.getByRole('button', { name: '닫기' }))
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(document.activeElement).toBe(line())
  await openList()
  expect((search() as HTMLInputElement).value).toBe('')
  expect(rows()).toHaveLength(4)
})

test('받지 못하면 공통 토스트이고 창이 열리지 않는다', async () => {
  open(EVENT, () => ({ status: 500, body: {} }))
  await userEvent.click(line())
  expect(await screen.findByText(/^연결이 원활하지 않아요/)).toBeTruthy()
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('대상이 아닌 졸업생도 참여하기 글의 명단은 본다(12-3절)', async () => {
  open(post(23)) // 행사, 대상 재학생
  expect(line().textContent).toBe('후배 17명이 참여해요')
  await openList()
  expect(rows()).toHaveLength(4)
})

test('다른 학회 사람도 선후배 모임의 명단은 본다(12-3절)', async () => {
  open(post(21)) // 선후배 모임 ITIS, 내 학회는 E-bizen
  await openList()
  expect(rows()).toHaveLength(4)
})

test('빠르게 두 번 눌러도 한 번만 받는다', async () => {
  const calls = open(EVENT)
  fireEvent.click(line())
  fireEvent.click(line())
  await screen.findByRole('dialog')
  expect(calls).toEqual(['/board/1/people'])
})

test('받는 동안 다른 글로 옮기면 앞 글의 명단이 열리지 않는다', async () => {
  // App.tsx BoardPostScreen처럼 글마다 새로 그린다(key)
  function Page() {
    const { id } = useParams()
    const p = posts.find((x) => x.id === Number(id))!
    return <BoardPostPage key={p.id} data={p} me={ME} />
  }
  let done!: () => void
  const held = new Promise<void>((r) => (done = r))
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => {
      await held
      return Response.json(people)
    }),
  )
  const router = createMemoryRouter([{ path: '/board/:id', element: <Page /> }], { initialEntries: ['/board/1'] })
  render(<RouterProvider router={router} />)
  await userEvent.click(line())
  await act(() => router.navigate('/board/2'))
  await act(async () => {
    done()
    await held
    await new Promise((r) => setTimeout(r, 0))
  })
  expect(screen.queryByRole('dialog')).toBeNull()
})
