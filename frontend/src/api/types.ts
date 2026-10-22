import type { components } from './schema'

type Schemas = components['schemas']

// 주고받는 데이터 모양. 서버 모델에서 만든 것은 schema.ts(gen:api)에서 가져오고, 아직 서버 모델이 없는 것(programs·community·notify)은
// 각 모듈 명세 6절의 칸 이름대로 손으로 더한다(base 6-3절). F42 ②·③에서 schema.ts로 바꾼다.

// programs 6-2절 GET /api/programs
export type ProgramList = { profile_ready: boolean; items: ProgramItem[] }

// programs 6-2절 GET /api/programs의 items 한 줄
export type ProgramItem = {
  id: number
  title: string
  dept: string
  category: string | null // 카테고리 키(sch 등). 아직 못 정했으면 null
  summary: string | null
  info: string | null
  apply_start: string | null // 'YYYY-MM-DD'
  apply_end: string | null // 'YYYY-MM-DD' 또는 'YYYY-MM-DDTHH:MM'(한국 시각)
  posted_at: string | null
  closed: boolean
  views: number
  saved_count: number
  saved: boolean
  notify: boolean | null
  verdict: 'ok' | 'no' | 'need_info' | 'check'
  reason: string | null
}

// programs 6-3절 GET /api/programs/{id}. 졸업생 응답에는 판정·담기·준비할 일 칸이 없다(PLAN-402).
type ProgramDetailBase = Pick<ProgramItem, 'id' | 'title' | 'dept' | 'category' | 'apply_start' | 'apply_end' | 'closed'> & {
  url: string // 공지 원문 주소
  needs_original: boolean // 원문 확인 필요(programs 4-3절)
  summary_table: [string, string][] // 공지 요약 표 [항목, 내용]. 글 속 날짜는 화면이 바꾼다
}

// 판정 줄의 조건 칩 하나(programs 4-3절)
export type Cond = {
  label: string
  state: 'pass' | 'fail' | 'missing' | 'unknown'
  tone: 'sem' | 'gpa' | 'lang' | 'major' | 'any' // 충족 칩을 채우는 색
  tip: string // 누르면 뜨는 설명
}

// 판정과 그 줄들. 상세(6-3절)와 판정 물어보기(6-6절) 응답이 같은 칸이다.
export type Judgement = Pick<ProgramItem, 'verdict' | 'reason'> & {
  conds: Cond[]
  asks: { field: string; text: string }[] // 비어 있는 내 정보 줄. field는 GET /api/me 칸 이름
  alt: ProgramItem | null // 대신 지원할 프로그램(programs 4-6절)
}
// 준비할 것(tasks)은 달력의 할 일 줄에서 프로그램 식별자만 뺀 모양이다. done은 담았고 끝냈으면 참이다.
export type StudentProgram = ProgramItem & ProgramDetailBase & Judgement & { tasks: Omit<PlanTask, 'program_id'>[] }
export type ProgramDetail = StudentProgram | ProgramDetailBase

// programs 6-8절 GET /api/me/plans. 마감을 모르면 bar_start·bar_end가 둘 다 null이다.
export type PlanProgram = {
  id: number
  title: string
  category: string | null
  bar_start: string | null // 모집 시작일, 없으면 마감 3일 전('YYYY-MM-DD')
  bar_end: string | null // 마감일('YYYY-MM-DD'. 마감에 시각이 있어도 날짜만 온다)
  closed: boolean
}

export type PlanTask = {
  program_id: number
  no: number
  date: string | null
  text: string
  done: boolean
  is_deadline: boolean
}

export type Plans = { programs: PlanProgram[]; tasks: PlanTask[] }

// programs 6-7절 GET /api/programs/gain. 칸 이름은 GET /api/me의 칸 이름이다.
export type Gain = { by_field: Record<string, number>; unknown_total: number }

// account 6-5절 GET /api/me의 student·alumni. 칸과 범위는 4-6절이고, 동의하지 않았거나 비었으면(온보딩 전의 학적 칸도) null
// (langs는 {}, 목록은 [])이다.
export type Student = NonNullable<Me['student']>
export type Alumni = NonNullable<Me['alumni']>

// account 6-5절 GET /api/me. 서버 모델에서 만든 자료형이다(gen:api).
export type Me = Schemas['Me']

