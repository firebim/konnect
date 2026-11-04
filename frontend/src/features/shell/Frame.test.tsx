import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createBrowserRouter, type DataRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import experienceEmpty from '../../mocks/experience-empty.json'
import alumni from '../../mocks/profile-alumni.json'
import notices from '../../mocks/notices.json'
import plans from '../../mocks/plans.json'
import program from '../../mocks/program.json'
import share from '../../mocks/share.json'
import student from '../../mocks/profile.json'

// 아래 메뉴·사이드 메뉴, 위쪽 줄, 뒤로 가기(front.md F8, shell 3-1절, 4-3절). 기록을 보려고 jsdom의 브라우저 기록을 쓴다.
// React Router가 history.state에 두는 idx가 0이면 앱이 쌓은 첫 기록이다.
let router: DataRouter | undefined

// 가짜 서버. 홈 목록(GET /api/programs)은 programs()가 주는 값이고, 상세(/programs/1)는 가짜 프로그램, 달력은 가짜 일정이다. 부른 경로는 돌려준 배열에 남는다.
function serve(me: unknown, programs: () => Promise<unknown> = async () => notices) {
  const calls: string[] = []
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = /\/api(\/[^?]*)/.exec(input)?.[1] ?? input
      calls.push(path)
      if (path === '/me') return json(me)
      if (path === '/programs') return json(await programs())
      if (path === '/programs/1') return json({ ...program, id: 1 })
      // 상세는 참여 경험도 함께 받는다(front.md F47). 리뷰가 없는 값이다.
      if (path === '/programs/1/experience') return json(experienceEmpty)
      if (path === '/me/plans') return json(plans)
      if (path === '/share') return json(share)
      return json({}, 404)
    }),
  )
  return calls
}

// 시험이 끝낼 때까지 기다리게 한 홈 목록
function later() {
  let resolve!: (v: unknown) => void
  const promise = new Promise((res) => (resolve = res))
  return { get: () => promise, resolve }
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
// 켜진 메뉴의 이름과 aria-current
const current = () =>
  menu()
    .getAllByRole('button')
    .filter((b) => b.hasAttribute('aria-current'))
    .map((b) => [b.textContent, b.getAttribute('aria-current')])

// 폭 1024px 이상(사이드 메뉴). jsdom에는 matchMedia가 없어 다른 시험은 폰 폭이다. 돌려준 함수로 창 폭을 바꾼다.
function wide(on = true) {
  const listeners = new Set<() => void>()
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: q === '(min-width: 1024px)' && on,
    addEventListener: (_: string, f: () => void) => listeners.add(f),
    removeEventListener: (_: string, f: () => void) => listeners.delete(f),
  }))
  return (next: boolean) => {
    on = next
    for (const f of listeners) f()
  }
}

