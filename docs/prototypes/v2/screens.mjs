// konnect_ui_v2.html에 담을 화면 목록. build_v2.mjs가 화면마다 앱을 열고 steps대로 누른 뒤 그려진 HTML을 꺼낸다.
// mock: 가짜 응답 상황(frontend/src/mocks/index.ts의 ?mock=). 비우면 로그인한 재학생이다.
// steps: { click: '글자' }는 글자(또는 aria-label)가 같은 버튼·링크를 누른다. sel을 주면 그 요소 중에서 찾는다.
//        { type: ['placeholder', '넣을 글자'] }는 그 칸에 글자를 넣는다.
// 가짜 데이터의 식별자: 프로그램 41230(program.json), 리뷰 501(review.json), 대화방 9001(chat-room.json)
const P = '/programs/41230'
const login = [{ click: '이메일로 로그인' }, { type: ['아이디', 'konnect.sample01'] }, { click: '인증번호 받기' }, { type: ['6자리 숫자', '123456'] }]

export const GROUPS = [
  [
    '처음 절차',
    [
      { name: '스플래시', path: '/login', mock: 'out' },
      { name: '로그인', path: '/login', mock: 'out', steps: [{ click: '이메일로 로그인' }] },
      { name: '로그인 (인증 뒤 신분 고르기)', path: '/login', mock: 'new', steps: [...login, { click: '재학생', sel: 'label' }] },
      { name: '약관 동의', path: '/login', mock: 'new', steps: [...login, { click: '재학생', sel: 'label' }, { click: '다음' }] },
      { name: '개인정보 처리방침 창', path: '/login', mock: 'out', steps: [{ click: '개인정보 처리방침' }] },
      { name: '재학생 온보딩', path: '/join', mock: 'onboarding' },
      { name: '온보딩 처음부터 확인 창', path: '/join', mock: 'onboarding', steps: [{ click: '이전' }] },
      { name: '졸업생 온보딩', path: '/join', mock: 'alumni,onboarding' },
    ],
  ],
  [
    '재학생',
    [
      { name: '홈', path: '/' },
      { name: '홈 · 맞춤 추천 기준 창', path: '/', steps: [{ click: '수정' }] },
      { name: '홈 · 정렬 창', path: '/', steps: [{ click: '마감순' }] },
      { name: '홈 (본인정보 입력 전)', path: '/', mock: 'locked' },
      { name: '홈 (관심 분야 안 고름)', path: '/', mock: 'noprefs' },
      { name: '프로그램 상세', path: P },
      { name: '프로그램 상세 · 내 정보 입력 창', path: P, steps: [{ click: '입력하기' }] },
      { name: '참여 리뷰', path: `${P}/reviews` },
      { name: '선배에게 질문하기', path: `${P}/seniors` },
      { name: '선배에게 질문하기 · 대화 요청 창', path: `${P}/seniors`, steps: [{ click: '대화 요청' }] },
      { name: '리뷰', path: '/reviews/501' },
      { name: '리뷰 쓰기', path: '/reviews/new?program=41230', mock: 'empty' },
      { name: '리뷰 수정 (내 리뷰)', path: '/reviews/501/edit', mock: 'mine' },
      { name: '달력', path: '/calendar' },
      { name: '채팅', path: '/chat' },
      { name: '대화방', path: '/chat/9001' },
      { name: '대화방 · 더 보기 창', path: '/chat/9001', steps: [{ click: '더 보기' }] },
      { name: '랭킹', path: '/ranking' },
      { name: '랭킹 · 점수 기준 창', path: '/ranking', steps: [{ click: '점수 기준' }] },
      { name: '알림', path: '/alerts' },
      { name: '마이페이지', path: '/me' },
      { name: '마이페이지 · 약관 및 정책 창', path: '/me', steps: [{ click: '약관 및 정책' }] },
      { name: '마이페이지 · 로그아웃 확인 창', path: '/me', steps: [{ click: '로그아웃' }] },
      { name: '마이페이지 · 탈퇴 확인 창', path: '/me', steps: [{ click: '탈퇴하기' }] },
      { name: '마이페이지 ([선택] 동의 안 함)', path: '/me', mock: 'noconsent' },
      { name: '마이페이지 (사진 바꾸기 켜짐)', path: '/me', mock: 'photo' },
      { name: '내 리뷰', path: '/me/reviews' },
      { name: '경험 나누기', path: '/share' },
    ],
  ],
  [
    '졸업생',
    [
      { name: '경험 나누기', path: '/share', mock: 'alumni' },
      { name: '경험 나누기 (후배 여럿)', path: '/share', mock: 'alumni,many' },
      { name: '동문 정보 다시 묻기 창', path: '/share', mock: 'alumni,reask' },
      { name: '프로그램 상세', path: P, mock: 'alumni' },
      { name: '함께 경험한 사람', path: `${P}/seniors`, mock: 'alumni' },
      { name: '채팅', path: '/chat', mock: 'alumni' },
      { name: '랭킹', path: '/ranking', mock: 'alumni' },
      { name: '알림', path: '/alerts', mock: 'alumni' },
      { name: '마이페이지', path: '/me', mock: 'alumni' },
      { name: '마이페이지 · 탈퇴 확인 창 (11/6 뒤)', path: '/me', mock: 'alumni,photo', steps: [{ click: '탈퇴하기' }] },
    ],
  ],
  [
    '대화방 상태',
    [
      { name: '받은 대화 요청', path: '/chat/9001', mock: 'received' },
      { name: '보낸 대화 요청', path: '/chat/9001', mock: 'sent' },
      { name: '미수락', path: '/chat/9001', mock: 'declined' },
      { name: '익명 질문, 상대가 나감', path: '/chat/9001', mock: 'left' },
      { name: '상대가 탈퇴함', path: '/chat/9001', mock: 'withdrawn' },
    ],
  ],
  [
    '빈 상태·그 밖',
    [
      { name: '참여 리뷰 없음', path: `${P}/reviews`, mock: 'empty' },
      { name: '선배 없음', path: `${P}/seniors`, mock: 'empty' },
      { name: '랭킹 빈 상태', path: '/ranking', mock: 'empty' },
      { name: '알림함 빈 상태', path: '/alerts', mock: 'empty' },
      { name: '내 리뷰 없음', path: '/me/reviews', mock: 'empty' },
      { name: '숨긴 내 리뷰', path: '/reviews/501', mock: 'hidden' },
      { name: '찾을 수 없는 화면', path: '/없는-주소' },
    ],
  ],
]
