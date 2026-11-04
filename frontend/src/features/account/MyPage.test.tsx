import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, useLoaderData } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, describe, expect, onTestFinished, test, vi } from 'vitest'
import type { Career, Gain, Me, Student } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import gainJson from '../../mocks/gain.json'
import alumniJson from '../../mocks/profile-alumni.json'
import profile from '../../mocks/profile.json'
import {
  AlumniAcademicGroup,
  AlumniCareerGroup,
  DeadlineAlertGroup,
  InfoGroups,
  infoValue,
  MyProfileCard,
  PolicyRows,
  ProfileGroup,
  ProfileHead,
} from './MyPage.tsx'
import { ProfileSheet } from './ProfileSheet.tsx'
import { TERMS } from './terms.ts'

// 마이페이지(재학생)의 account 부분(front.md F36, account 3-8절).
const student = profile as Me
const GAIN = gainJson as Gain
const withStudent = (s: Partial<Student>, me: Partial<Me> = {}): Me => ({ ...student, ...me, student: { ...student.student!, ...s } })

type Answer = { status?: number; body?: unknown }

// 가짜 서버. hold가 있으면 그 약속이 풀릴 때까지 응답하지 않는다.
function serve(answers: Record<string, Answer>, hold?: Promise<void>) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      await hold
      const a = answers[key] ?? { status: 404, body: {} }
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

function setup(me: Me = student, gain: Gain = GAIN, answers: Record<string, Answer> = {}, hold?: Promise<void>) {
  const calls = serve({ 'PATCH /me': { body: me }, ...answers }, hold)
  const onReload = vi.fn()
  const router = createMemoryRouter([
    {
      path: '/',
      element: (
        <main>
          <ProfileHead me={me} />
          <InfoGroups me={me} gain={gain} onReload={onReload} />
          <DeadlineAlertGroup me={me} onReload={onReload} />
          <PolicyRows me={me} onReload={onReload} />
        </main>
      ),
    },
  ])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return {
    calls,
    onReload,
    router,
    user: userEvent.setup(),
    patches: () => calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body),
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

// 줄은 항목 이름으로 시작하는 버튼이고, 오른쪽 값은 .set-val이다.
const row = (title: string) => screen.getByRole('button', { name: new RegExp(`^${title}`) })
const shown = (title: string) => row(title).querySelector('.set-val')!.textContent

test.each<[keyof Student | 'name' | 'department', Me, string]>([
  ['name', student, '홍길동'],
  ['is_intl', student, '내국인'],
  ['is_intl', withStudent({ is_intl: true }), '유학생'],
  ['department', student, '경영정보학부'],
  ['academic_status', student, '졸업예정'],
  ['semesters_done', withStudent({ semesters_done: 3, grade: 2 }), '3학기 · 2학년'],
  ['adm_year', student, '2023학년도'],
  ['gpa', withStudent({ gpa: 3.5 }), '3.50 / 4.5'],
  ['credits', student, '18학점'],
  ['langs', student, 'TOEIC 850 · OPIc IM2'],
  // 서버(JSONB)는 키 순서를 바꿔 주므로 칸의 순서대로 보인다.
  ['langs', withStudent({ langs: { OPIc: 'IM2', TOEIC: '850' } }), 'TOEIC 850 · OPIc IM2'],
  ['langs', withStudent({ langs: {} }), ''],
  ['topik', withStudent({ topik: 3 }), '3급'],
  ['topik', withStudent({ topik: 0 }), ''],
  ['topik', withStudent({ topik: null }), ''],
  ['income', student, '3분위'],
  ['income', withStudent({ income: null }), ''],
  ['scholarships', withStudent({ scholarships: ['국가장학금', '교내 근로장학금'] }), '국가장학금, 교내 근로장학금'],
  ['interests', withStudent({ interests: ['job', 'club', 'sch'] }), '취업·인턴 외 2'],
  ['interests', withStudent({ interests: ['club'] }), '교내활동'],
  ['interests', withStudent({ interests: [] }), ''],
])('%s 값 모양(%#)', (key, me, text) => {
  expect(infoValue(me, key as Parameters<typeof infoValue>[1])).toBe(text)
})

test('머리는 이름과 학과·학년이고, 유학생이면 뒤에 유학생이다', () => {
  setup()
  expect(screen.getByText('홍길동', { selector: 'b' })).toBeTruthy()
  expect(screen.getByText('경영정보학부 · 4학년')).toBeTruthy()
  // 사진 바꾸기는 11/6부터라 기본 사람 아이콘만 있다(F43)
  expect(screen.queryByRole('img')).toBeNull()
  expect(screen.queryByText('사진 바꾸기')).toBeNull()
})

test('유학생 머리', () => {
  setup(withStudent({ is_intl: true }))
  expect(screen.getByText('경영정보학부 · 4학년 · 유학생')).toBeTruthy()
})

test('학과가 없으면 머리에 학과 미입력이다(INT-019, 시안)', () => {
  setup({ ...student, department: null })
  expect(screen.getByText('학과 미입력 · 4학년')).toBeTruthy()
})

test('내 정보 묶음 넷과 줄. 학적은 필수 별이고, 내국인은 어학 성적, 유학생은 TOPIK 줄이다', () => {
  setup()
  const groups = ['학적', '성적', '장학', '관심'].map((h) => screen.getByRole('heading', { name: h, level: 2 }).parentElement!)
  const rows = (g: HTMLElement) => within(g).getAllByRole('button').map((b) => b.firstElementChild!.textContent)
  expect(groups.map(rows)).toEqual([
    ['이름*', '신분*', '학과*', '학사 상태*', '이수 학기*', '입학년도*'],
    ['평균 학점', '직전 학기 이수학점', '어학 성적'],
    ['소득분위', '기존 수혜 장학금'],
    ['관심 분야'],
  ])
  expect(shown('평균 학점')).toBe('3.52 / 4.5')
})

test('유학생은 성적 묶음에 TOPIK 줄이다', () => {
  setup(withStudent({ is_intl: true, topik: 4 }))
  expect(shown('TOPIK')).toBe('4급')
  expect(screen.queryByRole('button', { name: /^어학 성적/ })).toBeNull()
})

test('빈 값은 입력하면 판정되는 수, 0이거나 키가 없으면 입력 안 함이고 회색이다', () => {
  setup(withStudent({ gpa: null, langs: {}, scholarships: [], interests: [] }), { by_field: { gpa: 12, langs: 0 }, unknown_total: 12 })
  expect(shown('평균 학점')).toBe('입력하면 12건 판정')
  expect(shown('어학 성적')).toBe('입력 안 함')
  expect(shown('기존 수혜 장학금')).toBe('입력 안 함')
  expect(shown('관심 분야')).toBe('입력 안 함')
  for (const t of ['평균 학점', '어학 성적', '관심 분야']) expect(row(t).querySelector('.set-val.none')).toBeTruthy()
  expect(row('직전 학기 이수학점').querySelector('.set-val.none')).toBeNull()
})

test('지원 조건 판단용 정보에 동의하지 않았으면 성적·장학 줄은 값이 남아 있어도 동의 안 함이다', () => {
  setup(withStudent({ gpa: null }, { consents: { opt_info: false } }))
  for (const t of ['평균 학점', '직전 학기 이수학점', '어학 성적', '소득분위', '기존 수혜 장학금']) expect(shown(t)).toBe('동의 안 함')
  expect(shown('이름')).toBe('홍길동')
})

test('줄을 누르면 그 항목 창이고, 저장하면 보낸 칸과 함께 onReload를 부른다', async () => {
  const { user, onReload, patches } = setup()
  await user.click(row('신분'))
  const dialog = screen.getByRole('dialog', { name: '신분' })
  await user.click(within(dialog).getByRole('button', { name: '유학생' }))
  await user.click(within(dialog).getByRole('button', { name: '완료' }))
  await waitFor(() => expect(onReload).toHaveBeenCalledTimes(1))
  expect(patches()).toEqual([{ me_id: student.id, is_intl: true }])
  expect(onReload.mock.calls[0][0]).toEqual({ is_intl: true })
})

test('동의하지 않았으면 성적 줄을 누를 때 동의 본문 창이 먼저다', async () => {
  const { user } = setup(withStudent({ gpa: null }, { consents: { opt_info: false } }))
  await user.click(row('평균 학점'))
  expect(screen.getByRole('dialog', { name: TERMS.opt_info.title })).toBeTruthy()
})

// 마이페이지(졸업생)의 account 부분(front.md F37, account 3-9절). 마감 알림 줄이 없고 맨 아래 네 줄이 있는 것은 App 시험이 본다.
// 항목 창은 연 쪽(App의 MyPage)처럼 두 묶음 밖에서 한 번 그린다.
const alum = alumniJson as Me
const withCareer = (career: Partial<Career> | null, me: Partial<Me> = {}): Me => ({
  ...alum,
  ...me,
  alumni: { ...alum.alumni!, career: career && { ...alum.alumni!.career!, ...career } },
})

function setupAlumni(me: Me = alum) {
  const calls = serve({ 'PATCH /me': { body: me } })
  const onReload = vi.fn()
  const router = createMemoryRouter([
    {
      path: '/',
      element: (
        <main>
          <ProfileHead me={me} />
          <AlumniAcademicGroup me={me} />
          <AlumniCareerGroup me={me} />
          <ProfileSheet me={me} onSaved={onReload} />
        </main>
      ),
    },
  ])
  render(<RouterProvider router={router} />)
  return { onReload, user: userEvent.setup(), patches: () => calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body) }
}

