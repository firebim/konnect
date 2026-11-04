import { useId, useRef, useState, type ReactNode } from 'react'
import { useLoaderData, useNavigate, useRouteLoaderData } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED } from '../../api/errors.ts'
import type { AlertItem, AlertKind, Alerts, Me } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { toast } from '../../components/Toast.tsx'
import { CATEGORIES } from '../../lib/category.ts'
import { daysAgo, relTime } from '../../lib/date.ts'
import { ACCOUNT_CHANGED, toastMeError } from '../account/me.ts'
import { useRefreshScreen } from '../shell/nav.ts'
import { askPush, pushState, type PushState } from './push.ts'
import '../../styles/alerts.css'

// 종류별 그림(시안 konnect_ui.html:2368, 3-1절). 새 메시지·새 질문·대화 연결은 채팅, 마감 알림은 종, 준비할 일은 체크, 새 프로그램은 별이다.
// 채팅은 Frame의 메뉴 아이콘과 같은 모양이다.
const CHAT = (
  <path d="M12 3.2c-5.3 0-9.5 3.4-9.5 7.7 0 2.3 1.2 4.3 3.2 5.7l-.8 3.9 4.2-2.2c.9.2 1.9.3 2.9.3 5.3 0 9.5-3.4 9.5-7.7S17.3 3.2 12 3.2z" />
)
const ICONS: Record<AlertKind, ReactNode> = {
  msg: CHAT,
  req: CHAT,
  acc: CHAT,
  // 문의·피드백 답(v2-1106.md 4절). 시안 v2에 그림이 없어 답장인 채팅 그림을 쓴다.
  feedback: CHAT,
  due: (
    <>
      <path d="M6 9a6 6 0 0112 0c0 5 2 6.5 2 6.5H4S6 14 6 9z" />
      <path d="M10 19a2 2 0 004 0" />
    </>
  ),
  task: <path d="M5 12l5 5L20 7" strokeWidth={3} />,
  rec: <path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z" fill="currentColor" stroke="none" />,
}

// 오늘(한국 시간)은 오늘 온 것, 이번 주는 오늘을 뺀 지난 6일, 지난 알림은 그 전이다(3-1절).
const GROUPS = ['오늘', '이번 주', '지난 알림']
const groupOf = (at: string) => {
  const days = daysAgo(at)
  return days <= 0 ? 0 : days < 7 ? 1 : 2
}

const EMPTY = {
  student: '관심 프로그램을 담으면 마감과 준비할 일을 여기서 알려드려요',
  alumni: '후배가 질문을 보내거나 메시지가 오면 여기서 알려드려요',
}

// 휴대폰 알림 상자의 안내(notify 3-5절). 켰으면(granted) 상자가 없다.
const PUSH_NOTES: Partial<Record<PushState, string>> = {
  ios: "아이폰은 Safari에서 공유 → '홈 화면에 추가'로 Konnect를 설치하면 휴대폰 알림을 받을 수 있어요",
  old_ios: 'iOS 16.4 이상에서 휴대폰 알림을 받을 수 있어요. 휴대폰을 업데이트해 주세요',
  unsupported: '이 브라우저에서는 휴대폰 알림을 받을 수 없어요. Chrome이나 Safari로 열어 주세요',
  denied: '휴대폰 알림이 차단돼 있어요. 휴대폰 설정에서 Konnect 알림을 허용해 주세요',
  default: '휴대폰 알림을 켜면 새 소식을 바로 알려드려요',
}

// 휴대폰 알림 상자(3-5절). '켜기'는 늘 허락을 묻고, 허락되면 저장 결과로 토스트를 고른다. 허락됐으면 저장이 실패해도
// 상자를 숨기고 앱을 다시 열 때 다시 저장한다. 막으면 차단 안내로 바뀌고, 창을 그냥 닫으면 그대로다.
function PushBox({ meId }: { meId: number }) {
  const [state, setState] = useState(pushState)
  const asking = useRef(false)
  const noteId = useId()
  const note = PUSH_NOTES[state]

  async function turnOn(button: HTMLElement) {
    if (asking.current) return
    asking.current = true
    const ok = await askPush('box', meId)
    asking.current = false
    if (ok !== undefined) toast(ok ? '휴대폰 알림을 켰어요' : '휴대폰 알림을 켜지 못했어요. 다시 시도해 주세요')
    const next = ok === undefined ? pushState() : 'granted'
    // 버튼이 사라지면 초점이 아직 거기 있을 때 화면 자리로 옮긴다(마감 알림 '켜기'와 같다).
    if (next !== 'default' && document.activeElement === button) document.getElementById('screen')?.focus()
    setState(next)
  }

  return (
    note && (
      <div className="al-off al-push">
        <span id={noteId}>{note}</span>
        {state === 'default' && (
          <button type="button" className="text-btn" aria-describedby={noteId} onClick={(e) => turnOn(e.currentTarget)}>
            켜기
          </button>
        )}
      </div>
    )
  )
}

