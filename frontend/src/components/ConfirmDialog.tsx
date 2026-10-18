import { useState } from 'react'
import { Sheet, useSheet } from './Sheet.tsx'

// 되돌릴 수 없는 일을 한 번 더 묻는 창(base 명세 7-5절). 성공·실패 토스트는 onConfirm 안에서 그 모듈이 띄운다.
// onConfirm이 주소를 돌려주면 닫는 대신 그 화면으로 간다(예: 대화방 나가기 뒤 채팅 목록).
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
  message: string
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
    } catch {
      // 실패하면 창을 그대로 둔다. 무엇이 틀렸는지는 onConfirm이 알렸다.
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet name={name} title={title} locked={busy}>
      <p className="label">{message}</p>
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
