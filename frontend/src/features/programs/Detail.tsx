import { Fragment, useEffect, useId, useState } from 'react'
import { useLoaderData, useNavigate, useParams, type LoaderFunctionArgs } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { Judgement, ProgramDetail, StudentProgram } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { DDay } from '../../components/DDay.tsx'
import { CATEGORIES } from '../../lib/category.ts'
import { formatDate, formatRange, normDates } from '../../lib/date.ts'
import '../../styles/detail.css'
import { useRefreshScreen } from '../shell/nav.ts'
import { CHECK, NoticeCard, X } from './NoticeCard.tsx'
import { StarContext, useSaves } from './save.ts'
import { useTaskChecks } from './tasks.ts'

// 상세를 받는다(programs 8절). 404면 그대로 던져 shell이 찾을 수 없는 화면을 보인다.
export async function loadProgram(id: string) {
  // 숫자가 아닌 식별자는 부르지 않고 404와 같게 던진다. api()의 경로 검사는 ApiError가 아닌 Error를 던져
  // 다시 시도 안내가 되기 때문이다(F2 리뷰).
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'program_not_found', null)
  return api<ProgramDetail>('GET', `/programs/${id}`)
}

// 상세 주소의 loader. 앱의 주소 표가 guard로 감싸 붙인다.
export const detailLoader = ({ params }: LoaderFunctionArgs) => loadProgram(params.id ?? '')

// 첫 줄(이름표 · 부서, 큰 D-day)과 제목(programs 3-5절). 리뷰 한 줄(community)이 이 아래, 모집 기간 위에 온다.
export function ProgramHead({ data }: { data: ProgramDetail }) {
  const tagged = CATEGORIES.some((c) => c.key === data.category)
  return (
    <>
      <div className="dt-head">
        <span className="dt-meta">
          {tagged && (
            <>
              <CategoryTag category={data.category} />
              {' · '}
            </>
          )}
          {data.dept}
        </span>
        <DDay end={data.apply_end} closed={data.closed} place="detail" />
      </div>
      <h1 className="title">{data.title}</h1>
    </>
  )
}

// 모집 기간과 담은 인원. 졸업생 응답에는 담은 인원이 없다(3-6절).
export function ProgramPeriod({ data }: { data: ProgramDetail }) {
  const range = formatRange(data.apply_start, data.apply_end) || '모집 기간은 공지 원문에서 확인해 주세요'
  return (
    <p className="label">
      {range}
      {'saved_count' in data && ` · ${data.saved_count}명이 담음`}
    </p>
  )
}

// 공지 요약과 공지 원문 링크(3-5절)
export function ProgramSummary({ data }: { data: ProgramDetail }) {
  const posted = 'posted_at' in data ? data.posted_at : null
  return (
    <section className="section">
      <div className="h-row">
        <h2>공지 요약</h2>
        <a className="h-link" href={data.url} target="_blank" rel="noopener">
          공지 원문 ↗
        </a>
      </div>
      {data.needs_original && (
        <p className="label">
          <b>원문 확인 필요</b> · 포스터나 첨부에 있는 내용은 읽지 못했어요. 공지 원문에서 확인해 주세요
        </p>
      )}
      {data.summary_table.length ? (
        <dl className="kv">
          {data.summary_table.map(([k, v], i) => (
            <Fragment key={i}>
              <dt>{k}</dt>
              <dd>{normDates(v, posted)}</dd>
            </Fragment>
          ))}
        </dl>
      ) : (
        <p className="label">요약을 만들지 못했어요. 공지 원문에서 확인해 주세요</p>
      )}
    </section>
  )
}

const ASK = <i aria-hidden="true">?</i>
// 판정 알약의 색·기호·이름(programs 3-5절, 시안 konnect_ui.html:2634-2638)
const VERDICT = {
  ok: ['ok', CHECK, '지원 가능'],
  no: ['no', X, '지원 불가'],
  need_info: ['wait', ASK, '정보 입력 필요'],
  check: ['wait', ASK, '확인 필요'],
} as const
// 조건 하나의 상태(programs 4-3절). 화면 읽기가 칩 이름 뒤에 읽는다
const STATE = { pass: '충족', fail: '미충족', missing: '정보 없음', unknown: '확인 필요' } as const