// account 4-6절 student.academic_status, student.grad_plan
export type AcademicStatus = '재학' | '휴학' | '졸업예정'
export type GradPlan = { year: number; term: 2 | 8 }

// account 4-6절 alumni.career. 업종·직무·연차는 '재직 중'·'창업 또는 프리랜서'일 때만, 연차·prev는 alumni_share 동의 때만 있다.
export type CareerStatus = '재직 중' | '창업 또는 프리랜서' | '취업 준비 중' | '대학원 진학' | '기타'
export type Career = NonNullable<Alumni['career']>
export type CareerPart = Schemas['MeCareerPart']

// account 4-6절 student.langs. 값은 점수·밴드·등급 글자다(예: {"TOEIC": "850"}).
export type LangType = 'TOEIC' | 'TOEFL iBT' | 'IELTS' | 'TOEIC Speaking' | 'OPIc'
export type Langs = Partial<Record<LangType, string>>

// account 6-4절 GET /api/signup(가입 중)
export type Signup = Schemas['State']

// account 6-11절 GET /api/departments. 단과대학마다 학과 이름 목록이다.
export type College = Schemas['College']

// community 6-1절 사람 칸. 익명이면 {anon: true}, 탈퇴한 사람이면 null이다. photo_url은 2026-11-06 전에는 늘 null이다.
export type Person = {
  id: number
  name: string
  role: 'student' | 'alumni'
  department: string | null
  adm_year: number
  photo_url: string | null
}
export type PersonField = Person | { anon: true } | null

// community 6-21절 GET /api/community/summary. 채팅 메뉴 점, 마이페이지 칸, 경험 나누기 입구의 값이다(3-18절).
export type CommunitySummary = {
  chat_dot: boolean
  request_count: number // 채팅 요청 탭의 줄 수
  new_request: boolean // 받은 대기 중 요청이 있음
  waiting: number // 답을 기다리는 후배 수
  my_reviews: number
  activities: number // 참여한 활동 수(졸업생 칸)
}

// community 6-19절 GET /api/rank?role=
export type Rank = Omit<Schemas['Rank'], 'role' | 'podium' | 'list' | 'me'> & {
  role: 'student' | 'alumni'
  me: Omit<Schemas['MyRank'], 'role'> & { role: 'student' | 'alumni' }
  podium: (Omit<Schemas['Podium'], 'person'> & { person: Person })[]
  list: (Omit<Schemas['Listed'], 'person'> & { person: Person })[]
}

// community 6-20절 GET /api/me/rank-history. 최근 시즌이 먼저다.
export type RankHistoryList = {
  items: { season: string; role: 'student' | 'alumni'; rank: number; total: number; score: number }[]
}

// community 6-22절 POST /api/referrers/search. 찾은 졸업생 줄과 오늘 남은 찾기 횟수(left)다.
export type Referrer = { id: number; name: string; department: string | null; adm_year: number }
export type ReferrerSearch = { items: Referrer[]; left: number }

// community 6-12절 GET /api/people/{user_id}. stats는 이번 시즌 수이고 answers·fast·referred는 졸업생에게만 있다. button.kind는 재학생이 볼 때의 3-8절 버튼이고 졸업생이 보면 none이다.
export type PersonProfile = {
  person: Person
  career_line: string | null
  resp: { days: number | null; accept_rate: number | null } | null
  stats: { reviews: number; helpful: number; satisfied: number; answers?: number; fast?: number; referred?: number }
  score: number
  activities: { id: number; title: string; category: string | null; dept: string }[]
  recent_reviews: { id: number; program_title: string; score: number; body: string }[]
  connected: boolean
  button: { kind: 'chat'; request_id: number } | { kind: 'request' | 'request_locked' | 'pending' | 'declined' | 'blocked' | 'none' }
}

// community 6-12절 GET /api/people/{user_id}/topics. 대화 요청 창의 칩이고 program_id null이 기타 질문이다. status가 none인 것만 고를 수 있다.
export type ChatTopics = {
  items: { program_id: number | null; title: string; status: 'none' | 'pending' | 'declined' | 'connected' }[]
}