// 묶음 제목 앞의 그림(시안 10/25 최종안, 눈으로만 보여서 화면 읽기에서는 뺀다)
const icon = (name: string) => screen.getByRole('heading', { name, level: 2 }).querySelector('svg')

test('재학생 묶음 제목마다 앞에 그림이 있고, 마감 알림 묶음도 그렇다', () => {
  setup()
  for (const name of ['학적', '성적', '장학', '관심', '알림']) {
    expect(icon(name), name).toBeTruthy()
    expect(icon(name)!.getAttribute('aria-hidden')).toBe('true')
  }
})

test('졸업생 묶음 제목마다 앞에 그림이 있다', () => {
  setupAlumni()
  for (const name of ['학적', '경력']) expect(icon(name), name).toBeTruthy()
})

test('졸업생 머리는 이름과 학과·학번·졸업 시기다', () => {
  setupAlumni()
  expect(screen.getByText('김선배', { selector: 'b' })).toBeTruthy()
  expect(screen.getByText('경영정보학부 15학번 · 2021년 2월 졸업')).toBeTruthy()
})

test('학과가 없는 졸업생의 머리는 학과 미입력이고, 8월 졸업이다', () => {
  setupAlumni({ ...alum, department: null, alumni: { ...alum.alumni!, grad_term: 8 } })
  expect(screen.getByText('학과 미입력 15학번 · 2021년 8월 졸업')).toBeTruthy()
})

test('졸업생 학적 넷과 경력 한 줄. 학과는 보기만 해서 버튼도 >도 없다', () => {
  setupAlumni()
  const groups = ['학적', '경력'].map((h) => screen.getByRole('heading', { name: h, level: 2 }).parentElement!)
  const rows = (g: HTMLElement) => [...g.querySelectorAll('.set-row')].map((r) => [r.firstElementChild!.textContent, r.querySelector('.set-val')!.textContent])
  expect(groups.map(rows)).toEqual([
    [
      ['이름*', '김선배'],
      ['학과*', '경영정보학부'],
      ['입학년도*', '2015년'],
      ['졸업 시기*', '2021년 2월'],
    ],
    [['경력', '재직 중 · IT·플랫폼 · 기획·데이터']],
  ])
  const dept = groups[0].querySelectorAll('.set-row')[1]
  expect(dept.tagName).toBe('DIV')
  expect(dept.querySelector('.chev')).toBeNull()
})

test.each<[Me, string]>([
  [withCareer({ years: '4~7년 차' }), '재직 중 · IT·플랫폼 · 기획·데이터 · 4~7년 차'],
  [
    withCareer({ status: '창업 또는 프리랜서', industry: '기타', industry_etc: '농업', jobs: ['기타'], job_etc: '연구', years: '1~3년 차' }),
    '창업 또는 프리랜서 · 농업 · 연구 · 1~3년 차',
  ],
  // 재직 중·창업 또는 프리랜서가 아니면 지금 상태만이다.
  [withCareer({ status: '대학원 진학', industry: null, jobs: [] }), '대학원 진학'],
])('경력 값 모양(%#)', (me, text) => {
  setupAlumni(me)
  expect(shown('경력')).toBe(text)
})

test('경력이 비었으면 입력 안 함, 동의하지 않았으면 동의 안 함이고 회색이다', () => {
  setupAlumni(withCareer(null))
  expect(shown('경력')).toBe('입력 안 함')
  expect(row('경력').querySelector('.set-val.none')).toBeTruthy()
  cleanup()
  setupAlumni(withCareer(null, { consents: { opt_career: false, alumni_share: false } }))
  expect(shown('경력')).toBe('동의 안 함')
  expect(row('경력').querySelector('.set-val.none')).toBeTruthy()
})

test('졸업생 줄을 누르면 그 항목 창이고, 저장하면 보낸 칸과 함께 onReload를 부른다', async () => {
  const { user, onReload, patches } = setupAlumni()
  await user.click(row('입학년도'))
  expect(screen.getByRole('dialog', { name: '입학년도' })).toBeTruthy()
  await user.keyboard('{Escape}')
  await user.click(row('이름'))
  const dialog = screen.getByRole('dialog', { name: '이름' })
  await user.clear(within(dialog).getByRole('textbox'))
  await user.type(within(dialog).getByRole('textbox'), '김새이름')
  await user.click(within(dialog).getByRole('button', { name: '완료' }))
  await waitFor(() => expect(onReload).toHaveBeenCalledTimes(1))
  expect(patches()).toEqual([{ me_id: alum.id, name: '김새이름' }])
})

