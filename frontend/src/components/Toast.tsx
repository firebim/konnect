import { useSyncExternalStore } from 'react'
import { createPortal } from 'react-dom'
import '../styles/toast.css'

// 토스트(base 7-6절, 시안 konnect_ui.html:3144-3146). 어디서든 toast()로 띄우고, 자리는 App의 <Toaster />다.
type Action = { label: string; onClick: () => void }
type Shown = { id: number; text: string; action?: Action } | null

let shown: Shown = null
let count = 0
let timer: ReturnType<typeof setTimeout> | undefined
let returnTo: HTMLElement | null = null
const listeners = new Set<() => void>()

function show(next: Shown) {
  clearTimeout(timer)
  // 닫히거나 바뀌는 토스트 안에 초점이 있었으면 띄우기 전 자리로 돌려준다(토스트가 사라지며 초점을 잃지 않게).
  if (document.activeElement?.closest('.toast')) returnTo?.focus()
  shown = next
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

// 한 번에 하나다. 새 토스트가 앞의 것을 바로 바꾸고, 버튼이 없으면 1.8초·있으면 4초 뒤 닫힌다.
// long이 참이면 버튼이 없어도 4초다(글이 길어 1.8초에는 다 못 읽는 안내).
export function toast(text: string, action?: Action, long?: boolean) {
  // 번호가 늘 새로우므로 같은 글이 다시 와도 새로 그려 화면 읽기 프로그램이 다시 읽는다.
  show({ id: ++count, text, action })
  returnTo = document.activeElement instanceof HTMLElement ? document.activeElement : null
  timer = setTimeout(() => show(null), action || long ? 4000 : 1800)
}

export function Toaster() {
  const t = useSyncExternalStore(subscribe, () => shown)
  // 화면 읽기 프로그램이 바뀐 글을 읽도록 role="status" 자리는 늘 둔다.
  // 창이 열린 동안 #root에 inert가 걸려도 누르고 읽을 수 있게 #root 밖(body 바로 아래)에 그린다.
  return createPortal(
    <div role="status">
      {t && (
        <div className="toast" key={t.id}>
          {t.text}
          {t.action && (
            <>
              {' · '}
              <button
                type="button"
                className="toast-act"
                onClick={() => {
                  show(null)
                  t.action?.onClick()
                }}
              >
                {t.action.label}
              </button>
            </>
          )}
        </div>
      )}
    </div>,
    document.body,
  )
}
