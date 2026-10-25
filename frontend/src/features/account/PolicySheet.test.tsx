import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { Me } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import alumniJson from '../../mocks/profile-alumni.json'
import profile from '../../mocks/profile.json'
import { PolicyRows } from './MyPage.tsx'
import { TERMS } from './terms.ts'

// 약관 및 정책 창과 동의 거두기(front.md F38, account 3-11절, 3-12절, 6-8절).
const student = profile as Me
const alumni = alumniJson as Me
const SHARE = '[선택] 경영정보학부 행사·동문 초청 안내를 위한 동문 정보 제공'

type Answer = { status?: number; body?: unknown }

// 가짜 서버. 표에 없는 요청은 내 정보를 돌려준다.
function setup(me: Me, answers: Record<string, Answer> = {}, onReload = vi.fn(async () => {})) {
  const calls: { key: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const key = `${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`
      calls.push({ key, body: init?.body ? JSON.parse(init.body as string) : undefined })
      const a = answers[key] ?? { body: me }
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter([{ path: '/', element: <PolicyRows me={me} onReload={onReload} /> }])
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  const user = userEvent.setup()
  const open = async () => {
    await user.click(screen.getByRole('button', { name: '약관 및 정책' }))
    return screen.getByRole('dialog', { name: '약관 및 정책' })
  }
  return { calls, onReload, user, open }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

// [선택] 줄. 이름 버튼(아래 작은 글씨가 지금 상태)과 오른쪽 글자 버튼이다.
const optRow = (label: string) => screen.getByText(label).closest('.set-row') as HTMLElement
const status = (label: string) => optRow(label).querySelector('small')!.textContent
const action = (label: string) => within(optRow(label)).getAllByRole('button').at(-1)!

test('재학생: 약관 보기, 처리방침 보기, 지원 조건 판단용 정보 줄', async () => {
  const { open } = setup(student)
  const dialog = await open()
  expect(within(dialog).getByRole('button', { name: '서비스 이용약관' })).toBeTruthy()
  expect(within(dialog).getByRole('button', { name: '개인정보 처리방침' })).toBeTruthy()
  expect(status('[선택] 지원 조건 판단용 정보 수집')).toBe('동의함')
  expect(action('[선택] 지원 조건 판단용 정보 수집').textContent).toBe('동의 거두기')
  expect(within(dialog).queryByText('[선택] 졸업생 경력 정보 수집')).toBeNull()
})

test('졸업생: 경력 정보와 학과 이름이 든 동문 정보 제공 줄', async () => {
  const { open } = setup(alumni)
  await open()
  expect(status('[선택] 졸업생 경력 정보 수집')).toBe('동의함')
  expect(action('[선택] 졸업생 경력 정보 수집').textContent).toBe('동의 거두기')
  expect(status(SHARE)).toBe('동의 안 함')
  expect(action(SHARE).textContent).toBe('동의하기')
  expect(screen.queryByText('[선택] 지원 조건 판단용 정보 수집')).toBeNull()
})

test('학과가 없는 졸업생은 동문 정보 제공의 동의하기가 흐리고 안내가 보인다(DIFF-236)', async () => {
  const { open } = setup({ ...alumni, department: null })
  await open()
  const row = screen.getByText('학과가 없어 받을 곳을 정할 수 없어요').closest('.set-row') as HTMLElement
  const agree = within(row).getByRole('button', { name: '동의하기' }) as HTMLButtonElement
  expect(agree.disabled).toBe(true)
})

test('학과가 없어도 이미 동의했으면 동문 정보 제공의 동의를 거둘 수 있다', async () => {
  const { open } = setup({ ...alumni, department: null, consents: { opt_career: true, alumni_share: true } })
  await open()
  const off = action('[선택] 학과 행사·동문 초청 안내를 위한 동문 정보 제공') as HTMLButtonElement
  expect(off.textContent).toBe('동의 거두기')
  expect(off.disabled).toBe(false)
  expect(screen.queryByText('학과가 없어 받을 곳을 정할 수 없어요')).toBeNull()
})

test('[선택] 줄은 신분대로 그리고, 모르는 동의 열쇠는 그리지 않는다', async () => {
  const { open } = setup({ ...student, consents: { opt_info: true, unknown: true } })
  const dialog = await open()
  expect(dialog.querySelectorAll('.pol-row')).toHaveLength(1)
})

test('약관·처리방침 보기는 닫기만 있는 본문 창이다', async () => {
  const { user, open } = setup(student)
  const dialog = await open()
  await user.click(within(dialog).getByRole('button', { name: '서비스 이용약관' }))
  const terms = screen.getByRole('dialog', { name: TERMS.service.title })
  expect(within(terms).getByRole('button', { name: '닫기' })).toBeTruthy()
  expect(within(terms).queryByRole('button', { name: '동의' })).toBeNull()
  await user.click(within(terms).getByRole('button', { name: '닫기' }))
  await user.click(within(dialog).getByRole('button', { name: '개인정보 처리방침' }))
  expect(screen.getByRole('dialog', { name: TERMS.privacy.title })).toBeTruthy()
})

test('이름을 누르면 본문 창이다. 동의했으면 닫기만, 동의하지 않았으면 동의가 있다', async () => {
  const { user, open } = setup(alumni)
  await open()
  await user.click(within(optRow('[선택] 졸업생 경력 정보 수집')).getAllByRole('button')[0])
  const career = screen.getByRole('dialog', { name: TERMS.opt_career.title })
  expect(within(career).queryByRole('button', { name: '동의' })).toBeNull()
  await user.click(within(career).getByRole('button', { name: '닫기' }))
  await user.click(within(optRow(SHARE)).getAllByRole('button')[0])
  const share = screen.getByRole('dialog', { name: TERMS.alumni_share.title })
  expect(within(share).getByRole('button', { name: '동의' })).toBeTruthy()
})

test.each<[string, Me, string, string]>([
  [
    'opt_info',
    student,
    '[선택] 지원 조건 판단용 정보 수집',
    '입력한 학점·어학·소득분위·장학금이 지워지고, 그 조건이 있는 프로그램은 담당자 문의 필요로 보여요',
  ],
  ['opt_career', alumni, '[선택] 졸업생 경력 정보 수집', '입력한 경력이 모두 지워져요'],
  [
    'alumni_share',
    { ...alumni, consents: { opt_career: true, alumni_share: true } },
    SHARE,
    '그 뒤로는 학과에 주지 않고, 이미 받은 학과에는 지우도록 요청해요. 입력한 연차·이전 경력도 지워져요',
  ],
])('%s 동의 거두기: 확인 창 → PUT agreed false → 토스트와 다시 받기', async (kind, me, label, message) => {
  const { user, open, calls, onReload } = setup(me)
  await open()
  await user.click(action(label))
  const confirm = screen.getByRole('dialog', { name: '동의를 거둘까요?' })
  expect(within(confirm).getByText(message)).toBeTruthy()
  expect(within(confirm).getByRole('button', { name: '취소' })).toBeTruthy()
  const off = within(confirm).getByRole('button', { name: '동의 거두기' })
  expect(off.className).toContain('danger')
  await user.click(off)
  expect(await screen.findByText('동의를 거뒀어요')).toBeTruthy()
  expect(calls.filter((c) => c.key.startsWith('PUT'))).toEqual([{ key: `PUT /me/consents/${kind}`, body: { me_id: me.id, agreed: false } }])
  expect(onReload).toHaveBeenCalledTimes(1)
  await waitFor(() => expect(screen.queryByRole('dialog', { name: '동의를 거둘까요?' })).toBeNull())
})

// 다시 받기가 실패하면 마이페이지가 오류 화면으로 바뀌어 창을 닫지 못하고 기록이 남는다(ConfirmDialog 머리 주석).
test('거둔 뒤 다시 받기를 기다리지 않고 확인 창을 닫는다', async () => {
  const { user, open, onReload } = setup(student, {}, vi.fn(() => new Promise<void>(() => {})))
  await open()
  await user.click(action('[선택] 지원 조건 판단용 정보 수집'))
  await user.click(within(screen.getByRole('dialog', { name: '동의를 거둘까요?' })).getByRole('button', { name: '동의 거두기' }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: '동의를 거둘까요?' })).toBeNull())
  expect(onReload).toHaveBeenCalledTimes(1)
})

