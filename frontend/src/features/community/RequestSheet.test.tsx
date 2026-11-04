import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import { Toaster } from '../../components/Toast.tsx'
import person from '../../mocks/person.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { askPush } from '../notify/push.ts'
import { PersonSheet, usePersonSheet } from './PersonSheet.tsx'
import { useRequestSheet } from './RequestSheet.tsx'

// 대화 요청 창(front.md F53, community 3-9절, 6-12절, 6-13절).
// 휴대폰 알림 허락 묻기는 부른 순서만 본다(jsdom에는 Notification이 없다).
vi.mock('../notify/push.ts', async (actual) => ({ ...(await actual<typeof import('../notify/push.ts')>()), askPush: vi.fn() }))
const me = { id: 1024 }
afterEach(() => {
  vi.unstubAllGlobals()
  vi.mocked(askPush).mockClear()
  me.id = 1024
})

type Answer = { status?: number; body?: unknown; hold?: Promise<void> }
type Call = { method: string; url: string; body?: unknown }

const topics = {
  items: [
    { program_id: 41533, title: '겨울방학 IT 기업 현장실습생 모집', status: 'none' },
    { program_id: 41600, title: '경영정보학부 학술제', status: 'pending' },
    { program_id: 41601, title: '데이터 분석 공모전', status: 'declined' },
    { program_id: 41602, title: '해외 탐방 프로그램', status: 'connected' },
    { program_id: null, title: '기타 질문', status: 'none' },
  ],
}
const profile = { ...person, connected: false, button: { kind: 'request' } }

