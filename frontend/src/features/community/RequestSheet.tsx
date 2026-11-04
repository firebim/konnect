import { useEffect, useEffectEvent, useId, useRef, useState } from 'react'
import { useRouteLoaderData } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { ChatTopics, Me, Person } from '../../api/types.ts'
import { LoadError, Loading } from '../../components/Loading.tsx'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import { useDragScroll } from '../../lib/dragScroll.ts'
import { toastMeError } from '../account/me.ts'
import { askPush } from '../notify/push.ts'
import '../../styles/detail.css'
import '../../styles/fields.css'
import '../../styles/person.css'

// 추천 질문(시안 konnect_ui.html:3194-3196). 기타 질문이면 진로·학교생활 질문이다.
const TIPS = ['준비 기간은 얼마나 걸렸나요?', '선발에서 가장 중요했던 건 뭔가요?', '참여해서 가장 좋았던 점은요?', '다시 한다면 뭘 다르게 하시겠어요?']
const TIPS_ETC = ['진로를 어떻게 정하셨나요?', '학교 다닐 때 가장 도움이 된 활동은 뭔가요?', '취업 준비는 언제부터 하셨나요?', '시간 관리는 어떻게 하셨나요?']
const STATUS = { pending: '수락 대기 중', declined: '미수락', connected: '연결됨', blocked: '차단함' }

// program_id는 선배 목록에서 미리 고를 프로그램이고, 사람 프로필에서 열면 null이다(기타 질문과 다르다). role은 창 제목의 부름말에 쓴다.
type Args = { id: number; name: string; role: Person['role']; program_id: number | null }

// 부름말(v2 callName). 졸업생은 '○○ 선배', 재학생은 '○○님'이다. 재학생·졸업생 누구나 누구에게나 요청한다(v2-1106 3-6절).
const callName = (p: { name: string; role: Person['role'] }) => (p.role === 'alumni' ? `${p.name} 선배` : `${p.name}님`)

export function useRequestSheet() {
  const { show } = useSheet<Args>('chat-request')
  return (person: Pick<Person, 'id' | 'name' | 'role'>, program_id?: number) =>
    show({ id: person.id, name: person.name, role: person.role, program_id: program_id ?? null })
}

// 대화 요청 창(community 3-9절, 시안 konnect_ui.html:3028-3036). 사람 프로필 창(PersonSheet)이 그려 두고, 선배 목록도 useRequestSheet()로 같은 창을 연다.
// 보냈거나 이미 요청한 건(409)·없는 사람(404)이면 창을 닫고 onSent로 연 곳의 상태를 다시 받게 한다. 칸은 창 안에만 있어 열 때마다 비어 있다(익명도 꺼짐).
export function RequestSheet({ onSent }: { onSent: () => void }) {
  const { args, close } = useSheet<Args>('chat-request')
  const noteId = useId()
  // 연 곳은 이 창이 닫힌 뒤에 다시 받는다. 이 창이 위에 있는 동안 받은 404로는 아래 프로필 창이 닫히지 못한다(맨 위 창만 닫힌다).
  const sent = useRef(false)
  return (
    <Sheet
      name="chat-request"
      title={`${args && callName(args)}에게 무엇을 물어볼까요?`}
      describedBy={noteId}
      onClose={() => {
        if (sent.current) onSent()
        sent.current = false
      }}
    >
      <p className="label" id={noteId}>
        상대가 질문을 보고 수락하면 대화가 시작돼요
      </p>
      {args && (
        <Form
          args={args}
          close={close}
          // 보내는 동안 창이 닫혔으면(뒤로·Esc) 다시 연 창을 닫지 않고 바로 다시 받는다.
          onDone={(open) => {
            if (!open) return onSent()
            sent.current = true
            close()
          }}
        />
      )}
    </Sheet>
  )
}