// community 6-14절 GET /api/chat. 줄 하나가 대화 요청 하나다. program은 programs brief의 칸이고 기타 질문이면 null이다.
// ended: 상대가 나갔거나 나를 차단함 'left', 상대가 탈퇴함 'withdrawn'. status는 보낸 요청(sent)에만 있다.
export type ChatRow = {
  id: number
  asker: boolean
  peer: PersonField
  program: { id: number; title: string; category: string | null; dept: string } | null
  last: { text: string; mine: boolean; hidden: boolean; at: string }
  unread: number
  ended: 'left' | 'withdrawn' | null
  status?: 'pending' | 'declined'
}
// rooms 전체 탭(수락됨), received 받은 대기 중 요청, sent 보낸 대기 중·미수락 요청. 묶음마다 마지막 글이 최근인 순이다.
export type ChatData = { rooms: ChatRow[]; received: ChatRow[]; sent: ChatRow[] }

// community 6-15절 GET /api/chat/{id}. 숨긴 글은 text가 빈 값이다.
export type ChatMessage = { id: number; mine: boolean; text: string; at: string; hidden: boolean }
// after를 주면 messages에는 그 번호 뒤의 글만 오고 나머지 칸은 늘 온다. 익명으로 온 방이면 peer가 {anon: true}다.
export type ChatRoomData = {
  id: number
  asker: boolean
  status: 'pending' | 'accepted' | 'declined'
  anon: boolean
  peer: PersonField
  program: ChatRow['program']
  ended: ChatRow['ended']
  thanked: boolean
  can_thank: boolean
  messages: ChatMessage[]
}

// community 6-2절 GET /api/programs/{id}/experience. 리뷰가 없으면 score_avg·tip이 null이다.
// people_count는 리뷰와 따로 센 선배 목록의 줄 수라(나를 뺀다) 리뷰가 없어도 0이 아닐 수 있다.
export type Experience = { review_count: number; score_avg: number | null; tip: string | null; people_count: number }

// community 6-11절 GET /api/programs/{id}/seniors. 줄은 도움 받은 후배가 많은 순이다. resp의 칸은 없으면 null이고,
// 졸업생이 보면 status·request_id가 null이다. request_id는 연결됨일 때 그 대화방이다.
export type SeniorRow = {
  person: Person
  term: string | null
  resp: { days: number | null; accept_rate: number | null } | null
  helped: number
  review: { id: number; score: number } | null
  status: 'none' | 'pending' | 'declined' | 'connected' | 'blocked' | null
  request_id: number | null
}
export type Seniors = { program: { id: number; title: string; category: string | null; dept: string }; items: SeniorRow[] }

// community 6-3절 GET /api/programs/{id}/reviews. items는 처음 쓴 때가 늦은 순이고 숨긴 리뷰는 없다. author가 null이면 탈퇴한 사람이다.
// my_review_id는 그 묶음의 내 리뷰(숨기지 않은 것 가운데 가장 최근, 없으면 숨긴 것)이고, my_review_hidden은 그것이 숨긴 리뷰인지다.
export type ReviewItem = { id: number; term: string; score: number; verified: boolean; mine: boolean; body: string; author: Person | null }
export type Reviews = {
  program: { id: number; title: string; category: string | null; dept: string }
  review_count: number
  score_avg: number | null
  recommend_count: number
  my_review_id: number | null
  my_review_hidden: boolean
  items: ReviewItem[]
}

// community 6-4절 GET /api/reviews/{id}. tip은 비었으면 빈 글이고, complete는 팁까지 채웠는지다. hidden이 참인 리뷰는 본인에게만 온다.
export type ReviewDetail = {
  id: number
  program: { id: number; title: string; category: string | null; dept: string }
  author: Person | null
  mine: boolean
  term: string
  score: number
  recommend: boolean
  body: string
  tip: string
  verified: boolean
  complete: boolean
  hidden: boolean
  helpful_count: number
  helped_by_me: boolean
  views: number | null
}

// community 6-8절 GET /api/me/reviews. 숨긴 리뷰도 hidden: true로 온다.
export type MyReviews = Schemas['MyReviews']

// notify 6-2절 GET /api/alerts. 알림 하나다. 묶음('오늘' 등)은 화면이 at으로 나눈다.
export type AlertKind = 'msg' | 'req' | 'acc' | 'due' | 'task' | 'rec'
export type AlertItem = {
  key: string
  kind: AlertKind
  label: string
  title: string
  sub: string
  category: string | null // 새 프로그램만. 카테고리 키
  at: string
  read: boolean
  link: string // 갈 주소(앞부분 없이)
}
export type Alerts = { items: AlertItem[] }
