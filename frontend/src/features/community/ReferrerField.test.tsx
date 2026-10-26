import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { Toaster } from '../../components/Toast.tsx'
import { ReferrerField } from './ReferrerField.tsx'

// 졸업생 온보딩의 추천인 칸(front.md F59, community 3-19절, 6-22절).
type Answer = { status?: number; body?: unknown; hold?: Promise<void> }
const ME = 2001 // 화면이 아는 내 계정 번호
const ONE = { items: [{ id: 3001, name: '김선배', department: '경영정보학부', adm_year: 2012 }], left: 9 }
const TWO = {
  items: [
    { id: 3001, name: '김선배', department: '경영정보학부', adm_year: 2012 },
    { id: 3002, name: '김선배', department: null, adm_year: 2012 },
  ],
  left: 8,
}

// 가짜 서버. 찾기마다 answers를 앞에서 하나씩 쓴다.
function setup(...answers: Answer[]) {
  const calls: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      expect(`${init?.method} ${/\/api(\/[^?]*)/.exec(input)?.[1]}`).toBe('POST /referrers/search')
      calls.push(JSON.parse(init?.body as string))
      const a = answers.shift() ?? {}
      await a.hold
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const onPick = vi.fn()
  const view = (meId: number) => (
    <>
      <ReferrerField meId={meId} onPick={onPick} />
      <Toaster />
    </>
  )
  const { rerender } = render(view(ME))
  return { calls, onPick, user: userEvent.setup(), changeMe: (meId: number) => rerender(view(meId)) }
}

const adm = () => screen.getByRole<HTMLInputElement>('textbox', { name: '추천인 입학년도' })
const name = () => screen.getByRole<HTMLInputElement>('textbox', { name: '추천인 이름' })
const find = () => screen.getByRole<HTMLButtonElement>('button', { name: /^(다시 )?찾기$/ })

