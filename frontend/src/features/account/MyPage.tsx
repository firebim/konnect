import { useId, useRef, useState, type ChangeEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import { SOCIETIES, type Career, type Gain, type Me, type Society, type Student } from '../../api/types.ts'
import { ConfirmDialog } from '../../components/ConfirmDialog.tsx'
import { useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import { shrink } from '../../lib/image.ts'
import '../../styles/mypage.css'
import { Avatar } from '../community/person.tsx'
import { IntroLine, ProfileCard, societyCell } from '../community/ProfileCard.tsx'
import { askPush, pushEndpoint } from '../notify/push.ts'
import { clearRecentSearches } from '../programs/recent.ts'
import { useRefreshScreen } from '../shell/nav.ts'
import { working } from './fields/Alumni.tsx'
import { CHEV, Chips, GROUP_ICON, REQ } from './fields/common.tsx'
import { LANG_TYPES } from './fields/Grades.tsx'
import { catName } from './fields/Profile.tsx'
import { ACCOUNT_CHANGED, toastMeError } from './me.ts'
import { PolicySheet } from './PolicySheet.tsx'
import { itemTitle, ProfileSheet, useProfileSheet, type Patch, type ProfileItem } from './ProfileSheet.tsx'
import { TermsSheet, type TermsArgs } from './TermsSheet.tsx'

// 마이페이지의 account 부분(재학생 account 3-8절, 졸업생 3-9절, 8절, 시안 konnect_ui.html:2715-2735, 2474-2490).
// 배치와 다른 모듈의 칸은 shell 3-9절이다. 시안 v2부터 예전 마이페이지는 '내 정보 수정' 화면이고, MY PAGE는 프로필 카드다(front.md F77).

const firstAnd = (list: string[]) => (list.length > 1 ? `${list[0]} 외 ${list.length - 1}` : (list[0] ?? ''))

// 줄 오른쪽의 지금 값(3-8절 '값 모양'). 비었으면 ''이다.
const VALUES = {
  name: (_, me) => me.name ?? '',
  is_intl: (s) => (s.is_intl ? '유학생' : '내국인'),
  department: (_, me) => me.department ?? '',
  academic_status: (s) => s.academic_status ?? '',
  semesters_done: (s) => (s.semesters_done == null ? '' : `${s.semesters_done}학기 · ${s.grade}학년`),
  adm_year: (s) => (s.adm_year ? `${s.adm_year}학년도` : ''),
  gpa: (s) => (s.gpa == null ? '' : `${s.gpa.toFixed(2)} / 4.5`),
  credits: (s) => (s.credits == null ? '' : `${s.credits}학점`),
  // 서버(JSONB)는 키 순서를 바꿔 주므로 칸의 순서대로 잇는다.
  langs: (s) =>
    LANG_TYPES.filter((t) => s.langs[t])
      .map((t) => `${t} ${s.langs[t]}`)
      .join(' · '),
  // '아직 없어요'(0)는 시안대로 빈 값처럼 보인다.
  topik: (s) => (s.topik ? `${s.topik}급` : ''),
  income: (s) => (s.income ? `${s.income}분위` : ''),
  scholarships: (s) => s.scholarships.join(', '),
  interests: (s) => firstAnd(s.interests.map(catName)),
} satisfies Record<string, (s: Student, me: Me) => string>

type Row = keyof typeof VALUES
export const infoValue = (me: Me, row: Row) => VALUES[row](me.student!, me)

// 묶음 넷(3-8절). 학적은 모두 필수다. 내국인은 어학 성적, 유학생은 TOPIK 줄이 보인다.
const GROUPS: [name: string, rows: Row[]][] = [
  ['학적', ['name', 'is_intl', 'department', 'academic_status', 'semesters_done', 'adm_year']],
  ['성적', ['gpa', 'credits', 'langs', 'topik']],
  ['장학', ['income', 'scholarships']],
  ['관심', ['interests']],
]
// 지원 조건 판단용 정보(opt_info)로 받는 묶음. 동의하지 않았으면 빈 값 대신 '동의 안 함'이다(DIFF-233).
const OPT_INFO = ['성적', '장학']

const PHOTO_FAILED = '사진을 올리지 못했어요. JPEG·PNG로 올려 주세요'

// 사진을 올리지 못했을 때(3-8절). 서버가 그림을 받지 않았으면(bad_image·too_large) PHOTO_FAILED, 그 밖의 오류는 공통 안내다
// (409 account_changed는 다른 탭에서 계정이 바뀐 것이라 그 안내다, 6-10절).
function photoFailed(e: unknown) {
  if (e instanceof ApiError && (e.code === 'bad_image' || e.code === 'too_large')) toast(PHOTO_FAILED)
  else toastMeError(e)
}

// 머리(3-8절, 3-9절). 학과가 없으면(INT-019) 시안대로 '학과 미입력'이다. 졸업생의 학번은 입학년도 끝 두 자리다.
// 사진은 photo_url에 주소 앞부분을 붙인 그림이고, 없거나 받지 못하면 기본 사람 아이콘이다(6-10절).
// features.photo가 참일 때(2026-11-06부터)만 사진을 누르거나 '사진 바꾸기'로 고르고, 올린 사진이 있으면 '기본 이미지로'다.
// 올리거나 지운 뒤에는 내 정보를 다시 받는다.
export function ProfileHead({ me }: { me: Me }) {
  const s = me.student
  const a = me.alumni
  const dept = me.department ?? '학과 미입력'
  const sub = a
    ? `${dept} ${String(a.adm_year).slice(2)}학번 · ${a.grad_year}년 ${a.grad_term}월 졸업`
    : `${dept} · ${s!.grade}학년${s!.is_intl ? ' · 유학생' : ''}`
  const refresh = useRefreshScreen()
  const inputId = useId()
  const input = useRef<HTMLInputElement>(null)
  const pickBtn = useRef<HTMLButtonElement>(null)
  const busy = useRef(false)
  const [broken, setBroken] = useState<string>() // 받지 못한 그림 주소
  // 2026-11-06 전에는 모두 기본 사람 아이콘이다(3-8절). /api/ 밖의 주소는 다른 출처일 수 있어 쓰지 않는다.
  const src = me.features.photo && me.photo_url?.startsWith('/api/') ? import.meta.env.BASE_URL + me.photo_url.slice(1) : null
  const av =
    src && src !== broken ? (
      <img className="av-img pf-av" src={src} alt="내 프로필 사진" onError={() => setBroken(src)} />
    ) : (
      <span className="av-def pf-av" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="currentColor">
          <circle cx="12" cy="8" r="4.5" />
          <path d="M3 21c0-4.4 4-7 9-7s9 2.6 9 7z" />
        </svg>
      </span>
    )

  // 올리기·지우기는 한 번에 하나다. 처리하는 동안 다시 누르거나 고른 것은 무시한다(서버에 남는 사진이 마지막 것과 어긋나지 않게).
  async function once(job: () => Promise<void>) {
    if (busy.current) return
    busy.current = true
    try {
      await job()
    } finally {
      busy.current = false
    }
  }
  async function put(body: Blob) {
    await api('PUT', '/me/photo', { body, query: { me_id: me.id } }) // 본문이 그림이라 me_id는 쿼리로 싣는다(6-10절)
    await refresh()
  }
  function pick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    e.target.value = '' // 같은 파일을 다시 골라도 바뀌게
    if (!file) return
    return once(async () => {
      let photo: Blob
      try {
        // accept는 고르는 창의 거름일 뿐이라(PC의 '모든 파일') 다시 본다. 긴 변 1024px JPEG로 다시 그린다(시안과-다른-것 79번).
        if (file.type !== 'image/jpeg' && file.type !== 'image/png') throw new Error(file.type)
        photo = await shrink(file, 1024)
      } catch {
        return toast(PHOTO_FAILED)
      }
      try {
        await put(photo)
        toast('프로필 사진을 바꿨어요')
      } catch (err) {
        photoFailed(err)
      }
    })
  }
  // 확인 창 없이 바로 지우고, '되돌리기'는 지우기 전에 받아 둔 그 그림을 다시 올린다. 받지 못했거나 그림이 아니면(주소 넘기기가
  // 틀려 index.html이 온 것) '되돌리기' 없이 지운다. 지우면 이 버튼이 사라지므로 초점을 '사진 바꾸기'로 옮긴다.
  // 토스트는 다시 받은 뒤에 띄운다. 먼저 띄우면 다시 받는 동안 누른 '되돌리기'가 처리 중에 걸려 버려진다.
  function reset() {
    return once(async () => {
      const prev = await fetch(src!, { credentials: 'same-origin', signal: AbortSignal.timeout(15_000) })
        .then((r) => (r.ok && r.headers.get('Content-Type')?.startsWith('image/') ? r.blob() : null))
        .catch(() => null)
      try {
        await api('DELETE', '/me/photo', { query: { me_id: me.id } })
        pickBtn.current?.focus()
        await refresh()
        toast('기본 이미지로 바꿨어요', prev ? { label: '되돌리기', onClick: () => once(() => put(prev).catch(photoFailed)) } : undefined)
      } catch (err) {
        toastMeError(err)
      }
    })
  }

  return (
    <div className="pf-head">
      {me.features.photo ? (
        <label className="pf-photo" htmlFor={inputId}>
          {av}
          <span className="pf-cam" aria-hidden="true">
            {CAMERA}
          </span>
          <input id={inputId} ref={input} type="file" accept="image/jpeg,image/png" hidden onChange={pick} />
        </label>
      ) : (
        av
      )}
      <div>
        <b>{me.name}</b>
        <small>{sub}</small>
        {me.features.photo && (
          <span className="pf-photo-acts">
            {/* 숨긴 파일 칸의 label은 키보드로 갈 수 없어 버튼으로 연다 */}
            <button ref={pickBtn} type="button" className="text-btn" onClick={() => input.current?.click()}>
              사진 바꾸기
            </button>
            {src && (
              <button type="button" className="text-btn" onClick={reset}>
                기본 이미지로
              </button>
            )}
          </span>
        )}
      </div>
    </div>
  )
}

// 시안 konnect_ui.html의 I.camera
const CAMERA = (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round">
    <path d="M4 7.5h3l1.6-2.5h6.8L17 7.5h3a1 1 0 011 1V19a1 1 0 01-1 1H4a1 1 0 01-1-1V8.5a1 1 0 011-1z" />
    <circle cx="12" cy="13.2" r="3.6" />
  </svg>
)

// 내 정보 묶음. 줄을 누르면 그 항목 창이고(동의하지 않은 [선택] 항목은 동의 본문 창이 먼저), 저장하거나 동의하면
// 보낸 칸과 함께 onReload를 부른다. 연 쪽은 내 정보와 gain을 다시 받고, 신분(is_intl)이 있으면 홈 걸러 보기를 비운다.
// 빈 값은 그 칸을 입력하면 판정되는 수이고, 0이거나 키가 없으면 '입력 안 함'이다(PLAN-895, programs 6-7절).
export function InfoGroups({ me, gain, onReload }: { me: Me; gain: Gain; onReload: (saved: Patch) => void }) {
  const open = useProfileSheet(me)
  const hidden = me.student!.is_intl ? 'langs' : 'topik'
  return (
    <>
      {GROUPS.map(([name, rows]) => (
        <div key={name} className="set-group">
          <h2>
            {GROUP_ICON[name]}
            {name}
          </h2>
          {rows
            .filter((r) => r !== hidden)
            .map((r) => {
              const off = !me.consents.opt_info && OPT_INFO.includes(name)
              const v = off ? '' : infoValue(me, r)
              const n = gain.by_field[r]
              const empty = off ? '동의 안 함' : n ? `입력하면 ${n}건 판정` : '입력 안 함'
              return (
                <button key={r} type="button" className="set-row" onClick={() => open(r)}>
                  <span>
                    {itemTitle(r)}
                    {name === '학적' && REQ}
                  </span>
                  <span className={v ? 'set-val' : 'set-val none'}>{v || empty}</span>
                  {CHEV}
                </button>
              )
            })}
        </div>
      ))}
      <ProfileSheet me={me} onSaved={onReload} />
    </>
  )
}

// 경력 한 줄(3-9절, 시안 konnect_ui.html:2147-2151): '지금 상태 · 업종 · 직무 · 연차'이고 직무가 둘이면 '·'로 잇는다. '기타'는 적은
// 글이다. 재직 중·창업 또는 프리랜서가 아니면 지금 상태만이고, 지금 상태가 없으면 ''이다.
function careerLine(c: Career | null) {
  if (!c?.status || !working(c.status)) return c?.status ?? ''
  const etc = (v: string | null, text: string | null) => (v === '기타' ? text : v)
  return [c.status, etc(c.industry, c.industry_etc), c.jobs.map((j) => etc(j, c.job_etc)).join('·'), c.years].filter(Boolean).join(' · ')
}

// 졸업생 줄(3-9절)과 프로필 묶음 줄. 누르면 그 항목 창이고(경력에 동의하지 않았으면 동의 본문 창이 먼저), 학과는 보기만 해서 '>' 없이 값만이고
// 눌러도 아무 일이 없다(DIFF-234). 두 묶음의 줄이 여는 항목 창(ProfileSheet)은 연 쪽이 한 번 그린다(같은 이름의 창을 둘 그리면 둘 다 열린다).
function AlumRow({ me, item, value, req = REQ, empty = '입력 안 함' }: { me: Me; item: ProfileItem; value: string; req?: ReactNode; empty?: string }) {
  const open = useProfileSheet(me)
  const inner = (
    <>
      <span>
        {itemTitle(item)}
        {req}
      </span>
      <span className={value ? 'set-val' : 'set-val none'}>{value || empty}</span>
    </>
  )
  return item === 'department' ? (
    <div className="set-row">{inner}</div>
  ) : (
    <button type="button" className="set-row" onClick={() => open(item)}>
      {inner}
      {CHEV}
    </button>
  )
}

// 내 정보 수정의 프로필 묶음(v2-1106.md 3-1절, 시안 v2 PF_GROUPS·alumProfileHtml). 재학생은 한 줄 소개·희망 진로·소속 학회이고,
// 졸업생은 희망 진로 줄이 없다(졸업생 카드는 희망 진로 대신 경력이다). 학회만 필수 별이다. 줄이 여는 항목 창은 연 쪽이 그린다.
export function ProfileGroup({ me }: { me: Me }) {
  return (
    <div className="set-group">
      <h2>
        {GROUP_ICON.프로필}프로필
      </h2>
      <AlumRow me={me} item="intro" value={me.intro ?? ''} req={null} />
      {me.role === 'student' && <AlumRow me={me} item="wish" value={me.wish ?? ''} req={null} />}
      <AlumRow me={me} item="society" value={me.society ?? ''} />
    </div>
  )
}

// 졸업생 학적 넷(3-9절). 둘로 나눈 것은 학적과 경력 사이에 community의 기록이 들어가서다(shell 3-9절).
export function AlumniAcademicGroup({ me }: { me: Me }) {
  const a = me.alumni!
  return (
    <div className="set-group">
      <h2>
        {GROUP_ICON.학적}학적
      </h2>
      <AlumRow me={me} item="name" value={me.name ?? ''} />
      <AlumRow me={me} item="department" value={me.department ?? ''} />
      <AlumRow me={me} item="alum_adm" value={`${a.adm_year}년`} />
      <AlumRow me={me} item="alum_grad" value={`${a.grad_year}년 ${a.grad_term}월`} />
    </div>
  )
}

// 졸업생 경력 한 줄(3-9절). 경력 정보(opt_career)에 동의하지 않았으면 값이 남아 있어도 '동의 안 함'이다(DIFF-233).
export function AlumniCareerGroup({ me }: { me: Me }) {
  const off = !me.consents.opt_career
  return (
    <div className="set-group">
      <h2>
        {GROUP_ICON.경력}경력
      </h2>
      <AlumRow
        me={me}
        item="career"
        value={off ? '' : careerLine(me.alumni!.career)}
        req={null}
        empty={off ? '동의 안 함' : '입력 안 함'}
      />
    </div>
  )
}

// 시안 v2 PENCIL_IC
const PENCIL = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M4 20h4L19 9l-4-4L4 16z" />
    <path d="M13.5 6.5l4 4" />
  </svg>
)

