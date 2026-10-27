import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { onUnauthorized } from '../../api/errors.ts'
import type { Me } from '../../api/types.ts'
import { pickOption } from '../../components/selectTestUtils.ts'
import { useSheet } from '../../components/Sheet.tsx'
import { Toaster } from '../../components/Toast.tsx'
import departments from '../../mocks/departments.json'
import alumniJson from '../../mocks/profile-alumni.json'
import profile from '../../mocks/profile.json'
import { ProfileSheet, useProfileSheet, type ProfileArgs, type ProfileItem } from './ProfileSheet.tsx'

// 내 정보 항목 창(front.md F35 ①, account 3-10절, 6-7절).
const student = profile as Me
const alumni = alumniJson as Me
const ITEMS: ProfileItem[] = [
  'name', 'is_intl', 'department', 'academic_status', 'semesters_done', 'adm_year', 'gpa', 'credits', 'langs', 'topik',
  'income', 'scholarships', 'interests', 'purposes', 'rec', 'alum_adm', 'alum_grad',
]

type Answer = { status?: number; body?: unknown }

// 가짜 서버. 응답은 부를 때 읽으므로 시험 중에 바꿀 수 있다.
function serve(answers: Record<string, Answer>) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      const a = answers[key] ?? { status: 404, body: {} }
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

