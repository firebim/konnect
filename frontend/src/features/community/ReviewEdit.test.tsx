import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StrictMode } from 'react'
import { createMemoryRouter, RouterProvider, type InitialEntry } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { ReviewDetail } from '../../api/types.ts'
import { optionLabels, pickOption, shown } from '../../components/selectTestUtils.ts'
import { toast, Toaster } from '../../components/Toast.tsx'
import student from '../../mocks/profile.json'
import mineHidden from '../../mocks/review-mine-hidden.json'
import other from '../../mocks/review.json'
import reviewsEmpty from '../../mocks/reviews-empty.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { ReviewEditScreen, type ReviewEditData } from './ReviewEdit.tsx'

// 리뷰 쓰기·수정(front.md F50, community 3-5절, 6-5절).
// 가짜 응답: 502는 내 리뷰(review-mine-hidden.json의 숨김을 푼 것), 501은 김선배의 남의 리뷰다.
// 지금을 한국 시각 2026-10-27로 고정한다(참여 연도의 처음 값이 올해다).
beforeEach(() => {
  me.id = 1024
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-27T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  window.history.replaceState(null, '')
})

// 메모리 라우터는 브라우저 기록에 자리(idx)를 두지 않아 늘 첫 기록으로 보인다(lib/history.ts). 앞 기록이 이 문서의 것인 척한다.
const inDocument = () => window.history.replaceState({ idx: 1 }, '')

const MINE: ReviewDetail = { ...(mineHidden as ReviewDetail), hidden: false }
const PROGRAM = reviewsEmpty.program
const NEW: ReviewEditData = { program: PROGRAM, review: null, mine: null, first: false }
const EDIT: ReviewEditData = { program: PROGRAM, review: MINE, mine: null, first: false }
const SAVE_FAILED_TEXT = '저장하지 못했어요. 다시 시도해 주세요'
const EXISTS = '이 활동에는 이미 리뷰를 썼어요. 쓴 리뷰를 고칠 수 있어요'

const WRITE: InitialEntry[] = ['/programs/41533/reviews', '/reviews/new?program=41533']

// 화면 틀(Frame) 없이 그린다. 쓰기는 참여 리뷰에서 들어온 기록 위다. 고칠 리뷰가 없으면 수정 주소는 빈 자리다.
// photo는 내 정보의 features.photo다(참여 인증 칸, 2026-11-06부터).
// root는 앱처럼 내 정보(번호 1024)를 준다. hydrationData라서 처음부터 있고, reload가 아니면 다시 받지 않는다.
// reload면 router.revalidate()가 loader의 값(me.id)을 받는다.
const me = { id: 1024 }
function open(data: ReviewEditData, entries: InitialEntry[] = WRITE, photo = false, reload = false) {
  const onCountsChanged = vi.fn()
  const edit = <ReviewEditScreen data={data} photo={photo} onCountsChanged={onCountsChanged} />
  const router = createMemoryRouter(
    [
      {
        id: 'root',
        path: '/',
        loader: () => ({ ...me }),
        shouldRevalidate: reload ? undefined : () => false,
        children: [
          { path: 'reviews/new', element: edit },
          { path: 'reviews/:id/edit', element: data.review ? edit : <p>수정 화면</p> },
          { path: 'reviews/:id', element: <p>리뷰 화면</p> },
          { path: 'programs/:id/reviews', element: <p>참여 리뷰</p> },
        ],
      },
    ],
    { initialEntries: entries, initialIndex: entries.length - 1, hydrationData: { loaderData: { root: { ...me } } } },
  )
  // 개발 모드(main.tsx)처럼 화면에 들어온 뒤의 효과를 두 번 돌린다.
  render(
    <StrictMode>
      <RouterProvider router={router} />
      <Toaster />
    </StrictMode>,
  )
  return { router, onCountsChanged }
}

// 가짜 서버. 부른 요청을 'METHOD 경로?물음'으로, 보낸 본문을 sent에 남긴다(그림은 JSON으로 읽지 않고 그대로).
function serve(answer: (method: string, path: string) => Response | Promise<Response>) {
  const calls: string[] = []
  const sent: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const path = /\/api(\/.*)$/.exec(input)?.[1] ?? input
      calls.push(`${method} ${path}`)
      if (init?.body) sent.push(init.body instanceof Blob ? init.body : JSON.parse(String(init.body)))
      return answer(method, path)
    }),
  )
  return { calls, sent }
}
const json = (body: unknown, status = 200) => Response.json(body, { status })

const submit = (name = '리뷰 등록') => screen.getByRole('button', { name })
const status = () => screen.getByRole('status').textContent
// 앞 시험의 토스트가 남아 있을 수 있어, 새 토스트가 뜨지 않았는지를 이 토스트가 그대로인지로 본다(Review 시험과 같다).
const sentinel = () => act(() => toast('앞 토스트'))

