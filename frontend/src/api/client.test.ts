import { afterEach, expect, test, vi } from 'vitest'
import activities from '../mocks/activities.json'
import boardKonnect from '../mocks/board-konnect.json'
import boardNews from '../mocks/board-news.json'
import chatRoomAnonEnded from '../mocks/chat-room-anon-ended.json'
import chatRoomWithdrawn from '../mocks/chat-room-withdrawn.json'
import chatRoom from '../mocks/chat-room.json'
import chat from '../mocks/chat.json'
import departments from '../mocks/departments.json'
import experienceEmpty from '../mocks/experience-empty.json'
import experience from '../mocks/experience.json'
import gain from '../mocks/gain.json'
import judge from '../mocks/judge.json'
import myReviews from '../mocks/my-reviews.json'
import noticesLocked from '../mocks/notices-locked.json'
import notices from '../mocks/notices.json'
import person from '../mocks/person.json'
import pick from '../mocks/pick.json'
import plans from '../mocks/plans.json'
import profileAlumni from '../mocks/profile-alumni.json'
import profile from '../mocks/profile.json'
import programAlumni from '../mocks/program-alumni.json'
import program from '../mocks/program.json'
import rankEmpty from '../mocks/rank-empty.json'
import rankHistoryEmpty from '../mocks/rank-history-empty.json'
import rankHistory from '../mocks/rank-history.json'
import rank from '../mocks/rank.json'
import referrers from '../mocks/referrers.json'
import reviewMineHidden from '../mocks/review-mine-hidden.json'
import review from '../mocks/review.json'
import reviewsEmpty from '../mocks/reviews-empty.json'
import reviews from '../mocks/reviews.json'
import seniors from '../mocks/seniors.json'
import share from '../mocks/share.json'
import signup from '../mocks/signup.json'
import summary from '../mocks/summary.json'
import topics from '../mocks/topics.json'
import { api, ApiError } from './client.ts'

// 서버 대신 fetch가 돌려줄 응답(또는 닿지 못함)을 정한다.
function stubFetch(result: Response | Error) {
  const fetch = vi.fn(async () => {
    if (result instanceof Error) throw result
    return result
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.restoreAllMocks()
})

test('주소는 앞부분 뒤에 api와 경로를 붙인다', async () => {
  vi.stubEnv('BASE_URL', '/konnect/')
  const fetch = stubFetch(json(200, {}))
  await api('GET', '/programs')
  expect(fetch).toHaveBeenCalledWith('/konnect/api/programs', expect.anything())
})

test('쿠키가 함께 가고 본문은 JSON으로 주고받는다', async () => {
  const fetch = stubFetch(json(200, { ok: true }))
  const res = await api('POST', '/auth/code', { body: { email_id: 'konnect.sample01' } })
  expect(res).toEqual({ ok: true })
  expect(fetch).toHaveBeenCalledWith('/api/auth/code', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: '{"email_id":"konnect.sample01"}',
    signal: expect.any(AbortSignal),
  })
})

test('204는 빈 값이다', async () => {
  stubFetch(new Response(null, { status: 204 }))
  expect(await api<null>('POST', '/auth/logout', { body: {} })).toBeNull()
})

test('경로가 /글자 모양이 아니면 서버를 부르지 않고 오류를 던진다', async () => {
  const fetch = stubFetch(json(200, {}))
  await expect(api('POST', '/programs/../me/restart')).rejects.toThrow('api 경로')
  await expect(api('GET', '/programs/1?x=1')).rejects.toThrow('api 경로')
  // @ts-expect-error 앞의 '/'가 없으면 자료형 검사에서도 걸린다.
  await expect(api('GET', 'me')).rejects.toThrow('api 경로')
  expect(fetch).not.toHaveBeenCalled()
})

