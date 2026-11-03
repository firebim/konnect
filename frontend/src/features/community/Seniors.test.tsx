import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import person from '../../mocks/person.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import seniors from '../../mocks/seniors.json'

// 선배에게 질문하기·함께 경험한 사람(front.md F51, community 3-7절). 앱의 주소 표로 연다.
afterEach(() => vi.unstubAllGlobals())

// 가짜 서버. 경로마다 줄 응답이고 없는 경로는 404다. 부른 경로는 물음 칸까지 calls에 남는다.
function serve(answers: Record<string, { status?: number; body: unknown }>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = /\/api(\/.*)/.exec(input)?.[1] ?? input
      calls.push(url)
      const a = answers[url.split('?')[0]] ?? { status: 404, body: {} }
      return new Response(JSON.stringify(a.body), {
        status: a.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return calls
}

const SENIORS = '/programs/41533/seniors'

function open(me: unknown, body: unknown, at = SENIORS) {
  const calls = serve({ '/me': { body: me }, [SENIORS]: { body }, '/people/2048': { body: person } })
  render(<App router={createMemoryRouter(routes, { initialEntries: [at] })} />)
  return calls
}

// S65 ① 전 서버는 졸업생에게 status·request_id를 null로 준다(6-11절).
const forAlumni = { ...seniors, items: seniors.items.map((s) => ({ ...s, status: null, request_id: null })) }
const none = { ...seniors, items: [] }
const row = (name: string) => screen.getByRole('button', { name }).closest<HTMLElement>('.sn-row')!

test('재학생은 제목이 선배에게 질문하기이고, 부서·프로그램 제목·안내 아래 줄마다 사람 정보를 본다', async () => {
  open(student, seniors)
  await screen.findByRole('heading', { level: 1, name: '선배에게 질문하기' })
  expect(screen.getByText('경영대학')).toBeTruthy()
  expect(screen.getByRole('heading', { level: 2, name: seniors.program.title })).toBeTruthy()
  expect(screen.getByText(/이 프로그램을 경험한 선배에게 궁금한 점을 적어 대화를 요청하세요\./)).toBeTruthy()
  expect(document.querySelectorAll('.sn-row')).toHaveLength(5)

  const kim = within(row('김선배'))
  expect(kim.getByText('2024 겨울방학 참가')).toBeTruthy()
  expect(kim.getByText('경영정보학부 15학번 졸업')).toBeTruthy()
  expect(kim.getByText('답변 보통 1일 · 수락률 92%')).toBeTruthy()
  expect(kim.getByText('도움 받은 후배 2명')).toBeTruthy()
  expect(kim.getByRole('link', { name: '만족도 5.0 · 이 선배의 리뷰 보기' }).getAttribute('href')).toBe('/reviews/501')
  expect(kim.getByRole('link', { name: '만족도 5.0 · 이 선배의 리뷰 보기' }).textContent).toBe('5.0 리뷰 보기')

  // v2 네 줄: ① 이름과 참여 시기(.sn-top) ② 학과·학번 ③ 응답 정보 ④ 도움 받은 후배와 리뷰(.sn-sub)
  const lines = [...row('김선배').querySelector('.exp-s-main')!.children]
  expect(lines.map((l) => l.textContent)).toEqual([
    '김선배2024 겨울방학 참가',
    '경영정보학부 15학번 졸업',
    '답변 보통 1일 · 수락률 92%',
    '도움 받은 후배 2명5.0 리뷰 보기',
  ])
  expect(lines.map((l) => l.className)).toEqual(['sn-top', '', 'sn-resp', 'sn-sub'])

  // 참여 시기·응답 정보·도움 받은 후배·리뷰가 없으면 그 칸을 뺀다.
  const lee = row('이선배')
  expect(within(lee).getByText('경영학부 21학번')).toBeTruthy()
  expect(lee.textContent).not.toMatch(/답변|수락률|도움 받은|리뷰 보기/)
  expect(lee.querySelector('.sn-sub')).toBeNull()
  expect(lee.querySelector('.exp-s-main')!.children).toHaveLength(2)
  // 답한 대화가 없으면 수락률만 쓴다(4-5절).
  expect(within(row('윤선배')).getByText('수락률 50%')).toBeTruthy()
})

test('이름을 누르면 그 프로그램과 함께 사람 프로필 창을 연다(F52)', async () => {
  const calls = open(student, seniors)
  await userEvent.click(await screen.findByRole('button', { name: '김선배' }))
  expect(await screen.findByRole('dialog', { name: '김선배 프로필' })).toBeTruthy()
  expect(calls).toContain('/people/2048?program_id=41533')
})

test("'대화 요청'을 누르면 그 프로그램을 골라 둔 대화 요청 창을 열고, 보내면 선배 목록을 다시 받는다(F53)", async () => {
  const topics = { items: [{ program_id: 41533, title: seniors.program.title, status: 'none' }, { program_id: null, title: '기타 질문', status: 'none' }] }
  const calls = serve({
    '/me': { body: student },
    [SENIORS]: { body: seniors },
    '/people/1503/topics': { body: topics },
    '/chat': { status: 201, body: { id: 9010, status: 'pending' } },
  })
  render(<App router={createMemoryRouter(routes, { initialEntries: [SENIORS] })} />)
  const user = userEvent.setup()
  await screen.findByRole('heading', { level: 1, name: '선배에게 질문하기' })
  await user.click(within(row('이선배')).getByRole('button', { name: '대화 요청' }))
  const sheet = within(await screen.findByRole('dialog', { name: '이선배님에게 무엇을 물어볼까요?' }))
  expect((await sheet.findByRole('button', { name: seniors.program.title })).getAttribute('aria-pressed')).toBe('true')
  await user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '준비 기간이 궁금해요')
  await user.click(sheet.getByRole('button', { name: '대화 요청 보내기' }))
  await screen.findByText('질문을 보냈어요')
  await waitFor(() => expect(calls.filter((c) => c === SENIORS)).toHaveLength(2))
})

test('재학생은 오른쪽 다섯 상태와 목록 아래 안내가 있다', async () => {
  open(student, seniors)
  await screen.findByRole('heading', { level: 1, name: '선배에게 질문하기' })
  const kim = within(row('김선배'))
  // '✓'·'? '·'✕ '는 CSS가 붙이고 화면 읽기는 읽지 않는다.
  expect(kim.getByText('연결됨')).toBeTruthy()
  expect(kim.getByRole('link', { name: '대화하기' }).getAttribute('href')).toBe('/chat/9001')
  expect(within(row('이선배')).getByRole('button', { name: '대화 요청' })).toBeTruthy()
  expect(within(row('오선배')).getByText('수락 대기 중')).toBeTruthy()
  expect(within(row('윤선배')).getByText('미수락')).toBeTruthy()
  expect(within(row('장선배')).getByText('차단함')).toBeTruthy()
  expect(screen.getByText(/미수락은 선배가 요청을 받지 않았다는 뜻이에요\./)).toBeTruthy()
})

test('졸업생도 제목이 함께 경험한 사람이고 오른쪽 상태로 대화를 요청한다. 목록 아래 안내는 없다(v2-1106 3-6절)', async () => {
  open(alumni, seniors)
  await screen.findByRole('heading', { level: 1, name: '함께 경험한 사람' })
  expect(screen.getByText('이 프로그램을 경험한 재학생·졸업생이에요. 궁금한 점을 적어 대화를 요청할 수 있어요.')).toBeTruthy()
  expect(screen.getByRole('link', { name: '만족도 5.0 · 이 사람의 리뷰 보기' })).toBeTruthy()
  expect(within(row('김선배')).getByText('연결됨')).toBeTruthy()
  expect(within(row('김선배')).getByRole('link', { name: '대화하기' }).getAttribute('href')).toBe('/chat/9001')
  expect(within(row('이선배')).getByRole('button', { name: '대화 요청' })).toBeTruthy()
  expect(within(row('오선배')).getByText('수락 대기 중')).toBeTruthy()
  expect(screen.queryByText(/미수락은/)).toBeNull()
})

test("졸업생이 재학생 줄의 '대화 요청'을 누르면 '○○님에게' 창이 열린다", async () => {
  const topics = { items: [{ program_id: 41533, title: seniors.program.title, status: 'none' }, { program_id: null, title: '기타 질문', status: 'none' }] }
  serve({ '/me': { body: alumni }, [SENIORS]: { body: seniors }, '/people/1503/topics': { body: topics } })
  render(<App router={createMemoryRouter(routes, { initialEntries: [SENIORS] })} />)
  await screen.findByRole('heading', { level: 1, name: '함께 경험한 사람' })
  await userEvent.click(within(row('이선배')).getByRole('button', { name: '대화 요청' }))
  expect(await screen.findByRole('dialog', { name: '이선배님에게 무엇을 물어볼까요?' })).toBeTruthy()
})

test("졸업생이 봐도 사람 프로필 창에 서버가 준 '대화하기'가 있다", async () => {
  open(alumni, seniors)
  await userEvent.click(await screen.findByRole('button', { name: '김선배' }))
  const sheet = within(await screen.findByRole('dialog', { name: '김선배 프로필' }))
  expect(await sheet.findByRole('button', { name: '대화하기' })).toBeTruthy()
})

test('서버가 상태를 주지 않으면(null) 오른쪽 칸을 비운다', async () => {
  open(alumni, forAlumni)
  await screen.findByRole('heading', { level: 1, name: '함께 경험한 사람' })
  expect(screen.queryByRole('button', { name: '대화 요청' })).toBeNull()
  expect(screen.queryByRole('link', { name: '대화하기' })).toBeNull()
  expect(screen.queryByText('연결됨')).toBeNull()
})

test('경험한 사람이 없으면 재학생과 졸업생의 빈 상태가 다르다', async () => {
  open(student, none)
  expect(await screen.findByText('아직 연결할 수 있는 선배가 없어요')).toBeTruthy()
  expect(screen.getByText('공지와 리뷰는 그대로 확인할 수 있어요')).toBeTruthy()
  expect(screen.queryByText(/미수락은/)).toBeNull()
})

test('졸업생의 빈 상태', async () => {
  open(alumni, none)
  expect(await screen.findByText('아직 함께 경험한 사람이 없어요')).toBeTruthy()
  expect(screen.queryByText('아직 연결할 수 있는 선배가 없어요')).toBeNull()
})

test('숫자가 아닌 식별자는 부르지 않고 찾을 수 없는 화면이다', async () => {
  const calls = open(student, seniors, '/programs/abc/seniors')
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(calls).not.toContain('/programs/abc/seniors')
})