// 실제 활동 내용은 15자 이상이다(24자).
const BODY = '과제를 풀면서 팀원과 함께 발표를 준비했어요'
const TERM_GROUP = '참여 시기 (선택)'
const year = () => screen.getByRole('combobox', { name: '참여 연도' })
const season = (name: string) => screen.getByRole('button', { name })

// 필수 셋(만족도, 실제 활동 내용, 추천)을 채우고, 참여 시기는 올해 겨울방학으로 고른다. withTerm이 거짓이면 고르지 않는다.
async function fill(withTerm = true) {
  if (withTerm) await userEvent.click(season('겨울방학'))
  await userEvent.click(screen.getByRole('radio', { name: '4점' }))
  await userEvent.type(screen.getByLabelText('실제 활동 내용'), BODY)
  await userEvent.click(screen.getByRole('button', { name: '네' }))
}

const PTS10 = '참여 인증을 뺀 모든 항목을 채우면 랭킹 점수 10점을 받아요. 한 활동에는 리뷰를 하나만 쓸 수 있어요'
const PTS15 = '참여 인증을 뺀 모든 항목을 채우면 랭킹 점수 15점을 받아요(첫 리뷰 보너스 5점 포함). 한 활동에는 리뷰를 하나만 쓸 수 있어요'

// F85: 그 활동의 리뷰가 아직 없으면 첫 리뷰 보너스 5점이 더해져 15점이다(v2-1106.md 10-1절, v2 reviewPts).
test.each<[string, ReviewEditData, string]>([
  ['리뷰가 없는 활동에 쓰면', { ...NEW, first: true }, PTS15],
  ['리뷰가 이미 있는 활동에 쓰면', NEW, PTS10],
  ['첫 리뷰를 고치면', { ...EDIT, first: true }, PTS15],
  ['다른 리뷰가 있는 활동의 내 리뷰를 고치면', EDIT, PTS10],
])('점수 안내: %s', (_, data, text) => {
  open(data, data.review ? ['/me/reviews', '/reviews/502/edit'] : WRITE)
  expect(screen.getByText(text)).toBeTruthy()
})

test('리뷰 쓰기는 부서, 프로그램 제목, 점수 안내와 3-5절 칸이고 처음엔 비어 있다', async () => {
  open(NEW)
  expect(screen.getByText('경영대학')).toBeTruthy()
  expect(screen.getByRole('heading', { level: 2, name: '겨울방학 IT 기업 현장실습생 모집' })).toBeTruthy()
  expect(screen.getByText('참여 인증을 뺀 모든 항목을 채우면 랭킹 점수 10점을 받아요. 한 활동에는 리뷰를 하나만 쓸 수 있어요')).toBeTruthy()
  // 참여 시기는 올해부터 10년 전까지 연도를 고르고 학기 칩을 고른다. 안 골라도 된다.
  expect(shown(year())).toBe('2026')
  expect(await optionLabels(userEvent, year())).toEqual(Array.from({ length: 10 }, (_, i) => String(2026 - i)))
  const terms = screen.getByRole('group', { name: TERM_GROUP })
  expect(within(terms).getAllByRole('button').map((b) => [b.textContent, b.getAttribute('aria-pressed')])).toEqual([
    ['1학기', 'false'],
    ['여름방학', 'false'],
    ['2학기', 'false'],
    ['겨울방학', 'false'],
  ])
  const stars = screen.getByRole('radiogroup', { name: '만족도' })
  expect(within(stars).getAllByRole('radio').map((r) => [(r as HTMLInputElement).checked, r.getAttribute('aria-label')])).toEqual(
    [1, 2, 3, 4, 5].map((n) => [false, `${n}점`]),
  )
  const body = screen.getByLabelText('실제 활동 내용') as HTMLTextAreaElement
  expect([body.placeholder, body.maxLength]).toEqual(['무엇을 했는지, 기대와 달랐던 점은 무엇인지 적어 주세요', 2000])
  // 15자 이상이라는 안내가 칸의 설명으로 읽힌다
  expect(body.getAttribute('aria-describedby')).toBe(screen.getByText('15자 이상 적어 주세요').id)
  const tip = screen.getByLabelText('지원서·면접 준비 팁') as HTMLTextAreaElement
  expect([tip.placeholder, tip.maxLength]).toEqual(['지원을 준비하는 후배에게 도움이 될 내용을 적어 주세요', 1000])
  const rec = screen.getByRole('group', { name: '후배에게 추천해요' })
  expect(within(rec).getAllByRole('button').map((b) => [b.textContent, b.getAttribute('aria-pressed')])).toEqual([
    ['네', 'false'],
    ['아니요', 'false'],
  ])
  // 참여 인증 칸은 2026-11-06부터다(F65).
  expect(screen.queryByText('참여 인증 (선택)')).toBeNull()
  expect(submit()).toHaveProperty('disabled', true)
})

