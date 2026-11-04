import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import type { ReviewDetail } from '../../api/types.ts'
import { toast, Toaster } from '../../components/Toast.tsx'
import student from '../../mocks/profile.json'
import mineHidden from '../../mocks/review-mine-hidden.json'
import other from '../../mocks/review.json'
import { ACCOUNT_CHANGED } from '../account/me.ts'
import { ReviewScreen, type ReviewData } from './Review.tsx'

// 리뷰(front.md F49, community 3-3·3-4·3-6절, 6-4·6-6·6-7절).
// 가짜 응답: 501은 김선배(졸업생)의 남의 리뷰, 502는 내 숨긴 리뷰다.
beforeEach(() => {
  me.id = 1024
})
afterEach(() => {
  vi.unstubAllGlobals()
})

const OTHER = other as ReviewDetail
const MINE: ReviewDetail = { ...(mineHidden as ReviewDetail), hidden: false }

// 화면 틀(Frame) 없이 그린다. 링크가 가는 곳을 보려고 메모리 라우터에 둔다.
// root는 앱처럼 내 정보(번호 1024)를 준다. hydrationData라서 처음부터 있고, reload가 아니면 다시 받지 않는다.
// reload면 router.revalidate()가 loader의 값(me.id)을 받는다.
const me = { id: 1024 }
function open(data: ReviewData = OTHER, { reload = false } = {}) {
  const onBack = vi.fn()
  const onCountsChanged = vi.fn()
  const router = createMemoryRouter(
    [
      {
        id: 'root',
        path: '/',
        loader: () => ({ ...me }),
        shouldRevalidate: reload ? undefined : () => false,
        children: [
          { path: 'reviews/:id', element: <ReviewScreen data={data} onBack={onBack} onCountsChanged={onCountsChanged} /> },
          { path: 'reviews/:id/edit', element: <p>리뷰 수정</p> },
          { path: 'programs/:id', element: <p>상세</p> },
        ],
      },
    ],
    { initialEntries: [`/reviews/${data.id}`], hydrationData: { loaderData: { root: { ...me } } } },
  )
  render(
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>,
  )
  return { router, onBack, onCountsChanged }
}

// 가짜 서버. 부른 요청을 'METHOD 경로?물음'으로 남긴다.
function serve(answer: (method: string, path: string) => Response | Promise<Response>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const path = /\/api(\/.*)$/.exec(input)?.[1] ?? input
      calls.push(`${method} ${path}`)
      return answer(method, path)
    }),
  )
  return calls
}
const json = (body: unknown, status = 200) => Response.json(body, { status })
const noContent = () => new Response(null, { status: 204 })

const helpful = () => screen.getByRole('button', { name: /^도움이 됐어요/ })
// 앞 시험의 토스트가 남아 있을 수 있어, 새 토스트가 뜨지 않았는지를 이 토스트가 그대로인지로 본다(ChatRoom 시험과 같다).
const sentinel = () => act(() => toast('앞 토스트'))

test('남의 리뷰는 프로그램 제목, 쓴 사람의 경험, 만족도와 추천, 활동 내용, 팁, 안내와 도움이 됐어요·더보기다', () => {
  open()
  expect(screen.getByRole('link', { name: '겨울방학 IT 기업 현장실습생 모집' }).getAttribute('href')).toBe('/programs/41533')
  expect(screen.getByRole('heading', { level: 2, name: '김선배 님의 경험' })).toBeTruthy()
  expect(screen.getByText('2024 겨울방학 참가 · 경영정보학부 15학번 졸업')).toBeTruthy()
  // 화면 읽기는 별 그림의 이름으로 만족도를 읽는다.
  const hero = document.querySelector('.rv-hero')!
  expect(hero.textContent).toBe('5.0후배에게 추천해요')
  expect(within(hero as HTMLElement).getByRole('img', { name: '만족도 5점' }).querySelectorAll('.on')).toHaveLength(5)
  expect(screen.getByRole('heading', { level: 3, name: '실제 활동 내용' })).toBeTruthy()
  expect(screen.getByText('실무 데이터를 다뤄 본 경험이 취업 준비에 도움이 됐어요.')).toBeTruthy()
  expect(screen.getByText('지원서·면접 준비 팁')).toBeTruthy()
  expect(screen.getByText('면접에서 프로젝트에서 맡은 역할을 많이 물어봐요.')).toBeTruthy()
  expect(screen.getByText('2024 겨울방학 참가 기준 개인의 경험이에요. 올해 요건과 일정은 공지 원문에서 확인하세요.')).toBeTruthy()
  expect(helpful().textContent).toBe('도움이 됐어요 · 1')
  expect(helpful().getAttribute('aria-pressed')).toBe('false')
  expect(screen.getByRole('button', { name: '더보기' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: '삭제' })).toBeNull()
  expect(screen.queryByRole('link', { name: '수정' })).toBeNull()
  // 참여 인증은 11/6 전까지 없다.
  expect(screen.queryByText('✓ 참여 인증')).toBeNull()
})

