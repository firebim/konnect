import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { useLocation, useNavigate, type NavigateFunction } from 'react-router'
import '../styles/sheet.css'

// 창(base 명세 7-4절). 열린 창의 목록은 브라우저 기록의 상태에 둔다(결정 기록 2026-10-13-router-back-and-scroll.md).
// 그래서 휴대폰·브라우저 뒤로는 기록 하나를 빼며 창만 닫는다.

export type CloseReason = 'back' | 'scrim' | 'esc' | 'close'
type SheetState = { sheets: { name: string; args?: unknown }[] }

// 닫으라고 뒤로 가는 중인 창과 그 이유. 이유 없이 닫히면 휴대폰·브라우저 뒤로('back')다.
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
  const sheets = (location.state as SheetState | null)?.sheets ?? []
  const entry = sheets.find((s) => s.name === name)
  const open = entry !== undefined
  // 처리가 끝난 뒤 close()를 부를 때, 그사이 뒤로 눌러 이미 닫혔으면 또 뒤로 가지 않는다.
  const openRef = useRef(open)
  useEffect(() => {
    openRef.current = open
  })
  return {
    open,
    args: entry?.args as A | undefined,
    show: (args?: A) =>
      navigate(location, {
        state: { sheets: [...sheets, { name, args }] } satisfies SheetState,
        preventScrollReset: true,
      }),
    close: () => {
      if (openRef.current) leave(name, 'close', navigate)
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
  const { open } = useSheet(name)
  const navigate = useNavigate()
  const dialog = useRef<HTMLDivElement>(null)

  // 어느 길로 닫히든 onClose를 한 번 부른다.
  const wasOpen = useRef(open)
  useEffect(() => {
    if (wasOpen.current && !open) {
      const reason = closing.get(name) ?? 'back'
      closing.delete(name)
      onClose?.(reason)
    }
    wasOpen.current = open
  }, [open, name, onClose])
  // 뒤로 가다 이 화면을 떠나면 닫히는 중 표시가 남아 다음에 닫지 못한다.
  useEffect(() => () => void closing.delete(name), [name])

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
    if (!open || locked) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') leave(name, 'esc', navigate)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, locked, name, navigate])

  if (!open) return null
  return createPortal(
    <>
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
    </>,
    document.body,
  )
}
