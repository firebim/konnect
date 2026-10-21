import { useRef, useState } from 'react'
import { Sheet, useSheet, type Json } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import '../../styles/terms.css'
import { TERMS, type TermsKind } from './terms.ts'

// agree면 '동의'(누르면 onAgree), 아니면 '닫기'만 둔다. 가입한 뒤의 약관과 이미 동의한 [선택] 본문은 agree 없이 연다(DIFF-225).
export type TermsArgs = { kind: TermsKind; agree?: boolean }
// '동의' 뒤 이어서 열 창(PLAN-734). 본문 창을 이 창으로 바꿔 연다(base 7-4절, DIFF-307).
export type TermsNext = { sheet: string; args?: Json }

// 약관 본문 창(account 3-4절). 연 화면이 show({ kind, agree })로 연다.
// onAgree가 끝날 때까지 잠그고, 끝나면 닫거나 돌려받은 창으로 바꿔 연다. 실패하면 창을 그대로 둔다(토스트는 onAgree가 띄운다).
// agreeable을 주면 그 kind만 '동의'를 둔다. 같은 주소의 다른 화면이 같은 창 이름으로 연 본문이나 이미 동의한 본문이
// 브라우저 '앞으로'로 기록에서 열릴 때 그 동의를 저장하지 않게 한다(front.md F28 남은 것).
export function TermsSheet({
  name,
  onAgree,
  agreeable,
}: {
  name: string
  onAgree?: (kind: Exclude<TermsKind, 'privacy'>) => void | TermsNext | Promise<void | TermsNext>
  agreeable?: TermsKind[]
}) {
  const { args, close, swap } = useSheet<TermsArgs>(name)
  const doc = args && TERMS[args.kind]
  const [busy, setBusy] = useState(false)
  // 처리방침은 동의 대상이 아니라 읽기만 한다(PLAN-735). 처리 중에는 onAgree가 agreeable을 바꿔도 닫힐 때까지 잠긴 '동의'를 둔다.
  const kind = args?.agree && args.kind !== 'privacy' && (busy || (agreeable?.includes(args.kind) ?? true)) ? args.kind : null
  // 처리 중인지와 창이 닫힌 횟수. 처리 중에 뒤로 닫혀도 처리는 이어지므로 다시 연 창도 끝날 때까지 잠근다.
  // 기다리는 동안 닫혔으면 끝난 뒤 아래 창을 닫거나 바꾸지 않는다.
  const running = useRef(false)
  const closes = useRef(0)

  async function agree(k: Exclude<TermsKind, 'privacy'>) {
    setBusy(true)
    running.current = true
    const at = closes.current
    try {
      const next = await onAgree?.(k)
      if (closes.current !== at) setBusy(false)
      // 성공하면 닫힐 때(onClose)까지 잠가 두어 두 번 처리하지 않는다.
      else if (next) swap(next.sheet, next.args)
      else close()
    } catch (e) {
      console.error(e)
      setBusy(false)
    } finally {
      running.current = false
    }
  }

  return (
    <Sheet
      name={name}
      title={doc?.title ?? ''}
      locked={busy}
      onClose={() => {
        closes.current += 1
        if (!running.current) setBusy(false)
      }}
    >
      {doc && (
        <>
          {/* 본문은 저장소의 terms.ts에서만 온다 */}
          <div className="terms-text" dangerouslySetInnerHTML={{ __html: doc.body }} />
          {kind ? (
            <button className="cta" disabled={busy} onClick={() => agree(kind)}>
              동의
            </button>
          ) : (
            <button className="cta weak" onClick={close}>
              닫기
            </button>
          )}
        </>
      )}
    </Sheet>
  )
}
