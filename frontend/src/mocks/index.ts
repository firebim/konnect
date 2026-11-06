// 개발 서버에서 VITE_USE_MOCKS=true일 때 client.ts가 서버 대신 부른다(front.md F2 ②). 파일은 account·programs·community·notify 명세 6-1절의 예시다.
// 주소 뒤 ?mock=으로 고른 상황과 바꾼 값은 sessionStorage에 두어 그 탭이 열려 있는 동안 기억한다.
// 요청의 query는 Board 목록의 ?tab=, 홈 슬라이드의 ?cat=, 연락처의 ?role=만 받는다. 그 밖의 ?after= 같은 값은 받지 않아 늘 같은 파일이다.
import { ApiError } from '../api/client.ts'
import activities from './activities.json'
import alertsAlumni from './alerts-alumni.json'
import boardCredits from './board-credits.json'
import boardCreditsEmpty from './board-credits-empty.json'
import boardEmpty from './board-empty.json'
import boardKonnect from './board-konnect.json'
import boardNews from './board-news.json'
import boardPeople from './board-people.json'
import boardPostMine from './board-post-mine.json'
import alertsEmpty from './alerts-empty.json'
import alerts from './alerts.json'
import chatRoomAnonEnded from './chat-room-anon-ended.json'
import chatRoomMedia from './chat-room-media.json'
import chatRoomWithdrawn from './chat-room-withdrawn.json'
import chatRoom from './chat-room.json'
import chat from './chat.json'
import contactsAlumni from './contacts-alumni.json'
import contactsEmpty from './contacts-empty.json'
import contactsStudent from './contacts-student.json'
import departments from './departments.json'
import experienceEmpty from './experience-empty.json'
import experience from './experience.json'
import gain from './gain.json'
import judge from './judge.json'
import myReviews from './my-reviews.json'
import noticesLocked from './notices-locked.json'
import notices from './notices.json'
import personAsker from './person-asker.json'
import person from './person.json'
import pick from './pick.json'
import plans from './plans.json'
import profileAlumni from './profile-alumni.json'
import profile from './profile.json'
import programAlumni from './program-alumni.json'
import program from './program.json'
import pushKey from './push-key.json'
import rankEmpty from './rank-empty.json'
import rankHistoryEmpty from './rank-history-empty.json'
import rankHistory from './rank-history.json'
import rank from './rank.json'
import referrers from './referrers.json'
import reviewMineHidden from './review-mine-hidden.json'
import review from './review.json'
import reviewsEmpty from './reviews-empty.json'
import reviews from './reviews.json'
import seniors from './seniors.json'
import share from './share.json'
import signup from './signup.json'
import summary from './summary.json'
import topics from './topics.json'

// 가짜 응답은 모양을 검사하지 않고 칸 이름으로 바로 고친다.
type Obj = Record<string, any>
type State = { mock: string[]; loggedIn: boolean; signingUp: boolean; me: Obj; signup: Obj }

const KEY = 'konnect-mock'

