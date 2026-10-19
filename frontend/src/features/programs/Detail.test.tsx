import { act, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import programAlumni from '../../mocks/program-alumni.json'
import program from '../../mocks/program.json'

// 상세 위와 공지 요약(front.md F15, programs 3-5·3-6절). 앱의 주소 표로 연다. 오늘은 한국 날짜 2026-10-19다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-19T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }

// 가짜 서버. 경로마다 줄 응답이고 없는 경로는 404다. 부른 경로는 calls에 남는다.
function serve(answers: Record<string, Answer>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = /\/api(\/[^?]*)/.exec(input)?.[1] ?? input
      calls.push(path)
      const a = answers[path] ?? { status: 404, body: {} }
      return new Response(JSON.stringify(a.body), {
        status: a.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return calls
}

function open(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return router
}

const title = () => screen.findByRole('heading', { level: 1, name: program.title })
const text = (selector: string) => document.querySelector(selector)?.textContent

test('재학생 상세 위는 이름표 · 부서, 큰 D-day, 제목, 모집 기간과 담은 인원이다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: program } })
  open('/programs/41230')
  await title()
  expect(text('.dt-meta')).toBe('장학 · 학생지원팀')
  expect(screen.getByText('D-11').className).toBe('row-dday big')
  expect(screen.getByText('10월 20일(화) ~ 10월 30일(금) 18:00 · 14명이 담음')).toBeTruthy()
})

test('졸업생 응답(판정·담기·준비할 일 칸이 없음)도 그리고 담은 인원은 없다', async () => {
  serve({ '/me': { body: alumni }, '/programs/41230': { body: programAlumni } })
  open('/programs/41230')
  await title()
  expect(screen.getByText('10월 20일(화) ~ 10월 30일(금) 18:00')).toBeTruthy()
  expect(screen.queryByText(/명이 담음/)).toBeNull()
  expect(screen.getByText('모집 인원')).toBeTruthy()
})

test('카테고리와 모집 기간을 모르면 부서만, 마감 확인 필요, 원문에서 확인하라는 안내다', async () => {
  const body = { ...program, category: null, apply_start: null, apply_end: null }
  serve({ '/me': { body: student }, '/programs/41230': { body } })
  open('/programs/41230')
  await title()
  expect(text('.dt-meta')).toBe('학생지원팀')
  expect(screen.getByText('마감 확인 필요')).toBeTruthy()
  expect(screen.getByText('모집 기간은 공지 원문에서 확인해 주세요 · 14명이 담음')).toBeTruthy()
})

test('공지 요약은 새 탭으로 여는 원문 링크와 글 속 날짜를 바꾼 표다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: program } })
  open('/programs/41230')
  await title()
  expect(screen.getByRole('heading', { level: 2, name: '공지 요약' })).toBeTruthy()
  const link = screen.getByRole('link', { name: '공지 원문 ↗' })
  expect(link.getAttribute('href')).toBe(program.url)
  expect(link.getAttribute('target')).toBe('_blank')
  expect(link.getAttribute('rel')).toBe('noopener')
  expect(screen.getByText('모집 인원')).toBeTruthy()
  expect(screen.getByText('11월 2일(월) ~ 12월 18일(금)')).toBeTruthy()
  expect(screen.queryByText(/포스터나 첨부/)).toBeNull()
})

test('원문 확인 필요면 안내 한 줄, 요약 표가 비면 요약을 만들지 못했다는 안내다', async () => {
  const body = { ...program, needs_original: true, summary_table: [] }
  serve({ '/me': { body: student }, '/programs/41230': { body } })
  open('/programs/41230')
  await title()
  const line = screen.getByText(/포스터나 첨부/)
  expect(line.textContent).toBe('원문 확인 필요 · 포스터나 첨부에 있는 내용은 읽지 못했어요. 공지 원문에서 확인해 주세요')
  expect(line.querySelector('b')?.textContent).toBe('원문 확인 필요')
  expect(screen.getByText('요약을 만들지 못했어요. 공지 원문에서 확인해 주세요')).toBeTruthy()
})

test('404 program_not_found면 찾을 수 없는 화면이다', async () => {
  serve({ '/me': { body: student }, '/programs/9': { status: 404, body: { detail: { code: 'program_not_found' } } } })
  open('/programs/9')
  expect(await screen.findByRole('heading', { name: '찾을 수 없는 화면이에요' })).toBeTruthy()
})

// 대표가 아닌 주소의 기록 하나만 바꿔 써서 뒤로 가면 들어오기 전 화면(/me)이다(shell 4-3절).
// 바꿔 쓴 주소에서 다시 받지 않는다(받으면 그동안 불러오는 중으로 깜빡인다).
test.each([
  ['앱을 열 때', true],
  ['앱 안에서 옮겨 올 때', false],
])('받은 식별자가 주소와 다르면(대표가 아닌 공지) 그 주소만 대표의 식별자로 바꿔 쓴다(%s)', async (_, first) => {
  const calls = serve({ '/me': { body: student }, '/programs/41231': { body: program } })
  const router = createMemoryRouter(routes, {
    initialEntries: first ? ['/me', '/programs/41231'] : ['/me'],
    initialIndex: first ? 1 : 0,
  })
  render(<App router={router} />)
  if (!first) {
    await screen.findByRole('heading', { name: '마이페이지' })
    await act(() => router.navigate('/programs/41231'))
  }
  await title()
  await waitFor(() => expect(router.state.location.pathname).toBe('/programs/41230'))
  expect(router.state.historyAction).toBe('REPLACE')
  expect(screen.getByRole('heading', { level: 1, name: program.title })).toBeTruthy()
  expect(calls.filter((p) => p.startsWith('/programs'))).toEqual(['/programs/41231'])
  await act(() => router.navigate(-1))
  expect(await screen.findByRole('heading', { name: '마이페이지' })).toBeTruthy()
})

test.each(['abc', '12a', '..%2Fme'])('주소의 식별자가 숫자가 아니면(%s) 부르지 않고 찾을 수 없는 화면이다', async (id) => {
  const calls = serve({ '/me': { body: student } })
  open(`/programs/${id}`)
  expect(await screen.findByRole('heading', { name: '찾을 수 없는 화면이에요' })).toBeTruthy()
  // 달력 점(/me/plans)은 화면 틀이 따로 묻는다. 이 화면에서는 묻지 않아야 하지만 화면 틀이 알아보지 못한다(front.md F8 남은 것).
  expect(calls.filter((p) => p !== '/me/plans')).toEqual(['/me'])
})

test('받지 못하면(500) 그 자리에 안내와 다시 시도다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { status: 500, body: {} } })
  open('/programs/41230')
  expect(await screen.findByText('프로그램을 불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '다시 시도' })).toBeTruthy()
})
