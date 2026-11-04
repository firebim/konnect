import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import { SAVE_FAILED } from '../../api/errors.ts'
import experienceEmpty from '../../mocks/experience-empty.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import programAlumni from '../../mocks/program-alumni.json'
import program from '../../mocks/program.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'

// 상세의 준비할 것(front.md F18, programs 3-5절, 6-5절). 앱의 주소 표로 연다. 오늘은 한국 날짜 2026-10-19다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-19T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }
type Reply = Answer | ((body: Record<string, unknown>) => Answer | Promise<Answer>)

// 가짜 서버(save.test.tsx와 같다). '방법 경로'마다 줄 응답이고 없으면 404다. 보낸 요청은 '방법 경로 본문'으로 calls에 남는다.
function serve(answers: Record<string, Reply>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method ?? 'GET'} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push(init?.body ? `${key} ${init.body}` : key)
      // 상세는 참여 경험도 함께 받는다(front.md F47). 따로 주지 않으면 리뷰가 없는 값이다.
      const a = answers[key] ?? (/^GET \/programs\/\d+\/experience$/.test(key) ? { body: experienceEmpty } : undefined)
      const { status = 200, body } = typeof a === 'function' ? await a(init?.body && JSON.parse(init.body as string)) : (a ?? { status: 404, body: {} })
      return Response.json(body, { status })
    }),
  )
  return calls
}

const DETAIL = { 'GET /me': { body: student }, 'GET /programs/41230': { body: program } }

async function open(answers: Record<string, Reply>) {
  const calls = serve(answers)
  render(<App router={createMemoryRouter(routes, { initialEntries: ['/programs/41230'] })} />)
  await screen.findByRole('heading', { level: 1, name: program.title })
  return calls
}

const box = (name: string) => screen.getByRole('checkbox', { name })
const checked = (name: string) => box(name).getAttribute('aria-checked')
// 토스트는 앱 전체에 하나라 앞 시험의 것이 남아 있을 수 있다. 새로 띄운 토스트는 새 요소다(Toast.tsx의 key).
const toastEl = () => document.querySelector('.toast')
// 달력 점을 묻는 수. 화면 틀이 처음 한 번 묻는다(shell 4-6절).
const dots = (calls: string[]) => calls.filter((c) => c === 'GET /me/plans').length

test('담았으면 구역 제목 옆에 완료 개수, 줄마다 날짜·할 일·체크 상자이고 끝낸 할 일은 줄긋기다', async () => {
  await open(DETAIL)
  expect(screen.getByRole('heading', { level: 2, name: '준비할 것' })).toBeTruthy()
  expect(screen.getByText('2개 중 1개 완료')).toBeTruthy()
  expect(screen.getByText('10월 28일(수)')).toBeTruthy()
  expect(checked('재학증명서 발급 완료')).toBe('true')
  expect(checked('포털에서 신청서 제출 완료')).toBe('false')
  expect(screen.getByText('재학증명서 발급').closest('dd')?.classList.contains('done')).toBe(true)
  expect(screen.getByText('포털에서 신청서 제출').closest('dd')?.classList.contains('done')).toBe(false)
})

test('담지 않았으면 완료 개수와 체크 상자가 없다', async () => {
  const body = { ...program, saved: false, notify: null, tasks: program.tasks.map((t) => ({ ...t, done: false })) }
  await open({ ...DETAIL, 'GET /programs/41230': { body } })
  expect(screen.getByText('재학증명서 발급')).toBeTruthy()
  expect(screen.queryByText(/개 완료$/)).toBeNull()
  expect(screen.queryByRole('checkbox')).toBeNull()
})

test('할 일이 없으면 원문에서 확인하라는 안내이고, 담았어도 완료 개수는 없다', async () => {
  await open({ ...DETAIL, 'GET /programs/41230': { body: { ...program, tasks: [] } } })
  expect(screen.getByText('정리된 준비할 일이 없어요. 공지 원문에서 확인해 주세요')).toBeTruthy()
  expect(screen.queryByText(/개 완료$/)).toBeNull()
})

