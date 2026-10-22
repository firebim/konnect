import { useEffect, useEffectEvent, useState } from 'react'
import { useLocation } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { PersonProfile } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { LoadError, Loading } from '../../components/Loading.tsx'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/person.css'
import { STAR } from '../programs/NoticeCard.tsx'
import { Avatar, personText, respText } from './person.tsx'
import { RequestSheet, useRequestSheet } from './RequestSheet.tsx'

// 점수 칸(community 3-8절). 보이는 사람의 신분에 따라 재학생 셋·졸업생 여섯이고, 끝에 '점수'를 붙인다.
const STATS = {
  student: [['reviews', '리뷰'], ['helpful', '도움이 됐어요'], ['satisfied', '응답 만족']],
  alumni: [['reviews', '리뷰'], ['helpful', '도움이 됐어요'], ['answers', '응답'], ['fast', '24시간 안 응답'], ['satisfied', '응답 만족'], ['referred', '추천인']],
} as const

// 아래 오른쪽 버튼(3-8절). '대화 요청'만 테두리 버튼이고, '대화하기'와 '대화 요청' 말고는 누를 수 없다.
const BUTTON = { chat: '대화하기', request: '대화 요청', request_locked: '대화 요청', pending: '수락 대기 중', declined: '미수락', blocked: '차단함' }

const CHEV = (
  <svg className="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
    <path d="M9 18l6-6-6-6" />
  </svg>
)

// 창의 기록에는 누구를 어디서 열었는지만 둔다. 프로필은 열 때마다 창 안에서 받는다.
type Args = { id: number; program_id: number | null; request_id: number | null }

// 사람 프로필 창을 연다. 선배 목록은 from에 program_id, 내가 요청한 대화방은 request_id를 주고 랭킹은 주지 않는다.
export function usePersonSheet() {
  const { show } = useSheet<Args>('person')
  return (id: number, from?: { program_id?: number; request_id?: number }) =>
    show({ id, program_id: from?.program_id ?? null, request_id: from?.request_id ?? null })
}

// 사람 프로필 창(community 3-8절, 시안 konnect_ui.html:3037-3049). 여는 화면이 하나 그려 두고 usePersonSheet()로 연다.
// 받는 동안과 받지 못했을 때는 창 안에 불러오는 중·다시 시도를 둔다(3절). 404(탈퇴함 등)면 창을 닫고 토스트다(DIFF-309).
// 창 제목(h2)은 화면 읽기용이고 보이는 것은 사진 옆 이름이다. '대화 요청'은 대화 요청 창을 이 위에 연다.
// 대화 요청 창도 여기서 그린다(선배 목록도 같은 창을 연다). 보내면 프로필을 다시 받아 버튼을 서버의 건 상태로 바꾸고,
// 여는 화면이 준 onSent로 그 화면도 다시 받게 한다(선배 목록의 줄 상태).
export function PersonSheet({ onSent }: { onSent?: () => void }) {
  const { args, close, goTo } = useSheet<Args>('person')
  const openRequest = useRequestSheet()
  const at = useLocation().pathname
  // undefined는 받는 중, null은 실패. 창을 닫으면 버려서 다시 열 때 새로 받는다.
  const [p, setP] = useState<PersonProfile | null>()
  const [tries, setTries] = useState(0)
  const gone = useEffectEvent(() => {
    toast('찾을 수 없는 사람이에요')
    close()
  })
  const { id, program_id, request_id } = args ?? {}
  useEffect(() => {
    if (id === undefined) return
    let live = true
    api<PersonProfile>('GET', `/people/${id}`, { query: { program_id, request_id } }).then(
      (v) => live && setP(v),
      (e: unknown) => {
        if (!(e instanceof ApiError)) throw e
        // 로그인이 풀렸으면 다시 시도 대신 로그인으로 보낸다(base 5-3절).
        if (e.status === 401 && e.code === 'not_logged_in') toastApiError(e)
        else if (live) {
          if (e.status === 404) gone()
          else setP(null)
        }
      },
    )
    return () => {
      live = false
    }
  }, [id, program_id, request_id, tries])
  const button = p?.button
  // 그 대화방에서 열었으면 창만 닫는다. 같은 방으로 기록을 바꿔 쓰면 뒤로 가도 그 방이다.
  const chat = (room: number) => (at === `/chat/${room}` ? close() : goTo(`/chat/${room}`))
  return (
    <>
      <Sheet name="person" title={p ? `${p.person.name} 프로필` : '사람 프로필'} onClose={() => setP(undefined)}>
        {p === undefined && <Loading />}
        {p === null && (
          <LoadError
            onRetry={() => {
              setP(undefined)
              setTries((t) => t + 1)
            }}
          />
        )}
        {p && (
          <>
            <div className="rp-head">
              <Avatar person={p.person} className="rp-av" />
              <div>
                <b>
                  {p.person.name}
                  {p.connected && <span className="conn-tag">✓ 연결됨</span>}
                </b>
                {/* 프로필에서는 ' 졸업'을 붙이지 않는다('· 졸업생'과 겹친다, DIFF-315) */}
                <small>{`${personText(p.person).info} · ${p.person.role === 'alumni' ? '졸업생' : '재학생'}`}</small>
                {p.career_line && <small>{p.career_line}</small>}
                {p.resp && <small className="sn-resp">{respText(p.resp)}</small>}
              </div>
            </div>
            <ul className={p.person.role === 'alumni' ? 'rp-stats six' : 'rp-stats'}>
              {STATS[p.person.role].map(([key, label]) => (
                <li key={key}>
                  <b>{p.stats[key]}</b> {label}
                </li>
              ))}
              <li>
                <b>{p.score}</b> 점수
              </li>
            </ul>
            {p.activities.length > 0 && (
              <section className="rp-sec">
                <h3>참여한 활동</h3>
                {/* 창의 기록을 상세 주소로 바꿔 쓴다. 상세에서 뒤로 오면 창은 닫혀 있다(base DEC-571) */}
                {p.activities.map((a) => (
                  <button type="button" key={a.id} className="rp-act" onClick={() => goTo(`/programs/${a.id}`)}>
                    <CategoryTag category={a.category} /> <span>{a.title}</span>
                    {CHEV}
                  </button>
                ))}
              </section>
            )}
            {p.recent_reviews.length > 0 && (
              <section className="rp-sec">
                <h3>최근 리뷰</h3>
                {p.recent_reviews.map((r) => (
                  <div key={r.id} className="rp-rv">
                    <small>
                      {STAR}
                      {`${r.score}.0 · ${r.program_title}`}
                    </small>
                    <p>{r.body}</p>
                  </div>
                ))}
              </section>
            )}
            <div className="confirm-actions">
              <button type="button" className="cta weak" onClick={close}>
                닫기
              </button>
              {button && button.kind !== 'none' && (
                <button
                  type="button"
                  className={button.kind === 'request' ? 'cta line' : 'cta'}
                  disabled={button.kind !== 'chat' && button.kind !== 'request'}
                  // 프로필에서 열면 아무것도 골라 두지 않는다(3-9절)
                  onClick={button.kind === 'chat' ? () => chat(button.request_id) : () => openRequest(p.person)}
                >
                  {BUTTON[button.kind]}
                </button>
              )}
            </div>
          </>
        )}
      </Sheet>
      <RequestSheet
        onSent={() => {
          setTries((t) => t + 1)
          onSent?.()
        }}
      />
    </>
  )
}