// 연 쪽 자리. 항목 이름의 버튼으로 그 항목 창을 연다.
function setup(me: Me = student, extra: Record<string, Answer> = {}) {
  const answers = { 'PATCH /me': { body: me }, 'GET /departments': { body: departments }, ...extra }
  const calls = serve(answers)
  const onSaved = vi.fn()
  function Screen() {
    const sheet = useSheet<ProfileArgs>('profile')
    return (
      <main>
        {ITEMS.map((item) => (
          <button key={item} onClick={() => sheet.show({ item })}>
            {item}
          </button>
        ))}
        <ProfileSheet me={me} onSaved={onSaved} />
      </main>
    )
  }
  const router = createMemoryRouter([{ path: '/', element: <Screen /> }])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  const user = userEvent.setup()
  return {
    answers,
    router,
    user,
    onSaved,
    open: async (item: ProfileItem) => {
      await user.click(screen.getByRole('button', { name: item }))
      return screen.getByRole('dialog')
    },
    done: () => screen.getByRole('button', { name: '완료' }) as HTMLButtonElement,
    patches: () => calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body),
    closed: () => waitFor(() => expect(screen.queryByRole('dialog')).toBeNull()),
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const pressed = (el: HTMLElement, name: string) => within(el).getByRole('button', { name }).getAttribute('aria-pressed')
// 고르기 칸(combobox)은 단추라 보이는 글자가 지금 값이다
const valueOf = (el: HTMLElement, role: 'textbox' | 'combobox', name: string) => {
  const field = within(el).getByRole(role, { name })
  return role === 'combobox' ? field.textContent : (field as HTMLInputElement).value
}

test.each<[ProfileItem, Me, string, string | null, (d: HTMLElement) => void]>([
  ['name', student, '이름', '리뷰와 대화에 보이는 이름이에요', (d) => expect(valueOf(d, 'textbox', '이름')).toBe('홍길동')],
  ['is_intl', student, '신분', null, (d) => expect(pressed(d, '내국인')).toBe('true')],
  ['academic_status', student, '학사 상태', null, (d) => expect(valueOf(d, 'combobox', '졸업 예정 연도')).toBe('2027')],
  ['semesters_done', student, '이수 학기', '마친 학기 수예요. 학년은 여기서 계산돼요', (d) => expect(d.querySelector('.stepper b')!.textContent).toBe('6학기')],
  ['adm_year', student, '입학년도', '신입생·편입생 대상 프로그램을 가릴 때 써요', (d) => expect(valueOf(d, 'combobox', '입학년도')).toBe('2023')],
  ['gpa', student, '평균 학점', null, (d) => expect(valueOf(d, 'textbox', '평균 학점')).toBe('3.52')],
  [
    'credits',
    student,
    '직전 학기 이수학점',
    '바로 앞 학기에 들은 학점이에요. 지금까지 쌓은 총 학점이 아니에요. 장학금 가운데 직전 학기 이수학점 기준이 있는 것을 가릴 때 써요',
    (d) => expect(valueOf(d, 'textbox', '직전 학기 이수학점')).toBe('18'),
  ],
  ['langs', student, '어학 성적', null, (d) => expect(valueOf(d, 'textbox', 'TOEIC')).toBe('850')],
  ['topik', student, 'TOPIK', null, (d) => expect(pressed(d, '아직 없어요')).toBe('false')],
  ['income', student, '소득분위', '선택 입력이에요. 소득 기준이 있는 장학금을 가릴 때만 쓰고, 다른 사람에게 보이지 않아요', (d) => expect(valueOf(d, 'combobox', '소득분위')).toBe('3')],
  ['scholarships', student, '기존 수혜 장학금', '같이 받을 수 없는 장학금을 가릴 때 써요. 다른 사람에게 보이지 않아요', (d) => expect(pressed(d, '국가장학금')).toBe('true')],
  ['interests', student, '관심 분야', '맞춤 추천에만 써요', (d) => expect(pressed(d, '교내활동')).toBe('true')],
  ['purposes', student, '참여 목적', '맞춤 추천에만 써요', (d) => expect(pressed(d, '진로 탐색')).toBe('true')],
  [
    'rec',
    student,
    '맞춤 추천 기준',
    '맞춤 추천에만 써요. 관심 분야에 맞는 프로그램을 먼저, 참여 목적만 맞는 프로그램을 그다음에 추천해요',
    (d) => {
      expect(within(d).getByRole('group', { name: '관심 분야' })).toBeTruthy()
      expect(within(d).getByRole('group', { name: '참여 목적' })).toBeTruthy()
    },
  ],
  ['alum_adm', alumni, '입학년도', null, (d) => expect(valueOf(d, 'combobox', '입학년도')).toBe('2015')],
  [
    'alum_grad',
    alumni,
    '졸업 시기',
    null,
    (d) => {
      expect(valueOf(d, 'combobox', '졸업 연도')).toBe('2021')
      expect(valueOf(d, 'combobox', '졸업 달')).toBe('2월')
    },
  ],
])('%s 항목 창은 제목·안내·지금 값의 칸과 완료다', async (item, me, title, note, field) => {
  const { open } = setup(me)
  const dialog = await open(item)
  expect(dialog.getAttribute('aria-label')).toBe(title)
  expect(within(dialog).getByRole('heading', { name: title })).toBeTruthy()
  // 안내는 창의 설명이라 창에 들어갈 때 읽힌다(개인정보 안내)
  if (note) expect(screen.getByRole('dialog', { description: note })).toBe(dialog)
  else expect(dialog.querySelector('.sheet > p.label')).toBeNull()
  field(dialog)
  expect(within(dialog).getByRole('button', { name: '완료' })).toBeTruthy()
})

test('고르는 즉시 칸이 바뀌고, 완료로 닫을 때 바뀐 칸만 한 번 저장한 뒤 onSaved에 넘긴다', async () => {
  const { open, user, done, patches, onSaved, closed } = setup()
  const dialog = await open('rec')
  await user.click(within(dialog).getByRole('button', { name: '장학' }))
  await user.click(within(dialog).getByRole('button', { name: '교내활동' }))
  expect(pressed(dialog, '장학')).toBe('true')
  expect(pressed(dialog, '교내활동')).toBe('false')
  expect(patches()).toEqual([])

  await user.click(done())
  await closed()
  // 참여 목적은 바꾸지 않아 보내지 않는다
  await waitFor(() => expect(patches()).toEqual([{ me_id: student.id, interests: ['job', 'sch'] }]))
  expect(onSaved).toHaveBeenCalledExactlyOnceWith({ interests: ['job', 'sch'] })
})

test.each<[string, (s: ReturnType<typeof setup>) => Promise<unknown>]>([
  ['바깥', (s) => s.user.click(document.querySelector('.scrim')!)],
  ['Esc', (s) => s.user.keyboard('{Escape}')],
  ['휴대폰 뒤로', (s) => act(() => s.router.navigate(-1))],
])('%s로 닫아도 저장한다', async (_, close) => {
  const s = setup()
  const dialog = await s.open('name')
  const name = within(dialog).getByRole('textbox', { name: '이름' })
  await s.user.clear(name)
  await s.user.type(name, ' 김국민 ')
  await close(s)
  await s.closed()
  // 앞뒤 공백은 빼고 보낸다
  await waitFor(() => expect(s.patches()).toEqual([{ me_id: student.id, name: '김국민' }]))
})

test('아무것도 바꾸지 않고 닫으면 보내지 않는다', async () => {
  const { open, user, done, patches, onSaved, closed } = setup()
  let dialog = await open('purposes')
  // 눌렀다가 되돌려도 바뀐 것이 없다. 껐다 켜서 순서만 바뀐 것도 같다
  await user.click(within(dialog).getByRole('button', { name: '해외 경험' }))
  await user.click(within(dialog).getByRole('button', { name: '해외 경험' }))
  await user.click(within(dialog).getByRole('button', { name: '진로 탐색' }))
  await user.click(within(dialog).getByRole('button', { name: '진로 탐색' }))
  await user.click(done())
  await closed()
  dialog = await open('langs')
  await user.click(within(dialog).getByRole('button', { name: 'TOEIC' }))
  await user.click(within(dialog).getByRole('button', { name: 'TOEIC' }))
  await user.type(within(dialog).getByRole('textbox', { name: 'TOEIC' }), '850')
  await user.click(done())
  await closed()
  await open('name')
  await user.keyboard('{Escape}')
  await closed()
  expect(patches()).toEqual([])
  expect(onSaved).not.toHaveBeenCalled()
})

test.each<[string, Answer, string]>([
  ['500', { status: 500 }, '저장하지 못했어요. 다시 시도해 주세요'],
  ['422', { status: 422, body: { detail: [] } }, '입력한 값을 확인해 주세요'],
  ['409 account_changed', { status: 409, body: { detail: { code: 'account_changed' } } }, '다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요'],
  ['403 not_allowed', { status: 403, body: { detail: { code: 'not_allowed', field: 'department' } } }, '바꿀 수 없는 항목이에요'],
])('저장이 %s로 실패하면 토스트를 띄우고, 다시 열면 저장 전 값이다', async (_, answer, text) => {
  const { open, user, done, onSaved, closed } = setup(student, { 'PATCH /me': answer })
  let dialog = await open('scholarships')
  await user.click(within(dialog).getByRole('button', { name: '외부 장학금' }))
  await user.click(done())
  await closed()
  expect(await screen.findByText(text)).toBeTruthy()
  expect(onSaved).not.toHaveBeenCalled()

  dialog = await open('scholarships')
  expect(pressed(dialog, '외부 장학금')).toBe('false')
})

test.each<[ProfileItem, string, string, string]>([
  ['name', '이름', '', '이름을 적어 주세요'],
  ['gpa', '평균 학점', '4.6', '0.00부터 4.50까지, 소수 둘째 자리까지 적어 주세요'],
  ['langs', 'TOEIC', '995', '10점부터 990점까지 적어 주세요'],
])('%s 칸이 올바르지 않으면 빨간 안내와 흐린 완료이고, Esc로 닫으면 저장하지 않고 토스트다', async (item, label, typed, error) => {
  const { open, user, done, patches, closed } = setup()
  let dialog = await open(item)
  const input = within(dialog).getByRole('textbox', { name: label })
  await user.clear(input)
  if (typed) await user.type(input, typed)
  expect(within(dialog).getByText(error)).toBeTruthy()
  expect(done().disabled).toBe(true)

  await user.keyboard('{Escape}')
  await closed()
  expect(await screen.findByText('올바르지 않은 값이라 저장하지 않았어요')).toBeTruthy()
  expect(patches()).toEqual([])

  // 저장 전 값으로 돌아가 있다
  dialog = await open(item)
  expect(within(dialog).queryByText(error)).toBeNull()
})

test('신분을 바꾸면 새 신분에 없는 관심 분야를 지워 함께 보내고, onSaved로 신분이 바뀐 것을 알린다', async () => {
  const me = { ...student, student: { ...student.student!, interests: ['intl', 'job'] } }
  const { open, user, done, patches, onSaved, closed } = setup(me)
  const dialog = await open('is_intl')
  await user.click(within(dialog).getByRole('button', { name: '유학생' }))
  await user.click(done())
  await closed()
  await waitFor(() => expect(patches()).toEqual([{ me_id: student.id, is_intl: true, interests: ['job'] }]))
  // 연 쪽(마이페이지)이 받은 칸에 is_intl이 있으면 홈 걸러 보기를 비운다(F36)
  expect(onSaved).toHaveBeenCalledExactlyOnceWith({ is_intl: true, interests: ['job'] })
})

test('신분을 바꿨다가 되돌리면 관심 분야도 그대로라 보내지 않는다', async () => {
  const me = { ...student, student: { ...student.student!, interests: ['intl', 'job'] } }
  const { open, user, done, patches, closed } = setup(me)
  const dialog = await open('is_intl')
  await user.click(within(dialog).getByRole('button', { name: '유학생' }))
  await user.click(within(dialog).getByRole('button', { name: '내국인' }))
  await user.click(done())
  await closed()
  await open('interests')
  expect(pressed(screen.getByRole('dialog'), '국제교류')).toBe('true')
  expect(patches()).toEqual([])
})

test('학과 창은 목록을 받는 동안 불러오는 중이고, 실패하면 다시 시도할 수 있으며, 고른 학과를 저장한다', async () => {
  const { answers, open, user, done, patches, closed } = setup(student, { 'GET /departments': { status: 500 } })
  const dialog = await open('department')
  await user.click(await within(dialog).findByRole('button', { name: '다시 시도' }))
  answers['GET /departments'] = { body: departments }
  await user.click(await within(dialog).findByRole('button', { name: '다시 시도' }))
  await user.click(await within(dialog).findByRole('button', { name: '경영학부' }))
  expect(pressed(dialog, '경영학부')).toBe('true')
  await user.click(done())
  await closed()
  await waitFor(() => expect(patches()).toEqual([{ me_id: student.id, department: '경영학부' }]))
})

test('지난 졸업 예정 시점은 손대지 않으면 저장하지 않고, 달을 고치면 보이는 시점으로 저장한다', async () => {
  // 지난 시점은 졸업생으로 바꾸기를 묻는 데 쓰므로(3-16절) 열고 닫기만 해서는 옮기지 않는다
  // 지금을 한국 시각 2026-10-26으로 고정한다. 첫 시점은 2027년 2월이라 올해 2월·8월은 고를 수 없다.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
  const year = 2027
  const me = { ...student, student: { ...student.student!, grad_plan: { year: 2025, term: 8 as const } } }
  const { open, user, done, patches, closed } = setup(me)
  let dialog = await open('academic_status')
  expect(valueOf(dialog, 'combobox', '졸업 예정 연도')).toBe(String(year))
  // 이미 고른 '졸업예정'을 다시 눌러도 고친 것이 아니다
  await user.click(within(dialog).getByRole('button', { name: '졸업예정' }))
  await user.click(done())
  await closed()
  expect(patches()).toEqual([])

  // 칸에 보이는 연도를 그대로 다시 골라도 고친 것이 아니다
  dialog = await open('academic_status')
  await pickOption(user, within(dialog).getByRole('combobox', { name: '졸업 예정 연도' }), String(year))
  await user.click(done())
  await closed()
  expect(patches()).toEqual([])

  dialog = await open('academic_status')
  await pickOption(user, within(dialog).getByRole('combobox', { name: '졸업 예정 달' }), '2월')
  await user.click(done())
  await closed()
  await waitFor(() => expect(patches()).toEqual([{ me_id: student.id, grad_plan: { year, term: 2 } }]))
})

test('학과 목록이 401이면 다시 시도 대신 로그인으로 보낸다', async () => {
  const toLogin = vi.fn()
  onUnauthorized(toLogin)
  const { open } = setup(student, { 'GET /departments': { status: 401, body: { detail: { code: 'not_logged_in' } } } })
  await open('department')
  await waitFor(() => expect(toLogin).toHaveBeenCalledOnce())
})

test('학과 목록의 401이 로그인 풀림이 아니면 그 자리에 다시 시도를 둔다', async () => {
  const { open } = setup(student, { 'GET /departments': { status: 401 } })
  const dialog = await open('department')
  expect(await within(dialog).findByRole('button', { name: '다시 시도' })).toBeTruthy()
})

test('졸업생 졸업 시기는 연도와 달을 함께 저장한다', async () => {
  const { open, user, done, patches, closed } = setup(alumni)
  const dialog = await open('alum_grad')
  await pickOption(user, within(dialog).getByRole('combobox', { name: '졸업 달' }), '8월')
  await user.click(done())
  await closed()
  await waitFor(() => expect(patches()).toEqual([{ me_id: alumni.id, grad_term: 8 }]))
})

// 6-7절: 연 때의 계정 번호를 보낸다. 창을 연 뒤 내 정보를 다시 받아 번호가 바뀌어도 예전 계정의 값을 새 번호로 보내지 않는다.
test('창을 연 뒤 내 정보의 계정이 바뀌어도 창을 연 때의 번호를 보낸다', async () => {
  const calls = serve({ 'PATCH /me': { body: student }, 'GET /departments': { body: departments } })
  let reload!: () => void
  function Screen() {
    const [me, setMe] = useState(student)
    reload = () => setMe({ ...student, id: alumni.id })
    const sheet = useSheet<ProfileArgs>('profile')
    return (
      <main>
        <button onClick={() => sheet.show({ item: 'name' })}>name</button>
        <ProfileSheet me={me} onSaved={vi.fn()} />
      </main>
    )
  }
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: <Screen /> }])} />)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'name' }))
  const name = within(screen.getByRole('dialog')).getByRole('textbox', { name: '이름' })
  await user.clear(name)
  await user.type(name, '김국민')
  act(() => reload())
  await user.click(screen.getByRole('button', { name: '완료' }))
  await waitFor(() => expect(calls.filter((c) => c.key === 'PATCH /me').map((c) => c.body)).toEqual([{ me_id: student.id, name: '김국민' }]))
})