test("별을 누르면 그 별까지 채우고 칸 이름 뒤에 ' · {n}점'이다", async () => {
  open(NEW)
  await userEvent.click(screen.getByRole('radio', { name: '3점' }))
  expect(screen.getByText('만족도 · 3점')).toBeTruthy()
  expect(screen.getByRole('radio', { name: '3점' })).toHaveProperty('checked', true)
  expect(document.querySelectorAll('.star-input .on')).toHaveLength(3)
})

test("필수 셋(만족도, 15자 이상의 실제 활동 내용, 추천)을 채워야 '리뷰 등록'이 켜지고, 참여 시기는 안 골라도 되며, 공백은 세지 않는다", async () => {
  open(NEW)
  const body = screen.getByLabelText('실제 활동 내용')
  await userEvent.click(screen.getByRole('radio', { name: '4점' }))
  await userEvent.click(screen.getByRole('button', { name: '아니요' }))
  // 공백만 있는 칸은 빈 칸이다.
  await userEvent.type(body, ' '.repeat(20))
  expect(submit()).toHaveProperty('disabled', true)
  // 14자는 모자라고 15자부터 된다. 앞뒤 공백은 세지 않는다.
  await userEvent.clear(body)
  await userEvent.type(body, '  가나다라마바사아자차카타파하  ')
  expect(submit()).toHaveProperty('disabled', true)
  await userEvent.clear(body)
  await userEvent.type(body, '  가나다라마바사아자차카타파하!  ')
  // 팁도 참여 시기도 비워도 된다.
  expect(submit()).toHaveProperty('disabled', false)
})

test('이모지는 한 글자로 센다(서버는 글자 수로 센다)', async () => {
  open(NEW)
  await userEvent.click(screen.getByRole('radio', { name: '4점' }))
  await userEvent.click(screen.getByRole('button', { name: '네' }))
  await userEvent.type(screen.getByLabelText('실제 활동 내용'), '😀'.repeat(14))
  expect(submit()).toHaveProperty('disabled', true)
  await userEvent.type(screen.getByLabelText('실제 활동 내용'), '😀')
  expect(submit()).toHaveProperty('disabled', false)
})

test("연도와 학기 칩으로 참여 시기를 고르고, 칩을 다시 누르면 고르지 않은 것으로 돌아간다", async () => {
  open(NEW)
  await pickOption(userEvent, year(), '2025')
  await userEvent.click(season('1학기'))
  expect(season('1학기').getAttribute('aria-pressed')).toBe('true')
  await userEvent.click(season('2학기'))
  expect([season('1학기'), season('2학기')].map((b) => b.getAttribute('aria-pressed'))).toEqual(['false', 'true'])
  await userEvent.click(season('2학기'))
  expect(within(screen.getByRole('group', { name: TERM_GROUP })).getAllByRole('button').map((b) => b.getAttribute('aria-pressed'))).toEqual([
    'false',
    'false',
    'false',
    'false',
  ])
})

test("'리뷰 등록' → POST /api/reviews, 쓰기 기록을 새 리뷰로 바꿔 쓰고 토스트 '리뷰를 등록했어요'와 onCountsChanged다", async () => {
  const { calls, sent } = serve(() => json({ ...MINE, id: 9001 }, 201))
  const { router, onCountsChanged } = open(NEW)
  await fill()
  await userEvent.type(screen.getByLabelText('지원서·면접 준비 팁'), '미리 준비하세요')
  await userEvent.click(submit())
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/9001'))
  expect(calls).toEqual(['POST /reviews'])
  expect(sent).toEqual([{ me_id: 1024, program_id: 41533, term: '2026-겨울방학', score: 4, recommend: true, body: BODY, tip: '미리 준비하세요' }])
  expect(status()).toBe('리뷰를 등록했어요')
  expect(onCountsChanged).toHaveBeenCalledOnce()
  // 뒤로 가면 쓰기 화면이 아니라 참여 리뷰다.
  await act(() => router.navigate(-1))
  expect(router.state.location.pathname).toBe('/programs/41533/reviews')
})

test('참여 시기를 안 골랐으면 빈 글자로 보낸다', async () => {
  const { sent } = serve(() => json({ ...MINE, id: 9001 }, 201))
  const { router } = open(NEW)
  await fill(false)
  await userEvent.click(submit())
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/9001'))
  expect(sent).toEqual([{ me_id: 1024, program_id: 41533, term: '', score: 4, recommend: true, body: BODY, tip: '' }])
})

