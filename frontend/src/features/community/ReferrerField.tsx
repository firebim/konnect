import { useId, useRef, useState } from 'react'
import { ApiError, api } from '../../api/client.ts'
import type { Referrer, ReferrerSearch } from '../../api/types.ts'
import '../../styles/fields.css'
import { toastMeError } from '../account/me.ts'
import { personText } from './person.tsx'

// 졸업생 온보딩 맨 아래의 추천인 칸(community 3-19절, 6-22절, 시안 konnect_ui.html:1583-1587).
// 고른 사람 번호를 onPick으로 넘기고, 고른 사람이 없어지면 null을 넘긴다. 요청에 싣는 것은 account다(account 6-6절).
// 찾을 때마다 하루 10번 가운데 한 번이다. 그래서 칸을 다 채워야 찾고, 저절로 찾지 않는다.
// meId는 화면이 아는 내 계정 번호이고, 칸이 붙을 때의 값을 요청에 me_id로 싣는다(6-22절).

// '{이름} · {학과} {nn}학번 졸업'. 찾은 사람은 모두 졸업생이다.
const label = (r: Referrer) => `${r.name} · ${personText({ ...r, role: 'alumni', photo_url: null }, { grad: true }).info}`

export function ReferrerField({ meId, onPick }: { meId: number; onPick: (id: number | null) => void }) {
  const id = useId()
  // 칸이 붙을 때의 계정 번호. 그 뒤 화면의 계정이 바뀌어도 찾기 요청은 앞 계정이 적은 칸을 새 번호로 보내지 않는다.
  // 고른 추천인의 저장은 Onboarding의 meId를 따르므로, /join에 내 정보 다시 받기를 넣으면 AlumniOnboarding에 key={me.id}가 필요하다.
  const [openedAs] = useState(meId)
  const [adm, setAdm] = useState('')
  const [name, setName] = useState('')
  const [found, setFound] = useState<Referrer[] | null>(null) // 찾기 전 null, 없으면 빈 목록
  const [picked, setPicked] = useState<Referrer | null>(null)
  const [limited, setLimited] = useState(false) // 오늘 10번을 넘음(429). 앱을 연 동안 그대로다
  const [busy, setBusy] = useState(false)
  // 칸을 고치거나 다시 찾으면 번호를 올려, 그 전에 보낸 찾기의 응답은 늦게 와도 버린다.
  const round = useRef(0)
  const findBtn = useRef<HTMLButtonElement>(null)
  const filled = /^\d{4}$/.test(adm) && name.trim() !== ''

  function pick(r: Referrer | null) {
    setPicked(r)
    onPick(r?.id ?? null)
  }

  // 칸을 고치면 고른 추천인과 찾은 결과를 지운다.
  function edit(set: (v: string) => void, v: string) {
    set(v)
    round.current++
    setBusy(false)
    setFound(null)
    if (picked) pick(null)
  }

  async function search() {
    if (!filled || busy || limited) return
    const r = ++round.current
    if (picked) pick(null)
    setFound(null)
    setBusy(true)
    try {
      const res = await api<ReferrerSearch>('POST', '/referrers/search', {
        body: { me_id: openedAs, adm_year: Number(adm), name: name.trim() },
      })
      if (r !== round.current) return
      setFound(res.items)
      if (res.items.length === 1) pick(res.items[0])
    } catch (e) {
      if (r !== round.current) return
      if (e instanceof ApiError && e.code === 'search_limit') setLimited(true)
      else toastMeError(e) // 409 account_changed는 다른 탭에서 계정이 바뀐 것이다(6-22절)
    } finally {
      if (r === round.current) setBusy(false)
    }
  }

  // 여럿 가운데 고르면 누른 줄이 사라지므로 초점을 '다시 찾기'로 옮긴다.
  function choose(r: Referrer) {
    pick(r)
    findBtn.current?.focus()
  }

  const msg = limited
    ? '오늘은 더 찾을 수 없어요. 추천인 없이 시작할 수 있어요'
    : picked
      ? `✓ ${label(picked)}`
      : found?.length === 0
        ? '가입한 졸업생 중에서 찾을 수 없어요'
        : ''

  return (
    <>
      <h2 className="ob-sub">추천인 (선택)</h2>
      <div className="field" role="group" aria-labelledby={`${id}-l`} aria-describedby={`${id}-h`}>
        <span className="label" id={`${id}-l`}>
          추천인의 입학년도 / 이름
        </span>
        <div className="input-row pair-row">
          <input
            className="input"
            inputMode="numeric"
            maxLength={4}
            placeholder="예: 2012"
            aria-label="추천인 입학년도"
            value={adm}
            onChange={(e) => edit(setAdm, e.target.value.replace(/\D/g, ''))}
          />
          <span className="unit">년</span>
          <span className="slash" aria-hidden="true">
            /
          </span>
          <input
            className="input"
            maxLength={20}
            placeholder="예: 김선배"
            aria-label="추천인 이름"
            value={name}
            onChange={(e) => edit(setName, e.target.value)}
          />
          {/* 다 채우기 전에는 흐리다. 찾는 동안과 10번을 넘은 뒤에는 누른 초점을 지키려고 aria-disabled로 흐린다 */}
          <button
            ref={findBtn}
            type="button"
            className="text-btn ref-find"
            disabled={!filled}
            aria-disabled={busy || limited}
            onClick={search}
          >
            {picked ? '다시 찾기' : '찾기'}
          </button>
        </div>
        {/* 알림 칸은 비어 있어도 늘 그려 두어야 결과가 생길 때 읽힌다 */}
        <p className={found?.length === 0 && !limited ? 'field-err' : 'ref-msg'} role="status">
          {msg}
        </p>
        {!picked && found && found.length > 1 && (
          <ul className="combo-list ref-list">
            {found.map((r) => (
              <li key={r.id}>
                <button type="button" className="combo-item" onClick={() => choose(r)}>
                  {label(r)}
                </button>
              </li>
            ))}
          </ul>
        )}
        <p className="label" id={`${id}-h`}>
          이 앱을 알려 준 사람이 있다면 적어 주세요
        </p>
      </div>
    </>
  )
}