// ② 연 쪽 자리(front.md F35 ②, account 3-10절·8절). useProfileSheet로 열고 onPreview도 넘긴다.
function opener(me: Me, extra: Record<string, Answer> = {}) {
  const calls = serve({
    'PATCH /me': { body: me },
    'PUT /me/consents/opt_info': { body: me },
    'PUT /me/consents/opt_career': { body: me },
    'PUT /me/consents/alumni_share': { body: me },
    ...extra,
  })
  const onSaved = vi.fn()
  const onPreview = vi.fn()
  function Screen() {
    const show = useProfileSheet(me)
    return (
      <main>
        {[...ITEMS, 'career' as const].map((item) => (
          <button key={item} onClick={() => show(item)}>
            {item}
          </button>
        ))}
        <ProfileSheet me={me} onSaved={onSaved} onPreview={onPreview} />
      </main>
    )
  }
  render(
    <>
      <RouterProvider router={createMemoryRouter([{ path: '/', element: <Screen /> }])} />
      <Toaster />
    </>,
  )
  const user = userEvent.setup()
  return {
    user,
    onSaved,
    onPreview,
    open: (item: string) => user.click(screen.getByRole('button', { name: item })),
    dialog: (name?: string) => screen.getByRole('dialog', { name }),
    done: () => screen.getByRole('button', { name: '완료' }) as HTMLButtonElement,
    sent: (key: string) => calls.filter((c) => c.key === key).map((c) => c.body),
    closed: () => waitFor(() => expect(screen.queryByRole('dialog')).toBeNull()),
  }
}