// 해제한 뒤 다시 담으면 해제 전에 끝낸 표시가 그대로 보인다(programs 4-8절). 담기 전 응답의 done은 모두 거짓이다(6-3절).
test('담지 않은 상세에서 담기 버튼으로 담으면 저장될 때까지 체크 상자가 없고, 저장되면 다시 받아 끝낸 표시를 보인다', async () => {
  const unsaved = { ...program, saved: false, notify: null, tasks: program.tasks.map((t) => ({ ...t, done: false })) }
  let got = 0
  let reply = () => {}
  await open({
    ...DETAIL,
    'GET /programs/41230': () => ({ body: got++ ? program : unsaved }),
    'PUT /programs/41230/save': () => new Promise<Answer>((r) => (reply = () => r({ body: { saved: true, notify: true, saved_count: 15 } }))),
  })
  await userEvent.click(screen.getByRole('button', { name: '찜하고 달력에 추가하기' }))
  expect(screen.queryByRole('checkbox')).toBeNull()
  await act(async () => reply())
  expect(await screen.findByRole('checkbox', { name: '재학증명서 발급 완료' })).toBeTruthy()
  expect(checked('재학증명서 발급 완료')).toBe('true')
  expect(screen.getByText('2개 중 1개 완료')).toBeTruthy()
})

test('날짜를 모르는 할 일은 날짜 칸이 날짜 미정이다', async () => {
  const tasks = [{ ...program.tasks[0], date: null }]
  await open({ ...DETAIL, 'GET /programs/41230': { body: { ...program, tasks } } })
  expect(screen.getByText('재학증명서 발급').closest('dd')?.previousElementSibling?.textContent).toBe('날짜 미정')
})

