import { useId } from 'react'
import type { Me } from '../../api/types.ts'
import { ConfirmDialog } from '../../components/ConfirmDialog.tsx'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/mypage.css'
import { CHEV } from './fields/common.tsx'
import { saveConsent, type ConsentKind } from './me.ts'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'

// 약관 및 정책 창(account 3-11절)과 동의 거두기 확인 창(3-12절). 마이페이지 맨 아래 '약관 및 정책'이 useSheet('policy')로 연다.
// 시안에 없는 창이라 마이페이지 줄 모양을 쓴다.

const TITLE: Record<ConsentKind, string> = {
  opt_info: '[선택] 지원 조건 판단용 정보 수집',
  opt_career: '[선택] 졸업생 경력 정보 수집',
  alumni_share: '[선택] {학과} 행사·동문 초청 안내를 위한 동문 정보 제공',
}
// 확인 창 제목 아래 안내(DIFF-237). 제목이 '동의를 거둘까요?'라 14번 안내의 첫 물음은 뺀다.
const OFF_NOTE: Record<ConsentKind, string> = {
  opt_info: '입력한 학점·어학·소득분위·장학금이 지워지고, 그 조건이 있는 프로그램은 담당자 문의 필요로 보여요',
  opt_career: '입력한 경력이 모두 지워져요',
  alumni_share: '그 뒤로는 학과에 주지 않고, 이미 받은 학과에는 지우도록 요청해요. 입력한 연차·이전 경력도 지워져요',
}
type OffArgs = { kind: ConsentKind }

// onReload는 동의를 바꾼 뒤 내 정보를 다시 받는다. 기다리지 않고 창을 닫는다. 다시 받기가 실패하면 마이페이지가 오류
// 화면으로 바뀌어 창을 닫지 못하고 기록이 남기 때문이다(ConfirmDialog 머리 주석).
export function PolicySheet({ me, onReload }: { me: Me; onReload: () => unknown }) {
  const terms = useSheet<TermsArgs>('policyTerms')
  const off = useSheet<OffArgs>('consentOff')
  // 신분대로 그린다(6-5절 consents). 서버가 다른 열쇠를 더 줘도 그리지 않는다.
  const kinds: ConsentKind[] = me.role === 'student' ? ['opt_info'] : ['opt_career', 'alumni_share']

  async function agree(kind: ConsentKind) {
    await saveConsent(me.id, kind, true)
    onReload()
  }

  return (
    <>
      <Sheet name="policy" title="약관 및 정책">
        <div className="set-group">
          <button type="button" className="set-row" onClick={() => terms.show({ kind: 'service' })}>
            <span>서비스 이용약관</span>
            {CHEV}
          </button>
          <button type="button" className="set-row" onClick={() => terms.show({ kind: 'privacy' })}>
            <span>개인정보 처리방침</span>
            {CHEV}
          </button>
          {kinds.map((k) => (
            <ConsentRow
              key={k}
              title={TITLE[k].replace('{학과}', me.department ?? '학과')}
              agreed={me.consents[k] === true}
              // 학과가 없는 졸업생은 동문 정보를 받을 곳을 정할 수 없다(DIFF-168, DIFF-236). 거두는 길은 막지 않는다.
              blocked={k === 'alumni_share' && !me.department && !me.consents[k]}
              onView={(agree) => terms.show({ kind: k, agree })}
              onOff={() => off.show({ kind: k })}
            />
          ))}
        </div>
      </Sheet>
      <TermsSheet name="policyTerms" onAgree={(k) => agree(k as ConsentKind)} />
      <ConfirmDialog
        name="consentOff"
        title="동의를 거둘까요?"
        message={off.args && OFF_NOTE[off.args.kind]}
        confirmLabel="동의 거두기"
        danger
        onConfirm={async () => {
          await saveConsent(me.id, off.args!.kind, false)
          toast('동의를 거뒀어요')
          onReload()
        }}
      />
    </>
  )
}

// [선택] 줄(3-11절). 이름 아래 지금 상태(DIFF-235), 오른쪽 '동의 거두기' 또는 '동의하기'. 이름을 누르면 본문 창이고,
// 이미 동의했거나 동의할 수 없으면 '닫기'만 있다(DIFF-225).
function ConsentRow(p: {
  title: string
  agreed: boolean
  blocked: boolean
  onView: (agree: boolean) => void
  onOff: () => void
}) {
  const nameId = useId()
  const noteId = useId()
  const canAgree = !p.agreed && !p.blocked
  return (
    <div className="set-row pol-row">
      <span>
        <button type="button" id={nameId} className="pol-name" onClick={() => p.onView(canAgree)}>
          {p.title}
          <small>{p.agreed ? '동의함' : '동의 안 함'}</small>
        </button>
        {p.blocked && <small id={noteId}>학과가 없어 받을 곳을 정할 수 없어요</small>}
      </span>
      <button
        type="button"
        className="text-btn"
        disabled={p.blocked}
        aria-describedby={p.blocked ? `${nameId} ${noteId}` : nameId}
        onClick={p.agreed ? p.onOff : () => p.onView(true)}
      >
        {p.agreed ? '동의 거두기' : '동의하기'}
      </button>
    </div>
  )
}