test('경력 정보에 동의하지 않았으면 경력 줄을 누를 때 동의 본문 창이 먼저다', async () => {
  const { user } = setupAlumni(withCareer(null, { consents: { opt_career: false, alumni_share: false } }))
  await user.click(row('경력'))
  expect(screen.getByRole('dialog', { name: TERMS.opt_career.title })).toBeTruthy()
})

test('마감 알림 스위치는 먼저 바뀌고 저장한 뒤 토스트와 onReload다', async () => {
  let release!: () => void
  const { user, onReload, patches } = setup(student, GAIN, {}, new Promise((r) => (release = r)))
  const sw = screen.getByRole('switch', { name: '마감 알림', description: '담은 프로그램의 마감 7일 전과 1일 전' })
  expect(sw.getAttribute('aria-checked')).toBe('true')
  await user.click(sw)
  expect(sw.getAttribute('aria-checked')).toBe('false')
  expect(onReload).not.toHaveBeenCalled()
  release()
  expect(await screen.findByText('마감 알림을 껐어요')).toBeTruthy()
  expect(patches()).toEqual([{ me_id: student.id, notify_deadline: false }])
  expect(onReload).toHaveBeenCalledTimes(1)
})

test('마감 알림을 켜면 켰어요 토스트다', async () => {
  const { user } = setup({ ...student, notify_deadline: false })
  await user.click(screen.getByRole('switch', { name: '마감 알림' }))
  expect(await screen.findByText('마감 알림을 켰어요')).toBeTruthy()
})

test('마감 알림을 저장하지 못하면 스위치를 되돌리고 토스트다', async () => {
  const { user, onReload } = setup(student, GAIN, { 'PATCH /me': { status: 500 } })
  const sw = screen.getByRole('switch', { name: '마감 알림' })
  await user.click(sw)
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  expect(sw.getAttribute('aria-checked')).toBe('true')
  expect(onReload).not.toHaveBeenCalled()
})

test('마감 알림이 다른 계정으로 바뀌었다는 409로 거절되면 스위치를 되돌리고 그 토스트다', async () => {
  const { user, onReload } = setup(student, GAIN, { 'PATCH /me': { status: 409, body: { detail: { code: 'account_changed' } } } })
  const sw = screen.getByRole('switch', { name: '마감 알림' })
  await user.click(sw)
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect(sw.getAttribute('aria-checked')).toBe('true')
  expect(onReload).not.toHaveBeenCalled()
})

test('저장하는 동안 다시 눌러도 한 번만 보낸다', async () => {
  let release!: () => void
  const { user, patches } = setup(student, GAIN, {}, new Promise((r) => (release = r)))
  const sw = screen.getByRole('switch', { name: '마감 알림' })
  await user.click(sw)
  await user.click(sw)
  release()
  await screen.findByText('마감 알림을 껐어요')
  expect(patches()).toEqual([{ me_id: student.id, notify_deadline: false }])
})

test('맨 아래 네 줄이 이 순서이고, 개인정보 처리방침은 처리방침 본문 창이다', async () => {
  const { user } = setup()
  const names = screen.getAllByRole('button').slice(-4).map((b) => b.textContent)
  expect(names).toEqual(['개인정보 처리방침', '약관 및 정책', '로그아웃', '탈퇴하기'])
  await user.click(screen.getByRole('button', { name: '개인정보 처리방침' }))
  expect(screen.getByRole('dialog', { name: TERMS.privacy.title })).toBeTruthy()
})

test('마감 알림 스위치는 다시 받은 내 정보의 값을 따른다', async () => {
  serve({ 'PATCH /me': { body: student } })
  const onReload = vi.fn()
  const { rerender } = render(<DeadlineAlertGroup me={student} onReload={onReload} />)
  const sw = screen.getByRole('switch', { name: '마감 알림' })
  rerender(<DeadlineAlertGroup me={{ ...student, notify_deadline: false }} onReload={onReload} />)
  expect(sw.getAttribute('aria-checked')).toBe('false')
  // 저장한 뒤 다시 받기가 끝나면 다시 받은 값이다.
  await userEvent.click(sw)
  await waitFor(() => expect(onReload).toHaveBeenCalledTimes(1))
  rerender(<DeadlineAlertGroup me={{ ...student, notify_deadline: true }} onReload={onReload} />)
  await act(async () => {})
  expect(sw.getAttribute('aria-checked')).toBe('true')
})

