import type { components } from './schema'

type Schemas = components['schemas']

// 주고받는 데이터 모양. 서버 모델에서 만든 schema.ts(gen:api)에서 가져온다(base 6-3절). 서버 모델이 화면보다 넓은 칸만 아래에서 좁힌다.

// programs 6-2절 GET /api/programs와 그 items 한 줄. 서버 모델에서 만든 자료형이다(gen:api).
// category는 카테고리 키(sch 등), apply_start는 'YYYY-MM-DD', apply_end는 'YYYY-MM-DD' 또는 'YYYY-MM-DDTHH:MM'(한국 시각)이다.
export type ProgramList = Schemas['ProgramList']
export type ProgramItem = Schemas['ProgramItem']

// programs 6-3절 GET /api/programs/{id}. 졸업생 응답(ProgramDetailBase)에는 판정·담기·준비할 일 칸이 없다(PLAN-402).
// summary_table은 공지 요약 표 [항목, 내용]이고 글 속 날짜는 화면이 바꾼다.
export type StudentProgram = Schemas['StudentProgram']
export type ProgramDetail = StudentProgram | Schemas['ProgramDetailBase']

// 판정과 그 줄들. 상세(6-3절)와 판정 물어보기(6-6절) 응답이 같은 칸이다. asks의 field는 GET /api/me 칸 이름이다.
export type Judgement = Schemas['Judgement']
export type Cond = Schemas['Cond']

// programs 6-8절 GET /api/me/plans. bar_start·bar_end는 날짜만('YYYY-MM-DD')이고 마감을 모르면 둘 다 null이다.
export type Plans = Schemas['Plans']
export type PlanProgram = Schemas['PlanProgram']
export type PlanTask = Schemas['PlanTask']

// programs 6-7절 GET /api/programs/gain. 칸 이름은 GET /api/me의 칸 이름이다.
export type Gain = Schemas['Gain']

// programs 6-9절 GET /api/programs/pick. 참여했던 활동 고르기(community)용이고 게시일이 늦은 순 50개다. 서버 모델에서 만든 자료형이다(gen:api).
export type PickList = Schemas['PickList']

// account 6-5절 GET /api/me의 student·alumni. 칸과 범위는 4-6절이고, 동의하지 않았거나 비었으면(온보딩 전의 학적 칸도) null
// (langs는 {}, 목록은 [])이다.
export type Student = NonNullable<Me['student']>
export type Alumni = NonNullable<Me['alumni']>

// account 6-5절 GET /api/me. 서버 모델에서 만든 자료형이다(gen:api).
// society는 v2-1106.md 3-1절의 소속 학회이고 고르지 않았으면 null이다. intro(한 줄 소개, 40자)·wish(희망 진로, 30자)는 비었으면 null이다.
// shortcut: 서버(S6x) 머지 전이라 손으로 적음. gen:api 뒤 Schemas[...]로 바꾼다
export type Me = Schemas['Me'] & ProfileText
type ProfileText = { society?: Society | null; intro?: string | null; wish?: string | null }

// v2-1106.md 2절 users.society의 여섯 값(시안 v2 SOCIETIES)
export const SOCIETIES = ['E-bizen', 'ITIS', 'SITA', 'X-ville', '한사랑', '무소속'] as const
export type Society = (typeof SOCIETIES)[number]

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
// shortcut: 서버 Person은 name·adm_year가 null일 수 있고(온보딩 전 사람이 API를 바로 부를 때) role이 str이라, 화면은 손으로 쓴 때처럼
// 온보딩을 마친 사람으로 좁혀 읽는다. 온보딩 전 사람이 community API를 부르지 못하게 한 뒤 서버 모델을 좁히고(F42 ③ 나머지) NarrowPerson을 지운다.
type Role = 'student' | 'alumni'
export type Person = Omit<Schemas['Person'], 'name' | 'role' | 'adm_year'> & { name: string; role: Role; adm_year: number }
export type PersonField = Person | Schemas['Anon'] | null
// 서버 모델 안의 사람 칸(Person)을 위의 좁은 Person으로 바꾼다. 목록·묶음 안까지 바꾼다.
type NarrowPerson<T> = T extends Schemas['Person'] ? Person : T extends object ? { [K in keyof T]: NarrowPerson<T[K]> } : T