afterEach(() => {
  vi.useRealTimers()
})

const INFO = '지원 조건 판단용 정보 수집·이용 동의(선택)'
const CAREER = '졸업생 경력 정보 수집·이용 동의(선택)'
const SHARE = '동문 정보 학과 제공 동의(선택)'
const noInfo: Me = {
  ...student,
  consents: { opt_info: false },
  student: { ...student.student!, gpa: null, credits: null, langs: {}, topik: null, income: null, scholarships: [] },
}
const shareOn: Me = { ...alumni, consents: { opt_career: true, alumni_share: true } }

test.each<ProfileItem>(['gpa', 'credits', 'langs', 'topik', 'income', 'scholarships'])(
  '동의하지 않은 재학생이 [선택] %s 항목을 열면 지원 조건 정보 본문 창이 먼저다',
  async (item) => {
    const s = opener(noInfo)
    await s.open(item)
    expect(s.dialog().getAttribute('aria-label')).toBe(INFO)
    expect(within(s.dialog()).getByRole('button', { name: '동의' })).toBeTruthy()
  },
)

test('[선택]이 아닌 항목은 동의하지 않았어도 바로 그 창이다', async () => {
  const s = opener(noInfo)
  await s.open('interests')
  expect(s.dialog().getAttribute('aria-label')).toBe('관심 분야')
})

