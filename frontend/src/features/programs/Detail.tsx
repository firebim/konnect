import { Fragment, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { useNavigate, useParams, useRouteLoaderData } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { toastApiError } from '../../api/errors.ts'
import type { Judgement, Me, ProgramDetail, StudentProgram } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { DDay } from '../../components/DDay.tsx'
import { CATEGORIES } from '../../lib/category.ts'
import { formatDate, formatRange, normDates } from '../../lib/date.ts'
import '../../styles/detail.css'
import { ProfileSheet, useProfileSheet, type Patch, type ProfileItem } from '../account/ProfileSheet.tsx'
import { useRefreshScreen } from '../shell/nav.ts'
import { CHECK, NoticeCard, STAR, STAR_LINE, verdictName, type VerdictName } from './NoticeCard.tsx'
import { StarContext, useSaves } from './save.ts'
import { useTaskChecks } from './tasks.ts'

// 상세를 받는다(programs 8절). 404면 그대로 던져 shell이 찾을 수 없는 화면을 보인다.
export async function loadProgram(id: string) {
  // 숫자가 아닌 식별자는 부르지 않고 404와 같게 던진다. api()의 경로 검사는 ApiError가 아닌 Error를 던져
  // 다시 시도 안내가 되기 때문이다(F2 리뷰).
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'program_not_found', null)
  return api<ProgramDetail>('GET', `/programs/${id}`)
}

// 첫 줄(이름표 · 부서, 큰 D-day)과 제목(programs 3-5절). 모집 기간이 이 아래에 온다.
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
        <DDay end={data.apply_end} closed={data.closed} place="detail" untilFilled={data.until_filled} />
      </div>
      <h1 className="title">{data.title}</h1>
    </>
  )
}

// 모집 기간과 담은 인원. 졸업생 응답에는 담은 인원이 없다(3-6절).
export function ProgramPeriod({ data }: { data: ProgramDetail }) {
  const range =
    data.apply_end === null && data.until_filled
      ? `${data.apply_start ? `${formatDate(data.apply_start)} ~ ` : ''}채용 시 마감`
      : formatRange(data.apply_start, data.apply_end) || '모집 기간은 공지 원문에서 확인해 주세요'
  return (
    <p className="label">
      {range}
      {'saved_count' in data && ` · ${data.saved_count}명이 찜함`}
    </p>
  )
}

// 공지 요약 위 '* [까닭]. 공지 원문에서 확인해 주세요.'의 까닭. 한 줄만 보인다(10/26 사용자 문구).
// 학교 정책(학교 파일 서버의 robots.txt. 본문이 거의 없는 글은 original_blocked, 본문은 받은 글은 left_out의 policy) > 지원 조건 없음 > 글자를 못 읽음 > 본교 첨부·학교 밖 링크(빈 칸이 있을 때) > 표 없음 순이다
function summaryReason(data: ProgramDetail, hasTable: boolean): string | null {
  const noConds = 'verdict' in data && data.verdict === 'no_conds' // 결정 2026-10-26-card-verdict-wording
  const blank = !hasTable || data.summary_table.some(([k, v]) => k !== '연락처' && !v.trim())
  const out = data.left_out ?? []
  if (data.original_blocked || (out.includes('policy') && (blank || noConds)))
    return noConds ? '학교 정책상 포스터·첨부가 없어 조건을 찾지 못했어요.' : '학교 정책상 포스터·첨부를 가져오지 못했어요.'
  if (noConds) return '공지에서 지원 조건을 찾지 못했어요.'
  if (data.needs_original) return '포스터·첨부의 글자를 읽지 못했어요.'
  if (blank && out.includes('portal')) return '로그인이 필요한 첨부파일은 가져오지 못했어요.'
  if (blank && out.includes('link')) return '외부 사이트의 내용은 가져오지 못했어요.'
  if (!hasTable) return '공지에서 요약할 내용을 찾지 못했어요.'
  return null
}

// 공지 요약과 공지 원문 링크(3-5절)
export function ProgramSummary({ data }: { data: ProgramDetail }) {
  const posted = 'posted_at' in data ? data.posted_at : null
  const hasTable = data.summary_table.some(([k]) => k !== '연락처')
  const reason = summaryReason(data, hasTable)
  const policy = data.original_blocked || (data.left_out ?? []).includes('policy')
  return (
    <section className="section">
      <div className="h-row">
        <h2>공지 요약</h2>
        <a className="h-link" href={data.url} target="_blank" rel="noopener">
          공지 원문 ↗
        </a>
      </div>
      {/* 같은 공지를 함께 올린 다른 게시판의 원문(10/25 사용자 정함: 중복 공지는 하나로 묶고 원문은 모두 보인다) */}
      {data.others.length > 0 && (
        <p className="label">
          <span>같은 공지:</span>{' '}
          {data.others.map((o, i) => (
            <Fragment key={o.url}>
              {i > 0 && ' · '}
              <a href={o.url} target="_blank" rel="noopener">
                {o.dept} ↗
              </a>
            </Fragment>
          ))}
        </p>
      )}
      {reason && (
        // 판정 알약이 이미 '원문 확인 필요'라 앞에 되풀이하지 않는다. 눈에 띄게 * 기호와 빨간 글씨(10/26 사용자)
        <p className="label reason-note">* {reason} 공지 원문에서 확인해 주세요.</p>
      )}
      {/* 연락처 칸뿐이면 표를 그리지 않는다. 빈 칸은 이름을 두고 '-', 학교 정책으로 포스터·첨부를 못 받은 공지는 '원문 확인'(10/26 사용자) */}
      {hasTable && (
        <dl className="kv">
          {data.summary_table.map(([k, v], i) => (
            <Fragment key={i}>
              <dt>{k}</dt>
              <dd>{v.trim() ? normDates(v, posted) : policy ? '원문 확인' : '-'}</dd>
            </Fragment>
          ))}
        </dl>
      )}
    </section>
  )
}

