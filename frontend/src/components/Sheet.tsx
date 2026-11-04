import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { useLocation, useNavigate, type Location, type NavigateFunction, type To } from 'react-router'
import '../styles/sheet.css'

// 창(base 명세 7-4절). 열린 창의 목록은 브라우저 기록의 상태에 둔다(결정 기록 2026-10-13-router-back-and-scroll.md).
// 그래서 휴대폰·브라우저 뒤로는 기록 하나를 빼며 맨 위 창만 닫는다. 목록의 맨 뒤가 맨 위 창이다.

export type CloseReason = 'back' | 'scrim' | 'esc' | 'close' | 'swap' | 'goTo'
// args는 브라우저 기록에 복제되어 남으므로 JSON 값만 넣는다(함수·DOM은 복제되지 않는다).
export type Json = string | number | boolean | null | Json[] | { [key: string]: Json }
type SheetEntry = { name: string; args?: Json }
type SheetState = { sheets: SheetEntry[]; load: string }

// 앱이 뜰 때마다 새로 만드는 값. 새로고침 전에 연 창의 기록은 이 값이 달라 창 없이 같은 화면으로 연다(DIFF-305, DIFF-361).
// 기록 상태에 창 말고 다른 값(로그인 단계)을 적는 곳도 이 값을 함께 적는다.
export const LOAD = Math.random().toString(36).slice(2)

// 이 앱이 뜬 뒤에 적은 기록 상태. 새로고침 전에 적은 것은 버린다.
export function pageState(state: unknown): Record<string, unknown> {
  return (state as { load?: unknown } | null)?.load === LOAD ? (state as Record<string, unknown>) : {}
}

function readSheets(state: unknown): SheetEntry[] {
  const { sheets } = pageState(state)
  return Array.isArray(sheets) ? sheets : []
}

// 닫히는 중인 창과 그 이유. 이유 없이 닫히면 휴대폰·브라우저 뒤로('back')다.
const closing = new Map<string, CloseReason>()
// 창을 연 요소. 열 때(show) 잡아 두었다가 닫으면 초점을 돌려준다.
const openers = new Map<string, Element | null>()

function leave(name: string, reason: CloseReason, navigate: NavigateFunction) {
  // 뒤로 가는 중에 한 번 더 누르면 앞 화면까지 가 버린다.
  if (closing.has(name)) return
  closing.set(name, reason)
  navigate(-1)
}

// 뒤 화면의 스크롤 잠금과 inert는 열린 창 수로 한 곳에서 정한다. 첫 창이 열릴 때 걸고 마지막 창이 닫힐 때 푼다.
let openCount = 0
function holdBehind(on: boolean) {
  openCount += on ? 1 : -1
  if (openCount !== (on ? 1 : 0)) return
  document.documentElement.style.overflow = on ? 'hidden' : ''
  // Tab이 뒤 화면으로 나가지 않게 한다. 창은 #root 밖(body)에 그린다.
  document.getElementById('root')?.toggleAttribute('inert', on)
}

export function useSheet<A extends Json = Json>(name: string) {
  const location = useLocation()
  const navigate = useNavigate()
  const sheets = readSheets(location.state)
  const entry = sheets.findLast((s) => s.name === name)
  // 이벤트나 처리 끝(await 뒤)에 부를 때는 그사이 바뀐 주소와 목록을 본다. 화면이 사라졌으면 null이라 아무것도 하지 않는다.
  const latest = useRef<{ location: Location; sheets: SheetEntry[] } | null>(null)
  useLayoutEffect(() => {
    latest.current = { location, sheets }
    return () => {
      latest.current = null
    }
  })
  // 기록 상태의 다른 값(로그인 단계)은 남긴다.
  const write = (at: Location, next: SheetEntry[], replace = false) =>
    navigate(at, {
      replace,
      state: { ...pageState(at.state), sheets: next, load: LOAD } satisfies SheetState,
      preventScrollReset: true,
    })

  return {
    open: entry !== undefined,
    args: entry?.args as A | undefined,
    // 이미 창이 열려 있으면 그 위에 연다. 이 창이 이미 열려 있으면(두 번 빨리 누름) 무시한다.
    show: (args?: A) => {
      const cur = latest.current
      if (!cur || cur.sheets.some((s) => s.name === name)) return
      openers.set(name, document.activeElement)
      write(cur.location, [...cur.sheets, { name, args }])
    },
    // 맨 위 창을 다른 창으로 바꾼다. 기록은 더하지 않는다.
    swap: (next: string, args?: Json) => {
      const cur = latest.current
      const top = cur?.sheets.at(-1)?.name
      if (!cur || !top || closing.has(top)) return
      if (top !== next) closing.set(top, 'swap')
      write(cur.location, [...cur.sheets.slice(0, -1), { name: next, args }], true)
    },
    // 맨 위 창일 때만 닫는다.
    close: () => {
      if (latest.current?.sheets.at(-1)?.name === name) leave(name, 'close', navigate)
    },
    // 창의 기록을 그 주소로 바꿔 쓴다. 그 화면에서 뒤로 오면 창은 닫혀 있다(DEC-571).
    // 아래 창의 기록은 남으므로 겹치지 않은 창에서만 쓴다.
    goTo: (to: To) => {
      const cur = latest.current
      if (!cur) return
      const top = cur.sheets.at(-1)?.name
      if (top) closing.set(top, 'goTo')
      navigate(to, { replace: true })
    },
  }
}