// 판정 알약과 조건 칩, 비어 있는 내 정보 줄(3-5절). 칩 설명은 누른 칩 하나만 열린다.
// '입력하기'를 누르면 항목 창을 여는 것은 F41이 단다.
export function ProgramVerdict({ data }: { data: Judgement }) {
  const [open, setOpen] = useState<{ i: number; edge?: 'start' | 'end' } | null>(null)
  const id = useId()
  // 가운데에 두면 말풍선이 화면 밖으로 나갈 칩은 넘치는 쪽 끝에 맞춘다(줄의 첫 칩은 왼쪽, 마지막 칩은 오른쪽).
  // 말풍선 폭은 240px까지다(detail.css .mc-tip). 줄 폭이 아니라 화면 폭과 견줘야 좁은 화면에서 끝 맞춤이 오히려 자르지 않는다.
  const toggle = (i: number, chip: HTMLElement) => {
    if (open?.i === i) return setOpen(null)
    const r = chip.getBoundingClientRect()
    const mid = (r.left + r.right) / 2
    const edge = mid - 120 < 0 ? 'start' : mid + 120 > document.documentElement.clientWidth ? 'end' : undefined
    setOpen({ i, edge })
  }
  // 바깥을 누르거나 Esc면 닫는다. 칩을 누른 것은 칩이 맡는다.
  useEffect(() => {
    if (open === null) return
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !(e.target as Element).closest('.match-chip')) setOpen(null)
    }
    document.addEventListener('click', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('click', close)
      document.removeEventListener('keydown', close)
    }
  }, [open])
  const [color, icon, name] = VERDICT[data.verdict]
  return (
    <>
      <div className="row-chips">
        <span className={`verdict-pill ${color}`}>
          {icon}
          {name}
        </span>
        {/* 화면 읽기는 앞 기호 대신 '{칩 글자} {상태}'를 읽고 그 뒤에 설명을 읽는다 */}
        {data.conds.map((c, i) => (
          <button
            key={i}
            type="button"
            className={`match-chip match-chip--${c.state === 'pass' ? c.tone : c.state}`}
            aria-label={`${c.label} ${STATE[c.state]}`}
            aria-expanded={open?.i === i}
            aria-describedby={`${id}-tip${i}`}
            data-edge={open?.i === i ? open.edge : undefined}
            onClick={(e) => toggle(i, e.currentTarget)}
          >
            {c.state !== 'pass' && <span className="mc-mark">{c.state === 'fail' ? '✕ ' : '? '}</span>}
            {c.label}
            <span className="mc-tip" id={`${id}-tip${i}`}>
              {c.tip}
            </span>
          </button>
        ))}
      </div>
      {data.asks.map((a, i) => (
        <div className="ask-row" key={a.field}>
          <span id={`${id}-ask${i}`}>{a.text}</span>
          <button type="button" className="text-btn" aria-describedby={`${id}-ask${i}`}>
            입력하기
          </button>
        </div>
      ))}
    </>
  )
}

type Task = StudentProgram['tasks'][number]

// 준비할 것(3-5절, 시안 konnect_ui.html:2663-2664). 담았으면 완료 개수와 체크 상자를 둔다.
export function ProgramTasks({ data, onCheck }: { data: StudentProgram; onCheck: (task: Task) => void }) {
  return (
    <section className="section">
      <div className="h-row">
        <h2>준비할 것</h2>
        {data.saved && data.tasks.length > 0 && <small>{`${data.tasks.length}개 중 ${data.tasks.filter((t) => t.done).length}개 완료`}</small>}
      </div>
      {data.tasks.length ? (
        <dl className="kv kv-date">
          {data.tasks.map((t) => (
            <Fragment key={t.no}>
              <dt>{t.date ? formatDate(t.date) : '날짜 미정'}</dt>
              <dd className={`kv-flex ${t.done ? 'done' : ''}`}>
                <span>{t.text}</span>
                {data.saved && (
                  <button type="button" className="kv-check" role="checkbox" aria-checked={t.done} aria-label={`${t.text} 완료`} onClick={() => onCheck(t)}>
                    {CHECK}
                  </button>
                )}
              </dd>
            </Fragment>
          ))}
        </dl>
      ) : (
        <p className="label">정리된 준비할 일이 없어요. 공지 원문에서 확인해 주세요</p>
      )}
    </section>
  )
}