test('연도만 바꾸고 학기를 안 골랐으면 참여 시기는 빈 글자다', async () => {
  const { sent } = serve(() => json({ ...MINE, id: 9001 }, 201))
  const { router } = open(NEW)
  await pickOption(userEvent, year(), '2024')
  await fill(false)
  await userEvent.click(submit())
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/9001'))
  expect((sent[0] as { term: string }).term).toBe('')
})

test('고른 연도와 학기가 "2025-1학기" 모양으로 간다', async () => {
  const { sent } = serve(() => json({ ...MINE, id: 9001 }, 201))
  const { router } = open(NEW)
  await pickOption(userEvent, year(), '2025')
  await userEvent.click(season('1학기'))
  await fill(false)
  await userEvent.click(submit())
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/9001'))
  expect((sent[0] as { term: string }).term).toBe('2025-1학기')
})

test('저장하는 동안 버튼이 흐려 두 번 보내지 않는다', async () => {
  let done!: (r: Response) => void
  const { calls } = serve(() => new Promise<Response>((resolve) => (done = resolve)))
  open(NEW)
  await fill()
  await userEvent.click(submit())
  expect(submit()).toHaveProperty('disabled', true)
  await userEvent.click(submit())
  expect(calls).toEqual(['POST /reviews'])
  done(json({ ...MINE, id: 9001 }, 201))
})

test('저장하지 못하면 화면에 머물고 공통 저장 실패 토스트이며 다시 누를 수 있다', async () => {
  serve(() => json({}, 500))
  const { router, onCountsChanged } = open(NEW)
  await fill()
  await userEvent.click(submit())
  await vi.waitFor(() => expect(status()).toBe(SAVE_FAILED_TEXT))
  expect(router.state.location.pathname).toBe('/reviews/new')
  expect(submit()).toHaveProperty('disabled', false)
  expect(season('겨울방학').getAttribute('aria-pressed')).toBe('true')
  expect(onCountsChanged).not.toHaveBeenCalled()
})

test.each([
  ['숨기지 않은 리뷰면 그 리뷰의 수정으로 바꿔 열고 토스트', false, '/reviews/502/edit', EXISTS],
  ['숨긴 리뷰뿐이면 토스트 없이 리뷰 화면으로 바꿔 열고', true, '/reviews/502', '앞 토스트'],
])('리뷰 쓰기로 왔는데 그 묶음에 내 리뷰가 있다: %s', async (_, hidden, to, text) => {
  sentinel()
  const { router } = open({ ...NEW, mine: { id: 502, hidden } })
  await vi.waitFor(() => expect(router.state.location.pathname).toBe(to))
  expect(router.state.historyAction).toBe('REPLACE')
  expect(status()).toBe(text)
  await act(() => router.navigate(-1))
  expect(router.state.location.pathname).toBe('/programs/41533/reviews')
})

test.each([
  ['숨기지 않은 리뷰면 그 리뷰의 수정으로 바꿔 열고 토스트', false, '/reviews/502/edit', EXISTS],
  ['숨긴 리뷰면 토스트 없이 리뷰 화면으로', true, '/reviews/502', '앞 토스트'],
])('저장할 때 409 review_exists면: %s', async (_, hidden, to, text) => {
  serve(() => json({ detail: { code: 'review_exists', review_id: 502, hidden } }, 409))
  const { router } = open(NEW)
  await fill()
  sentinel()
  await userEvent.click(submit())
  await vi.waitFor(() => expect(router.state.location.pathname).toBe(to))
  expect(router.state.historyAction).toBe('REPLACE')
  expect(status()).toBe(text)
})

test("리뷰 수정은 쓴 값으로 채워 열고 '수정 완료' → PATCH, 리뷰로 바꿔 쓰고 토스트 '리뷰를 수정했어요'와 onCountsChanged다", async () => {
  const { calls, sent } = serve(() => json({ ...MINE, score: 2 }))
  const { router, onCountsChanged } = open(EDIT, ['/me/reviews', '/reviews/502/edit'])
  // 옛 자유글 참여 시기(연도-학기 모양이 아님)는 칩에 나타나지 않지만, 손대지 않으면 그대로 보낸다.
  expect(shown(year())).toBe('2026')
  expect(within(screen.getByRole('group', { name: TERM_GROUP })).getAllByRole('button').map((b) => b.getAttribute('aria-pressed'))).toEqual([
    'false',
    'false',
    'false',
    'false',
  ])
  expect(screen.getByRole('radio', { name: '4점' })).toHaveProperty('checked', true)
  expect(screen.getByText('만족도 · 4점')).toBeTruthy()
  expect((screen.getByLabelText('실제 활동 내용') as HTMLTextAreaElement).value).toBe(MINE.body)
  expect((screen.getByLabelText('지원서·면접 준비 팁') as HTMLTextAreaElement).value).toBe(MINE.tip)
  expect(screen.getByRole('button', { name: '네' }).getAttribute('aria-pressed')).toBe('true')
  await userEvent.click(screen.getByRole('radio', { name: '2점' }))
  await userEvent.click(submit('수정 완료'))
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/502'))
  expect(router.state.historyAction).toBe('REPLACE')
  expect(calls).toEqual(['PATCH /reviews/502'])
  expect(sent).toEqual([{ me_id: 1024, term: MINE.term, score: 2, recommend: true, body: MINE.body, tip: MINE.tip }])
  expect(status()).toBe('리뷰를 수정했어요')
  expect(onCountsChanged).toHaveBeenCalledOnce()
})

