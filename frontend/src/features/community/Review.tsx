import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { Link, useRouteLoaderData, type LoaderFunctionArgs } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED } from '../../api/errors.ts'
import type { Helpful, Me, ReviewDetail, Reviews } from '../../api/types.ts'
import { ConfirmDialog } from '../../components/ConfirmDialog.tsx'
import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/chat.css' // .sheet-menu·.sheet-item(메뉴 창)
import '../../styles/detail.css' // .detail·.detail-top·.section·.foot
import '../../styles/reviews.css'
import { CHEV } from '../account/fields/common.tsx'
import { toastMeError } from '../account/me.ts'
import { useRefreshScreen } from '../shell/nav.ts'
import { personText } from './person.tsx'
import { isFirstReview, reviewPts } from './reviewPts.ts'
import { Stars } from './Reviews.tsx'

// 리뷰 주소의 받기 함수(community 8-2절, 6-4절). 숫자가 아닌 번호는 reviewsLoader처럼 부르지 않고 404와 같게 던진다.
// 덜 채운 내 리뷰는 점수 안내에 쓰려고 그 활동의 리뷰 수를 한 번 더 받아 first(첫 리뷰인가)를 더한다(F85). 못 받으면 first는 거짓이다.
export type ReviewData = ReviewDetail & { first?: boolean }
export async function reviewLoader({ params }: LoaderFunctionArgs): Promise<ReviewData> {
  const id = params.id ?? ''
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'review_not_found', null)
  const review = await api<ReviewDetail>('GET', `/reviews/${id}`)
  if (!review.mine || review.complete || review.hidden) return review
  const first = await api<Reviews>('GET', `/programs/${review.program.id}/reviews`).then(
    (d) => isFirstReview(d.review_count, true),
    () => false,
  )
  return { ...review, first }
}

// 시안 konnect_ui.html:2946(HEART_IC), 1953(I.more)
const HEART = (
  <svg className="rv-heart" viewBox="0 0 24 24" aria-hidden="true">
    <path d="M12 20.5s-7.5-4.6-7.5-10.2C4.5 7.4 6.7 5.5 9.1 5.5c1.3 0 2.3.6 2.9 1.6.6-1 1.6-1.6 2.9-1.6 2.4 0 4.6 1.9 4.6 4.8 0 5.6-7.5 10.2-7.5 10.2z" />
  </svg>
)
const MORE = (
  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <circle cx="5" cy="12" r="1.8" />
    <circle cx="12" cy="12" r="1.8" />
    <circle cx="19" cy="12" r="1.8" />
  </svg>
)

// 없는 리뷰, 지운 리뷰, 남이 쓴 숨긴 리뷰(6-1절 표). 보이지 않게 된 프로그램의 리뷰는 program_not_found라 들지 않는다.
export const isGone = (e: unknown) => e instanceof ApiError && e.status === 404 && e.code === 'review_not_found'

type Props = { data: ReviewData; onBack: () => void; onCountsChanged: () => void }

