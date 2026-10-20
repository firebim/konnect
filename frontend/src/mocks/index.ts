// 개발 서버에서 VITE_USE_MOCKS=true일 때 client.ts가 서버 대신 부른다(front.md F2 ②). 파일은 account·programs 명세 6-1절의 예시다.
// 주소 뒤 ?mock=으로 고른 상황과 바꾼 값은 sessionStorage에 두어 그 탭이 열려 있는 동안 기억한다.
import { ApiError } from '../api/client.ts'
import departments from './departments.json'
import gain from './gain.json'
import judge from './judge.json'
import noticesLocked from './notices-locked.json'
import notices from './notices.json'
import pick from './pick.json'
import plans from './plans.json'
import profileAlumni from './profile-alumni.json'
import profile from './profile.json'
import programAlumni from './program-alumni.json'
import program from './program.json'
import signup from './signup.json'

// 가짜 응답은 모양을 검사하지 않고 칸 이름으로 바로 고친다.
type Obj = Record<string, any>
type State = { mock: string[]; loggedIn: boolean; signingUp: boolean; me: Obj; signup: Obj }

const KEY = 'konnect-mock'

// 상황: alumni(졸업생), locked(본인정보 입력 전), out·new(로그인 안 됨), onboarding(온보딩 전), noconsent([선택] 동의 안 함),
// noprefs(관심 분야·참여 목적 안 고름)
function fresh(mock: string[]): State {
  const me: Obj = structuredClone(mock.includes('alumni') ? profileAlumni : profile)
  if (mock.includes('onboarding')) me.onboarded = false
  if (mock.includes('noconsent')) for (const k in me.consents) me.consents[k] = false
  if (mock.includes('noprefs') && me.student) Object.assign(me.student, { interests: [], purposes: [] })
  const loggedIn = !mock.includes('out') && !mock.includes('new')
  return { mock, loggedIn, signingUp: false, me, signup: structuredClone(signup) }
}

// 페이지를 연 뒤 처음 부를 때 한 번 읽는다. ?mock=이 저장된 상황과 다르면 그 상황으로 새로 시작하고,
// 같으면 이어 간다(새로 고쳐도 바꾼 값이 남는다). 빈 ?mock=은 처음 상태로 돌린다.
function load(): State {
  const picked = new URLSearchParams(location.search).get('mock')
  let saved: State | undefined
  try {
    const text = sessionStorage.getItem(KEY)
    if (text) saved = JSON.parse(text)
  } catch {
    // sessionStorage가 막혀 있으면 이 페이지 동안만 기억한다.
  }
  if (picked === null || (picked && picked === saved?.mock.join(','))) return saved ?? fresh([])
  return fresh(picked ? picked.split(',') : [])
}

const state = load()

// 보낸 칸을 내 정보에 얹는다. 맨 위에 있는 칸(name, department, notify_deadline)은 맨 위, 나머지는 student·alumni 안이다.
function merge(body: Obj) {
  for (const [k, v] of Object.entries(body)) {
    if (k in state.me) state.me[k] = v
    else state.me[state.me.role][k] = v
  }
}

// 담기 응답의 담은 인원은 목록 파일의 값에서 센다. 담기를 기억하지 않으므로 늘 처음 값이 기준이다.
function savedCount(path: string, saved: boolean) {
  const p = notices.items.find((i) => i.id === Number(path.split('/')[2]))
  return (p?.saved_count ?? 14) + (saved === !!p?.saved ? 0 : saved ? 1 : -1)
}

function respond(method: string, path: string, body: Obj): unknown {
  if (!state.loggedIn && !/^\/(auth|signup)\b/.test(path)) {
    throw new ApiError(401, 'not_logged_in', { code: 'not_logged_in' })
  }
  // 가입 중(인증 결과 new 뒤 계정을 만들기 전)이 아니면 /signup은 401 no_signup이다(account 6-4절).
  if (path === '/signup' && !state.signingUp) throw new ApiError(401, 'no_signup', { code: 'no_signup' })
  const kind = /^\/me\/consents\/(\w+)$/.exec(path)?.[1]
  if (method === 'PUT' && kind) {
    state.me.consents[kind] = body.agreed
    return state.me
  }
  // 식별자는 무엇이든 같은 파일이고, 상세의 id만 주소의 것으로 바꾼다.
  switch (`${method} ${path.replace(/\/\d+/g, '/{id}')}`) {
    case 'GET /me':
      return state.me
    case 'GET /signup':
      return state.signup
    case 'GET /departments':
      return departments
    case 'GET /programs':
      return state.mock.includes('locked') ? noticesLocked : notices
    case 'GET /programs/{id}':
      return { ...(state.me.role === 'alumni' ? programAlumni : program), id: Number(path.split('/')[2]) }
    case 'GET /programs/gain':
      return gain
    case 'GET /programs/pick':
      return pick
    case 'GET /me/plans':
      return plans
    case 'POST /programs/{id}/judge':
      return judge
    // 내 정보와 가입 중 상태를 바꾸는 요청은 보낸 값을 얹어 기억한다.
    case 'PATCH /me':
      merge(body)
      return state.me
    case 'PUT /signup':
      state.signup.role = body.role
      return state.signup
    case 'POST /signup':
      state.me = { ...structuredClone(state.signup.role === 'alumni' ? profileAlumni : profile), onboarded: false }
      // [선택] 동의는 보낸 agreements에서 그 신분의 키만 쓴다.
      for (const k in state.me.consents) state.me.consents[k] = body.agreements?.[k] === true
      state.loggedIn = true
      state.signingUp = false
      return state.me
    case 'POST /me/onboarding': {
      // 온보딩은 몇 학기 차(semester_now)를 받아 1을 뺀 이수 학기로 둔다(account 6-6절).
      const { semester_now, ...rest } = body
      merge(semester_now == null ? rest : { ...rest, semesters_done: semester_now - 1 })
      state.me.onboarded = true
      return state.me
    }
    case 'POST /auth/logout':
    case 'POST /me/withdraw':
    case 'POST /me/restart':
      state.loggedIn = false
      return null
    // 그 밖의 바꾸는 요청은 명세 예시의 성공 응답이다.
    case 'POST /auth/code':
      return { sent_to: 'konnect.sample01@gmail.com', expires_at: '2026-10-26T14:30:00+09:00', resend_at: '2026-10-26T14:21:00+09:00' }
    case 'POST /auth/verify':
      if (state.mock.includes('new')) {
        state.signingUp = true
        state.signup.role = null
        return { result: 'new' }
      }
      state.loggedIn = true
      return { result: 'member', role: state.me.role, onboarded: state.me.onboarded }
    case 'PUT /programs/{id}/save':
      return { saved: true, notify: body.notify, saved_count: savedCount(path, true) }
    case 'DELETE /programs/{id}/save':
      return { saved: false, notify: null, saved_count: savedCount(path, false) }
    case 'PUT /programs/{id}/tasks/{id}':
      return { done: body.done }
    case 'PUT /me/photo':
      return { photo_url: '/api/users/1024/photo?v=1730851200' }
    case 'DELETE /me/photo':
      return { photo_url: null }
  }
  throw new Error(`가짜 응답이 없다: ${method} ${path}`)
}

export function mockApi(method: string, path: string, body: unknown): unknown {
  const res = respond(method, path, (body ?? {}) as Obj)
  try {
    sessionStorage.setItem(KEY, JSON.stringify(state))
  } catch {
    // 막혀 있으면 이 페이지 동안만 기억한다.
  }
  // 화면이 받은 값을 고쳐도 기억한 값은 그대로 두려고 복사해 준다.
  return structuredClone(res)
}
