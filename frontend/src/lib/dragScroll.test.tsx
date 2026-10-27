import { fireEvent, render, screen } from '@testing-library/react'
import { StrictMode, useRef, useState } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { useDragScroll } from './dragScroll.ts'

// PC 마우스로 가로 줄을 잡아 끌어 넘기기(10/26 QA). jsdom은 스크롤하지 않고 포인터 잡기·scrollTo가 없어 손으로 둔다.
// 카드는 폭 100에 간격 20이라 장마다 120씩 떨어져 있고, 줄은 0~360까지 스크롤한다(브라우저처럼 끝에서 멈춘다).
function Row({ snap = false, onDrag }: { snap?: boolean; onDrag?: () => void }) {
  const ref = useRef<HTMLDivElement>(null)
  useDragScroll(ref, { snap, onDrag })
  return (
    <div ref={ref} data-testid="row">
      {['가', '나', '다', '라'].map((name) => (
        <button key={name} type="button" onClick={() => clicked(name)}>
          {name}
        </button>
      ))}
    </div>
  )
}
const clicked = vi.fn()

let left = 0
beforeEach(() => {
  left = 0
  clicked.mockClear()
  Object.defineProperty(HTMLElement.prototype, 'scrollLeft', { get: () => left, set: (v: number) => void (left = Math.min(360, Math.max(0, v))), configurable: true })
  Object.defineProperty(HTMLElement.prototype, 'scrollWidth', { get: () => 460, configurable: true })
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { get: () => 100, configurable: true })
  Object.defineProperty(HTMLElement.prototype, 'offsetLeft', {
    get(this: HTMLElement) {
      return this.parentElement ? [...this.parentElement.children].indexOf(this) * 120 : 0
    },
    configurable: true,
  })
  HTMLElement.prototype.setPointerCapture = vi.fn()
  HTMLElement.prototype.scrollTo = vi.fn(function (this: HTMLElement, o?: ScrollToOptions | number) {
    if (typeof o === 'object') left = o.left ?? left
  }) as typeof HTMLElement.prototype.scrollTo
})
afterEach(() => {
  for (const key of ['scrollLeft', 'scrollWidth', 'clientWidth', 'offsetLeft', 'setPointerCapture', 'scrollTo'])
    Reflect.deleteProperty(HTMLElement.prototype, key)
})

const mouse = { pointerType: 'mouse', pointerId: 1, button: 0, buttons: 1 }
// 버튼 '나' 위에서 누르고 x만큼 옮긴 뒤 놓는다. 브라우저처럼 놓은 뒤 click이 온다.
function drag(dx: number, at = '나') {
  const target = screen.getByRole('button', { name: at })
  fireEvent.pointerDown(target, { ...mouse, clientX: 200 })
  fireEvent.pointerMove(target, { ...mouse, clientX: 200 + dx / 2 })
  fireEvent.pointerMove(target, { ...mouse, clientX: 200 + dx })
  fireEvent.pointerUp(target, { ...mouse, clientX: 200 + dx })
  fireEvent.click(target)
}

test('마우스로 끌면 끈 만큼 넘어가고, 끈 뒤에는 클릭이 나가지 않는다', () => {
  const onDrag = vi.fn()
  render(<Row onDrag={onDrag} />)
  drag(-150)
  expect(left).toBe(150)
  expect(clicked).not.toHaveBeenCalled()
  expect(onDrag).toHaveBeenCalledOnce()
  // 끈 다음의 누르기는 그대로 클릭이다.
  fireEvent.click(screen.getByRole('button', { name: '다' }))
  expect(clicked).toHaveBeenCalledWith('다')
})

// 개발 서버는 StrictMode라 effect를 붙였다 떼고 다시 붙인다. 그 뒤에도 끌려야 한다.
test('StrictMode에서도 끌린다', () => {
  render(
    <StrictMode>
      <Row />
    </StrictMode>,
  )
  drag(-150)
  expect(left).toBe(150)
})

