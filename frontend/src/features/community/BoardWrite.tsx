import { useEffect, useId, useRef, useState } from 'react'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED } from '../../api/errors.ts'
import { SOCIETIES, type BoardCat } from '../../api/types.ts'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/board.css'
import '../../styles/fields.css' // .field·.chips·.input
import '../../styles/person.css' // .area
import { toastMeError } from '../account/me.ts'
import { ANYONE, CAT_NAME, TABS, TARGET_NAME } from './Board.tsx'

// 졸업생이 쓸 수 있는 종류와 세부(v2-1106 12-2절 표, 시안 v2 BW_SUBS). 첫 칸이 처음 고른 값이다.
const ANY_SOCIETY = '학회 상관없이' // 칸에 보이는 글자이고 서버에는 ANYONE으로 보낸다
type Target = keyof typeof TARGET_NAME
const SUBS: Record<BoardCat, string[]> = {
  event: ['특강', '멘토링', '네트워킹', '기타'],
  job: ['인턴', '알바', '계약직', '정규직'],
  mixer: [ANY_SOCIETY, ...SOCIETIES.filter((s) => s !== '무소속')],
  occasion: ['결혼', '부고'],
  meetup: ['학회', '학번', '취미'],
}
// 제목·내용 칸의 보기 글(시안 v2 boardWrite ph)
const HINTS: Record<BoardCat, [string, string]> = {
  event: ['예: ITIS 현직자 특강', '무엇을 하는지, 신청 방법을 적어 주세요'],
  job: ['예: [회사] 서비스 기획 인턴 1명', '하는 일, 근무 조건, 문의 방법을 적어 주세요'],
  mixer: ['예: ITIS 선후배 저녁 모임', '어떤 자리인지, 무엇을 하는지 적어 주세요'],
  occasion: ['예: ○○(15학번) 결혼합니다', '전하고 싶은 내용을 적어 주세요'],
  meetup: ['예: 15학번 송년 모임', '전하고 싶은 내용을 적어 주세요'],
}

type Args = { cat: BoardCat }
const isNews = (cat: BoardCat) => TABS.news.cats.includes(cat)

// Board의 '＋ 글쓰기'가 연다. 알약을 하나만 켰으면 그 종류, 아니면 Konnect Board는 행사, Notice는 경조사로 시작한다(v2).
export const useBoardWrite = () => useSheet<Args>('board-write').show

// 글쓰기 창(시안 v2 boardWrite). 올리면 창을 닫고 onPosted로 보던 게시판을 다시 받게 한다. 칸은 창 안에만 있어 열 때마다 비어 있다.
// Notice의 사진 칸(v2 '사진 (선택)')은 명세·서버에 칸이 없어 아직 없다.
export function BoardWrite({ meId, onPosted }: { meId: number; onPosted: () => void }) {
  const { args, close } = useSheet<Args>('board-write')
  return (
    <Sheet name="board-write" title={args && isNews(args.cat) ? '소식 올리기' : 'Konnect Board에 올리기'}>
      {args && <Form start={args.cat} meId={meId} close={close} onPosted={onPosted} />}
    </Sheet>
  )
}

type ChipsProps<T extends string> = { label: string; opts: Record<T, string>; value: T; locked: boolean; onPick: (v: T) => void }

function Chips<T extends string>({ label, opts, value, locked, onPick }: ChipsProps<T>) {
  const id = useId()
  return (
    <div className="field">
      <span className="label" id={id}>
        {label}
      </span>
      <div className="chips" role="group" aria-labelledby={id}>
        {(Object.keys(opts) as T[]).map((v) => (
          <button key={v} type="button" className="chip" aria-pressed={value === v} aria-disabled={locked} onClick={() => !locked && onPick(v)}>
            {opts[v]}
          </button>
        ))}
      </div>
    </div>
  )
}

const names = (list: string[]) => Object.fromEntries(list.map((s) => [s, s]))

function Form({ start, meId, close, onPosted }: { start: BoardCat; meId: number; close: () => void; onPosted: () => void }) {
  const [cat, setCat] = useState(start)
  const [sub, setSub] = useState(SUBS[start][0])
  const [target, setTarget] = useState<Target>('anyone')
  const [title, setTitle] = useState('')
  const [schedule, setSchedule] = useState('')
  const [body, setBody] = useState('')
  // 올리는 동안은 다시 보내지 않고 칸도 바꾸지 못한다(올리면 창과 함께 사라진다). 누른 버튼이 초점을 잃지 않게 disabled 대신 aria-disabled다.
  const [busy, setBusy] = useState(false)
  // 이 칸이 아직 붙어 있는지. 올리는 중에 창을 닫고 다시 열었으면 앞 글이 올라가도 새 창을 닫지 않는다.
  const alive = useRef(false)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])
  const titleId = useId()
  const whenId = useId()
  const job = cat === 'job'
  const hasTarget = job || cat === 'event'
  const kinds = Object.fromEntries(TABS[isNews(start) ? 'news' : 'konnect'].cats.map((c) => [c, CAT_NAME[c]])) as Record<BoardCat, string>

  async function post() {
    if (busy) return
    // 서버는 앞뒤 공백을 빼고 1자 이상인지 본다(S63).
    if (!title.trim() || !body.trim()) return toast('제목과 내용을 적어 주세요')
    setBusy(true)
    try {
      const sent = sub === ANY_SOCIETY ? ANYONE : sub
      await api('POST', '/board', { query: { me_id: meId }, body: { cat, sub: sent, ...(hasTarget && { target }), title, schedule, body } })
    } catch (e) {
      setBusy(false)
      // 409 account_changed는 다른 탭에서 계정이 바뀐 것이다. 422는 칸 검사(3-4절), 그 밖은 저장 실패 공통 문구다.
      return toastMeError(e, e instanceof ApiError && e.status === 422 ? '입력한 값을 확인해 주세요' : SAVE_FAILED)
    }
    if (alive.current) close()
    onPosted()
    toast('글을 올렸어요')
  }

  return (
    <>
      <Chips
        label="종류"
        opts={kinds}
        value={cat}
        locked={busy}
        onPick={(c) => {
          setCat(c)
          setSub(SUBS[c][0])
        }}
      />
      <Chips label={job ? '고용 형태' : cat === 'mixer' ? '학회 (참여 조건)' : '세부'} opts={names(SUBS[cat])} value={sub} locked={busy} onPick={setSub} />
      {hasTarget && <Chips label="대상" opts={TARGET_NAME} value={target} locked={busy} onPick={setTarget} />}
      <div className="field">
        <label htmlFor={titleId}>제목</label>
        <input
          id={titleId}
          className="input bw-in"
          maxLength={40}
          readOnly={busy}
          placeholder={HINTS[cat][0]}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={whenId}>{job ? '마감' : '일시·장소'}</label>
        <input
          id={whenId}
          className="input bw-in"
          maxLength={40}
          readOnly={busy}
          placeholder={job ? '예: 11/15(토) 마감' : '예: 12/13(토) 19:00 · 정릉'}
          value={schedule}
          onChange={(e) => setSchedule(e.target.value)}
        />
      </div>
      <textarea
        className="area"
        rows={4}
        maxLength={1000}
        readOnly={busy}
        aria-label="내용"
        placeholder={HINTS[cat][1]}
        value={body}
        onChange={(e) => setBody(e.target.value)}
      />
      <div className="confirm-actions">
        <button type="button" className="cta weak" onClick={close}>
          취소
        </button>
        <button type="button" className="cta" aria-disabled={busy} onClick={post}>
          올리기
        </button>
      </div>
    </>
  )
}