// 카드 편집 중의 값. meId는 연필을 누를 때의 계정 번호다(그 사이 계정이 바뀌어도 예전 계정의 값을 새 번호로 보내지 않는다, 6-7절).
type CardDraft = { meId: number; intro: string; wish: string; society: Society | null }

// MY PAGE 프로필 카드(시안 v2 me·profCard, v2-1106.md 3-1절). 사람 프로필 창과 같은 카드에 이름, 한 줄 소개, 학적 한 줄,
// 회색 칸(재학생은 희망 진로, 졸업생은 경력, 그리고 소속 학회)이다. 졸업생 경력은 경력 정보에 동의했을 때만 보인다.
// 연필을 누르면 카드 안에서 한 줄 소개·희망 진로 입력칸과 학회 칩으로 고치고 취소·저장이다. 졸업생 경력은 칸이 여럿이라
// '＋ 정보 추가'(내 정보 수정)에서 고친다. 저장은 PATCH /api/me 한 번이고, 학회는 빈 값으로 못 바꾸므로 골랐을 때만 싣는다.
// 저장하는 동안은 다시 누르거나 값을 바꿀 수 없다. 실패하면 편집을 그대로 둔다. 다른 화면으로 가면 고치던 것은 버린다.
export function MyProfileCard({ me, onReload }: { me: Me; onReload: () => unknown }) {
  const navigate = useNavigate()
  const socId = useId()
  const [draft, setDraft] = useState<CardDraft | null>(null)
  const [saving, setSaving] = useState(false)
  const a = me.alumni
  const dept = me.department ?? '학과 미입력'
  const year = (y: number | null) => (y ? ` ${String(y).slice(2)}학번` : '')
  const sub = a ? `${dept}${year(a.adm_year)} · ${a.grad_year}년 졸업 · 졸업생` : `${dept}${year(me.student!.adm_year)} · 재학생`
  const put = (p: Partial<CardDraft>) => !saving && setDraft((d) => d && { ...d, ...p })

  async function save() {
    if (!draft || saving) return
    setSaving(true)
    const body = {
      me_id: draft.meId,
      intro: draft.intro.trim(),
      ...(a ? {} : { wish: draft.wish.trim() }),
      ...(draft.society ? { society: draft.society } : {}),
    }
    try {
      await api('PATCH', '/me', { body })
    } catch (e) {
      toastMeError(e, e instanceof ApiError && e.status === 422 ? '입력한 값을 확인해 주세요' : SAVE_FAILED)
      setSaving(false)
      return
    }
    setSaving(false)
    setDraft(null)
    toast('프로필을 저장했어요')
    await onReload()
  }

  const career = a && me.consents.opt_career ? careerLine(a.career) : ''
  const wishRow: ReactNode = draft ? (
    <input
      className="input pc-in"
      aria-label="희망 진로"
      maxLength={30}
      placeholder="예: IT 기획, 데이터 분석가"
      value={draft.wish}
      readOnly={saving}
      onChange={(e) => put({ wish: e.target.value })}
    />
  ) : (
    me.wish
  )
  return (
    <ProfileCard
      av={<Avatar person={{ photo_url: me.features.photo ? me.photo_url : null }} className="pc-av" />}
      name={me.name ?? ''}
      intro={
        draft ? (
          <input
            className="input pc-in"
            aria-label="한 줄 소개"
            maxLength={40}
            placeholder="한 줄 소개 (예: 데이터로 문제를 푸는 경영정보학도)"
            value={draft.intro}
            readOnly={saving}
            onChange={(e) => put({ intro: e.target.value })}
          />
        ) : (
          <IntroLine text={me.intro} empty="한 줄 소개를 적어 보세요" />
        )
      }
      sub={sub}
      rows={[
        a ? ['경력', career] : ['희망 진로', wishRow],
        draft
          ? [
              '소속 학회',
              <Chips options={SOCIETIES} picked={draft.society ? [draft.society] : []} labelledBy={socId} onPick={(society) => put({ society })} />,
              socId,
            ]
          : ['소속 학회', societyCell(me.society)],
      ]}
      top={
        !draft && (
          <button
            type="button"
            className="icon-btn pc-edit"
            aria-label="프로필 편집"
            onClick={() => setDraft({ meId: me.id, intro: me.intro ?? '', wish: me.wish ?? '', society: me.society ?? null })}
          >
            {PENCIL}
          </button>
        )
      }
      foot={
        draft && (
          <div className="pc-btns">
            <button type="button" className="cta weak" disabled={saving} onClick={() => setDraft(null)}>
              취소
            </button>
            <button type="button" className="cta" disabled={saving} onClick={() => void save()}>
              저장
            </button>
          </div>
        )
      }
    >
      {!draft && (
        <button type="button" className="cta line pc-add" onClick={() => navigate('/me/profile')}>
          ＋ 정보 추가
        </button>
      )}
    </ProfileCard>
  )
}