test('동의한 뒤 다시 받기를 기다리지 않고 본문 창을 닫는다', async () => {
  const { user, open } = setup(alumni, {}, vi.fn(() => new Promise<void>(() => {})))
  await open()
  await user.click(action(SHARE))
  await user.click(within(screen.getByRole('dialog', { name: TERMS.alumni_share.title })).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: TERMS.alumni_share.title })).toBeNull())
})

test('취소하면 보내지 않는다', async () => {
  const { user, open, calls } = setup(student)
  await open()
  await user.click(action('[선택] 지원 조건 판단용 정보 수집'))
  await user.click(screen.getByRole('button', { name: '취소' }))
  expect(calls.filter((c) => c.key.startsWith('PUT'))).toEqual([])
})

test('거두지 못하면 확인 창을 두고 토스트다', async () => {
  const { user, open, onReload } = setup(student, { 'PUT /me/consents/opt_info': { status: 500 } })
  await open()
  await user.click(action('[선택] 지원 조건 판단용 정보 수집'))
  await user.click(within(screen.getByRole('dialog', { name: '동의를 거둘까요?' })).getByRole('button', { name: '동의 거두기' }))
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  expect(screen.getByRole('dialog', { name: '동의를 거둘까요?' })).toBeTruthy()
  expect(onReload).not.toHaveBeenCalled()
})

