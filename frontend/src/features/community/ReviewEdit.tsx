import { useEffect, useEffectEvent, useId, useRef, useState, type ChangeEvent } from 'react'
import { useLocation, useNavigate, useRouteLoaderData, type LoaderFunctionArgs } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED } from '../../api/errors.ts'
import type { Me, ReviewDetail, Reviews } from '../../api/types.ts'
import { Select } from '../../components/Select.tsx'
import { toast } from '../../components/Toast.tsx'
import { canGoBack } from '../../lib/history.ts'
import { shrink } from '../../lib/image.ts'
import '../../styles/detail.css' // .detail·.foot
import '../../styles/person.css' // .area
import '../../styles/reviews.css'
import { Chips } from '../account/fields/common.tsx'
import { toastMeError } from '../account/me.ts'
import { thisYear } from '../account/validate.ts'
import { STAR } from '../programs/NoticeCard.tsx'
import { useRefreshScreen } from '../shell/nav.ts'
import { isGone } from './Review.tsx'
import { FIRST_REVIEW_PTS, isFirstReview, reviewPts } from './reviewPts.ts'

// 쓰기면 review가 null이고, mine은 그 묶음의 내 리뷰다(6-3절 my_review_id·my_review_hidden).
// first는 그 활동의 첫 리뷰인지다. 점수 안내(15점·10점)에만 쓰고, 고칠 리뷰는 그 활동의 리뷰 수에서 빼고 센다(F85).
export type ReviewEditData = {
  program: ReviewDetail['program']
  review: ReviewDetail | null
  mine: { id: number; hidden: boolean } | null
  first: boolean
}

// 리뷰 쓰기(/reviews/new?program=)·수정(/reviews/:id/edit) 주소의 받기 함수(community 8-2절, 3-5절).
// 숫자가 아닌 식별자는 reviewLoader처럼 부르지 않고 404와 같게 던진다.
export async function reviewEditLoader({ params, request }: LoaderFunctionArgs): Promise<ReviewEditData> {
  if (params.id !== undefined) {
    if (!/^\d+$/.test(params.id)) throw new ApiError(404, 'review_not_found', null)
    const review = await api<ReviewDetail>('GET', `/reviews/${params.id}`)
    // 활동의 리뷰 수를 못 받아도 점수 안내만 10점으로 두고 수정 화면은 연다
    const first = await api<Reviews>('GET', `/programs/${review.program.id}/reviews`).then(
      (d) => isFirstReview(d.review_count, !review.hidden),
      () => false,
    )
    return { program: review.program, review, mine: null, first }
  }
  const id = new URL(request.url).searchParams.get('program') ?? ''
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'program_not_found', null)
  const r = await api<Reviews>('GET', `/programs/${id}/reviews`)
  return {
    program: r.program,
    review: null,
    mine: r.my_review_id === null ? null : { id: r.my_review_id, hidden: r.my_review_hidden },
    first: isFirstReview(r.review_count, false),
  }
}

const REC = ['네', '아니요'] as const
const SEASONS = ['1학기', '여름방학', '2학기', '겨울방학'] as const
// 참여 시기는 '2026-1학기' 모양으로 저장한다. 이 모양이 아닌 옛 글은 칩에 나타내지 못한다
const TERM = /^(\d{4})-(1학기|여름방학|2학기|겨울방학)$/
const YEARS = 10 // 올해부터 몇 해 전까지 고르나
// 실제 활동 내용의 최소 글자 수. 서버(reviews.py Body)와 같게 앞뒤 공백을 빼고 코드 포인트 하나를 한 글자로 센다
const BODY_MIN = 15

// photo는 내 정보의 features.photo다(2026-11-06부터 참이고 그때만 참여 인증 칸이 보인다, 3-5절).
type Props = { data: ReviewEditData; photo: boolean; onCountsChanged: () => void }