test('15초 안에 답이 없으면 status가 0이고 원래 오류를 cause로 붙인다', async () => {
  const timeout = vi.spyOn(AbortSignal, 'timeout')
  const aborted = new DOMException('signal timed out', 'TimeoutError')
  // jsdom의 DOMException은 Error가 아니라서 stubFetch 대신 바로 거절한다.
  const fetch = vi.fn().mockRejectedValue(aborted)
  vi.stubGlobal('fetch', fetch)
  const err = await api('GET', '/me').catch((e) => e)
  expect(timeout).toHaveBeenCalledWith(15_000)
  expect(fetch).toHaveBeenCalledWith('/api/me', expect.objectContaining({ signal: timeout.mock.results[0]?.value }))
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 0, code: '', detail: null, cause: aborted })
})

test('본문이 JSON이 아닌 200은 status가 0이다', async () => {
  stubFetch(new Response('<html>점검 중</html>', { status: 200 }))
  const err = await api('GET', '/me').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 0, code: '', detail: null })
})

test('본문을 JSON으로 바꾸지 못하는 코드 실수는 닿지 못함으로 바꾸지 않는다', async () => {
  const fetch = stubFetch(json(200, {}))
  await expect(api('PATCH', '/me', { body: { gpa: 1n } })).rejects.toThrow(TypeError)
  expect(fetch).not.toHaveBeenCalled()
})

test('query는 값이 null·undefined인 칸을 빼고 주소 뒤에 붙인다', async () => {
  // 세 번 부르므로 응답을 매번 새로 만든다(본문은 한 번만 읽힌다).
  const fetch = vi.fn(async (_url: string, _init?: RequestInit) => json(200, {}))
  vi.stubGlobal('fetch', fetch)
  await api('GET', '/programs', { query: { tab: 'saved', q: null, category: undefined } })
  await api('GET', '/programs/pick', { query: { q: '해외 연수', page: 2 } })
  await api('GET', '/programs', { query: { q: null } })
  expect(fetch.mock.calls.map((c) => c[0])).toEqual([
    '/api/programs?tab=saved',
    '/api/programs/pick?q=%ED%95%B4%EC%99%B8+%EC%97%B0%EC%88%98&page=2',
    '/api/programs',
  ])
})

test.each([
  ['File', new File(['png'], 'me.png', { type: 'image/png' })],
  ['Blob', new Blob(['jpg'], { type: 'image/jpeg' })],
  ['FormData', new FormData()],
])('%s 본문은 바꾸지 않고 보내고 Content-Type을 붙이지 않는다', async (_, body) => {
  const fetch = stubFetch(json(200, {}))
  await api('PUT', '/me/photo', { body })
  expect(fetch).toHaveBeenCalledWith('/api/me/photo', expect.objectContaining({ body, headers: undefined }))
})

test.each(['not_logged_in', 'no_signup'])('401 %s도 다른 오류처럼 ApiError만 던진다', async (code) => {
  stubFetch(json(401, { detail: { code } }))
  const err = await api('GET', '/signup').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 401, code, detail: { code } })
})

test('오류 응답은 상태 코드와 detail.code, 더 오는 칸을 가진 ApiError다', async () => {
  const detail = { code: 'too_soon', resend_at: '2026-10-26T14:20:00+09:00' }
  stubFetch(json(429, { detail }))
  const err = await api('POST', '/auth/code').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 429, code: 'too_soon', detail })
})

test('422는 code가 빈 글자이고 detail 목록을 그대로 둔다', async () => {
  const detail = [{ loc: ['body', 'gpa'], msg: 'Input should be less than or equal to 4.5', type: 'less_than_equal' }]
  stubFetch(json(422, { detail }))
  const err = await api('PATCH', '/me', { body: { gpa: 4.6 } }).catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 422, code: '', detail })
})

test('본문이 JSON이 아닌 500대는 code가 빈 글자다', async () => {
  stubFetch(new Response('<html>502 Bad Gateway</html>', { status: 502 }))
  const err = await api('GET', '/me').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 502, code: '', detail: null })
})

test('서버에 닿지 못하면 status가 0이다', async () => {
  stubFetch(new TypeError('Failed to fetch'))
  const err = await api('GET', '/me').catch((e) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 0, code: '', detail: null })
})

