import { Sheet, useSheet } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import '../../styles/terms.css'
import { TERMS, type TermsKind } from './terms.ts'

// agree면 '동의'(누르면 onAgree), 아니면 '닫기'만 둔다. 가입한 뒤의 약관과 이미 동의한 [선택] 본문은 agree 없이 연다(DIFF-225).
export type TermsArgs = { kind: TermsKind; agree?: boolean }

// 약관 본문 창(account 3-4절). 연 화면이 show({ kind, agree })로 연다.
export function TermsSheet({ name, onAgree }: { name: string; onAgree?: (kind: TermsKind) => void }) {
  const { args, close } = useSheet<TermsArgs>(name)
  const doc = args && TERMS[args.kind]
  // 처리방침은 동의 대상이 아니라 읽기만 한다(PLAN-735).
  const agree = args?.agree && args.kind !== 'privacy'

  return (
    <Sheet name={name} title={doc?.title ?? ''}>
      {doc && (
        <>
          {/* 본문은 저장소의 terms.ts에서만 온다 */}
          <div className="terms-text" dangerouslySetInnerHTML={{ __html: doc.body }} />
          {agree ? (
            <button
              className="cta"
              onClick={() => {
                onAgree?.(args.kind)
                close()
              }}
            >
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