// community 6-21절 GET /api/community/summary. 채팅 메뉴 점, 마이페이지 칸, 경험 나누기 입구의 값이다(3-18절).
// request_count는 채팅 요청 탭의 줄 수, new_request는 받은 대기 중 요청이 있는지, activities는 참여한 활동 수(졸업생 칸)다.
export type CommunitySummary = Schemas['Summary']

// community 6-19절의 내 순위 칸. 경험 나누기(GET /api/share)의 my_rank가 쓴다. 서버 모델의 role이 str이라 Person처럼 좁힌다.
export type MyRank = Omit<Schemas['MyRank'], 'role'> & { role: Role }

// v2-1106.md 4절 GET /api/rank. 순위에 드는 다섯 학회가 자리 순서대로 오고, me의 society가 무소속이거나 비면
// rank·score·goal_*·progress가 null이다. 위 학회가 없으면 goal_*가 null이고 progress가 100이다.
// shortcut: 서버(S61) 머지 전이라 손으로 적음. gen:api 뒤 Schemas[...]로 바꾼다
export type SocietyRank = {
  season: Schemas['Rank']['season']
  societies: { name: Society; members: number; score: number; rank: number; helped: number }[]
  me: {
    society: string | null
    rank: number | null
    score: number | null
    goal_rank: number | null
    goal_left: number | null
    progress: number | null
    waiting: number
  }
}

// v2-1106.md 4절 GET /api/contacts?role=. 순서는 정하지 않고 화면이 묶고 정렬한다. 학번을 입력하지 않은 사람은 adm_year가 null이고,
// me가 참인 줄은 내 줄이다. shortcut: 서버(S62) 머지 전이라 손으로 적음. gen:api 뒤 Schemas[...]로 바꾼다
export type ContactList = {
  items: { person: Omit<Person, 'adm_year'> & { adm_year: number | null }; society: Society | null; me: boolean }[]
}

// community 6-18절 GET /api/share. waiting은 오래 기다린 순이고 question은 후배의 가장 최근 글(숨긴 글이면 빈 값), asked_at은 그 글의 시각이다.
// fast_until은 빠른 응답 안내가 없으면 null이다. todo·done의 program은 programs brief의 칸이다. career_check는 11/6 뒤에 쓴다.
// my_rank는 MyRank다.
export type Share = Omit<NarrowPerson<Schemas['Share']>, 'my_rank'> & { my_rank: MyRank }

// community 6-20절 GET /api/me/rank-history. 최근 시즌이 먼저다. 서버 모델의 role이 str이라 MyRank처럼 좁힌다.
export type RankHistoryList = { items: (Omit<Schemas['RankRecord'], 'role'> & { role: Role })[] }

// community 6-22절 POST /api/referrers/search. 찾은 졸업생 줄과 오늘 남은 찾기 횟수(left)다.
export type Referrer = Schemas['Referrer']
export type ReferrerSearch = Schemas['ReferrerList']

// community 6-12절 GET /api/people/{user_id}. stats는 이번 시즌 수이고 answers·fast·referred는 졸업생에게만 있다. button.kind는
// 3-8절 버튼이고 보는 사람의 신분과 관계없다(v2-1106.md 3-6절). button.request_id는 kind가 chat일 때의 대화방이고 그 밖에는 null이다. 서버 모델은 둘을 나누지 않아 손으로 나눈다.
// recent_reviews의 program_title은 보이는 프로그램의 brief 제목이라 비지 않는데 서버 모델이 str | None이라 좁힌다.
// society·intro·wish는 v2-1106.md 3-1절이다.
// shortcut: 서버(S60) 머지 전이라 society·intro·wish를 손으로 적음. gen:api 뒤 Schemas[...]로 바꾼다
export type PersonProfile = Omit<NarrowPerson<Schemas['Profile']>, 'button' | 'recent_reviews'> & ProfileText & {
  button: { kind: 'chat'; request_id: number } | { kind: Exclude<Schemas['Button']['kind'], 'chat'>; request_id: null }
  recent_reviews: (Omit<Schemas['RecentReview'], 'program_title'> & { program_title: string })[]
}