test('옛 자유글 참여 시기는 칩을 고르면 연도-학기 모양으로 바뀌어 간다', async () => {
  const { sent } = serve(() => json(MINE))
  const { router } = open(EDIT, ['/me/reviews', '/reviews/502/edit'])
  await userEvent.click(season('2학기'))
  await userEvent.click(submit('수정 완료'))
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/502'))
  expect((sent[0] as { term: string }).term).toBe('2026-2학기')
})

test('옛 자유글 참여 시기는 연도만 바꿔서는 지워지지 않는다(학기를 고르지 않았으니 건드린 것이 아니다)', async () => {
  const { sent } = serve(() => json(MINE))
  const { router } = open(EDIT, ['/me/reviews', '/reviews/502/edit'])
  await pickOption(userEvent, year(), '2024')
  await userEvent.click(submit('수정 완료'))
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/502'))
  expect((sent[0] as { term: string }).term).toBe(MINE.term)
})

test('연도-학기 모양으로 저장된 참여 시기는 연도와 칩에 채워 열고, 칩을 풀면 빈 글자로 보낸다', async () => {
  const { sent } = serve(() => json(MINE))
  const { router } = open({ ...EDIT, review: { ...MINE, term: '2025-2학기' } }, ['/me/reviews', '/reviews/502/edit'])
  expect(shown(year())).toBe('2025')
  expect(season('2학기').getAttribute('aria-pressed')).toBe('true')
  await userEvent.click(season('2학기'))
  await userEvent.click(submit('수정 완료'))
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/502'))
  expect((sent[0] as { term: string }).term).toBe('')
})

test('참여 시기가 비어 있는 리뷰는 올해에 칩 없이 열고, 손대지 않으면 빈 글자로 보낸다', async () => {
  const { sent } = serve(() => json(MINE))
  const { router } = open({ ...EDIT, review: { ...MINE, term: '' } }, ['/me/reviews', '/reviews/502/edit'])
  expect(shown(year())).toBe('2026')
  expect(season('겨울방학').getAttribute('aria-pressed')).toBe('false')
  await userEvent.click(submit('수정 완료'))
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/502'))
  expect((sent[0] as { term: string }).term).toBe('')
})

test('고칠 때도 실제 활동 내용은 15자 이상이어야 한다', async () => {
  serve(() => json(MINE))
  open(EDIT, ['/me/reviews', '/reviews/502/edit'])
  const body = screen.getByLabelText('실제 활동 내용')
  await userEvent.clear(body)
  await userEvent.type(body, '가나다라마바사아자차카타파하')
  expect(submit('수정 완료')).toHaveProperty('disabled', true)
  await userEvent.type(body, '!')
  expect(submit('수정 완료')).toHaveProperty('disabled', false)
})

test.each([
  ['숨긴 리뷰', { ...MINE, hidden: true }, '/reviews/502'],
  ['남의 리뷰', other as ReviewDetail, '/reviews/501'],
])('%s의 수정 주소는 토스트 없이 리뷰 화면으로 바꿔 연다', async (_, review, to) => {
  sentinel()
  const { router } = open({ program: PROGRAM, review, mine: null, first: false }, ['/me/reviews', `${to}/edit`])
  await vi.waitFor(() => expect(router.state.location.pathname).toBe(to))
  expect(router.state.historyAction).toBe('REPLACE')
  expect(status()).toBe('앞 토스트')
})

// me_id(6-3절, 6-5절, 6-9절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 쓰기·고치기·사진이 새 계정으로 처리되지 않는다.
// 409 account_changed는 토스트뿐이다. 화면을 다시 받지 않고(번호가 바뀐 것이지 리뷰가 바뀐 것이 아니다), 이동하지 않으며, 글은 그대로 두어 다시 누를 수 있다.
const changed = () => json({ detail: { code: 'account_changed' } }, 409)