// 줄 안에서 누른 채 줄 밖으로 나가 놓으면 pointerup이 줄에 오지 않는다. 단추를 뗀 채 지나가기만 해서는 끌리지 않는다.
test('단추를 뗀 채 줄 위를 지나가기만 하면 끌리지 않는다', () => {
  const onDrag = vi.fn()
  render(<Row onDrag={onDrag} />)
  const target = screen.getByRole('button', { name: '나' })
  fireEvent.pointerDown(target, { ...mouse, clientX: 200 })
  fireEvent.pointerMove(target, { ...mouse, buttons: 0, clientX: 100 })
  fireEvent.pointerMove(target, { ...mouse, clientX: 50 })
  expect(left).toBe(0)
  expect(onDrag).not.toHaveBeenCalled()
})

test('조금(5px 미만) 움직이며 누르면 끌기가 아니라 클릭이다', () => {
  const onDrag = vi.fn()
  render(<Row onDrag={onDrag} />)
  drag(-3)
  expect(left).toBe(0)
  expect(clicked).toHaveBeenCalledWith('나')
  expect(onDrag).not.toHaveBeenCalled()
})

test('손가락·펜은 브라우저가 하던 대로 둔다', () => {
  render(<Row />)
  const target = screen.getByRole('button', { name: '나' })
  fireEvent.pointerDown(target, { pointerType: 'touch', pointerId: 2, button: 0, clientX: 200 })
  fireEvent.pointerMove(target, { pointerType: 'touch', pointerId: 2, button: 0, clientX: 50 })
  fireEvent.pointerUp(target, { pointerType: 'touch', pointerId: 2, button: 0, clientX: 50 })
  expect(left).toBe(0)
})

test('끄는 동안은 scroll-snap을 끄고, 놓으면 가까운 칸에 맞춘다', () => {
  render(<Row snap />)
  const row = screen.getByTestId('row')
  const target = screen.getByRole('button', { name: '가' })
  fireEvent.pointerDown(target, { ...mouse, clientX: 200 })
  fireEvent.pointerMove(target, { ...mouse, clientX: 170 })
  expect(row.style.scrollSnapType).toBe('none')
  fireEvent.pointerUp(target, { ...mouse, clientX: 170 })
  expect(row.style.scrollSnapType).toBe('')
  expect(left).toBe(0) // 30 끌어서는 첫 칸으로 돌아간다
})

test('snap 줄은 40px 넘게 끌면 끈 쪽의 다음 칸에 맞춘다', () => {
  render(<Row snap />)
  drag(-50)
  expect(left).toBe(120)
  drag(50, '다')
  expect(left).toBe(0)
})

test('snap이 없는 줄은 놓은 자리에 그대로 둔다', () => {
  render(<Row />)
  drag(-50)
  expect(left).toBe(50)
})

test('링크·그림을 끌어 옮기지 않게 끌어 놓기를 막는다', () => {
  render(<Row />)
  const event = new Event('dragstart', { bubbles: true, cancelable: true })
  screen.getByRole('button', { name: '나' }).dispatchEvent(event)
  expect(event.defaultPrevented).toBe(true)
})

// 경험 나누기 카드 줄처럼 조건에 따라 나중에 생기는 줄도 끌린다. 끄는 중에 화면을 다시 그려도(Recommend는 스크롤마다 그린다) 이어 끈다.
function Later() {
  const ref = useRef<HTMLDivElement>(null)
  const [shown, setShown] = useState(false)
  const [n, setN] = useState(0)
  useDragScroll(ref)
  return (
    <>
      <button type="button" onClick={() => setShown(true)}>
        보이기
      </button>
      <button type="button" onClick={() => setN(n + 1)}>
        다시 그리기 {n}
      </button>
      {shown && (
        <div ref={ref}>
          <button type="button">나</button>
        </div>
      )}
    </>
  )
}

test('나중에 생긴 줄도 끌리고, 끄는 중에 다시 그려도 이어 끈다', () => {
  render(<Later />)
  fireEvent.click(screen.getByRole('button', { name: '보이기' }))
  const target = screen.getByRole('button', { name: '나' })
  fireEvent.pointerDown(target, { ...mouse, clientX: 200 })
  fireEvent.pointerMove(target, { ...mouse, clientX: 150 })
  fireEvent.click(screen.getByRole('button', { name: /^다시 그리기/ }))
  fireEvent.pointerMove(target, { ...mouse, clientX: 100 })
  expect(left).toBe(100)
})