// 판정 알약의 색(programs 3-5절, 시안 konnect_ui.html:2634-2638). 이름은 카드와 같고(verdictName), 기호는 지원 가능의 ✓만
// 둔다(결정 2026-10-26-card-verdict-wording). 안내 공지(guide)는 판정 줄을 그리지 않는다
const PILL_TONE: Record<VerdictName, string> = {
  '지원 가능': 'ok',
  '나에게 해당': 'ok',
  '지원 불가': 'no',
  // 카드와 같은 색 뜻이다(10/26 사용자, 시안과-다른-것 99번)
  '정보 입력 필요': 'info',
  '담당자 문의 필요': 'wait',
  '원문 확인 필요': 'wait',
  '': 'none',
}
// 조건 하나의 상태(programs 4-3절). 화면 읽기가 칩 이름 뒤에 읽는다
const STATE = { pass: '충족', fail: '미충족', missing: '정보 없음', unknown: '확인 필요', self: '직접 확인' } as const

// 판정 알약과 조건 칩, 비어 있는 내 정보 줄(3-5절). 칩 설명은 누른 칩 하나만 열린다.
// onAsk는 '입력하기'를 누르면 그 줄의 칸(GET /api/me 칸 이름)으로 부른다. original은 원문을 못 읽었는지(needs_original)다.
export function ProgramVerdict({
  data,
  original,
  onAsk,
}: {
  data: Judgement
  original: boolean
  onAsk?: (field: ProfileItem) => void
}) {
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
  // guide는 부르는 쪽(Detail)이 그리지 않는다
  const name = verdictName(data.verdict, original)
  return (
    <>
      <div className="row-chips">
        <span className={`verdict-pill ${PILL_TONE[name]}`}>
          {data.verdict === 'ok' && CHECK}
          {name}
        </span>
        {/* 화면 읽기는 '{칩 글자} {상태}'를 읽고 그 뒤에 설명을 읽는다. 칩 앞 기호는 두지 않는다(10/26 사용자) */}
        {/* 충족한 조건은 칩을 두지 않는다. 걸리는 조건만 보인다(10/25 사용자 정함). 원문 확인 필요면 알약만 둔다(10/26 사용자) */}
        {(name === '원문 확인 필요' ? [] : data.conds.filter((c) => c.state !== 'pass')).map((c, i) => (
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
          <button type="button" className="text-btn" aria-describedby={`${id}-ask${i}`} onClick={() => onAsk?.(a.field)}>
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

// 상세 아래 버튼 줄(3-5절, 시안 v2 detail). 왼쪽 버튼은 목록의 별과 똑같이 찜하고 해제한다:
// 찜하기 전에는 빈 별과 '찜하고 달력에 추가하기', 찜한 뒤에는 채운 별과 '찜함 · 달력에 추가됨'이다.
// 오른쪽 '공지 보고 지원하기'는 원문을 새 창으로 열고, 아직 찜하지 않았으면 알림을 켜 찜한다(onApply).
export function ProgramActions({
  data,
  onSave,
  onApply,
}: {
  data: StudentProgram
  onSave: (el: HTMLElement) => void
  onApply: () => void
}) {
  return (
    <div className="foot foot-row">
      <button type="button" className="cta weak save-btn" aria-pressed={data.saved} onClick={(e) => onSave(e.currentTarget)}>
        {data.saved ? STAR : STAR_LINE}
        {data.saved ? '찜함 · 달력에 추가됨' : '찜하고 달력에 추가하기'}
      </button>
      <a className="cta apply-cta" href={data.url} target="_blank" rel="noopener" onClick={onApply}>
        공지 보고 지원하기
      </a>
    </div>
  )
}

// 프로그램 상세(programs 3-5·3-6절). data는 loadProgram(id)의 값이고 주소 표(shell)가 상세 loader로 받아 넘긴다.
// experience는 community가 그리는 선배 경험 카드 구역이다. 자리는 머리 아래, 공지 요약 위다(시안 v2 detail, front.md F84).
// onCountsChanged: 담기·알림·준비할 일 체크가 저장되면 shell이 달력 메뉴 점을 다시 센다. 주소 표가 넘긴다.
export function Detail({
  data: got,
  experience,
  onCountsChanged,
}: {
  data: ProgramDetail
  experience?: ReactNode
  onCountsChanged?: () => void
}) {
  const { id } = useParams()
  const navigate = useNavigate()
  const refresh = useRefreshScreen()
  // 받은 상세가 담기 전이면 이 프로그램의 담기가 저장된 뒤 다시 받아 해제 전에 끝낸 준비할 일 표시를 받는다(programs 4-8절).
  // 대신 지원 카드의 별로 다른 프로그램을 담았을 때는 다시 받지 않는다.
  const { merge, star, apply } = useSaves((saved) => {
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
  const me = useRouteLoaderData('root') as Me
  const ask = useProfileSheet(me)
  // 화면이 붙을 때의 계정 번호. 저장 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정의 창으로 새 번호의 판정을 묻지 않는다(6-6절).
  const [meId] = useState(me.id)
  // 항목 창에서 고른 값으로 물은 판정(4-4절). 물을 때 받은 상세(of)에만 쓰므로, 저장·동의 뒤 다시 받거나 다른 프로그램으로
  // 옮기면 받은 상세의 판정으로 돌아간다. 담기 값을 얹은 data는 그릴 때마다 새 객체일 수 있어 got으로 견준다.
  // 다시 받는 동안에는 창을 열 수 없어(여는 것도 주소 옮기기라 loader를 기다린다) 고른 값은 늘 지금 상세로 묻는다.
  // 고를 때마다 번호를 올려 늦게 온 앞 응답은 버린다(DEC-513).
  const [judged, setJudged] = useState<{ of: ProgramDetail; j: Judgement }>()
  const asked = useRef(0)
  const preview = (changed: Patch) => {
    const n = ++asked.current
    // 빈 칸이면 저장된 값이라 묻지 않는다.
    if (!Object.keys(changed).length) return setJudged(undefined)
    api<Judgement>('POST', `/programs/${data.id}/judge`, { body: { me_id: meId, ...changed } }).then(
      (j) => n === asked.current && setJudged({ of: got, j }),
      // 묻지 못하면 판정을 그대로 두고 토스트도 없다(DIFF-285). 로그인이 풀렸으면 로그인으로 보낸다(base 5-3절).
      (e: unknown) => {
        if (!(e instanceof ApiError)) throw e
        if (e.status === 401 && e.code === 'not_logged_in') toastApiError(e)
      },
    )
  }
  const j = judged?.of === got ? judged.j : 'conds' in data ? data : null
  return (
    <main className="detail">
      {/* '입력하기' 줄이 고른 값으로 지워지면 창을 닫을 때 초점이 여기로 온다 */}
      <div className="detail-top" data-focus-back tabIndex={-1}>
        <ProgramHead data={data} />
        <ProgramPeriod data={data} />
        {/* 다른 프로그램으로 옮기면 열린 말풍선을 닫도록 새로 그린다(같은 주소라 Detail은 남는다) */}
        {j && j.verdict !== 'guide' && <ProgramVerdict key={data.id} data={j} original={data.needs_original} onAsk={ask} />}
      </div>
      {experience && (
        <>
          <hr className="band" />
          {experience}
        </>
      )}
      <hr className="band" />
      <ProgramSummary data={data} />
      {j?.alt && (
        <>
          <hr className="band" />
          <section className="section">
            <h2>대신 이건 지원할 수 있어요</h2>
            <StarContext value={star}>
              <NoticeCard item={merge(j.alt)} showSaved={false} />
            </StarContext>
          </section>
        </>
      )}
      {/* 담기를 미리 바꾼 값(data)이 아니라 받은 값(got)으로 그려, 담기가 저장되어 다시 받기 전에는 체크 상자가 없다.
          담기 전 응답의 done은 모두 거짓이고, 담기가 서버에 닿기 전의 체크는 not_saved가 되기 때문이다.
          반대로 해제는 미리 바꾼 값을 따라 바로 지운다. 해제 뒤의 체크도 not_saved가 된다 */}
      {'tasks' in got && (
        <>
          <hr className="band" />
          <ProgramTasks
            data={{ ...got, saved: got.saved && 'saved' in data && data.saved, tasks: got.tasks.map((t) => check.merge(got.id, t)) }}
            onCheck={(t) => check.toggle(got.id, t)}
          />
        </>
      )}
      {/* 마감이 지났으면 버튼 줄이 없고 공지 원문은 공지 요약의 링크로 연다(DIFF-265). 졸업생 응답에는 담기 칸이 없다 */}
      {'saved' in data && !data.closed && <ProgramActions data={data} onSave={(el) => star(data, el)} onApply={() => apply(data)} />}
      {j && <ProfileSheet me={me} onPreview={preview} onSaved={refresh} />}
    </main>
  )
}