test.each<[string, ReviewEditData, InitialEntry[], string, string]>([
  ['쓰기', NEW, WRITE, '리뷰 등록', '/reviews/new'],
  ['수정', EDIT, ['/me/reviews', '/reviews/502/edit'], '수정 완료', '/reviews/502/edit'],
])('%s가 409 account_changed면 계정 토스트뿐이고 화면을 다시 받지도 이동하지도 않는다', async (_, data, entries, name, path) => {
  const { calls } = serve(changed)
  const { router, onCountsChanged } = open(data, entries)
  if (!data.review) await fill()
  await userEvent.click(submit(name))
  await vi.waitFor(() => expect(status()).toBe(ACCOUNT_CHANGED))
  await vi.waitFor(() => expect(submit(name)).toHaveProperty('disabled', false))
  expect(calls).toHaveLength(1)
  expect(router.state.location.pathname).toBe(path)
  expect(onCountsChanged).not.toHaveBeenCalled()
})

// me_id는 화면이 붙을 때의 계정 번호다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정이 쓴 글을 새 번호로 보내지 않는다.
test.each<[string, ReviewEditData, InitialEntry[], string]>([
  ['쓰기', NEW, WRITE, '리뷰 등록'],
  ['수정', EDIT, ['/me/reviews', '/reviews/502/edit'], '수정 완료'],
])('%s의 me_id는 화면이 붙을 때의 계정 번호다', async (_, data, entries, name) => {
  const { sent } = serve(() => json({ ...MINE, id: 9001 }, 201))
  const { router } = open(data, entries, false, true)
  me.id = 2048
  await act(() => router.revalidate())
  if (!data.review) await fill()
  await userEvent.click(submit(name))
  await vi.waitFor(() => expect(sent).toHaveLength(1))
  expect((sent[0] as { me_id: number }).me_id).toBe(1024)
})

// 앱의 주소 표로 연다(받기 함수와 위쪽 줄).
function openApp(path: string, answer: (method: string, path: string) => Response | undefined) {
  const served = serve((method, p) => (p === '/me' ? json(student) : (answer(method, p) ?? json({}, 404))))
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return { ...served, router }
}

test("주소 /reviews/new?program=<번호>는 GET /api/programs/<번호>/reviews를 받아 위쪽 줄 '리뷰 쓰기' 아래에 그린다", async () => {
  const { calls } = openApp('/reviews/new?program=41533', (_, p) => (p === '/programs/41533/reviews' ? json(reviewsEmpty) : undefined))
  expect(await screen.findByRole('heading', { level: 1, name: '리뷰 쓰기' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '리뷰 등록' })).toBeTruthy()
  expect(calls).toContain('GET /programs/41533/reviews')
})

// 받기 함수가 그 활동의 리뷰 수로 첫 리뷰인지 정한다. 고칠 리뷰는 그 수에 이미 들어 있어 1개면 다른 리뷰가 없는 것이다.
test.each([
  [0, PTS15],
  [2, PTS10],
])('주소 /reviews/new?program=<번호>의 점수 안내는 리뷰 수가 %i개면 맞는 점수다', async (count, text) => {
  openApp('/reviews/new?program=41533', (_, p) => (p === '/programs/41533/reviews' ? json({ ...reviewsEmpty, review_count: count }) : undefined))
  expect(await screen.findByText(text)).toBeTruthy()
})

test.each([
  [1, PTS15],
  [3, PTS10],
])('주소 /reviews/<번호>/edit의 점수 안내는 활동의 리뷰 수가 %i개면 맞는 점수다', async (count, text) => {
  const { calls } = openApp('/reviews/502/edit', (_, p) =>
    p === '/reviews/502' ? json(MINE) : p === '/programs/41533/reviews' ? json({ ...reviewsEmpty, review_count: count }) : undefined,
  )
  expect(await screen.findByText(text)).toBeTruthy()
  expect(calls).toContain('GET /programs/41533/reviews')
})

test('주소 /reviews/<번호>/edit에서 활동의 리뷰 수를 받지 못해도 수정 화면은 열리고 점수는 10점이다', async () => {
  openApp('/reviews/502/edit', (_, p) => (p === '/reviews/502' ? json(MINE) : undefined))
  expect(await screen.findByText(PTS10)).toBeTruthy()
})

test("주소 /reviews/<번호>/edit는 GET /api/reviews/<번호>를 받아 위쪽 줄 '리뷰 수정' 아래에 그린다", async () => {
  const { calls } = openApp('/reviews/502/edit', (_, p) => (p === '/reviews/502' ? json(MINE) : undefined))
  expect(await screen.findByRole('heading', { level: 1, name: '리뷰 수정' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '수정 완료' })).toBeTruthy()
  expect(calls).toContain('GET /reviews/502')
})

test.each(['/reviews/new?program=abc', '/reviews/new', '/reviews/abc/edit'])('%s는 부르지 않고 찾을 수 없는 화면이다', async (path) => {
  const { calls } = openApp(path, () => undefined)
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(calls.filter((c) => c.includes('/reviews'))).toEqual([])
})

