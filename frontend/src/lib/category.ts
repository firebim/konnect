// 카테고리 키와 이름(base 7-2절). 순서는 시안의 카테고리 순서이고, 색은 styles의 --f-키·--d-키다.
export const CATEGORIES = [
  { key: 'sch', name: '장학' },
  { key: 'job', name: '취업·인턴' },
  { key: 'intl', name: '국제교류' },
  { key: 'club', name: '교내활동' },
  { key: 'acad', name: '학사·전공' },
  { key: 'kor', name: '한국어·문화' },
] as const

// 참여 목적(account 4-6절, 시안 konnect_ui.html:1865). account의 칩과 programs의 맞춤 추천이 같이 쓴다.
export const PURPOSES = ['진로 탐색', '프로젝트 경험', '취업 준비', '해외 경험', '장학·생활비', '전공 심화'] as const