test('프로그램 제목을 누르면 프로그램 상세다', async () => {
  const { router } = open()
  await userEvent.click(screen.getByRole('link', { name: '겨울방학 IT 기업 현장실습생 모집' }))
  expect(router.state.location.pathname).toBe('/programs/41533')
})

test("추천하지 않으면 '후배에게 추천하지 않아요'이고, 팁이 없으면 팁 상자가 없다", () => {
  open({ ...OTHER, recommend: false, tip: '' })
  expect(document.querySelector('.rv-hero')!.textContent).toBe('5.0후배에게 추천하지 않아요')
  expect(screen.queryByText('지원서·면접 준비 팁')).toBeNull()
})

test("탈퇴한 사람의 리뷰는 '탈퇴한 사용자의 경험'이고 그 아래는 참여 시기만이다", () => {
  open({ ...OTHER, author: null })
  expect(screen.getByRole('heading', { level: 2, name: '탈퇴한 사용자의 경험' })).toBeTruthy()
  expect(screen.getByText('2024 겨울방학 참가')).toBeTruthy()
})

test('참여 시기가 비어 있으면 쓴 사람 줄과 안내에서 참여 시기를 뺀다', () => {
  open({ ...OTHER, term: '' })
  expect(document.querySelector('.rv-who')!.textContent).toBe('경영정보학부 15학번 졸업')
  expect(document.querySelector('.rv-note')!.textContent).toBe('개인의 경험이에요. 올해 요건과 일정은 공지 원문에서 확인하세요.')
})

test("참여 인증을 받은 리뷰는 제목 옆에 '✓ 참여 인증'이다", () => {
  open({ ...OTHER, verified: true })
  expect(screen.getByText('✓ 참여 인증')).toBeTruthy()
})

test("본인 리뷰는 '내가 남긴 리뷰'와 아래 '삭제'·'수정'(→ 리뷰 수정)이고 도움이 됐어요·더보기가 없다", async () => {
  const { router } = open(MINE)
  expect(screen.getByRole('heading', { level: 2, name: '내가 남긴 리뷰' })).toBeTruthy()
  expect(screen.getByText('2025 겨울방학 참가 · 경영정보학부 23학번')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /^도움이 됐어요/ })).toBeNull()
  expect(screen.queryByRole('button', { name: '더보기' })).toBeNull()
  expect(screen.getByRole('button', { name: '삭제' }).className).toContain('danger')
  // 다 채운 리뷰에는 점수 안내가 없다.
  expect(screen.queryByText('지원서·면접 준비 팁까지 채우면 랭킹 점수 10점을 받아요')).toBeNull()
  await userEvent.click(screen.getByRole('link', { name: '수정' }))
  expect(router.state.location.pathname).toBe('/reviews/502/edit')
})

test('본인 리뷰를 다 채우지 않았으면 팁까지 채우면 점수를 받는다는 안내다', () => {
  open({ ...MINE, tip: '', complete: false })
  expect(screen.getByText('지원서·면접 준비 팁까지 채우면 랭킹 점수 10점을 받아요')).toBeTruthy()
})

// F85: 그 활동에 다른 리뷰가 없으면 첫 리뷰 보너스 5점이 더해져 15점이다(v2-1106.md 10-1절, v2 reviewPts).
test('본인 리뷰가 그 활동의 첫 리뷰면 점수 안내는 15점이다', () => {
  open({ ...MINE, tip: '', complete: false, first: true })
  expect(screen.getByText('지원서·면접 준비 팁까지 채우면 랭킹 점수 15점을 받아요')).toBeTruthy()
})

