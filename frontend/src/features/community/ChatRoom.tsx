import { Fragment, useEffect, useEffectEvent, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { ChatMessage, ChatRoomData } from '../../api/types.ts'
import { clock, formatDate, kstDate } from '../../lib/date.ts'
import '../../styles/chat.css'
import { CHEV } from '../account/fields/common.tsx'
import { Avatar, personText } from './person.tsx'
import { PersonSheet, usePersonSheet } from './PersonSheet.tsx'

// 대화방 주소의 받기 함수(community 8-2절). 숫자가 아닌 번호는 부르지 않고 404와 같게 던진다(loadExperience와 같다).
export async function loadChatRoom(id: string) {
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'room_not_found', null)
  return api<ChatRoomData>('GET', `/chat/${id}`)
}

// 주기적으로 묻기. 사용자가 수천 명이 되면 SSE나 WebSocket으로 바꾼다(community 4-11절).
// notify의 8초 규칙이 이 간격에 기대므로 바꾸면 notify에 알린다.
const EVERY = 3_000

// 받은 글을 번호 순으로 붙인다. 보내기 응답과 새 글 묻기가 같은 글을 줄 수 있어 번호로 겹침을 뺀다.
const merge = (list: ChatMessage[], more: ChatMessage[]) =>
  [...list, ...more.filter((m) => !list.some((x) => x.id === m.id))].sort((a, b) => a.id - b.id)

const day = (m: ChatMessage) => kstDate(m.at)

type Props = { data: ChatRoomData; onBack: () => void; onCountsChanged: () => void }

