// 화면 넘기기 막대. 화면 하나는 주소와 가짜 응답 상황(frontend/src/mocks/index.ts의 ?mock=) 한 쌍이다.
// 상황이 같으면 앱 안에서 주소만 옮기고, 다르면 ?mock=을 바꿔 새로 연다(가짜 응답은 페이지를 열 때 상황을 읽는다).
// 목록에 없는 창·확인 창은 화면 안에서 눌러 연다. 운영 앱과 같은 코드라 모두 동작한다.
import { useEffect, useState } from 'react'
import type { DataRouter } from 'react-router'

type Screen = { name: string; path: string; mock?: string }

// 가짜 데이터의 식별자: 프로그램 41230(program.json), 리뷰 501(review.json), 대화방 9001(chat-room.json)
const P = '/programs/41230'
const GROUPS: [string, Screen[]][] = [
  [
    '처음 절차',
    [
      { name: '스플래시', path: '/login', mock: 'out' },
      { name: '재학생 온보딩', path: '/join', mock: 'onboarding' },
      { name: '졸업생 온보딩', path: '/join', mock: 'alumni,onboarding' },
    ],
  ],
  [
    '재학생',
    [
      { name: '홈', path: '/' },
      { name: '홈 (본인정보 입력 전)', path: '/', mock: 'locked' },
      { name: '홈 (관심 분야 안 고름)', path: '/', mock: 'noprefs' },
      { name: '프로그램 상세', path: P },
      { name: '참여 리뷰', path: `${P}/reviews` },
      { name: '선배에게 질문하기', path: `${P}/seniors` },
      { name: '리뷰', path: '/reviews/501' },
      // 기본 가짜 데이터에는 이 프로그램의 내 리뷰가 있어 수정으로 넘어가므로, 리뷰가 없는 상황으로 연다.
      { name: '리뷰 쓰기', path: `/reviews/new?program=41230`, mock: 'empty' },
      { name: '리뷰 수정 (내 리뷰)', path: '/reviews/501/edit', mock: 'mine' },
      { name: '달력', path: '/calendar' },
      { name: '채팅', path: '/chat' },
      { name: '대화방', path: '/chat/9001' },
      { name: '랭킹', path: '/ranking' },
      { name: '알림', path: '/alerts' },
      { name: '마이페이지', path: '/me' },
      { name: '마이페이지 ([선택] 동의 안 함)', path: '/me', mock: 'noconsent' },
      { name: '마이페이지 (사진 바꾸기 켜짐)', path: '/me', mock: 'photo' },
      { name: '내 리뷰', path: '/me/reviews' },
      { name: '경험 나누기', path: '/share' },
    ],
  ],
  [
    '졸업생',
    [
      { name: '경험 나누기', path: '/share', mock: 'alumni' },
      { name: '경험 나누기 (후배 여럿)', path: '/share', mock: 'alumni,many' },
      { name: '동문 정보 다시 묻기', path: '/share', mock: 'alumni,reask' },
      { name: '프로그램 상세', path: P, mock: 'alumni' },
      { name: '함께 경험한 사람', path: `${P}/seniors`, mock: 'alumni' },
      { name: '채팅', path: '/chat', mock: 'alumni' },
      { name: '랭킹', path: '/ranking', mock: 'alumni' },
      { name: '알림', path: '/alerts', mock: 'alumni' },
      { name: '마이페이지', path: '/me', mock: 'alumni' },
    ],
  ],
  [
    '대화방 상태',
    [
      { name: '받은 대화 요청', path: '/chat/9001', mock: 'received' },
      { name: '보낸 대화 요청', path: '/chat/9001', mock: 'sent' },
      { name: '미수락', path: '/chat/9001', mock: 'declined' },
      { name: '익명 질문, 상대가 나감', path: '/chat/9001', mock: 'left' },
      { name: '상대가 탈퇴함', path: '/chat/9001', mock: 'withdrawn' },
    ],
  ],
  [
    '빈 상태·그 밖',
    [
      { name: '참여 리뷰 없음', path: `${P}/reviews`, mock: 'empty' },
      { name: '선배 없음', path: `${P}/seniors`, mock: 'empty' },
      { name: '랭킹 빈 상태', path: '/ranking', mock: 'empty' },
      { name: '알림함 빈 상태', path: '/alerts', mock: 'empty' },
      { name: '내 리뷰 없음', path: '/me/reviews', mock: 'empty' },
      { name: '숨긴 내 리뷰', path: '/reviews/501', mock: 'hidden' },
      { name: '찾을 수 없는 화면', path: '/없는-주소' },
    ],
  ],
]
const ALL = GROUPS.flatMap(([group, list]) => list.map((s) => ({ ...s, group })))

const nowMock = () => new URLSearchParams(location.search).get('mock') ?? ''
const here = (router: DataRouter) => router.state.location.pathname + router.state.location.search

// 지금 화면: 상황과 주소가 모두 맞는 첫 줄. 화면 안에서 다른 곳으로 옮겼으면 없다(-1).
function indexOf(path: string) {
  const mock = nowMock()
  return ALL.findIndex((s) => (s.mock ?? '') === mock && decodeURI(s.path) === decodeURI(path))
}

function go(router: DataRouter, s: Screen) {
  const mock = s.mock ?? ''
  if (mock === nowMock()) void router.navigate(s.path)
  else location.href = `?mock=${mock}#${s.path}`
}

// 접은 상태는 상황을 바꿔 새로 열어도 남게 그 탭에 적어 둔다.
const FOLD = 'v2-nav-folded'
const folded = () => {
  try {
    return sessionStorage.getItem(FOLD) === '1'
  } catch {
    return false
  }
}

export function Nav({ router }: { router: DataRouter }) {
  const [path, setPath] = useState(() => here(router))
  const [open, setOpen] = useState(() => !folded())
  useEffect(() => router.subscribe(() => setPath(here(router))), [router])
  useEffect(() => {
    try {
      sessionStorage.setItem(FOLD, open ? '0' : '1')
    } catch {
      // 적지 못하면 이 페이지 동안만 접힌다.
    }
  }, [open])
  if (new URLSearchParams(location.search).get('nav') === 'off') return null
  const i = indexOf(path)
  if (!open)
    return (
      <button type="button" className="v2n-pill" onClick={() => setOpen(true)} aria-label="화면 넘기기 막대 펴기">
        ☰
      </button>
    )
  const step = (d: number) => go(router, ALL[(Math.max(i, 0) + d + ALL.length) % ALL.length])
  return (
    <div className="v2n" role="navigation" aria-label="화면 넘기기">
      <button type="button" onClick={() => step(-1)} aria-label="이전 화면">
        ‹
      </button>
      <select value={i} onChange={(e) => go(router, ALL[Number(e.target.value)])} aria-label="화면 고르기">
        {i < 0 && <option value={-1}>(목록 밖 화면)</option>}
        {GROUPS.map(([group]) => (
          <optgroup key={group} label={group}>
            {ALL.map((s, n) =>
              s.group === group ? (
                <option key={n} value={n}>
                  {n + 1}. {s.name}
                </option>
              ) : null,
            )}
          </optgroup>
        ))}
      </select>
      <button type="button" onClick={() => step(1)} aria-label="다음 화면">
        ›
      </button>
      <button type="button" onClick={() => setOpen(false)} aria-label="막대 접기">
        ✕
      </button>
    </div>
  )
}