// 마감 알림 스위치(3-8절). 전체를 한꺼번에 막는 값이다. 화면을 먼저 바꾸고 저장하며, 저장하지 못하면 되돌린다.
// 저장하고 다시 받는 동안은 바꾼 값을 보이고, 그 밖에는 내 정보의 값을 따른다. 저장하는 동안 다시 누른 것은 무시한다
// (보낸 순서와 도착 순서가 달라 화면과 서버가 어긋나지 않게). 켤 때는 휴대폰 알림 허락을 저장보다 먼저 묻고 기다리지 않는다
// (notify 3-7절).
export function DeadlineAlertGroup({ me, onReload }: { me: Me; onReload: () => unknown }) {
  const [saving, setSaving] = useState<boolean>()
  const on = saving ?? me.notify_deadline === true
  const noteId = useId()
  async function flip() {
    if (saving !== undefined) return
    const next = !on
    if (next) void askPush('deadline', me.id)
    setSaving(next)
    try {
      await api('PATCH', '/me', { body: { me_id: me.id, notify_deadline: next } })
      toast(next ? '마감 알림을 켰어요' : '마감 알림을 껐어요')
      await onReload()
    } catch (e) {
      toastMeError(e, SAVE_FAILED)
    } finally {
      setSaving(undefined)
    }
  }
  return (
    <div className="set-group">
      <h2>
        {GROUP_ICON.알림}알림
      </h2>
      <div className="set-row">
        <span>
          마감 알림<small id={noteId}>담은 프로그램의 마감 7일 전과 1일 전</small>
        </span>
        <button
          type="button"
          className="switch"
          role="switch"
          aria-checked={on}
          aria-label="마감 알림"
          aria-describedby={noteId}
          onClick={flip}
        />
      </div>
    </div>
  )
}

