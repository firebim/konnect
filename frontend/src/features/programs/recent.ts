// 최근 검색어(programs 3-2절). 그 기기의 브라우저에만 두고 서버로 보내지 않는다(DIFF-267).
// localStorage가 막혀도(사생활 보호 창, 저장 공간 꽉 참) 화면은 돈다. 못 읽으면 처음 값이고 못 쓰면 지금 화면에만 남는다.
export type Recent = { auto: boolean; items: string[] }

const PREFIX = 'konnect:recent:'
const MAX = 10

// 사람 번호(내 정보의 id)마다 칸이 따로다. 자동저장은 처음에 켜져 있다(처리방침 본문 제2조).
export function loadRecent(id: number | undefined): Recent {
  try {
    const r = JSON.parse(localStorage.getItem(PREFIX + id) ?? 'null')
    if (typeof r?.auto === 'boolean' && Array.isArray(r.items) && r.items.every((q: unknown) => typeof q === 'string')) return r
  } catch {
    // 막혔거나 망가졌으면 처음 값이다.
  }
  return { auto: true, items: [] }
}

export function storeRecent(id: number | undefined, r: Recent) {
  try {
    localStorage.setItem(PREFIX + id, JSON.stringify(r))
  } catch {
    // 막혔으면 지금 화면에만 남는다.
  }
}

// 같은 검색어는 맨 위로 올리고 10개를 넘으면 오래된 것을 지운다. 빈 검색어나 자동저장 꺼짐은 그대로다.
export function addRecent(r: Recent, query: string): Recent {
  const q = query.trim()
  if (!q || !r.auto) return r
  return { ...r, items: [q, ...r.items.filter((x) => x !== q)].slice(0, MAX) }
}

// 지운 검색어를 같은 자리에 되살린다(PLAN-877). 되돌리기 전에 같은 검색어를 다시 저장했으면 그 줄을 옮긴다.
export function restoreRecent(r: Recent, i: number, q: string): Recent {
  const items = r.items.filter((x) => x !== q)
  items.splice(i, 0, q)
  return { ...r, items: items.slice(0, MAX) }
}

// 앱이 열려 있는 동안의 최근 검색어. 홈이 사라진 뒤에도(토스트의 되돌리기) 고칠 수 있게 메모리에 두고, 바꿀 때만
// 그 기기에 적는다. 사람 번호가 바뀌면 그 사람 칸을 새로 읽는다.
let mine: { id: number | undefined; r: Recent } | undefined
const listeners = new Set<() => void>()
export const subscribeRecent = (f: () => void) => {
  listeners.add(f)
  return () => listeners.delete(f)
}

export function getRecent(id: number | undefined): Recent {
  if (!mine || mine.id !== id) mine = { id, r: loadRecent(id) }
  return mine.r
}

export function changeRecent(id: number | undefined, f: (r: Recent) => Recent) {
  const before = getRecent(id)
  const r = f(before)
  if (r === before) return
  mine = { id, r }
  storeRecent(id, r)
  listeners.forEach((l) => l())
}

// 다른 탭이 최근 검색어를 바꾸거나 지우면(key가 null이면 통째로 비움) 메모리를 버리고 그 기기에서 새로 읽는다.
window.addEventListener('storage', (e) => {
  if (e.key !== null && !e.key.startsWith(PREFIX)) return
  mine = undefined
  listeners.forEach((l) => l())
})

// 그 기기의 최근 검색어를 사람마다 모두 지운다. 졸업생으로 앱을 열 때(App의 맨 위 loader)와 탈퇴한 뒤(F39) 부른다(DIFF-268).
export function clearRecentSearches() {
  mine = undefined
  try {
    for (const k of Object.keys(localStorage)) if (k.startsWith(PREFIX)) localStorage.removeItem(k)
  } catch {
    // 막혔으면 지울 것도 없다.
  }
}