test("본문 창의 '동의'가 저장되면 onSaved로 알리고 이어서 그 항목 창을 연다", async () => {
  const s = opener(noInfo)
  await s.open('gpa')
  await s.user.click(within(s.dialog()).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(s.dialog().getAttribute('aria-label')).toBe('평균 학점'))
  expect(s.sent('PUT /me/consents/opt_info')).toEqual([{ me_id: student.id, agreed: true }])
  // 값을 바꾸지 않았어도 동의만으로 판정이 바뀐다(8절)
  expect(s.onSaved).toHaveBeenCalledExactlyOnceWith({})

  await s.user.type(within(s.dialog()).getByRole('textbox', { name: '평균 학점' }), '3.8')
  await s.user.click(s.done())
  await s.closed()
  await waitFor(() => expect(s.sent('PATCH /me')).toEqual([{ me_id: student.id, gpa: 3.8 }]))
  expect(s.onSaved).toHaveBeenLastCalledWith({ gpa: 3.8 })
})

test('본문 창을 동의하지 않고 닫으면 항목 창을 열지 않는다', async () => {
  const s = opener(noInfo)
  await s.open('income')
  await s.user.keyboard('{Escape}')
  await s.closed()
  expect(s.sent('PUT /me/consents/opt_info')).toEqual([])
  expect(s.onSaved).not.toHaveBeenCalled()
})