function Form({ args: { id, program_id }, close, onDone }: { args: Args; close: () => void; onDone: (open: boolean) => void }) {
  // undefined는 받는 중, null은 실패.
  const [topics, setTopics] = useState<ChatTopics['items'] | null>()
  const [tries, setTries] = useState(0)
  // undefined는 고르지 않음, null은 기타 질문.
  const [topic, setTopic] = useState<number | null | undefined>(program_id ?? undefined)
  const [text, setText] = useState('')
  const [anon, setAnon] = useState(false)
  const [busy, setBusy] = useState(false)
  const me = useRouteLoaderData('root') as Me | null | undefined
  // 창이 열릴 때(이 칸이 붙을 때)의 계정 번호. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정이 쓴 질문을 새 번호로 보내지 않는다(6-13절).
  const [meId] = useState(me?.id)
  const area = useRef<HTMLTextAreaElement>(null)
  const suggest = useRef<HTMLDivElement>(null)
  useDragScroll(suggest) // PC 마우스로 끌어 넘긴다
  const chipsId = useId()
  const anonId = useId()
  // 이 창이 아직 열려 있는지. 창을 닫으면 칸과 함께 사라진다.
  const open = useRef(false)
  useEffect(() => {
    open.current = true
    return () => {
      open.current = false
    }
  }, [])
  // 칩이 없을 때(받는 중·받지 못함)와 보내는 동안은 보내기를 흐린다. 누른 버튼이 초점을 잃지 않게 disabled 대신 aria-disabled다.
  const locked = busy || !topics
  // 아래 프로필도 다시 받아 404면 닫히게 한다(DIFF-309). 토스트는 하나씩이라 같은 글이 겹쳐 보이지 않는다.
  const gone = useEffectEvent(() => {
    toast('찾을 수 없는 사람이에요')
    onDone(true)
  })
  // 받는 법은 사람 프로필 창과 같다(6-12절 '/topics도 같다').
  useEffect(() => {
    let live = true
    api<ChatTopics>('GET', `/people/${id}/topics`).then(
      (v) => live && setTopics(v.items),
      (e: unknown) => {
        if (!(e instanceof ApiError)) throw e
        if (e.status === 401 && e.code === 'not_logged_in') toastApiError(e)
        else if (live) {
          if (e.status === 404) gone()
          else setTopics(null)
        }
      },
    )
    return () => {
      live = false
    }
  }, [id, tries])

  async function send() {
    if (locked) return
    const picked = topics?.find((t) => t.status === 'none' && t.program_id === topic)
    if (!picked) return toast('어떤 활동에 대한 질문인지 골라 주세요')
    if (!text.trim()) {
      area.current?.focus()
      return toast('질문을 입력해 주세요')
    }
    // 누름 처리의 첫 await보다 먼저 부르고 기다리지 않는다. 아이폰은 누른 그때만 허락 창이 뜬다(notify 3-7절, PLAN-834).
    void askPush('chat', meId)
    setBusy(true)
    try {
      await api('POST', '/chat', { body: { me_id: meId, to_user: id, program_id: picked.program_id, anon, question: text } })
      toast(anon ? '익명으로 질문을 보냈어요' : '질문을 보냈어요')
    } catch (e) {
      setBusy(false)
      if (!(e instanceof ApiError)) throw e
      if (e.status === 404) toast('찾을 수 없는 사람이에요')
      else if (e.status === 409 && e.code === 'already_requested') toast('이미 이 활동으로 요청했어요')
      // 400 bad_topic·self(6-13절)와 422(6-1절). 409 account_changed는 다른 탭에서 계정이 바뀐 것이다. 그 밖은 저장 실패 공통 문구다(3절).
      else return toastMeError(e, e.status === 400 || e.status === 422 ? '입력한 값을 확인해 주세요' : SAVE_FAILED)
    }
    onDone(open.current)
  }

  return (
    <>
      <div className="field">
        <span className="label" id={chipsId}>
          어떤 활동에 대한 질문인가요
        </span>
        {topics === undefined && <Loading />}
        {topics === null && (
          <LoadError
            onRetry={() => {
              setTopics(undefined)
              setTries((t) => t + 1)
            }}
          />
        )}
        {topics && (
          <div className="chips" role="group" aria-labelledby={chipsId}>
            {topics.map((t) => (
              <button
                key={t.program_id ?? 'etc'}
                type="button"
                className="chip"
                aria-pressed={t.status === 'none' && t.program_id === topic}
                disabled={t.status !== 'none'}
                onClick={() => setTopic(t.program_id)}
              >
                {t.status === 'none' ? t.title : `${t.title} · ${STATUS[t.status]}`}
              </button>
            ))}
          </div>
        )}
      </div>
      <textarea
        ref={area}
        className="area"
        rows={3}
        maxLength={500}
        aria-label="첫 질문"
        placeholder="궁금한 점을 적어 주세요"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="suggest" role="group" aria-label="추천 질문" ref={suggest}>
        {(topic === null ? TIPS_ETC : TIPS).map((q) => (
          <button
            key={q}
            type="button"
            onClick={() => {
              setText(q)
              area.current?.focus()
            }}
          >
            {q}
          </button>
        ))}
      </div>
      <div className="ask-row">
        <span>
          익명으로 요청하기<small id={anonId}>상대에게 내 이름이 보이지 않아요</small>
        </span>
        <button
          type="button"
          className="switch"
          role="switch"
          aria-checked={anon}
          aria-label="익명으로 요청하기"
          aria-describedby={anonId}
          onClick={() => setAnon((a) => !a)}
        />
      </div>
      <div className="confirm-actions">
        <button type="button" className="cta weak" onClick={close}>
          취소
        </button>
        <button type="button" className="cta" aria-disabled={locked} onClick={send}>
          대화 요청 보내기
        </button>
      </div>
    </>
  )
}
