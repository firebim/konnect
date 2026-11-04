import { useEffect, useId, useState } from 'react'
import { useLocation, useNavigation } from 'react-router'
import { api } from '../../api/client.ts'
import { SOCIETIES, type Me, type Society } from '../../api/types.ts'
import { pageState, Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/buttons.css'
import { Chips } from './fields/common.tsx'
import { toastMeError } from './me.ts'

// 학회 다시 묻는 창(v2-1106.md 3-1절, 시안 v2 askSociety). 온보딩을 마쳤는데 학회가 빈 사람이면 어느 화면에서든 연다.
// 닫기 버튼이 없고 바깥·Esc로 닫히지 않는다. 휴대폰 뒤로 닫혀도 저장할 때까지 다시 연다. 다른 창이 열려 있으면 그 창이
// 닫힌 뒤 연다. 서버가 학회 칸을 주지 않으면(undefined, 서버 반영 전) 묻지 않는다. 저장하면 onSaved로 내 정보를 다시 받는다.
export function SocietyAskDialog({ me, onSaved }: { me: Me; onSaved: () => void }) {
  const { show, close } = useSheet('societyAsk')
  const location = useLocation()
  const busy = useNavigation().state !== 'idle'
  const note = useId()
  const [pick, setPick] = useState<Society | null>(null)
  const [saving, setSaving] = useState(false)
  // 저장한 뒤 내 정보를 다시 받기 전에도 또 열지 않는다.
  const [saved, setSaved] = useState(false)
  const sheets = pageState(location.state).sheets
  const otherOpen = Array.isArray(sheets) && sheets.length > 0
  useEffect(() => {
    if (me.onboarded && me.society === null && !saved && !busy && !otherOpen) show()
  })

  async function save() {
    setSaving(true)
    try {
      await api('PATCH', '/me', { body: { me_id: me.id, society: pick } })
    } catch (e) {
      // 409 account_changed는 새로 고치라는 토스트다. 창을 그대로 둔다.
      toastMeError(e)
      setSaving(false)
      return
    }
    setSaved(true)
    close()
    toast('학회를 저장했어요')
    onSaved()
  }

  return (
    <Sheet name="societyAsk" title="소속 학회를 골라 주세요" persistent describedBy={note}>
      <p className="label" id={note}>
        고르면 Contact 연락처 목록과 프로필에 이름·학과·학번·학회가 보여요
      </p>
      {/* 저장하는 동안에는 고른 값을 바꾸지 않는다. 바꾸면 화면과 저장한 값이 달라진다 */}
      <Chips options={SOCIETIES} picked={pick ? [pick] : []} labelledBy={note} onPick={(v) => !saving && setPick(v)} />
      <button type="button" className="cta" disabled={!pick || saving} onClick={() => void save()}>
        저장
      </button>
    </Sheet>
  )
}
