import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { Me } from '../../api/types.ts'
import alumniContacts from '../../mocks/contacts-alumni.json'
import emptyContacts from '../../mocks/contacts-empty.json'
import studentContacts from '../../mocks/contacts-student.json'
import person from '../../mocks/person.json'
import alumniMe from '../../mocks/profile-alumni.json'
import studentMe from '../../mocks/profile.json'
import { ContactList } from './Contacts.tsx'

// 연락처 목록(front.md F79, v2-1106.md 4절 GET /api/contacts, 시안 v2 contactListHtml).
afterEach(() => vi.unstubAllGlobals())

type Answer = { status?: number; body?: unknown; hold?: Promise<void> }

// 가짜 서버: 주소마다 answers를 차례로 준다(마지막 것은 계속). 부른 주소는 calls에 남는다.
function setup(answers: Record<string, Answer[]>, me: Me = studentMe as Me) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      calls.push(input)
      const list = answers[input] ?? [{ status: 404, body: {} }]
      const a = list.length > 1 ? list.shift()! : list[0]
      await a.hold
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter(
    [
      {
        path: '/ranking',
        element: (
          <main>
            <ContactList me={me} />
          </main>
        ),
      },
      { path: '/me', element: <p>MY PAGE 화면</p> },
    ],
    { initialEntries: ['/ranking'] },
  )
  render(<RouterProvider router={router} />)
  return { calls, router, user: userEvent.setup() }
}

const OK = {
  '/api/contacts?role=student': [{ body: studentContacts }],
  '/api/contacts?role=alumni': [{ body: alumniContacts }],
}
const groups = () => screen.queryAllByRole('heading', { level: 3 }).map((h) => h.textContent)
const names = () => [...document.querySelectorAll('.rk-who b')].map((b) => b.textContent)
const search = () => screen.getByRole('searchbox', { name: '연락처 검색' })

test('처음은 내 신분 탭이다: 재학생이면 재학생 연락처를 받는다', async () => {
  const s = setup(OK)
  await screen.findByText('이선배')
  expect(s.calls).toEqual(['/api/contacts?role=student'])
  expect(screen.getByRole('tab', { name: '재학생' }).getAttribute('aria-selected')).toBe('true')
  expect(screen.getByRole('tab', { name: '졸업생' }).getAttribute('aria-selected')).toBe('false')
})

test('졸업생으로 열면 졸업생 탭이 먼저다', async () => {
  const s = setup(OK, alumniMe as Me)
  await screen.findByText('김선배')
  expect(s.calls).toEqual(['/api/contacts?role=alumni'])
  expect(screen.getByRole('tab', { name: '졸업생' }).getAttribute('aria-selected')).toBe('true')
})

test('제목, 탭, 검색칸을 v2대로 그린다', async () => {
  setup(OK)
  await screen.findByText('이선배')
  expect(screen.getByRole('heading', { level: 2, name: 'Contact' })).toBeTruthy()
  expect(search().getAttribute('placeholder')).toBe('학번이나 이름으로 검색')
})

test('학번 오름차순 묶음, 같은 학번은 이름 가나다순이고 묶음 제목은 NN학번이다', async () => {
  setup(OK)
  await screen.findByText('이선배')
  expect(groups()).toEqual(['20학번', '21학번', '23학번', '24학번'])
  expect(names()).toEqual(['윤선배', '이선배', '박후배', '홍길동 (나)', '강후배'])
  const row = screen.getByRole('button', { name: '이선배 프로필 보기, 경영학부 21학번' })
  expect(within(row).getByText('경영학부 21학번')).toBeTruthy()
})

test('졸업생 줄은 학번 뒤에 졸업이 붙고 학번을 입력하지 않은 사람은 맨 끝 학번 미입력 묶음이다', async () => {
  const s = setup(OK)
  await s.user.click(await screen.findByRole('tab', { name: '졸업생' }))
  await screen.findByText('김선배')
  expect(groups()).toEqual(['13학번', '15학번', '16학번', '학번 미입력'])
  expect(names()).toEqual(['오선배', '김선배', '최선배', '장선배', '한선배'])
  screen.getByRole('button', { name: '김선배 프로필 보기, 경영정보학부 15학번 졸업 · ITIS' })
  // 학번을 입력하지 않았으면 학과만 보인다
  screen.getByRole('button', { name: '한선배 프로필 보기, 경영학부 졸업 · 한사랑' })
})

test('학회가 있으면 줄의 정보 뒤에 붙고 무소속이나 빈 값이면 붙지 않는다', async () => {
  const at = (id: number, name: string, society: string | null) => ({
    person: { id, name, role: 'alumni', department: '경영학부', adm_year: 2015, photo_url: null },
    society,
    me: false,
  })
  const items = [at(1, '가동문', 'ITIS'), at(2, '나동문', '무소속'), at(3, '다동문', null)]
  setup({ '/api/contacts?role=alumni': [{ body: { items } }] }, alumniMe as Me)
  await screen.findByText('가동문')
  const has = screen.getByRole('button', { name: '가동문 프로필 보기, 경영학부 15학번 졸업 · ITIS' })
  expect(within(has).getByText('경영학부 15학번 졸업 · ITIS')).toBeTruthy()
  screen.getByRole('button', { name: '나동문 프로필 보기, 경영학부 15학번 졸업' })
  screen.getByRole('button', { name: '다동문 프로필 보기, 경영학부 15학번 졸업' })
})