test('동의를 저장하지 못하면 토스트를 띄우고 본문 창을 그대로 둔다', async () => {
  const s = opener(noInfo, { 'PUT /me/consents/opt_info': { status: 500 } })
  await s.open('langs')
  await s.user.click(within(s.dialog()).getByRole('button', { name: '동의' }))
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  expect(s.dialog().getAttribute('aria-label')).toBe(INFO)
  expect(s.onSaved).not.toHaveBeenCalled()
})

test('졸업생 경력 창은 제목·안내·지금 경력이고, 연차·이전 경력 자리에는 동문 정보 제공 안내다', async () => {
  const s = opener(alumni)
  await s.open('career')
  const d = screen.getByRole('dialog', { description: '이직하거나 상태가 바뀌면 여기서 바로 고쳐 주세요' })
  expect(d.getAttribute('aria-label')).toBe('경력')
  expect(within(d).getByRole('heading', { name: '경력' })).toBeTruthy()
  expect(pressed(d, '재직 중')).toBe('true')
  expect(within(d).getByText('연차·이전 경력은 동문 정보 학과 제공에도 동의하면 입력할 수 있어요')).toBeTruthy()
})

test('경력 정보에 동의하지 않은 졸업생은 그 본문 창이 먼저다', async () => {
  const me: Me = { ...alumni, consents: { opt_career: false, alumni_share: false }, alumni: { ...alumni.alumni!, career: null } }
  const s = opener(me)
  await s.open('career')
  expect(s.dialog().getAttribute('aria-label')).toBe(CAREER)
  await s.user.click(within(s.dialog()).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(s.dialog().getAttribute('aria-label')).toBe('경력'))
  expect(s.sent('PUT /me/consents/opt_career')).toEqual([{ me_id: alumni.id, agreed: true }])
})

