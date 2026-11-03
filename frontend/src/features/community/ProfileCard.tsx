import type { ReactNode } from 'react'
import type { Society } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import '../../styles/person.css'
import { CHEV } from '../account/fields/common.tsx'
import { STAR } from '../programs/NoticeCard.tsx'
import { SOCIETY_IMG } from './societies/index.ts'

// 프로필 카드(시안 v2 profCard): 파란 띠 위에 걸친 큰 사진, 이름, 한 줄 소개, 학적 한 줄, 그 아래 회색 칸.
// MY PAGE와 사람 프로필 창이 같이 쓴다. top은 사진 오른쪽(MY PAGE의 연필), children은 학적 아래(MY PAGE의 정보 추가),
// foot은 카드 맨 아래(편집 중의 취소·저장)다. rows의 세 번째 값이 있으면 칸 이름 아래에 내용을 두고(편집 중의 학회 칩),
// 그 값을 칸 이름(dt)의 id로 달아 칩 묶음이 칸 이름으로 읽히게 한다.
export type CardRow = [label: string, value: ReactNode, stackId?: string]

export function ProfileCard(p: {
  av: ReactNode
  name: string
  badge?: ReactNode
  intro: ReactNode
  sub: string
  extra?: ReactNode
  rows: CardRow[]
  top?: ReactNode
  children?: ReactNode
  foot?: ReactNode
}) {
  return (
    <section className="pc">
      <div className="pc-cover" aria-hidden="true" />
      <div className="pc-main">
        <div className="pc-top">
          {p.av}
          {p.top}
        </div>
        <b className="pc-name">
          {p.name}
          {p.badge}
        </b>
        {p.intro}
        <small className="pc-sub">{p.sub}</small>
        {p.extra}
        {p.children}
      </div>
      <dl className="pc-box">
        {p.rows.map(([k, v, stackId]) => (
          <div key={k} className={stackId ? 'stack' : undefined}>
            <dt id={stackId}>{k}</dt>
            <dd className={v ? undefined : 'none'}>{v || '입력 안 함'}</dd>
          </div>
        ))}
      </dl>
      {p.foot}
    </section>
  )
}

// 한 줄 소개. 비었으면 empty를 회색으로 둔다(MY PAGE '한 줄 소개를 적어 보세요', 남의 프로필 '아직 한 줄 소개가 없어요').
export const IntroLine = ({ text, empty }: { text: string | null | undefined; empty: string }) => (
  <p className={text ? 'pc-intro' : 'pc-intro none'}>{text || empty}</p>
)

// 소속 학회 칸: 학회 사진과 이름(무소속은 이름만). 비었으면 ''라 카드가 '입력 안 함'으로 둔다.
// 컴포넌트로 두면 빈 값도 참으로 읽혀 카드가 비었는지 모르므로 값을 돌려주는 함수다.
export function societyCell(society: Society | null | undefined): ReactNode {
  if (!society) return ''
  const img = SOCIETY_IMG[society]
  return (
    <>
      {img && <img className="pc-soc" src={img} alt="" />}
      {society}
    </>
  )
}

// 참여한 활동. 줄마다 카테고리 이름표와 제목, '›'이고 누르면 onOpen이다. 없으면 구역을 뺀다.
export function ActivitySection({
  items,
  onOpen,
}: {
  items: { id: number; title: string; category: string | null }[]
  onOpen: (id: number) => void
}) {
  if (!items.length) return null
  return (
    <section className="rp-sec">
      <h3>참여한 활동</h3>
      {items.map((a) => (
        <button type="button" key={a.id} className="rp-act" onClick={() => onOpen(a.id)}>
          <CategoryTag category={a.category} /> <span>{a.title}</span>
          {CHEV}
        </button>
      ))}
    </section>
  )
}

// 최근 리뷰. '★{점수}.0 · {프로그램 제목}'과 본문 두 줄이다. 없으면 구역을 뺀다.
export function RecentReviewSection({ items }: { items: { id: number; score: number; program_title: string; body: string }[] }) {
  if (!items.length) return null
  return (
    <section className="rp-sec">
      <h3>최근 리뷰</h3>
      {items.map((r) => (
        <div key={r.id} className="rp-rv">
          <small>
            {STAR}
            {`${r.score}.0 · ${r.program_title}`}
          </small>
          <p>{r.body}</p>
        </div>
      ))}
    </section>
  )
}