// 대화방(community 3-11절). 위쪽 줄과 글 목록의 스크롤을 스스로 그린다(shell 3-6절). 주소의 대화 번호가 바뀌면 shell이
// key로 새로 그린다. 아래 줄의 수락·거절·안내와 '도움이 됐어요'는 F55 ②, '더 보기'는 F56이 더한다.
export function ChatRoom({ data, onBack, onCountsChanged }: Props) {
  const [room, setRoom] = useState(data)
  // 마지막으로 받은 글 번호. 보내기 응답으로 붙인 내 글은 세지 않는다. 그 사이 온 상대 글을 다음 묻기에서 놓치지 않게.
  const [seen, setSeen] = useState(data.messages.at(-1)?.id ?? 0)
  // 보내는 중인 글(0 아래 번호). 저장하면 받은 글로 바뀌고, 못 하면 지우고 입력 칸에 되돌린다(DIFF-310).
  const [sending, setSending] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  // 다른 기기에서 나갔거나 지워진 방이라 묻기가 404를 받았다. 나가기처럼 채팅 목록으로 돌아가고(3-12절) 더 묻지 않는다.
  // 돌아가는 동안 또 404를 받아 두 번 돌아가지 않게 한 번만 부른다.
  const gone = useRef(false)
  const temp = useRef(0)
  const asked = useRef(0)
  const waiting = useRef(0) // 끝나지 않은 요청 수
  const list = useRef<HTMLDivElement>(null)
  const bottom = useRef(true) // 글 목록의 맨 아래를 보고 있는지
  const openPerson = usePersonSheet()

  // 방을 받아 붙이고 나머지 칸으로 상태 바뀜을 따라간다. full이면 처음부터 받아 바꾼다.
  // 앞 요청이 끝나지 않았으면 새 글 묻기는 건너뛴다. 응답이 3초보다 늦을 때 늘 뒤 요청에 밀려 버려지지 않게.
  // 처음부터 받기는 끝나지 않은 묻기의 값을 버린다. 받지 못하면 토스트 없이 가진 값을 두고(채팅 목록과 같다),
  // 401이면 로그인으로 간다(shell 4-2절).
  const fetchRoom = (full: boolean) => {
    if (!full && waiting.current) return
    const mine = ++asked.current
    waiting.current++
    api<ChatRoomData>('GET', `/chat/${room.id}`, { query: { after: full ? null : seen } })
      .then(
        (got) => {
          if (mine !== asked.current) return
          setRoom((r) => ({ ...got, messages: full ? got.messages : merge(r.messages, got.messages) }))
          if (got.messages.length) setSeen(got.messages.at(-1)!.id)
          // 받은 상대 글은 서버가 읽음으로 옮겼다.
          if (got.messages.some((m) => !m.mine)) onCountsChanged()
        },
        (e: unknown) => {
          if (!(e instanceof ApiError)) throw e
          if (e.status === 404 && !gone.current) {
            gone.current = true
            onBack()
          }
          if (e.status === 401 && e.code === 'not_logged_in') toastApiError(e)
        },
      )
      .finally(() => waiting.current--)
  }

  // 열면 서버가 읽음을 옮겼다(8-2절). 부른 쪽이 그릴 때마다 새 함수를 넘겨도 한 번만 부른다.
  const counted = useEffectEvent(onCountsChanged)
  useEffect(() => {
    counted()
  }, [])

  // 앱이 보이는 동안 3초마다 새 글만 묻고, 보이지 않으면 묻지 않으며, 다시 보이면 바로 묻는다(4-11절).
  const ask = useEffectEvent(() => {
    if (!document.hidden && !gone.current) fetchRoom(false)
  })
  useEffect(() => {
    const timer = setInterval(ask, EVERY)
    document.addEventListener('visibilitychange', ask)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', ask)
    }
  }, [])

  const shown = [...room.messages, ...sending]
  // 열면 맨 아래이고, 글이 늘면 맨 아래를 보고 있을 때만 따라간다(3-11절).
  useLayoutEffect(() => {
    const el = list.current
    if (el && bottom.current) el.scrollTop = el.scrollHeight
  }, [shown.length])

  const send = async (e: FormEvent) => {
    e.preventDefault()
    const text = draft
    if (!text.trim()) return
    const draftMsg: ChatMessage = { id: --temp.current, mine: true, text, at: new Date().toISOString(), hidden: false }
    bottom.current = true // 내가 보낸 글은 올려 보고 있었어도 따라간다
    setDraft('')
    setSending((s) => [...s, draftMsg])
    try {
      const saved = await api<ChatMessage>('POST', `/chat/${room.id}/messages`, { body: { text } })
      setRoom((r) => ({ ...r, messages: merge(r.messages, [saved]) }))
    } catch (err) {
      // 그 사이 입력 칸에 쓴 글이 있으면 그 앞에 붙여 둘 다 남긴다.
      setDraft((d) => (d ? `${text} ${d}` : text))
      toastApiError(err, SAVE_FAILED)
      // 상대가 나갔거나 요청이 바뀌어 닫힌 방이면 방을 다시 받는다(6-16절).
      if (err instanceof ApiError && err.status === 409 && err.code === 'room_closed') fetchRoom(true)
    } finally {
      setSending((s) => s.filter((m) => m !== draftMsg))
    }
  }

  const { name } = personText(room.peer)
  // 내가 보낸 요청의 상대만 사람 프로필 창을 연다(3-11절). 탈퇴한 상대는 열 사람이 없어 글자만이다.
  const peer = room.asker && room.peer && 'id' in room.peer ? room.peer : null
  const topic = (
    <>
      <small>{room.asker ? '문의한 활동' : '문의 들어온 활동'}</small>
      <b>{room.program?.title ?? '기타 질문'}</b>
    </>
  )
  return (
    <div className="qa-room">
      <header className="bar-top sub qa-bar">
        <button type="button" className="icon-btn back" aria-label="뒤로" onClick={onBack}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M15 18l-6-6 6-6" />
          </svg>
        </button>
        <h1>
          {peer ? (
            <button type="button" onClick={() => openPerson(peer.id, { request_id: room.id })}>
              {name}
            </button>
          ) : (
            name
          )}
        </h1>
        {/* '더 보기' 자리(F56) */}
        <span />
      </header>
      {room.program ? (
        <Link className="qa-topic" to={`/programs/${room.program.id}`}>
          {topic}
          {CHEV}
        </Link>
      ) : (
        <div className="qa-topic">{topic}</div>
      )}
      {/* 안에서 스크롤하는 칸을 Safari가 초점에 넣지 않아 키보드로 닿게 한다. */}
      <div
        className="qa-scroll"
        role="region"
        aria-label="대화"
        tabIndex={0}
        ref={list}
        // 소수점 스크롤 값을 견디게 몇 픽셀 둔다.
        onScroll={(e) => {
          const el = e.currentTarget
          bottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 4
        }}
      >
        <div className="qa">
          {room.anon && <p className="qa-note">{room.asker ? '익명으로 질문하고 있어요' : '익명으로 온 질문이에요'}</p>}
          {shown.map((m, i) => {
            const prev = shown[i - 1]
            const next = shown[i + 1]
            const newDay = !prev || day(prev) !== day(m)
            // 같은 날 같은 사람이 이어 쓴 글은 첫 글에만 사진·이름, 같은 분에 이어 쓴 글은 마지막 글에만 시각이다.
            // 숨긴 글은 말풍선이 아니라 묶음을 끊는다.
            const first = newDay || prev.hidden || prev.mine !== m.mine
            const last = !next || next.hidden || next.mine !== m.mine || day(next) !== day(m) || clock(next.at) !== clock(m.at)
            return (
              <Fragment key={m.id}>
                {newDay && <p className="qa-day">{formatDate(day(m))}</p>}
                {m.hidden ? (
                  <p className="qa-hidden">운영팀이 숨긴 메시지예요</p>
                ) : (
                  <div className={`qa-line${m.mine ? ' me' : ''}${first ? ' first' : ''}`}>
                    {!m.mine && (first ? <Avatar person={room.peer} className="qa-av" /> : <span className="qa-gap" />)}
                    <div className="qa-body">
                      {!m.mine && first && <small className="qa-name">{name}</small>}
                      <div className="qa-bub">
                        <div className="qa-msg">{m.text}</div>
                        {last && <time dateTime={m.at}>{clock(m.at)}</time>}
                      </div>
                    </div>
                  </div>
                )}
              </Fragment>
            )
          })}
        </div>
      </div>
      {room.status === 'accepted' && !room.ended && (
        <div className="qa-composer">
          <form className="qa-ask" onSubmit={send}>
            <input
              aria-label="메시지 입력"
              placeholder="메시지 입력"
              autoComplete="off"
              maxLength={1000}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
            />
            <button className="qa-send" aria-label="보내기">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 19V5M5 12l7-7 7 7" />
              </svg>
            </button>
          </form>
        </div>
      )}
      <PersonSheet />
    </div>
  )
}
