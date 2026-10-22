import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useGoRoot } from '../lib/history.ts'
import { Sheet, useSheet } from './Sheet.tsx'
import '../styles/buttons.css'

// 되돌릴 수 없는 일을 한 번 더 묻는 창(base 명세 7-5절). 성공·실패 토스트는 onConfirm 안에서 그 모듈이 띄운다.
// 다른 화면으로 가야 하면 onConfirm 안에서 navigate하지 말고 그 주소를 돌려준다. 닫는 대신 goTo로 간다
// (예: 로그아웃 뒤 로그인). navigate하면 창의 기록이 남아 뒤로 오면 창이 다시 열린다. 처리하는 동안
// 뒤로 창이 닫혔어도 그 주소로 간다. 상위 화면이면 { root: 주소 }를 돌려준다. 지나온 기록을 비우고 간다
// (shell 4-3절. 예: 대화방 나가기 뒤 채팅 목록). 상위 화면에서는 돌려주지 않는다. goRoot가 옮기지 않아 창이 잠긴 채 남는다.
// 처리하는 동안 이 부품이 사라지면 창을 닫지 못해 기록이 남는다. 목록 줄마다 두지 말고 화면에 하나 두고, 대상은 show(args)로 넘긴다.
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
  onConfirm: () => Promise<void | string | { root: string }>
}) {
  const { close, goTo } = useSheet(name)
  const goRoot = useGoRoot()
  const [busy, setBusy] = useState(false)
  // 처리 중인지와 창이 닫힌 횟수. 처리 중에 뒤로 닫혀도 처리는 이어지므로(7-5절) 다시 연 창도 끝날 때까지 잠근다.
  const running = useRef(false)
  const closes = useRef(0)
  // 화면과 함께 사라졌는지. 처리하는 동안 화면을 떠났으면 goTo처럼 { root }로도 옮기지 않는다.
  const alive = useRef(false)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  async function confirm() {
    setBusy(true)
    running.current = true
    const at = closes.current
    try {
      const to = await onConfirm()
      // 갈 화면이 있으면 처리하는 동안 닫혔어도 간다(지금 기록을 바꿔 쓴다). 로그아웃·탈퇴 뒤 아래 화면에 남지 않게 한다.
      if (typeof to === 'object') {
        if (alive.current) goRoot(to.root)
      } else if (to) goTo(to)
      // 열려 있으면 닫힐 때(onClose) 푼다. 가는 화면의 loader를 기다리는 동안 다시 누르면 두 번 처리된다.
      else if (closes.current === at) close()
      // 처리하는 동안 닫혔으면 바로 푼다(다시 연 창은 닫지 않는다). 갈 화면이 있으면 다시 연 창도 닫힐 때 푼다.
      if (closes.current !== at && !to) setBusy(false)
    } catch (e) {
      // 실패하면 창을 그대로 둔다. 사용자에게 알리는 토스트는 onConfirm이 띄웠다.
      console.error(e)
      setBusy(false)
    } finally {
      running.current = false
    }
  }

  function onClose() {
    closes.current += 1
    if (!running.current) setBusy(false)
  }

  return (
    <Sheet name={name} title={title} locked={busy} onClose={onClose}>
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