// ② 가짜 응답. 시험마다 새로 연 탭처럼 모듈과 sessionStorage를 비우고 주소를 정한다.
// keep이면 sessionStorage를 남겨 같은 탭에서 새로 고친 것처럼 한다.
async function mocked(search = '', { keep = false, env = 'true', dev = true } = {}) {
  vi.resetModules()
  vi.stubEnv('VITE_USE_MOCKS', env)
  vi.stubEnv('DEV', dev)
  stubFetch(new Error('가짜 응답을 켜면 서버를 부르지 않는다'))
  if (!keep) sessionStorage.clear()
  history.replaceState(null, '', `/${search}`)
  return (await import('./client.ts')).api
}

const verify = { body: { email_id: 'konnect.sample01', code: '482913' } }

test('VITE_USE_MOCKS가 true가 아니면 서버를 부른다', async () => {
  const api = await mocked('', { env: 'false' })
  const fetch = stubFetch(json(200, { from: 'server' }))
  expect(await api('GET', '/me')).toEqual({ from: 'server' })
  expect(fetch).toHaveBeenCalled()
})

test('개발 서버가 아니면(빌드한 것) VITE_USE_MOCKS가 true여도 서버를 부른다', async () => {
  const api = await mocked('', { dev: false })
  const fetch = stubFetch(json(200, { from: 'server' }))
  expect(await api('GET', '/me')).toEqual({ from: 'server' })
  expect(fetch).toHaveBeenCalled()
})

test.each([
  ['GET', '/me', profile],
  ['GET', '/departments', departments],
  ['GET', '/programs', notices],
  ['GET', '/programs/41230', program],
  ['POST', '/programs/41230/judge', judge],
  ['GET', '/programs/gain', gain],
  ['GET', '/me/plans', plans],
  ['GET', '/programs/pick', pick],
] as const)('가짜 응답: %s %s는 그 파일을 돌려주고 서버를 부르지 않는다', async (method, path, file) => {
  const api = await mocked()
  const fetch = stubFetch(json(200, {}))
  expect(await api(method, path)).toEqual(file)
  expect(fetch).not.toHaveBeenCalled()
})

test('가짜 응답: notices는 마감 전 9줄 이상이고 맞춤 추천 후보는 세 줄이다', () => {
  expect(notices.items.filter((i) => !i.closed).length).toBeGreaterThanOrEqual(9)
  const picks = notices.items.filter(
    (i) => i.verdict === 'ok' && !i.saved && !i.closed && profile.student.interests.includes(i.category ?? ''),
  )
  expect(picks.map((i) => i.id)).toEqual([41520, 41533, 41547])
  expect(noticesLocked).toEqual({ ...notices, profile_ready: false })
})

test('가짜 응답: PATCH /me는 보낸 칸을 얹고 기억한다', async () => {
  const api = await mocked()
  const body = { interests: ['job', 'intl'], purposes: ['해외 경험'], notify_deadline: false }
  const want = { ...profile, notify_deadline: false, student: { ...profile.student, interests: body.interests, purposes: body.purposes } }
  expect(await api('PATCH', '/me', { body })).toEqual(want)
  expect(await api('GET', '/me')).toEqual(want)
})

test('가짜 응답: PATCH /me에 실은 me_id는 칸으로 얹지 않는다', async () => {
  const api = await mocked()
  expect(await api('PATCH', '/me', { body: { me_id: profile.id, notify_deadline: false } })).toEqual({ ...profile, notify_deadline: false })
})

test('가짜 응답: PUT /me/consents/{kind}는 동의 값을 얹고 기억한다', async () => {
  const api = await mocked()
  expect(await api('PUT', '/me/consents/opt_info', { body: { agreed: false } })).toMatchObject({ consents: { opt_info: false } })
  expect(await api('GET', '/me')).toMatchObject({ consents: { opt_info: false } })
})