// 상세 아래 버튼 줄(3-5절, 시안 konnect_ui.html:1959-1960, 2675). 꺼져 있으면 빗금 친 종이다.
export function ProgramActions({ data, onBell }: { data: StudentProgram; onBell: () => void }) {
  const on = data.saved && !!data.notify
  return (
    <div className="foot foot-row">
      <button type="button" className="cta weak bell" aria-pressed={on} aria-label={`마감 알림 ${on ? '켜짐' : '꺼짐'}`} onClick={onBell}>
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 9a6 6 0 0112 0c0 5 2 6.5 2 6.5H4S6 14 6 9z" />
          <path d="M10 19a2 2 0 004 0" />
          {!on && <path d="M4 3l16 18" />}
        </svg>
        마감 알림
      </button>
      <a className="cta apply-cta" href={data.url} target="_blank" rel="noopener">
        공지 보고 지원하기
      </a>
    </div>
  )
}

// 프로그램 상세(programs 3-5·3-6절).
// onCountsChanged: 담기·알림·준비할 일 체크가 저장되면 shell이 달력 메뉴 점을 다시 센다. 주소 표가 넘긴다.
export function Detail({ onCountsChanged }: { onCountsChanged?: () => void }) {
  const got = useLoaderData<typeof detailLoader>()
  const { id } = useParams()
  const navigate = useNavigate()
  const refresh = useRefreshScreen()
  // 받은 상세가 담기 전이면 이 프로그램의 담기가 저장된 뒤 다시 받아 해제 전에 끝낸 준비할 일 표시를 받는다(programs 4-8절).
  // 대신 지원 카드의 별로 다른 프로그램을 담았을 때는 다시 받지 않는다.
  const { merge, star, bell } = useSaves((saved) => {
    onCountsChanged?.()
    if (saved === got.id && 'saved' in got && !got.saved) void refresh()
  })
  const check = useTaskChecks(refresh, onCountsChanged)
  // 눌러 바꾼 담기 값(담은 인원, 버튼 줄)을 얹는다.
  const data = merge(got)
  // 대표가 아닌 공지의 식별자면 서버가 대표 프로그램을 주므로 주소를 그 식별자로 바꿔 쓴다(DIFF-286). loader에서
  // replace()를 던지면 앱 안에서 옮겨 올 때 아직 기록에 오르기 전이라 떠나온 화면의 기록을 덮어써서, 그린 뒤에 바꾼다.
  // 받은 것이 이미 대표 프로그램이라 바꾼 주소에서 다시 받지 않는다(shouldReload 규칙 4가 이 값을 돌려준다).
  useEffect(() => {
    if (String(data.id) !== id) navigate(`/programs/${data.id}`, { replace: true, defaultShouldRevalidate: false })
  }, [data.id, id, navigate])
  return (
    <main className="detail">
      <div className="detail-top">
        <ProgramHead data={data} />
        <ProgramPeriod data={data} />
        {/* 다른 프로그램으로 옮기면 열린 말풍선을 닫도록 새로 그린다(같은 주소라 Detail은 남는다) */}
        {'conds' in data && <ProgramVerdict key={data.id} data={data} />}
      </div>
      <hr className="band" />
      <ProgramSummary data={data} />
      {'alt' in data && data.alt && (
        <>
          <hr className="band" />
          <section className="section">
            <h2>대신 이건 지원할 수 있어요</h2>
            <StarContext value={star}>
              <NoticeCard item={merge(data.alt)} showSaved={false} />
            </StarContext>
          </section>
        </>
      )}
      {/* 담기를 미리 바꾼 값(data)이 아니라 받은 값(got)으로 그려, 담기가 저장되어 다시 받기 전에는 체크 상자가 없다.
          담기 전 응답의 done은 모두 거짓이고, 담기가 서버에 닿기 전의 체크는 not_saved가 되기 때문이다 */}
      {'tasks' in got && (
        <>
          <hr className="band" />
          <ProgramTasks data={{ ...got, tasks: got.tasks.map((t) => check.merge(got.id, t)) }} onCheck={(t) => check.toggle(got.id, t)} />
        </>
      )}
      {/* 마감이 지났으면 버튼 줄이 없고 공지 원문은 공지 요약의 링크로 연다(DIFF-265). 졸업생 응답에는 담기 칸이 없다 */}
      {'saved' in data && !data.closed && <ProgramActions data={data} onBell={() => bell(data)} />}
    </main>
  )
}