// 가짜 서버: 프로필은 profiles, 칩은 chips를 차례로(마지막 것은 계속), 보내기는 post를 준다. 부른 것은 calls에 남는다.
function setup({
  post = { status: 201, body: { id: 9010, status: 'pending' } },
  profiles = [{ body: profile }],
  chips = [{ body: topics }],
  reload = false,
}: { post?: Answer; profiles?: Answer[]; chips?: Answer[]; reload?: boolean } = {}) {
  const calls: Call[] = []
  const next = (list: Answer[]) => (list.length > 1 ? list.shift()! : list[0])
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit) => {
      calls.push({ method: init.method!, url, body: init.body && JSON.parse(init.body as string) })
      const a = init.method === 'POST' ? post : url.includes('/topics') ? next(chips) : next(profiles)
      await a.hold
      return new Response(JSON.stringify(a.body ?? {}), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  // 선배 목록처럼 프로그램을 골라 여는 버튼과 사람 프로필을 여는 버튼을 둔다. 대화 요청 창은 사람 프로필 창이 그린다.
  function Screen() {
    const openRequest = useRequestSheet()
    const openPerson = usePersonSheet()
    return (
      <main>
        <button onClick={() => openRequest({ id: 2048, name: '김선배', role: 'alumni' }, 41533)}>목록에서 요청</button>
        <button onClick={() => openPerson(2048)}>프로필 열기</button>
        <PersonSheet />
      </main>
    )
  }
  // root는 앱처럼 내 정보(번호 1024)를 준다. hydrationData라서 처음부터 있다. 창을 여는 옮기기마다 다시 받지 않고(창이 늦게 열린다),
  // reload면 router.revalidate()가 loader의 값(me.id)을 받는다.
  const router = createMemoryRouter(
    [{ id: 'root', path: '/', loader: () => ({ ...me }), shouldRevalidate: reload ? undefined : () => false, element: <Screen /> }],
    { hydrationData: { loaderData: { root: { ...me } } } },
  )
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  const user = userEvent.setup()
  const dialog = () => screen.findByRole('dialog', { name: '김선배 선배에게 무엇을 물어볼까요?' })
  return {
    router,
    calls,
    user,
    dialog,
    fromList: () => user.click(screen.getByRole('button', { name: '목록에서 요청' })),
    // 사람 프로필 창을 열고 '대화 요청'을 누른다.
    fromProfile: async () => {
      await clickRequest()
      return within(await dialog())
    },
    clickRequest,
  }
  async function clickRequest() {
    await user.click(screen.getByRole('button', { name: '프로필 열기' }))
    await user.click(await within(await screen.findByRole('dialog', { name: '김선배 프로필' })).findByRole('button', { name: '대화 요청' }))
  }
}

const NOT_FOUND = { status: 404, body: { detail: { code: 'person_not_found' } } }
const sendButton = (sheet: ReturnType<typeof within>) => sheet.getByRole('button', { name: '대화 요청 보내기' })

const chips = (sheet: ReturnType<typeof within>) =>
  within(sheet.getByRole('group', { name: '어떤 활동에 대한 질문인가요' }))
    .getAllByRole<HTMLButtonElement>('button')
    .map((b) => [b.textContent, b.getAttribute('aria-pressed'), b.disabled])

test('선배 목록에서 열면 그 프로그램이 골라져 있고, 이미 요청한 칩은 상태를 붙여 누를 수 없다', async () => {
  const s = setup()
  await s.fromList()
  const dialog = await s.dialog()
  const sheet = within(dialog)
  // 안내는 창을 열 때 제목 다음에 읽힌다.
  expect(document.getElementById(dialog.getAttribute('aria-describedby')!)?.textContent).toBe('상대가 질문을 보고 수락하면 대화가 시작돼요')
  await waitFor(() => expect(s.calls.map((c) => c.url)).toEqual(['/api/people/2048/topics']))
  expect(chips(sheet)).toEqual([
    ['겨울방학 IT 기업 현장실습생 모집', 'true', false],
    ['경영정보학부 학술제 · 수락 대기 중', 'false', true],
    ['데이터 분석 공모전 · 미수락', 'false', true],
    ['해외 탐방 프로그램 · 연결됨', 'false', true],
    ['기타 질문', 'false', false],
  ])
  const area = sheet.getByRole<HTMLTextAreaElement>('textbox', { name: '첫 질문' })
  expect(area.placeholder).toBe('궁금한 점을 적어 주세요')
  expect(area.maxLength).toBe(500)
  expect(sheet.getByRole('switch', { name: '익명으로 요청하기' }).getAttribute('aria-checked')).toBe('false')
  sheet.getByText('상대에게 내 이름이 보이지 않아요')
})

test("재학생에게 보내는 창은 제목이 '○○님에게'다(v2 callName)", async () => {
  const s = setup({ profiles: [{ body: { ...profile, person: { ...profile.person, role: 'student' } } }] })
  await s.user.click(screen.getByRole('button', { name: '프로필 열기' }))
  await s.user.click(await within(await screen.findByRole('dialog', { name: '김선배 프로필' })).findByRole('button', { name: '대화 요청' }))
  expect(await screen.findByRole('dialog', { name: '김선배님에게 무엇을 물어볼까요?' })).toBeTruthy()
})

test('추천 질문은 기타 질문이면 다른 넷이고, 누르면 첫 질문 칸을 그 문장으로 바꾸고 초점을 둔다', async () => {
  const s = setup()
  await s.fromList()
  const sheet = within(await s.dialog())
  const tips = () => within(sheet.getByRole('group', { name: '추천 질문' })).getAllByRole('button').map((b) => b.textContent)
  await sheet.findByRole('button', { name: '기타 질문' })
  expect(tips()).toEqual(['준비 기간은 얼마나 걸렸나요?', '선발에서 가장 중요했던 건 뭔가요?', '참여해서 가장 좋았던 점은요?', '다시 한다면 뭘 다르게 하시겠어요?'])
  await s.user.click(sheet.getByRole('button', { name: '기타 질문' }))
  expect(tips()).toEqual(['진로를 어떻게 정하셨나요?', '학교 다닐 때 가장 도움이 된 활동은 뭔가요?', '취업 준비는 언제부터 하셨나요?', '시간 관리는 어떻게 하셨나요?'])
  const area = sheet.getByRole('textbox', { name: '첫 질문' })
  await s.user.type(area, '먼저 쓴 글')
  await s.user.click(sheet.getByRole('button', { name: '시간 관리는 어떻게 하셨나요?' }))
  expect(area).toHaveProperty('value', '시간 관리는 어떻게 하셨나요?')
  expect(document.activeElement).toBe(area)
})

test("활동을 고르지 않았으면 토스트, 질문이 비었으면 그 칸에 초점과 '질문을 입력해 주세요'. 보내지 않는다", async () => {
  const s = setup()
  const sheet = await s.fromProfile()
  // 사람 프로필에서 열면 아무것도 골라져 있지 않다.
  await sheet.findByRole('button', { name: '기타 질문' })
  expect(chips(sheet).filter(([, pressed]) => pressed === 'true')).toEqual([])
  const area = sheet.getByRole('textbox', { name: '첫 질문' })
  await s.user.type(area, '궁금해요')
  await s.user.click(sheet.getByRole('button', { name: '대화 요청 보내기' }))
  await screen.findByText('어떤 활동에 대한 질문인지 골라 주세요')
  await s.user.click(sheet.getByRole('button', { name: '기타 질문' }))
  await s.user.clear(area)
  await s.user.type(area, '   ')
  await s.user.click(sheet.getByRole('button', { name: '대화 요청 보내기' }))
  await screen.findByText('질문을 입력해 주세요')
  expect(document.activeElement).toBe(area)
  expect(s.calls.filter((c) => c.method === 'POST')).toEqual([])
  expect(askPush).not.toHaveBeenCalled()
})

test("보내면 창을 닫고 '질문을 보냈어요', 프로필을 다시 받아 그 자리가 '수락 대기 중'이다", async () => {
  const s = setup({ profiles: [{ body: profile }, { body: { ...profile, button: { kind: 'pending' } } }] })
  const sheet = await s.fromProfile()
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '준비는 언제 시작하셨나요?')
  await s.user.click(await sheet.findByRole('button', { name: '겨울방학 IT 기업 현장실습생 모집' }))
  await s.user.click(sheet.getByRole('button', { name: '대화 요청 보내기' }))
  await screen.findByText('질문을 보냈어요')
  // 허락 묻기는 같은 누름 처리 안에서 POST보다 먼저 부르고 기다리지 않는다(3-9절, notify 3-7절).
  const fetchMock = vi.mocked(fetch)
  const post = fetchMock.mock.calls.findIndex(([, init]) => init?.method === 'POST')
  expect(vi.mocked(askPush).mock.calls).toEqual([['chat', 1024]])
  expect(vi.mocked(askPush).mock.invocationCallOrder[0]).toBeLessThan(fetchMock.mock.invocationCallOrder[post])
  expect(s.calls.find((c) => c.method === 'POST')).toEqual({
    method: 'POST',
    url: '/api/chat',
    body: { me_id: 1024, to_user: 2048, program_id: 41533, anon: false, question: '준비는 언제 시작하셨나요?' },
  })
  const profileSheet = within(screen.getByRole('dialog', { name: '김선배 프로필' }))
  expect(screen.getAllByRole('dialog')).toHaveLength(1)
  expect(await profileSheet.findByRole<HTMLButtonElement>('button', { name: '수락 대기 중' })).toHaveProperty('disabled', true)
})