// 로그아웃·탈퇴 확인 창(front.md F39, account 3-13절·3-14절). 성공 뒤 스플래시로 가는 것은 App.test.tsx가 본다.
test('로그아웃은 확인 창을 거치고, 취소하면 보내지 않는다', async () => {
  const { user, calls } = setup()
  await user.click(screen.getByRole('button', { name: '로그아웃' }))
  const dialog = screen.getByRole('dialog', { name: '로그아웃할까요?' })
  expect(within(dialog).getByText('로그아웃하면 다시 로그인할 때까지 이 기기로 휴대폰 알림이 오지 않아요')).toBeTruthy()
  await user.click(within(dialog).getByRole('button', { name: '취소' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(calls.map((c) => c.key)).not.toContain('POST /auth/logout')
})

test('로그아웃하지 못하면 창을 그대로 두고 토스트다', async () => {
  const { user, calls } = setup(student, GAIN, { 'POST /auth/logout': { status: 500 } })
  await user.click(screen.getByRole('button', { name: '로그아웃' }))
  const dialog = screen.getByRole('dialog', { name: '로그아웃할까요?' })
  await user.click(within(dialog).getByRole('button', { name: '로그아웃' }))
  expect(await screen.findByText('로그아웃하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  // 누르기 전에 잡은 요소는 창이 닫혀도 남으므로 다시 찾는다.
  const after = screen.getByRole('dialog', { name: '로그아웃할까요?' })
  expect(within(after).getByRole('button', { name: '로그아웃' }).hasAttribute('disabled')).toBe(false)
  expect(calls.filter((c) => c.key === 'POST /auth/logout').map((c) => c.body)).toEqual([{}])
})

test('이 기기가 휴대폰 알림을 구독했으면 로그아웃에 구독 주소를 담는다(front.md F64 ①, notify 3-9절)', async () => {
  const endpoint = 'https://fcm.googleapis.com/fcm/send/fake-endpoint-0001'
  const getSubscription = async () => ({ endpoint })
  Object.defineProperty(navigator, 'serviceWorker', { value: { getRegistration: async () => ({ pushManager: { getSubscription } }) }, configurable: true })
  onTestFinished(() => void delete (navigator as { serviceWorker?: unknown }).serviceWorker)
  const { user, calls } = setup(student, GAIN, { 'POST /auth/logout': { body: null } })
  await user.click(screen.getByRole('button', { name: '로그아웃' }))
  await user.click(within(screen.getByRole('dialog', { name: '로그아웃할까요?' })).getByRole('button', { name: '로그아웃' }))
  await waitFor(() => expect(calls.filter((c) => c.key === 'POST /auth/logout').map((c) => c.body)).toEqual([{ push_endpoint: endpoint }]))
})

test('탈퇴 확인 창은 제목·본문·11/6 전 안내와 빨간 탈퇴하기이고, 리뷰를 지우지 않는다고 보낸다. 실패하면 창을 그대로 둔다', async () => {
  const { user, calls } = setup(student, GAIN, { 'POST /me/withdraw': { status: 500 } })
  await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
  const dialog = screen.getByRole('dialog', { name: '탈퇴할까요?' })
  expect(
    within(dialog).getByText(
      "탈퇴하면 계정과 내 정보가 바로 지워져요. 내가 쓴 리뷰는 '탈퇴한 사용자'로 남고, 탈퇴한 뒤에는 어느 리뷰가 내 것인지 찾을 수 없어 지워 드릴 수 없어요",
    ),
  ).toBeTruthy()
  expect(within(dialog).getByText('리뷰를 지우려면 탈퇴하기 전에 마이페이지 > 내 리뷰에서 직접 삭제해 주세요')).toBeTruthy()
  const confirm = within(dialog).getByRole('button', { name: '탈퇴하기' })
  expect(confirm.classList.contains('danger')).toBe(true)
  await user.click(confirm)
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  const after = screen.getByRole('dialog', { name: '탈퇴할까요?' })
  expect(within(after).getByRole('button', { name: '탈퇴하기' }).hasAttribute('disabled')).toBe(false)
  expect(calls.filter((c) => c.key === 'POST /me/withdraw').map((c) => c.body)).toEqual([{ me_id: student.id, delete_reviews: false }])
})

test('다른 탭에서 계정이 바뀌어 탈퇴가 409 account_changed이면 알리고 창을 그대로 둔다(account 6-9절)', async () => {
  const { user, router } = setup(student, GAIN, { 'POST /me/withdraw': { status: 409, body: { detail: { code: 'account_changed' } } } })
  await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
  await user.click(within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('button', { name: '탈퇴하기' }))
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  const after = screen.getByRole('dialog', { name: '탈퇴할까요?' })
  expect(within(after).getByRole('button', { name: '탈퇴하기' }).hasAttribute('disabled')).toBe(false)
  // 지운 것이 없으니 첫 화면으로 가지도, 탈퇴했다고 알리지도 않는다.
  expect(screen.queryByText('탈퇴했어요')).toBeNull()
  expect(router.state.location.pathname).toBe('/')
})

// 내 정보를 다시 받아 화면이 아는 me가 다른 계정으로 바뀌는 때를 swap으로 흉내 낸다.
function setupSwappable() {
  const calls = serve({ 'POST /me/withdraw': { status: 500 } })
  let swap!: (m: Me) => void
  function Page() {
    const [me, setMe] = useState(student)
    swap = setMe
    return <PolicyRows me={me} onReload={() => {}} />
  }
  const router = createMemoryRouter([{ path: '/', element: <Page /> }])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  const other = { ...student, id: student.id + 1 }
  return { calls, router, user: userEvent.setup(), changeAccount: () => act(() => swap(other)), sent: () => calls.filter((c) => c.key === 'POST /me/withdraw') }
}

test('창을 연 뒤 화면의 me가 다른 계정으로 바뀌었으면 탈퇴를 보내지 않고 알린다. 창은 그대로 둔다(account 6-9절)', async () => {
  const { user, changeAccount, sent } = setupSwappable()
  await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
  changeAccount()
  await user.click(within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('button', { name: '탈퇴하기' }))
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect(sent()).toEqual([])
  const after = screen.getByRole('dialog', { name: '탈퇴할까요?' })
  expect(within(after).getByRole('button', { name: '탈퇴하기' }).hasAttribute('disabled')).toBe(false)
})

test('기록 앞으로로 예전 계정 번호의 탈퇴 창이 다시 열려도, 지금 화면의 계정과 다르면 보내지 않는다(account 6-9절)', async () => {
  const { user, router, changeAccount, sent } = setupSwappable()
  await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
  await user.click(screen.getByRole('button', { name: '취소' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  changeAccount()
  await act(() => router.navigate(1))
  await user.click(within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('button', { name: '탈퇴하기' }))
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect(sent()).toEqual([])
})

test('탈퇴는 보내기 전에 그 기기의 최근 검색어를 지운다. 서버가 탈퇴를 끝낸 뒤 응답 전에 앱이 닫혀도 남지 않는다', async () => {
  localStorage.setItem('konnect:recent:7', '{"auto":true,"items":["인턴"]}')
  // 응답이 오지 않는다.
  const { user, calls } = setup(student, GAIN, {}, new Promise(() => {}))
  await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
  await user.click(within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('button', { name: '탈퇴하기' }))
  await waitFor(() => expect(calls.map((c) => c.key)).toContain('POST /me/withdraw'))
  expect(localStorage.getItem('konnect:recent:7')).toBeNull()
})

// '내 리뷰도 모두 지우기'(front.md F44, account 3-14절). 거짓일 때의 11/6 전 안내는 위 시험이 본다.
describe('내 리뷰도 모두 지우기', () => {
  const nov6 = { ...student, features: { photo: true, delete_reviews: true } }

  test('features.delete_reviews가 거짓이면 스위치가 없다', async () => {
    const { user } = setup()
    await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
    expect(within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).queryByRole('switch')).toBeNull()
  })

  test('참이면 11/6 전 안내 대신 꺼진 스위치이고, 켜면 리뷰도 지운다고 보낸다', async () => {
    const { user, calls } = setup(nov6, GAIN, { 'POST /me/withdraw': { status: 204 } })
    await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
    const dialog = screen.getByRole('dialog', { name: '탈퇴할까요?' })
    expect(within(dialog).queryByText('리뷰를 지우려면 탈퇴하기 전에 마이페이지 > 내 리뷰에서 직접 삭제해 주세요')).toBeNull()
    const sw = within(dialog).getByRole('switch', { name: '내 리뷰도 모두 지우기' })
    expect(sw.getAttribute('aria-checked')).toBe('false')
    await user.click(sw)
    expect(sw.getAttribute('aria-checked')).toBe('true')
    await user.click(within(dialog).getByRole('button', { name: '탈퇴하기' }))
    await waitFor(() => expect(calls.filter((c) => c.key === 'POST /me/withdraw').map((c) => c.body)).toEqual([{ me_id: student.id, delete_reviews: true }]))
  })

  test('켜고 취소한 창이 기록 앞으로로 다시 열려도 꺼져 있다', async () => {
    const { user, router } = setup(nov6)
    await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
    await user.click(within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('switch'))
    await user.click(screen.getByRole('button', { name: '취소' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await act(() => router.navigate(1))
    const sw = within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('switch')
    expect(sw.getAttribute('aria-checked')).toBe('false')
  })

  test('건드리지 않으면 지우지 않는다고 보내고, 실패하면 스위치가 풀려 켠 값으로 다시 보낼 수 있다', async () => {
    const { user, calls } = setup(nov6, GAIN, { 'POST /me/withdraw': { status: 500 } })
    await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
    await user.click(within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('button', { name: '탈퇴하기' }))
    expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
    const dialog = screen.getByRole('dialog', { name: '탈퇴할까요?' })
    const sw = within(dialog).getByRole('switch')
    expect(sw.hasAttribute('disabled')).toBe(false)
    await user.click(sw)
    await user.click(within(dialog).getByRole('button', { name: '탈퇴하기' }))
    await waitFor(() =>
      expect(calls.filter((c) => c.key === 'POST /me/withdraw').map((c) => c.body)).toEqual([
        { me_id: student.id, delete_reviews: false },
        { me_id: student.id, delete_reviews: true },
      ]),
    )
  })

  test('보내는 동안은 스위치가 잠기고, 뒤로 닫았다가 앞으로 다시 열어도 보낸 값 그대로다', async () => {
    // 응답이 오지 않는다.
    const { user, router } = setup(nov6, GAIN, {}, new Promise(() => {}))
    await user.click(screen.getByRole('button', { name: '탈퇴하기' }))
    const dialog = screen.getByRole('dialog', { name: '탈퇴할까요?' })
    await user.click(within(dialog).getByRole('switch'))
    await user.click(within(dialog).getByRole('button', { name: '탈퇴하기' }))
    expect(within(dialog).getByRole('switch').hasAttribute('disabled')).toBe(true)
    await act(() => router.navigate(-1))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await act(() => router.navigate(1))
    const sw = within(screen.getByRole('dialog', { name: '탈퇴할까요?' })).getByRole('switch')
    expect(sw.getAttribute('aria-checked')).toBe('true')
    expect(sw.hasAttribute('disabled')).toBe(true)
  })
})

// 프로필 사진(front.md F43, account 3-8·6-10절). 고른 사진은 긴 변 1024px JPEG로 줄여 올린다(시안과-다른-것 79번).
describe('프로필 사진', () => {
  const PHOTO = '/api/users/1024/photo?v=1730851200'
  const PHOTO_FAILED = '사진을 올리지 못했어요. JPEG·PNG로 올려 주세요'
  const SMALL = new Blob(['small'], { type: 'image/jpeg' })
  const OLD = new Blob(['old'], { type: 'image/jpeg' })
  const withPhoto = (me: Partial<Me> = {}): Me => ({ ...student, features: { photo: true, delete_reviews: false }, ...me })
  const jpeg = new File(['big'], 'a.jpg', { type: 'image/jpeg' })

  // 가짜 서버(본문이 그림이라 JSON으로 읽지 않는다)와 그림 그리기. jsdom은 그림을 그리지 못하므로 4032×3024 사진을
  // 그렸다고 보고 그린 크기만 남기며, 줄인 결과는 늘 SMALL이다. 다시 받기는 맨 위 주소의 loader가 다시 불리는 것으로 본다.
  // hold가 있으면 바꾸는 요청(PUT·DELETE)은 그 약속이 풀릴 때까지 응답하지 않는다.
  function setupPhoto(me: Me, answers: Record<string, Answer | 'photo'> = {}, hold?: Promise<void>) {
    const calls: { key: string; body: unknown }[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string, init?: RequestInit) => {
        const key = `${init?.method ?? 'GET'} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
        calls.push({ key, body: init?.body })
        if (init?.method) await hold
        const a = answers[key] ?? {}
        if (a === 'photo') return { ok: true, status: 200, headers: new Headers({ 'Content-Type': 'image/jpeg' }), blob: async () => OLD } as Response
        return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
      }),
    )
    const drawn: number[][] = []
    vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width: 4032, height: 3024, close() {} })))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      fillRect() {},
      drawImage: (_: unknown, _x: number, _y: number, w: number, h: number) => drawn.push([w, h]),
    } as never)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done) => done(SMALL))
    const loader = vi.fn(() => null)
    // loader가 내 정보를 돌려주면 그 값으로 다시 그린다(다른 탭에서 계정이 바뀐 뒤 다시 받은 것). null이면 처음 me 그대로다.
    function Head() {
      return <ProfileHead me={(useLoaderData() as Me | null) ?? me} />
    }
    render(
      <>
        <RouterProvider router={createMemoryRouter([{ path: '/', loader, Component: Head }])} />
        <Toaster />
      </>,
    )
    const keys = () => calls.map((c) => c.key)
    return { calls, keys, loader, drawn, user: userEvent.setup({ applyAccept: false }) }
  }
  const input = () => document.querySelector<HTMLInputElement>('input[type=file]')!
  // 그림을 올리거나 지운 요청(PUT·DELETE)의 '메서드 주소'. 앞의 BASE_URL·api는 뗀다.
  const photoUrls = () =>
    vi
      .mocked(fetch)
      .mock.calls.filter(([, init]) => init?.method === 'PUT' || init?.method === 'DELETE')
      .map(([url, init]) => `${init!.method} ${String(url).replace(/^.*\/api/, '')}`)

  afterEach(() => {
    vi.restoreAllMocks()
  })

  test('사진 바꾸기는 features.photo가 참일 때만 있고, 기본 이미지로는 올린 사진이 있을 때만이다', async () => {
    setupPhoto(student)
    await screen.findByText('홍길동')
    expect(screen.queryByRole('button', { name: '사진 바꾸기' })).toBeNull()
    expect(document.querySelector('input[type=file]')).toBeNull()
    cleanup()
    const { user } = setupPhoto(withPhoto())
    const pick = await screen.findByRole('button', { name: '사진 바꾸기' })
    expect(screen.queryByRole('button', { name: '기본 이미지로' })).toBeNull()
    expect(input().accept).toBe('image/jpeg,image/png')
    const click = vi.spyOn(input(), 'click')
    await user.click(pick)
    expect(click).toHaveBeenCalled()
  })

  test('사진이 있으면 앞부분을 붙인 주소의 그림이고, 없거나 받지 못하면 기본 사람 아이콘이다', async () => {
    setupPhoto(withPhoto({ photo_url: PHOTO }))
    const img = await screen.findByRole('img', { name: '내 프로필 사진' })
    expect(img.getAttribute('src')).toBe(import.meta.env.BASE_URL + PHOTO.slice(1))
    fireEvent.error(img)
    expect(screen.queryByRole('img')).toBeNull()
    expect(document.querySelector('.av-def')).toBeTruthy()
  })

  // 2026-11-06 전(features.photo 거짓)에는 모두 기본 사람 아이콘이다(3-8절). /api/ 밖의 주소는 다른 출처일 수 있어 쓰지 않는다.
  test.each<[string, Me]>([
    ['2026-11-06 전', { ...student, photo_url: PHOTO }],
    ['/api/ 밖의 주소', withPhoto({ photo_url: '//other.example/a.jpg' })],
  ])('%s에는 사진 주소가 있어도 기본 사람 아이콘이다', async (_, me) => {
    setupPhoto(me)
    await screen.findByText('홍길동')
    expect(screen.queryByRole('img')).toBeNull()
  })

  test('고른 사진은 긴 변 1024px JPEG로 줄여 올리고 토스트와 다시 받기다', async () => {
    const { calls, loader, drawn, user } = setupPhoto(withPhoto(), { 'PUT /me/photo': { body: { photo_url: PHOTO } } })
    await screen.findByText('홍길동')
    await user.upload(input(), jpeg)
    expect(await screen.findByText('프로필 사진을 바꿨어요')).toBeTruthy()
    expect(calls).toEqual([{ key: 'PUT /me/photo', body: SMALL }])
    expect(drawn).toEqual([[1024, 768]])
    await waitFor(() => expect(loader).toHaveBeenCalledTimes(2))
  })

  test.each<[string, File, Answer?]>([
    ['JPEG·PNG가 아닌 파일', new File(['gif'], 'a.gif', { type: 'image/gif' })],
    ['서버가 받지 않은 그림(400)', jpeg, { status: 400, body: { detail: { code: 'bad_image' } } }],
    ['서버가 큰 그림이라 한 것(413)', jpeg, { status: 413, body: { detail: { code: 'too_large' } } }],
  ])('%s은 토스트이고 다시 받지 않는다', async (_, file, answer) => {
    const { keys, loader, user } = setupPhoto(withPhoto(), answer && { 'PUT /me/photo': answer })
    await screen.findByText('홍길동')
    await user.upload(input(), file)
    expect(await screen.findByText(PHOTO_FAILED)).toBeTruthy()
    expect(keys()).toEqual(answer ? ['PUT /me/photo'] : [])
    expect(loader).toHaveBeenCalledTimes(1)
  })

  test('그리지 못하는 그림도 토스트다', async () => {
    const { keys, user } = setupPhoto(withPhoto())
    vi.stubGlobal('createImageBitmap', vi.fn(async () => Promise.reject(new DOMException('bad', 'InvalidStateError'))))
    await screen.findByText('홍길동')
    await user.upload(input(), jpeg)
    expect(await screen.findByText(PHOTO_FAILED)).toBeTruthy()
    expect(keys()).toEqual([])
  })

  test('기본 이미지로는 확인 없이 지우고, 되돌리기는 들고 있던 그림을 다시 올린다', async () => {
    const { calls, keys, loader, user } = setupPhoto(withPhoto({ photo_url: PHOTO }), {
      'GET /users/1024/photo': 'photo',
      'DELETE /me/photo': { body: { photo_url: null } },
      'PUT /me/photo': { body: { photo_url: PHOTO } },
    })
    // 다시 받기를 0.2초 붙잡고, 토스트가 뜨자마자 '되돌리기'를 누른다.
    let load!: () => void
    loader.mockReturnValueOnce(new Promise((r) => (load = () => r(null))) as never)
    await user.click(await screen.findByRole('button', { name: '기본 이미지로' }))
    await waitFor(() => expect(keys()).toEqual(['GET /users/1024/photo', 'DELETE /me/photo']))
    setTimeout(() => load(), 200)
    expect(await screen.findByText('기본 이미지로 바꿨어요', { exact: false })).toBeTruthy()
    await user.click(screen.getByRole('button', { name: '되돌리기' }))
    await waitFor(() => expect(loader).toHaveBeenCalledTimes(3))
    expect(calls.at(-1)).toEqual({ key: 'PUT /me/photo', body: OLD })
  })

  // 200이어도 그림이 아니면(주소 넘기기가 틀려 index.html이 온 것) 받지 못한 것이다.
  test.each<[string, Answer]>([
    ['404', { status: 404 }],
    ['그림이 아닌 200', { body: {} }],
  ])('지우기 전에 그림을 받지 못하면(%s) 되돌리기 없이 지운다', async (_, photo) => {
    const { keys, user } = setupPhoto(withPhoto({ photo_url: PHOTO }), {
      'GET /users/1024/photo': photo,
      'DELETE /me/photo': { body: { photo_url: null } },
    })
    await user.click(await screen.findByRole('button', { name: '기본 이미지로' }))
    expect(await screen.findByText('기본 이미지로 바꿨어요')).toBeTruthy()
    expect(keys()).toEqual(['GET /users/1024/photo', 'DELETE /me/photo'])
    expect(screen.queryByRole('button', { name: '되돌리기' })).toBeNull()
  })

  // 지운 뒤 '기본 이미지로'가 사라져도 초점이 몸통으로 빠지지 않게 '사진 바꾸기'로 옮긴다.
  test('처리하는 동안 다시 눌러도 한 번만 보내고, 지운 뒤 초점은 사진 바꾸기다', async () => {
    let release!: () => void
    const { keys, user } = setupPhoto(
      withPhoto({ photo_url: PHOTO }),
      { 'GET /users/1024/photo': 'photo', 'DELETE /me/photo': { body: { photo_url: null } } },
      new Promise((r) => (release = r)),
    )
    const reset = await screen.findByRole('button', { name: '기본 이미지로' })
    await user.click(reset)
    await waitFor(() => expect(keys()).toContain('DELETE /me/photo'))
    await user.click(reset)
    await user.upload(input(), jpeg)
    release()
    await screen.findByText('기본 이미지로 바꿨어요', { exact: false })
    expect(keys()).toEqual(['GET /users/1024/photo', 'DELETE /me/photo'])
    expect(document.activeElement).toBe(screen.getByRole('button', { name: '사진 바꾸기' }))
  })

  // me_id(6-10절). 본문이 그림이라 쿼리로 싣는다. '되돌리기'도 지울 때의 번호를 싣는다.
  test('올리기·지우기·되돌리기는 쿼리에 me_id를 싣는다', async () => {
    const { user } = setupPhoto(withPhoto({ photo_url: PHOTO }), {
      'GET /users/1024/photo': 'photo',
      'PUT /me/photo': { body: { photo_url: PHOTO } },
      'DELETE /me/photo': { body: { photo_url: null } },
    })
    await screen.findByText('홍길동')
    await user.upload(input(), jpeg)
    await screen.findByText('프로필 사진을 바꿨어요')
    await user.click(screen.getByRole('button', { name: '기본 이미지로' }))
    await user.click(await screen.findByRole('button', { name: '되돌리기' }))
    await waitFor(() => expect(photoUrls()).toHaveLength(3))
    expect(photoUrls()).toEqual(['PUT /me/photo?me_id=1024', 'DELETE /me/photo?me_id=1024', 'PUT /me/photo?me_id=1024'])
  })

  // '되돌리기'는 지우기를 누른 때의 번호를 싣는다. 지운 뒤 다시 받은 내 정보가 다른 계정(2048)이어도 새 번호를 싣지 않고,
  // 서버가 409로 거절하면 계정이 바뀌었다는 토스트이고 다시 받지 않는다(6-10절). 번호는 1024가 아닌 77로 두어 고정한 값과 가른다.
  test('되돌리기는 다시 받은 계정이 아니라 지우기를 누른 때의 me_id를 싣고, 409면 토스트이고 다시 받지 않는다', async () => {
    const { loader, user } = setupPhoto(withPhoto({ id: 77, photo_url: PHOTO }), {
      'GET /users/1024/photo': 'photo',
      'DELETE /me/photo': { body: { photo_url: null } },
      'PUT /me/photo': { status: 409, body: { detail: { code: 'account_changed' } } },
    })
    await screen.findByText('홍길동')
    loader.mockReturnValue({ ...student, id: 2048 } as never) // 지운 뒤 다시 받으면 다른 계정이다
    await user.click(await screen.findByRole('button', { name: '기본 이미지로' }))
    await user.click(await screen.findByRole('button', { name: '되돌리기' }))
    expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
    expect(photoUrls()).toEqual(['DELETE /me/photo?me_id=77', 'PUT /me/photo?me_id=77'])
    expect(loader).toHaveBeenCalledTimes(2) // 처음과 지운 뒤 한 번. 되돌리기가 거절돼 다시 받지 않는다
  })

  // 다른 탭에서 계정이 바뀌어 서버가 409 account_changed로 거절하면 그 토스트이고, 다시 받지 않는다.
  test.each<[string, string, Me]>([
    ['올리기', 'PUT /me/photo', withPhoto()],
    ['지우기', 'DELETE /me/photo', withPhoto({ photo_url: PHOTO })],
  ])('%s가 409 account_changed면 계정이 바뀌었다는 토스트이고 다시 받지 않는다', async (what, key, me) => {
    const { loader, user } = setupPhoto(me, {
      'GET /users/1024/photo': 'photo',
      [key]: { status: 409, body: { detail: { code: 'account_changed' } } },
    })
    await screen.findByText('홍길동')
    if (what === '올리기') await user.upload(input(), jpeg)
    else await user.click(await screen.findByRole('button', { name: '기본 이미지로' }))
    expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
    expect(loader).toHaveBeenCalledTimes(1)
  })
})

// MY PAGE 프로필 카드(front.md F77, 시안 v2 me·profCard, v2-1106.md 3-1절)
describe('MY PAGE 프로필 카드', () => {
  const alumMe = alumniJson as Me
  function setupCard(me: Me = student, answers: Record<string, Answer> = {}, hold?: Promise<void>) {
    const calls = serve({ 'PATCH /me': { body: me }, ...answers }, hold)
    const onReload = vi.fn()
    const router = createMemoryRouter(
      [
        { path: '/me', element: <MyProfileCard me={me} onReload={onReload} /> },
        { path: '/me/profile', element: <h1>내 정보 수정 화면</h1> },
      ],
      { initialEntries: ['/me'] },
    )
    render(
      <>
        <RouterProvider router={router} />
        <Toaster />
      </>,
    )
    return { router, onReload, user: userEvent.setup(), patches: () => calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body) }
  }
  const cardRows = () =>
    [...document.querySelectorAll('.pc-box > div')].map((d) => [d.querySelector('dt')!.textContent, d.querySelector('dd')!.textContent])
  const pencil = () => screen.queryByRole('button', { name: '프로필 편집' })

  test('재학생 카드는 이름·한 줄 소개·학과 학번 · 재학생이고, 회색 칸은 희망 진로와 학회 사진·이름이다', () => {
    setupCard()
    expect(document.querySelector('.pc-name')!.textContent).toBe('홍길동')
    screen.getByText('데이터로 문제를 푸는 경영정보학도')
    screen.getByText('경영정보학부 23학번 · 재학생')
    expect(cardRows()).toEqual([
      ['희망 진로', 'IT 기획'],
      ['소속 학회', 'ITIS'],
    ])
    expect(document.querySelector('.pc-soc')!.getAttribute('src')).toMatch(/itis/)
    expect(pencil()).toBeTruthy()
  })

  test('빈 한 줄 소개는 적어 보라는 안내이고, 학과가 없으면 학과 미입력, 빈 칸은 입력 안 함이다', () => {
    setupCard({ ...student, intro: null, wish: null, society: null, department: null })
    expect(screen.getByText('한 줄 소개를 적어 보세요').className).toBe('pc-intro none')
    screen.getByText('학과 미입력 23학번 · 재학생')
    expect(cardRows()).toEqual([
      ['희망 진로', '입력 안 함'],
      ['소속 학회', '입력 안 함'],
    ])
  })

  test('졸업생 카드는 학번 · 졸업 연도 · 졸업생이고, 희망 진로 대신 경력이다. 경력에 동의하지 않았으면 입력 안 함이다', () => {
    setupCard(alumMe)
    screen.getByText('경영정보학부 15학번 · 2021년 졸업 · 졸업생')
    expect(cardRows()).toEqual([
      ['경력', '재직 중 · IT·플랫폼 · 기획·데이터'],
      ['소속 학회', 'E-bizen'],
    ])
    cleanup()
    setupCard({ ...alumMe, consents: { opt_career: false, alumni_share: false } })
    expect(cardRows()[0]).toEqual(['경력', '입력 안 함'])
  })

  test('정보 추가를 누르면 내 정보 수정 화면을 기록에 쌓는다', async () => {
    const { user, router } = setupCard()
    await user.click(screen.getByRole('button', { name: '＋ 정보 추가' }))
    expect(await screen.findByRole('heading', { name: '내 정보 수정 화면' })).toBeTruthy()
    expect(router.state.historyAction).toBe('PUSH')
  })

  test('연필을 누르면 카드 안에서 한 줄 소개·희망 진로 입력칸과 학회 칩이고, 취소하면 보내지 않고 되돌린다', async () => {
    const { user, patches } = setupCard()
    await user.click(pencil()!)
    const intro = screen.getByRole<HTMLInputElement>('textbox', { name: '한 줄 소개' })
    const wish = screen.getByRole<HTMLInputElement>('textbox', { name: '희망 진로' })
    expect([intro.value, intro.maxLength, wish.value, wish.maxLength]).toEqual(['데이터로 문제를 푸는 경영정보학도', 40, 'IT 기획', 30])
    const chips = within(screen.getByRole('group', { name: '소속 학회' }))
    expect(chips.getAllByRole('button').map((b) => b.textContent)).toEqual(['E-bizen', 'ITIS', 'SITA', 'X-ville', '한사랑', '무소속'])
    expect(chips.getByRole('button', { name: 'ITIS' }).getAttribute('aria-pressed')).toBe('true')
    // 편집 중에는 연필과 정보 추가가 없다.
    expect(pencil()).toBeNull()
    expect(screen.queryByRole('button', { name: '＋ 정보 추가' })).toBeNull()
    await user.clear(intro)
    await user.click(chips.getByRole('button', { name: 'SITA' }))
    await user.click(screen.getByRole('button', { name: '취소' }))
    expect(patches()).toEqual([])
    screen.getByText('데이터로 문제를 푸는 경영정보학도')
    expect(cardRows()[1]).toEqual(['소속 학회', 'ITIS'])
    expect(pencil()).toBeTruthy()
  })

  test('저장하면 앞뒤 공백을 지워 세 칸을 보내고 토스트와 onReload이며 편집을 닫는다', async () => {
    const { user, patches, onReload } = setupCard()
    await user.click(pencil()!)
    const intro = screen.getByRole('textbox', { name: '한 줄 소개' })
    await user.clear(intro)
    await user.type(intro, '  새 소개 ')
    await user.clear(screen.getByRole('textbox', { name: '희망 진로' }))
    await user.click(screen.getByRole('button', { name: '무소속' }))
    await user.click(screen.getByRole('button', { name: '저장' }))
    expect(await screen.findByText('프로필을 저장했어요')).toBeTruthy()
    expect(patches()).toEqual([{ me_id: student.id, intro: '새 소개', wish: '', society: '무소속' }])
    expect(onReload).toHaveBeenCalledTimes(1)
    expect(pencil()).toBeTruthy()
  })

  test('학회를 고르지 않았으면 학회는 보내지 않는다(빈 값으로는 못 바꾼다). 졸업생은 희망 진로 칸이 없어 보내지 않는다', async () => {
    const { user, patches } = setupCard({ ...alumMe, society: null })
    await user.click(pencil()!)
    expect(screen.queryByRole('textbox', { name: '희망 진로' })).toBeNull()
    await user.click(screen.getByRole('button', { name: '저장' }))
    await screen.findByText('프로필을 저장했어요')
    expect(patches()).toEqual([{ me_id: alumMe.id, intro: '데이터 기획 일을 하고 있어요' }])
  })

  test('저장하지 못하면 토스트이고 편집을 그대로 둔다. 저장하는 동안 다시 눌러도 한 번만 보낸다', async () => {
    let release!: () => void
    const hold = new Promise<void>((r) => (release = r))
    const { user, patches, onReload } = setupCard(student, { 'PATCH /me': { status: 500 } }, hold)
    await user.click(pencil()!)
    await user.click(screen.getByRole('button', { name: '저장' }))
    await user.click(screen.getByRole('button', { name: '저장' }))
    release()
    expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
    expect(patches()).toHaveLength(1)
    expect(onReload).not.toHaveBeenCalled()
    expect(screen.getByRole('textbox', { name: '한 줄 소개' })).toBeTruthy()
  })
})

// 내 정보 수정의 프로필 묶음(front.md F77, 시안 v2 PF.intro·PF.wish·PF.society, PF_GROUPS)
describe('프로필 묶음', () => {
  function setupGroup(me: Me = student) {
    const calls = serve({ 'PATCH /me': { body: me } })
    const onReload = vi.fn()
    const router = createMemoryRouter([
      {
        path: '/',
        element: (
          <main>
            <ProfileGroup me={me} />
            <ProfileSheet me={me} onSaved={onReload} />
          </main>
        ),
      },
    ])
    render(<RouterProvider router={router} />)
    return { onReload, user: userEvent.setup(), patches: () => calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body) }
  }
  const groupRows = () =>
    [...screen.getByRole('heading', { name: '프로필', level: 2 }).parentElement!.querySelectorAll('.set-row')].map((r) => [
      r.firstElementChild!.textContent,
      r.querySelector('.set-val')!.textContent,
    ])

  test('재학생은 한 줄 소개·희망 진로·소속 학회(필수)이고, 제목 앞에 그림이 있다', () => {
    setupGroup()
    expect(groupRows()).toEqual([
      ['한 줄 소개', '데이터로 문제를 푸는 경영정보학도'],
      ['희망 진로', 'IT 기획'],
      ['소속 학회*', 'ITIS'],
    ])
    expect(icon('프로필')).toBeTruthy()
  })

  test('졸업생은 한 줄 소개·소속 학회이고, 빈 값은 입력 안 함이다', () => {
    setupGroup({ ...(alumniJson as Me), intro: null, society: null })
    expect(groupRows()).toEqual([
      ['한 줄 소개', '입력 안 함'],
      ['소속 학회*', '입력 안 함'],
    ])
  })

  test('한 줄 소개 창은 40자 칸과 안내이고, 앞뒤 공백을 지운 바뀐 칸만 보낸다', async () => {
    const { user, patches, onReload } = setupGroup()
    await user.click(row('한 줄 소개'))
    const dialog = within(screen.getByRole('dialog', { name: '한 줄 소개' }))
    dialog.getByText('내 프로필 이름 아래에 보여요')
    const box = dialog.getByRole<HTMLInputElement>('textbox')
    expect(box.maxLength).toBe(40)
    await user.clear(box)
    await user.type(box, ' 새 소개 ')
    await user.click(dialog.getByRole('button', { name: '완료' }))
    await waitFor(() => expect(onReload).toHaveBeenCalledTimes(1))
    expect(patches()).toEqual([{ me_id: student.id, intro: '새 소개' }])
  })

  test('희망 진로 창은 30자 칸과 안내이고, 소속 학회 창은 여섯 칩이다', async () => {
    const { user, patches, onReload } = setupGroup()
    await user.click(row('희망 진로'))
    const wish = within(screen.getByRole('dialog', { name: '희망 진로' }))
    wish.getByText('선배가 나에게 맞는 이야기를 해 줄 수 있어요')
    expect(wish.getByRole<HTMLInputElement>('textbox').maxLength).toBe(30)
    await user.keyboard('{Escape}')
    await user.click(row('소속 학회'))
    const soc = within(screen.getByRole('dialog', { name: '소속 학회' }))
    expect(soc.getAllByRole('button', { pressed: false }).length + soc.getAllByRole('button', { pressed: true }).length).toBe(6)
    await user.click(soc.getByRole('button', { name: '한사랑' }))
    await user.click(soc.getByRole('button', { name: '완료' }))
    await waitFor(() => expect(onReload).toHaveBeenCalledTimes(1))
    expect(patches()).toEqual([{ me_id: student.id, society: '한사랑' }])
  })
})