test('가짜 응답: 가입 중에 PUT /signup은 고른 신분을, POST /signup은 그 신분의 내 정보와 보낸 동의를 기억한다', async () => {
  const api = await mocked('?mock=new')
  await api('POST', '/auth/verify', verify)
  expect(await api('PUT', '/signup', { body: { role: 'student' } })).toEqual({ ...signup, role: 'student' })
  expect(await api('GET', '/signup')).toEqual({ ...signup, role: 'student' })
  await api('PUT', '/signup', { body: { role: 'alumni' } })
  const agreements = { age14: true, service: true, opt_career: false, alumni_share: true }
  const want = { ...profileAlumni, onboarded: false, consents: { opt_career: false, alumni_share: true } }
  expect(await api('POST', '/signup', { body: { agreements } })).toEqual(want)
  expect(await api('GET', '/me')).toEqual(want)
  // 계정을 만들었으므로 가입 중이 끝났다.
  expect(await api('GET', '/signup').catch((e) => e)).toMatchObject({ status: 401, code: 'no_signup' })
})

test.each([
  ['GET', '/signup'],
  ['PUT', '/signup'],
  ['POST', '/signup'],
] as const)('가짜 응답: 가입 중이 아니면 %s %s는 401 no_signup이다', async (method, path) => {
  const api = await mocked()
  expect(await api(method, path, { body: {} }).catch((e) => e)).toMatchObject({ status: 401, code: 'no_signup' })
})

test.each(['/auth/logout', '/me/withdraw', '/me/restart'] as const)('가짜 응답: POST %s 뒤에는 로그인 안 됨이다', async (path) => {
  const api = await mocked()
  expect(await api('POST', path, { body: {} })).toBeNull()
  expect(await api('GET', '/me').catch((e) => e)).toMatchObject({ status: 401, code: 'not_logged_in' })
})

test('가짜 응답: PUT …/save는 보낸 notify를 돌려준다', async () => {
  const api = await mocked()
  expect(await api('PUT', '/programs/41230/save', { body: { notify: false } })).toEqual({ saved: true, notify: false, saved_count: 15 })
})

test('가짜 응답: POST /me/onboarding은 보낸 칸을 얹고 onboarded를 참으로 기억한다', async () => {
  const api = await mocked('?mock=onboarding')
  const body = { me_id: profile.id, name: '고길동', academic_status: '재학', semester_now: 3, interests: ['sch'] }
  const want = {
    ...profile,
    name: '고길동',
    onboarded: true,
    student: { ...profile.student, academic_status: '재학', semesters_done: 2, interests: ['sch'] },
  }
  expect(await api('POST', '/me/onboarding', { body })).toEqual(want)
  expect(await api('GET', '/me')).toEqual(want)
})

test('가짜 응답: GET /programs/{id}는 주소의 식별자를 id로 돌려준다', async () => {
  let api = await mocked()
  expect(await api('GET', '/programs/41520')).toEqual({ ...program, id: 41520 })
  api = await mocked('?mock=alumni')
  expect(await api('GET', '/programs/41520')).toEqual({ ...programAlumni, id: 41520 })
})

// community 6-1절 목록. 식별자는 무엇이든 같은 파일이다.
test.each([
  ['GET', '/programs/41533/experience', experience],
  ['GET', '/programs/41533/reviews', reviews],
  ['GET', '/programs/41533/seniors', seniors],
  ['GET', '/me/reviews', myReviews],
  ['GET', '/me/activities', activities],
  ['GET', '/people/2048', person],
  ['GET', '/people/2048/topics', topics],
  ['GET', '/chat', chat],
  ['GET', '/share', share],
  ['GET', '/rank', rank],
  ['GET', '/me/rank-history', rankHistory],
  ['GET', '/community/summary', summary],
  ['POST', '/referrers/search', referrers],
] as const)('가짜 응답(community): %s %s는 그 파일이다', async (method, path, file) => {
  const api = await mocked()
  expect(await api(method, path, { body: {} })).toEqual(file)
})

test('가짜 응답(community): 선배 목록에 다섯 상태가 다 있고 랭킹은 다섯 학회가 점수 높은 순이다', () => {
  expect(seniors.items.map((i) => i.status).sort()).toEqual(['blocked', 'connected', 'declined', 'none', 'pending'])
  expect(rank.societies).toHaveLength(5)
  expect(rank.societies.map((r) => r.score)).toEqual([...rank.societies.map((r) => r.score)].sort((a, b) => b - a))
})

