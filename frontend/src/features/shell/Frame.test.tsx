import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createBrowserRouter, type DataRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import alumni from '../../mocks/profile-alumni.json'
import notices from '../../mocks/notices.json'
import student from '../../mocks/profile.json'

// 아래 메뉴, 위쪽 줄, 뒤로 가기(front.md F8 ①, shell 3-1절, 4-3절). 기록을 보려고 jsdom의 브라우저 기록을 쓴다.
// React Router가 history.state에 두는 idx가 0이면 앱이 쌓은 첫 기록이다.
let router: DataRouter | undefined

function serve(me: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = /\/api(\/[^?]*)/.exec(input)?.[1]
      const body = path === '/me' ? me : path === '/programs' ? notices : {}
      return new Response(JSON.stringify(body), { status: body === me || body === notices ? 200 : 404 })
    }),
  )
}

function open(path: string) {
  window.history.replaceState(null, '', path)
  router = createBrowserRouter(routes)
  render(<App router={router} />)
  return router
}

const idx = () => (window.history.state as { idx: number }).idx
const where = () => router!.state.location.pathname
const heading = (name: string) => screen.findByRole('heading', { name })
const home = () => screen.findByText(notices.items[0].title)
const menu = () => within(screen.getByRole('navigation', { name: '메뉴' }))
const click = (name: string) => userEvent.click(screen.getByRole('button', { name }))

beforeEach(() => {
  vi.stubGlobal('scrollTo', vi.fn())
})

afterEach(() => {
  router?.dispose()
  router = undefined
  vi.unstubAllGlobals()
})

test('재학생 아래 메뉴는 Home·Chat·Calendar·Ranking이고 지금 화면의 메뉴가 켜진다', async () => {
  serve(student)
  open('/')
  await home()
  const buttons = menu().getAllByRole('button')
  expect(buttons.map((b) => b.textContent)).toEqual(['Home', 'Chat', 'Calendar', 'Ranking'])
  expect(buttons.map((b) => b.getAttribute('aria-current'))).toEqual(['page', null, null, null])
})

test('졸업생 아래 메뉴는 Home·Chat·Ranking이고 Home이 경험 나누기다', async () => {
  serve(alumni)
  open('/share')
  await heading('경험 나누기')
  const buttons = menu().getAllByRole('button')
  expect(buttons.map((b) => b.textContent)).toEqual(['Home', 'Chat', 'Ranking'])
  expect(menu().getByRole('button', { name: 'Home' }).getAttribute('aria-current')).toBe('page')
})

test('홈 위쪽 줄은 로고, 다른 탭 화면은 이름이고 둘 다 종과 마이페이지 아이콘이 있다', async () => {
  serve(student)
  open('/')
  expect(await heading('Konnect')).toBeTruthy()
  expect(screen.getByRole('button', { name: '알림' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '마이페이지' })).toBeTruthy()
  await userEvent.click(menu().getByRole('button', { name: 'Calendar' }))
  expect(await heading('Calendar')).toBeTruthy()
  expect(screen.getByRole('button', { name: '마이페이지' })).toBeTruthy()
})

test('홈 → 상세 → 뒤로면 홈이다', async () => {
  serve(student)
  open('/')
  await home()
  await act(() => router!.navigate('/programs/1'))
  await heading('프로그램 상세')
  expect(screen.queryByRole('navigation', { name: '메뉴' })).toBeNull()
  await click('뒤로')
  expect(await home()).toBeTruthy()
  expect(idx()).toBe(0)
})

// 폰 폭의 상세에는 아래 메뉴가 없어, 상세 안의 링크로 달력에 간(기록을 쌓은) 뒤 메뉴를 누른다.
test('홈 → 상세 → 달력 → 메뉴면 지나온 기록을 비워 브라우저 뒤로 상세로 가지 않는다', async () => {
  serve(student)
  open('/')
  await home()
  await act(() => router!.navigate('/programs/1'))
  await act(() => router!.navigate('/calendar'))
  await heading('Calendar')
  expect(idx()).toBe(2)
  await userEvent.click(menu().getByRole('button', { name: 'Ranking' }))
  expect(await heading('Ranking')).toBeTruthy()
  expect(where()).toBe('/ranking')
  expect(idx()).toBe(0)
})

test.each([
  ['재학생', student, '/'],
  ['졸업생', alumni, '/share'],
])('%s이 상세 주소로 바로 열고 뒤로면 첫 탭이다', async (_, me, first) => {
  serve(me)
  open('/programs/1')
  await heading('프로그램 상세')
  await click('뒤로')
  await screen.findByRole('navigation', { name: '메뉴' })
  expect(where()).toBe(first)
  expect(idx()).toBe(0)
})

test('졸업생이 위쪽 마이페이지 아이콘을 누르면 /me이고, 기록을 비우며 켜진 메뉴가 없다', async () => {
  serve(alumni)
  open('/share')
  await heading('경험 나누기')
  await act(() => router!.navigate('/programs/1'))
  await heading('프로그램 상세')
  await act(() => router!.navigate('/ranking'))
  await click('마이페이지')
  expect(await heading('MY PAGE')).toBeTruthy()
  expect(where()).toBe('/me')
  expect(idx()).toBe(0)
  expect(menu().getAllByRole('button').map((b) => b.getAttribute('aria-current'))).toEqual([null, null, null])
})

test('종은 알림함을 기록에 쌓고 뒤로면 돌아온다', async () => {
  serve(student)
  open('/')
  await home()
  await click('알림')
  expect(await heading('알림')).toBeTruthy()
  expect(idx()).toBe(1)
  await click('뒤로')
  expect(await home()).toBeTruthy()
})

test('재학생의 경험 나누기는 메뉴가 아닌 화면이고 바로 열어 뒤로면 마이페이지다', async () => {
  serve(student)
  open('/share')
  await screen.findAllByRole('heading', { name: '경험 나누기' })
  expect(screen.queryByRole('navigation', { name: '메뉴' })).toBeNull()
  await click('뒤로')
  expect(await heading('MY PAGE')).toBeTruthy()
})

test('지금 화면의 메뉴를 다시 누르면 기록을 그대로 두고 맨 위로 올린다', async () => {
  serve(student)
  open('/')
  await home()
  await act(() => router!.navigate('/calendar'))
  await heading('Calendar')
  vi.mocked(window.scrollTo).mockClear()
  await userEvent.click(menu().getByRole('button', { name: 'Calendar' }))
  expect(window.scrollTo).toHaveBeenCalledWith(0, 0)
  expect(idx()).toBe(1)
})

test('처음 절차와 찾을 수 없는 화면에는 메뉴와 위쪽 줄이 없다', async () => {
  serve(student)
  open('/nope')
  await heading('찾을 수 없는 화면이에요')
  expect(screen.queryByRole('navigation')).toBeNull()
  expect(screen.queryByRole('banner')).toBeNull()
})
