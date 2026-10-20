import { useRef, useState } from 'react'
import type { Me } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import { saveConsent } from './me.ts'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'

// 동문 정보 제공 다시 묻기 창(account 3-15절). 운영팀이 학과를 고친 졸업생에게 shell이 탭 화면에서 useSheet('reask')로 연다.
// 어느 답이든 PUT하고, 바깥·Esc·뒤로 닫으면 '동의 안 함'과 같다(DIFF-246). onClose는 PUT이 끝난 뒤 부른다.
// 본문 창은 읽기만 한다. 답은 이 창에서 한다.
export function AlumniShareReaskDialog({ me, onClose }: { me: Me; onClose: () => void }) {
  const { close } = useSheet('reask')
  const terms = useSheet<TermsArgs>('reaskTerms')
  const [busy, setBusy] = useState(false)
  // 버튼으로 보냈는지. 보내는 중에 뒤로 닫혀도 '동의 안 함'을 또 보내지 않는다.
  const sent = useRef(false)

  async function answer(agreed: boolean) {
    setBusy(true)
    sent.current = true
    try {
      await saveConsent('alumni_share', agreed)
      close()
    } catch (e) {
      // 토스트는 saveConsent가 띄웠다. 창을 그대로 둔다.
      console.error(e)
      sent.current = false
      setBusy(false)
    }
  }

  return (
    <>
      <Sheet
        name="reask"
        title={`${me.department ?? '학과'} 행사·동문 초청 안내를 위한 동문 정보 제공에 다시 동의할까요?`}
        locked={busy}
        onClose={() => {
          if (sent.current) onClose()
          else saveConsent('alumni_share', false).then(onClose, console.error)
        }}
      >
        <button type="button" className="text-btn" onClick={() => terms.show({ kind: 'alumni_share' })}>
          동의 본문 보기
        </button>
        <div className="confirm-actions">
          <button className="cta weak" disabled={busy} onClick={() => answer(false)}>
            동의 안 함
          </button>
          <button className="cta" disabled={busy} onClick={() => answer(true)}>
            동의
          </button>
        </div>
      </Sheet>
      <TermsSheet name="reaskTerms" />
    </>
  )
}
