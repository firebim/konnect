import { useEffect, useId, useRef, useState } from 'react'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { BoardPost } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/board.css'
import '../../styles/fields.css' // .field·.req
import '../../styles/person.css' // .area
import { REQ } from '../account/fields/common.tsx'
import { toastMeError } from '../account/me.ts'
import { askPush } from '../notify/push.ts'

// 창에 넘기는 공고 요약. 기록 상태에 남으므로 JSON 값만 둔다.
type Args = { post: number; to: number; name: string; sub: string; title: string; schedule: string | null }
// 보낸 요청(POST /api/chat 201). 글 상세가 버튼을 '수락 대기 중'으로 바꾼다.
export type Sent = { id: number; status: 'pending' }
// 보내기 시작할 때 부르고, 받은 요청을 넘길 함수를 돌려받는다. 글 상세가 그사이 바뀌었는지 보게 한다.
type OnSend = (post: number) => (sent: Sent) => void

// 글 상세의 '문의하기'가 연다. 내 글이면 열지 않는다(v2).
export function useJobRequest() {
  const { show } = useSheet<Args>('job-request')
  return (p: BoardPost) => {
    if (p.mine) return toast('내가 올린 공고예요')
    if (!p.author) return // 채용 글에는 늘 올린 사람이 있다(행사만 null)
    show({ post: p.id, to: p.author.id, name: p.author.name, sub: p.sub, title: p.title, schedule: p.schedule })
  }
}

// 채용 문의 창(시안 v2 jobReq, v2-1106 3-6절): 공고 요약 → 해 온 것(필수) → 지원하고 싶은 이유(필수) → 궁금한 점(선택).
// 보내면 세 칸을 한 글로 묶어 올린 선배에게 대화 요청을 보낸다(익명 없음). 칸은 창 안에만 있어 열 때마다 비어 있다.
// onSend는 보내기 시작할 때 부르고(받은 요청은 그 돌려받은 함수로 넘긴다), onStale은 이미 요청했거나(409) 글이 없어져(404) 글 상세를 다시 받아야 할 때다.
export function JobRequestSheet({ meId, onSend, onStale }: { meId: number; onSend: OnSend; onStale: () => void }) {
  const { args, close } = useSheet<Args>('job-request')
  const noteId = useId()
  return (
    <Sheet name="job-request" title={`${args?.name} 선배에게 대화 요청`} describedBy={noteId}>
      <p className="label" id={noteId}>
        선배가 내 소개를 보고 수락하면 대화가 시작돼요
      </p>
      {args && <Form args={args} meId={meId} close={close} onSend={onSend} onStale={onStale} />}
    </Sheet>
  )
}

type FormProps = { args: Args; meId: number; close: () => void; onSend: OnSend; onStale: () => void }

function Form({ args, meId, close, onSend, onStale }: FormProps) {
  const [did, setDid] = useState('')
  const [why, setWhy] = useState('')
  const [ask, setAsk] = useState('')
  // 보내는 동안은 다시 보내지 않는다. 누른 버튼이 초점을 잃지 않게 disabled 대신 aria-disabled다.
  const [busy, setBusy] = useState(false)
  // 이 칸이 아직 붙어 있는지. 보내는 중에 창을 닫고 다시 열었으면 앞 요청이 끝나도 새 창을 닫지 않는다.
  const alive = useRef(false)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])
  const didId = useId()
  const whyId = useId()
  const askId = useId()

  async function send() {
    if (busy) return
    // v2는 앞뒤 공백을 빼고 본다(saveInputs).
    const [d, w, a] = [did.trim(), why.trim(), ask.trim()]
    if (!d || !w) return toast('해 온 것과 지원하고 싶은 이유를 적어 주세요')
    const question = `[해 온 것]\n${d}\n\n[지원하고 싶은 이유]\n${w}${a ? `\n\n[궁금한 점]\n${a}` : ''}`
    // 누름 처리의 첫 await보다 먼저 부르고 기다리지 않는다. 아이폰은 누른 그때만 허락 창이 뜬다(대화 요청 창과 같다).
    void askPush('chat', meId)
    setBusy(true)
    const sent = onSend(args.post)
    let r: Sent
    try {
      r = await api<Sent>('POST', '/chat', {
        body: { me_id: meId, to_user: args.to, program_id: null, board_post_id: args.post, anon: false, question },
      })
    } catch (e) {
      setBusy(false)
      if (!(e instanceof ApiError)) throw e
      // 이미 요청했거나 볼 수 없는 글이면 창을 닫고 글 상세를 다시 받는다. 404는 창·버튼의 공통 토스트다(4절 오류 표).
      if ((e.status === 409 && e.code === 'already_requested') || e.status === 404) {
        if (e.status === 409) toast('이미 이 공고로 요청했어요')
        else toastApiError(e)
        if (alive.current) close()
        return onStale()
      }
      // 400 bad_topic·self(3-6절)와 422. 409 account_changed는 다른 탭에서 계정이 바뀐 것이다. 그 밖은 저장 실패 공통 문구다.
      return toastMeError(e, e.status === 400 || e.status === 422 ? '입력한 값을 확인해 주세요' : SAVE_FAILED)
    }
    if (alive.current) close()
    sent(r)
    toast(`${args.name} 선배에게 대화 요청을 보냈어요`)
  }

  return (
    <>
      <div className="jr-sum">
        <span className="bd-cat bd-job">{`채용 · ${args.sub}`}</span>
        <b>{args.title}</b>
        <small>{args.schedule ?? ''}</small>
      </div>
      <div className="field">
        <label htmlFor={didId}>지금까지 해 온 것{REQ}</label>
        <textarea
          id={didId}
          className="area"
          rows={3}
          maxLength={500}
          aria-required="true"
          readOnly={busy}
          placeholder="예: 학회에서 서비스 기획 프로젝트 2번, 데이터 분석 공모전 수상"
          value={did}
          onChange={(e) => setDid(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={whyId}>이 자리에 지원하고 싶은 이유{REQ}</label>
        <textarea
          id={whyId}
          className="area"
          rows={3}
          maxLength={500}
          aria-required="true"
          readOnly={busy}
          placeholder="예: 핀테크 서비스를 직접 기획해 보고 싶어요"
          value={why}
          onChange={(e) => setWhy(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={askId}>궁금한 점 (선택)</label>
        <textarea
          id={askId}
          className="area"
          rows={2}
          maxLength={300}
          readOnly={busy}
          placeholder="예: 인턴 기간에 주로 어떤 일을 하나요?"
          value={ask}
          onChange={(e) => setAsk(e.target.value)}
        />
      </div>
      <div className="confirm-actions">
        <button type="button" className="cta weak" onClick={close}>
          취소
        </button>
        <button type="button" className="cta" aria-disabled={busy} onClick={send}>
          대화 요청 보내기
        </button>
      </div>
    </>
  )
}
