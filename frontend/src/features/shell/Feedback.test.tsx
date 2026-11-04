import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { Toaster } from '../../components/Toast.tsx'
import { Feedback } from './Feedback.tsx'

// 피드백·문의 버튼과 창(front.md F81, v2-1106.md 3-8절, 시안 v2 fbFab·layer 'feedback'·fbSend).
afterEach(() => {
  vi.unstubAllGlobals()
})

type Call = { method: string; url: string; body?: unknown }

// 가짜 서버: 보내기는 answer를 준다(hold가 있으면 그것이 끝난 뒤). 부른 것은 calls에 남는다. root는 앱처럼 내 정보(번호 1024)를 준다.
function setup(answer: { status: number; body: unknown; hold?: Promise<void> } = { status: 201, body: { id: 31 } }) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit) => {
      calls.push({ method: init.method!, url, body: init.body && JSON.parse(init.body as string) })
      await answer.hold
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter([{ id: 'root', path: '/', loader: () => ({ id: 1024 }), element: <Feedback /> }], {
    hydrationData: { loaderData: { root: { id: 1024 } } },
  })
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  const user = userEvent.setup()
  const open = async () => {
    await user.click(screen.getByRole('button', { name: '피드백·문의 보내기' }))
    return within(await screen.findByRole('dialog', { name: '의견 보내기' }))
  }
  return { calls, user, open }
}

test('떠 있는 버튼을 누르면 의견 보내기 창이 열리고 처음은 피드백이다', async () => {
  const { open } = setup()
  const sheet = await open()
  expect(sheet.getByRole('button', { name: '피드백' }).getAttribute('aria-pressed')).toBe('true')
  expect(sheet.getByRole('button', { name: '문의사항' }).getAttribute('aria-pressed')).toBe('false')
  const area = sheet.getByRole('textbox', { name: '피드백 내용' })
  expect(area.getAttribute('placeholder')).toBe('좋았던 점, 불편했던 점, 바라는 기능을 편하게 적어 주세요')
  expect(area.getAttribute('maxLength')).toBe('1000')
})

test('문의사항을 고르면 칸 이름과 안내가 바뀐다', async () => {
  const { open, user } = setup()
  const sheet = await open()
  await user.click(sheet.getByRole('button', { name: '문의사항' }))
  expect(sheet.getByRole('textbox', { name: '문의사항 내용' }).getAttribute('placeholder')).toBe('궁금한 점을 적어 주세요. 답변은 알림으로 알려 드려요')
})

test('비었거나 빈칸만 있으면 보내지 않고 토스트다', async () => {
  const { open, user, calls } = setup()
  const sheet = await open()
  await user.type(sheet.getByRole('textbox'), '   ')
  await user.click(sheet.getByRole('button', { name: '보내기' }))
  await screen.findByText('내용을 적어 주세요')
  expect(calls).toEqual([])
  screen.getByRole('dialog', { name: '의견 보내기' })
})

test('피드백을 보내면 me_id를 쿼리에 싣고, 창을 닫고 고마움 토스트다', async () => {
  const { open, user, calls } = setup()
  const sheet = await open()
  await user.type(sheet.getByRole('textbox'), ' 알림이 좋아요 ')
  await user.click(sheet.getByRole('button', { name: '보내기' }))
  await screen.findByText('의견 고마워요. 더 나은 Konnect를 만드는 데 쓸게요')
  expect(calls).toEqual([{ method: 'POST', url: '/api/feedback?me_id=1024', body: { kind: 'feedback', body: '알림이 좋아요' } }])
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  // 다시 열면 칸은 비어 있다
  const again = await open()
  expect((again.getByRole('textbox') as HTMLTextAreaElement).value).toBe('')
})

test('문의를 보내면 kind가 inquiry이고 문의 토스트다', async () => {
  const { open, user, calls } = setup()
  const sheet = await open()
  await user.click(sheet.getByRole('button', { name: '문의사항' }))
  await user.type(sheet.getByRole('textbox'), '탈퇴는 어디서 하나요?')
  await user.click(sheet.getByRole('button', { name: '보내기' }))
  await screen.findByText('문의를 받았어요. 답변은 알림으로 알려 드려요')
  expect(calls[0].body).toEqual({ kind: 'inquiry', body: '탈퇴는 어디서 하나요?' })
})

test('하루 20번을 넘으면(429) 공통 토스트이고 적은 글과 창은 그대로다', async () => {
  const { open, user } = setup({ status: 429, body: { detail: { code: 'too_many' } } })
  const sheet = await open()
  await user.type(sheet.getByRole('textbox'), '한 번 더')
  await user.click(sheet.getByRole('button', { name: '보내기' }))
  await screen.findByText('요청을 처리하지 못했어요. 다시 시도해 주세요')
  screen.getByRole('dialog', { name: '의견 보내기' })
  expect((sheet.getByRole('textbox') as HTMLTextAreaElement).value).toBe('한 번 더')
})

test('취소로 닫아도 적던 글과 고른 종류는 남는다', async () => {
  const { open, user } = setup()
  const sheet = await open()
  await user.click(sheet.getByRole('button', { name: '문의사항' }))
  await user.type(sheet.getByRole('textbox'), '적던 글')
  await user.click(sheet.getByRole('button', { name: '취소' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  const again = await open()
  expect((again.getByRole('textbox', { name: '문의사항 내용' }) as HTMLTextAreaElement).value).toBe('적던 글')
})

test('보내는 동안에는 글을 고칠 수 없어, 응답 뒤 보낸 적 없는 글이 지워지지 않는다', async () => {
  let resolve!: () => void
  const hold = new Promise<void>((r) => (resolve = r))
  const { open, user, calls } = setup({ status: 201, body: { id: 31 }, hold })
  const sheet = await open()
  const area = () => sheet.getByRole('textbox') as HTMLTextAreaElement
  await user.type(area(), 'A')
  await user.click(sheet.getByRole('button', { name: '보내기' }))
  await waitFor(() => expect(calls.length).toBe(1))
  await user.type(area(), 'B')
  expect(area().value).toBe('A')
  resolve()
  await screen.findByText('의견 고마워요. 더 나은 Konnect를 만드는 데 쓸게요')
})