test('리뷰 화면에서 연 수정은 저장 뒤 그 리뷰 기록으로 돌아가 다시 받는다(기록에 리뷰가 두 번 쌓이지 않는다)', async () => {
  inDocument()
  const { calls, router } = openApp('/reviews/502', (_, p) => (p === '/reviews/502' ? json(MINE) : undefined))
  await userEvent.click(await screen.findByRole('link', { name: '수정' }))
  await userEvent.click(await screen.findByRole('button', { name: '수정 완료' }))
  expect(await screen.findByRole('heading', { level: 2, name: '내가 남긴 리뷰' })).toBeTruthy()
  expect(router.state.location.pathname).toBe('/reviews/502')
  expect(router.state.historyAction).toBe('POP')
  expect(calls.filter((c) => c === 'GET /reviews/502')).toHaveLength(3)
})

test('수정이 404 review_not_found면(다른 곳에서 지움) 화면을 다시 받아 찾을 수 없는 화면이다', async () => {
  let served = false
  openApp('/reviews/502/edit', (method, p) => {
    if (method !== 'GET' || p !== '/reviews/502' || served) return json({ detail: { code: 'review_not_found' } }, 404)
    served = true
    return json(MINE)
  })
  await userEvent.click(await screen.findByRole('button', { name: '수정 완료' }))
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
})

test('리뷰 화면에서 연 수정이라도 새로고침해 앞 기록이 이 문서의 것이 아니면 돌아가지 않고 리뷰로 바꿔 쓴다', async () => {
  serve(() => json(MINE))
  const { router } = open(EDIT, ['/reviews/502', { pathname: '/reviews/502/edit', state: { fromReview: true } }])
  await userEvent.click(submit('수정 완료'))
  await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/502'))
  expect(router.state.historyAction).toBe('REPLACE')
  expect(status()).toBe('리뷰를 수정했어요')
})

test('리뷰 화면에서 연 수정인데 그사이 숨긴 리뷰가 됐으면 그 리뷰 기록으로 한 번만 돌아간다(개발 모드에서 두 번 돌아도)', async () => {
  inDocument()
  const { router } = open({ ...EDIT, review: { ...MINE, hidden: true } }, [
    '/me/reviews',
    '/reviews/502',
    { pathname: '/reviews/502/edit', state: { fromReview: true } },
  ])
  await vi.waitFor(() => expect(router.state.historyAction).toBe('POP'))
  expect(router.state.location.pathname).toBe('/reviews/502')
})


