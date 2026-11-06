import { Fragment, useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { ContactList, Me } from '../../api/types.ts'
import { LoadError, Loading } from '../../components/Loading.tsx'
import '../../styles/card.css' // .search
import '../../styles/rank.css'
import { CHEV } from './Experience.tsx'
import { Avatar } from './person.tsx'
import { PersonSheet, usePersonSheet } from './PersonSheet.tsx'

type Role = 'student' | 'alumni'
type Contact = ContactList['items'][number]

const SEARCH = (
  <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <circle cx="11" cy="11" r="7" />
    <path d="M20 20l-3.5-3.5" />
  </svg>
)

// 학번 두 자리. 입력하지 않았으면 빈 글자다(시안 v2 hakbun).
const hakbun = (c: Contact) => (c.person.adm_year == null ? '' : String(c.person.adm_year).slice(2))
// 줄의 정보 글. 졸업생은 뒤에 ' 졸업'을 붙이고, 학과나 학번이 없으면 있는 것만 보인다. 학회는 무소속이 아니면 끝에 붙인다(시안 v2 contactListHtml).
const infoOf = (c: Contact) => {
  const { department, role } = c.person
  const h = hakbun(c)
  const who = `${[department, h && `${h}학번`].filter(Boolean).join(' ')}${role === 'alumni' ? ' 졸업' : ''}`
  return c.society && c.society !== '무소속' ? `${who} · ${c.society}` : who
}

// 검색어로 거른 뒤 입학연도 오름차순(두 자리 학번으로 세우면 1999가 2005 뒤로 간다, 학번 없음은 맨 끝), 같은 학번은 이름 가나다순으로 세운다. '21'·'21학번'·'2021'은 21학번이다.
function arrange(items: Contact[], query: string): Contact[] {
  const q = query.trim().replace(/학번$/, '')
  const no = /^\d{4}$/.test(q) ? q.slice(2) : q
  return items
    .filter((c) => !q || c.person.name.includes(q) || (/^\d+$/.test(no) && hakbun(c).startsWith(no)))
    .sort((a, b) => (a.person.adm_year ?? Infinity) - (b.person.adm_year ?? Infinity) || a.person.name.localeCompare(b.person.name, 'ko'))
}

// Contact 탭의 연락처 목록(front.md F79, v2-1106.md 3-3절·4절, 시안 v2 contactListHtml).
// 재학생·졸업생 탭(처음은 내 신분) → 검색 → 학번 묶음. 누르면 사람 프로필 창, 내 줄은 MY PAGE다.
export function ContactList({ me }: { me: Me }) {
  const navigate = useNavigate()
  const openPerson = usePersonSheet()
  const [role, setRole] = useState<Role>(me.role)
  const [query, setQuery] = useState('')
  // undefined는 받는 중, null은 실패다. 탭을 바꾸면 비워서 앞 탭의 목록이 남지 않게 한다.
  const [list, setList] = useState<ContactList | null>()
  const [tries, setTries] = useState(0)
  useEffect(() => {
    let live = true
    api<ContactList>('GET', '/contacts', { query: { role } }).then(
      (v) => live && setList(v),
      (e: unknown) => {
        if (!(e instanceof ApiError)) throw e
        // 로그인이 풀렸으면 다시 시도 대신 로그인으로 보낸다(base 5-3절).
        if (e.status === 401 && e.code === 'not_logged_in') toastApiError(e)
        else if (live) setList(null)
      },
    )
    return () => {
      live = false
    }
  }, [role, tries])

  const shown = list ? arrange([...list.items], query) : []
  const groups = [...new Set(shown.map(hakbun))]
  const text = query.trim()
  return (
    <div className="col rk-list">
      <h2 className="ct-title">Contact</h2>
      <div className="rk-tabs ct-tabs" role="tablist">
        {(
          [
            ['student', '재학생'],
            ['alumni', '졸업생'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={role === id}
            onClick={() => {
              if (id === role) return
              setList(undefined)
              setRole(id)
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="search">
        <label>
          {SEARCH}
          <input
            type="search"
            aria-label="연락처 검색"
            placeholder="학번이나 이름으로 검색"
            autoComplete="off"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
      </div>
      <div id="contactList">
        {list === undefined && <Loading />}
        {list === null && (
          <LoadError
            onRetry={() => {
              setList(undefined)
              setTries((t) => t + 1)
            }}
          />
        )}
        {list && shown.length === 0 && <p className="ct-empty">{text ? `'${text}'에 맞는 사람이 없어요` : '아직 가입한 사람이 없어요'}</p>}
        {groups.map((h) => (
          <Fragment key={h}>
            <h3 className="ct-group">{h ? `${h}학번` : '학번 미입력'}</h3>
            {shown
              .filter((c) => hakbun(c) === h)
              .map((c) => (
                <button
                  key={c.person.id}
                  type="button"
                  className={c.me ? 'rk-row me' : 'rk-row'}
                  aria-label={`${c.person.name}${c.me ? '(나)' : ' 프로필 보기'}, ${infoOf(c)}`}
                  onClick={c.me ? () => navigate('/me') : () => openPerson(c.person.id)}
                >
                  <Avatar person={c.person} className="rk-av" />
                  <span className="rk-who">
                    <span>
                      <b>{c.me ? `${c.person.name} (나)` : c.person.name}</b>
                    </span>
                    <small>{infoOf(c)}</small>
                  </span>
                  {CHEV}
                </button>
              ))}
          </Fragment>
        ))}
      </div>
      <PersonSheet />
    </div>
  )
}
