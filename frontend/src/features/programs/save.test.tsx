import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import experienceEmpty from '../../mocks/experience-empty.json'
import notices from '../../mocks/notices.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import programAlumni from '../../mocks/program-alumni.json'
import program from '../../mocks/program.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { resetHomeView } from './Home.tsx'

// 별로 담기(front.md F17 ①, programs 3-7절). 앱의 주소 표로 연다. 오늘은 한국 날짜 2026-10-19다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-19T12:00:00+09:00'))
  resetHomeView()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }
type Reply = Answer | ((body: Record<string, unknown>) => Answer | Promise<Answer>)

// 가짜 서버. '방법 경로'마다 줄 응답이고 없으면 404다. 보낸 요청은 '방법 경로 본문'으로 calls에 남는다.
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

const HOME = { 'GET /me': { body: student }, 'GET /programs': { body: notices } }

function open(path: string) {
  render(<App router={createMemoryRouter(routes, { initialEntries: [path] })} />)
}

const star = (name: string) => screen.getByRole('button', { name })
const savedTab = () => screen.getByRole('tab', { name: /^관심/ })
const toastText = () => document.querySelector('.toast')?.textContent

test('목록 카드의 별을 누르면 별·관심 탭 건수를 먼저 바꾸고 PUT …/save {"notify":true}를 보내며 "찜하고 달력에 추가했어요"다', async () => {
  const calls = serve({ ...HOME, 'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } } })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  expect(star('학과 학습 도우미 모집 담기 해제').getAttribute('aria-pressed')).toBe('true')
  expect(savedTab().textContent).toBe('관심 3')
  expect(toastText()).toBe('찜하고 달력에 추가했어요')
  await waitFor(() => expect(calls).toContain(`PUT /programs/41502/save {"me_id":${student.id},"notify":true}`))
})

test('마이페이지 마감 알림이 꺼져 있으면 담을 때 안내와 켜기가 붙고, 켜기는 PATCH /api/me 뒤 "마감 알림을 켰어요"이며 그 뒤로는 붙지 않는다', async () => {
  const me = { ...student, notify_deadline: false }
  let answered = 0
  const calls = serve({
    // 내 정보를 늦게 받아도 시험이 흔들리지 않는지 보려고 150ms 늦춘다. 응답이 나간 뒤 받았다는 표시를 남긴다.
    'GET /me': async () => {
      await new Promise((r) => setTimeout(r, 150))
      answered++
      return { body: me }
    },
    'GET /programs': { body: notices },
    'PATCH /me': (b) => {
      Object.assign(me, b)
      return { body: me }
    },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
    'PUT /programs/41561/save': { body: { saved: true, notify: true, saved_count: 2 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  expect(toastText()).toBe('찜하고 달력에 추가했어요 · 마이페이지에서 마감 알림을 켜야 받아요 · 켜기')
  await userEvent.click(screen.getByRole('button', { name: '켜기' }))
  await waitFor(() => expect(toastText()).toBe('마감 알림을 켰어요'))
  expect(calls).toContain(`PATCH /me {"me_id":${student.id},"notify_deadline":true}`)
  // 내 정보를 다시 받아도 담은 별은 그대로다.
  // 요청이 나간 것(calls)이 아니라 응답이 돌아온 것을 기다린 뒤, 화면이 새 내 정보를 반영할 틈을 한 번 준다.
  await waitFor(() => expect(answered).toBe(2))
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0))
  })
  expect(star('학과 학습 도우미 모집 담기 해제')).toBeTruthy()
  await userEvent.click(star('전공 학술제 발표팀 모집 관심 프로그램에 담기'))
  expect(toastText()).toBe('찜하고 달력에 추가했어요')
})

test('담은 별을 누르면 DELETE와 "찜을 해제하고 달력에서 뺐어요 · 되돌리기"이고, 되돌리기는 해제 전 알림 값으로 다시 담는다', async () => {
  const calls = serve({
    ...HOME,
    'DELETE /programs/41290/save': { body: { saved: false, notify: null, saved_count: 24 } },
    'PUT /programs/41290/save': (b) => ({ body: { saved: true, notify: b.notify, saved_count: 25 } }),
  })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2학기 교환학생 추가 선발 담기 해제'))
  // 관심 탭에서 빠진 카드의 별에 있던 초점은 남은 별로 옮긴다.
  expect(screen.queryByRole('button', { name: /^2학기 교환학생 추가 선발 / })).toBeNull()
  expect(document.activeElement).toBe(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제'))
  expect(savedTab().textContent).toBe('관심 1')
  expect(toastText()).toBe('찜을 해제하고 달력에서 뺐어요 · 되돌리기')
  await waitFor(() => expect(calls).toContain('DELETE /programs/41290/save'))
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(star('2학기 교환학생 추가 선발 담기 해제')).toBeTruthy()
  await waitFor(() => expect(calls).toContain(`PUT /programs/41290/save {"me_id":${student.id},"notify":false}`))
})

test('저장에 실패하면 별·담은 인원·관심 탭 건수를 되돌리고 "저장하지 못했어요. 다시 시도해 주세요"다', async () => {
  let fail = () => {}
  serve({
    ...HOME,
    'DELETE /programs/41230/save': () => new Promise<Answer>((r) => (fail = () => r({ status: 500, body: {} }))),
  })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제'))
  expect(savedTab().textContent).toBe('관심 1')
  await act(async () => fail())
  await waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제').getAttribute('aria-pressed')).toBe('true')
  expect(savedTab().textContent).toBe('관심 2')
  expect(screen.getAllByRole('img', { name: /담은 인원 14명$/ })).toHaveLength(1)
})

test('맞춤 추천 카드의 별도 목록의 별과 같게 담고, 담은 프로그램은 추천에서 빠지며 초점은 첫 장의 별로 간다', async () => {
  const done = { body: { saved: true, notify: true, saved_count: 7 } }
  const calls = serve({ ...HOME, 'PUT /programs/41520/save': done, 'PUT /programs/41533/save': done, 'PUT /programs/41547/save': done })
  open('/')
  const rec = await screen.findByRole('region', { name: '맞춤 추천' })
  const stars = () => within(rec).getAllByRole('button', { name: / 관심 프로그램에 담기$/ })
  // 둘째 장의 별. 추천이 바뀌면 첫 장부터 보이므로(DIFF-279) 초점도 첫 장으로 간다.
  const title = stars()[1].getAttribute('aria-label')!.replace(' 관심 프로그램에 담기', '')
  const id = notices.items.find((p) => p.title === title)!.id
  await userEvent.click(stars()[1])
  expect(within(rec).queryByRole('link', { name: new RegExp(title) })).toBeNull()
  expect(document.activeElement).toBe(stars()[0])
  expect(toastText()).toBe('찜하고 달력에 추가했어요')
  await waitFor(() => expect(calls).toContain(`PUT /programs/${id}/save {"me_id":${student.id},"notify":true}`))
})

test('맞춤 추천의 마지막 장을 담아 추천 칸이 없어지면 초점은 고른 탭으로 간다', async () => {
  const done = { body: { saved: true, notify: true, saved_count: 7 } }
  serve({ ...HOME, 'PUT /programs/41520/save': done, 'PUT /programs/41533/save': done, 'PUT /programs/41547/save': done })
  open('/')
  const rec = await screen.findByRole('region', { name: '맞춤 추천' })
  for (let n = 0; n < 3; n++) await userEvent.click(within(rec).getAllByRole('button', { name: / 관심 프로그램에 담기$/ })[0])
  expect(screen.queryByRole('region', { name: '맞춤 추천' })).toBeNull()
  expect(document.activeElement).toBe(screen.getByRole('tab', { name: /^전체/ }))
})

test('관심 탭의 마지막 카드를 해제하면 초점은 빈 안내로 간다', async () => {
  serve({
    ...HOME,
    'DELETE /programs/41230/save': { body: { saved: false, notify: null, saved_count: 13 } },
    'DELETE /programs/41290/save': { body: { saved: false, notify: null, saved_count: 24 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2학기 교환학생 추가 선발 담기 해제'))
  await userEvent.click(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제'))
  expect(document.activeElement).toBe(document.querySelector('.list-empty'))
  expect(document.activeElement?.textContent).toContain('담은 프로그램이 없어요')
})

test('같은 별을 빨리 두 번 누르면 요청을 누른 차례대로 하나씩 보내고, 둘 다 실패하면 처음 값으로 되돌린다', async () => {
  const fails: (() => void)[] = []
  const later = () => new Promise<Answer>((r) => fails.push(() => r({ status: 500, body: {} })))
  const calls = serve({ ...HOME, 'DELETE /programs/41230/save': later, 'PUT /programs/41230/save': later })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제' }))
  await userEvent.click(star('2026학년도 2학기 교내 근로장학생 추가 모집 관심 프로그램에 담기'))
  expect(calls.filter((c) => c.includes('/programs/41230/save'))).toEqual(['DELETE /programs/41230/save'])
  // 앞 요청이 실패해도 뒤에 누른 것이 화면을 정하므로 그대로이고 토스트도 바꾸지 않는다.
  await act(async () => fails[0]())
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/save {"me_id":${student.id},"notify":true}`))
  expect(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제')).toBeTruthy()
  expect(toastText()).toBe('찜하고 달력에 추가했어요')
  await act(async () => fails[1]())
  await waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(star('2026학년도 2학기 교내 근로장학생 추가 모집 담기 해제').getAttribute('aria-pressed')).toBe('true')
})

test('저장에 성공하면 담은 인원을 응답의 saved_count로 바꾼다', async () => {
  serve({
    ...HOME,
    'DELETE /programs/41290/save': { body: { saved: false, notify: null, saved_count: 20 } },
    'PUT /programs/41290/save': { body: { saved: true, notify: false, saved_count: 31 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2학기 교환학생 추가 선발 담기 해제'))
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(await screen.findByRole('img', { name: /담은 인원 31명$/ })).toBeTruthy()
})

test('졸업생 전용 막힘(403 students_only)이면 되돌리고 토스트는 바꾸지 않는다', async () => {
  serve({ ...HOME, 'PUT /programs/41502/save': { status: 403, body: { detail: { code: 'students_only' } } } })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await waitFor(() => expect(star('학과 학습 도우미 모집 관심 프로그램에 담기').getAttribute('aria-pressed')).toBe('false'))
  expect(toastText()).toBe('찜하고 달력에 추가했어요')
})

test('켜기가 실패하면 "저장하지 못했어요. 다시 시도해 주세요"다', async () => {
  serve({
    'GET /me': { body: { ...student, notify_deadline: false } },
    'GET /programs': { body: notices },
    'PATCH /me': { status: 500, body: {} },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await userEvent.click(screen.getByRole('button', { name: '켜기' }))
  await waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
})

test('켜기가 다른 계정으로 바뀌었다는 409로 거절되면 그 토스트다', async () => {
  serve({
    'GET /me': { body: { ...student, notify_deadline: false } },
    'GET /programs': { body: notices },
    'PATCH /me': { status: 409, body: { detail: { code: 'account_changed' } } },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await userEvent.click(screen.getByRole('button', { name: '켜기' }))
  await waitFor(() => expect(toastText()).toBe('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요'))
})

test('대신 지원 카드의 별도 목록의 별과 같게 담는다', async () => {
  const calls = serve({
    'GET /me': { body: student },
    'GET /programs/41230': { body: program },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
  })
  open('/programs/41230')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  expect(star('학과 학습 도우미 모집 담기 해제').getAttribute('aria-pressed')).toBe('true')
  expect(toastText()).toBe('찜하고 달력에 추가했어요')
  await waitFor(() => expect(calls).toContain(`PUT /programs/41502/save {"me_id":${student.id},"notify":true}`))
})

// 상세 아래 버튼 줄(front.md F17 ②, programs 3-5·3-7절). 왼쪽 버튼은 목록의 별과 똑같이 담고 해제한다(빈 별 '찜하고 달력에 추가하기' ↔ 채운 별 '찜함 · 달력에 추가됨').
// 가짜 상세는 담았고 알림이 켜져 있으며 14명이 담았다.
const DETAIL = { 'GET /me': { body: student }, 'GET /programs/41230': { body: program } }
const unsaved = { ...program, saved: false, notify: null, saved_count: 13 }
const saveButton = (name: string) => screen.findByRole('button', { name })
// 별 그림: 채운 별은 fill이 currentColor, 빈 별은 none이다(NoticeCard의 STAR·STAR_LINE).
const fill = (button: HTMLElement) => button.querySelector('svg')?.getAttribute('fill')

test('찜한 상세의 채운 별 "찜함 · 달력에 추가됨"을 누르면 목록의 별처럼 DELETE로 해제하고 "찜을 해제하고 달력에서 뺐어요 · 되돌리기"다', async () => {
  const calls = serve({
    ...DETAIL,
    'DELETE /programs/41230/save': { body: { saved: false, notify: null, saved_count: 13 } },
    'PUT /programs/41230/save': { body: { saved: true, notify: true, saved_count: 14 } },
  })
  open('/programs/41230')
  const on = await saveButton('찜함 · 달력에 추가됨')
  expect([on.getAttribute('aria-pressed'), fill(on)]).toEqual(['true', 'currentColor'])
  await userEvent.click(on)
  const off = screen.getByRole('button', { name: '찜하고 달력에 추가하기' })
  expect([off.getAttribute('aria-pressed'), fill(off)]).toEqual(['false', 'none'])
  expect(screen.getByText(/ · 13명이 찜함$/)).toBeTruthy()
  expect(toastText()).toBe('찜을 해제하고 달력에서 뺐어요 · 되돌리기')
  await waitFor(() => expect(calls).toContain('DELETE /programs/41230/save'))
  // 되돌리기는 해제 전의 알림 값으로 다시 담는다(목록의 별과 같다)
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(screen.getByRole('button', { name: '찜함 · 달력에 추가됨' })).toBeTruthy()
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/save {"me_id":${student.id},"notify":true}`))
})

test('담은 상세에서 "담음"으로 해제하면 준비할 것의 체크 상자와 완료 개수도 사라지고, 되돌리기로 다시 담으면 돌아온다', async () => {
  serve({
    ...DETAIL,
    'DELETE /programs/41230/save': { body: { saved: false, notify: null, saved_count: 13 } },
    'PUT /programs/41230/save': { body: { saved: true, notify: true, saved_count: 14 } },
  })
  open('/programs/41230')
  await userEvent.click(await saveButton('찜함 · 달력에 추가됨'))
  expect(screen.queryAllByRole('checkbox')).toHaveLength(0)
  expect(screen.queryByText(/개 중 \d+개 완료/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: '되돌리기' }))
  expect(screen.queryAllByRole('checkbox').length).toBeGreaterThan(0)
})

test('담지 않은 상세의 빈 별 "담기"를 누르면 PUT {"notify":true}로 담고, 마이페이지 마감 알림이 꺼져 있으면 안내와 켜기가 붙는다', async () => {
  const calls = serve({
    'GET /me': { body: { ...student, notify_deadline: false } },
    'GET /programs/41230': { body: unsaved },
    'PUT /programs/41230/save': { body: { saved: true, notify: true, saved_count: 14 } },
    'PATCH /me': { body: student },
  })
  open('/programs/41230')
  const off = await saveButton('찜하고 달력에 추가하기')
  expect([off.getAttribute('aria-pressed'), fill(off)]).toEqual(['false', 'none'])
  await userEvent.click(off)
  const on = screen.getByRole('button', { name: '찜함 · 달력에 추가됨' })
  expect([on.getAttribute('aria-pressed'), fill(on)]).toEqual(['true', 'currentColor'])
  expect(screen.getByText(/ · 14명이 찜함$/)).toBeTruthy()
  expect(toastText()).toBe('찜하고 달력에 추가했어요 · 마이페이지에서 마감 알림을 켜야 받아요 · 켜기')
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/save {"me_id":${student.id},"notify":true}`))
  await userEvent.click(screen.getByRole('button', { name: '켜기' }))
  await waitFor(() => expect(toastText()).toBe('마감 알림을 켰어요'))
  expect(calls).toContain(`PATCH /me {"me_id":${student.id},"notify_deadline":true}`)
})

test('담아 두었으면 알림을 끈 값이어도 채운 별 "담음"이다', async () => {
  serve({ ...DETAIL, 'GET /programs/41230': { body: { ...program, notify: false } } })
  open('/programs/41230')
  expect((await saveButton('찜함 · 달력에 추가됨')).getAttribute('aria-pressed')).toBe('true')
})

test('알림을 끈 채 담았던 상세를 해제하고 되돌리면 끈 값(notify:false)으로 다시 담는다', async () => {
  const calls = serve({
    ...DETAIL,
    'GET /programs/41230': { body: { ...program, notify: false } },
    'DELETE /programs/41230/save': { body: { saved: false, notify: null, saved_count: 13 } },
    'PUT /programs/41230/save': { body: { saved: true, notify: false, saved_count: 14 } },
  })
  open('/programs/41230')
  await userEvent.click(await saveButton('찜함 · 달력에 추가됨'))
  await userEvent.click(await screen.findByRole('button', { name: '되돌리기' }))
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/save {"me_id":${student.id},"notify":false}`))
})

test('상세에서 담기 저장에 실패하면 버튼·담은 인원을 되돌리고 "저장하지 못했어요. 다시 시도해 주세요"다', async () => {
  let fail = () => {}
  serve({
    'GET /me': { body: student },
    'GET /programs/41230': { body: unsaved },
    'PUT /programs/41230/save': () => new Promise<Answer>((r) => (fail = () => r({ status: 500, body: {} }))),
  })
  open('/programs/41230')
  await userEvent.click(await saveButton('찜하고 달력에 추가하기'))
  expect(screen.getByText(/ · 14명이 찜함$/)).toBeTruthy()
  await act(async () => fail())
  await waitFor(() => expect(toastText()).toBe('저장하지 못했어요. 다시 시도해 주세요'))
  expect(screen.getByRole('button', { name: '찜하고 달력에 추가하기' }).getAttribute('aria-pressed')).toBe('false')
  expect(screen.getByText(/ · 13명이 찜함$/)).toBeTruthy()
})

test('공지 보고 지원하기는 공지 원문을 새 탭으로 연다', async () => {
  serve(DETAIL)
  open('/programs/41230')
  const a = await screen.findByRole('link', { name: '공지 보고 지원하기' })
  expect([a.getAttribute('href'), a.getAttribute('target'), a.getAttribute('rel')]).toEqual([program.url, '_blank', 'noopener'])
})

test('이미 찜한 상세에서 공지 보고 지원하기를 눌러도 저장 요청과 토스트가 없다', async () => {
  const calls = serve(DETAIL)
  open('/programs/41230')
  const link = await screen.findByRole('link', { name: '공지 보고 지원하기' })
  await userEvent.click(link)
  expect(toastText()).not.toBe('지원하면서 찜하고 달력에 추가했어요')
  expect(calls.filter((c) => c.startsWith('PUT') || c.startsWith('DELETE'))).toEqual([])
})

test('아직 찜하지 않은 상세에서 공지 보고 지원하기를 누르면 알림을 켜고 찜해 "지원하면서 찜하고 달력에 추가했어요"다', async () => {
  const calls = serve({
    ...DETAIL,
    'GET /programs/41230': { body: unsaved },
    'PUT /programs/41230/save': { body: { saved: true, notify: true, saved_count: 14 } },
  })
  open('/programs/41230')
  await userEvent.click(await screen.findByRole('link', { name: '공지 보고 지원하기' }))
  expect(screen.getByRole('button', { name: '찜함 · 달력에 추가됨' }).getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByText(/ · 14명이 찜함$/)).toBeTruthy()
  expect(toastText()).toBe('지원하면서 찜하고 달력에 추가했어요')
  await waitFor(() => expect(calls).toContain(`PUT /programs/41230/save {"me_id":${student.id},"notify":true}`))
})

test.each([
  ['마감이 지났으면', student, { ...program, closed: true }],
  ['졸업생이면', alumni, programAlumni],
])('%s 상세 아래 버튼 줄이 없다', async (_, me, body) => {
  serve({ 'GET /me': { body: me }, 'GET /programs/41230': { body } })
  open('/programs/41230')
  await screen.findByRole('heading', { level: 1, name: program.title })
  expect(screen.queryByRole('button', { name: /^(찜하고 달력에 추가하기|찜함 · 달력에 추가됨)$/ })).toBeNull()
  expect(screen.queryByRole('link', { name: '공지 보고 지원하기' })).toBeNull()
})

// 담기·알림이 저장되면 shell이 달력 메뉴 점을 다시 센다(front.md F22 ② 남은 것, shell 4-6절). 화면 틀이 처음 한 번 받는다.
test.each([
  ['홈의 별', '/', HOME, '학과 학습 도우미 모집 관심 프로그램에 담기', 'PUT /programs/41502/save', { saved: true, notify: true, saved_count: 3 }],
  ['상세의 담기 버튼', '/programs/41230', DETAIL, '찜함 · 달력에 추가됨', 'DELETE /programs/41230/save', { saved: false, notify: null, saved_count: 13 }],
])('%s이 저장되면 달력 점을 다시 센다', async (_, path, answers, name, put, reply) => {
  const calls = serve({ ...answers, [put]: { body: reply } })
  open(path)
  const button = await screen.findByRole('button', { name })
  await waitFor(() => expect(calls.filter((c) => c === 'GET /me/plans')).toHaveLength(1))
  await userEvent.click(button)
  await waitFor(() => expect(calls.filter((c) => c === 'GET /me/plans')).toHaveLength(2))
})

// me_id(programs 6-4절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 담기가 새 계정에 닿지 않는다.
// 담기(PUT)는 본문에, 해제(DELETE)는 본문이 없어 쿼리에 싣는다.
test('담기 해제 DELETE는 본문이 없어 쿼리 me_id를 싣는다', async () => {
  serve({ ...HOME, 'DELETE /programs/41290/save': { body: { saved: false, notify: null, saved_count: 24 } } })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2학기 교환학생 추가 선발 담기 해제'))
  await waitFor(() => expect(vi.mocked(fetch).mock.calls.map(([url]) => String(url))).toContain(`/api/programs/41290/save?me_id=${student.id}`))
})

test('me_id는 화면이 붙을 때의 계정 번호다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 번호를 싣는다', async () => {
  let got = 0
  const calls = serve({
    'GET /me': () => ({ body: { ...student, notify_deadline: false, id: student.id + got++ } }),
    'GET /programs': { body: notices },
    'PATCH /me': { body: student },
    'PUT /programs/41502/save': { body: { saved: true, notify: true, saved_count: 3 } },
    'PUT /programs/41561/save': { body: { saved: true, notify: true, saved_count: 2 } },
  })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await userEvent.click(screen.getByRole('button', { name: '켜기' })) // PATCH 뒤 내 정보를 다시 받는다(번호가 바뀐다)
  await waitFor(() => expect(calls.filter((c) => c === 'GET /me')).toHaveLength(2))
  await userEvent.click(star('전공 학술제 발표팀 모집 관심 프로그램에 담기'))
  await waitFor(() => expect(calls).toContain(`PUT /programs/41561/save {"me_id":${student.id},"notify":true}`))
  // 마감 알림 '켜기'도 같은 번호다(내 정보를 다시 받은 뒤의 번호가 아니다).
  await userEvent.click(screen.getByRole('button', { name: '켜기' }))
  await waitFor(() => expect(calls.filter((c) => c.startsWith('PATCH /me'))).toHaveLength(2))
  expect(calls.filter((c) => c.startsWith('PATCH /me'))).toEqual(Array(2).fill(`PATCH /me {"me_id":${student.id},"notify_deadline":true}`))
})

test('담기가 409 account_changed면 별·관심 탭 건수를 되돌리고 "다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요"다', async () => {
  serve({ ...HOME, 'PUT /programs/41502/save': { status: 409, body: { detail: { code: 'account_changed' } } } })
  open('/')
  await userEvent.click(await screen.findByRole('button', { name: '학과 학습 도우미 모집 관심 프로그램에 담기' }))
  await waitFor(() => expect(toastText()).toBe(ACCOUNT_CHANGED))
  await waitFor(() => {
    expect(star('학과 학습 도우미 모집 관심 프로그램에 담기').getAttribute('aria-pressed')).toBe('false')
    expect(savedTab().textContent).toBe('관심 2')
  })
})

test('해제가 409 account_changed면 별·관심 탭 건수를 되돌리고 같은 안내 토스트다', async () => {
  serve({ ...HOME, 'DELETE /programs/41290/save': { status: 409, body: { detail: { code: 'account_changed' } } } })
  open('/')
  await userEvent.click(await screen.findByRole('tab', { name: /^관심/ }))
  await userEvent.click(star('2학기 교환학생 추가 선발 담기 해제'))
  await waitFor(() => expect(toastText()).toBe(ACCOUNT_CHANGED))
  await waitFor(() => {
    expect(star('2학기 교환학생 추가 선발 담기 해제').getAttribute('aria-pressed')).toBe('true')
    expect(savedTab().textContent).toBe('관심 2')
  })
})

test('상세 담기가 409 account_changed면 버튼·담은 인원을 되돌리고 같은 안내 토스트다', async () => {
  serve({
    'GET /me': { body: student },
    'GET /programs/41230': { body: unsaved },
    'PUT /programs/41230/save': { status: 409, body: { detail: { code: 'account_changed' } } },
  })
  open('/programs/41230')
  await userEvent.click(await saveButton('찜하고 달력에 추가하기'))
  await waitFor(() => expect(toastText()).toBe(ACCOUNT_CHANGED))
  await waitFor(() => {
    expect(screen.getByRole('button', { name: '찜하고 달력에 추가하기' }).getAttribute('aria-pressed')).toBe('false')
    expect(screen.getByText(/ · 13명이 찜함$/)).toBeTruthy()
  })
})
