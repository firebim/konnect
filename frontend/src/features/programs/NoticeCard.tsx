import { useContext, useId } from 'react'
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
const STAR_LINE = <svg {...svg} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round"><path d="M12 3.2l2.7 5.6 6.1.8-4.5 4.3 1.1 6.1L12 17.1l-5.4 2.9 1.1-6.1-4.5-4.3 6.1-.8z" /></svg>
const EYE = <svg {...svg} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></svg>

// 홈 목록의 프로그램 카드 하나(programs 3-4절). 누르면 상세로 가는 링크다.
// showSaved: 관심 탭이면 조회 수 옆에 담은 인원도 보인다(PLAN-313). onOpen: 카드를 열 때(가운데 클릭으로 새 탭에 열 때도).
// shortcut: 오른쪽 클릭 메뉴나 휴대폰에서 길게 눌러 새 탭으로 여는 길은 알 수 없어 onOpen을 부르지 않는다.
export function NoticeCard({ item: p, showSaved, onOpen }: { item: ProgramItem; showSaved: boolean; onOpen?: () => void }) {
  const statusId = useId()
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
      {/* 정보 입력 필요와 확인 필요는 카드에서 '담당자 문의 필요' 하나다(DIFF-050).
          안내 공지는 지원 상태 줄이 없고, 조건 없는 공지는 회색이다(결정 2026-10-24-fewer-check-verdicts). */}
      {p.verdict !== 'guide' && (
        <div className="pc-status" id={statusId}>
          {p.verdict === 'ok' ? (
            <span className="st-badge ok">{CHECK}지원 가능</span>
          ) : p.verdict === 'applies' ? (
            // 조건을 모두 충족한 안내 공지(10/25 사용자, 시안과-다른-것)
            <span className="st-badge ok">{CHECK}나에게 해당</span>
          ) : p.verdict === 'no' ? (
            <>
              <span className="st-badge no">{X}지원 불가</span>
              <span className="st-why">{p.reason}</span>
            </>
          ) : p.verdict === 'no_conds' ? (
            <span className="st-badge none">
              <i aria-hidden="true">–</i>공지에 지원 조건 없음
            </span>
          ) : (
            <span className="st-badge check">
              <i aria-hidden="true">?</i>담당자 문의 필요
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

// 별로 담기(programs 3-7절). 목록 카드, 맞춤 추천 카드, 대신 지원 카드가 같이 쓴다(3-1절 '목록 카드의 별과 같다', PLAN-322).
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