// 대화방에서 여는 프로필 화면의 GET /api/people/{user_id}(v2-1106.md 11-4절). reviews는 보는 사람에게 보이는 그 사람의 리뷰 전체(처음 쓴 때가
// 늦은 순)이고 asked는 이 사람이 나에게 보낸 실명 요청의 활동이다(같은 활동은 한 번).
// shortcut: 서버(S73) 머지 전이라 손으로 적음. gen:api 뒤 Schemas[...]로 바꾼다
export type PersonPage = PersonProfile & {
  reviews: (PersonProfile['recent_reviews'][number] & { tip: string; recommend: boolean })[]
  asked: Schemas['Program'][]
}

// community 6-12절 GET /api/people/{user_id}/topics. 대화 요청 창의 칩이고 program_id null이 기타 질문이다. status가 none인 것만 고를 수 있다.
// title은 brief 제목이나 '기타 질문'이라 비지 않는데 서버 모델이 str | None이라 좁힌다.
export type ChatTopics = { items: (Omit<Schemas['Topic'], 'title'> & { title: string })[] }

// community 6-14절 GET /api/chat. 줄 하나가 대화 요청 하나다. program은 programs brief의 칸이고 기타 질문이면 null이다.
// ended: 상대가 나갔거나 나를 차단함 'left', 상대가 탈퇴함 'withdrawn'. status는 보낸 요청(sent, SentRoom)에만 있다.
// shortcut: 서버(S65) 머지 전이라 손으로 적음. gen:api 뒤 Schemas[...]로 바꾼다
// board_post는 Board 채용 글로 보낸 요청(채용 문의)의 그 글이고 아니면 null이다(v2-1106 3-6절). 화면은 주제를 '채용 · {제목}'으로 보인다.
type ChatBoardPost = { board_post: { id: number; title: string } | null }
// last_kind는 마지막 글의 종류다(v2-1106 11-2절). 화면은 사진이면 '사진', 링크면 '링크'로 보인다.
// shortcut: 서버(S71) 머지 전이라 손으로 적고 없으면 글(text)로 본다. gen:api 뒤 Schemas[...]로 바꾼다
type ChatLastKind = { last_kind?: ChatKind }
export type ChatRow = NarrowPerson<Schemas['Room'] | Schemas['SentRoom']> & ChatBoardPost & ChatLastKind
// rooms 전체 탭(수락됨), received 받은 대기 중 요청, sent 보낸 대기 중·미수락 요청. 묶음마다 마지막 글이 최근인 순이다.
export type ChatData = { [K in keyof Schemas['Rooms']]: (NarrowPerson<Schemas['Rooms'][K][number]> & ChatBoardPost & ChatLastKind)[] }

// community 6-15절 GET /api/chat/{id}. 숨긴 글은 text가 빈 값이다.
// kind는 글 종류(v2-1106 11-2절). 링크는 text가 주소이고, 사진은 text가 빈 값이며 image_url이 그 그림 주소다(숨긴 글은 null).
// shortcut: 서버(S71) 머지 전이라 손으로 적고 없으면 글(text)로 본다. gen:api 뒤 Schemas[...]로 바꾼다
export type ChatKind = 'text' | 'image' | 'link'
export type ChatMessage = Schemas['Message'] & { kind?: ChatKind; image_url?: string | null }
// after를 주면 messages에는 그 번호 뒤의 글만 오고 나머지 칸은 늘 온다. 익명으로 온 방이면 peer가 {anon: true}다.
export type ChatRoomData = Omit<NarrowPerson<Schemas['ChatRoom']>, 'messages'> & ChatBoardPost & { messages: ChatMessage[] }

// community 6-2절 GET /api/programs/{id}/experience. 리뷰가 없으면 score_avg·tip이 null이다.
// people_count는 리뷰와 따로 센 선배 목록의 줄 수라(나를 뺀다) 리뷰가 없어도 0이 아닐 수 있다.
export type Experience = Schemas['Experience']

