import { useState, type ReactNode } from 'react'
import { Sheet, useSheet } from './Sheet.tsx'
import '../styles/buttons.css'

// 되돌릴 수 없는 일을 한 번 더 묻는 창(base 명세 7-5절). 성공·실패 토스트는 onConfirm 안에서 그 모듈이 띄운다.
// 다른 화면으로 가야 하면 onConfirm 안에서 navigate하지 말고 그 주소를 돌려준다. 닫는 대신 goTo로 간다
// (예: 대화방 나가기 뒤 채팅 목록). navigate하면 창의 기록이 남아 뒤로 오면 창이 다시 열린다.
export function ConfirmDialog({
  name,
  title,
  message,
  confirmLabel,
  danger,
  onConfirm,
}: {
  name: string
  title: string
  message: ReactNode
  confirmLabel: string
  danger?: boolean
  onConfirm: () => Promise<void | string>
}) {
  const { close, goTo } = useSheet(name)
  const [busy, setBusy] = useState(false)

  async function confirm() {
    setBusy(true)
    try {
      const to = await onConfirm()
      if (to) goTo(to)
      else close()
    } catch (e) {
      // 실패하면 창을 그대로 둔다. 사용자에게 알리는 토스트는 onConfirm이 띄웠다.
      console.error(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet name={name} title={title} locked={busy}>
      <div className="label">{message}</div>
      <div className="confirm-actions">
        <button className="cta weak" disabled={busy} onClick={close}>
          취소
        </button>
        <button className={danger ? 'cta danger' : 'cta'} disabled={busy} onClick={confirm}>
          {confirmLabel}
        </button>
      </div>
    </Sheet>
  )
}