test("익명으로 보내면 anon이 참이고 '익명으로 질문을 보냈어요'. 다시 열면 익명은 꺼져 있다", async () => {
  const s = setup()
  await s.fromList()
  let sheet = within(await s.dialog())
  await s.user.click(sheet.getByRole('switch', { name: '익명으로 요청하기' }))
  await s.user.click(await sheet.findByRole('button', { name: '기타 질문' }))
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '진로가 궁금해요')
  await s.user.click(sheet.getByRole('button', { name: '대화 요청 보내기' }))
  await screen.findByText('익명으로 질문을 보냈어요')
  expect(s.calls.find((c) => c.method === 'POST')?.body).toEqual({ me_id: 1024, to_user: 2048, program_id: null, anon: true, question: '진로가 궁금해요' })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  await s.fromList()
  sheet = within(await s.dialog())
  expect(sheet.getByRole('switch', { name: '익명으로 요청하기' }).getAttribute('aria-checked')).toBe('false')
  expect(sheet.getByRole('textbox', { name: '첫 질문' })).toHaveProperty('value', '')
})

test("409 already_requested면 '이미 이 활동으로 요청했어요', 창을 닫고 프로필 상태를 다시 받는다", async () => {
  const s = setup({ post: { status: 409, body: { detail: { code: 'already_requested' } } } })
  const sheet = await s.fromProfile()
  await s.user.click(await sheet.findByRole('button', { name: '기타 질문' }))
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '질문')
  await s.user.click(sheet.getByRole('button', { name: '대화 요청 보내기' }))
  await screen.findByText('이미 이 활동으로 요청했어요')
  await waitFor(() => expect(screen.getAllByRole('dialog').map((d) => d.getAttribute('aria-label'))).toEqual(['김선배 프로필']))
  await waitFor(() => expect(s.calls.filter((c) => c.url === '/api/people/2048')).toHaveLength(2))
})