test("경력 창의 '동의하기'는 동문 정보 제공 본문 창을 위에 열고, 동의하면 돌아와 연차를 받는다", async () => {
  const s = opener(alumni)
  await s.open('career')
  await s.user.click(within(s.dialog()).getByRole('button', { name: '동의하기' }))
  await s.user.click(within(s.dialog(SHARE)).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: SHARE })).toBeNull())
  expect(s.sent('PUT /me/consents/alumni_share')).toEqual([{ me_id: alumni.id, agreed: true }])
  expect(s.onSaved).toHaveBeenCalledExactlyOnceWith({})
  const d = s.dialog('경력')
  // 초점을 돌려받을 '동의하기'가 사라져서 안내로 옮긴다
  await waitFor(() => expect(document.activeElement).toBe(within(d).getByText('이직하거나 상태가 바뀌면 여기서 바로 고쳐 주세요')))
  await s.user.click(within(within(d).getByRole('group', { name: '연차' })).getByRole('button', { name: '4~7년 차' }))
  await s.user.click(s.done())
  await s.closed()
  await waitFor(() => expect(s.sent('PATCH /me')).toEqual([{ me_id: alumni.id, career: { ...alumni.alumni!.career, years: '4~7년 차' } }]))
})

test('학과가 없어 동문 정보 제공에 동의하지 못하면 그 토스트다', async () => {
  const s = opener(alumni, { 'PUT /me/consents/alumni_share': { status: 409, body: { detail: { code: 'no_department' } } } })
  await s.open('career')
  await s.user.click(within(s.dialog()).getByRole('button', { name: '동의하기' }))
  await s.user.click(within(s.dialog(SHARE)).getByRole('button', { name: '동의' }))
  expect(await screen.findByText('학과가 없어 동문 정보 제공에 동의할 수 없어요')).toBeTruthy()
  expect(s.onSaved).not.toHaveBeenCalled()
})

test("경력의 '기타' 글이 비면 완료가 흐리고, 앞뒤 공백을 빼고 빈 이전 경력은 null로 보낸다", async () => {
  const s = opener(shareOn)
  await s.open('career')
  const d = s.dialog()
  await pickOption(s.user, within(d).getByRole('combobox', { name: '업종' }), '기타')
  expect(s.done().disabled).toBe(true)
  await s.user.type(within(d).getByRole('textbox', { name: '기타 업종' }), '  핀테크 연구  ')
  expect(s.done().disabled).toBe(false)
  await s.user.click(within(d).getByRole('button', { name: '+ 이전 경력 추가 (선택)' }))
  await s.user.click(s.done())
  await s.closed()
  const career = { ...alumni.alumni!.career, industry: '기타', industry_etc: '핀테크 연구', prev: null }
  await waitFor(() => expect(s.sent('PATCH /me')).toEqual([{ me_id: alumni.id, career }]))
})

