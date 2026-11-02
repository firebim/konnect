import { useState } from 'react'
import { useRouteLoaderData } from 'react-router'
import { api } from '../../api/client.ts'
import type { Me } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import { toastMeError } from '../account/me.ts'
import '../../styles/feedback.css'
import '../../styles/fields.css'
import '../../styles/person.css'

// 피드백·문의(v2-1106.md 3-8절, 시안 v2 fbFab·layer 'feedback'·fbSend). 화면 틀이 재학생 Home과 졸업생 Board 탭에만 붙인다.
const KINDS = { 피드백: 'feedback', 문의사항: 'inquiry' } as const
type Label = keyof typeof KINDS

// v2의 말풍선(흰색) 안에 물음표만 버튼 색으로 뚫어 보인다.
const ICON = (
  <svg viewBox="0 0 24 24" aria-hidden="true">
    <path fill="currentColor" d="M12 3.2c-5.3 0-9.5 3.4-9.5 7.7 0 2.3 1.2 4.3 3.2 5.7l-.8 3.9 4.2-2.2c.9.2 1.9.3 2.9.3 5.3 0 9.5-3.4 9.5-7.7S17.3 3.2 12 3.2z" />
    <path
      fill="none"
      stroke="var(--accent)"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M9.9 8.9a2.2 2.2 0 114 1.3c-.6.6-1.8 1-1.8 2.1M12.1 14.6h0"
    />
  </svg>
)

// 고른 종류와 적던 글은 창을 닫아도 남고(v2 state.fbType·fbBody), 보내면 글만 비운다.
export function Feedback() {
  const me = useRouteLoaderData('root') as Me | null
  const { show, close } = useSheet('feedback')
  const [label, setLabel] = useState<Label>('피드백')
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)

  async function send() {
    if (busy || !me) return
    const body = text.trim()
    if (!body) return toast('내용을 적어 주세요')
    setBusy(true)
    try {
      await api('POST', '/feedback', { query: { me_id: me.id }, body: { kind: KINDS[label], body } })
    } catch (e) {
      // 429 too_many(하루 20번)도 공통 토스트다(4절 표). 409 account_changed는 다른 탭에서 계정이 바뀐 것이다.
      return toastMeError(e)
    } finally {
      setBusy(false)
    }
    setText('')
    close()
    toast(label === '문의사항' ? '문의를 받았어요. 답변은 알림으로 알려 드려요' : '의견 고마워요. 더 나은 Konnect를 만드는 데 쓸게요')
  }

  return (
    <>
      <button type="button" className="fb-fab" aria-label="피드백·문의 보내기" onClick={() => show()}>
        {ICON}
      </button>
      <Sheet name="feedback" title="의견 보내기">
        <div className="chips" role="group" aria-label="종류">
          {(Object.keys(KINDS) as Label[]).map((k) => (
            <button key={k} type="button" className="chip" aria-pressed={k === label} onClick={() => setLabel(k)}>
              {k}
            </button>
          ))}
        </div>
        <textarea
          className="area fb-area"
          rows={5}
          maxLength={1000}
          aria-label={`${label} 내용`}
          placeholder={label === '문의사항' ? '궁금한 점을 적어 주세요. 답변은 알림으로 알려 드려요' : '좋았던 점, 불편했던 점, 바라는 기능을 편하게 적어 주세요'}
          value={text}
          // 보내는 동안 고친 글이 성공 뒤 비우기로 함께 사라지지 않게 잠근다.
          readOnly={busy}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="confirm-actions">
          <button type="button" className="cta weak" onClick={close}>
            취소
          </button>
          <button type="button" className="cta" aria-disabled={busy} onClick={send}>
            보내기
          </button>
        </div>
      </Sheet>
    </>
  )
}