async function fill(user: ReturnType<typeof userEvent.setup>, year = '2012', who = '김선배') {
  await user.type(adm(), year)
  await user.type(name(), who)
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('제목·칸 이름·자리표시·안내가 있고, 네 자리와 이름을 다 채워야 찾기를 누를 수 있다', async () => {
  const { user } = setup()
  expect(screen.getByRole('heading', { name: '추천인 (선택)' })).toBeTruthy()
  expect(screen.getByRole('group', { name: '추천인의 입학년도 / 이름' })).toBeTruthy()
  expect(adm().placeholder).toBe('예: 2012')
  expect(adm().maxLength).toBe(4)
  expect(name().placeholder).toBe('예: 김선배')
  expect(name().maxLength).toBe(20)
  expect(screen.getByText('이 앱을 알려 준 사람이 있다면 적어 주세요')).toBeTruthy()

  expect(find().disabled).toBe(true)
  // 숫자 칸은 숫자만 받는다
  await user.type(adm(), '20a1')
  expect(adm().value).toBe('201')
  await user.type(name(), '김선배')
  expect(find().disabled).toBe(true)
  await user.type(adm(), '2')
  expect(find().disabled).toBe(false)
  // 빈칸만 있는 이름은 빈 칸이다
  await user.clear(name())
  await user.type(name(), '  ')
  expect(find().disabled).toBe(true)
})

test("한 명이면 바로 골라 '✓ 이름 · 학과 nn학번 졸업'이고, 버튼은 '다시 찾기'다", async () => {
  const { calls, onPick, user } = setup({ body: ONE })
  await fill(user, '2012', ' 김선배 ')
  expect(find().textContent).toBe('찾기')
  await user.click(find())
  expect(await screen.findByText('✓ 김선배 · 경영정보학부 12학번 졸업')).toBeTruthy()
  // 이름은 앞뒤 빈칸을 빼고 본문으로 보낸다(4-8절)
  expect(calls).toEqual([{ me_id: ME, adm_year: 2012, name: '김선배' }])
  expect(onPick).toHaveBeenLastCalledWith(3001)
  expect(find().textContent).toBe('다시 찾기')
})

test('여럿이면 학과·학번 목록에서 고르고, 고르면 목록을 닫고 다시 찾기에 초점을 둔다', async () => {
  const { onPick, user } = setup({ body: TWO })
  await fill(user)
  await user.click(find())
  // 학과가 없으면 학번만이다
  await screen.findByRole('button', { name: '김선배 · 경영정보학부 12학번 졸업' })
  expect(onPick).not.toHaveBeenCalledWith(expect.any(Number))
  expect(find().textContent).toBe('찾기')

  await user.click(screen.getByRole('button', { name: '김선배 · 12학번 졸업' }))
  expect(screen.getByText('✓ 김선배 · 12학번 졸업')).toBeTruthy()
  expect(screen.queryByRole('button', { name: '김선배 · 경영정보학부 12학번 졸업' })).toBeNull()
  expect(onPick).toHaveBeenLastCalledWith(3002)
  expect(find().textContent).toBe('다시 찾기')
  expect(document.activeElement).toBe(find())
})

test('없으면 빨간 "가입한 졸업생 중에서 찾을 수 없어요"이고 고른 사람이 없다', async () => {
  const { onPick, user } = setup({ body: { items: [], left: 9 } })
  await fill(user)
  await user.click(find())
  const msg = await screen.findByText('가입한 졸업생 중에서 찾을 수 없어요')
  expect(msg.className).toContain('field-err')
  expect(onPick).not.toHaveBeenCalledWith(expect.any(Number))
})

test('칸을 고치면 고른 추천인과 찾은 결과를 지운다', async () => {
  const { onPick, user } = setup({ body: ONE }, { body: { items: [], left: 8 } })
  await fill(user)
  await user.click(find())
  await screen.findByText('✓ 김선배 · 경영정보학부 12학번 졸업')
  await user.type(name(), '님')
  expect(onPick).toHaveBeenLastCalledWith(null)
  expect(screen.queryByText(/✓/)).toBeNull()
  expect(find().textContent).toBe('찾기')

  await user.click(find())
  await screen.findByText('가입한 졸업생 중에서 찾을 수 없어요')
  await user.type(adm(), '{Backspace}')
  expect(screen.queryByText('가입한 졸업생 중에서 찾을 수 없어요')).toBeNull()
})

test('다시 찾기는 고른 사람을 지우고 한 번 더 찾는다', async () => {
  const { calls, onPick, user } = setup({ body: ONE }, { body: TWO })
  await fill(user)
  await user.click(find())
  await screen.findByText('✓ 김선배 · 경영정보학부 12학번 졸업')
  await user.click(find())
  await screen.findByRole('button', { name: '김선배 · 12학번 졸업' })
  expect(calls).toHaveLength(2)
  expect(onPick).toHaveBeenLastCalledWith(null)
  expect(screen.queryByText(/✓/)).toBeNull()
})

test('오늘 10번을 넘으면(429) 안내와 흐린 찾기이고, 칸을 고쳐도 더 찾지 않는다', async () => {
  const { calls, user } = setup({ status: 429, body: { detail: { code: 'search_limit' } } })
  await fill(user)
  await user.click(find())
  expect(await screen.findByText('오늘은 더 찾을 수 없어요. 추천인 없이 시작할 수 있어요')).toBeTruthy()
  // 누른 버튼의 초점을 지키려고 aria-disabled로 흐린다
  expect(find().getAttribute('aria-disabled')).toBe('true')
  expect(document.activeElement).toBe(find())
  await user.click(find())
  await user.type(name(), '님')
  expect(find().getAttribute('aria-disabled')).toBe('true')
  await user.click(find())
  expect(calls).toHaveLength(1)
  expect(screen.getByText('오늘은 더 찾을 수 없어요. 추천인 없이 시작할 수 있어요')).toBeTruthy()
})

// me_id(6-22절). 칸이 붙을 때의 계정 번호를 싣는다. 그 뒤 화면의 계정이 바뀌어도 새 번호로 옛 입력을 보내지 않는다.
test('칸이 붙을 때 잡은 계정 번호를 me_id로 싣고, 그 뒤 meId가 바뀌어도 그대로다', async () => {
  const { calls, changeMe, user } = setup({ body: ONE })
  changeMe(ME + 1)
  await fill(user)
  await user.click(find())
  await screen.findByText('✓ 김선배 · 경영정보학부 12학번 졸업')
  expect(calls).toEqual([{ me_id: ME, adm_year: 2012, name: '김선배' }])
})

test('다른 계정으로 바뀌었으면(409) 그 토스트이고, 찾은 것도 막힌 것도 없다', async () => {
  const { onPick, user } = setup({ status: 409, body: { detail: { code: 'account_changed' } } })
  await fill(user)
  await user.click(find())
  expect(await screen.findByText('다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요')).toBeTruthy()
  expect(onPick).not.toHaveBeenCalledWith(expect.any(Number))
  // 10번을 넘은 것(429)이 아니므로 안내도 흐린 찾기도 없다
  expect(screen.queryByText('오늘은 더 찾을 수 없어요. 추천인 없이 시작할 수 있어요')).toBeNull()
  expect(find().getAttribute('aria-disabled')).toBe('false')
})

test('서버에 닿지 못하면 공통 토스트다', async () => {
  const { onPick, user } = setup({ status: 500 })
  await fill(user)
  await user.click(find())
  expect(await screen.findByText('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')).toBeTruthy()
  expect(onPick).not.toHaveBeenCalledWith(expect.any(Number))
  expect(find().getAttribute('aria-disabled')).toBe('false')
})

test('찾는 동안 칸을 고치면 늦게 온 결과는 버린다', async () => {
  let release!: () => void
  const hold = new Promise<void>((resolve) => (release = resolve))
  const { onPick, user } = setup({ body: ONE, hold }, { body: { items: [], left: 8 } })
  await fill(user)
  await user.click(find())
  // 찾는 동안은 다시 누를 수 없다
  expect(find().getAttribute('aria-disabled')).toBe('true')
  await user.type(name(), '님')
  // 고친 칸으로는 다시 찾을 수 있다. 앞 결과가 먼저 와도 버린다
  await waitFor(() => expect(find().getAttribute('aria-disabled')).toBe('false'))
  release()
  await user.click(find())
  await screen.findByText('가입한 졸업생 중에서 찾을 수 없어요')
  expect(screen.queryByText(/✓/)).toBeNull()
  expect(onPick).not.toHaveBeenCalledWith(3001)
})
