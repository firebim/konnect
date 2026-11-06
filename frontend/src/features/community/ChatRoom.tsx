import { Fragment, useEffect, useEffectEvent, useLayoutEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate, useRouteLoaderData } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { ChatMessage, ChatRoomData, Me } from '../../api/types.ts'
import { ConfirmDialog } from '../../components/ConfirmDialog.tsx'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import { clock, formatDate, kstDate } from '../../lib/date.ts'
import '../../styles/chat.css'
import { CHEV } from '../account/fields/common.tsx'
import { toastMeError } from '../account/me.ts'
import { chatPhoto, isWebLink, linkHost, toLink } from './chatMedia.ts'
import { chatTopic } from './ChatList.tsx'
import { Avatar, personText } from './person.tsx'
import { REPORT_SHEET, ReportSheet, type ReportReason } from './ReportSheet.tsx'

// 대화방 주소의 받기 함수(community 8-2절). 숫자가 아닌 번호는 부르지 않고 404와 같게 던진다(loadExperience와 같다).
// 서버는 방을 받을 때마다 읽은 위치를 옮기므로 내 계정 번호(me_id)를 싣는다(6-15절).
export async function loadChatRoom(id: string, meId: number | undefined) {
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'room_not_found', null)
  return api<ChatRoomData>('GET', `/chat/${id}`, { query: { me_id: meId } })
}

// 주기적으로 묻기. 사용자가 수천 명이 되면 SSE나 WebSocket으로 바꾼다(community 4-11절).
// notify의 8초 규칙이 이 간격에 기대므로 바꾸면 notify에 알린다.
const EVERY = 3_000

// 받은 글을 번호 순으로 붙인다. 보내기 응답과 새 글 묻기가 같은 글을 줄 수 있어 번호로 겹침을 뺀다.
const merge = (list: ChatMessage[], more: ChatMessage[]) =>
  [...list, ...more.filter((m) => !list.some((x) => x.id === m.id))].sort((a, b) => a.id - b.id)

const day = (m: ChatMessage) => kstDate(m.at)

// ＋ 메뉴와 링크 말풍선의 선 그림(시안 v2 PHOTO_IC·LINK_IC): 사진은 산과 해가 있는 액자, 링크는 이어진 고리 두 개
const PHOTO_IC = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="3" y="4.5" width="18" height="15" rx="2.5" />
    <circle cx="8.5" cy="9.5" r="1.6" />
    <path d="M21 15.5l-5-5-9.5 9" />
  </svg>
)
const LINK_IC = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M10 14a4.5 4.5 0 006.4 0l3.2-3.2a4.5 4.5 0 00-6.4-6.4L11.6 6" />
    <path d="M14 10a4.5 4.5 0 00-6.4 0l-3.2 3.2a4.5 4.5 0 006.4 6.4l1.6-1.6" />
  </svg>
)

// 차단·나가기 확인 창(3-12절). 익명으로 온 질문의 방에서 한 차단은 그 방만이다(4-4절).
const END = {
  block: {
    path: 'block',
    title: '이 사람을 차단할까요?',
    message: '차단하면 이 사람과의 실명 대화방이 모두 지워지고 어느 활동으로도 서로 대화를 요청할 수 없어요. 되돌릴 수 없어요',
    label: '차단하기',
    done: '차단했어요',
  },
  anonBlock: {
    path: 'block',
    title: '이 대화방을 차단할까요?',
    message: '차단하면 이 대화방만 지워지고, 이 질문을 보낸 사람은 익명으로 다시 요청할 수 없어요. 되돌릴 수 없어요',
    label: '차단하기',
    done: '차단했어요',
  },
  leave: {
    path: 'leave',
    title: '대화방에서 나갈까요?',
    message: '나가면 내 화면에서 대화가 지워져요. 상대의 대화방에는 남아요. 되돌릴 수 없어요',
    label: '나가기',
    done: '대화방에서 나갔어요',
  },
}

// 요청 거절 확인 창(3-12절). 대화방의 거절과 경험 나누기의 다른 선배에게 넘기기가 연다(PLAN-782).
export function DeclineDialog({ onConfirm }: { onConfirm: () => Promise<void> }) {
  return (
    <ConfirmDialog
      name="chat-decline"
      title="정말 거절하시겠습니까?"
      message="거절하면 후배에게는 '미수락'으로 보여요"
      confirmLabel="거절하기"
      danger
      onConfirm={onConfirm}
    />
  )
}

