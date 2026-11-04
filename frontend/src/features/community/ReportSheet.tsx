import { useEffect, useId, useRef, useState } from 'react'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/chat.css' // .rp-reason
import '../../styles/person.css' // .area

// 신고 사유(시안 v2 REPORT_REASONS, v2-1106 11-3절). 서버에 보내는 키와 화면 이름. 순서는 v2대로다.
const REPORT_REASONS = [
  ['abuse', '욕설·비방'],
  ['harass', '성희롱·불쾌한 표현'],
  ['spam', '스팸·광고'],
  ['privacy', '개인정보 요구'],
  ['fraud', '사기·금전 요구'],
  ['other', '기타'],
] as const
export type ReportReason = (typeof REPORT_REASONS)[number][0]

export const REPORT_SHEET = 'chat-report'

// 대화방 신고 사유 창(시안 v2 qaReport). 대화방 메뉴의 '신고하기'가 메뉴 창을 이 창으로 바꿔 연다.
// onSend가 끝나면(성공이거나 창을 닫아야 하는 실패) 창을 닫고, 던지면(다시 보낼 수 있는 실패) 창을 그대로 둔다.
// 토스트는 onSend가 띄운다. 고른 사유와 적은 내용은 창 안에만 있어 열 때마다 비어 있다.
export function ReportSheet({ onSend }: { onSend: (reason: ReportReason, detail: string) => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const noteId = useId()
  return (
    <Sheet name={REPORT_SHEET} title="신고 사유를 골라 주세요" describedBy={noteId} locked={busy}>
      <p className="label" id={noteId}>
        운영팀이 대화 내용을 확인할게요
      </p>
      <Form busy={busy} setBusy={setBusy} onSend={onSend} />
    </Sheet>
  )
}

type FormProps = { busy: boolean; setBusy: (b: boolean) => void; onSend: (reason: ReportReason, detail: string) => Promise<void> }

function Form({ busy, setBusy, onSend }: FormProps) {
  const { close } = useSheet(REPORT_SHEET)
  const [reason, setReason] = useState<ReportReason | ''>('')
  const [detail, setDetail] = useState('')
  const etc = useRef<HTMLTextAreaElement>(null)
  const name = useId()
  // '기타'를 고르면 나오는 칸에 초점을 옮긴다(v2).
  useEffect(() => {
    if (reason === 'other') etc.current?.focus()
  }, [reason])

  async function send() {
    if (!reason || busy) return
    // 서버는 기타일 때만 앞뒤 공백을 뺀 1~300자를 받고 다른 사유는 빈 값이어야 한다(11-3절).
    const text = reason === 'other' ? detail.trim() : ''
    if (reason === 'other' && !text) {
      etc.current?.focus()
      return toast('어떤 점이 문제였는지 적어 주세요')
    }
    setBusy(true)
    try {
      await onSend(reason, text)
    } catch {
      return // 창을 그대로 둔다. 알리는 토스트는 onSend가 띄웠다
    } finally {
      setBusy(false)
    }
    close()
  }

  return (
    <>
      <div className="rp-reasons" role="radiogroup" aria-label="신고 사유">
        {REPORT_REASONS.map(([key, label]) => (
          <label key={key} className="rp-reason">
            <input type="radio" name={name} checked={reason === key} disabled={busy} onChange={() => setReason(key)} />
            <span className="rp-dot" aria-hidden="true" />
            {label}
          </label>
        ))}
      </div>
      {reason === 'other' && (
        <textarea
          ref={etc}
          className="area"
          rows={3}
          maxLength={300}
          aria-label="기타 사유"
          readOnly={busy}
          placeholder="어떤 점이 문제였는지 적어 주세요"
          value={detail}
          onChange={(e) => setDetail(e.target.value)}
        />
      )}
      <div className="confirm-actions">
        <button type="button" className="cta weak" disabled={busy} onClick={close}>
          취소
        </button>
        <button type="button" className="cta danger" disabled={!reason || busy} onClick={send}>
          신고하기
        </button>
      </div>
    </>
  )
}
