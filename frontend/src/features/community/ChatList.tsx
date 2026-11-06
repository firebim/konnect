import { useEffect, useState, type KeyboardEvent, type ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { ChatData, ChatRow, Me } from '../../api/types.ts'
import { CATEGORIES } from '../../lib/category.ts'
import { chatTime } from '../../lib/date.ts'
import '../../styles/chat.css'
import { Avatar, personText } from './person.tsx'

// 채팅 주소의 받기 함수(community 8-2절). 주소 표가 guard로 감싸 붙이고, 목록이 열려 있는 동안 다시 부른다.
export const loadChat = () => api<ChatData>('GET', '/chat')

// 주기적으로 묻기. 사용자가 수천 명이 되면 SSE나 WebSocket으로 바꾼다(community 4-11절).
const EVERY = 10_000

// 앱이 보이는 동안 10초마다 다시 묻고, 보이지 않으면 묻지 않으며, 다시 보이면 바로 묻는다(4-11절).
// 받은 값은 그때의 처음 데이터와 함께 두어, 다시 받기로 처음 데이터가 바뀌면 그것을 쓴다.
// 받지 못하면(ApiError) 토스트 없이 가진 값을 둔다. 로그인이 풀렸으면 다음 화면 이동의 loader가 로그인으로 보낸다.
// refresh가 바뀌면 다음 묻기를 기다리지 않고 바로 묻는다(나란히 놓인 대화방에서 요청을 수락했을 때).
function useLatest(data: ChatData, refresh: number) {
  const [got, setGot] = useState<{ base: ChatData; value: ChatData }>()
  useEffect(() => {
    let last = 0
    const ask = () => {
      if (document.hidden) return
      // 늦게 끝난 앞 요청이 뒤 요청의 값을 덮지 않게 마지막에 보낸 것만 쓴다.
      const mine = ++last
      loadChat().then(
        (value) => mine === last && setGot({ base: data, value }),
        // 코드 실수는 감추지 않고 처리되지 않은 오류로 남긴다(shell Frame의 점 묻기와 같다).
        (e: unknown) => {
          if (!(e instanceof ApiError)) throw e
        },
      )
    }
    if (refresh) ask()
    const timer = setInterval(ask, EVERY)
    document.addEventListener('visibilitychange', ask)
    return () => {
      last++ // 끝나지 않은 요청의 값은 버린다
      clearInterval(timer)
      document.removeEventListener('visibilitychange', ask)
    }
  }, [data, refresh])
  return got?.base === data ? got.value : data
}

type Tab = 'all' | 'unread' | 'req'
const TABS: Tab[] = ['all', 'unread', 'req']

// 대화 주제(시안 v2 topicOf): Board 채용 글로 보낸 요청이면 '채용 · {제목}', 프로그램이면 그 제목, 아니면 기타 질문이다.
export const chatTopic = (r: Pick<ChatRow, 'program' | 'board_post'>) =>
  r.board_post ? `채용 · ${r.board_post.title}` : (r.program?.title ?? '기타 질문')

// 줄 하나(3-10절 모양). 숨긴 글은 내 글이어도 '나: '를 붙이지 않는다. 사진은 익명·탈퇴면 기본 사람 아이콘이다(person.tsx).
// 나란히 놓인 목록(shell 3-6절)에서는 지금 연 대화방의 줄을 알린다(current).
function Row({ row, meta, current, onOpen }: { row: ChatRow; meta: ReactNode; current: boolean; onOpen: (id: number) => void }) {
  const cat = CATEGORIES.find((c) => c.key === row.program?.category)?.key
  // 마지막 글이 사진이면 '사진', 링크면 '링크'다(v2-1106 11-2절, 시안 v2 msgPreview).
  const last = row.last_kind === 'image' ? '사진' : row.last_kind === 'link' ? '링크' : row.last.text
  const text = row.last.hidden ? '운영팀이 숨긴 메시지예요' : `${row.last.mine ? '나: ' : ''}${last}`
  return (
    <button type="button" className="ch-row" aria-current={current ? 'true' : undefined} onClick={() => onOpen(row.id)}>
      <Avatar person={row.peer} className="ch-av" />
      <span className="ch-main">
        <span className="ch-who">
          <b className="ch-name">{personText(row.peer).name}</b>
          <span className={`ch-topic ${cat ? `cat-${cat}` : 'plain'}`}>{chatTopic(row)}</span>
        </span>
        <span className={row.unread > 0 ? 'ch-last unread' : 'ch-last'}>{text}</span>
      </span>
      <span className="ch-meta">{meta}</span>
    </button>
  )
}

// 서버가 `last.at`(마지막 글, 수락 뒤 글이 없으면 수락 시각)이 최근인 순으로 준 두 목록을 그 순서를 지켜 하나로 합친다(같은 시각이면 a가 먼저).
function mergeByNew(a: ChatRow[], b: ChatRow[]) {
  const out: ChatRow[] = []
  for (let i = 0, j = 0; i < a.length || j < b.length; )
    out.push(j >= b.length || (i < a.length && Date.parse(a[i].last.at) >= Date.parse(b[j].last.at)) ? a[i++] : b[j++])
  return out
}

const time = (row: ChatRow) => <time dateTime={row.last.at}>{chatTime(row.last.at)}</time>

const empty = (...lines: string[]) => (
  <div className="ch-empty">
    {lines.map((l) => (
      <p key={l}>{l}</p>
    ))}
  </div>
)

// 채팅 목록(community 3-10절, shell 3-6절). 탭은 주소의 물음 칸(전체는 없음, ?tab=unread, ?tab=req)이라 대화방에서
// 뒤로 오면 그 탭이다. 탭만 바뀌면 shell이 다시 받지 않는다(shell 4-4절 규칙 3). 줄을 누르면 스스로 옮기지 않고
// shell이 넘긴 onOpenRoom을 부른다(community 8-2절). roomId는 나란히 놓였을 때 지금 연 대화방이다.
export function ChatList({
  data,
  me,
  roomId = null,
  refresh = 0,
  onOpenRoom,
}: {
  data: ChatData
  me: Me
  roomId?: number | null
  refresh?: number
  onOpenRoom: (id: number) => void
}) {
  const latest = useLatest(data, refresh)
  // 나란히 놓인 대화방은 열려 있는 동안 받은 글을 바로 읽는다(3-11절). 함께 받은 목록이나 다음 묻기 전의 목록에 남은
  // 그 방의 안 읽은 수는 옛 값이라 두지 않는다.
  const read = (r: ChatRow) => (r.id === roomId ? { ...r, unread: 0 } : r)
  const rooms = latest.rooms.map(read)
  const received = latest.received.map(read)
  const { sent } = latest
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((t) => t !== 'all' && t === params.get('tab')) ?? 'all'
  // 탭을 바꿔도 기록을 쌓지 않고 스크롤도 그대로다.
  const pick = (t: Tab) =>
    setParams(
      (p) => {
        if (t === 'all') p.delete('tab')
        else p.set('tab', t)
        return p
      },
      { replace: true, preventScrollReset: true },
    )
  // 고른 탭만 Tab 키로 오고 왼쪽·오른쪽 화살표로 옆 탭을 고른다(WAI-ARIA 탭, 홈 탭과 같다).
  const move = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    const i = (TABS.indexOf(tab) + step + TABS.length) % TABS.length
    pick(TABS[i])
    ;(e.currentTarget.children[i] as HTMLElement).focus()
  }
  // 요청 수는 요청 탭의 줄 수다(3-18절의 대화 요청 수와 같다).
  const requests = received.length + sent.length
  const names: Record<Tab, string> = { all: '전체', unread: '안읽음', req: requests ? `요청 ${requests}` : '요청' }
  const conv = (row: ChatRow) => (
    <Row
      key={row.id}
      row={row}
      current={row.id === roomId}
      onOpen={onOpenRoom}
      meta={
        <>
          {time(row)}
          {row.unread > 0 && (
            <i className="ch-unread" role="img" aria-label={`안 읽은 글 ${row.unread}개`}>
              {row.unread}
            </i>
          )}
        </>
      }
    />
  )
  let body: ReactNode
  if (tab === 'req')
    body = requests ? (
      <>
        {received.length > 0 && <h2 className="rq-h">받은 요청</h2>}
        {received.map((row) => (
          <Row key={row.id} row={row} current={row.id === roomId} onOpen={onOpenRoom} meta={time(row)} />
        ))}
        {sent.length > 0 && <h2 className="rq-h">보낸 요청</h2>}
        {sent.map((row) => (
          <Row
            key={row.id}
            row={row}
            current={row.id === roomId}
            onOpen={onOpenRoom}
            meta={row.status === 'declined' ? '미수락' : '대기 중'}
          />
        ))}
      </>
    ) : (
      empty('기다리는 요청이 없어요')
    )
  else {
    // 나란히 놓인 지금 방은 다 읽었어도 안읽음 탭에 남긴다. 누른 줄이 사라지면 초점과 자리를 잃는다.
    // 전체 탭에는 받은 요청도 최근인 순으로 섞어 보인다. 요청 탭에도 그대로 있다.
    const list = tab === 'unread' ? rooms.filter((r) => r.unread > 0 || r.id === roomId) : mergeByNew(rooms, received)
    body = list.length
      ? list.map(conv)
      : tab === 'unread'
        ? empty('안 읽은 글이 없어요')
        : empty(
            '아직 대화가 없어요',
            me.role === 'alumni' ? '후배가 질문을 보내면 여기에 모여요' : '프로그램 상세에서 선배에게 질문을 보내 보세요',
          )
  }
  return (
    <>
      <div className="ch-tabs" role="tablist" onKeyDown={move}>
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            id={`chat-tab-${t}`}
            aria-selected={tab === t}
            aria-controls="chat-list"
            tabIndex={tab === t ? 0 : -1}
            onClick={() => pick(t)}
          >
            {names[t]}
          </button>
        ))}
      </div>
      <div id="chat-list" role="tabpanel" aria-labelledby={`chat-tab-${tab}`}>
        {body}
      </div>
    </>
  )
}
