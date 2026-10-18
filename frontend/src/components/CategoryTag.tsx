import { CATEGORIES } from '../lib/category.ts'

// 카테고리를 못 정했거나(null) 표에 없는 키면 아무것도 그리지 않는다(DIFF-262).
export function CategoryTag({ category }: { category: string | null }) {
  const found = CATEGORIES.find((c) => c.key === category)
  return found ? <span className={`cat-word cat-${found.key}`}>{found.name}</span> : null
}
