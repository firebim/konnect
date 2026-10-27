import { useEffect, useEffectEvent, useRef, type RefObject } from 'react'

// 이만큼(px) 움직이기 전에는 끌기가 아니라 누르기다.
const SLOP = 5
// snap 줄에서 이만큼 넘게 끌고 놓으면 끈 쪽의 다음 칸, 아니면 가까운 칸에 맞춘다.
const FLICK = 40

const reduced = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// 놓은 자리에서 맞출 칸의 스크롤 위치. 칸의 자리는 첫 칸에서 떨어진 거리이고(Share의 cardLeft, Recommend의 left와 같다) 줄 끝을 넘지 않는다.
function snapTo(el: HTMLElement, from: number) {
  const cards = [...el.children] as HTMLElement[]
  const max = el.scrollWidth - el.clientWidth
  const points = cards.map((c) => Math.min(max, c.offsetLeft - cards[0].offsetLeft))
  const now = el.scrollLeft
  if (now - from > FLICK) return points.find((p) => p >= now) ?? max
  if (from - now > FLICK) return points.findLast((p) => p <= now) ?? 0
  return points.reduce((a, b) => (Math.abs(b - now) < Math.abs(a - now) ? b : a), 0)
}

// 줄에 끌기를 붙이고 떼는 함수를 돌려준다.
function listen(el: HTMLElement, snap: boolean, onDrag: () => void) {
  let press: { id: number; x: number; from: number } | null = null
  let dragged = false
  const down = (e: PointerEvent) => {
    if (e.pointerType !== 'mouse' || e.button !== 0) return
    press = { id: e.pointerId, x: e.clientX, from: el.scrollLeft }
    dragged = false
  }
  const move = (e: PointerEvent) => {
    if (press?.id !== e.pointerId) return
    // 끌기 전에 줄 밖에서 단추를 놓으면 pointerup이 줄에 오지 않는다. 단추를 뗀 채 지나가기만 해도 끌리지 않게 잊는다.
    if (!(e.buttons & 1)) {
      press = null
      return
    }
    const dx = e.clientX - press.x
    if (!dragged) {
      if (Math.abs(dx) < SLOP) return
      dragged = true
      el.setPointerCapture(e.pointerId) // 줄 밖으로 나가도 계속 끈다
      if (snap) el.style.scrollSnapType = 'none' // 끄는 동안 칸마다 튀지 않게
      onDrag()
    }
    el.scrollLeft = press.from - dx
  }
  const up = (e: PointerEvent) => {
    if (press?.id !== e.pointerId) return
    const { from } = press
    press = null
    if (!dragged) return
    // 놓은 뒤 곧 오는 click 하나만 막는다. click이 오지 않아도 다음 누르기는 받는다.
    setTimeout(() => (dragged = false))
    if (snap) {
      el.style.scrollSnapType = ''
      el.scrollTo({ left: snapTo(el, from), behavior: reduced() ? 'auto' : 'smooth' })
    }
  }
  const click = (e: MouseEvent) => {
    if (!dragged) return
    dragged = false
    e.preventDefault()
    e.stopPropagation()
  }
  // 마우스로 누른 동안은 줄 안의 글자를 고르지 않는다. 고르기가 먼저 시작되면 끄는 동안 글자가 칠해진다(이 줄들은 넘기는 줄이다).
  const noSelect = (e: Event) => press && e.preventDefault()
  const noDrag = (e: Event) => e.preventDefault() // 링크·그림을 끌어 옮기지 않게
  const on: [string, EventListener, boolean?][] = [
    ['pointerdown', down as EventListener],
    ['pointermove', move as EventListener],
    ['pointerup', up as EventListener],
    ['pointercancel', up as EventListener],
    ['click', click as EventListener, true],
    ['selectstart', noSelect],
    ['dragstart', noDrag],
  ]
  for (const [type, fn, capture] of on) el.addEventListener(type, fn, capture)
  return () => {
    for (const [type, fn, capture] of on) el.removeEventListener(type, fn, capture)
  }
}

// 가로로 넘기는 줄을 PC 마우스로 잡아 끌어 넘긴다(10/26 QA). 손가락·펜은 브라우저가 하던 대로 둔다. 끈 뒤에는 클릭이 나가지 않는다.
// snap이면(scroll-snap이 있는 줄) 놓을 때 칸에 맞추며, 첫 칸이 스크롤 0에 붙는 줄이어야 한다. onDrag는 끌기를 시작할 때 부른다.
// 줄이 조건에 따라 나중에 생기거나 바뀔 수 있어 그릴 때마다 지금 줄에 붙어 있는지 보고, 줄이 바뀔 때만 다시 붙인다(끄는 중에 다시 그려도 이어 끈다).
export function useDragScroll(ref: RefObject<HTMLElement | null>, { snap = false, onDrag }: { snap?: boolean; onDrag?: () => void } = {}) {
  const dragStarted = useEffectEvent(() => onDrag?.())
  const on = useRef<{ el: HTMLElement; off: () => void } | null>(null)
  useEffect(() => {
    const el = ref.current
    if (on.current?.el === el) return
    on.current?.off()
    on.current = el && { el, off: listen(el, snap, () => dragStarted()) }
  })
  useEffect(
    () => () => {
      // 비워야 StrictMode가 effect를 다시 돌릴 때 위 effect가 새로 붙인다.
      on.current?.off()
      on.current = null
    },
    [],
  )
}