test.each([
  [500, '저장하지 못했어요. 다시 시도해 주세요'],
  [400, '입력한 값을 확인해 주세요'],
  [422, '입력한 값을 확인해 주세요'],
])('보내기가 %s이면 창을 그대로 두고 토스트 %s. 보내는 동안은 버튼을 흐리되 초점은 그대로다', async (status, text) => {
  let done!: () => void
  const s = setup({ post: { status, body: { detail: { code: 'bad_topic' } }, hold: new Promise((r) => (done = r)) } })
  await s.fromList()
  const sheet = within(await s.dialog())
  await sheet.findByRole('button', { name: '기타 질문' })
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '질문')
  await s.user.click(sendButton(sheet))
  expect(sendButton(sheet).getAttribute('aria-disabled')).toBe('true')
  // 흐린 동안 다시 눌러도 두 번 보내지 않는다.
  await s.user.click(sendButton(sheet))
  done()
  await screen.findByText(text)
  expect(s.calls.filter((c) => c.method === 'POST')).toHaveLength(1)
  expect(sheet.getByRole('textbox', { name: '첫 질문' })).toHaveProperty('value', '질문')
  expect(sendButton(sheet).getAttribute('aria-disabled')).toBe('false')
  expect(document.activeElement).toBe(sendButton(sheet))
})

// me_id(6-13절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 질문이 새 계정의 이름으로 나가지 않는다.
test('409 account_changed면 창을 그대로 두고 "다른 계정으로 바뀌었어요. 화면을 새로 고쳐 주세요"다', async () => {
  const s = setup({ post: { status: 409, body: { detail: { code: 'account_changed' } } } })
  await s.fromList()
  const sheet = within(await s.dialog())
  await sheet.findByRole('button', { name: '기타 질문' })
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '질문')
  await s.user.click(sendButton(sheet))
  await screen.findByText(ACCOUNT_CHANGED)
  expect(screen.getAllByRole('dialog').map((d) => d.getAttribute('aria-label'))).toEqual(['김선배 선배에게 무엇을 물어볼까요?']) // 창이 그대로다
  expect(sheet.getByRole('textbox', { name: '첫 질문' })).toHaveProperty('value', '질문')
  expect(sendButton(sheet).getAttribute('aria-disabled')).toBe('false')
})

test('me_id는 창이 열릴 때의 계정 번호다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 번호를 싣는다', async () => {
  const s = setup({ reload: true })
  await s.fromList()
  const sheet = within(await s.dialog())
  await s.user.click(await sheet.findByRole('button', { name: '기타 질문' }))
  me.id = 2048
  await act(() => s.router.revalidate())
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '질문')
  await s.user.click(sendButton(sheet))
  await screen.findByText('질문을 보냈어요')
  expect(s.calls.find((c) => c.method === 'POST')?.body).toMatchObject({ me_id: 1024 })
})