// 받기 함수가 그 활동의 리뷰 수를 한 번 더 받는다. 내 리뷰가 그 수에 들어 있어 1개면 다른 리뷰가 없는 것이다.
test.each([
  [1, 15],
  [3, 10],
])('받기 함수는 덜 채운 내 리뷰일 때만 활동의 리뷰 수를 받아 점수를 정한다: 리뷰 %i개면 %i점', async (count, pts) => {
  const calls = serve((_, p) =>
    p === '/me'
      ? json(student)
      : p === '/reviews/502'
        ? json({ ...MINE, tip: '', complete: false })
        : p === '/programs/41533/reviews'
          ? json({ review_count: count })
          : json({}, 404),
  )
  render(<App router={createMemoryRouter(routes, { initialEntries: ['/reviews/502'] })} />)
  expect(await screen.findByText(`지원서·면접 준비 팁까지 채우면 랭킹 점수 ${pts}점을 받아요`)).toBeTruthy()
  expect(calls).toContain('GET /programs/41533/reviews')
})

test.each([
  ['남의 리뷰', '/reviews/501', OTHER],
  ['다 채운 내 리뷰', '/reviews/502', MINE],
])('받기 함수는 %s면 활동의 리뷰 수를 받지 않는다', async (_label, path, review) => {
  const calls = serve((_, p) => (p === '/me' ? json(student) : p === path ? json(review) : json({}, 404)))
  render(<App router={createMemoryRouter(routes, { initialEntries: [path] })} />)
  await screen.findByRole('heading', { level: 2 })
  expect(calls.filter((c) => c.includes('/reviews'))).toEqual([`GET ${path}`])
})

test.each([
  ['참여 시기만 비었으면', { term: '' }, '참여 시기까지 채우면 랭킹 점수 10점을 받아요'],
  ['참여 시기와 팁이 모두 비었으면', { term: '', tip: '' }, '참여 시기와 지원서·면접 준비 팁까지 채우면 랭킹 점수 10점을 받아요'],
])('본인 리뷰의 점수 안내는 비어 있는 칸만 말한다: %s', (_, empty, text) => {
  open({ ...MINE, ...empty, complete: false })
  expect(screen.getByText(text)).toBeTruthy()
})

