/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

// 시험 환경(vitest)은 .css를 ?raw로 불러도 빈 글을 주므로 파일을 직접 읽는다(accent.test.ts와 같다).
const here = dirname(fileURLToPath(import.meta.url))
const read = (file: string) => readFileSync(join(here, file), 'utf8')
// 규칙의 선택자로 { } 안의 선언을 찾는다(주석은 뺀다). 같은 선택자가 여럿이면 선언을 이어 준다.
const rule = (css: string, selector: string) =>
  [...css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter(([, s]) => s.trim() === selector)
    .map(([, , body]) => body)
    .join(';')

// 파일럿 전 QA 화면 손보기(2026-10-26).
describe('마이페이지 바탕', () => {
  const css = read('mypage.css')

  it('바탕과 위쪽 줄이 회색(--fill)이 아니라 흰 바탕이다', () => {
    expect(css).not.toMatch(/body:has\(\.mypage\)/)
    expect(rule(css, '.bar-top.left-title')).not.toContain('--fill')
  })
})

describe('고르기 칸(.input.select-btn)', () => {
  it('오른쪽에 ⌄ 표시가 있고 글자가 표시를 가리지 않는다', () => {
    const select = rule(read('select.css'), '.input.select-btn')
    expect(select).toMatch(/background-image:\s*url\(/)
    expect(select).toMatch(/background-position:\s*right/)
    expect(select).toMatch(/padding-right:/)
  })
})

describe('만족도 별', () => {
  const css = read('reviews.css')

  it.each(['.stars .on', '.rv-edit .star-input .on'])('켜진 별(%s)은 노란색이다', (selector) => {
    expect(rule(css, selector)).toContain('color:var(--brand-yellow)')
  })
})

describe('참여했던 활동 창', () => {
  it('완료 버튼 줄은 창을 스크롤해도 창 맨 아래에 붙는다', () => {
    const foot = rule(read('activities.css'), '.past-foot')
    expect(foot).toContain('position:sticky')
    // 붙는 자리는 창의 아래 여백(20px)을 뺀 안쪽이라, 여백만큼 음수로 주어야 창 맨 아래에 닿아 목록이 그 틈으로 비치지 않는다
    expect(foot).toContain('bottom:calc(-1 * max(20px, env(safe-area-inset-bottom)))')
  })
})

describe('토스트', () => {
  it('스플래시에서도 다른 화면과 같은 자리(아래)에 뜬다', () => {
    expect(read('toast.css')).not.toContain('splash-login')
  })
})