export type SheetProps = {
  name: string
  title: string
  variant?: 'blur' | 'pop'
  locked?: boolean
  // 저장해야 닫히는 창. 손잡이가 없고 바깥·Esc로 닫히지 않는다(학회 다시 묻는 창, 시안 v2 askSociety).
  persistent?: boolean
  // 창 안 안내 글의 id. 창을 열 때 제목 다음에 읽힌다.
  describedBy?: string
  onClose?: (reason: CloseReason) => void
  children?: ReactNode
}

const CLASS = { default: 'sheet', blur: 'sheet-blur', pop: 'sheet-pop' }

export function Sheet({ name, title, variant, locked, persistent, describedBy, onClose, children }: SheetProps) {
  const location = useLocation()
  const sheets = readSheets(location.state)
  const depth = sheets.findLastIndex((s) => s.name === name)
  const open = depth >= 0
  const top = open && depth === sheets.length - 1
  const navigate = useNavigate()
  const dialog = useRef<HTMLDivElement>(null)

  // 어느 길로 닫히든 onClose를 한 번 부른다.
  const onCloseRef = useRef(onClose)
  useEffect(() => {
    onCloseRef.current = onClose
  })
  const wasOpen = useRef(open)
  useEffect(() => {
    if (wasOpen.current && !open) {
      const reason = closing.get(name) ?? 'back'
      closing.delete(name)
      onCloseRef.current?.(reason)
    }
    wasOpen.current = open
  }, [open, name])
  // 기록이 바뀌면 닫는 중 표시를 지운다. 뒤로 가도 이 창이 남아 있으면(같은 창이 두 번 쌓임) 다시 닫을 수 있다.
  useEffect(() => {
    closing.delete(name)
  }, [location.key, name])
  // 열린 채 화면과 함께 사라져도(goTo, 뒤로 두 칸, 창 안의 링크) 한 번 부른다.
  const mounted = useRef(false)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      if (!wasOpen.current) return
      const reason = closing.get(name) ?? 'back'
      // StrictMode는 그리자마자 정리하고 다시 붙인다. 다시 붙었으면 닫힌 것이 아니다.
      queueMicrotask(() => {
        if (mounted.current) return
        closing.delete(name)
        onCloseRef.current?.(reason)
      })
    }
  }, [name])

  // 초점은 창 안으로 옮기고(창 안 입력칸이 스스로 받았으면 그대로) 닫으면 연 요소로 돌려준다.
  // 창이 열린 동안 연 요소가 사라졌으면(창에서 고른 값으로 그 줄이 지워짐) 그 요소를 감싼 data-focus-back 자리로 돌려준다.
  useEffect(() => {
    if (!open) return
    holdBehind(true)
    const active = document.activeElement
    const inside = dialog.current?.contains(active) ?? false
    const opener = openers.get(name) ?? (inside ? null : active)
    const back = opener?.closest('[data-focus-back]')
    openers.delete(name)
    if (!inside) dialog.current?.focus()
    return () => {
      holdBehind(false)
      ;((opener?.isConnected ? opener : back) as HTMLElement | null | undefined)?.focus()
    }
  }, [open, name])

  useEffect(() => {
    if (!top || locked || persistent) return
    const onKey = (e: KeyboardEvent) => {
      // 글자를 조합하는 중(한글 입력)이거나 창 안의 부품이 이미 Esc를 썼으면 닫지 않는다.
      if (e.key === 'Escape' && !e.isComposing && !e.defaultPrevented) leave(name, 'esc', navigate)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [top, locked, persistent, name, navigate])

  if (!open) return null
  // 창마다 층 하나. 쌓인 순서대로 겹치고, 창 안의 클릭은 창을 그린 화면(React 부모)으로 올라가지 않는다.
  // 맨 위가 아닌 창은 inert라 Tab이 가려진 아래 창으로 가지 않는다.
  // aria-modal은 달지 않는다. 뒤는 inert로 막고, 달면 창 밖(body)의 토스트를 화면 읽기가 숨긴다.
  return createPortal(
    <div className="sheet-layer" inert={!top} style={{ zIndex: 8 + depth }} onClick={(e) => e.stopPropagation()}>
      <div
        className={variant === 'blur' ? 'scrim blur' : 'scrim'}
        onClick={() => {
          if (top && !locked && !persistent) leave(name, 'scrim', navigate)
        }}
      />
      <div
        ref={dialog}
        role="dialog"
        aria-label={title}
        aria-describedby={describedBy}
        tabIndex={-1}
        className={CLASS[variant ?? 'default']}
      >
        {!variant && (
          <>
            {!persistent && <span className="grip" />}
            <h2>{title}</h2>
          </>
        )}
        {children}
      </div>
    </div>,
    document.body,
  )
}