test('가짜 응답(community): 리뷰 하나와 대화방은 주소의 번호를 id로 돌려준다', async () => {
  const api = await mocked()
  expect(await api('GET', '/reviews/499')).toEqual({ ...review, id: 499 })
  expect(await api('GET', '/chat/9004')).toEqual({ ...chatRoom, id: 9004 })
})

test('상황: ?mock=empty는 리뷰 없음과 빈 랭킹·기록이다', async () => {
  const api = await mocked('?mock=empty')
  expect(await api('GET', '/programs/41533/experience')).toEqual(experienceEmpty)
  expect(await api('GET', '/programs/41533/reviews')).toEqual(reviewsEmpty)
  expect(await api('GET', '/rank')).toEqual(rankEmpty)
  expect(await api('GET', '/me/rank-history')).toEqual(rankHistoryEmpty)
})

test('상황: 내 리뷰는 ?mock=empty면 빈 목록, ?mock=hidden이면 모두 숨긴 리뷰다', async () => {
  expect(await (await mocked('?mock=empty'))('GET', '/me/reviews')).toEqual({ items: [] })
  const hidden = { items: myReviews.items.map((r) => ({ ...r, hidden: true })) }
  expect(await (await mocked('?mock=hidden'))('GET', '/me/reviews')).toEqual(hidden)
})

test.each([
  ['hidden', '/reviews/502', reviewMineHidden],
  ['left', '/chat/9005', chatRoomAnonEnded],
  ['withdrawn', '/chat/9006', chatRoomWithdrawn],
] as const)('상황: ?mock=%s는 %s에서 그 파일이다', async (mock, path, file) => {
  const api = await mocked(`?mock=${mock}`)
  expect(await api('GET', path)).toEqual(file)
})

test('상황: 저장된 것과 같은 ?mock=으로 새로 고치면 이어 가고, 빈 ?mock=은 처음 상태로 돌린다', async () => {
  let api = await mocked('?mock=alumni')
  await api('PATCH', '/me', { body: { name: '고길동' } })
  api = await mocked('?mock=alumni', { keep: true })
  expect(await api('GET', '/me')).toMatchObject({ role: 'alumni', name: '고길동' })
  api = await mocked('?mock=', { keep: true })
  expect(await api('GET', '/me')).toEqual(profile)
})

test('가짜 응답: 그 밖의 바꾸는 요청은 명세 예시의 성공 응답이다', async () => {
  const api = await mocked()
  expect(await api('PUT', '/programs/41520/save', { body: { notify: true } })).toEqual({ saved: true, notify: true, saved_count: 15 })
  expect(await api('DELETE', '/programs/41230/save')).toEqual({ saved: false, notify: null, saved_count: 14 })
  expect(await api('PUT', '/programs/41230/tasks/2', { body: { done: true } })).toEqual({ done: true })
  expect(await api('POST', '/auth/code', { body: { email_id: 'konnect.sample01' } })).toEqual({
    sent_to: 'konnect.sample01@gmail.com',
    expires_at: '2026-10-26T14:30:00+09:00',
    resend_at: '2026-10-26T14:21:00+09:00',
  })
  expect(await api('POST', '/auth/logout', { body: {} })).toBeNull()
})

test('가짜 응답: 바꾼 값은 같은 탭에서 새로 고쳐도 남는다', async () => {
  let api = await mocked()
  await api('PATCH', '/me', { body: { name: '고길동' } })
  api = await mocked('', { keep: true })
  expect(await api('GET', '/me')).toMatchObject({ name: '고길동' })
})

test('가짜 응답: sessionStorage가 막혀도 돌고 이 페이지 동안은 기억한다', async () => {
  const blocked = () => {
    throw new Error('막힘')
  }
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(blocked)
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(blocked)
  const api = await mocked('?mock=alumni')
  await api('PATCH', '/me', { body: { name: '고길동' } })
  expect(await api('GET', '/me')).toMatchObject({ role: 'alumni', name: '고길동' })
})