// 로그아웃(3-13절)·탈퇴(3-14절). 성공하면 창의 기록을 /login(시작 버튼이 보이는 스플래시)으로 바꿔 쓴다(shell 4-3절).
// 아래 마이페이지 기록은 남지만, 뒤로 와도 로그인이 풀려 맨 위 loader가 다시 /login으로 보낸다. 실패하면 창을 둔다.
// notify의 '마지막으로 연 알림함' 값(notify 8-2절 clearAlertSeen)은 /login에서 맨 위 loader가 지운다(front.md F63 ②).
// 이 기기의 휴대폰 알림 구독 주소를 담아 서버가 그 줄을 지운다(notify 3-9절). 구독하지 않았으면 {}다.
async function logout() {
  const endpoint = await pushEndpoint()
  try {
    await api<null>('POST', '/auth/logout', { body: endpoint ? { push_endpoint: endpoint } : {} })
  } catch (e) {
    toastApiError(e, '로그아웃하지 못했어요. 다시 시도해 주세요')
    throw e
  }
  return '/login'
}

// 그 기기의 최근 검색어는 보내기 전에 지운다(DIFF-268). 서버가 탈퇴를 끝낸 뒤 응답 전에 앱이 닫혀도 남지 않게 한다.
// 탈퇴하지 못하면 최근 검색어만 잃는다.
async function withdraw(meId: number, deleteReviews: boolean) {
  clearRecentSearches()
  try {
    await api<null>('POST', '/me/withdraw', { body: { me_id: meId, delete_reviews: deleteReviews } })
  } catch (e) {
    // 다른 탭에서 계정이 바뀌었다(6-9절). 지운 것이 없으니 창을 그대로 둔다.
    toastMeError(e)
    throw e
  }
  toast('탈퇴했어요')
  return '/login'
}

