import { useId } from 'react'
import { Link, useLoaderData, useRouteLoaderData, type LoaderFunctionArgs } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { Me, SeniorRow, Seniors } from '../../api/types.ts'
import '../../styles/detail.css' // .detail·.detail-top
import '../../styles/person.css' // .conn-tag
import '../../styles/reviews.css' // .rv-note
import '../../styles/seniors.css'
import { STAR } from '../programs/NoticeCard.tsx'
import { useRefreshScreen } from '../shell/nav.ts'
import { CHEV } from './Experience.tsx'
import { Avatar, personText } from './person.tsx'
import { PersonSheet, usePersonSheet } from './PersonSheet.tsx'
import { useRequestSheet } from './RequestSheet.tsx'

// 선배 목록 주소의 받기 함수(community 6-11절). 숫자가 아닌 식별자는 loadExperience처럼 부르지 않고 404와 같게 던진다.
export async function seniorsLoader({ params }: LoaderFunctionArgs) {
  const id = params.id ?? ''
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'program_not_found', null)
  return api<Seniors>('GET', `/programs/${id}/seniors`)
}

const TAGS = { pending: '수락 대기 중', declined: '미수락', blocked: '차단함' } as const

// 오른쪽(4-4절의 건 상태). 재학생·졸업생 누구나 요청한다(v2-1106 3-6절). 서버가 상태를 주지 않으면(null) 비운다. 화면 읽기는 버튼마다 그 줄의 이름을 설명으로 읽는다.
// '대화 요청'은 onRequest로 이 프로그램을 골라 둔 대화 요청 창을 연다(3-9절).
function Status({ row, nameId, onRequest }: { row: SeniorRow; nameId: string; onRequest: () => void }) {
  switch (row.status) {
    case null:
      return null
    case 'none':
      return (
        <button type="button" className="mini-btn line" aria-describedby={nameId} onClick={onRequest}>
          대화 요청
        </button>
      )
    case 'connected':
      return (
        <span className="sn-cta">
          <span className="conn-tag">연결됨</span>
          <Link className="mini-btn fill" to={`/chat/${row.request_id}`} aria-describedby={nameId}>
            대화하기
          </Link>
        </span>
      )
    default:
      return <span className={`st-tag ${row.status}`}>{TAGS[row.status]}</span>
  }
}

// 응답 정보 한 줄(시안 v2 respMini). 없는 칸(null)은 뺀다. 둘 다 없으면 서버가 resp를 null로 준다.
function respMini(r: { days: number | null; accept_rate: number | null }) {
  const days = r.days != null && `답변 보통 ${r.days}일`
  const rate = r.accept_rate != null && `수락률 ${r.accept_rate}%`
  return [days, rate].filter(Boolean).join(' · ')
}

// 줄 하나(3-7절 모양, 시안 v2 선배 목록). 이름·참여 시기 / 학과·학번 / 응답 정보 / 도움 받은 후배·리뷰 네 줄이고, 없는 줄과 칸은 뺀다.
// 이름을 누르면 onPerson으로 사람 프로필 창을, '대화 요청'을 누르면 onRequest로 대화 요청 창을 연다.
function Row({ row, alum, onPerson, onRequest }: { row: SeniorRow; alum: boolean; onPerson: () => void; onRequest: () => void }) {
  const nameId = useId()
  const { name, info } = personText(row.person, { grad: true })
  const resp = row.resp && respMini(row.resp)
  return (
    <li className="sn-row">
      <Avatar person={row.person} className="sn-av" />
      <span className="exp-s-main">
        <span className="sn-top">
          <button type="button" className="sn-name" id={nameId} onClick={onPerson}>
            <b>{name}</b>
            {CHEV}
          </button>
          {row.term && <small>{row.term}</small>}
        </span>
        <small>{info}</small>
        {resp && <small className="sn-resp">{resp}</small>}
        {(row.helped > 0 || row.review) && (
          <span className="sn-sub">
            {row.helped > 0 && <small>{`도움 받은 후배 ${row.helped}명`}</small>}
            {row.review && (
              <Link
                className="sn-rv"
                to={`/reviews/${row.review.id}`}
                aria-label={`만족도 ${row.review.score.toFixed(1)} · 이 ${alum ? '사람' : '선배'}의 리뷰 보기`}
                aria-describedby={nameId}
              >
                {STAR}
                {`${row.review.score.toFixed(1)} 리뷰 보기`}
              </Link>
            )}
          </span>
        )}
      </span>
      <Status row={row} nameId={nameId} onRequest={onRequest} />
    </li>
  )
}

// 선배에게 질문하기·함께 경험한 사람(community 3-7절). 제목은 주소 표가 신분마다 준다. 졸업생도 대화를 요청한다(v2-1106 3-6절).
// 사람 프로필 창은 이 프로그램(program_id)과 함께 연다(3-8절). 대화 요청을 보내면 목록을 다시 받아 그 줄이 '수락 대기 중'이 된다.
export function SeniorsScreen() {
  const { program, items } = useLoaderData<Seniors>()
  const alum = (useRouteLoaderData('root') as Me).role === 'alumni'
  const openPerson = usePersonSheet()
  const openRequest = useRequestSheet()
  const refresh = useRefreshScreen()
  return (
    <main className="detail">
      <div className="detail-top">
        <p className="label">{program.dept}</p>
        <h2 className="title">{program.title}</h2>
        <p className="sn-lede">
          {alum
            ? '이 프로그램을 경험한 재학생·졸업생이에요. 궁금한 점을 적어 대화를 요청할 수 있어요.'
            : '이 프로그램을 경험한 선배에게 궁금한 점을 적어 대화를 요청하세요. 선배가 질문을 보고 수락하면 대화가 시작돼요.'}
        </p>
      </div>
      {items.length ? (
        <>
          <ul className="sn-list">
            {items.map((row) => (
              <Row
                key={row.person.id}
                row={row}
                alum={alum}
                onPerson={() => openPerson(row.person.id, { program_id: program.id })}
                onRequest={() => openRequest(row.person, program.id)}
              />
            ))}
          </ul>
          {!alum && <p className="rv-note">미수락은 선배가 요청을 받지 않았다는 뜻이에요. 공지와 리뷰는 선배 연결과 관계없이 볼 수 있어요.</p>}
        </>
      ) : (
        <div className="sn-empty">
          {alum ? (
            <p>아직 함께 경험한 사람이 없어요</p>
          ) : (
            <>
              <p>아직 연결할 수 있는 선배가 없어요</p>
              <p>공지와 리뷰는 그대로 확인할 수 있어요</p>
            </>
          )}
        </div>
      )}
      <PersonSheet onSent={() => void refresh()} />
    </main>
  )
}
