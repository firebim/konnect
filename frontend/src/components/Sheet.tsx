import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { useLocation, useNavigate, type NavigateFunction, type To } from 'react-router'
import '../styles/sheet.css'

// 창(base 명세 7-4절). 열린 창의 목록은 브라우저 기록의 상태에 둔다(결정 기록 2026-10-13-router-back-and-scroll.md).
// 그래서 휴대폰·브라우저 뒤로는 기록 하나를 빼며 맨 위 창만 닫는다. 목록의 맨 뒤가 맨 위 창이다.

export type CloseReason = 'back' | 'scrim' | 'esc' | 'close' | 'swap' | 'goTo'
type SheetEntry = { name: string; args?: unknown }
type SheetState = { sheets: SheetEntry[]; load: string }

// 앱이 뜰 때마다 새로 만드는 값. 새로고침 전에 연 창의 기록은 이 값이 달라 창 없이 같은 화면으로 연다(DIFF-305, DIFF-361).
const LOAD = Math.random().toString(36).slice(2)

function readSheets(state: unknown): SheetEntry[] {
  const s = state as SheetState | null
  return s?.load === LOAD ? s.sheets : []
}

// 닫히는 중인 창과 그 이유. 이유 없이 닫히면 휴대폰·브라우저 뒤로('back')다.
const closing = new Map<string, CloseReason>()

function leave(name: string, reason: CloseReason, navigate: NavigateFunction) {
  // 뒤로 가는 중에 한 번 더 누르면 앞 화면까지 가 버린다.
  if (closing.has(name)) return
  closing.set(name, reason)
  navigate(-1)
}

export function useSheet<A = unknown>(name: string) {
  const location = useLocation()
  const navigate = useNavigate()
  const sheets = readSheets(location.state)
  const entry = sheets.find((s) => s.name === name)
  // 처리가 끝난 뒤 close()·goTo()를 부를 때는 그사이 바뀐 목록을 봐야 한다(예: 뒤로 눌러 이미 닫힘).
  const latest = useRef(sheets)
  useEffect(() => {
    latest.current = sheets
  })
  const write = (next: SheetEntry[], replace = false) =>
    navigate(location, {
      replace,
      state: { sheets: next, load: LOAD } satisfies SheetState,
      preventScrollReset: true,
    })

  return {
    open: entry !== undefined,
    args: entry?.args as A | undefined,
    // 이미 창이 열려 있으면 그 위에 연다.
    show: (args?: A) => write([...sheets, { name, args }]),
    // 맨 위 창을 다른 창으로 바꾼다. 기록은 더하지 않는다.
    swap: (next: string, args?: unknown) => {
      const top = sheets.at(-1)?.name
      if (!top || closing.has(top)) return
      if (top !== next) closing.set(top, 'swap')
      write([...sheets.slice(0, -1), { name: next, args }], true)
    },
    // 맨 위 창일 때만 닫는다.
    close: () => {
      if (latest.current.at(-1)?.name === name) leave(name, 'close', navigate)
    },
    // 창의 기록을 그 주소로 바꿔 쓴다. 그 화면에서 뒤로 오면 창은 닫혀 있다(DEC-571).
    // 아래 창의 기록은 남으므로 겹치지 않은 창에서만 쓴다.
    goTo: (to: To) => {
      const top = latest.current.at(-1)?.name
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
  onClose?: (reason: CloseReason) => void
  children?: ReactNode
}

const CLASS = { default: 'sheet', blur: 'sheet-blur', pop: 'sheet-pop' }

export function Sheet({ name, title, variant, locked, onClose, children }: SheetProps) {
  const sheets = readSheets(useLocation().state)
  const open = sheets.some((s) => s.name === name)
  const top = sheets.at(-1)?.name === name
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
  // goTo로 다른 화면에 가면 창이 화면과 함께 사라진다. 닫히는 중이었으면 그 이유로 부른다.
  useEffect(
    () => () => {
      const reason = closing.get(name)
      if (!reason) return
      closing.delete(name)
      onCloseRef.current?.(reason)
    },
    [name],
  )

  // 초점은 창 안으로 옮기고 닫으면 연 버튼으로 돌려준다. 그동안 뒤 화면은 스크롤되지 않는다.
  useEffect(() => {
    if (!open) return
    const opener = document.activeElement as HTMLElement | null
    const root = document.documentElement.style
    const overflow = root.overflow
    root.overflow = 'hidden'
    dialog.current?.focus()
    return () => {
      root.overflow = overflow
      opener?.focus()
    }
  }, [open])

  useEffect(() => {
    if (!top || locked) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') leave(name, 'esc', navigate)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [top, locked, name, navigate])

  if (!open) return null
  // 창마다 층을 하나씩 두어 나중에 연 창이 앞 창과 그 바깥 위에 온다.
  return createPortal(
    <div className="sheet-layer">
      <div
        className={variant === 'blur' ? 'scrim blur' : 'scrim'}
        onClick={() => {
          if (!locked) leave(name, 'scrim', navigate)
        }}
      />
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        className={CLASS[variant ?? 'default']}
      >
        {!variant && (
          <>
            <span className="grip" />
            <h2>{title}</h2>
          </>
        )}
        {children}
      </div>
    </div>,
    document.body,
  )
}
