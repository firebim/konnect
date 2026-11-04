/// <reference types="node" />
import { render, screen, waitFor, within } from '@testing-library/react'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterEach, expect, test, vi } from 'vitest'
import credits from '../../mocks/board-credits.json'
import creditsEmpty from '../../mocks/board-credits-empty.json'
import { GradCredits } from './GradCredits.tsx'

// 전달합니다 맨 위 졸업 정보 엔딩 크레딧(front.md F74, 시안 v2 GRADS·gradCreditsHtml, v2-1106 3-7절·4절).
afterEach(() => vi.unstubAllGlobals())

function serve(status: number, body: unknown) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${input.replace(/^.*\/api/, '')}`)
      return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

test('올해 졸업 축하 제목, 인원, 학회별 이름, 끝 인사를 v2 순서로 보인다', async () => {
  const calls = serve(200, credits)
  render(<GradCredits />)
  const box = await screen.findByRole('region', { name: '2026년 졸업 정보' })
  expect(calls).toEqual(['GET /board/credits'])
  expect(within(box).getByText('졸업 정보 · 각 학회에서 받았어요')).toBeTruthy()
  expect(within(box).getByRole('heading', { name: '2026년 졸업을 축하합니다' })).toBeTruthy()
  expect(within(box).getByText('14명')).toBeTruthy()
  // 올라가는 줄: 학회 이름 다음에 그 학회 사람, 맨 끝에 응원 한 줄.
  const track = box.querySelector('.bd-cr-roll .bd-cr-track')!
  const lines = [...track.querySelectorAll('p')].map((p) => (p.classList.contains('bd-cr-soc') ? `[${p.textContent}]` : p.textContent))
  expect(lines).toEqual([
    '[E-bizen]', '김민준', '이서연', '박지호',
    '[ITIS]', '최유진', '정하늘', '강도윤', '윤서아',
    '[SITA]', '조현우', '한지민',
    '[X-ville]', '오세영', '임채원', '신동현',
    '[한사랑]', '서예린', '권태민',
    'Konnect가 여러분의 다음을 응원해요',
  ])
  expect(track.lastElementChild!.className).toBe('bd-cr-end')
})

test('groups가 비면 칸이 없다', async () => {
  const calls = serve(200, creditsEmpty)
  const { container } = render(<GradCredits />)
  await waitFor(() => expect(calls).toHaveLength(1))
  await new Promise((r) => setTimeout(r, 0))
  expect(container.innerHTML).toBe('')
})

test('받지 못하면 칸을 숨긴다', async () => {
  const calls = serve(500, {})
  const { container } = render(<GradCredits />)
  await waitFor(() => expect(calls).toHaveLength(1))
  await new Promise((r) => setTimeout(r, 0))
  expect(container.innerHTML).toBe('')
})

// 시험 환경은 .css를 ?raw로 불러도 빈 글을 주므로 파일을 직접 읽는다(look.test.ts와 같다).
test('이름 줄은 아래에서 위로 계속 올라가고, 움직임 줄이기 설정이면 멈추고 손으로 넘긴다(v2)', () => {
  const css = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '../../styles/board.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
  expect(css).toContain('.bd-cr-track{text-align:center;animation:bd-credits 22s linear -6s infinite}')
  expect(css).toContain('@keyframes bd-credits{from{transform:translateY(170px)}to{transform:translateY(-100%)}}')
  expect(css).toContain('@media (prefers-reduced-motion:reduce){.bd-cr-roll{overflow-y:auto}.bd-cr-track{animation:none}}')
})