test('칩을 받기 전에는 보내기를 흐리고, 눌러도 고르라는 토스트를 띄우지 않는다', async () => {
  let done!: () => void
  const s = setup({ chips: [{ body: topics, hold: new Promise((r) => (done = r)) }] })
  await s.fromList()
  const sheet = within(await s.dialog())
  sheet.getByText('불러오는 중이에요')
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '질문')
  expect(sendButton(sheet).getAttribute('aria-disabled')).toBe('true')
  await s.user.click(sendButton(sheet))
  expect(screen.queryByText('어떤 활동에 대한 질문인지 골라 주세요')).toBeNull()
  done()
  await waitFor(() => expect(sendButton(sheet).getAttribute('aria-disabled')).toBe('false'))
})

test("칩을 받지 못하면 그 자리에 '다시 시도'를 두고, 누르면 다시 받는다", async () => {
  const s = setup({ chips: [{ status: 500 }, { body: topics }] })
  await s.fromList()
  const sheet = within(await s.dialog())
  const retry = await sheet.findByRole('button', { name: '다시 시도' })
  // 칩이 없으면 미리 골라 열었어도 보내기를 흐리고 '골라 주세요'를 띄우지 않는다.
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '질문')
  expect(sendButton(sheet).getAttribute('aria-disabled')).toBe('true')
  await s.user.click(sendButton(sheet))
  expect(screen.queryByText('어떤 활동에 대한 질문인지 골라 주세요')).toBeNull()
  await s.user.click(retry)
  await sheet.findByRole('button', { name: '기타 질문' })
  expect(s.calls.filter((c) => c.url === '/api/people/2048/topics')).toHaveLength(2)
})

test.each([
  ['칩', { chips: [NOT_FOUND] }],
  ['보내기', { post: NOT_FOUND }],
])("%s에서 404면 토스트 '찾을 수 없는 사람이에요', 창을 닫고 프로필을 다시 받아 프로필 창도 닫는다", async (_, opts) => {
  const s = setup({ ...opts, profiles: [{ body: profile }, NOT_FOUND] })
  // 칩이 404면 창이 바로 닫혀 찾을 틈이 없다.
  if (!('post' in opts)) await s.clickRequest()
  else {
    const sheet = await s.fromProfile()
    await s.user.click(await sheet.findByRole('button', { name: '기타 질문' }))
    await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '질문')
    await s.user.click(sendButton(sheet))
  }
  await screen.findByText('찾을 수 없는 사람이에요')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(s.calls.filter((c) => c.url === '/api/people/2048')).toHaveLength(2)
})

test("'취소'는 창만 닫는다", async () => {
  const s = setup()
  await s.fromList()
  await s.user.click(within(await s.dialog()).getByRole('button', { name: '취소' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('보내는 동안 창을 닫았으면, 응답이 와도 다시 연 창은 닫지 않고 프로필만 다시 받는다', async () => {
  let done!: () => void
  const s = setup({ post: { status: 201, body: { id: 9010, status: 'pending' }, hold: new Promise((r) => (done = r)) } })
  let sheet = await s.fromProfile()
  await s.user.click(await sheet.findByRole('button', { name: '기타 질문' }))
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '질문')
  await s.user.click(sendButton(sheet))
  await s.user.keyboard('{Escape}')
  await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
  await s.user.click(within(screen.getByRole('dialog', { name: '김선배 프로필' })).getByRole('button', { name: '대화 요청' }))
  sheet = within(await s.dialog())
  await s.user.type(sheet.getByRole('textbox', { name: '첫 질문' }), '다시 쓰는 중')
  done()
  await screen.findByText('질문을 보냈어요')
  await waitFor(() => expect(s.calls.filter((c) => c.url === '/api/people/2048')).toHaveLength(2))
  expect(within(await s.dialog()).getByRole('textbox', { name: '첫 질문' })).toHaveProperty('value', '다시 쓰는 중')
  expect(screen.getAllByRole('dialog')).toHaveLength(2)
})