test("숨긴 본인 리뷰는 제목 아래 숨김 이름표와 '삭제'만이고 점수 안내가 없다", () => {
  open({ ...MINE, hidden: true, tip: '', complete: false })
  expect(screen.getByText('운영팀이 숨긴 리뷰예요 · 다른 사람에게 보이지 않아요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '삭제' })).toBeTruthy()
  expect(screen.queryByRole('link', { name: '수정' })).toBeNull()
  expect(screen.queryByText('지원서·면접 준비 팁까지 채우면 랭킹 점수 10점을 받아요')).toBeNull()
})

test('도움이 됐어요를 누르면 화면을 먼저 바꾸고 PUT으로 저장하며, 다시 누르면 DELETE로 취소한다. 토스트는 없다', async () => {
  let release!: () => void
  const calls = serve(async (method) => {
    if (method === 'PUT') await new Promise<void>((r) => (release = r))
    return json(method === 'PUT' ? { helpful_count: 2, helped_by_me: true } : { helpful_count: 1, helped_by_me: false })
  })
  open()
  sentinel()
  await userEvent.click(helpful())
  // 저장이 끝나기 전에 이미 바뀌어 있다.
  expect(helpful().textContent).toBe('도움이 됐어요 · 2')
  expect(helpful().getAttribute('aria-pressed')).toBe('true')
  release()
  await vi.waitFor(() => expect(calls).toEqual(['PUT /reviews/501/helpful?me_id=1024']))
  await userEvent.click(helpful())
  await vi.waitFor(() => expect(calls).toEqual(['PUT /reviews/501/helpful?me_id=1024', 'DELETE /reviews/501/helpful?me_id=1024']))
  expect(helpful().textContent).toBe('도움이 됐어요 · 1')
  expect(helpful().getAttribute('aria-pressed')).toBe('false')
  expect(screen.getByRole('status').textContent).toBe('앞 토스트')
})

test('도움이 됐어요는 받은 응답의 수로 맞춘다(그 사이 다른 사람이 누름)', async () => {
  serve(() => json({ helpful_count: 5, helped_by_me: true }))
  open()
  await userEvent.click(helpful())
  await vi.waitFor(() => expect(helpful().textContent).toBe('도움이 됐어요 · 5'))
})

test('도움이 됐어요를 저장하지 못하면 되돌리고 공통 저장 실패 토스트다', async () => {
  serve(() => json({}, 503))
  open()
  await userEvent.click(helpful())
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
  expect(helpful().textContent).toBe('도움이 됐어요 · 1')
  expect(helpful().getAttribute('aria-pressed')).toBe('false')
})

test('저장하는 동안 다시 누른 도움이 됐어요는 무시한다', async () => {
  let release!: () => void
  const calls = serve(async () => {
    await new Promise<void>((r) => (release = r))
    return json({ helpful_count: 2, helped_by_me: true })
  })
  open()
  await userEvent.click(helpful())
  await userEvent.click(helpful())
  expect(helpful().getAttribute('aria-pressed')).toBe('true')
  release()
  await vi.waitFor(() => expect(helpful().textContent).toBe('도움이 됐어요 · 2'))
  expect(calls).toEqual(['PUT /reviews/501/helpful?me_id=1024'])
})

test("'더보기' → 리뷰 메뉴 창(빨간 '신고하기', '닫기')이다", async () => {
  open()
  await userEvent.click(screen.getByRole('button', { name: '더보기' }))
  const dialog = screen.getByRole('dialog', { name: '리뷰 메뉴' })
  expect(within(dialog).getAllByRole('button').map((b) => b.textContent)).toEqual(['신고하기', '닫기'])
  expect(within(dialog).getByRole('button', { name: '신고하기' }).className).toContain('danger')
  await userEvent.click(within(dialog).getByRole('button', { name: '닫기' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test("'신고하기' → POST …/report, 창을 닫고 토스트 '신고를 접수했어요. 운영팀이 확인할게요'이며 그 화면에 머문다", async () => {
  const calls = serve(noContent)
  const { router, onBack } = open()
  await userEvent.click(screen.getByRole('button', { name: '더보기' }))
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  expect(await screen.findByText('신고를 접수했어요. 운영팀이 확인할게요')).toBeTruthy()
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(calls).toEqual(['POST /reviews/501/report?me_id=1024'])
  expect(router.state.location.pathname).toBe('/reviews/501')
  expect(onBack).not.toHaveBeenCalled()
})

test('신고하지 못하면 공통 저장 실패 토스트다', async () => {
  serve(() => json({}, 503))
  open()
  await userEvent.click(screen.getByRole('button', { name: '더보기' }))
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  expect(await screen.findByText('저장하지 못했어요. 다시 시도해 주세요')).toBeTruthy()
})

test("'삭제' → 삭제 확인 창 → DELETE, 창을 닫고 이전 화면(onBack)으로 가며 토스트 '리뷰를 삭제했어요'와 onCountsChanged다", async () => {
  const calls = serve(noContent)
  const { onBack, onCountsChanged } = open(MINE)
  await userEvent.click(screen.getByRole('button', { name: '삭제' }))
  const dialog = screen.getByRole('dialog', { name: '리뷰를 삭제할까요?' })
  expect(dialog.textContent).toContain('삭제한 리뷰는 되돌릴 수 없어요')
  expect(within(dialog).getByRole('button', { name: '취소' })).toBeTruthy()
  await userEvent.click(within(dialog).getByRole('button', { name: '삭제' }))
  await vi.waitFor(() => expect(onBack).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('status').textContent).toBe('리뷰를 삭제했어요')
  expect(onCountsChanged).toHaveBeenCalledOnce()
  expect(calls).toEqual(['DELETE /reviews/502?me_id=1024'])
})

test('삭제하지 못하면 공통 저장 실패 토스트이고 창은 그대로이며 돌아가지 않는다', async () => {
  serve(() => json({}, 503))
  const { onBack, onCountsChanged } = open(MINE)
  await userEvent.click(screen.getByRole('button', { name: '삭제' }))
  const dialog = screen.getByRole('dialog', { name: '리뷰를 삭제할까요?' })
  await userEvent.click(within(dialog).getByRole('button', { name: '삭제' }))
  await vi.waitFor(() => expect(within(dialog).getByRole('button', { name: '삭제' })).toHaveProperty('disabled', false))
  expect(screen.getByRole('status').textContent).toBe('저장하지 못했어요. 다시 시도해 주세요')
  expect(screen.getByRole('dialog', { name: '리뷰를 삭제할까요?' })).toBeTruthy()
  expect(onBack).not.toHaveBeenCalled()
  expect(onCountsChanged).not.toHaveBeenCalled()
})

// 지워졌거나 숨겨진 리뷰(6-1절)와 보이지 않게 된 프로그램의 리뷰(6-5~6-7절)
const gone404 = () => json({ detail: { code: 'review_not_found' } }, 404)
const hidden404 = () => json({ detail: { code: 'program_not_found' } }, 404)
const SAVE_FAILED_TEXT = '저장하지 못했어요. 다시 시도해 주세요'

// 앱의 주소 표로 연다. 처음 받을 때는 리뷰를 주고, 그 뒤로는 다른 곳에서 그 리뷰를 지운 서버다.
test.each([
  ['도움이 됐어요', () => userEvent.click(helpful())],
  [
    '신고',
    async () => {
      await userEvent.click(screen.getByRole('button', { name: '더보기' }))
      await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
    },
  ],
])('%s가 404 review_not_found면 화면을 다시 받아 찾을 수 없는 화면이다(6-1절)', async (_, press) => {
  let served = false
  const calls = serve((method, path) => {
    if (path === '/me') return json(student)
    if (method === 'GET' && path === '/reviews/501' && !served) {
      served = true
      return json(OTHER)
    }
    return gone404()
  })
  render(<App router={createMemoryRouter(routes, { initialEntries: ['/reviews/501'] })} />)
  await screen.findByRole('heading', { level: 2, name: '김선배 님의 경험' })
  await press()
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(calls.filter((c) => c === 'GET /reviews/501')).toHaveLength(2)
})

test('도움이 됐어요가 404 program_not_found면 되돌리고 공통 저장 실패 토스트이며 화면에 머문다', async () => {
  serve(hidden404)
  const { onBack } = open()
  sentinel()
  await userEvent.click(helpful())
  await vi.waitFor(() => expect(screen.getByRole('status').textContent).toBe(SAVE_FAILED_TEXT))
  expect(helpful().textContent).toBe('도움이 됐어요 · 1')
  expect(onBack).not.toHaveBeenCalled()
})

test('삭제가 404 program_not_found면 공통 저장 실패 토스트이고 창은 그대로이며 돌아가지 않는다', async () => {
  serve(hidden404)
  const { onBack } = open(MINE)
  sentinel()
  await userEvent.click(screen.getByRole('button', { name: '삭제' }))
  const dialog = screen.getByRole('dialog', { name: '리뷰를 삭제할까요?' })
  await userEvent.click(within(dialog).getByRole('button', { name: '삭제' }))
  await vi.waitFor(() => expect(screen.getByRole('status').textContent).toBe(SAVE_FAILED_TEXT))
  await vi.waitFor(() => expect(within(dialog).getByRole('button', { name: '삭제' })).toHaveProperty('disabled', false))
  expect(screen.getByRole('dialog', { name: '리뷰를 삭제할까요?' })).toBeTruthy()
  expect(onBack).not.toHaveBeenCalled()
})

test('삭제가 404 review_not_found면(이미 지워짐) 지운 것과 같아 창을 닫은 뒤 이전 화면으로 가고 삭제 토스트는 없다', async () => {
  serve(gone404)
  const { onBack } = open(MINE)
  sentinel()
  await userEvent.click(screen.getByRole('button', { name: '삭제' }))
  await userEvent.click(within(screen.getByRole('dialog', { name: '리뷰를 삭제할까요?' })).getByRole('button', { name: '삭제' }))
  await vi.waitFor(() => expect(onBack).toHaveBeenCalledOnce())
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('status').textContent).toBe('앞 토스트')
})

// me_id(6-5~6-7절). 같은 브라우저의 다른 탭에서 다른 계정으로 로그인했으면 옛 탭의 도움이 됐어요·신고·삭제가 새 계정으로 처리되지 않는다.
// 409 account_changed는 토스트뿐이다. 화면을 다시 받지 않고(번호가 바뀐 것이지 리뷰가 바뀐 것이 아니다), 이동하지 않는다.
const changed = () => json({ detail: { code: 'account_changed' } }, 409)

test('도움이 됐어요가 409 account_changed면 되돌리고 계정 토스트이며 화면을 다시 받지 않는다', async () => {
  const calls = serve(changed)
  const { onBack } = open()
  await userEvent.click(helpful())
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  expect(helpful().textContent).toBe('도움이 됐어요 · 1')
  expect(helpful().getAttribute('aria-pressed')).toBe('false')
  expect(calls).toEqual(['PUT /reviews/501/helpful?me_id=1024'])
  expect(onBack).not.toHaveBeenCalled()
})

test('신고가 409 account_changed면 계정 토스트뿐이고 화면을 다시 받지 않는다', async () => {
  const calls = serve(changed)
  const { router, onBack } = open()
  await userEvent.click(screen.getByRole('button', { name: '더보기' }))
  await userEvent.click(screen.getByRole('button', { name: '신고하기' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  expect(calls).toEqual(['POST /reviews/501/report?me_id=1024'])
  expect(router.state.location.pathname).toBe('/reviews/501')
  expect(onBack).not.toHaveBeenCalled()
})

test('삭제가 409 account_changed면 계정 토스트이고 창은 그대로이며 돌아가지 않는다', async () => {
  const calls = serve(changed)
  const { onBack, onCountsChanged } = open(MINE)
  await userEvent.click(screen.getByRole('button', { name: '삭제' }))
  const dialog = screen.getByRole('dialog', { name: '리뷰를 삭제할까요?' })
  await userEvent.click(within(dialog).getByRole('button', { name: '삭제' }))
  expect(await screen.findByText(ACCOUNT_CHANGED)).toBeTruthy()
  await vi.waitFor(() => expect(within(dialog).getByRole('button', { name: '삭제' })).toHaveProperty('disabled', false))
  expect(screen.getByRole('dialog', { name: '리뷰를 삭제할까요?' })).toBeTruthy()
  expect(calls).toEqual(['DELETE /reviews/502?me_id=1024'])
  expect([onBack, onCountsChanged].map((f) => f.mock.calls.length)).toEqual([0, 0])
})

// me_id는 리뷰 화면이 붙을 때의 계정 번호다. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정이 낸 요청을 새 번호로 보내지 않는다.
test.each([
  [
    '도움이 됐어요',
    OTHER,
    () => userEvent.click(helpful()),
    'PUT /reviews/501/helpful?me_id=1024',
  ],
  [
    '신고',
    OTHER,
    async () => {
      await userEvent.click(screen.getByRole('button', { name: '더보기' }))
      await userEvent.click(await screen.findByRole('button', { name: '신고하기' })) // 창을 여는 옮기기가 root를 다시 받아 한 박자 늦게 열린다
    },
    'POST /reviews/501/report?me_id=1024',
  ],
  [
    '삭제',
    MINE,
    async () => {
      await userEvent.click(screen.getByRole('button', { name: '삭제' }))
      const dialog = await screen.findByRole('dialog', { name: '리뷰를 삭제할까요?' })
      await userEvent.click(within(dialog).getByRole('button', { name: '삭제' }))
    },
    'DELETE /reviews/502?me_id=1024',
  ],
])('%s의 me_id는 리뷰 화면이 붙을 때의 계정 번호다', async (_, data, press, sent) => {
  const calls = serve(() => (data === OTHER ? json({ helpful_count: 2, helped_by_me: true }) : noContent()))
  const { router } = open(data, { reload: true })
  me.id = 2048
  await act(() => router.revalidate())
  await press()
  await vi.waitFor(() => expect(calls).toContain(sent))
})

// 앱의 주소 표로 연다(받기 함수와 위쪽 줄).
function openApp(path: string, review: { status?: number; body: unknown }) {
  const calls = serve((_, p) =>
    p === '/me' ? json(student) : p === '/reviews/501' ? json(review.body, review.status ?? 200) : json({}, 404),
  )
  render(<App router={createMemoryRouter(routes, { initialEntries: [path] })} />)
  return calls
}

test("주소 /reviews/<번호>는 GET /api/reviews/<번호>를 받아 위쪽 줄 '리뷰' 아래에 그린다", async () => {
  const calls = openApp('/reviews/501', { body: OTHER })
  expect(await screen.findByRole('heading', { level: 1, name: '리뷰' })).toBeTruthy()
  expect(screen.getByRole('heading', { level: 2, name: '김선배 님의 경험' })).toBeTruthy()
  expect(calls).toContain('GET /reviews/501')
})

test('없는 리뷰(404)는 찾을 수 없는 화면이다', async () => {
  openApp('/reviews/501', { status: 404, body: { detail: { code: 'review_not_found' } } })
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
})

test('숫자가 아닌 번호는 부르지 않고 찾을 수 없는 화면이다', async () => {
  const calls = openApp('/reviews/abc', { body: OTHER })
  expect(await screen.findByText('찾을 수 없는 화면이에요')).toBeTruthy()
  expect(calls.filter((c) => c.includes('/reviews'))).toEqual([])
})
