import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { Activities, PickList } from '../../api/types.ts'
import { LoadError, Loading } from '../../components/Loading.tsx'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { CATEGORIES } from '../../lib/category.ts'
import { useDragScroll } from '../../lib/dragScroll.ts'
import { toastMeError } from '../account/me.ts'
import '../../styles/card.css'
import '../../styles/fields.css'
import '../../styles/activities.css'

const NAME = 'activities'

// 그림은 시안의 것이다(konnect_ui.html:1955-1956).
const SEARCH = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <circle cx="11" cy="11" r="7" />
    <path d="M20 20l-3.5-3.5" />
  </svg>
)
const CHECK = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
    <path d="M5 12l5 5L20 7" />
  </svg>
)

type Chosen = { id: number; title: string }
// start는 열 때 받은 직접 고른 것, picked는 지금 고른 것이다.
type Edit = { start: number[]; picked: Chosen[] }

export function useActivitiesSheet() {
  const { show } = useSheet(NAME)
  return () => show()
}

// 참여한 활동 추가 창(community 3-14절, 시안 konnect_ui.html:3017, 2520-2537). 경험 나누기의 '참여했던 활동 추가하기'가 연다.
// intl은 유학생 재학생인지다(한국어·문화 칩, programs 4-2절). 저장은 닫을 때(완료·바깥·Esc) 바뀐 때만 한 번 하고, 성공하면 onSaved를 부른다.
// meId는 화면이 아는 내 계정 번호이고, 창을 연 때의 값을 요청에 me_id로 싣는다(6-10절). 실패하면 토스트만 띄운다.
// 다시 열 때 서버에서 새로 받으므로 저장 전 상태로 돌아간다.
export function ActivitiesSheet({ intl, meId, onSaved }: { intl: boolean; meId: number; onSaved: () => void }) {
  const { open, close } = useSheet(NAME)
  const noteId = useId()
  // undefined는 받는 중, null은 실패. 받기 전이나 받지 못했으면 닫아도 저장하지 않는다(고른 것을 모르고 덮어쓰지 않게).
  // 닫힌 뒤에도 저장(onClose)이 읽도록 열 때만 비운다.
  const [edit, setEdit] = useState<Edit | null>()
  const [tries, setTries] = useState(0)
  const [wasOpen, setWasOpen] = useState(open)
  // 창을 연 때의 계정 번호. 그 사이 내 정보를 다시 받아 화면의 계정이 바뀌어도, 열 때 받은 목록을 새 번호로 보내 덮지 않는다(6-10절).
  const [openedAs, setOpenedAs] = useState(meId)
  if (open !== wasOpen) {
    setWasOpen(open)
    if (open) {
      setEdit(undefined)
      setOpenedAs(meId)
    }
  }
  useEffect(() => {
    if (!open) return
    let live = true
    api<Activities>('GET', '/me/activities').then(
      (v) => {
        if (!live) return
        // 리뷰·질문으로만 들어온 활동(auto)은 고른 칩에 보이지 않고 뺄 수 없다.
        const picked = v.items.filter((i) => i.picked).map(({ program: { id, title } }) => ({ id, title }))
        setEdit({ start: picked.map((p) => p.id), picked })
      },
      (e: unknown) => {
        if (!(e instanceof ApiError)) throw e
        if (e.status === 401 && e.code === 'not_logged_in') toastApiError(e)
        else if (live) setEdit(null)
      },
    )
    return () => {
      live = false
    }
  }, [open, tries])

  async function save() {
    if (!edit) return
    const ids = edit.picked.map((p) => p.id)
    // 골랐다 다시 빼면 같은 것이다. 고른 순서는 견주지 않는다.
    if (ids.length === edit.start.length && ids.every((id) => edit.start.includes(id))) return
    try {
      await api('PUT', '/me/activities', { body: { me_id: openedAs, program_ids: ids } })
    } catch (e) {
      // 보이지 않게 된 프로그램(404 program_not_found)도 공통 토스트다(6-1절). 409 account_changed는 toastMeError의 토스트다.
      return toastMeError(e, SAVE_FAILED)
    }
    onSaved()
  }

  return (
    <Sheet name={NAME} title="참여했던 활동" describedBy={noteId} onClose={save}>
      <p className="label" id={noteId}>
        고른 활동에서 후배가 리뷰를 보고 질문을 보낼 수 있어요. 리뷰를 쓰거나 질문을 받은 활동은 저절로 들어가요
      </p>
      {edit === undefined && <Loading />}
      {edit === null && (
        <LoadError
          onRetry={() => {
            setEdit(undefined)
            setTries((t) => t + 1)
          }}
        />
      )}
      {edit && <Picker intl={intl} picked={edit.picked} onChange={(picked) => setEdit((e) => e && { ...e, picked })} />}
      <div className="past-foot">
        <button type="button" className="cta" onClick={close}>
          완료
        </button>
      </div>
    </Sheet>
  )
}

