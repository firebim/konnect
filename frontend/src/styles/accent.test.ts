/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

// 시험 환경(vitest)은 .css를 ?raw로 불러도 빈 글을 주므로 파일을 직접 읽는다.
const here = dirname(fileURLToPath(import.meta.url))
const read = (path: string) => {
  const text = readFileSync(join(here, path), 'utf8')
  expect(text.length).toBeGreaterThan(0)
  return text
}
const tokens = read('tokens.css')

// 앱 대표 파랑은 밝은 파랑이다(시안 fbba794, 결정 기록 2026-10-25-prototype-final-1025.md). 색을 직접 적은 곳 한 군데라도 옛 짙은 파랑이면 그 부분만 다른 색으로 보인다.
describe('대표 파랑', () => {
  it('밝은 화면의 파랑은 #2563EB, 누른 때 #1D4ED8, 옅은 바탕 #EFF6FF다', () => {
    const light = tokens.slice(0, tokens.indexOf('@media (prefers-color-scheme: dark)'))
    expect(light).toContain('--accent:#2563EB; --accent-press:#1D4ED8; --accent-weak:#EFF6FF;')
  })

  it('어두운 화면의 파랑은 그대로다', () => {
    expect(tokens).toContain('--accent:#5C9FE6; --accent-press:#4486D0; --accent-weak:#14263D;')
  })

  it.each(['tokens.css', 'card.css', 'calendar.css', 'splash.css', '../features/account/WelcomeDialog.tsx'])(
    '%s에 옛 짙은 파랑이 남지 않는다',
    (file) => {
      expect(read(file)).not.toMatch(/#004F9F|#003B78|#E9F0F8|rgba\(0,\s*79,\s*159/i)
    },
  )
})