test('동의하기 → 본문 창의 동의 → PUT agreed true → 다시 받기', async () => {
  const { user, open, calls, onReload } = setup(alumni)
  await open()
  await user.click(action(SHARE))
  const share = screen.getByRole('dialog', { name: TERMS.alumni_share.title })
  await user.click(within(share).getByRole('button', { name: '동의' }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: TERMS.alumni_share.title })).toBeNull())
  expect(calls.filter((c) => c.key.startsWith('PUT'))).toEqual([{ key: 'PUT /me/consents/alumni_share', body: { me_id: alumni.id, agreed: true } }])
  expect(onReload).toHaveBeenCalledTimes(1)
  expect(screen.getByRole('dialog', { name: '약관 및 정책' })).toBeTruthy()
})

test('학과가 없어 동의하지 못하면(409 no_department) 토스트이고 본문 창을 둔다', async () => {
  const { user, open, onReload } = setup(alumni, { 'PUT /me/consents/alumni_share': { status: 409, body: { detail: { code: 'no_department' } } } })
  await open()
  await user.click(action(SHARE))
  await user.click(within(screen.getByRole('dialog', { name: TERMS.alumni_share.title })).getByRole('button', { name: '동의' }))
  expect(await screen.findByText('학과가 없어 동문 정보 제공에 동의할 수 없어요')).toBeTruthy()
  expect(screen.getByRole('dialog', { name: TERMS.alumni_share.title })).toBeTruthy()
  expect(onReload).not.toHaveBeenCalled()
})

test('다른 계정으로 바뀌었으면(409 account_changed) 토스트이고 본문 창을 둔다', async () => {
  const { user, open, onReload } = setup(alumni, { 'PUT /me/consents/alumni_share': { status: 409, body: { detail: { code: 'account_changed' } } } })
  await open()
  await user.click(action(SHARE))
  await user.click(within(screen.getByRole('dialog', { name: TERMS.alumni_share.title })).getByRole('button', { name: '동의' }))
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect(screen.getByRole('dialog', { name: TERMS.alumni_share.title })).toBeTruthy()
  expect(onReload).not.toHaveBeenCalled()
})

test('다른 계정으로 바뀌었으면(409 account_changed) 거두지 않고 확인 창을 둔다', async () => {
  const on = { ...alumni, consents: { opt_career: true, alumni_share: true } }
  const { user, open, onReload } = setup(on, { 'PUT /me/consents/alumni_share': { status: 409, body: { detail: { code: 'account_changed' } } } })
  await open()
  await user.click(action(SHARE))
  await user.click(within(screen.getByRole('dialog', { name: '동의를 거둘까요?' })).getByRole('button', { name: '동의 거두기' }))
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect(screen.getByRole('dialog', { name: '동의를 거둘까요?' })).toBeTruthy()
  expect(screen.queryByText('동의를 거뒀어요')).toBeNull()
  expect(onReload).not.toHaveBeenCalled()
})