function Picker({ intl, picked, onChange }: { intl: boolean; picked: Chosen[]; onChange: (picked: Chosen[]) => void }) {
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  const [category, setCategory] = useState<string | null>(null)
  // undefined는 받는 중, null은 실패. 새로 묻는 동안은 앞 목록을 그대로 둔다.
  const [list, setList] = useState<PickList['items'] | null>()
  const [tries, setTries] = useState(0)
  const chipsId = useId()
  const search = useRef<HTMLInputElement>(null)
  const chips = useRef<HTMLDivElement>(null)
  const catRow = useRef<HTMLDivElement>(null)
  useDragScroll(catRow) // PC 마우스로 끌어 넘긴다
  // 뺀 칩의 자리. 누른 칩이 사라지므로 초점을 그 자리의 다음 칩으로, 남은 칩이 없으면 검색 칸으로 옮긴다.
  const dropped = useRef<number | null>(null)
  useLayoutEffect(() => {
    const at = dropped.current
    if (at === null) return
    dropped.current = null
    const left = chips.current?.querySelectorAll('button')
    ;(left?.[Math.min(at, left.length - 1)] ?? search.current)?.focus()
  })

  // 0.3초 동안 더 치지 않으면 묻는다(3-14절). 앞뒤 빈칸만 바뀌면 q가 같아 다시 묻지 않는다.
  useEffect(() => {
    const timer = setTimeout(() => setQ(text.trim()), 300)
    return () => clearTimeout(timer)
  }, [text])
  // 늦게 온 옛 검색어·카테고리의 답은 버린다.
  useEffect(() => {
    let live = true
    api<PickList>('GET', '/programs/pick', { query: { q: q || undefined, category } }).then(
      (v) => live && setList(v.items),
      (e: unknown) => {
        if (!(e instanceof ApiError)) throw e
        if (e.status === 401 && e.code === 'not_logged_in') toastApiError(e)
        else if (live) setList(null)
      },
    )
    return () => {
      live = false
    }
  }, [q, category, tries])

  const has = (id: number) => picked.some((p) => p.id === id)
  const cats = [{ key: null, name: '전체' }, ...CATEGORIES.filter((c) => c.key !== 'kor' || intl)]
  return (
    <div className="past-pick">
      {picked.length > 0 && (
        <div className="field">
          <span className="label" id={chipsId}>
            고른 활동 {picked.length}개 · 누르면 빠져요
          </span>
          <div className="chips" role="group" aria-labelledby={chipsId} ref={chips}>
            {picked.map((p, i) => (
              <button
                key={p.id}
                type="button"
                className="chip"
                aria-pressed="true"
                onClick={() => {
                  dropped.current = i
                  onChange(picked.filter((x) => x.id !== p.id))
                }}
              >
                {p.title}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="search">
        <label>
          {SEARCH}
          <input
            ref={search}
            type="search"
            aria-label="활동 검색"
            placeholder="활동 이름, 부서로 검색"
            autoComplete="off"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
      </div>
      <div className="past-cats" role="group" aria-label="카테고리" ref={catRow}>
        {cats.map((c) => (
          <button key={c.key ?? ''} type="button" className="chip" aria-pressed={category === c.key} onClick={() => setCategory(c.key)}>
            {c.name}
          </button>
        ))}
      </div>
      {list === undefined && <Loading />}
      {list === null && (
        <LoadError
          onRetry={() => {
            setList(undefined)
            setTries((t) => t + 1)
          }}
        />
      )}
      {list && (
        <div role="group" aria-label="활동 목록">
          {list.length ? (
            list.map((p) => (
              <button
                key={p.id}
                type="button"
                className="past-row"
                aria-pressed={has(p.id)}
                onClick={() => onChange(has(p.id) ? picked.filter((x) => x.id !== p.id) : [...picked, { id: p.id, title: p.title }])}
              >
                <span className="box">{CHECK}</span>
                <span>
                  <b>{p.title}</b>
                  <small>{[CATEGORIES.find((c) => c.key === p.category)?.name, p.dept].filter(Boolean).join(' · ')}</small>
                </span>
              </button>
            ))
          ) : (
            <p className="past-empty">
              찾는 활동이 없어요
              <br />
              다른 이름이나 카테고리로 찾아보세요
            </p>
          )}
        </div>
      )}
    </div>
  )
}