beforeEach(() => {
  vi.stubGlobal('scrollTo', vi.fn())
  // 가짜 일정에 오늘·내일 할 일이 없는 날이라 달력 점이 꺼져 메뉴 이름이 'Calendar' 그대로다.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})

afterEach(() => {
  router?.dispose()
  router = undefined
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

test('재학생 아래 메뉴는 Home·Chat·Calendar·Contact이고 지금 화면의 메뉴가 켜진다', async () => {
  serve(student)
  open('/')
  await home()
  const buttons = menu().getAllByRole('button')
  expect(buttons.map((b) => b.textContent)).toEqual(['Home', 'Chat', 'Calendar', 'Contact'])
  expect(buttons.map((b) => b.getAttribute('aria-current'))).toEqual(['page', null, null, null])
})

test('졸업생 Board 위쪽 줄은 왼쪽에 로고를 두고, Board 제목은 화면 읽기 프로그램만 읽는다', async () => {
  serve(alumni)
  open('/board')
  const title = await heading('Board')
  expect(title.classList.contains('sr-only')).toBe(true)
  expect(screen.getByRole('banner').querySelector('.wordmark')).not.toBeNull()
})

test('졸업생 Request(경험 나누기) 위쪽 줄은 로고 없이 이름 Request가 보인다', async () => {
  serve(alumni)
  open('/share')
  const title = await heading('Request')
  expect(title.classList.contains('sr-only')).toBe(false)
  expect(screen.getByRole('banner').querySelector('.wordmark')).toBeNull()
})

test('마이페이지의 위쪽 줄은 이름 MY PAGE를 왼쪽에 크게 두고, 다른 탭은 가운데에 둔다', async () => {
  serve(student)
  open('/me')
  const title = await heading('MY PAGE')
  expect(title.classList.contains('sr-only')).toBe(false)
  expect(screen.getByRole('banner').classList.contains('left-title')).toBe(true)
  await act(() => router!.navigate('/ranking'))
  await heading('Contact')
  expect(screen.getByRole('banner').classList.contains('left-title')).toBe(false)
})

test('다른 탭(Calendar)은 위쪽 줄에 로고 없이 이름이 보인다', async () => {
  serve(student)
  open('/calendar')
  const title = await heading('Calendar')
  expect(title.classList.contains('sr-only')).toBe(false)
  expect(screen.getByRole('banner').querySelector('.wordmark')).toBeNull()
})

test('졸업생 아래 메뉴는 Board·Request·Chat·Contact이고 Request가 경험 나누기다', async () => {
  serve(alumni)
  open('/share')
  await heading('Request')
  const buttons = menu().getAllByRole('button')
  expect(buttons.map((b) => b.textContent)).toEqual(['Board', 'Request', 'Chat', 'Contact'])
  expect(menu().getByRole('button', { name: 'Request' }).getAttribute('aria-current')).toBe('page')
  await userEvent.click(menu().getByRole('button', { name: 'Board' }))
  expect(await heading('Board')).toBeTruthy()
  expect(where()).toBe('/board')
})

// Request 아이콘(시안 v2 MENU_IC.senior): 편지 한 장이 꽂힌 요청함. 편지는 늘 선이고 함은 지금 화면일 때만 채운다.
test('졸업생 Request 메뉴 아이콘은 요청함이고 지금 화면일 때만 함을 채운다', async () => {
  serve(alumni)
  open('/share')
  await heading('Request')
  const box = () => menu().getByRole('button', { name: 'Request' }).querySelectorAll('svg > *')
  expect([...box()].map((e) => e.tagName)).toEqual(['rect', 'path', 'path'])
  expect(box()[0].getAttribute('fill')).toBe('var(--surface)')
  expect(box()[2].getAttribute('fill')).toBe('currentColor')
  await userEvent.click(menu().getByRole('button', { name: 'Board' }))
  await heading('Board')
  expect(box()[2].getAttribute('fill')).toBe('var(--surface)')
})

// 피드백·문의 버튼(front.md F81). 재학생 Home과 졸업생 Board 탭에만 있다. 졸업생 Board 주소는 F69가 메뉴에 더한다.
const feedback = () => screen.queryByRole('button', { name: '피드백·문의 보내기' })

test('피드백·문의 버튼은 재학생 Home에만 있고 다른 탭·화면에는 없다', async () => {
  serve(student)
  open('/')
  await home()
  expect(feedback()).not.toBeNull()
  await userEvent.click(menu().getByRole('button', { name: 'Calendar' }))
  await heading('Calendar')
  expect(feedback()).toBeNull()
  await act(() => router!.navigate('/programs/1'))
  await screen.findByRole('button', { name: '뒤로' })
  expect(feedback()).toBeNull()
})

test('졸업생 경험 나누기(/share)에는 피드백·문의 버튼이 없다', async () => {
  serve(alumni)
  open('/share')
  await heading('Request')
  expect(feedback()).toBeNull()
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
  await heading(program.title)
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
  await userEvent.click(menu().getByRole('button', { name: 'Contact' }))
  expect(await heading('Contact')).toBeTruthy()
  expect(where()).toBe('/ranking')
  expect(idx()).toBe(0)
})

test.each([
  ['재학생', student, '/'],
  ['졸업생', alumni, '/board'],
])('%s이 상세 주소로 바로 열고 뒤로면 첫 탭이다', async (_, me, first) => {
  serve(me)
  open('/programs/1')
  await heading(program.title)
  await click('뒤로')
  await screen.findByRole('navigation', { name: '메뉴' })
  expect(where()).toBe(first)
  expect(idx()).toBe(0)
})

test('졸업생이 위쪽 마이페이지 아이콘을 누르면 /me이고, 기록을 비우며 켜진 메뉴가 없다', async () => {
  serve(alumni)
  open('/share')
  await heading('Request')
  await act(() => router!.navigate('/programs/1'))
  await heading(program.title)
  await act(() => router!.navigate('/ranking'))
  await click('마이페이지')
  expect(await heading('MY PAGE')).toBeTruthy()
  expect(where()).toBe('/me')
  expect(idx()).toBe(0)
  expect(menu().getAllByRole('button').map((b) => b.getAttribute('aria-current'))).toEqual([null, null, null, null])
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

test('메뉴로 첫 기록에 돌아가는 동안 그 주소의 데이터를 받지 않는다', async () => {
  const calls = serve(student)
  open('/')
  await home()
  await act(() => router!.navigate('/programs/1'))
  await act(() => router!.navigate('/calendar'))
  await heading('Calendar')
  await userEvent.click(menu().getByRole('button', { name: 'Contact' }))
  expect(await heading('Contact')).toBeTruthy()
  expect(calls.filter((p) => p === '/programs')).toHaveLength(1)
})

test('메뉴로 첫 기록에 돌아가는 동안 그 화면을 그리지 않는다', async () => {
  const list = later()
  serve(student, list.get)
  open('/calendar')
  await heading('Calendar')
  await act(() => router!.navigate('/programs/1'))
  await act(() => router!.navigate('/ranking'))
  await heading('Contact')
  await userEvent.click(menu().getByRole('button', { name: 'Home' }))
  await waitFor(() => expect(idx()).toBe(0))
  await act(() => new Promise((r) => setTimeout(r, 50)))
  // 홈 목록을 받는 동안 떠나는 화면(랭킹)이 그대로이고 첫 기록(달력)으로 옮겨 그리지 않는다.
  expect(where()).toBe('/ranking')
  expect(screen.queryByRole('heading', { name: 'Calendar' })).toBeNull()
  await act(async () => list.resolve(notices))
  expect(await home()).toBeTruthy()
  expect(where()).toBe('/')
})

test('메뉴를 빨리 두 번 눌러도 한 번만 옮기고, 그 뒤 브라우저 뒤로가 바르다', async () => {
  serve(student)
  open('/')
  await home()
  await act(() => router!.navigate('/programs/1'))
  await act(() => router!.navigate('/calendar'))
  await heading('Calendar')
  menu().getByRole('button', { name: 'Contact' }).click()
  menu().getByRole('button', { name: 'Chat' }).click()
  expect(await heading('Contact')).toBeTruthy()
  expect(idx()).toBe(0)
  await act(() => router!.navigate('/programs/1'))
  await heading(program.title)
  await act(() => router!.navigate(-1))
  expect(await heading('Contact')).toBeTruthy()
  expect(where()).toBe('/ranking')
})

test('옮기는 데 0.3초가 넘으면 위쪽 줄까지 불러오는 중으로 바꾸고 아래 메뉴는 둔다', async () => {
  const list = later()
  serve(student, list.get)
  open('/calendar')
  await heading('Calendar')
  act(() => void router!.navigate('/'))
  expect(await screen.findByText('불러오는 중이에요')).toBeTruthy()
  expect(screen.queryByRole('banner')).toBeNull()
  expect(screen.getByRole('navigation', { name: '메뉴' })).toBeTruthy()
  await act(async () => list.resolve(notices))
  expect(await home()).toBeTruthy()
})

test('주소 끝에 /가 붙어도 지금 메뉴를 다시 누르면 주소를 그대로 두고 맨 위로 올린다', async () => {
  serve(student)
  open('/calendar/')
  await heading('Calendar')
  await userEvent.click(menu().getByRole('button', { name: 'Calendar' }))
  expect(window.scrollTo).toHaveBeenCalledWith(0, 0)
  expect(where()).toBe('/calendar/')
})

// 사이드 메뉴 시험은 홈에서 시작하지 않는다. 홈을 떠날 때 맞춤 추천의 타이머가 한 번 더 돌아 가끔 처리되지 않은 오류가 난다
// (Recommend.tsx의 tick, F8 ② 리뷰 낮음).
test('폭 1024px 이상에서는 아래 메뉴 대신 사이드 메뉴가 메뉴가 아닌 화면에도 있고, 창 폭이 바뀌면 바꿔 그린다', async () => {
  const resize = wide(false)
  serve(student)
  open('/calendar')
  await heading('Calendar')
  expect(screen.queryByRole('complementary')).toBeNull()
  act(() => resize(true))
  // 창 폭 구독은 useEffect라 느린 CI에서는 늦게 붙는다. 붙은 뒤 바뀐 폭을 다시 읽어 그린다.
  expect(within(await screen.findByRole('complementary')).getByRole('navigation', { name: '메뉴' })).toBeTruthy()
  expect(screen.getAllByRole('navigation')).toHaveLength(1)
  await act(() => router!.navigate('/programs/1'))
  await heading(program.title)
  expect(screen.getAllByRole('navigation')).toHaveLength(1)
})

// 달력 점(front.md F22 ②)은 사이드 메뉴에도 단다(시안 konnect_ui.html:2070). 가짜 일정의 10/30 할 일이 남아 10/29에는 켜진다.
test('사이드 메뉴에도 달력 점이 붙어 메뉴가 아닌 화면에서도 보인다', async () => {
  vi.setSystemTime(new Date('2026-10-29T12:00:00+09:00'))
  wide()
  serve(student)
  open('/programs/1')
  await heading(program.title)
  expect(await menu().findByRole('button', { name: 'Calendar (오늘·내일 할 일 있음)' })).toBeTruthy()
})

test('사이드 메뉴로 상세 → 달력 메뉴면 지나온 기록을 비워 브라우저 뒤로 상세로 가지 않는다', async () => {
  wide()
  serve(student)
  open('/ranking')
  await heading('Contact')
  await act(() => router!.navigate('/programs/1'))
  await heading(program.title)
  await userEvent.click(menu().getByRole('button', { name: 'Calendar' }))
  expect(await heading('Calendar')).toBeTruthy()
  expect(idx()).toBe(0)
})

test('사이드 메뉴의 지금 위치는 메뉴가 아닌 화면이면 마지막으로 연 상위 화면이고, 연 적이 없으면 돌아갈 메뉴다', async () => {
  wide()
  serve(student)
  open('/programs/1')
  await heading(program.title)
  expect(current()).toEqual([['Home', 'true']])
  await userEvent.click(menu().getByRole('button', { name: 'Contact' }))
  await heading('Contact')
  expect(current()).toEqual([['Contact', 'page']])
  await act(() => router!.navigate('/programs/1'))
  await heading(program.title)
  expect(current()).toEqual([['Contact', 'true']])
  await click('뒤로')
  await heading('Contact')
  await click('마이페이지')
  await heading('MY PAGE')
  await click('알림')
  await heading('알림')
  // 마이페이지는 메뉴에 없어 켜진 줄이 없다.
  expect(current()).toEqual([])
})

test('주소가 바뀔 때만 새 화면을 들어오는 움직임으로 그리고, 같은 주소에 기록을 쌓는 창에서는 그대로 둔다', async () => {
  serve(student)
  open('/ranking')
  await heading('Contact')
  await act(() => router!.navigate('/calendar'))
  await heading('Calendar')
  const shown = document.getElementById('screen')!.parentElement
  expect(shown?.classList.contains('enter')).toBe(true)
  await act(() => router!.navigate('/calendar', { state: { sheets: [] } }))
  expect(document.getElementById('screen')!.parentElement).toBe(shown)
})

test('찾을 수 없는 화면의 홈으로도 지나온 기록을 비운다', async () => {
  serve(student)
  open('/')
  await home()
  await act(() => router!.navigate('/nope'))
  await click('홈으로')
  expect(await home()).toBeTruthy()
  expect(idx()).toBe(0)
})
