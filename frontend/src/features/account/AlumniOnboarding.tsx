import { useEffect, useRef, useState } from 'react'
import type { Career, Me, Society } from '../../api/types.ts'
import { useSheet } from '../../components/Sheet.tsx'
import { ReferrerField } from '../community/ReferrerField.tsx'
import { NameField } from './fields/Academic.tsx'
import { AlumAdmField, AlumGradField, CareerField, careerOk, cleanCareer } from './fields/Alumni.tsx'
import { SocietyField } from './fields/Profile.tsx'
import { saveConsent, type ConsentKind } from './me.ts'
import { Onboarding } from './Onboarding.tsx'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'
import type { TermsKind } from './terms.ts'
import { check } from './validate.ts'

const OPT = ['opt_career', 'alumni_share'] as const

// 졸업생 온보딩(account 3-6절, 6-6절, 시안 konnect_ui.html:2579-2588). 칸은 빈 채로 열고, 졸업 달은 묻지 않는다(서버가
// 2월로 둔다). 맨 아래 추천인 칸은 community의 ReferrerField이고, 고른 사람 번호를 referrer_id로 보낸다(고르지 않으면 null).
// home은 첫 탭 주소이고, 마치면 onOnboarded로 shell이 첫 탭으로 옮긴다(account 8절).
export function AlumniOnboarding({ me, home, onOnboarded }: { me: Me; home: string; onOnboarded: () => void }) {
  const terms = useSheet<TermsArgs>('terms')
  const [name, setName] = useState('')
  const [adm, setAdm] = useState<number | null>(null)
  const [grad, setGrad] = useState<number | null>(null)
  const [society, setSociety] = useState<Society | null>(null)
  const [career, setCareer] = useState<Career | null>(null)
  const [referrer, setReferrer] = useState<number | null>(null)
  const [consents, setConsents] = useState(me.consents)

  // 동의하면 동의 창이 초점을 돌려줄 '동의하기'가 사라지므로, 창이 닫힌 뒤 경력 제목으로 옮긴다.
  // 저장하는 동안 뒤로 창이 먼저 닫혔으면 저장된 때 옮긴다.
  const head = useRef<HTMLHeadingElement>(null)
  const [refocus, setRefocus] = useState(false)
  useEffect(() => {
    if (refocus && !terms.open) {
      setRefocus(false)
      head.current?.focus()
    }
  }, [refocus, terms.open])

  // '동의'(본문 창)가 저장되면 그 자리에 칸을 펼친다. 실패하면 saveConsent가 토스트를 띄우고 본문 창을 그대로 둔다.
  async function agree(kind: Exclude<TermsKind, 'privacy'>) {
    await saveConsent(me.id, kind as ConsentKind, true)
    setRefocus(true)
    setConsents((c) => ({ ...c, [kind]: true }))
  }

  return (
    <Onboarding
      title={'학적 정보를\n알려주세요'}
      lede="후배에게 '경영정보학부 22학번'처럼 보여요"
      ready={!check.name(name) && adm !== null && grad !== null && !!society && careerOk(career)}
      // 경력은 opt_career에 동의했을 때만 칸이 있어, 동의하지 않았으면 빈 값(null)이다(6-6절).
      body={{ name: name.trim(), adm_year: adm, grad_year: grad, society, career: cleanCareer(career), referrer_id: referrer }}
      meId={me.id}
      home={home}
      onOnboarded={onOnboarded}
    >
      {(busy) => (
        <>
          <NameField value={name} onChange={setName} />
          <AlumAdmField value={adm} grad={grad} onChange={setAdm} />
          <AlumGradField value={grad} adm={adm} onChange={setGrad} />
          <SocietyField value={society} onChange={setSociety} />
          <h2 className="ob-sub" tabIndex={-1} ref={head}>
            경력
          </h2>
          {consents.opt_career ? (
            <CareerField
              value={career}
              share={consents.alumni_share === true}
              onChange={setCareer}
              onAgreeShare={() => terms.show({ kind: 'alumni_share', agree: true })}
              locked={busy}
            />
          ) : (
            <div className="opt-off">
              <p>졸업생 경력 정보 수집에 동의하지 않아 받지 않아요</p>
              <button
                type="button"
                className="text-btn"
                disabled={busy}
                onClick={() => terms.show({ kind: 'opt_career', agree: true })}
              >
                동의하기
              </button>
            </div>
          )}
          <ReferrerField meId={me.id} onPick={setReferrer} />
          <TermsSheet name="terms" onAgree={agree} agreeable={OPT.filter((k) => !consents[k])} />
        </>
      )}
    </Onboarding>
  )
}