// 알림함(notify 3-1절). 위의 뒤로·제목 틀은 shell이다. 처음 데이터는 loadAlerts()가 받는다.
export function AlertsPage() {
  const { items } = useLoaderData<Alerts>()
  const me = useRouteLoaderData('root') as Me
  const navigate = useNavigate()
  const refresh = useRefreshScreen()
  // 눌러서 읽음으로 바꾼 줄. 서버에 적기 전에 먼저 흰 바탕으로 바꾼다.
  const [opened, setOpened] = useState<string[]>([])
  const unread = (a: AlertItem) => !a.read && !opened.includes(a.key)
  const noteId = useId()
  // 저장하는 동안 다시 누른 것은 무시한다(마이페이지 스위치와 같다).
  const saving = useRef(false)
  // 마감 알림 '켜기'의 허락 묻기가 끝나면 휴대폰 알림 상자를 새로 그려 기기 상태를 다시 읽는다.
  const [pushBox, setPushBox] = useState(0)

  // 읽음 적기는 기다리지 않고, 못 적어도 토스트 없이 간다(3-3절). 다른 탭에서 계정이 바뀌어 거절당했을 때(409)만 계정 안내를
  // 띄운다. ApiError가 아닌 것은 코드 실수라 감추지 않는다.
  function open(a: AlertItem) {
    setOpened((keys) => [...keys, a.key])
    api<null>('POST', '/alerts/read', { body: { me_id: me.id, key: a.key } }).catch((e: unknown) => {
      if (!(e instanceof ApiError)) throw e
      if (e.code === 'account_changed') toast(ACCOUNT_CHANGED)
    })
    // 문의·피드백 답은 갈 곳이 없다(v2-1106.md 4절).
    if (a.link) void navigate(a.link)
  }

  // 마이페이지 마감 알림 스위치를 켠다(3-6절). 휴대폰 알림 허락은 저장보다 먼저 묻고 기다리지 않는다(3-7절).
  async function turnOn(button: HTMLElement) {
    if (saving.current) return
    saving.current = true
    void askPush('deadline', me.id).then(() => setPushBox((n) => n + 1))
    try {
      await api('PATCH', '/me', { body: { me_id: me.id, notify_deadline: true } })
      toast('마감 알림을 켰어요')
      // 누른 버튼이 사라지므로 초점이 아직 거기 있으면 화면 자리로 옮긴다. 그 사이 다른 곳으로 옮겼으면 두고 본다.
      if (document.activeElement === button) document.getElementById('screen')?.focus()
      await refresh()
    } catch (e) {
      toastMeError(e, SAVE_FAILED)
    } finally {
      saving.current = false
    }
  }

  return (
    <main>
      <PushBox key={pushBox} meId={me.id} />
      {me.role === 'student' && me.notify_deadline === false && (
        <div className="al-off">
          <span id={noteId}>마감 알림이 꺼져 있어요</span>
          <button type="button" className="text-btn" aria-describedby={noteId} onClick={(e) => turnOn(e.currentTarget)}>
            켜기
          </button>
        </div>
      )}
      {items.length === 0 ? (
        <div className="al-empty">
          <p>새 알림이 없어요</p>
          <p>{EMPTY[me.role]}</p>
        </div>
      ) : (
        GROUPS.map((name, i) => {
          const list = items.filter((a) => groupOf(a.at) === i)
          return (
            list.length > 0 && (
              <section key={name}>
                <h2 className="al-group">{name}</h2>
                <div className="al-list">
                  {list.map((a) => (
                    <button key={a.key} type="button" className={`al-row${unread(a) ? ' new' : ''}`} onClick={() => open(a)}>
                      {/* 파란 바탕만으로는 화면 읽기 프로그램이 알 수 없어 안 읽은 줄 앞에 읽히는 글을 둔다 */}
                      {unread(a) && <span className="al-unread">읽지 않음</span>}
                      {/* 종류 이름 그대로(rec, req)는 맞춤 추천(.rec)·필수 표시(.req)의 CSS와 겹쳐 al-을 붙인다 */}
                      <span className={`al-ic al-${a.kind}`} aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
                          {ICONS[a.kind]}
                        </svg>
                      </span>
                      <span className="al-main">
                        <span className="al-kind">{a.label}</span>
                        <span className="al-title">{a.title}</span>
                        <span className="al-sub">
                          {CATEGORIES.some((c) => c.key === a.category) && (
                            <>
                              <CategoryTag category={a.category} />
                              {' · '}
                            </>
                          )}
                          {a.sub}
                        </span>
                      </span>
                      <time className="al-time" dateTime={a.at}>
                        {relTime(a.at)}
                      </time>
                    </button>
                  ))}
                </div>
              </section>
            )
          )
        })
      )}
    </main>
  )
}