test('빈 경력에 이전 경력 칸만 열고 닫으면 경력은 그대로 비어 있어 보내지 않는다', async () => {
  const s = opener({ ...shareOn, alumni: { ...shareOn.alumni!, career: null } })
  await s.open('career')
  await s.user.click(within(s.dialog()).getByRole('button', { name: '+ 이전 경력 추가 (선택)' }))
  await s.user.click(s.done())
  await s.closed()
  expect(s.sent('PATCH /me')).toEqual([])
})

test('칩을 고를 때마다 저장 전 값과 달라진 칸으로 onPreview를 부른다', async () => {
  const s = opener(student)
  await s.open('rec')
  expect(s.onPreview).not.toHaveBeenCalled()
  await s.user.click(within(s.dialog()).getByRole('button', { name: '장학' }))
  expect(s.onPreview).toHaveBeenLastCalledWith({ interests: ['job', 'club', 'sch'] })
  await s.user.click(within(s.dialog()).getByRole('button', { name: '해외 경험' }))
  expect(s.onPreview).toHaveBeenLastCalledWith({ interests: ['job', 'club', 'sch'], purposes: ['진로 탐색', '프로젝트 경험', '해외 경험'] })
  // 되돌리면 달라진 칸이 없다
  await s.user.click(within(s.dialog()).getByRole('button', { name: '장학' }))
  await s.user.click(within(s.dialog()).getByRole('button', { name: '해외 경험' }))
  expect(s.onPreview).toHaveBeenLastCalledWith({})
  expect(s.onPreview).toHaveBeenCalledTimes(4)
})

test('글자 칸은 0.3초 멈춘 뒤 한 번 부르고, 올바르지 않은 값이면 저장된 값({})으로 돌린다', async () => {
  const s = opener(student)
  await s.open('gpa')
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const input = within(s.dialog()).getByRole('textbox', { name: '평균 학점' })
  fireEvent.change(input, { target: { value: '3.8' } })
  fireEvent.change(input, { target: { value: '3.85' } })
  act(() => vi.advanceTimersByTime(299))
  expect(s.onPreview).not.toHaveBeenCalled()
  act(() => vi.advanceTimersByTime(1))
  expect(s.onPreview).toHaveBeenCalledExactlyOnceWith({ gpa: 3.85 })
  // 틀린 값은 물을 수 없어, 앞서 넘긴 값의 판정이 남지 않게 저장된 값으로 돌린다
  fireEvent.change(input, { target: { value: '4.6' } })
  act(() => vi.advanceTimersByTime(299))
  expect(s.onPreview).toHaveBeenCalledOnce()
  act(() => vi.advanceTimersByTime(1))
  expect(s.onPreview).toHaveBeenCalledTimes(2)
  expect(s.onPreview).toHaveBeenLastCalledWith({})
})

test.each<[string, Record<string, Answer>, string]>([
  ['저장하지 못하면', { 'PATCH /me': { status: 500 } }, '3.8'],
  ['올바르지 않아 저장하지 않으면', {}, '4.6'],
])('%s 저장 전 값으로 돌아간 것을 onPreview({})로 알린다', async (_, extra, typed) => {
  const s = opener(student, extra)
  await s.open('gpa')
  const input = within(s.dialog()).getByRole('textbox', { name: '평균 학점' })
  await s.user.clear(input)
  await s.user.type(input, typed)
  await s.user.keyboard('{Escape}')
  await s.closed()
  await waitFor(() => expect(s.onPreview).toHaveBeenLastCalledWith({}))
  expect(s.onSaved).not.toHaveBeenCalled()
})
