import type { ProgramItem } from '../../api/types.ts'
import { daysLeft } from '../../lib/date.ts'

// 맞춤 추천(programs 4-5절). 마감 전·지원 가능·담지 않은 것 가운데 관심 분야(카테고리 키 그대로)가 맞는 것을 최대 3개 고른다.
// 마감이 빠른 것(모르면 맨 뒤)이 먼저다.
export function recommend(items: ProgramItem[], interests: string[]) {
  const picked = []
  for (const item of items) {
    const category = item.category
    // 남은 날은 날짜로만 센다. 마감을 모르면 맨 뒤다.
    const days = item.apply_end === null ? Infinity : daysLeft(item.apply_end)
    // 화면을 자정 너머 열어 두어 마감일이 지난 것도 뺀다(DDay·홈 목록과 같다, base 7-3 표 2번 줄).
    if (item.closed || days < 0 || item.verdict !== 'ok' || item.saved || !category) continue
    if (!interests.includes(category)) continue
    const deadline = days === 0 ? '오늘 마감' : days >= 1 && days <= 7 ? `마감 ${days}일 전` : null
    // 꼬리표는 관심 분야, 지원 가능, 마감 순이고 빈칸을 빼고 '#'를 붙인다.
    const tags = ['관심 분야', '지원 가능', deadline].filter((n) => typeof n === 'string').map((n) => `#${n.replaceAll(' ', '')}`)
    picked.push({ item, tags, days })
  }
  picked.sort((a, b) => a.days - b.days)
  return picked.slice(0, 3).map(({ item, tags }) => ({ item, tags }))
}
