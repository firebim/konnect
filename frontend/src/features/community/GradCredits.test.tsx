/// <reference types="node" />
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterEach, expect, test, vi } from 'vitest'
import credits from '../../mocks/board-credits.json'
import creditsEmpty from '../../mocks/board-credits-empty.json'
import { GradCredits } from './GradCredits.tsx'

// Notice 맨 위 졸업 정보 엔딩 크레딧(front.md F74, 시안 v2 GRADS·gradCreditsHtml, v2-1106 3-7절·4절).
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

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
  expect(within(box).queryByText('졸업 정보 · 각 학회에서 받았어요')).toBeNull() // #444에서 뺐다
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
test('이름 칸은 스크롤 칸이고 막대가 없으며 위아래 빈 칸으로 이름이 들고 난다(v2 #444)', () => {
  const css = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '../../styles/board.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
  expect(css).toMatch(/\.bd-cr-roll\{[^}]*overflow-y:auto;scrollbar-width:none/)
  expect(css).toContain('.bd-cr-roll::-webkit-scrollbar{display:none}')
  expect(css).toContain('.bd-cr-track{padding:170px 0;text-align:center}')
  expect(css).toContain('@media (prefers-reduced-motion:reduce){.bd-cr-track{padding:0}}')
  expect(css).not.toContain('@keyframes bd-credits')
})

// 저절로 올라가기와 손으로 넘기기(v2 crTick·crGrab·crLetGo). 그리기 차례를 손으로 돌린다.
function frames() {
  const waiting: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => waiting.push(cb))
  vi.stubGlobal('cancelAnimationFrame', () => waiting.splice(0))
  const now = vi.spyOn(performance, 'now').mockReturnValue(0)
  let t = 0
  // ms만큼 100ms 차례로 흘려보낸다.
  return {
    pass(ms: number) {
      for (const end = t + ms; t < end; ) {
        t += 100
        now.mockReturnValue(t)
        waiting.splice(0).forEach((cb) => cb(t))
      }
    },
  }
}
const media = (reduced: boolean) => vi.stubGlobal('matchMedia', () => ({ matches: reduced }))

async function roll() {
  serve(200, credits)
  render(<GradCredits />)
  const box = (await screen.findByRole('region', { name: '2026년 졸업 정보' })).querySelector<HTMLElement>('.bd-cr-roll')!
  Object.defineProperties(box, { scrollHeight: { value: 1000 }, clientHeight: { value: 170 } })
  return box
}

test('1초에 36px씩 올라가고 끝까지 가면 처음부터 다시 돈다', async () => {
  media(false)
  const clock = frames()
  const box = await roll()
  clock.pass(1000)
  // 열자마자 이름이 보이게 216px에서 시작한다.
  expect(box.scrollTop).toBeCloseTo(216 + 36)
  clock.pass(22000) // 830px에 닿는다
  expect(box.scrollTop).toBeLessThan(216)
})

test('손을 대면 멈추고, 떼면 3초 뒤 그 자리에서 다시 올라간다', async () => {
  media(false)
  const clock = frames()
  const box = await roll()
  clock.pass(100)
  fireEvent.pointerDown(box)
  box.scrollTop = 500 // 손으로 옮겼다
  clock.pass(5000)
  expect(box.scrollTop).toBe(500)
  fireEvent.pointerUp(document.body) // 칸 밖에서 놓아도 된다
  clock.pass(2900)
  expect(box.scrollTop).toBe(500)
  clock.pass(1100)
  expect(box.scrollTop).toBeCloseTo(536) // 멈춘 3초를 건너뛰고 1초만큼만 간다
})

test('손가락으로 밀면 브라우저가 pointercancel을 보내도 손을 뗄 때까지 멈춰 있다', async () => {
  media(false)
  const clock = frames()
  const box = await roll()
  fireEvent.touchStart(box)
  fireEvent.pointerDown(box)
  fireEvent.pointerCancel(box) // 터치 스크롤이 시작되면 온다
  box.scrollTop = 400
  clock.pass(5000)
  expect(box.scrollTop).toBe(400)
  fireEvent.touchEnd(box)
  clock.pass(4000)
  expect(box.scrollTop).toBeGreaterThan(400)
})

test('칸에 키보드 초점이 가고, 키로 옮기면 3초 멈춰 옮긴 자리를 덮어쓰지 않는다', async () => {
  media(false)
  const clock = frames()
  const box = await roll()
  expect(box.tabIndex).toBe(0)
  box.scrollTop = 600
  fireEvent.keyDown(box, { key: 'PageDown' })
  clock.pass(2900)
  expect(box.scrollTop).toBe(600)
  clock.pass(1000)
  expect(box.scrollTop).toBeGreaterThan(600)
})

test('터치가 취소돼도 멈춘 채로 남지 않는다', async () => {
  media(false)
  const clock = frames()
  const box = await roll()
  fireEvent.touchStart(box)
  box.scrollTop = 300
  fireEvent.touchCancel(box)
  clock.pass(4000)
  expect(box.scrollTop).toBeGreaterThan(300)
})

test('칸 위에서 휠을 굴리면 3초 멈추고, 칸 밖의 휠과 누름은 움직임을 멈추지 않는다', async () => {
  media(false)
  const clock = frames()
  const box = await roll()
  fireEvent.wheel(document.body)
  fireEvent.pointerDown(document.body)
  clock.pass(1000)
  expect(box.scrollTop).toBeCloseTo(216 + 36)
  fireEvent.wheel(box)
  box.scrollTop = 400
  clock.pass(2900)
  expect(box.scrollTop).toBe(400)
  clock.pass(1000)
  expect(box.scrollTop).toBeGreaterThan(400)
})

test('움직임 줄이기 설정이면 저절로 움직이지 않는다', async () => {
  media(true)
  const clock = frames()
  const box = await roll()
  clock.pass(3000)
  expect(box.scrollTop).toBe(0)
})
