import { useRef, useState } from 'react'
import { api } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { BoardPost, Participant, Participants } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import '../../styles/board.css'
import '../../styles/card.css' // .search
import { reactAct, SEARCH } from './Board.tsx'

// 창에 넘기는 값. 기록 상태에 남으므로 JSON 값만 둔다. 이름은 서버가 가려서 준다(12-3절).
type Args = { who: string; items: Participant[] }

// 창 제목(시안 v2 PEOPLE_TITLE). 'N명이 ○○'의 끝말로 고른다.
const TITLE: Record<string, string> = { 참여해요: '참여자', 찜했어요: '찜한 사람', 축하해요: '축하한 사람', 위로해요: '위로한 사람' }

// 글 상세의 얼굴·수 줄이 연다. 명단을 받은 뒤 창을 열고, 받지 못하면 공통 토스트다.
export function usePeople() {
  const { show } = useSheet<Args>('board-people')
  const asking = useRef(false)
  return async (p: BoardPost) => {
    if (asking.current) return
    asking.current = true
    try {
      const { items } = await api<Participants>('GET', `/board/${p.id}/people`)
      show({ who: TITLE[reactAct(p)[2]], items })
    } catch (e) {
      toastApiError(e)
    } finally {
      asking.current = false
    }
  }
}

// 참여자 명단 창(시안 v2 boardPeople). 사람 프로필로 가는 길은 없다(12-3절).
export function BoardPeople() {
  const { args, close } = useSheet<Args>('board-people')
  return (
    <Sheet name="board-people" title={`${args?.who} ${args?.items.length}명`}>
      {args && <List who={args.who} items={args.items} close={close} />}
    </Sheet>
  )
}

// 검색칸은 창 안에만 있어 열 때마다 비어 있다. 찾기는 받은 목록에서 한다(시안 v2 bpListHtml).
function List({ who, items, close }: Args & { close: () => void }) {
  const [query, setQuery] = useState('')
  const q = query.trim()
  const rows = items.map((p) => ({
    name: p.me ? `${p.name} (나)` : p.name,
    info: `${p.adm_year === null ? '' : `${String(p.adm_year).slice(2)}학번 `}${p.role === 'alumni' ? '졸업' : '재학'}`,
    society: p.society ?? '무소속',
  }))
  const shown = rows.filter((r) => [r.name, r.info, r.society].some((s) => s.toLowerCase().includes(q.toLowerCase())))
  return (
    <>
      <div className="search">
        <label>
          {SEARCH}
          <input
            type="search"
            aria-label={`${who} 검색`}
            placeholder="이름, 학번, 학회로 검색"
            autoComplete="off"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
      </div>
      <ul className="bp-list">
        {shown.map((r, i) => (
          <li key={i} className="bp-row">
            <i className="xp-av" aria-hidden="true">
              {r.name[0]}
            </i>
            <span>
              <b>{r.name}</b>
              <small>{`${r.info} · ${r.society}`}</small>
            </span>
          </li>
        ))}
        {!shown.length && q && <li className="bd-empty">{`'${q}'에 맞는 사람이 없어요`}</li>}
      </ul>
      <button type="button" className="cta weak" onClick={close}>
        닫기
      </button>
    </>
  )
}