// 맨 아래 네 줄(3-8절). 모두 같은 모양이다(DIFF-202, DEC-949).
// onReload는 약관 및 정책 창에서 동의를 바꾼 뒤 내 정보를 다시 받는다.
export function PolicyRows({ me, onReload }: { me: Me; onReload: () => unknown }) {
  const terms = useSheet<TermsArgs>('terms')
  const policy = useSheet('policy')
  const logoutSheet = useSheet('logout')
  // 계정 번호는 창을 열 때 잡고, 누를 때 화면의 번호와 같을 때만 보낸다(6-9절). 누를 때 읽으면 그 사이 내 정보를 다시 받아
  // 바뀐 번호가 실리고, 기록 '앞으로'로 다시 연 창은 예전 번호를 들고 있다.
  const withdrawSheet = useSheet<{ me_id: number }>('withdraw')
  // '내 리뷰도 모두 지우기'(F44, 2026-11-06부터). 창이 닫히면 끈다. 기록 '앞으로'로 다시 열려도 꺼진 채다(처음엔 꺼짐).
  // 보내는 동안은 잠그고 닫혀도 끄지 않는다. 지운 리뷰는 되돌릴 수 없어 보이는 값이 보낸 값과 같아야 한다.
  const [deleteReviews, setDeleteReviews] = useState(false)
  const [sending, setSending] = useState(false)
  if (!withdrawSheet.open && deleteReviews && !sending) setDeleteReviews(false)
  async function confirmWithdraw() {
    const meId = withdrawSheet.args?.me_id
    if (meId !== me.id) {
      toast(ACCOUNT_CHANGED)
      throw new Error('account_changed') // 지운 것이 없으니 창을 그대로 둔다(ConfirmDialog가 잡는다)
    }
    setSending(true)
    try {
      return await withdraw(meId, deleteReviews)
    } catch (e) {
      setSending(false)
      throw e
    }
  }
  const rows: [string, () => void][] = [
    ['개인정보 처리방침', () => terms.show({ kind: 'privacy' })],
    ['약관 및 정책', () => policy.show()],
    ['로그아웃', () => logoutSheet.show()],
    ['탈퇴하기', () => withdrawSheet.show({ me_id: me.id })],
  ]
  return (
    <div className="set-group">
      {rows.map(([name, onClick]) => (
        <button key={name} type="button" className="set-row" onClick={onClick}>
          <span>{name}</span>
          {CHEV}
        </button>
      ))}
      <TermsSheet name="terms" />
      <PolicySheet me={me} onReload={onReload} />
      <ConfirmDialog
        name="logout"
        title="로그아웃할까요?"
        message="로그아웃하면 다시 로그인할 때까지 이 기기로 휴대폰 알림이 오지 않아요"
        confirmLabel="로그아웃"
        onConfirm={logout}
      />
      <ConfirmDialog
        name="withdraw"
        title="탈퇴할까요?"
        message={
          <>
            <p>
              탈퇴하면 계정과 내 정보가 바로 지워져요. 내가 쓴 리뷰는 '탈퇴한 사용자'로 남고, 탈퇴한 뒤에는 어느 리뷰가 내 것인지 찾을 수
              없어 지워 드릴 수 없어요
            </p>
            {me.features.delete_reviews ? (
              <label className="withdraw-reviews">
                내 리뷰도 모두 지우기
                <button
                  type="button"
                  className="switch"
                  role="switch"
                  aria-checked={deleteReviews}
                  aria-label="내 리뷰도 모두 지우기"
                  disabled={sending}
                  onClick={() => setDeleteReviews(!deleteReviews)}
                />
              </label>
            ) : (
              <p>리뷰를 지우려면 탈퇴하기 전에 마이페이지 &gt; 내 리뷰에서 직접 삭제해 주세요</p>
            )}
          </>
        }
        confirmLabel="탈퇴하기"
        danger
        onConfirm={confirmWithdraw}
      />
    </div>
  )
}
