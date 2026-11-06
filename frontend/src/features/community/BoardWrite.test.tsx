import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { BoardList, BoardPost, Me } from '../../api/types.ts'
import { Toaster } from '../../components/Toast.tsx'
import konnect from '../../mocks/board-konnect.json'
import creditsEmpty from '../../mocks/board-credits-empty.json'
import news from '../../mocks/board-news.json'
import alumni from '../../mocks/profile-alumni.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { BoardPage } from './Board.tsx'

// Board 글쓰기 창(front.md F72, 시안 v2 boardWrite 3524~3535·boardPost 3851~3854, v2-1106 3-4절·4절).
const ME = alumni as Me
const KONNECT = konnect as BoardList
const NEWS = news as BoardList

afterEach(() => vi.unstubAllGlobals())

type Answer = { status?: number; body: unknown }
const json = (body: unknown, status = 200): Answer => ({ status, body })

// 가짜 서버. 부른 방법과 주소(쿼리 포함)를 calls에, POST 본문을 bodies에 남긴다.
function open(answer: (method: string, url: string) => Answer | Promise<Answer>) {
  const calls: string[] = []
  const bodies: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const url = input.replace(/^.*\/api/, '')
      // Notice의 졸업 정보는 calls에 남기지 않고 빈 값을 준다(칸 없음, GradCredits.test.tsx가 본다).
      if (url !== '/board/credits') calls.push(`${method} ${url}`)
      const a = url === '/board/credits' ? json(creditsEmpty) : await answer(method, url)
      if (init?.body) bodies.push(JSON.parse(String(init.body)))
      return new Response(JSON.stringify(a.body), { status: a.status ?? 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const router = createMemoryRouter([{ path: '/board', element: <BoardPage data={KONNECT} me={ME} /> }], { initialEntries: ['/board'] })
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { calls, bodies }
}

// 올린 글을 맨 앞에 붙인 목록(서버가 다시 준 값)
const mine = (base: BoardList, p: Partial<BoardPost>): BoardList => ({ items: [{ ...base.items[0], id: 3000, mine: true, ...p }, ...base.items] })

const dialog = () => screen.getByRole('dialog')
const groupButtons = (name: string) =>
  within(within(dialog()).getByText(name, { selector: '.label' }).parentElement!)
    .getAllByRole('button')
    .map((b) => `${b.textContent}${b.getAttribute('aria-pressed') === 'true' ? '*' : ''}`)
const toastText = () => screen.getByRole('status').textContent
const write = () => userEvent.click(screen.getByRole('button', { name: '＋ 글쓰기' }))

test('Konnect Board에서 열면 Konnect Board에 올리기이고 행사로 시작한다. 세부·대상 칩이 있다', async () => {
  open(() => json(KONNECT))
  await write()
  expect(within(dialog()).getByRole('heading').textContent).toBe('Konnect Board에 올리기')
  expect(groupButtons('종류')).toEqual(['행사*', '채용', '선후배 모임'])
  expect(groupButtons('세부')).toEqual(['특강*', '멘토링', '네트워킹', '기타'])
  expect(groupButtons('대상')).toEqual(['재학생', '졸업생', '누구나*'])
  expect((within(dialog()).getByLabelText('일시·장소') as HTMLInputElement).placeholder).toBe('예: 12/13(토) 19:00 · 정릉')
  expect((within(dialog()).getByLabelText('제목') as HTMLInputElement).placeholder).toBe('예: ITIS 현직자 특강')
  expect((within(dialog()).getByLabelText('내용') as HTMLTextAreaElement).placeholder).toBe('무엇을 하는지, 신청 방법을 적어 주세요')
})

test('종류를 선후배 모임으로 바꾸면 학회 칩이고 대상이 없다', async () => {
  open(() => json(KONNECT))
  await write()
  await userEvent.click(within(dialog()).getByRole('button', { name: '선후배 모임' }))
  expect(groupButtons('학회 (참여 조건)')).toEqual(['학회 상관없이*', 'E-bizen', 'ITIS', 'SITA', 'X-ville', '한사랑'])
  expect(within(dialog()).queryByText('대상')).toBeNull()
  expect((within(dialog()).getByLabelText('제목') as HTMLInputElement).placeholder).toBe('예: ITIS 선후배 저녁 모임')
  expect((within(dialog()).getByLabelText('내용') as HTMLTextAreaElement).placeholder).toBe('어떤 자리인지, 무엇을 하는지 적어 주세요')
})

test('행사는 대상과 함께, 선후배 모임은 대상 없이 올리고 학회 상관없이는 누구나로 보낸다', async () => {
  const { bodies } = open((method) => (method === 'POST' ? json({ id: 3000 }, 201) : json(KONNECT)))
  const fill = async (title: string) => {
    await userEvent.type(within(dialog()).getByLabelText('제목'), title)
    await userEvent.type(within(dialog()).getByLabelText('내용'), '내용')
    await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
    await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  }
  await write()
  await userEvent.click(within(dialog()).getByRole('button', { name: '멘토링' }))
  await userEvent.click(within(dialog()).getByRole('button', { name: '재학생' }))
  await fill('멘토링')
  await write()
  await userEvent.click(within(dialog()).getByRole('button', { name: '선후배 모임' }))
  await fill('커피챗')
  await write()
  await userEvent.click(within(dialog()).getByRole('button', { name: '선후배 모임' }))
  await userEvent.click(within(dialog()).getByRole('button', { name: 'ITIS' }))
  await fill('저녁 모임')
  expect(bodies).toEqual([
    { cat: 'event', sub: '멘토링', target: 'student', title: '멘토링', schedule: '', body: '내용' },
    { cat: 'mixer', sub: '누구나', title: '커피챗', schedule: '', body: '내용' },
    { cat: 'mixer', sub: 'ITIS', title: '저녁 모임', schedule: '', body: '내용' },
  ])
})

test('종류를 채용으로 바꾸면 고용 형태·대상 칩, 제목·마감 40자, 내용 1000자', async () => {
  open(() => json(KONNECT))
  await write()
  await userEvent.click(within(dialog()).getByRole('button', { name: '채용' }))
  expect(groupButtons('고용 형태')).toEqual(['인턴*', '알바', '계약직', '정규직'])
  expect(groupButtons('대상')).toEqual(['재학생', '졸업생', '누구나*'])
  const title = within(dialog()).getByLabelText('제목') as HTMLInputElement
  const when = within(dialog()).getByLabelText('마감') as HTMLInputElement
  const body = within(dialog()).getByLabelText('내용') as HTMLTextAreaElement
  expect([title.maxLength, when.maxLength, body.maxLength]).toEqual([40, 40, 1000])
  expect([title.placeholder, when.placeholder, body.placeholder]).toEqual([
    '예: [회사] 서비스 기획 인턴 1명',
    '예: 11/15(토) 마감',
    '하는 일, 근무 조건, 문의 방법을 적어 주세요',
  ])
  expect(within(dialog()).getByRole('button', { name: '취소' })).toBeTruthy()
  expect(within(dialog()).getByRole('button', { name: '올리기' })).toBeTruthy()
})

test('Notice에서 열면 소식 올리기: 종류 경조사·졸업생 모임, 세부, 일시·장소이고 종류를 바꾸면 세부가 첫 칸이다', async () => {
  open(() => json(NEWS))
  await userEvent.click(screen.getByRole('tab', { name: 'Notice' }))
  await screen.findByRole('button', { name: /^경조사/ })
  await write()
  expect(within(dialog()).getByRole('heading').textContent).toBe('소식 올리기')
  expect(groupButtons('종류')).toEqual(['경조사*', '졸업생 모임'])
  expect(groupButtons('세부')).toEqual(['결혼*', '부고'])
  expect(within(dialog()).queryByText('대상')).toBeNull()
  expect((within(dialog()).getByLabelText('제목') as HTMLInputElement).placeholder).toBe('예: ○○(15학번) 결혼합니다')
  const when = within(dialog()).getByLabelText('일시·장소') as HTMLInputElement
  expect(when.placeholder).toBe('예: 12/13(토) 19:00 · 정릉')
  expect((within(dialog()).getByLabelText('내용') as HTMLTextAreaElement).placeholder).toBe('전하고 싶은 내용을 적어 주세요')
  await userEvent.click(within(dialog()).getByRole('button', { name: '부고' }))
  await userEvent.click(within(dialog()).getByRole('button', { name: '졸업생 모임' }))
  expect(groupButtons('세부')).toEqual(['학회*', '학번', '취미'])
  expect((within(dialog()).getByLabelText('제목') as HTMLInputElement).placeholder).toBe('예: 15학번 송년 모임')
})

test('Notice에서 졸업생 모임 알약을 켠 채 열면 종류가 졸업생 모임이다', async () => {
  open(() => json(NEWS))
  await userEvent.click(screen.getByRole('tab', { name: 'Notice' }))
  await screen.findByRole('button', { name: /^경조사/ })
  await userEvent.click(screen.getByRole('button', { name: /^졸업생 모임/ }))
  await write()
  expect(groupButtons('종류')).toEqual(['경조사', '졸업생 모임*'])
  expect(groupButtons('세부')).toEqual(['학회*', '학번', '취미'])
})

test('제목이나 내용이 비었으면(공백만 포함) v2 토스트이고 보내지 않는다', async () => {
  const { calls } = open(() => json(KONNECT))
  await write()
  await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
  expect(toastText()).toBe('제목과 내용을 적어 주세요')
  await userEvent.type(within(dialog()).getByLabelText('제목'), '인턴 모집')
  await userEvent.type(within(dialog()).getByLabelText('내용'), '   ')
  await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
  expect(toastText()).toBe('제목과 내용을 적어 주세요')
  expect(calls.filter((c) => c.startsWith('POST'))).toEqual([])
  expect(screen.getByRole('dialog')).toBeTruthy()
})

test('채용을 올리면 POST /board?me_id= 뒤 Konnect Board를 다시 받고 v2 토스트, 필터는 처음으로 돌아간다', async () => {
  const after = mine(KONNECT, { title: '데이터 분석 정규직', cat: 'job', sub: '정규직', target: 'student' })
  const { calls, bodies } = open((method) => (method === 'POST' ? json({ id: 3000 }, 201) : json(after)))
  await userEvent.click(screen.getByRole('button', { name: /^채용/ }))
  await write()
  expect(groupButtons('종류')).toEqual(['행사', '채용*', '선후배 모임'])
  await userEvent.click(within(dialog()).getByRole('button', { name: '정규직' }))
  await userEvent.click(within(dialog()).getByRole('button', { name: '재학생' }))
  await userEvent.type(within(dialog()).getByLabelText('제목'), '데이터 분석 정규직')
  await userEvent.type(within(dialog()).getByLabelText('마감'), '11/30(일) 마감')
  await userEvent.type(within(dialog()).getByLabelText('내용'), '하는 일은 데이터 분석')
  await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
  expect(await screen.findByText('데이터 분석 정규직')).toBeTruthy()
  expect(calls).toEqual(['POST /board?me_id=2048', 'GET /board?tab=konnect'])
  expect(bodies).toEqual([
    { cat: 'job', sub: '정규직', target: 'student', title: '데이터 분석 정규직', schedule: '11/30(일) 마감', body: '하는 일은 데이터 분석' },
  ])
  expect(toastText()).toBe('글을 올렸어요')
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(screen.getByRole('button', { name: /^채용/ }).getAttribute('aria-pressed')).toBe('false')
  expect(screen.getAllByRole('article')).toHaveLength(KONNECT.items.length + 1)
})

test('Notice에서 올리면 target 없이 보내고 Notice를 다시 받는다', async () => {
  const after = mine(NEWS, { title: '08학번 동기 모임', cat: 'meetup', sub: '학번', target: null })
  let posted = false
  const { calls, bodies } = open((method) => {
    if (method === 'POST') {
      posted = true
      return json({ id: 3000 }, 201)
    }
    return json(posted ? after : NEWS)
  })
  await userEvent.click(screen.getByRole('tab', { name: 'Notice' }))
  await screen.findByRole('button', { name: /^경조사/ })
  await write()
  await userEvent.click(within(dialog()).getByRole('button', { name: '졸업생 모임' }))
  await userEvent.click(within(dialog()).getByRole('button', { name: '학번' }))
  await userEvent.type(within(dialog()).getByLabelText('제목'), '08학번 동기 모임')
  await userEvent.type(within(dialog()).getByLabelText('내용'), '오랜만에 봐요')
  await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
  expect(await screen.findByText('08학번 동기 모임')).toBeTruthy()
  expect(calls).toEqual(['GET /board?tab=news', 'POST /board?me_id=2048', 'GET /board?tab=news'])
  expect(bodies).toEqual([{ cat: 'meetup', sub: '학번', title: '08학번 동기 모임', schedule: '', body: '오랜만에 봐요' }])
  expect(screen.getByRole('tab', { name: 'Notice' }).getAttribute('aria-selected')).toBe('true')
  expect(toastText()).toBe('글을 올렸어요')
})

test('올린 뒤 목록을 받지 못하면 보던 목록을 그대로 두고 오류 토스트다', async () => {
  const { calls } = open((method) => (method === 'POST' ? json({ id: 3000 }, 201) : json({}, 500)))
  await write()
  await userEvent.type(within(dialog()).getByLabelText('제목'), '인턴 모집')
  await userEvent.type(within(dialog()).getByLabelText('내용'), '내용')
  await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
  await vi.waitFor(() => expect(calls).toEqual(['POST /board?me_id=2048', 'GET /board?tab=konnect']))
  await vi.waitFor(() => expect(toastText()).not.toBe('글을 올렸어요'))
  expect(screen.getAllByRole('article')).toHaveLength(KONNECT.items.length)
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('올리는 동안 다시 눌러도 한 번만 보낸다', async () => {
  let done!: (a: Answer) => void
  const { calls } = open((method) => (method === 'POST' ? new Promise<Answer>((r) => (done = r)) : json(KONNECT)))
  await write()
  await userEvent.type(within(dialog()).getByLabelText('제목'), '인턴 모집')
  await userEvent.type(within(dialog()).getByLabelText('내용'), '내용')
  const post = within(dialog()).getByRole('button', { name: '올리기' })
  await userEvent.click(post)
  await userEvent.click(post)
  expect(calls.filter((c) => c.startsWith('POST'))).toHaveLength(1)
  // 올리는 동안 칩은 눌러도 바뀌지 않고, 화면 읽기에도 쓸 수 없는 버튼으로 알린다.
  const chip = within(dialog()).getByRole('button', { name: '멘토링' })
  expect(chip.getAttribute('aria-disabled')).toBe('true')
  await userEvent.click(chip)
  expect(chip.getAttribute('aria-pressed')).toBe('false')
  done(json({ id: 3000 }, 201))
  expect(await screen.findByText('글을 올렸어요')).toBeTruthy()
})

test('올리는 중에 취소하고 다시 연 창은 앞 글이 올라가도 닫히지 않고 적은 글이 남는다', async () => {
  let done!: (a: Answer) => void
  const { calls } = open((method) => (method === 'POST' ? new Promise<Answer>((r) => (done = r)) : json(KONNECT)))
  await write()
  await userEvent.type(within(dialog()).getByLabelText('제목'), '인턴 모집')
  await userEvent.type(within(dialog()).getByLabelText('내용'), '내용')
  await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
  await userEvent.click(within(dialog()).getByRole('button', { name: '취소' }))
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  await write()
  await userEvent.type(within(dialog()).getByLabelText('제목'), '새 글')
  done(json({ id: 3000 }, 201))
  expect(await screen.findByText('글을 올렸어요')).toBeTruthy()
  await vi.waitFor(() => expect(calls).toContain('GET /board?tab=konnect'))
  // 창 닫기는 기록을 하나 빼는 것이라 늦게 온다. 닫힐 틈을 준 뒤 본다.
  await new Promise((r) => setTimeout(r, 100))
  expect((within(dialog()).getByLabelText('제목') as HTMLInputElement).value).toBe('새 글')
})

test('422면 입력 확인 토스트이고 창과 적은 글이 그대로다', async () => {
  open((method) => (method === 'POST' ? json({ detail: [] }, 422) : json(KONNECT)))
  await write()
  await userEvent.type(within(dialog()).getByLabelText('제목'), '인턴 모집')
  await userEvent.type(within(dialog()).getByLabelText('내용'), '내용')
  await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
  expect(await screen.findByText('입력한 값을 확인해 주세요')).toBeTruthy()
  expect((within(dialog()).getByLabelText('제목') as HTMLInputElement).value).toBe('인턴 모집')
})

test('409 account_changed면 계정 토스트이고 다시 받지 않는다', async () => {
  const { calls } = open((method) => (method === 'POST' ? json({ detail: { code: 'account_changed' } }, 409) : json(KONNECT)))
  await write()
  await userEvent.type(within(dialog()).getByLabelText('제목'), '인턴 모집')
  await userEvent.type(within(dialog()).getByLabelText('내용'), '내용')
  await userEvent.click(within(dialog()).getByRole('button', { name: '올리기' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  expect(calls).toEqual(['POST /board?me_id=2048'])
  expect(screen.getByRole('dialog')).toBeTruthy()
})

test('취소를 누르면 창이 닫히고 다시 열면 칸이 비어 있다', async () => {
  open(() => json(KONNECT))
  await write()
  await userEvent.type(within(dialog()).getByLabelText('제목'), '인턴 모집')
  await userEvent.click(within(dialog()).getByRole('button', { name: '취소' }))
  await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  await write()
  expect((within(dialog()).getByLabelText('제목') as HTMLInputElement).value).toBe('')
})