// community 6-11절 GET /api/programs/{id}/seniors. 줄은 도움 받은 후배가 많은 순이다. resp의 칸은 없으면 null이고,
// 졸업생이 보면 status·request_id가 null이다. request_id는 연결됨일 때 그 대화방이다.
export type SeniorRow = NarrowPerson<Schemas['Senior']>
export type Seniors = NarrowPerson<Schemas['Seniors']>

// community 6-3절 GET /api/programs/{id}/reviews. items는 처음 쓴 때가 늦은 순이고 숨긴 리뷰는 없다. author가 null이면 탈퇴한 사람이다.
// my_review_id는 그 묶음의 내 리뷰(숨기지 않은 것 가운데 가장 최근, 없으면 숨긴 것)이고, my_review_hidden은 그것이 숨긴 리뷰인지다.
export type ReviewItem = NarrowPerson<Schemas['ReviewItem']>
export type Reviews = NarrowPerson<Schemas['ProgramReviews']>

// community 6-4절 GET /api/reviews/{id}. tip은 비었으면 빈 글이고, complete는 팁까지 채웠는지다. hidden이 참인 리뷰는 본인에게만 온다.
export type ReviewDetail = NarrowPerson<Schemas['Review']>
// PUT·DELETE /api/reviews/{id}/helpful
export type Helpful = Schemas['Helpful']

// community 6-8절 GET /api/me/reviews. 숨긴 리뷰도 hidden: true로 온다.
export type MyReviews = Schemas['MyReviews']

// community 6-10절 GET·PUT /api/me/activities. picked는 직접 고른 것, auto는 리뷰·질문으로 들어온 것이다(둘 다 참일 수 있다).
// 묶음마다 한 줄이고 program은 programs brief의 칸이다.
export type Activities = Schemas['Activities']

// notify 6-2절 GET /api/alerts. 알림 하나다. 묶음('오늘' 등)은 화면이 at으로 나눈다. category는 새 프로그램만 카테고리 키이고,
// link는 갈 주소(앞부분 없이)다.
export type AlertItem = Schemas['Alert']
export type AlertKind = AlertItem['kind']
export type Alerts = Schemas['Alerts']

// notify 6-4절 GET /api/push/key. VAPID 공개 키와 마감 휴대폰 알림을 보내는 날인지다.
export type PushKey = Schemas['PushKey']

// shortcut: 서버(S63·S64) 머지 전이라 손으로 적음. gen:api 뒤 Schemas[...]로 바꾼다
// v2-1106 4절 Board 글. GET /api/board?tab=의 items 한 줄(늦게 올린 것이 먼저), GET /api/board/{id}, GET /api/board/picks의 items 한 줄이
// 같은 모양이다. 행사(event)는 author가 null이고 host·due가 있으며, target은 채용(job)만 있다. request는 채용 글에 내가 보낸
// 가장 최근 대화 요청이다.
export type BoardCat = 'event' | 'job' | 'occasion' | 'meetup'
export type BoardPost = {
  id: number
  cat: BoardCat
  sub: string
  target: 'student' | 'alumni' | 'anyone' | null
  title: string
  schedule: string | null
  due: string | null
  host: string | null
  author: Person | null
  body: string
  created_at: string
  reactions: number
  reacted: boolean
  mine: boolean
  request: { id: number; status: 'pending' | 'accepted' | 'declined' } | null
}
export type BoardList = { items: BoardPost[] }
// PUT·DELETE /api/board/{id}/reaction
export type BoardReaction = { reactions: number; reacted: boolean }
// shortcut: 서버(S66) 머지 전이라 손으로 적음. gen:api 뒤 Schemas[...]로 바꾼다
// GET /api/board/credits(v2-1106 3-7절·4절). 올해(한국 날짜) 졸업 정보를 학회별로 묶은 것이다. 학회는 SOCIETIES 순서, 이름은 넣은 순서다.
export type BoardCredits = { year: number; total: number; groups: { society: string; names: string[] }[] }