// 상황: alumni(졸업생), locked(본인정보 입력 전), out·new(로그인 안 됨), onboarding(온보딩 전), noconsent([선택] 동의 안 함),
// noprefs(관심 분야 안 고름), reask(운영팀이 학과를 고쳐 동문 정보 제공을 다시 물음),
// photo(2026-11-06 뒤: 사진 바꾸기, '내 리뷰도 모두 지우기', 리뷰 쓰기의 참여 인증 칸 켜짐),
// empty(리뷰 없음, 경험한 선배 없음, 빈 랭킹·기록·알림함·내 리뷰), hidden(연 리뷰와 내 리뷰가 내 숨긴 리뷰), mine(연 리뷰가 팁을 비운 내 리뷰), left(대화방이 익명으로 온 질문이고 상대가 나감), withdrawn(대화방 상대가 탈퇴함),
// received·sent·declined(대화방이 받은 대기 중·보낸 대기 중·보낸 미수락 요청), media(대화방에 링크·사진·숨긴 사진이 있고 채팅 목록 첫 줄의 마지막 글이 사진, F95),
// many(경험 나누기에 답을 기다리는 후배 세 명: 남은 시간 4시간·21시간·없음, 시각은 지금 기준, 리뷰를 기다리는 활동 둘)
function fresh(mock: string[]): State {
  const me: Obj = structuredClone(mock.includes('alumni') ? profileAlumni : profile)
  if (mock.includes('onboarding')) me.onboarded = false
  if (mock.includes('reask')) Object.assign(me, { department: '소프트웨어학부', alumni_share_reask: true })
  if (mock.includes('noconsent')) for (const k in me.consents) me.consents[k] = false
  if (mock.includes('noprefs') && me.student) Object.assign(me.student, { interests: [], purposes: [] })
  if (mock.includes('photo')) me.features = { photo: true, delete_reviews: true }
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

// 대화방에서 수락·도움이 됐어요를 누른 방 번호(F55 ②). 새 글 묻기가 옛 상태로 되돌리지 않게 기억한다. 새로 고치면 처음으로 돌아간다.
const accepted = new Set<number>()
const thanked = new Set<number>()
// 거절한 요청 번호(F57). 경험 나누기의 답을 기다리는 후배에서 뺀다.
const declined = new Set<number>()
// Board 글마다 누른 반응(F70). 다시 받아도 누른 상태가 남는다. 새로 고치면 처음으로 돌아간다.
const boardReacted = new Map<number, boolean>()
// 채용 글로 보낸 문의(F73). 글 상세가 '수락 대기 중'이 된다. 새로 고치면 처음으로 돌아간다.
const boardAsked = new Map<number, Obj>()
const boardPost = (p: Obj): Obj => {
  const on = boardReacted.get(p.id)
  const q = boardAsked.has(p.id) ? { ...p, request: boardAsked.get(p.id) } : p
  return on === undefined || on === q.reacted ? q : { ...q, reacted: on, reactions: q.reactions + (on ? 1 : -1) }
}
// 올린 Board 글(F72). 늦게 올린 것이 앞이다. 새로 고치면 처음으로 돌아간다.
const boardMine: Obj[] = []
// 지운 글 번호(F105). 내 글 board-post-mine.json(3900)은 목록에는 없고 /board/3900으로 열어 고치기·지우기를 본다.
const boardGone = new Set<number>()
const boardAll = () => [...boardMine, ...boardKonnect.items, ...boardNews.items, boardPostMine].filter((p) => !boardGone.has(p.id))
// 내 글만 고치고 지운다(v2-1106 13절). 없으면 404, 남의 글은 403 not_author다.
const boardOwn = (id: number) => {
  const p = boardAll().find((x) => x.id === id)
  if (!p) throw new ApiError(404, 'post_not_found', { code: 'post_not_found' })
  if (!p.mine) throw new ApiError(403, 'not_author', { code: 'not_author' })
  return p
}
// 대상 재학생 채용에 졸업생이 반응하면 403 not_target이다(v2-1106 10-2, S69).
const boardReact = (id: number, on: boolean) => {
  const p = boardAll().find((x) => x.id === id)
  if (!p) throw new ApiError(404, 'post_not_found', { code: 'post_not_found' })
  if (p.target === 'student' && state.me.role === 'alumni') throw new ApiError(403, 'not_target', { code: 'not_target' })
  boardReacted.set(id, on)
  const { reactions, reacted } = boardPost(p)
  return { reactions, reacted }
}

// 대화방. received·sent·declined는 첫 질문 하나뿐인 받은 대기 중·보낸 대기 중·보낸 미수락 요청이다(받은 요청이면 그 질문이 상대 글).
function chatRoomOf(id: number): Obj {
  const m = state.mock
  const asker = !m.includes('received')
  if (!asker || m.includes('sent') || m.includes('declined')) {
    const status = accepted.has(id) ? 'accepted' : m.includes('declined') ? 'declined' : 'pending'
    return { ...chatRoom, id, asker, status, can_thank: false, messages: [{ ...chatRoom.messages[0], mine: asker }] }
  }
  const room = m.includes('left') ? chatRoomAnonEnded : m.includes('withdrawn') ? chatRoomWithdrawn : m.includes('media') ? chatRoomMedia : chatRoom
  return thanked.has(id) ? { ...room, id, thanked: true, can_thank: false } : { ...room, id }
}

// 경험 나누기 ?mock=many. 줄 세우기를 보이려고 일부러 급한 순서가 아니게 둔다.
function manyWaiting(): Obj[] {
  const at = (hours: number) => new Date(Date.now() + hours * 3_600_000).toISOString()
  const program = { id: 41533, title: '겨울방학 IT 기업 현장실습생 모집', category: 'job', dept: '경영대학' }
  const peer = { id: 1024, name: '이후배', role: 'student', department: '경영정보학부', adm_year: 2023, photo_url: null }
  return [
    { id: 9001, status: 'accepted', program, from_review: true, question: '면접은 몇 번 보셨어요?', asked_at: at(-30), peer, fast_until: null },
    { ...share.waiting[0], id: 9002, question: '팀 프로젝트는 어떻게 구하셨어요?', asked_at: at(-3), fast_until: at(21) },
    { ...share.waiting[0], id: 9003, asked_at: at(-20), fast_until: at(4) },
  ]
}

function respond(method: string, path: string, body: Obj, query: Obj): unknown {
  if (!state.loggedIn && !/^\/(auth|signup)\b/.test(path)) {
    throw new ApiError(401, 'not_logged_in', { code: 'not_logged_in' })
  }
  // 가입 중(인증 결과 new 뒤 계정을 만들기 전)이 아니면 /signup은 401 no_signup이다(account 6-4절).
  if (path === '/signup' && !state.signingUp) throw new ApiError(401, 'no_signup', { code: 'no_signup' })
  const kind = /^\/me\/consents\/(\w+)$/.exec(path)?.[1]
  if (method === 'PUT' && kind) {
    state.me.consents[kind] = body.agreed
    if (kind === 'alumni_share') state.me.alumni_share_reask = false
    return state.me
  }
  // 식별자는 무엇이든 같은 파일이고, 상세의 id만 주소의 것으로 바꾼다.
  const id = Number(path.split('/')[2])
  const empty = state.mock.includes('empty')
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
      return { ...(state.me.role === 'alumni' ? programAlumni : program), id }
    case 'GET /programs/gain':
      return gain
    case 'GET /programs/pick':
      return pick
    case 'GET /me/plans':
      return plans
    case 'POST /programs/{id}/judge':
      return judge
    // community 6-1절. 리뷰 하나와 대화방도 상세처럼 id만 주소의 것으로 바꾼다.
    case 'GET /programs/{id}/experience':
      return empty ? experienceEmpty : experience
    case 'GET /programs/{id}/reviews':
      return empty ? reviewsEmpty : reviews
    case 'GET /programs/{id}/seniors':
      // 졸업생에게도 요청 상태를 준다(v2-1106.md 3-6절).
      return empty ? { ...seniors, items: [] } : seniors
    case 'GET /reviews/{id}':
      if (state.mock.includes('mine')) return { ...reviewMineHidden, id, hidden: false, tip: '', complete: false }
      if (state.mock.includes('hidden')) return { ...reviewMineHidden, id }
      // 502는 가짜 참여 리뷰·내 리뷰의 내 리뷰다(참여 리뷰의 '내 리뷰 수정하기'가 연다).
      return id === reviewMineHidden.id ? { ...reviewMineHidden, hidden: false } : { ...review, id }
    case 'GET /me/reviews':
      if (empty) return { items: [] }
      return state.mock.includes('hidden') ? { items: myReviews.items.map((r) => ({ ...r, hidden: true })) } : myReviews
    case 'GET /me/activities':
      return activities
    case 'GET /people/{id}':
      // 1031은 나에게 문의한 활동과 쓴 리뷰가 있는 재학생이다(프로필 화면 /people/1031, v2-1106.md 11-8절).
      if (id === personAsker.person.id) return personAsker
      // 내 프로필에는 대화 버튼이 없고 연결된 것으로 보이지 않는다(서버와 같다)
      return id === state.me.id ? { ...person, connected: false, button: { kind: 'none', request_id: null } } : person
    case 'GET /people/{id}/topics':
      return topics
    case 'GET /chat':
      return state.mock.includes('media') ? { ...chat, rooms: chat.rooms.map((r, i) => (i ? r : { ...r, last_kind: 'image', last: { ...r.last, text: '' } })) } : chat
    case 'GET /chat/{id}':
      return chatRoomOf(id)
    case 'GET /share': {
      const waiting: Obj[] = state.mock.includes('many') ? manyWaiting() : share.waiting
      const todo: Obj[] = state.mock.includes('many')
        ? [...share.todo, { program: { id: 30123, title: '교환학생 파견 설명회', category: 'intl', dept: '국제교류팀' }, saved_count: 9, review_count: 1 }]
        : share.todo
      return {
        ...share,
        todo,
        waiting: waiting.filter((w) => !declined.has(w.id)).map((w) => (accepted.has(w.id) ? { ...w, status: 'accepted' } : w)),
      }
    }
    case 'GET /rank':
      return empty ? rankEmpty : rank
    case 'GET /contacts': {
      if (empty) return contactsEmpty
      // 내 줄은 내 번호와 같은 사람이다(서버와 같다).
      const items = (query.role === 'alumni' ? contactsAlumni : contactsStudent).items
      return { items: items.map((c) => ({ ...c, me: c.person.id === state.me.id })) }
    }
    case 'GET /me/rank-history':
      return empty ? rankHistoryEmpty : rankHistory
    case 'GET /community/summary':
      return summary
    // v2-1106 4절. 졸업생만 부른다(재학생이면 서버는 403이다).
    case 'GET /board': {
      const cats = query.tab === 'news' ? ['occasion', 'meetup'] : ['event', 'job', 'mixer']
      const base = (empty ? boardEmpty : query.tab === 'news' ? boardNews : boardKonnect).items
      return { items: [...boardMine.filter((p) => cats.includes(p.cat)), ...base].map(boardPost) }
    }
    // 올린 글을 내 글로 기억해 목록 맨 앞에 붙인다(4절 모양).
    case 'POST /board': {
      const post = {
        id: 3000 + boardMine.length,
        ...body,
        target: body.target ?? null,
        schedule: body.schedule || null,
        due: null,
        host: null,
        author: { id: state.me.id, name: state.me.name, role: state.me.role, department: state.me.department, adm_year: state.me.alumni?.adm_year, photo_url: state.me.photo_url },
        created_at: new Date().toISOString(),
        reactions: 0,
        reacted: false,
        mine: true,
        request: null,
      }
      boardMine.unshift(post)
      return { id: post.id }
    }
    case 'GET /board/{id}': {
      const p = boardAll().find((x) => x.id === id)
      if (!p) throw new ApiError(404, 'post_not_found', { code: 'post_not_found' })
      return boardPost(p)
    }
    // Notice 맨 위 졸업 정보(3-7절). 이름은 v2 GRADS와 같은 가짜다.
    // 받은 세 칸을 그 글에 합쳐 돌려준다(13절). 일시가 빈 값이면 null이다.
    case 'PATCH /board/{id}': {
      const p = boardOwn(id)
      Object.assign(p, { title: body.title, schedule: body.schedule || null, body: body.body })
      return boardPost(p)
    }
    case 'DELETE /board/{id}': {
      const p = boardOwn(id)
      boardGone.add(p.id)
      if (boardMine.includes(p)) boardMine.splice(boardMine.indexOf(p), 1) // 올린 글은 목록·슬라이드에서도 뺀다
      return null
    }
    case 'GET /board/credits':
      return empty ? boardCreditsEmpty : boardCredits
    // 재학생 홈 슬라이드(3-5절·12-2절): 재학생이 볼 수 있는 행사·채용·선후배 모임을 번갈아 놓고 앞의 5개(v2 boardPicks).
    // ?cat=event·job·mixer면 그 종류만 앞의 5개다(11-5절).
    case 'GET /board/picks': {
      const all = [...boardMine.filter((p) => ['event', 'job', 'mixer'].includes(p.cat)), ...(empty ? [] : boardKonnect.items)].map(boardPost)
      const open = all.filter((p) => p.target !== 'alumni')
      const lines = ['event', 'job', 'mixer'].map((c) => open.filter((p) => p.cat === c))
      if (query.cat) return { items: open.filter((p) => p.cat === query.cat).slice(0, 5) }
      const mixed = Array.from({ length: Math.max(...lines.map((l) => l.length)) }, (_, i) => lines.map((l) => l[i])).flat()
      return { items: mixed.filter(Boolean).slice(0, 5) }
    }
    case 'GET /board/{id}/people':
      return boardPeople
    case 'PUT /board/{id}/reaction':
      return boardReact(id, true)
    case 'DELETE /board/{id}/reaction':
      return boardReact(id, false)
    case 'POST /referrers/search':
      return referrers
    // notify 6-1절. 알림함의 신분은 내 정보를 따른다.
    case 'GET /alerts':
      return empty ? alertsEmpty : state.me.role === 'alumni' ? alertsAlumni : alerts
    case 'GET /push/key':
      return pushKey
    case 'PUT /push/subs':
      return null
    // 내 정보와 가입 중 상태를 바꾸는 요청은 보낸 값을 얹어 기억한다.
    case 'PATCH /me': {
      const { me_id, ...rest } = body // me_id는 칸이 아니다(account 6-7절)
      merge(rest)
      return state.me
    }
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
      const { semester_now, me_id, ...rest } = body // me_id는 칸이 아니다(6-6절)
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
      return { saved: true, notify: body.notify, saved_count: 15 }
    case 'DELETE /programs/{id}/save':
      return { saved: false, notify: null, saved_count: 14 }
    case 'PUT /programs/{id}/tasks/{id}':
      return { done: body.done }
    // 고른 활동은 기억하지 않아 다시 열면 activities.json 그대로다.
    case 'PUT /me/activities':
      return activities
    case 'POST /alerts/read':
      return null
    // 도움이 됐어요·신고·삭제도 기억하지 않아 다시 열면 가짜 리뷰 그대로다. 도움이 됐어요의 수는 review.json(1)에서 센다.
    case 'PUT /reviews/{id}/helpful':
      return { helpful_count: 2, helped_by_me: true }
    case 'DELETE /reviews/{id}/helpful':
      return { helpful_count: 1, helped_by_me: false }
    case 'POST /reviews/{id}/report':
    case 'DELETE /reviews/{id}':
      return null
    // 쓰거나 고친 리뷰도 기억하지 않는다. 새 리뷰 번호는 가짜 리뷰들과 겹치지 않는 수다.
    case 'POST /reviews':
    case 'PATCH /reviews/{id}':
      return { ...reviewMineHidden, ...body, id: id || 9001, hidden: false, complete: !!body.tip?.trim() }
    // 참여 인증 사진(6-9절, 204)도 기억하지 않아 배지는 붙지 않는다. ?mock=photo로 칸을 본다.
    case 'PUT /reviews/{id}/proof':
      return null
    // 피드백·문의(v2-1106.md 4절)도 기억하지 않는다.
    case 'POST /feedback':
      return { id: 31 }
    // 대화 요청도 기억하지 않아 프로필·칩의 상태는 그대로다. 채용 문의(board_post_id)만 그 글의 요청으로 기억한다.
    case 'POST /chat': {
      const sent = { id: 9010, status: 'pending' }
      if (body.board_post_id) boardAsked.set(body.board_post_id, sent)
      return sent
    }
    // 보낸 글은 기억하지 않아 다시 열면 없다. 번호는 가짜 대화방의 글보다 뒤다.
    case 'POST /chat/{id}/messages':
      return { id: Date.now(), mine: true, kind: body.kind ?? 'text', text: body.text, image_url: null, at: new Date().toISOString(), hidden: false }
    // 대화 사진(v2-1106 11-2절). 그림 주소는 가짜 응답이 없어 화면에는 깨진 그림이 보인다.
    case 'POST /chat/{id}/image': {
      const msg = Date.now()
      return { id: msg, mine: true, kind: 'image', text: '', image_url: `/api/chat/${id}/messages/${msg}/image`, at: new Date().toISOString(), hidden: false }
    }
    case 'POST /chat/{id}/accept':
      accepted.add(id)
      return chatRoomOf(id)
    case 'POST /chat/{id}/decline':
      declined.add(id)
      return { status: 'declined' }
    case 'POST /chat/{id}/undo-decline':
      declined.delete(id)
      return { status: 'pending' }
    case 'POST /chat/{id}/thanks':
      thanked.add(id)
      return { thanked: true }
    // 나가거나 차단한 방을 기억하지 않아 채팅 목록에 남는다.
    case 'POST /chat/{id}/report':
    case 'POST /chat/{id}/block':
    case 'POST /chat/{id}/leave':
      return null
    // 그림 주소(GET /api/users/{id}/photo)는 가짜 응답이 없어 화면에는 기본 사람 아이콘이 보인다.
    case 'PUT /me/photo':
      state.me.photo_url = '/api/users/1024/photo?v=1730851200'
      return { photo_url: state.me.photo_url }
    case 'DELETE /me/photo':
      state.me.photo_url = null
      return { photo_url: null }
  }
  throw new Error(`가짜 응답이 없다: ${method} ${path}`)
}

export function mockApi(method: string, path: string, body: unknown, query: Obj = {}): unknown {
  const res = respond(method, path, (body ?? {}) as Obj, query)
  try {
    sessionStorage.setItem(KEY, JSON.stringify(state))
  } catch {
    // 막혀 있으면 이 페이지 동안만 기억한다.
  }
  // 화면이 받은 값을 고쳐도 기억한 값은 그대로 두려고 복사해 준다.
  return structuredClone(res)
}