test('체크하면 화면을 먼저 바꾸고 PUT …/tasks/{no}로 저장하며 토스트는 없다. 저장되면 달력 점을 다시 센다', async () => {
  let reply = () => {}
  const calls = await open({
    ...DETAIL,
    'PUT /programs/41230/tasks/2': () => new Promise<Answer>((r) => (reply = () => r({ body: { done: true } }))),
  })
  await waitFor(() => expect(dots(calls)).toBe(1))
  const left = toastEl()
  await userEvent.click(box('포털에서 신청서 제출 완료'))
  expect(checked('포털에서 신청서 제출 완료')).toBe('true')
  expect(screen.getByText('2개 중 2개 완료')).toBeTruthy()
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/tasks/2 {"me_id":${student.id},"done":true}`))
  expect(dots(calls)).toBe(1)
  await act(async () => reply())
  await waitFor(() => expect(dots(calls)).toBe(2))
  expect(toastEl() ?? left).toBe(left)
})

test('저장에 실패하면 체크와 완료 개수를 되돌리고 "저장하지 못했어요. 다시 시도해 주세요"다', async () => {
  await open({ ...DETAIL, 'PUT /programs/41230/tasks/1': { status: 500, body: {} } })
  const left = toastEl()
  await userEvent.click(box('재학증명서 발급 완료'))
  await waitFor(() => {
    expect(toastEl()).not.toBe(left)
    expect(toastEl()?.textContent).toBe(SAVE_FAILED)
  })
  expect(checked('재학증명서 발급 완료')).toBe('true')
  expect(screen.getByText('2개 중 1개 완료')).toBeTruthy()
})

test('할 일이 없어졌으면(task_not_found) 상세를 다시 받아 그리고 달력 점을 다시 센다', async () => {
  const again = { ...program, tasks: [{ no: 1, date: '2026-10-29', text: '추천서 받기', done: false, is_deadline: false }] }
  let got = 0
  const calls = await open({
    ...DETAIL,
    'GET /programs/41230': () => ({ body: got++ ? again : program }),
    'PUT /programs/41230/tasks/2': { status: 404, body: { detail: { code: 'task_not_found' } } },
  })
  await waitFor(() => expect(dots(calls)).toBe(1))
  await userEvent.click(box('포털에서 신청서 제출 완료'))
  expect(await screen.findByRole('checkbox', { name: '추천서 받기 완료' })).toBeTruthy()
  expect(screen.getByText('1개 중 0개 완료')).toBeTruthy()
  await waitFor(() => expect(dots(calls)).toBe(2))
})

test('담지 않은 상세에서 대신 지원 카드의 별로 다른 프로그램을 담으면 상세를 다시 받지 않는다', async () => {
  const unsaved = { ...program, saved: false, notify: null, tasks: program.tasks.map((t) => ({ ...t, done: false })) }
  const calls = await open({
    ...DETAIL,
    'GET /programs/41230': { body: unsaved },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
  })
  await waitFor(() => expect(dots(calls)).toBe(1))
  await userEvent.click(screen.getByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await waitFor(() => expect(dots(calls)).toBe(2))
  expect(calls.filter((c) => c === 'GET /programs/41230')).toHaveLength(1)
})

test('task_not_found로 다시 받는 동안 이미 저장된 다른 할 일의 체크는 그대로다', async () => {
  const again = { ...program, tasks: [{ ...program.tasks[1], no: 1, done: true }] }
  let got = 0
  let reload = () => {}
  await open({
    ...DETAIL,
    'GET /programs/41230': () => (got++ ? new Promise<Answer>((r) => (reload = () => r({ body: again }))) : { body: program }),
    'PUT /programs/41230/tasks/2': { body: { done: true } },
    'PUT /programs/41230/tasks/1': { status: 404, body: { detail: { code: 'task_not_found' } } },
  })
  await userEvent.click(box('포털에서 신청서 제출 완료'))
  await waitFor(() => expect(screen.getByText('2개 중 2개 완료')).toBeTruthy())
  await userEvent.click(box('재학증명서 발급 완료'))
  await waitFor(() => expect(got).toBe(2))
  expect(checked('포털에서 신청서 제출 완료')).toBe('true')
  await act(async () => reload())
  await waitFor(() => expect(screen.getByText('1개 중 1개 완료')).toBeTruthy())
  expect(checked('포털에서 신청서 제출 완료')).toBe('true')
})

// 달력의 체크도 같은 처리를 쓴다(front.md F21 남은 것).
test('같은 할 일을 빨리 두 번 누르면 요청을 누른 차례대로 하나씩 보내고, 둘 다 실패하면 처음 값으로 되돌린다', async () => {
  const fails: (() => void)[] = []
  const calls = await open({
    ...DETAIL,
    'PUT /programs/41230/tasks/1': () => new Promise<Answer>((r) => fails.push(() => r({ status: 500, body: {} }))),
  })
  const left = toastEl()
  await userEvent.click(box('재학증명서 발급 완료'))
  await userEvent.click(box('재학증명서 발급 완료'))
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/tasks/1 {"me_id":${student.id},"done":false}`))
  expect(calls.filter((c) => c.startsWith('PUT'))).toHaveLength(1)
  // 앞 요청이 실패해도 뒤에 누른 것이 화면을 정하므로 그대로이고 토스트도 없다.
  await act(async () => fails[0]())
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/tasks/1 {"me_id":${student.id},"done":true}`))
  expect(checked('재학증명서 발급 완료')).toBe('true')
  expect(toastEl() ?? left).toBe(left)
  await act(async () => fails[1]())
  await waitFor(() => {
    expect(toastEl()).not.toBe(left)
    expect(toastEl()?.textContent).toBe(SAVE_FAILED)
  })
  expect(checked('재학증명서 발급 완료')).toBe('true')
})

test('졸업생 상세에는 준비할 것이 없다', async () => {
  await open({ 'GET /me': { body: alumni }, 'GET /programs/41230': { body: programAlumni } })
  expect(screen.queryByRole('heading', { name: '준비할 것' })).toBeNull()
})

// me_id(programs 6-5절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 체크가 새 계정에 닿지 않는다.
test('체크는 화면이 붙을 때의 계정 번호를 me_id로 싣는다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 번호다', async () => {
  const again = { ...program, tasks: [{ no: 1, date: '2026-10-29', text: '추천서 받기', done: false, is_deadline: false }] }
  let gotMe = 0
  let gotProgram = 0
  const calls = await open({
    'GET /me': () => ({ body: { ...student, id: student.id + gotMe++ } }),
    'GET /programs/41230': () => ({ body: gotProgram++ ? again : program }),
    'PUT /programs/41230/tasks/2': { status: 404, body: { detail: { code: 'task_not_found' } } },
    'PUT /programs/41230/tasks/1': { body: { done: true } },
  })
  await userEvent.click(box('포털에서 신청서 제출 완료')) // task_not_found로 다시 받는다(번호가 바뀐다)
  expect(await screen.findByRole('checkbox', { name: '추천서 받기 완료' })).toBeTruthy()
  await waitFor(() => expect(calls.filter((c) => c === 'GET /me')).toHaveLength(2))
  await userEvent.click(box('추천서 받기 완료'))
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/tasks/1 {"me_id":${student.id},"done":true}`))
})

test('409 account_changed면 체크와 완료 개수를 되돌리고 "다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요"다', async () => {
  await open({ ...DETAIL, 'PUT /programs/41230/tasks/1': { status: 409, body: { detail: { code: 'account_changed' } } } })
  const left = toastEl()
  await userEvent.click(box('재학증명서 발급 완료'))
  await waitFor(() => {
    expect(toastEl()).not.toBe(left)
    expect(toastEl()?.textContent).toBe(ACCOUNT_CHANGED)
  })
  expect(checked('재학증명서 발급 완료')).toBe('true')
  expect(screen.getByText('2개 중 1개 완료')).toBeTruthy()
})
