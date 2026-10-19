import type { ProgramItem } from '../../api/types.ts'
import type { PURPOSES } from '../../lib/category.ts'
import { daysLeft } from '../../lib/date.ts'

// 참여 목적별로 맞는 카테고리(programs 4-5절, PLAN-296). 관심 분야는 카테고리 키 그대로다.
// 참여 목적은 account의 칩과 같은 목록이어야 해서, 빠지거나 더 있으면 자료형 검사가 멈춘다.
const PURPOSE_CATEGORIES: Record<string, string[]> = {
  '진로 탐색': ['job', 'club'],
  '프로젝트 경험': ['club'],
  '취업 준비': ['job'],
  '해외 경험': ['intl'],
  '장학·생활비': ['sch'],
  '전공 심화': ['acad'],
} satisfies Record<(typeof PURPOSES)[number], string[]>

// 맞춤 추천(programs 4-5절). 마감 전·지원 가능·담지 않은 것 가운데 관심 분야나 참여 목적이 맞는 것을 최대 3개 고른다.
// 둘 다 맞는 것 → 관심 분야만 → 참여 목적만 순이고, 같은 순위면 마감이 빠른 것(모르면 맨 뒤)이 먼저다.
export function recommend(items: ProgramItem[], interests: string[], purposes: string[]) {
  const picked = []
  for (const item of items) {
    const category = item.category
    // 남은 날은 날짜로만 센다. 마감을 모르면 맨 뒤다.
    const days = item.apply_end === null ? Infinity : daysLeft(item.apply_end)
    // 화면을 자정 너머 열어 두어 마감일이 지난 것도 뺀다(DDay·홈 목록과 같다, base 7-3 표 2번 줄).
    if (item.closed || days < 0 || item.verdict !== 'ok' || item.saved || !category) continue
    const interest = interests.includes(category)
    // 여럿 맞으면 맞는 카테고리 수가 적은(더 구체적인) 목적 하나
    const purpose = purposes
      .filter((p) => PURPOSE_CATEGORIES[p]?.includes(category))
      .sort((a, b) => PURPOSE_CATEGORIES[a].length - PURPOSE_CATEGORIES[b].length)[0]
    if (!interest && !purpose) continue
    const deadline = days === 0 ? '오늘 마감' : days >= 1 && days <= 7 ? `마감 ${days}일 전` : null
    // 꼬리표는 참여 목적, 관심 분야, 지원 가능, 마감 순이고 빈칸을 빼고 '#'를 붙인다.
    const names = [purpose, interest && '관심 분야', '지원 가능', deadline].filter((n) => typeof n === 'string')
    const tags = names.map((n) => `#${n.replaceAll(' ', '')}`)
    picked.push({ item, tags, rank: interest && purpose ? 0 : interest ? 1 : 2, days })
  }
  picked.sort((a, b) => a.rank - b.rank || a.days - b.days)
  return picked.slice(0, 3).map(({ item, tags }) => ({ item, tags }))
}
