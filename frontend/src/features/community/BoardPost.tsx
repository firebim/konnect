import { Fragment, useEffect, useEffectEvent, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useNavigate } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED } from '../../api/errors.ts'
import type { BoardPost, Me } from '../../api/types.ts'
import { ConfirmDialog } from '../../components/ConfirmDialog.tsx'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import { daysLeft } from '../../lib/date.ts'
import { useGoBack } from '../../lib/history.ts'
import '../../styles/board.css'
import '../../styles/chat.css' // .sheet-menu·.sheet-item(메뉴 창)
import '../../styles/detail.css'
import { CHEV } from '../account/fields/common.tsx'
import { toastMeError } from '../account/me.ts'
import { forgetSaved, IC, useSavedPosts } from '../programs/BoardPicks.tsx'
import { KakaoShare } from '../shell/KakaoShare.tsx'
import { firstTabPath } from '../shell/entry.ts'
import { useRefreshScreen } from '../shell/nav.ts'
import { ANYONE, CAT_NAME, postAgo, postWho, reactAct, reactIcon, saveReaction, socLocked, TARGET_NAME, toastReactError, tone, watching } from './Board.tsx'
import { BoardPeople, usePeople } from './BoardPeople.tsx'
import { BoardWrite } from './BoardWrite.tsx'
import { JobRequestSheet, useJobRequest, type Sent } from './JobRequestSheet.tsx'

// 글 하나를 받는다(v2-1106 4절). 숫자가 아닌 번호는 부르지 않고 404와 같게 던져 찾을 수 없는 화면이 된다(공지 상세와 같다).
export function loadBoardPost(id: string) {
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'post_not_found', null)
  return api<BoardPost>('GET', `/board/${id}`)
}

// 위쪽 줄 제목(시안 v2 post): 그 글이 있는 게시판이다.
export const boardTitle = (p?: BoardPost) => p && (p.cat === 'occasion' || p.cat === 'meetup' ? 'Notice' : 'Konnect Board')

// 시안 v2 I.more
const MORE = (
  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <circle cx="5" cy="12" r="1.8" />
    <circle cx="12" cy="12" r="1.8" />
    <circle cx="19" cy="12" r="1.8" />
  </svg>
)

// 보낸 채용 문의의 상태 글(시안 v2 STATUS_LABEL). 수락이면 '대화하기'다.
const STATUS = { pending: '수락 대기 중', declined: '미수락' }

