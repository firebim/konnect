import { useEffect, useRef, useState } from 'react'
import type { Me } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import { saveConsent } from './me.ts'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'

// 동문 정보 제공 다시 묻기 창(account 3-15절). 운영팀이 학과를 고친 졸업생에게 shell이 탭 화면에서 useSheet('reask')로 연다.
// 어느 답이든 PUT하고, 바깥·Esc·뒤로 닫으면 '동의 안 함'과 같다(DIFF-246). onClose는 PUT이 끝난 뒤 한 번 부른다.
// '동의 본문 보기'는 아직 동의하지 않은 본문이라 '동의'가 있다(3-4절).
export function AlumniShareReaskDialog({ me, onClose }: { me: Me; onClose: () => void }) {
  const { open, close } = useSheet('reask')
  const terms = useSheet<TermsArgs>('reaskTerms')
  const [busy, setBusy] = useState(false)
  // 답을 보냈거나 보내는 중이면 참이다. 그동안 뒤로 닫혀도 '동의 안 함'을 또 보내지 않는다.
  const sent = useRef(false)
  // 저장했으면 참이다. 본문 창의 '동의'로 저장했으면 본문 창이 닫힌 뒤 이 창을 닫는다.
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    if (saved && open && !terms.open) close()
  })

  async function save(agreed: boolean) {
    sent.current = true
    try {
      await saveConsent('alumni_share', agreed)
    } catch (e) {
      sent.current = false
      throw e
    }
    setSaved(true)
    onClose()
  }

  async function answer(agreed: boolean) {
    setBusy(true)
    try {
      await save(agreed)
    } catch (e) {
      // 토스트는 saveConsent가 띄웠다. 창을 그대로 둔다.
      console.error(e)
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
          if (!sent.current) save(false).catch(console.error)
        }}
      >
        <button type="button" className="text-btn" disabled={busy} onClick={() => terms.show({ kind: 'alumni_share', agree: true })}>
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
      <TermsSheet name="reaskTerms" onAgree={() => save(true)} />
    </>
  )
}