// 리뷰(community 3-3절, 시안 konnect_ui.html:2766-2784). 위의 뒤로·제목 틀은 shell이다. 남의 리뷰는 '도움이 됐어요'와 그 오른쪽
// '더보기'(→ 리뷰 메뉴 창, 3-4절)이고, 본인 리뷰는 아래 '삭제'(→ 삭제 창, 3-6절)와 '수정'이다. 숨긴 본인 리뷰는 '삭제'만이다(DIFF-329).
export function ReviewScreen({ data: r, onBack, onCountsChanged }: Props) {
  const [helped, setHelped] = useState({ on: r.helped_by_me, count: r.helpful_count })
  const saving = useRef(false)
  const menu = useSheet('review-menu')
  const delSheet = useSheet('review-delete')
  const refresh = useRefreshScreen()
  const me = useRouteLoaderData('root') as Me | null | undefined
  // 리뷰 화면이 붙을 때의 계정 번호. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정이 낸 도움이 됐어요·신고·삭제를 새 번호로 보내지 않는다(6-5~6-7절).
  const [meId] = useState(me?.id)
  // 지웠다(이미 지워진 리뷰였어도 같다). 삭제 창이 닫힌 뒤 이전 화면으로 간다. 창의 기록을 먼저 빼야 리뷰 앞 화면으로 간다
  // (대화방의 거절과 같다).
  const [gone, setGone] = useState(false)
  const back = useEffectEvent(onBack)
  useEffect(() => {
    if (gone && !delSheet.open) back()
  }, [gone, delSheet.open])

  // 도움이 됐어요·신고가 실패했다. 다른 곳에서 지웠거나 숨긴 리뷰면 화면을 다시 받아 찾을 수 없는 화면을 보이고(6-1절 표),
  // 그 밖(보이지 않게 된 프로그램의 program_not_found 포함)은 공통 저장 실패 문구다. 409 account_changed는 계정 토스트뿐이다.
  const failed = (e: unknown) => {
    if (isGone(e)) void refresh()
    else toastMeError(e, SAVE_FAILED)
  }

  // 화면을 먼저 바꾸고(수 ±1) 저장하며, 저장하지 못하면 되돌린다. 토스트는 없고 받은 수로 맞춘다(3-3절).
  // 저장하는 동안 다시 누른 것은 무시한다(마감 알림 스위치와 같다. 보낸 순서와 도착 순서가 달라 어긋나지 않게).
  async function flip() {
    if (saving.current) return
    saving.current = true
    const was = helped
    setHelped({ on: !was.on, count: was.count + (was.on ? -1 : 1) })
    try {
      const got = await api<Helpful>(was.on ? 'DELETE' : 'PUT', `/reviews/${r.id}/helpful`, { query: { me_id: meId } })
      setHelped({ on: got.helped_by_me, count: got.helpful_count })
    } catch (e) {
      setHelped(was)
      failed(e)
    } finally {
      saving.current = false
    }
  }

  // 메뉴 창을 닫고 신고한다. 그 화면에 머문다(3-4절).
  const report = () => {
    menu.close()
    api('POST', `/reviews/${r.id}/report`, { query: { me_id: meId } }).then(() => toast('신고를 접수했어요. 운영팀이 확인할게요'), failed)
  }

  // 삭제 창이 부른다. 이미 지워진 리뷰면 지운 것과 같아 토스트 없이 창을 닫고 돌아간다. 그 밖의 실패는 공통 저장 실패
  // 문구를 띄우고 던져 창을 그대로 둔다(ConfirmDialog).
  const remove = async () => {
    try {
      await api('DELETE', `/reviews/${r.id}`, { query: { me_id: meId } })
    } catch (e) {
      if (isGone(e)) return setGone(true)
      toastMeError(e, SAVE_FAILED)
      throw e
    }
    toast('리뷰를 삭제했어요')
    onCountsChanged()
    setGone(true)
  }

  const who = personText(r.author, { grad: true })
  const title = r.mine ? '내가 남긴 리뷰' : r.author ? `${who.name} 님의 경험` : '탈퇴한 사용자의 경험'
  return (
    <main className="detail">
      <div className="detail-top">
        <Link className="text-btn rv-to-prog" to={`/programs/${r.program.id}`}>
          {r.program.title}
          {CHEV}
        </Link>
        <h2 className="title rv-title">{title}</h2>
        {r.verified && <span className="vf-tag">✓ 참여 인증</span>}
        {r.hidden && <span className="rv-hidden">운영팀이 숨긴 리뷰예요 · 다른 사람에게 보이지 않아요</span>}
        {/* 탈퇴한 사람이면 참여 시기만이다 */}
        <p className="rv-who">{[r.term, who.info].filter(Boolean).join(' · ')}</p>
      </div>
      <div className="rv-hero">
        {/* 화면 읽기는 별 그림의 이름으로 만족도를 읽는다 */}
        <b aria-hidden="true">{r.score.toFixed(1)}</b>
        <div>
          <Stars n={r.score} />
          <small>{r.recommend ? '후배에게 추천해요' : '후배에게 추천하지 않아요'}</small>
        </div>
      </div>
      <div className="section rv-sec">
        <h3>실제 활동 내용</h3>
        <p className="rv-body">{r.body}</p>
        {r.tip && (
          <div className="rv-tip">
            <b>지원서·면접 준비 팁</b>
            <p>{r.tip}</p>
          </div>
        )}
        {/* 숨긴 리뷰는 고칠 수 없어 안내하지 않는다 */}
        {r.mine && !r.complete && !r.hidden && (
          <p className="rv-pts">
            {[!r.term && '참여 시기', !r.tip && '지원서·면접 준비 팁'].filter(Boolean).join('와 ')}까지 채우면 랭킹 점수 {reviewPts(r.first === true)}점을 받아요
          </p>
        )}
        <p className="rv-note">
          {r.term && `${r.term} 기준 `}개인의 경험이에요. 올해 요건과 일정은 공지 원문에서 확인하세요.
        </p>
        {!r.mine && (
          <div className="rv-acts">
            <button type="button" className="rv-help" aria-pressed={helped.on} onClick={flip}>
              {HEART}
              도움이 됐어요 · {helped.count}
            </button>
            <button type="button" className="icon-btn" aria-label="더보기" onClick={() => menu.show()}>
              {MORE}
            </button>
          </div>
        )}
      </div>
      {r.mine && (
        <div className="foot foot-row">
          <button type="button" className="cta weak danger" onClick={() => delSheet.show()}>
            삭제
          </button>
          {!r.hidden && (
            // 저장하면 수정 화면이 이 기록으로 돌아온다(ReviewEdit.tsx)
            <Link className="cta rv-cta" to={`/reviews/${r.id}/edit`} state={{ fromReview: true }}>
              수정
            </Link>
          )}
        </div>
      )}
      <Sheet name="review-menu" title="리뷰 메뉴">
        <div className="sheet-menu">
          <button type="button" className="sheet-item danger" onClick={report}>
            신고하기
          </button>
        </div>
        <button type="button" className="cta weak" onClick={menu.close}>
          닫기
        </button>
      </Sheet>
      <ConfirmDialog
        name="review-delete"
        title="리뷰를 삭제할까요?"
        message="삭제한 리뷰는 되돌릴 수 없어요"
        confirmLabel="삭제"
        danger
        onConfirm={remove}
      />
    </main>
  )
}