// 거절한 뒤의 토스트. '되돌리기'는 60초 안에만 대기 중으로 돌린다(4-4절). 되돌리면 onChanged다. meId는 거절한 때의 계정 번호다.
export function toastDeclined(id: number, meId: number | undefined, onChanged: () => void) {
  const undo = () =>
    api('POST', `/chat/${id}/undo-decline`, { query: { me_id: meId } }).then(
      () => onChanged(),
      (e: unknown) => (e instanceof ApiError && e.code === 'too_late' ? toast('되돌리지 못했어요') : toastMeError(e, SAVE_FAILED)),
    )
  toast('요청을 거절했어요', { label: '되돌리기', onClick: () => void undo() })
}

type Props = { data: ChatRoomData; wide?: boolean; onBack: () => void; onCountsChanged: () => void; onAccepted?: () => void }

// 대화방(community 3-11절). 위쪽 줄과 글 목록의 스크롤을 스스로 그린다(shell 3-6절). 주소의 대화 번호가 바뀌면 shell이
// key로 새로 그린다. wide면 채팅 목록 옆이라 뒤로 버튼은 빼고 자리만 둔다(shell 7절).
export function ChatRoom({ data, wide = false, onBack, onCountsChanged, onAccepted }: Props) {
  const [room, setRoom] = useState(data)
  const me = useRouteLoaderData('root') as Me | null | undefined
  // 대화방이 붙을 때의 계정 번호. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정이 낸 글·수락·거절·도움이 됐어요·차단·나가기·신고를 새 번호로 보내지 않는다(6-16·6-17절).
  const [meId] = useState(me?.id)
  // 마지막으로 받은 글 번호. 보내기 응답으로 붙인 내 글은 세지 않는다. 그 사이 온 상대 글을 다음 묻기에서 놓치지 않게.
  const [seen, setSeen] = useState(data.messages.at(-1)?.id ?? 0)
  // 보내는 중인 글(0 아래 번호). 저장하면 받은 글로 바뀌고, 못 하면 지우고 입력 칸에 되돌린다(DIFF-310).
  const [sending, setSending] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [plus, setPlus] = useState(false) // 입력 칸 왼쪽 ＋의 사진·링크 메뉴가 열렸다
  const [link, setLink] = useState('') // 링크 보내기 창에 적은 주소
  const linkBusy = useRef(false) // 링크를 보내는 중이다. 응답 전에 다시 눌러도 또 보내지 않는다
  const plusRef = useRef<HTMLButtonElement>(null)
  const plusMenu = useRef<HTMLDivElement>(null)
  const photoIn = useRef<HTMLInputElement>(null)
  const temp = useRef(0)
  const asked = useRef(0)
  const waiting = useRef(0) // 끝나지 않은 요청 수
  const changed = useRef(false) // 다른 탭에서 계정이 바뀌어 묻기가 409 account_changed를 받았다. 더 묻지 않는다
  const list = useRef<HTMLDivElement>(null)
  const roomRef = useRef<HTMLDivElement>(null)
  const bottom = useRef(true) // 글 목록의 맨 아래를 보고 있는지
  const declineSheet = useSheet('chat-decline')
  const menu = useSheet('chat-menu')
  const endSheet = useSheet<'block' | 'leave'>('chat-end')
  const linkSheet = useSheet('chat-link')
  const reportSheet = useSheet(REPORT_SHEET)
  // 거절 창, 대화방 메뉴 창, 차단·나가기 확인 창, 링크 보내기 창이나 신고 사유 창이 열려 있다.
  const sheetOpen = declineSheet.open || menu.open || endSheet.open || linkSheet.open || reportSheet.open
  // 거절했거나, 다른 기기에서 나갔거나 지워진 방이라 404를 받았다. 이전 화면으로 한 번 돌아가고(3-11·3-12절) 더 묻지 않는다.
  // 창이 열려 있으면 창이 닫힌 뒤에 간다. 창의 기록을 먼저 빼야 대화방 앞 화면으로 간다.
  const [leaving, setLeaving] = useState(false)
  const navigate = useNavigate()

  // 방을 받아 붙이고 나머지 칸으로 상태 바뀜을 따라간다. full이면 처음부터 받아 바꾼다.
  // 앞 요청이 끝나지 않았으면 새 글 묻기는 건너뛴다. 응답이 3초보다 늦을 때 늘 뒤 요청에 밀려 버려지지 않게.
  // 처음부터 받기는 끝나지 않은 묻기의 값을 버린다. 받지 못하면 토스트 없이 가진 값을 두고(채팅 목록과 같다),
  // 401이면 로그인으로 간다(shell 4-2절). 409 account_changed는 방이 아니라 계정이 바뀐 것이라 토스트만 띄우고 더 묻지 않는다.
  // 계속 물으면 서버가 새 계정의 읽은 위치와 '보는 중'을 옮긴다(6-15절).
  const fetchRoom = (full: boolean) => {
    if (changed.current || (!full && waiting.current)) return
    const mine = ++asked.current
    waiting.current++
    api<ChatRoomData>('GET', `/chat/${room.id}`, { query: { me_id: meId, after: full ? null : seen } })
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
          if (e.status === 404) setLeaving(true)
          if (e.status === 401 && e.code === 'not_logged_in') toastApiError(e)
          if (e.code === 'account_changed' && !changed.current) {
            changed.current = true
            toastMeError(e)
          }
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
  // 창이 열린 동안은 묻지 않는다.
  const ask = useEffectEvent(() => {
    if (!document.hidden && !leaving && !sheetOpen) fetchRoom(false)
  })
  useEffect(() => {
    const timer = setInterval(ask, EVERY)
    document.addEventListener('visibilitychange', ask)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', ask)
    }
  }, [])

  const back = useEffectEvent(onBack)
  useEffect(() => {
    if (leaving && !sheetOpen) back()
  }, [leaving, sheetOpen])

  // 대화방 동작이 실패했다. 404는 지워진 방이라 돌아가고, 409는 다른 기기 등에서 상태가 바뀐 것이라 방을 다시 받는다(6-17절).
  // 409 account_changed는 방이 아니라 계정이 바뀐 것이라 다시 받지 않고 토스트로 새로 고치라고 알린다.
  // 그 밖은 공통 저장 실패 문구다(3절 첫머리).
  const failed = (e: unknown) => {
    if (e instanceof ApiError && e.status === 404) setLeaving(true)
    else if (e instanceof ApiError && e.status === 409 && e.code !== 'account_changed') fetchRoom(true)
    else toastMeError(e, SAVE_FAILED)
  }

  // 응답의 방으로 바꾼다. 그 전에 보낸 묻기의 응답은 대기 중인 옛 상태라 버린다.
  // 누른 버튼이 사라지므로 초점을 글 목록으로 옮긴다(토스트가 닫힐 때 돌려줄 자리도 된다).
  const accept = () =>
    api<ChatRoomData>('POST', `/chat/${room.id}/accept`, { query: { me_id: meId } }).then((got) => {
      asked.current++
      setRoom(got)
      if (got.messages.length) setSeen(got.messages.at(-1)!.id)
      list.current?.focus()
      toast('요청을 수락했어요')
      onCountsChanged()
      onAccepted?.()
    }, failed)

  // 거절·차단·나가기 확인 창이 부른다. 해냈으면 참이다. 실패하면 창을 그대로 둔다. 이미 처리된 요청이거나
  // 대기 중·미수락 방이면(409) 창을 닫고 방을 다시 받고, 지워진 방이면 창을 닫고 돌아간다. 계정이 바뀐 409는 창을 그대로 둔다.
  const confirmed = async (path: string, body?: object) => {
    try {
      await api('POST', `/chat/${room.id}/${path}`, { query: { me_id: meId }, body })
      return true
    } catch (e) {
      failed(e)
      if (e instanceof ApiError && e.code !== 'account_changed' && (e.status === 404 || e.status === 409)) return false
      throw e
    }
  }

  const decline = async () => {
    if (!(await confirmed('decline'))) return
    onCountsChanged()
    // 대화방은 닫혀 있으므로 되돌리면 대기 중으로 돌리기만 한다.
    toastDeclined(room.id, meId, onCountsChanged)
    setLeaving(true)
  }

  // 되돌릴 수 없다(4-4절). 그 전에 보낸 묻기의 응답은 옛 상태라 버린다.
  const thank = () =>
    api('POST', `/chat/${room.id}/thanks`, { query: { me_id: meId } }).then(() => {
      asked.current++
      setRoom((r) => ({ ...r, thanked: true, can_thank: false }))
      list.current?.focus()
      toast('선배에게 고마움을 전했어요')
    }, failed)

  // 신고 사유 창이 부른다. 사유는 쿼리의 me_id와 함께 본문에 싣는다(v2-1106 11-3절). 대화는 그대로다(3-12절).
  // 실패의 갈래는 확인 창과 같다. 지워진 방이거나 처리할 수 없는 방이면 창을 닫고, 그 밖의 실패는 던져 창을 그대로 둔다.
  const report = async (reason: ReportReason, detail: string) => {
    if (await confirmed('report', { me_id: meId, reason, detail })) toast('신고를 접수했어요. 운영팀이 확인할게요')
  }

  // 차단·나가기를 해내면 채팅 목록으로 간다(3-12절. 이전 화면으로 가는 거절과 다르다). 상위 화면이라 지나온 기록을 비운다(shell 4-3절).
  const end = END[endSheet.args === 'leave' ? 'leave' : room.anon && !room.asker ? 'anonBlock' : 'block']
  const finish = async () => {
    if (!(await confirmed(end.path))) return
    onCountsChanged()
    toast(end.done)
    return { root: '/chat' }
  }

  const shown = [...room.messages, ...sending]
  // 서버가 정한 can_thank에 더해, 방금 보낸 내 글이 마지막이면 바로 숨긴다(3-11절. 마지막 글이 선배 글일 때).
  const canThank = room.can_thank && shown.at(-1)?.mine === false
  // 열면 맨 아래이고, 글이 늘면 맨 아래를 보고 있을 때만 따라간다(3-11절).
  useLayoutEffect(() => {
    const el = list.current
    if (el && bottom.current) el.scrollTop = el.scrollHeight
  }, [shown.length])

  // 아이폰 사파리는 키보드가 열려도 화면 높이(100dvh)를 줄이지 않고, 입력 칸을 보이려고 창 전체를 밀어 올린다. 위쪽 줄이 화면 밖으로
  // 밀리고 키보드를 닫은 뒤에도 밀린 채 남을 수 있다(10/26 QA). 보이는 칸(visualViewport)의 높이로 대화방을 맞추고 밀린 창을 되돌린다.
  // 창 대신 보이는 칸이 레이아웃 안에서 내려가 있으면(offsetTop) 대화방도 그만큼 내린다. 대화방 안의 창(Sheet)이 position:fixed라
  // transform이 아니라 top으로 옮긴다(shell.css .enter와 같은 까닭). 맨 아래를 보고 있었으면 줄어든 글 목록도 맨 아래에 둔다.
  // 손가락으로 확대한 동안은 아무것도 하지 않는다. 넓은 화면은 창이 채팅 목록과 함께 스크롤하므로 하지 않는다(shell 3-6절).
  useEffect(() => {
    const vv = window.visualViewport
    const el = roomRef.current
    if (wide || !vv || !el) return
    const reset = () => {
      el.style.height = ''
      el.style.top = ''
    }
    const fit = () => {
      if (vv.scale > 1) return reset()
      el.style.height = `${vv.height}px`
      if (window.scrollY) window.scrollTo(0, 0)
      el.style.top = vv.offsetTop ? `${vv.offsetTop}px` : ''
      const box = list.current
      if (box && bottom.current) box.scrollTop = box.scrollHeight
    }
    fit()
    vv.addEventListener('resize', fit)
    vv.addEventListener('scroll', fit)
    return () => {
      vv.removeEventListener('resize', fit)
      vv.removeEventListener('scroll', fit)
      reset()
    }
  }, [wide])

  const send = async (e: FormEvent) => {
    e.preventDefault()
    const text = draft
    if (!text.trim()) return
    const draftMsg: ChatMessage = { id: --temp.current, mine: true, text, at: new Date().toISOString(), hidden: false, kind: 'text', image_url: null }
    bottom.current = true // 내가 보낸 글은 올려 보고 있었어도 따라간다
    setDraft('')
    setSending((s) => [...s, draftMsg])
    try {
      const saved = await api<ChatMessage>('POST', `/chat/${room.id}/messages`, { body: { me_id: meId, text } })
      setRoom((r) => ({ ...r, messages: merge(r.messages, [saved]) }))
    } catch (err) {
      // 그 사이 입력 칸에 쓴 글이 있으면 그 앞에 붙여 둘 다 남긴다.
      setDraft((d) => (d ? `${text} ${d}` : text))
      sendFailed(err)
    } finally {
      setSending((s) => s.filter((m) => m !== draftMsg))
    }
  }

  // 글·사진·링크를 보내지 못했다. 저장 실패 공통 문구이고, 사진 하루 30장을 넘긴 429는 공통 토스트다(v2-1106 11-2절).
  // 409 account_changed는 다른 탭에서 계정이 바뀐 것이다. 상대가 나갔거나 요청이 바뀌어 닫힌 방이면 방을 다시 받는다(6-16절).
  const sendFailed = (err: unknown) => {
    toastMeError(err, err instanceof ApiError && err.status === 429 ? undefined : SAVE_FAILED)
    if (err instanceof ApiError && err.status === 409 && err.code === 'room_closed') fetchRoom(true)
  }

  // 사진·링크를 보내 받은 글을 붙인다. 글자와 달리 먼저 보이지 않고 저장된 뒤에 보인다. 해냈으면 참이다.
  const sendItem = async (post: () => Promise<ChatMessage>) => {
    bottom.current = true
    try {
      const saved = await post()
      setRoom((r) => ({ ...r, messages: merge(r.messages, [saved]) }))
      return true
    } catch (err) {
      sendFailed(err)
      return false
    }
  }

  // ＋ 메뉴는 다른 곳을 누르거나 Esc면 닫는다(시안 v2). 화면을 옮기면 대화방과 함께 사라진다.
  useEffect(() => {
    if (!plus) return
    const away = (e: PointerEvent) => {
      const t = e.target as Node
      if (!plusMenu.current?.contains(t) && !plusRef.current?.contains(t)) setPlus(false)
    }
    // 메뉴 안에서 Esc로 닫으면 사라지는 항목 대신 ＋로 초점을 돌린다.
    const esc = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (plusMenu.current?.contains(document.activeElement)) plusRef.current?.focus()
      setPlus(false)
    }
    document.addEventListener('pointerdown', away)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('pointerdown', away)
      document.removeEventListener('keydown', esc)
    }
  }, [plus])

  // 사진: 이미지 파일을 긴 변 1280px JPEG로 다시 그려 보낸다(11-2절). 같은 파일을 다시 고를 수 있게 값을 비운다.
  const pickPhoto = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    let jpeg: Blob
    try {
      jpeg = await chatPhoto(file)
    } catch {
      toast('이미지 파일만 보낼 수 있어요')
      return
    }
    await sendItem(() => api<ChatMessage>('POST', `/chat/${room.id}/image`, { query: { me_id: meId }, body: jpeg }))
  }

  // 링크: 주소를 보낼 모양으로 바꿔(https:// 붙이기) kind link로 보낸다. 보내면 창을 닫고, 못 보내면 창과 적은 주소를 둔다.
  const sendLink = async (e: FormEvent) => {
    e.preventDefault()
    if (!link.trim()) return toast('보낼 링크를 적어 주세요')
    const url = toLink(link)
    if (!url) return toast('링크 주소를 확인해 주세요')
    if (linkBusy.current) return
    linkBusy.current = true
    const ok = await sendItem(() => api<ChatMessage>('POST', `/chat/${room.id}/messages`, { body: { me_id: meId, kind: 'link', text: url } }))
    linkBusy.current = false
    if (ok) {
      setLink('')
      linkSheet.close()
    }
  }

  // 사진은 그림이 다 그려진 뒤 높이가 늘어나므로, 맨 아래를 보고 있었으면 그때 한 번 더 맨 아래로 내린다(시안 v2 sendQaItem).
  const imgLoaded = () => {
    const el = list.current
    if (el && bottom.current) el.scrollTop = el.scrollHeight
  }

  const { name } = personText(room.peer)
  // 위쪽 이름과 첫 글 옆 사진을 누르면 상대 프로필 화면으로 간다(v2-1106.md 11-4절). 방 번호를 달고 가서 서버가 버튼과 연결됨을
  // 이 방으로 정한다(community 6-12절). 익명으로 온 요청의 후배와 탈퇴한 상대는 열 사람이 없어 글자와 그림만이다.
  const peer = room.peer && 'id' in room.peer ? room.peer : null
  const openPeer = peer && (() => navigate(`/people/${peer.id}?request_id=${room.id}`))
  const label = `${name} 프로필 보기`
  const topic = (
    <>
      <small>{room.asker ? '문의한 활동' : '문의 들어온 활동'}</small>
      <b>{chatTopic(room)}</b>
    </>
  )
  return (
    <div className="qa-room" ref={roomRef}>
      <header className="bar-top sub qa-bar">
        {wide ? (
          <span />
        ) : (
          <button type="button" className="icon-btn back" aria-label="뒤로" onClick={onBack}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M15 18l-6-6 6-6" />
            </svg>
          </button>
        )}
        <h1>
          {openPeer ? (
            <button type="button" aria-label={label} onClick={openPeer}>
              {name}
            </button>
          ) : (
            name
          )}
        </h1>
        {/* 대기 중·미수락 요청에는 없다(3-11절). */}
        {room.ended || room.status === 'accepted' ? (
          <button type="button" className="icon-btn more" aria-label="더 보기" onClick={() => menu.show()}>
            <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <circle cx="5" cy="12" r="1.8" />
              <circle cx="12" cy="12" r="1.8" />
              <circle cx="19" cy="12" r="1.8" />
            </svg>
          </button>
        ) : (
          <span />
        )}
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
                    {!m.mine &&
                      (!first ? (
                        <span className="qa-gap" />
                      ) : openPeer ? (
                        <button type="button" className="qa-av-btn" aria-label={label} onClick={openPeer}>
                          <Avatar person={room.peer} className="qa-av" />
                        </button>
                      ) : (
                        <Avatar person={room.peer} className="qa-av" />
                      ))}
                    <div className="qa-body">
                      {!m.mine && first && <small className="qa-name">{name}</small>}
                      <div className="qa-bub">
                        {/* 사진은 그림, 링크는 고리 그림과 굵은 도메인·밑줄 주소의 새 탭 링크, 나머지는 글자다(11-2절, 시안 v2 msgHtml).
                            그림 주소는 서버의 /api/ 주소만 앞부분을 붙여 쓴다(person.tsx Avatar와 같다). */}
                        {m.kind === 'image' && m.image_url?.startsWith('/api/') ? (
                          <div className="qa-msg pic">
                            <img className="qa-img" src={import.meta.env.BASE_URL + m.image_url.slice(1)} alt="보낸 사진" onLoad={imgLoaded} />
                          </div>
                        ) : m.kind === 'link' && isWebLink(m.text) ? (
                          <div className="qa-msg">
                            <a className="qa-link" href={m.text} target="_blank" rel="noopener noreferrer">
                              {LINK_IC}
                              <span>
                                <b>{linkHost(m.text)}</b>
                                <small>{m.text}</small>
                              </span>
                            </a>
                          </div>
                        ) : (
                          <div className="qa-msg">{m.text}</div>
                        )}
                        {last && <time dateTime={m.at}>{clock(m.at)}</time>}
                      </div>
                    </div>
                  </div>
                )}
              </Fragment>
            )
          })}
          {room.thanked ? (
            <p className="qa-note">{room.asker ? '도움이 됐다고 인사를 전했어요' : '후배가 도움이 됐다고 인사를 전했어요'}</p>
          ) : (
            canThank && (
              <button type="button" className="qa-thanks" onClick={thank}>
                도움이 됐어요
              </button>
            )
          )}
        </div>
      </div>
      {/* 아래 줄은 위에서부터 먼저 맞는 것 하나다(3-11절 ①~⑥). 닫힌 입력 칸은 쓸 수 없어 입력 칸 모양의 안내 글로 둔다. */}
      {room.ended ? (
        <div className="qa-composer">
          <p className="qa-ask qa-closed">{room.ended === 'withdrawn' ? '상대가 탈퇴했어요' : '상대가 대화방을 나갔어요'}</p>
        </div>
      ) : room.status === 'accepted' ? (
        <div className="qa-composer">
          <input type="file" ref={photoIn} className="sr-only" accept="image/*" tabIndex={-1} aria-hidden="true" onChange={pickPhoto} />
          <form className="qa-ask" onSubmit={send}>
            <button
              type="button"
              ref={plusRef}
              className="qa-plus"
              aria-label="사진·링크 보내기"
              aria-expanded={plus}
              onClick={() => setPlus((o) => !o)}
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" aria-hidden="true">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </button>
            {/* ＋를 누르면 위로 사진·링크 메뉴가 열린다(시안 v2 qa-plus). Tab이 ＋ 다음에 닿게 ＋ 바로 뒤에 두고, 자리는 .qa-composer 기준이다. */}
            {plus && (
              <div className="qa-plus-menu" role="group" aria-label="사진·링크 보내기" ref={plusMenu}>
                <button
                  type="button"
                  className="qa-plus-item"
                  onClick={() => {
                    setPlus(false)
                    photoIn.current?.click()
                  }}
                >
                  {PHOTO_IC}사진
                </button>
                <button
                  type="button"
                  className="qa-plus-item"
                  onClick={() => {
                    setPlus(false)
                    linkSheet.show()
                  }}
                >
                  {LINK_IC}링크
                </button>
              </div>
            )}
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
      ) : !room.asker ? (
        room.status === 'pending' && (
          <div className="qa-composer qa-req">
            <button type="button" className="cta weak" onClick={() => declineSheet.show()}>
              거절
            </button>
            <button type="button" className="cta" onClick={accept}>
              수락
            </button>
          </div>
        )
      ) : (
        <div className="qa-composer">
          {room.status === 'pending' ? (
            <p className="qa-wait">선배가 수락하면 대화가 시작돼요</p>
          ) : (
            <p className="qa-wait">
              선배가 요청을 받지 않았어요
              {room.program && (
                <Link className="text-btn" to={`/programs/${room.program.id}/seniors`}>
                  다른 선배 보기
                </Link>
              )}
            </p>
          )}
        </div>
      )}
      <DeclineDialog onConfirm={decline} />
      {/* 신고·차단·나가기는 메뉴 창을 신고 사유 창·확인 창으로 바꿔 연다. 취소하면 대화방이다. 끝난 대화에는 차단이 없다(DIFF-046). */}
      <Sheet name="chat-menu" title="대화방 메뉴">
        <div className="sheet-menu">
          <button type="button" className="sheet-item" onClick={() => menu.swap(REPORT_SHEET)}>
            신고하기
          </button>
          {!room.ended && (
            <button type="button" className="sheet-item" onClick={() => menu.swap('chat-end', 'block')}>
              차단하기
            </button>
          )}
          <button type="button" className="sheet-item danger" onClick={() => menu.swap('chat-end', 'leave')}>
            대화방 나가기
          </button>
        </div>
        <button type="button" className="cta weak" onClick={menu.close}>
          닫기
        </button>
      </Sheet>
      <ReportSheet onSend={report} />
      <ConfirmDialog name="chat-end" title={end.title} message={end.message} confirmLabel={end.label} danger onConfirm={finish} />
      {/* 링크 보내기 창(시안 v2 qaLink). https://를 빼고 적어도 붙여 주므로 브라우저의 주소 검사는 끈다. */}
      <Sheet name="chat-link" title="링크 보내기">
        <form noValidate onSubmit={sendLink}>
          <div className="field">
            <label htmlFor="qa-link-in">주소</label>
            <input
              id="qa-link-in"
              className="input"
              type="url"
              inputMode="url"
              autoComplete="off"
              autoCapitalize="off"
              spellCheck={false}
              maxLength={500}
              placeholder="예: https://www.kookmin.ac.kr"
              value={link}
              onChange={(e) => setLink(e.target.value)}
            />
          </div>
          <div className="confirm-actions">
            <button type="button" className="cta weak" onClick={linkSheet.close}>
              취소
            </button>
            <button className="cta">보내기</button>
          </div>
        </form>
      </Sheet>
    </div>
  )
}
