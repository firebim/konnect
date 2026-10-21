import { useId, useRef, useState, type ReactNode } from 'react'
import { useLoaderData, useNavigate, useRouteLoaderData } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { AlertItem, AlertKind, Alerts, Me } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { toast } from '../../components/Toast.tsx'
import { CATEGORIES } from '../../lib/category.ts'
import { daysAgo, relTime } from '../../lib/date.ts'
import { useRefreshScreen } from '../shell/nav.ts'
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

  // 읽음 적기는 기다리지 않고, 못 적어도 토스트 없이 간다(3-3절). ApiError가 아닌 것은 코드 실수라 감추지 않는다.
  function open(a: AlertItem) {
    setOpened((keys) => [...keys, a.key])
    api<null>('POST', '/alerts/read', { body: { key: a.key } }).catch((e: unknown) => {
      if (!(e instanceof ApiError)) throw e
    })
    void navigate(a.link)
  }

  // 마이페이지 마감 알림 스위치를 켠다(3-6절). 휴대폰 알림 허락 묻기(askPush)는 F64 ②가 앞에 붙인다.
  async function turnOn(button: HTMLElement) {
    if (saving.current) return
    saving.current = true
    try {
      await api('PATCH', '/me', { body: { notify_deadline: true } })
      toast('마감 알림을 켰어요')
      // 누른 버튼이 사라지므로 초점이 아직 거기 있으면 화면 자리로 옮긴다. 그 사이 다른 곳으로 옮겼으면 두고 본다.
      if (document.activeElement === button) document.getElementById('screen')?.focus()
      await refresh()
    } catch (e) {
      toastApiError(e, SAVE_FAILED)
    } finally {
      saving.current = false
    }
  }

  return (
    <main>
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