test('상황: ?mock=alumni는 졸업생이고 그 탭에서 기억한다', async () => {
  let api = await mocked('?mock=alumni')
  expect(await api('GET', '/me')).toEqual(profileAlumni)
  api = await mocked('', { keep: true })
  expect(await api('GET', '/programs/41230')).toEqual(programAlumni)
})

test('상황: ?mock=locked는 본인정보 입력 전 목록이다', async () => {
  const api = await mocked('?mock=locked')
  expect(await api('GET', '/programs')).toEqual(noticesLocked)
})

test('상황: ?mock=out은 로그인 안 됨이고 인증하면 member다', async () => {
  const api = await mocked('?mock=out')
  expect(await api('GET', '/me').catch((e) => e)).toMatchObject({ status: 401, code: 'not_logged_in' })
  expect(await api('POST', '/auth/verify', verify)).toEqual({ result: 'member', role: 'student', onboarded: true })
  expect(await api('GET', '/me')).toEqual(profile)
})

test('상황: ?mock=new는 로그인 안 됨이고 인증하면 new다', async () => {
  const api = await mocked('?mock=new')
  expect(await api('GET', '/programs').catch((e) => e)).toMatchObject({ status: 401, code: 'not_logged_in' })
  expect(await api('GET', '/signup').catch((e) => e)).toMatchObject({ status: 401, code: 'no_signup' })
  expect(await api('POST', '/auth/verify', verify)).toEqual({ result: 'new' })
  // 가입 중이 되고 신분은 아직 고르지 않았다.
  expect(await api('GET', '/signup')).toEqual({ ...signup, role: null })
  expect(await api('GET', '/me').catch((e) => e)).toMatchObject({ status: 401 })
})

test('상황: 쉼표로 여럿을 고른다(?mock=alumni,onboarding,noconsent)', async () => {
  const api = await mocked('?mock=alumni,onboarding,noconsent')
  expect(await api('GET', '/me')).toEqual({ ...profileAlumni, onboarded: false, consents: { opt_career: false, alumni_share: false } })
})

test('상황: ?mock=onboarding은 온보딩 전이고 온보딩을 마치면 기억한다', async () => {
  const api = await mocked('?mock=onboarding')
  expect(await api('GET', '/me')).toMatchObject({ onboarded: false })
  expect(await api('POST', '/me/onboarding', { body: { name: '홍길동' } })).toMatchObject({ onboarded: true })
  expect(await api('GET', '/me')).toMatchObject({ onboarded: true })
})

test('상황: ?mock=noconsent는 [선택]에 동의하지 않은 재학생이다', async () => {
  const api = await mocked('?mock=noconsent')
  expect(await api('GET', '/me')).toMatchObject({ role: 'student', consents: { opt_info: false } })
})

test('상황: ?mock=received·sent·declined는 첫 질문 하나뿐인 받은 대기 중·보낸 대기 중·보낸 미수락 방이고, 수락하면 기억한다', async () => {
  const api = await mocked('?mock=received')
  const ask = chatRoom.messages[0]
  expect(await api('GET', '/chat/9001')).toEqual({
    ...chatRoom,
    asker: false,
    status: 'pending',
    can_thank: false,
    messages: [{ ...ask, mine: false }],
  })
  expect(await api('POST', '/chat/9001/accept')).toMatchObject({ status: 'accepted' })
  expect(await api('GET', '/chat/9001')).toMatchObject({ status: 'accepted' })
  expect(await (await mocked('?mock=sent'))('GET', '/chat/9001')).toMatchObject({ asker: true, status: 'pending', messages: [ask] })
  expect(await (await mocked('?mock=declined'))('GET', '/chat/9001')).toMatchObject({ status: 'declined', messages: [ask] })
})

