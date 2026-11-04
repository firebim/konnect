// 달력에 직접 추가한 내 일정·할 일(v2-1106 11-6절, 시안 v2 myCal). 이 기기의 브라우저에만 두고 서버·DB·알림에 보내지 않는다(시안과-다른-것 107번).
// localStorage가 막혀도(사생활 보호 창, 저장 공간 꽉 참) 화면은 돈다. 못 읽으면 빈 목록이고 못 쓰면 지금 화면에만 남는다.

// 색: 기본 회색과 활동 카테고리 색 여섯 가지(달력 막대와 같은 --f-키 색). [키, 색 이름, 같은 색의 카테고리](시안 v2 CAL_COLORS)
export const CAL_COLORS = [
  ['mine', '회색', ''],
  ['sch', '노랑', '장학'],
  ['job', '주황', '취업·인턴'],
  ['intl', '초록', '국제교류'],
  ['club', '파랑', '교내활동'],
  ['acad', '보라', '학사·전공'],
  ['kor', '분홍', '한국어·문화'],
] as const
export type CalColor = (typeof CAL_COLORS)[number][0]

// date는 'YYYY-MM-DD', time은 일정만 'HH:MM'이고 없으면 빈 값이다. done은 할 일만 쓴다.
export type MyCalItem = { id: string; kind: 'event' | 'todo'; title: string; date: string; time: string; color: CalColor; done: boolean }

export const MY_CAL_MAX = 100
const PREFIX = 'konnect:my-cal:'

const isItem = (m: Partial<MyCalItem> | null): m is MyCalItem =>
  typeof m?.id === 'string' &&
  (m.kind === 'event' || m.kind === 'todo') &&
  typeof m.title === 'string' &&
  typeof m.date === 'string' &&
  /^\d{4}-\d{2}-\d{2}$/.test(m.date) &&
  typeof m.time === 'string' &&
  CAL_COLORS.some(([k]) => k === m.color) &&
  typeof m.done === 'boolean'

// 사람 번호(내 정보의 id)마다 칸이 따로다. 모양이 틀린 줄은 버린다.
export function loadMyCal(id: number): MyCalItem[] {
  try {
    const list = JSON.parse(localStorage.getItem(PREFIX + id) ?? '[]')
    if (Array.isArray(list)) return list.filter(isItem)
  } catch {
    // 막혔거나 망가졌으면 빈 목록이다.
  }
  return []
}

// 앱이 열려 있는 동안의 목록. 달력이 사라진 뒤에도(토스트의 되돌리기) 고칠 수 있게 메모리에 두고, 바꿀 때만 그 기기에 적는다(recent.ts와 같다).
let mem: { id: number; list: MyCalItem[] } | undefined
const listeners = new Set<() => void>()
export const subscribeMyCal = (f: () => void) => {
  listeners.add(f)
  return () => {
    listeners.delete(f)
  }
}

export function getMyCal(id: number): MyCalItem[] {
  if (!mem || mem.id !== id) mem = { id, list: loadMyCal(id) }
  return mem.list
}

export function changeMyCal(id: number, f: (list: MyCalItem[]) => MyCalItem[]) {
  const list = f(getMyCal(id))
  mem = { id, list }
  try {
    localStorage.setItem(PREFIX + id, JSON.stringify(list))
  } catch {
    // 막혔으면 지금 화면에만 남는다.
  }
  listeners.forEach((l) => l())
}

// 다른 탭이 바꾸거나 지우면(key가 null이면 통째로 비움) 메모리를 버리고 그 기기에서 새로 읽는다.
window.addEventListener('storage', (e) => {
  if (e.key !== null && !e.key.startsWith(PREFIX)) return
  mem = undefined
  listeners.forEach((l) => l())
})

// 탈퇴할 때 그 사람 칸을 지운다(11-6절). 로그아웃으로는 지우지 않는다.
export function clearMyCal(id: number) {
  if (mem?.id === id) mem = undefined
  try {
    localStorage.removeItem(PREFIX + id)
  } catch {
    // 막혔으면 지울 것도 없다.
  }
  listeners.forEach((l) => l())
}

// 그날 것을 시간 순으로. 시간이 없는 것(할 일, 시간 없는 일정)이 앞이다(시안 v2 mineOn).
export const mineOn = (list: MyCalItem[], date: string) => list.filter((m) => m.date === date).sort((a, b) => a.time.localeCompare(b.time))
