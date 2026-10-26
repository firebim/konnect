import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { Me } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import '../../styles/buttons.css'
import { saveConsent } from './me.ts'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'

// 동문 정보 제공 다시 묻기 창(account 3-15절). 운영팀이 학과를 고친 졸업생에게 shell이 탭 화면에서 useSheet('reask')로 연다.
// 어느 답이든 PUT하고, 바깥·Esc·뒤로 닫으면 '동의 안 함'과 같다(DIFF-246). onClose는 PUT이 끝난 뒤 한 번 부른다.
// 다시 묻기가 꺼진 계정에 기록('앞으로')으로 열리면 보내지 않고 닫는다(401 뒤 다시 로그인하면 창이 새로 그려진다).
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
    if ((saved || !me.alumni_share_reask) && open && !terms.open) close()
  })

  // 본문 창의 '동의'로 저장하는 동안 뒤로 본문 창만 닫혀도 이 창이 잠겨 있다.
  // recheck면 보내기 직전에 내 정보를 다시 받아 같은 계정이고 아직 묻는 중일 때만 보낸다. 창을 연 뒤 다른 탭에서 답했거나
  // 다른 계정으로 로그인했으면 보내지 않고 닫아, onClose가 내 정보를 다시 받아 화면을 지금 계정에 맞춘다(front.md F40 남은 것 ①).
  async function save(agreed: boolean, recheck = false) {
    setBusy(true)
    sent.current = true
    try {
      // PUT의 오류 토스트는 saveConsent가 띄우므로 여기서는 내 정보를 받지 못한 오류만 띄운다.
      const now = recheck
        ? await api<Me>('GET', '/me').catch((e: unknown) => {
            toastApiError(e)
            throw e
          })
        : me
      if (now.id === me.id && now.alumni_share_reask) await saveConsent(me.id, 'alumni_share', agreed)
    } catch (e) {
      sent.current = false
      setBusy(false)
      throw e
    }
    setSaved(true)
    onClose()
  }

  // 토스트는 saveConsent가 띄웠다. 창을 그대로 둔다.
  const answer = (agreed: boolean) => save(agreed).catch(console.error)
  // 다시 묻기가 꺼졌으면 저절로 닫히기 전(브라우저의 뒤로 가기는 늦게 끝난다)에도 답하지 못하게 잠근다.
  const noAnswer = busy || !me.alumni_share_reask

  return (
    <>
      <Sheet
        name="reask"
        title={`${me.department ?? '학과'} 행사·동문 초청 안내를 위한 동문 정보 제공에 다시 동의할까요?`}
        locked={busy}
        onClose={() => {
          // 다시 묻기가 꺼졌으면 위에서 저절로 닫는 것이라 동의를 거두지 않는다.
          if (!sent.current && me.alumni_share_reask) save(false, true).catch(console.error)
        }}
      >
        <button type="button" className="text-btn" disabled={noAnswer} onClick={() => terms.show({ kind: 'alumni_share', agree: true })}>
          동의 본문 보기
        </button>
        <div className="confirm-actions">
          <button className="cta weak" disabled={noAnswer} onClick={() => answer(false)}>
            동의 안 함
          </button>
          <button className="cta" disabled={noAnswer} onClick={() => answer(true)}>
            동의
          </button>
        </div>
      </Sheet>
      <TermsSheet name="reaskTerms" onAgree={() => save(true)} agreeable={me.alumni_share_reask ? ['alumni_share'] : []} />
    </>
  )
}
