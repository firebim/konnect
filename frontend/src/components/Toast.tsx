import { useSyncExternalStore } from 'react'
import '../styles/toast.css'

// 토스트(base 7-6절, 시안 konnect_ui.html:3144-3146). 어디서든 toast()로 띄우고, 자리는 App의 <Toaster />다.
type Action = { label: string; onClick: () => void }
type Shown = { text: string; action?: Action } | null

let shown: Shown = null
let timer: ReturnType<typeof setTimeout> | undefined
const listeners = new Set<() => void>()

function show(next: Shown) {
  clearTimeout(timer)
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
export function toast(text: string, action?: Action) {
  show({ text, action })
  timer = setTimeout(() => show(null), action ? 4000 : 1800)
}

export function Toaster() {
  const t = useSyncExternalStore(subscribe, () => shown)
  // 화면 읽기 프로그램이 바뀐 글을 읽도록 role="status" 자리는 늘 둔다.
  return (
    <div role="status">
      {t && (
        <div className="toast">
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
    </div>
  )
}
