import { useState } from 'react'
import type { PersonField } from '../../api/types.ts'
import '../../styles/mypage.css' // .av-img·.av-def(동그라미 사진)

// 사람 표시(community 3절). 사람 정보는 '{학과} {nn}학번'이고, grad를 주는 곳(리뷰·선배 목록·랭킹·후배 카드)에서만 졸업생 뒤에 ' 졸업'을 붙인다.
export function personText(p: PersonField, { grad = false } = {}): { name: string; info: string } {
  if (!p) return { name: '탈퇴한 사용자', info: '' }
  if ('anon' in p) return { name: '익명 후배', info: '후배의 요청으로 이름을 가렸어요' }
  const year = `${String(p.adm_year).slice(2)}학번`
  const info = p.department ? `${p.department} ${year}` : year
  return { name: p.name, info: grad && p.role === 'alumni' ? `${info} 졸업` : info }
}

// 졸업생 학과 연혁(시안 v2 deptAt). 경영정보학부는 입학년도에 따라 그 시절 이름으로 보인다. 입학년도가 없거나 다른 학과는 그대로다.
export function deptAt(dept: string, year: number | null | undefined) {
  if (dept !== '경영정보학부' || !year) return dept
  return year < 1998 ? '정보관리학과' : year < 2004 ? '정보관리학부' : year < 2010 ? '비즈니스IT전공' : dept
}

// 응답 정보 글(community 4-5절). 없는 칸(null)은 뺀다. 둘 다 없으면 서버가 resp를 null로 준다.
export function respText(r: { days: number | null; accept_rate: number | null }) {
  const days = r.days != null && `보통 ${r.days}일 안에 답해요`
  const rate = r.accept_rate != null && `요청 수락률 ${r.accept_rate}%`
  return [days, rate].filter(Boolean).join(' · ')
}

// 동그라미 사진. photo_url이 있으면 주소 앞부분을 붙인 그림, 없거나 받지 못하면 기본 사람 아이콘이다(이름 첫 글자를 쓰지 않는다).
// 날짜는 세지 않는다(서버가 2026-11-06 전에는 null을 준다). /api/ 밖의 주소는 다른 출처일 수 있어 쓰지 않는다(MyPage와 같다).
// 이름이 늘 옆에 있으므로 그림은 꾸밈(alt 빈 값)이다. .av-img·.av-def에는 크기가 없어 className으로 꼭 준다.
// MY PAGE는 내 사진 주소만 넘긴다({photo_url}).
export function Avatar({ person, className }: { person: PersonField | { photo_url: string | null }; className: string }) {
  const url = person && 'photo_url' in person ? person.photo_url : null
  const src = url?.startsWith('/api/') ? import.meta.env.BASE_URL + url.slice(1) : null
  const [broken, setBroken] = useState<string>() // 받지 못한 그림 주소
  if (src && src !== broken) return <img className={`av-img ${className}`} src={src} alt="" onError={() => setBroken(src)} />
  return (
    <span className={`av-def ${className}`} aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="currentColor">
        <circle cx="12" cy="8" r="4.5" />
        <path d="M3 21c0-4.4 4-7 9-7s9 2.6 9 7z" />
      </svg>
    </span>
  )
}