// 리뷰 쓰기·수정(community 3-5절, 시안 konnect_ui.html:2786-2805). 위의 뒤로·제목 틀은 shell이다.
export function ReviewEditScreen({ data, photo, onCountsChanged }: Props) {
  const r = data.review
  const navigate = useNavigate()
  const refresh = useRefreshScreen()
  const me = useRouteLoaderData('root') as Me | null | undefined
  // 쓰기·수정 화면이 붙을 때의 계정 번호. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정이 쓴 글과 사진을 새 번호로 보내지 않는다(6-3절, 6-5절, 6-9절).
  const [meId] = useState(me?.id)
  // 리뷰 화면의 '수정'으로 왔다(Review.tsx가 state에 싣는다).
  const fromReview = (useLocation().state as { fromReview?: boolean } | null)?.fromReview === true
  const parsed = TERM.exec(r?.term ?? '')
  const [year, setYear] = useState(parsed ? +parsed[1] : thisYear())
  const [season, setSeason] = useState<string | null>(parsed?.[2] ?? null)
  const [touched, setTouched] = useState(false) // 학기 칩을 눌렀나. 옛 글은 칩을 누르기 전에는 그대로 보낸다(연도만 바꾼 것은 시기가 아니다)
  const [score, setScore] = useState(r?.score ?? 0)
  const [body, setBody] = useState(r?.body ?? '')
  const [tip, setTip] = useState(r?.tip ?? '')
  const [recommend, setRecommend] = useState<boolean | null>(r?.recommend ?? null)
  const [proof, setProof] = useState<File>() // 고른 참여 인증 사진. 리뷰를 저장한 뒤 올린다
  const [busy, setBusy] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const id = useId()

  // 리뷰 화면으로 지금 기록을 바꿔 쓴다(3-5절). 그 리뷰 화면의 '수정'으로 왔고 그 기록이 이 문서의 것이면 그 기록으로
  // 돌아간다. 바꿔 쓰면 기록에 같은 리뷰가 둘이 되어, 지운 뒤 지운 리뷰로 돌아간다(F49).
  const toReview = (to: number) =>
    void (fromReview && to === r?.id && canGoBack() ? navigate(-1) : navigate(`/reviews/${to}`, { replace: true }))
  // 그 묶음의 내 리뷰로 바꿔 연다. 숨기지 않았으면 그 수정(토스트와 함께), 숨긴 리뷰뿐이면 리뷰 화면이다(3-5절).
  const moveTo = (to: number, edit: boolean) => {
    if (!edit) return toReview(to)
    toast('이 활동에는 이미 리뷰를 썼어요. 쓴 리뷰를 고칠 수 있어요')
    void navigate(`/reviews/${to}/edit`, { replace: true })
  }
  // 쓰기인데 그 묶음에 내 리뷰가 있거나, 고칠 수 없는 리뷰(숨긴 리뷰, 남의 리뷰)의 수정 주소면 바꿔 연다.
  // loader의 replace는 앞 화면의 기록을 바꿔 쓰므로, 화면에 들어온 뒤 옮긴다.
  const away = data.mine ? { to: data.mine.id, edit: !data.mine.hidden } : r && (r.hidden || !r.mine) ? { to: r.id, edit: false } : null
  const leave = useEffectEvent(() => away && moveTo(away.to, away.edit))
  // 개발 모드(StrictMode)는 이 효과를 두 번 돌린다. 두 번 돌아가거나 토스트가 두 번 뜨지 않게 한 번만 옮긴다.
  const moved = useRef(false)
  useEffect(() => {
    if (moved.current) return
    moved.current = true
    leave()
  }, [])

  async function save() {
    setBusy(true)
    const term = r?.term && !parsed && !touched ? r.term : season ? `${year}-${season}` : ''
    const sent = { term, score, recommend, body, tip }
    let saved: ReviewDetail
    try {
      saved = r
        ? await api<ReviewDetail>('PATCH', `/reviews/${r.id}`, { body: { me_id: meId, ...sent } })
        : await api<ReviewDetail>('POST', '/reviews', { body: { me_id: meId, program_id: data.program.id, ...sent } })
    } catch (e) {
      setBusy(false)
      if (e instanceof ApiError && e.code === 'review_exists') {
        const d = e.detail as { review_id: number; hidden: boolean }
        return moveTo(d.review_id, !d.hidden)
      }
      // 다른 곳에서 지운 리뷰면 화면을 다시 받아 찾을 수 없는 화면이다(6-1절 표).
      if (isGone(e)) return void refresh()
      return toastMeError(e, SAVE_FAILED) // 409 account_changed는 계정 토스트뿐이다. 글은 그대로 두고 화면도 바꾸지 않는다
    }
    const did = r ? '수정했어요' : '등록했어요'
    toast((await putProof(saved.id)) ? `리뷰를 ${did}` : `리뷰는 ${did}. 인증 사진은 올리지 못했어요. 리뷰 수정에서 다시 올려 주세요`)
    onCountsChanged()
    toReview(saved.id)
  }

  // 고른 사진을 긴 변 2048px JPEG로 다시 그려 올린다(6-9절, 시안과-다른-것 82번). 수료증 글자가 읽히는 크기다.
  // 고르지 않았으면 참이고, 어떤 오류든 거짓이다(리뷰는 이미 저장됐다, DIFF-327).
  async function putProof(review: number) {
    if (!proof) return true
    try {
      // accept는 고르는 창의 거름일 뿐이라(PC의 '모든 파일') 다시 본다.
      if (proof.type !== 'image/jpeg' && proof.type !== 'image/png') return false
      await api<null>('PUT', `/reviews/${review}/proof`, { query: { me_id: meId }, body: await shrink(proof, 2048) })
      return true
    } catch {
      return false
    }
  }

  if (away) return null
  function pick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    e.target.value = '' // 같은 파일을 다시 골라도 바뀌게
    if (file) setProof(file)
  }
  const ok = score && [...body.trim()].length >= BODY_MIN && recommend !== null
  // 고르는 연도는 올해부터 YEARS개. 저장된 연도가 그 밖이어도 고를 수 있게 넣는다
  const years = [...new Set([...Array.from({ length: YEARS }, (_, i) => thisYear() - i), year])].sort((a, b) => b - a)
  return (
    <main className="detail rv-edit">
      <div className="detail-top">
        <p className="label">{data.program.dept}</p>
        <h2 className="title rv-title">{data.program.title}</h2>
        <p className="rv-pts">
          참여 인증을 뺀 모든 항목을 채우면 랭킹 점수 {reviewPts(data.first)}점을 받아요{data.first && `(첫 리뷰 보너스 ${FIRST_REVIEW_PTS}점 포함)`}. 한 활동에는
          리뷰를 하나만 쓸 수 있어요
        </p>
      </div>
      <div className="field">
        <span className="label" id={`${id}t`}>
          참여 시기 (선택)
        </span>
        <Select
          className="input"
          title="참여 연도"
          aria-label="참여 연도"
          options={years.map((y) => ({ value: y, label: String(y) }))}
          value={year}
          onChange={setYear}
        />
        {/* 고른 칩을 다시 누르면 고르지 않은 것으로 돌아간다 */}
        <Chips
          options={SEASONS}
          picked={season ? [season] : []}
          onPick={(s) => {
            setSeason(s === season ? null : s)
            setTouched(true)
          }}
          labelledBy={`${id}t`}
        />
      </div>
      <div className="field">
        <span className="label">만족도{score > 0 && ` · ${score}점`}</span>
        {/* 브라우저의 라디오라 방향키로 고른다. 동그라미는 숨기고 별을 그린다 */}
        <div className="star-input" role="radiogroup" aria-label="만족도">
          {[1, 2, 3, 4, 5].map((n) => (
            <label key={n} className={n <= score ? 'on' : undefined}>
              <input type="radio" name={`${id}s`} aria-label={`${n}점`} checked={n === score} onChange={() => setScore(n)} />
              {STAR}
            </label>
          ))}
        </div>
      </div>
      <div className="field">
        <label htmlFor={`${id}b`}>실제 활동 내용</label>
        <textarea
          className="area"
          id={`${id}b`}
          rows={5}
          maxLength={2000}
          placeholder="무엇을 했는지, 기대와 달랐던 점은 무엇인지 적어 주세요"
          aria-describedby={`${id}h`}
          value={body}
          onChange={(e) => setBody(e.target.value)}
        />
        <p className="label" id={`${id}h`}>
          {BODY_MIN}자 이상 적어 주세요
        </p>
      </div>
      <div className="field">
        <label htmlFor={`${id}p`}>지원서·면접 준비 팁</label>
        <textarea
          className="area"
          id={`${id}p`}
          rows={4}
          maxLength={1000}
          placeholder="지원을 준비하는 후배에게 도움이 될 내용을 적어 주세요"
          value={tip}
          onChange={(e) => setTip(e.target.value)}
        />
      </div>
      <div className="field">
        <span className="label" id={`${id}r`}>
          후배에게 추천해요
        </span>
        <Chips
          options={REC}
          picked={recommend === null ? [] : [recommend ? '네' : '아니요']}
          onPick={(v) => setRecommend(v === '네')}
          labelledBy={`${id}r`}
        />
      </div>
      {/* 이미 배지를 받은 리뷰는 칸 대신 배지만 보인다. 숨긴 파일 칸은 키보드로 갈 수 없어 버튼으로 연다 */}
      {photo &&
        (r?.verified ? (
          <div>
            <span className="vf-tag">✓ 참여 인증</span>
          </div>
        ) : (
          <div className="field">
            <span className="label">참여 인증 (선택)</span>
            <button type="button" className="proof-btn" aria-describedby={`${id}n`} onClick={() => fileInput.current?.click()}>
              {proof ? '✓ 인증 사진을 올렸어요 · 다시 고르기' : '수료증이나 합격 메일 사진 올리기'}
            </button>
            <input ref={fileInput} type="file" accept="image/jpeg,image/png" hidden onChange={pick} />
            <p className="label" id={`${id}n`}>
              인증하면 리뷰에 ‘✓ 참여 인증’ 배지가 붙어요. 사진은 확인한 뒤 바로 지워요
            </p>
          </div>
        ))}
      <div className="foot">
        <button type="button" className="cta" disabled={!ok || busy} onClick={save}>
          {r ? '수정 완료' : '리뷰 등록'}
        </button>
      </div>
    </main>
  )
}
