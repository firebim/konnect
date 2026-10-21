import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { Career, Gain, Me, Student } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import gainJson from '../../mocks/gain.json'
import alumniJson from '../../mocks/profile-alumni.json'
import profile from '../../mocks/profile.json'
import { AlumniAcademicGroup, AlumniCareerGroup, DeadlineAlertGroup, InfoGroups, infoValue, PolicyRows, ProfileHead } from './MyPage.tsx'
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
  return { calls, onReload, user: userEvent.setup(), patches: () => calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body) }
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
  ['purposes', student, '진로 탐색 외 1'],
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
    ['관심 분야', '참여 목적'],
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
  expect(patches()).toEqual([{ is_intl: true }])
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
  expect(patches()).toEqual([{ name: '김새이름' }])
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
  expect(patches()).toEqual([{ notify_deadline: false }])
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

test('저장하는 동안 다시 눌러도 한 번만 보낸다', async () => {
  let release!: () => void
  const { user, patches } = setup(student, GAIN, {}, new Promise((r) => (release = r)))
  const sw = screen.getByRole('switch', { name: '마감 알림' })
  await user.click(sw)
  await user.click(sw)
  release()
  await screen.findByText('마감 알림을 껐어요')
  expect(patches()).toEqual([{ notify_deadline: false }])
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
  expect(calls.filter((c) => c.key === 'POST /me/withdraw').map((c) => c.body)).toEqual([{ delete_reviews: false }])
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