// Board 글 상세(시안 v2 post): 종류·세부·D-day → 제목 → 올린 사람 → 얼굴·반응 수 → 정보 → 내용 → 반응 버튼(대상이 아니면 없다)과,
// 채용은 '문의하기'(채용 문의 창, 보낸 뒤에는 요청 상태), 그 밖은 '카카오톡으로 공유'.
export function BoardPostPage({ data, me }: { data: BoardPost; me: Me }) {
  const navigate = useNavigate()
  // 같은 주소는 다시 받기로만 loader를 다시 부른다(shell 4-4절 shouldReload).
  const refresh = useRefreshScreen()
  const jobRequest = useJobRequest()
  const people = usePeople()
  const [p, setP] = useState(data)
  // 다시 받기로 새 값이 오면 그 값으로 바꾼다(렌더 중에 맞추는 방식, 목록과 같다).
  const [from, setFrom] = useState(data)
  if (from !== data) {
    setFrom(data)
    setP(data)
  }
  // 화면이 붙을 때의 계정 번호와 저장 중 표시(목록과 같다).
  const [meId] = useState(me.id)
  // 저장은 이 기기에만 두는 지금 계정의 것이라 서버에 보내는 meId가 아니라 지금 번호를 쓴다.
  const { saved, toggle } = useSavedPosts(me.id)
  const saving = useRef(false)
  // 내 글 메뉴·글 고치기·글 지우기(v2-1106 13절). 지웠거나 고치는 사이 지워졌으면(gone) 두 창의 기록이 빠진 뒤 이전 화면으로 간다(리뷰 삭제와 같다).
  const menu = useSheet('board-menu')
  const editSheet = useSheet('board-write')
  const delSheet = useSheet('board-delete')
  const goBack = useGoBack()
  const [gone, setGone] = useState(false)
  const back = useEffectEvent(() => void goBack(firstTabPath(me.role)))
  useEffect(() => {
    if (gone && !editSheet.open && !delSheet.open) back()
  }, [gone, editSheet.open, delSheet.open])
  // 지운 글의 번호는 이 기기의 책갈피에서도 뺀다. 이미 없는 글(404)은 지운 것과 같아 토스트 없이 돌아간다.
  const remove = async () => {
    try {
      await api('DELETE', `/board/${p.id}`, { query: { me_id: meId } })
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return setGone(true)
      toastMeError(e, SAVE_FAILED)
      throw e
    }
    forgetSaved(me.id, p.id)
    toast('글을 지웠어요')
    setGone(true)
  }
  // 마지막으로 받은 값. 저장하는 동안 다시 받았으면 앞 요청의 결과는 새 값을 덮어쓰지 않는다.
  const latest = useRef(data)
  useEffect(() => {
    latest.current = data
  }, [data])

  // 화면을 먼저 바꾸고 저장하며, 받은 수로 맞춘다. 취소했으면 v2 취소 안내를 띄운다.
  // 저장하지 못하면 되돌리고 토스트다(toastReactError, 목록과 같다).
  async function react() {
    if (saving.current) return
    saving.current = true
    const was = p
    const started = data
    const same = () => latest.current === started
    const next = { ...p, reactions: p.reactions + (p.reacted ? -1 : 1), reacted: !p.reacted }
    flushSync(() => setP(next))
    // 학회를 옮긴 사람이 취소하면 버튼이 막혀 초점이 사라지므로 옆 공유 버튼으로 옮긴다(1차 리뷰).
    if (socLocked(next, me)) document.querySelector<HTMLElement>('.foot-row .cta:not(:disabled)')?.focus()
    try {
      const r = await saveReaction(was, meId)
      if (same()) setP((now) => ({ ...now, ...r }))
      if (was.reacted) toast(reactAct(was)[4])
    } catch (e) {
      if (same()) setP((now) => ({ ...now, reactions: was.reactions, reacted: was.reacted }))
      toastReactError(e, was)
    } finally {
      saving.current = false
    }
  }

  // 채용 문의를 보내기 시작할 때의 값. 보내는 동안 다시 받았거나 다른 글이 되었으면 늦게 온 응답은 새 값을 덮어쓰지 않는다(반응과 같다).
  // 같은 글을 다시 받았으면 그 값에는 이 요청이 없을 수 있어 한 번 더 받아 서버의 요청 상태로 그린다.
  const sendRequest = (post: number) => {
    const started = latest.current
    return (sent: Sent) => {
      if (latest.current === started && started.id === post) setP((now) => ({ ...now, request: sent }))
      else if (latest.current.id === post) void refresh()
    }
  }

  const job = p.cat === 'job'
  const left = p.due === null ? -1 : daysLeft(p.due)
  const info = [
    [job ? '마감' : '일시·장소', p.schedule],
    ...(job ? [['고용 형태', p.sub], ['대상', p.target && TARGET_NAME[p.target]]] : []),
    ...(p.cat === 'mixer' ? [['참여 조건', p.sub === ANYONE ? ANYONE : `${p.sub} 회원`]] : []),
    [p.cat === 'event' ? '주최' : '올린 사람', postWho(p)],
    ['올린 날', postAgo(p)],
  ].filter(([, v]) => v)
  const act = reactAct(p)
  const watcher = watching(p, me)
  // 제목 아래 반응한 사람 얼굴(v2-1106 10-3): 서버는 누가 눌렀는지 주지 않아 min(3, 반응 수)개를 그리고,
  // 내가 눌렀으면 맨 앞이 내 이름 첫 글자, 나머지는 글자 없는 동그라미다.
  const faces = [...(p.reacted ? [me.name?.[0] ?? ''] : []), '', '', ''].slice(0, Math.min(3, p.reactions))
  const facesLine = (
    <>
      <span className="xp-avs" aria-hidden="true">
        {faces.map((c, i) => (
          <i key={i} className="xp-av">
            {c}
          </i>
        ))}
      </span>
      {`${watcher ? '후배 ' : ''}${p.reactions}명이 ${act[2]}`}
    </>
  )
  // 채용(구직 의사)과 경조사('누가 안 했나' 부담)는 민감해서 올린 사람만 명단을 연다(시안 v2 boardPeople, 12-3절).
  const canList = (p.mine || !['job', 'occasion'].includes(p.cat)) && p.reactions > 0
  const r = p.request
  const ask = !r ? (
    <button type="button" className="cta" onClick={() => jobRequest(p)}>
      문의하기
    </button>
  ) : r.status === 'accepted' ? (
    <button type="button" className="cta" onClick={() => navigate(`/chat/${r.id}`)}>
      대화하기
    </button>
  ) : (
    <button type="button" className="cta" disabled>
      {STATUS[r.status]}
    </button>
  )
  return (
    <main className="detail bd-detail">
      <div className="detail-top">
        <div className="dt-head">
          <span className="dt-meta">
            <span className={`bd-cat bd-${tone(p)}`}>{`${CAT_NAME[p.cat]} · ${p.sub}`}</span>
          </span>
          {/* 지난 행사도 상세는 열린다(3-4절). 그때는 D-day를 두지 않는다 */}
          {left >= 0 && <span className="row-dday big">{`D-${left}`}</span>}
          {/* 재학생 ★관심 탭 '저장한 Board 글'에 모인다. 졸업생 ★관심은 반응한 글이라 모아 볼 곳이 없어 두지 않는다 */}
          {me.role === 'student' && (
            <button
              type="button"
              className="bd-save"
              aria-pressed={saved.includes(p.id)}
              aria-label={`${p.title} ${saved.includes(p.id) ? '저장 취소' : '저장'}`}
              onClick={() => toggle(p.id)}
            >
              {IC.save}
            </button>
          )}
          {p.mine && (
            <button type="button" className="icon-btn bd-more" aria-label="내 글 메뉴" onClick={() => menu.show()}>
              {MORE}
            </button>
          )}
        </div>
        <h1 className="title">{p.title}</h1>
        <p className="label">{postWho(p)}</p>
        {canList ? (
          <button type="button" className="bd-people bd-people-btn" onClick={() => void people(p)}>
            {facesLine}
            {CHEV}
          </button>
        ) : (
          <p className="bd-people">{facesLine}</p>
        )}
      </div>
      <hr className="band" />
      <section className="section">
        <h2>정보</h2>
        <dl className="kv">
          {info.map(([k, v]) => (
            <Fragment key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </Fragment>
          ))}
        </dl>
      </section>
      <hr className="band" />
      <section className="section">
        <h2>내용</h2>
        <p className="bd-full">{p.body}</p>
      </section>
      <div className="foot foot-row">
        {/* 대상이 아닌 졸업생(10-2)에게는 반응 버튼이 없다 */}
        {!watcher &&
          (socLocked(p, me) ? (
            <button type="button" className="cta weak" disabled>
              {`${p.sub} 회원만 참여할 수 있어요`}
            </button>
          ) : (
            <button type="button" className="cta weak save-btn bd-react-big" aria-pressed={p.reacted} onClick={react}>
              {reactIcon(p)}
              {p.reacted ? `${p.reactions}${act[3]}` : act[0]}
            </button>
          ))}
        {job ? ask : <KakaoShare cta />}
      </div>
      {job && <JobRequestSheet meId={meId} onSend={sendRequest} onStale={() => void refresh()} />}
      <BoardPeople />
      <Sheet name="board-menu" title="내 글 메뉴">
        <div className="sheet-menu">
          <button
            type="button"
            className="sheet-item"
            onClick={() => menu.swap('board-write', { cat: p.cat, edit: { id: p.id, cat: p.cat, sub: p.sub, target: p.target, title: p.title, schedule: p.schedule, body: p.body } })}
          >
            고치기
          </button>
          <button type="button" className="sheet-item danger" onClick={() => menu.swap('board-delete')}>
            지우기
          </button>
        </div>
        <button type="button" className="cta weak" onClick={menu.close}>
          닫기
        </button>
      </Sheet>
      <BoardWrite meId={meId} onEdited={(r) => setP((now) => ({ ...now, title: r.title, schedule: r.schedule, body: r.body }))} onGone={() => setGone(true)} />
      <ConfirmDialog
        name="board-delete"
        title="글을 지울까요?"
        message="지운 글은 되돌릴 수 없어요. 참여·찜을 누른 사람들의 표시도 함께 사라지고, 이 글로 이미 보낸 대화 요청은 그대로 남아요"
        confirmLabel="지우기"
        danger
        onConfirm={remove}
      />
    </main>
  )
}
