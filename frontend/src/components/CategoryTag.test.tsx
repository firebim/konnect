import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { CATEGORIES } from '../lib/category.ts'
import { CategoryTag } from './CategoryTag.tsx'

test('카테고리 키는 시안 순서대로 여섯이다', () => {
  expect(CATEGORIES.map((c) => c.key)).toEqual(['sch', 'job', 'intl', 'club', 'acad', 'kor'])
})

test.each([
  ['sch', '장학'],
  ['job', '취업·인턴'],
  ['intl', '국제교류'],
  ['club', '교내활동'],
  ['acad', '학사·전공'],
  ['kor', '한국어·문화'],
])('키 %s → 이름표 %s, 그 카테고리 색', (key, name) => {
  render(<CategoryTag category={key} />)
  expect(screen.getByText(name).className).toBe(`cat-word cat-${key}`)
})

test.each([null, 'etc'])('키가 %s면 아무것도 그리지 않는다', (key) => {
  const { container } = render(<CategoryTag category={key} />)
  expect(container.innerHTML).toBe('')
})