// Board 목록은 ?tab=으로 게시판을 고르고, 누른 반응은 다시 받아도 남는다(front.md F70, v2-1106 7절).
test('가짜 Board 목록은 tab으로 고르고 반응을 기억한다', async () => {
  const api = await mocked('?mock=alumni')
  type List = { items: { id: number; reactions: number; reacted: boolean }[] }
  expect(await api<List>('GET', '/board', { query: { tab: 'konnect' } })).toEqual(boardKonnect)
  expect(await api<List>('GET', '/board', { query: { tab: 'news' } })).toEqual(boardNews)
  // 맨 앞은 대상 재학생 채용이라 졸업생은 반응하지 못한다(v2-1106 10-2). 둘째(행사)로 본다.
  await expect(api('PUT', `/board/${boardKonnect.items[0].id}/reaction`, { query: { me_id: 2048 } })).rejects.toMatchObject({ status: 403, code: 'not_target' })
  const first = boardKonnect.items[1]
  expect(await api('PUT', `/board/${first.id}/reaction`, { query: { me_id: 2048 } })).toEqual({ reactions: first.reactions + 1, reacted: true })
  const again = await api<List>('GET', '/board', { query: { tab: 'konnect' } })
  expect(again.items[1]).toMatchObject({ reactions: first.reactions + 1, reacted: true })
  expect(await api('DELETE', `/board/${first.id}/reaction`)).toEqual({ reactions: first.reactions, reacted: false })
  expect(await api('GET', '/board', { query: { tab: 'konnect' } })).toEqual(boardKonnect)
})

// 올린 글은 내 글로 그 게시판 맨 앞에 붙는다(front.md F72).
test('가짜 Board 글쓰기는 올린 글을 그 게시판 맨 앞에 내 글로 붙인다', async () => {
  const api = await mocked('?mock=alumni')
  type List = { items: { id: number; title: string; mine: boolean; target: string | null; author: { name: string } | null }[] }
  const body = { cat: 'meetup', sub: '학번', title: '08학번 동기 모임', schedule: '', body: '오랜만에 봐요' }
  const { id } = await api<{ id: number }>('POST', '/board', { query: { me_id: 2048 }, body })
  const got = await api<List>('GET', '/board', { query: { tab: 'news' } })
  expect(got.items[0]).toMatchObject({ id, title: '08학번 동기 모임', mine: true, target: null, author: { name: '김선배' } })
  expect(got.items).toHaveLength(boardNews.items.length + 1)
  expect(await api<List>('GET', '/board', { query: { tab: 'konnect' } })).toEqual(boardKonnect)
  expect(await api(`GET`, `/board/${id}`)).toMatchObject({ id, sub: '학번' })
})

test('가짜 홈 슬라이드에는 올린 재학생·누구나 채용도 들어간다', async () => {
  const api = await mocked('?mock=alumni')
  const body = { cat: 'job', sub: '인턴', target: 'anyone', title: '새 인턴', schedule: '', body: '내용' }
  const { id } = await api<{ id: number }>('POST', '/board', { query: { me_id: 2048 }, body })
  const picks = await api<{ items: { id: number }[] }>('GET', '/board/picks')
  expect(picks.items.map((p) => p.id)).toContain(id)
})

test('가짜 홈 슬라이드는 empty여도 올린 채용은 들어간다', async () => {
  const api = await mocked('?mock=alumni,empty')
  const body = { cat: 'job', sub: '인턴', target: 'anyone', title: '첫 인턴', schedule: '', body: '내용' }
  const { id } = await api<{ id: number }>('POST', '/board', { query: { me_id: 2048 }, body })
  expect((await api<{ items: { id: number }[] }>('GET', '/board/picks')).items.map((p) => p.id)).toEqual([id])
})

test('가짜 홈 슬라이드는 행사·재학생과 누구나 채용·선후배 모임을 번갈아 앞의 5개이고, empty면 비었다', async () => {
  type List = { items: { id: number }[] }
  const api = await mocked('')
  expect((await api<List>('GET', '/board/picks')).items.map((p) => p.id)).toEqual([1, 6, 21, 2, 8])
  const none = await mocked('?mock=empty')
  expect(await none<List>('GET', '/board/picks')).toEqual({ items: [] })
})
