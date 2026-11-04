import { useContext, useEffect, useId, useState } from 'react'
import { Link } from 'react-router'
import type { ProgramItem } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { DDay } from '../../components/DDay.tsx'
import '../../styles/card.css'
import { StarContext } from './save.ts'

// 그림은 시안의 것이다(konnect_ui.html:1555, 1955-1963).
const svg = { viewBox: '0 0 24 24', 'aria-hidden': true } as const
export const CHECK = <svg {...svg} fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5L20 7" /></svg>
export const X = <svg {...svg} fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"><path d="M6 6l12 12M18 6L6 18" /></svg>
export const STAR = <svg {...svg} fill="currentColor"><path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z" /></svg>
export const STAR_LINE = <svg {...svg} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round"><path d="M12 3.2l2.7 5.6 6.1.8-4.5 4.3 1.1 6.1L12 17.1l-5.4 2.9 1.1-6.1-4.5-4.3 6.1-.8z" /></svg>
const EYE = <svg {...svg} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></svg>

// 판정 알약의 이름(결정 2026-10-26-card-verdict-wording). 카드와 상세가 같은 말을 쓴다. 원문을 못 읽은 확인 필요와
// 조건을 찾지 못한 공지는 '원문 확인 필요', 내 정보가 빈 것은 '정보 입력 필요', 공지 조건을 판단 못 한 것만 '담당자 문의 필요'다.
const NAMES = {
  ok: '지원 가능',
  applies: '나에게 해당', // 조건을 모두 충족한 안내 공지(10/25 사용자, 시안과-다른-것)
  no: '지원 불가',
  need_info: '정보 입력 필요',
  no_conds: '원문 확인 필요',
  check: '담당자 문의 필요',
  guide: '', // 안내 공지는 알약을 그리지 않는다
} as const
export type VerdictName = (typeof NAMES)[keyof typeof NAMES] | '원문 확인 필요'
export const verdictName = (verdict: ProgramItem['verdict'], needsOriginal: boolean): VerdictName =>
  verdict === 'check' && needsOriginal ? '원문 확인 필요' : NAMES[verdict]
const CARD_TONE: Record<VerdictName, string> = {
  '지원 가능': 'ok',
  '나에게 해당': 'ok',
  '지원 불가': 'no',
  // 정보만 넣으면 풀리니 희망적인 파랑, 학생이 직접 알아봐야 하는 둘은 주황(10/26 사용자, 시안과-다른-것 99번)
  '정보 입력 필요': 'info',
  '담당자 문의 필요': 'check',
  '원문 확인 필요': 'check',
  '': 'none',
}

// '담당자 문의 필요' 알약의 까닭 한 줄(시안 v2 checkWhy): 내 정보로 판단할 수 없는 조건의 이름을 셋까지, 나머지는 '외 N개'
const checkWhy = (conds: string[]) =>
  `${conds.slice(0, 3).join(' · ')}${conds.length > 3 ? ` 외 ${conds.length - 3}개` : ''} 조건은 내 정보로 판단할 수 없어요. 담당자에게 확인해 보세요`

// 홈 목록의 프로그램 카드 하나(programs 3-4절). 누르면 상세로 가는 링크다.
// showSaved: 관심 탭이면 조회 수 옆에 담은 인원도 보인다(PLAN-313). onOpen: 카드를 열 때(가운데 클릭으로 새 탭에 열 때도).
// shortcut: 오른쪽 클릭 메뉴나 휴대폰에서 길게 눌러 새 탭으로 여는 길은 알 수 없어 onOpen을 부르지 않는다.
export function NoticeCard({ item: p, showSaved, onOpen }: { item: ProgramItem; showSaved: boolean; onOpen?: () => void }) {
  const statusId = useId()
  const name = verdictName(p.verdict, p.needs_original)
  // 조건 이름이 있는 '담당자 문의 필요'만 말풍선이 있다. 마우스를 올리거나 누르거나 Tab으로 오면 보인다(card.css)
  const tipId = `${statusId}-tip`
  const why = name === '담당자 문의 필요' ? p.check_conds : []
  // Esc로 닫는다(WCAG 1.4.13 닫기). 마우스를 다시 올리거나 Tab으로 다시 오면 풀려서 다시 뜬다. 닫힘은 모든 카드에 걸리지만 올리지 않은 카드는 올릴 때 풀린다
  const [esc, setEsc] = useState(false)
  const hasTip = why.length > 0
  useEffect(() => {
    if (!hasTip) return
    const on = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setEsc(true)
    }
    addEventListener('keydown', on)
    return () => removeEventListener('keydown', on)
  }, [hasTip])
  const reopen = () => setEsc(false)
  return (
    <div className={p.verdict === 'no' ? 'pcard off' : 'pcard'}>
      <SaveStar item={p} />
      {/* 지원 상태 줄은 링크 밖이라, 화면 읽기가 카드를 지날 때 판정도 읽도록 설명으로 잇는다.
          누르는 자리는 CSS가 카드 전체로 넓힌다(card.css). */}
      <Link
        to={`/programs/${p.id}`}
        className="row-hit"
        aria-describedby={p.verdict === 'guide' ? undefined : statusId}
        onClick={onOpen}
        onAuxClick={(e) => {
          if (e.button === 1) onOpen?.()
        }}
      >
        <span className="pc-cat">
          <CategoryTag category={p.category} />
          <DDay end={p.apply_end} closed={p.closed} place="card" untilFilled={p.until_filled} />
        </span>
        <span className="row-title">{p.title}</span>
        <span className="row-sub">{p.summary}</span>
      </Link>
      {/* 안내 공지는 지원 상태 줄이 없다(결정 2026-10-24-fewer-check-verdicts). 지원 불가의 이유는 카드에 보이지 않는다.
          다른 카드와 알약 높이가 같게(10/26 사용자, 시안과-다른-것 91번) */}
      {p.verdict !== 'guide' && (
        <div className="pc-status" id={statusId}>
          <span
            className={`st-badge ${CARD_TONE[name]}${why.length ? ' has-tip' : ''}`}
            tabIndex={why.length ? 0 : undefined}
            aria-describedby={why.length ? tipId : undefined}
            onMouseEnter={reopen}
            onFocus={reopen}
          >
            {p.verdict === 'ok' && CHECK}
            {name}
          </span>
          {why.length > 0 && (
            <span className={esc ? 'st-tip esc' : 'st-tip'} role="tooltip" id={tipId}>
              {checkWhy(why)}
            </span>
          )}
        </div>
      )}
      <div className="pc-foot">
        <span
          className="pc-stats"
          role="img"
          aria-label={`조회 ${p.views}명${showSaved ? `, 담은 인원 ${p.saved_count}명` : ''}`}
        >
          <span>
            {EYE}
            <b>{p.views}</b>
          </span>
          {showSaved && (
            <span>
              담은 인원 <b>{p.saved_count}</b>
            </span>
          )}
        </span>
      </div>
    </div>
  )
}

// 별로 담기(programs 3-7절). 목록 카드와 대신 지원 카드가 같이 쓴다(PLAN-322).
// 누른 처리는 홈·상세가 StarContext로 넘긴다.
export function SaveStar({ item: p }: { item: ProgramItem }) {
  const star = useContext(StarContext)
  return (
    <button
      type="button"
      className={p.saved ? 'pc-star on' : 'pc-star'}
      aria-pressed={p.saved}
      aria-label={`${p.title} ${p.saved ? '담기 해제' : '관심 프로그램에 담기'}`}
      onClick={(e) => star(p, e.currentTarget)}
    >
      {p.saved ? STAR : STAR_LINE}
    </button>
  )
}