// 참여 인증 칸(front.md F65, community 3-5절 '참여 인증', 6-9절). 2026-11-06부터 features.photo가 참일 때만 있다.
// 고른 사진은 리뷰를 저장한 뒤 긴 변 2048px JPEG로 다시 그려 올린다(시안과-다른-것 82번).
describe('참여 인증', () => {
  const SMALL = new Blob(['small'], { type: 'image/jpeg' })
  const jpeg = new File(['big'], 'a.jpg', { type: 'image/jpeg' })
  const VERIFIED: ReviewEditData = { ...EDIT, review: { ...MINE, verified: true } }
  const EDITING: InitialEntry[] = ['/me/reviews', '/reviews/502/edit']
  const PICK = '수료증이나 합격 메일 사진 올리기'
  const PICKED = '✓ 인증 사진을 올렸어요 · 다시 고르기'
  const failed = (done: string) => `리뷰는 ${done}. 인증 사진은 올리지 못했어요. 리뷰 수정에서 다시 올려 주세요`
  const input = () => document.querySelector<HTMLInputElement>('input[type=file]')!
  const noContent = () => new Response(null, { status: 204 })

  // jsdom은 그림을 그리지 못하므로 4032×3024 사진을 그렸다고 보고 그린 크기만 남기며, 다시 그린 결과는 늘 SMALL이다(MyPage 시험과 같다).
  let drawn: number[][]
  beforeEach(() => {
    drawn = []
    vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width: 4032, height: 3024, close() {} })))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      fillRect() {},
      drawImage: (_: unknown, _x: number, _y: number, w: number, h: number) => drawn.push([w, h]),
    } as never)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done) => done(SMALL))
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  test("칸은 '참여 인증 (선택)', 올리기 버튼과 안내이고, 버튼은 JPEG·PNG를 고르는 창을 열며 고르면 '다시 고르기'다", async () => {
    open(NEW, WRITE, true)
    expect(screen.getByText('참여 인증 (선택)')).toBeTruthy()
    const pick = screen.getByRole('button', { name: PICK })
    expect(pick.getAttribute('aria-describedby')).toBeTruthy()
    expect(document.getElementById(pick.getAttribute('aria-describedby')!)?.textContent).toBe(
      '인증하면 리뷰에 ‘✓ 참여 인증’ 배지가 붙어요. 사진은 확인한 뒤 바로 지워요',
    )
    expect(input().accept).toBe('image/jpeg,image/png')
    const click = vi.spyOn(input(), 'click')
    await userEvent.click(pick)
    expect(click).toHaveBeenCalled()
    await userEvent.upload(input(), jpeg)
    expect(screen.getByRole('button', { name: PICKED })).toBeTruthy()
  })

  test("이미 배지를 받은 리뷰를 고칠 때는 칸 대신 '✓ 참여 인증'만이고 사진을 올리지 않는다", async () => {
    const { calls } = serve(() => json(VERIFIED.review))
    open(VERIFIED, EDITING, true)
    expect(screen.getByText('✓ 참여 인증')).toBeTruthy()
    expect(screen.queryByText('참여 인증 (선택)')).toBeNull()
    expect(document.querySelector('input[type=file]')).toBeNull()
    await userEvent.click(submit('수정 완료'))
    await vi.waitFor(() => expect(status()).toBe('리뷰를 수정했어요'))
    expect(calls).toEqual(['PATCH /reviews/502'])
  })

  test('고른 사진은 리뷰를 저장한 뒤 긴 변 2048px JPEG로 다시 그려 PUT /api/reviews/<번호>/proof로 올린다', async () => {
    const { calls, sent } = serve((method) => (method === 'PUT' ? noContent() : json({ ...MINE, id: 9001 }, 201)))
    const { router, onCountsChanged } = open(NEW, WRITE, true)
    await fill()
    await userEvent.upload(input(), jpeg)
    await userEvent.click(submit())
    await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/9001'))
    expect(calls).toEqual(['POST /reviews', 'PUT /reviews/9001/proof?me_id=1024'])
    expect(sent[1]).toBe(SMALL)
    expect(drawn).toEqual([[2048, 1536]])
    expect(status()).toBe('리뷰를 등록했어요')
    expect(onCountsChanged).toHaveBeenCalledOnce()
  })

  test.each<[string, ReviewEditData, InitialEntry[], string, number, string]>([
    ['쓰기', NEW, WRITE, '리뷰 등록', 9001, '등록했어요'],
    ['수정', EDIT, EDITING, '수정 완료', 502, '수정했어요'],
  ])('%s에서 사진만 올리지 못하면 그대로 리뷰 화면으로 가고 토스트로 알린다', async (_, data, entries, name, id, done) => {
    const { calls } = serve((method) => (method === 'PUT' ? json({}, 500) : json({ ...MINE, id }, method === 'POST' ? 201 : 200)))
    const { router, onCountsChanged } = open(data, entries, true)
    if (!data.review) await fill()
    await userEvent.upload(input(), jpeg)
    await userEvent.click(submit(name))
    await vi.waitFor(() => expect(router.state.location.pathname).toBe(`/reviews/${id}`))
    expect(calls).toEqual([data.review ? 'PATCH /reviews/502' : 'POST /reviews', `PUT /reviews/${id}/proof?me_id=1024`])
    expect(status()).toBe(failed(done))
    expect(onCountsChanged).toHaveBeenCalledOnce()
  })

  test('사진의 me_id도 화면이 붙을 때의 계정 번호다', async () => {
    const { calls } = serve((method) => (method === 'PUT' ? noContent() : json({ ...MINE, id: 9001 }, 201)))
    const { router } = open(NEW, WRITE, true, true)
    me.id = 2048
    await act(() => router.revalidate())
    await fill()
    await userEvent.upload(input(), jpeg)
    await userEvent.click(submit())
    await vi.waitFor(() => expect(calls).toEqual(['POST /reviews', 'PUT /reviews/9001/proof?me_id=1024']))
  })

  test('JPEG·PNG가 아닌 파일은 보내지 않고 같은 토스트다', async () => {
    const { calls } = serve(() => json({ ...MINE, id: 9001 }, 201))
    const { router } = open(NEW, WRITE, true)
    await fill()
    await userEvent.setup({ applyAccept: false }).upload(input(), new File(['gif'], 'a.gif', { type: 'image/gif' }))
    await userEvent.click(submit())
    await vi.waitFor(() => expect(router.state.location.pathname).toBe('/reviews/9001'))
    expect(calls).toEqual(['POST /reviews'])
    expect(status()).toBe(failed('등록했어요'))
  })

  test('앱의 주소 표로 열면 내 정보의 features.photo를 따른다', async () => {
    const me = { ...student, features: { photo: true, delete_reviews: false } }
    serve((_, p) => (p === '/me' ? json(me) : p === '/programs/41533/reviews' ? json(reviewsEmpty) : json({}, 404)))
    render(<App router={createMemoryRouter(routes, { initialEntries: ['/reviews/new?program=41533'] })} />)
    expect(await screen.findByRole('button', { name: PICK })).toBeTruthy()
  })
})