test('입학연도 전체로 세워 1999학번이 2005학번보다 앞이고, 학번 미입력은 이름과 관계없이 맨 끝이다', async () => {
  const at = (id: number, name: string, adm_year: number | null) => ({
    person: { id, name, role: 'alumni', department: '경영학부', adm_year, photo_url: null },
    society: null,
    me: false,
  })
  const items = [at(1, '가학생', null), at(2, '나동문', 1999), at(3, '다동문', 2005)]
  setup({ '/api/contacts?role=alumni': [{ body: { items } }] }, alumniMe as Me)
  await screen.findByText('나동문')
  expect(groups()).toEqual(['99학번', '05학번', '학번 미입력'])
  expect(names()).toEqual(['나동문', '다동문', '가학생'])
})

test('탭을 누르면 그 신분의 연락처를 받고 검색어는 그대로 둔다', async () => {
  const s = setup(OK)
  await screen.findByText('이선배')
  await s.user.type(search(), '선배')
  expect(names()).toEqual(['윤선배', '이선배'])
  await s.user.click(screen.getByRole('tab', { name: '졸업생' }))
  await screen.findByText('김선배')
  expect(s.calls).toEqual(['/api/contacts?role=student', '/api/contacts?role=alumni'])
  expect((search() as HTMLInputElement).value).toBe('선배')
  expect(names()).toEqual(['오선배', '김선배', '최선배', '장선배', '한선배'])
})

test('이름으로 찾는다', async () => {
  const s = setup(OK)
  await screen.findByText('이선배')
  await s.user.type(search(), '후배')
  expect(names()).toEqual(['박후배', '강후배'])
  expect(groups()).toEqual(['23학번', '24학번'])
})

test.each([
  ['21', ['이선배']],
  ['21학번', ['이선배']],
  ['2021', ['이선배']],
  [' 2021학번 ', ['이선배']],
  ['2', ['윤선배', '이선배', '박후배', '홍길동 (나)', '강후배']],
  ['23', ['박후배', '홍길동 (나)']],
])('학번 %s로 찾는다', async (q, want) => {
  const s = setup(OK)
  await screen.findByText('이선배')
  await s.user.type(search(), q)
  expect(names()).toEqual(want)
})

test('맞는 사람이 없으면 검색어를 넣은 문구를 보이고 묶음 제목은 없다', async () => {
  const s = setup(OK)
  await screen.findByText('이선배')
  await s.user.type(search(), ' 없는이름 ')
  screen.getByText("'없는이름'에 맞는 사람이 없어요")
  expect(groups()).toEqual([])
})

test('목록이 비면 아직 가입한 사람이 없어요', async () => {
  setup({ '/api/contacts?role=student': [{ body: emptyContacts }] })
  await screen.findByText('아직 가입한 사람이 없어요')
})

test('누르면 사람 프로필 창을 연다', async () => {
  const s = setup({ ...OK, '/api/people/1503': [{ body: { ...person, person: { ...person.person, id: 1503, name: '이선배' } } }] })
  await s.user.click(await screen.findByRole('button', { name: /^이선배 프로필 보기/ }))
  await screen.findByRole('dialog', { name: '이선배 프로필' })
  expect(s.calls).toContain('/api/people/1503')
})

test('내 줄은 (나)이고 누르면 사람 창 없이 MY PAGE로 간다', async () => {
  const s = setup(OK)
  const mine = await screen.findByRole('button', { name: '홍길동(나), 경영정보학부 23학번 · ITIS' })
  expect(mine.className).toContain('me')
  await s.user.click(mine)
  expect(s.router.state.location.pathname).toBe('/me')
  screen.getByText('MY PAGE 화면')
  expect(s.calls).toEqual(['/api/contacts?role=student'])
})

test('받지 못하면 다시 시도로 다시 받는다', async () => {
  const s = setup({ '/api/contacts?role=student': [{ status: 500, body: { code: 'server_error' } }, { body: studentContacts }] })
  await screen.findByRole('alert')
  await s.user.click(screen.getByRole('button', { name: '다시 시도' }))
  await screen.findByText('이선배')
  expect(s.calls).toHaveLength(2)
})

test('탭을 빨리 바꿔도 늦게 온 앞 탭의 목록이 뒤 탭을 덮지 않는다', async () => {
  let release!: () => void
  const hold = new Promise<void>((r) => (release = r))
  const s = setup({ ...OK, '/api/contacts?role=student': [{ body: studentContacts, hold }] })
  await s.user.click(await screen.findByRole('tab', { name: '졸업생' }))
  await screen.findByText('김선배')
  release()
  await waitFor(() => expect(s.calls).toHaveLength(2))
  await new Promise((r) => setTimeout(r, 20))
  expect(screen.queryByText('이선배')).toBeNull()
  screen.getByText('김선배')
})
