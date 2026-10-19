import { afterEach, expect, test, vi } from 'vitest'
import { addRecent, changeRecent, clearRecentSearches, getRecent, loadRecent, restoreRecent, storeRecent, subscribeRecent } from './recent.ts'

// 최근 검색어 저장 규칙(front.md F23 ②, programs 3-2절)
afterEach(() => {
  vi.unstubAllGlobals()
  clearRecentSearches()
  localStorage.clear()
})

const START = { auto: true, items: [] }
const ON = { auto: true, items: ['인턴', '근로장학'] }

test('앞뒤 빈칸을 빼고 맨 위에 저장하고, 같은 검색어는 맨 위로 올린다', () => {
  expect(addRecent(ON, ' 해외 ')).toEqual({ auto: true, items: ['해외', '인턴', '근로장학'] })
  expect(addRecent(ON, '근로장학')).toEqual({ auto: true, items: ['근로장학', '인턴'] })
})

test('10개를 넘으면 오래된 것을 지운다', () => {
  const ten = Array.from({ length: 10 }, (_, i) => `검색어 ${i}`)
  expect(addRecent({ auto: true, items: ten }, '새것').items).toEqual(['새것', ...ten.slice(0, 9)])
})

test('빈 검색어나 자동저장 꺼짐은 저장하지 않는다', () => {
  expect(addRecent(ON, '  ')).toBe(ON)
  const off = { auto: false, items: [] }
  expect(addRecent(off, '인턴')).toBe(off)
})

test('되돌리기는 같은 자리에 되살린다. 그사이 같은 검색어를 저장했어도 겹치지 않고 10개를 넘지 않는다', () => {
  expect(restoreRecent(ON, 1, '해외').items).toEqual(['인턴', '해외', '근로장학'])
  expect(restoreRecent({ auto: true, items: ['해외', '인턴'] }, 1, '해외').items).toEqual(['인턴', '해외'])
  const ten = Array.from({ length: 10 }, (_, i) => `검색어 ${i}`)
  expect(restoreRecent({ auto: true, items: ten }, 3, '해외').items).toHaveLength(10)
})

test('사람마다 localStorage의 konnect:recent:<사람 번호>에 두고, 처음에는 자동저장이 켜져 있고 비었다', () => {
  expect(loadRecent(7)).toEqual(START)
  storeRecent(7, ON)
  expect(JSON.parse(localStorage.getItem('konnect:recent:7')!)).toEqual(ON)
  expect(loadRecent(7)).toEqual(ON)
  expect(loadRecent(8)).toEqual(START)
})

test('적힌 값이 망가졌으면 처음 값이다', () => {
  for (const bad of ['망가짐', '{"auto":true}', '{"auto":"예","items":[]}', '{"auto":true,"items":[{}]}']) {
    localStorage.setItem('konnect:recent:7', bad)
    expect(loadRecent(7)).toEqual(START)
  }
})

test('localStorage가 막혀도 오류를 내지 않는다', () => {
  vi.stubGlobal('localStorage', undefined)
  expect(loadRecent(7)).toEqual(START)
  expect(() => storeRecent(7, ON)).not.toThrow()
  expect(() => clearRecentSearches()).not.toThrow()
})

test('clearRecentSearches()는 그 기기의 최근 검색어를 사람마다 모두 지우고 다른 칸은 둔다', () => {
  storeRecent(7, ON)
  storeRecent(8, ON)
  localStorage.setItem('konnect:other', '1')
  clearRecentSearches()
  expect(Object.keys(localStorage)).toEqual(['konnect:other'])
})

test('앱이 열려 있는 동안 메모리에 두고 바꿀 때만 그 기기에 적으며, 사람 번호가 바뀌면 그 사람 칸을 새로 읽는다', () => {
  storeRecent(8, ON)
  expect(getRecent(7)).toEqual(START)
  expect(localStorage.getItem('konnect:recent:7')).toBeNull()
  changeRecent(7, (r) => addRecent(r, '해외'))
  expect(loadRecent(7).items).toEqual(['해외'])
  expect(getRecent(8)).toEqual(ON)
})

test('localStorage가 막혀도 앱이 열려 있는 동안은 바꾼 값이 남는다', () => {
  vi.stubGlobal('localStorage', undefined)
  changeRecent(7, (r) => addRecent(r, '해외'))
  expect(getRecent(7).items).toEqual(['해외'])
})

test('clearRecentSearches()는 메모리에 든 값도 버린다', () => {
  changeRecent(7, (r) => addRecent(r, '해외'))
  vi.stubGlobal('localStorage', undefined)
  clearRecentSearches()
  expect(getRecent(7)).toEqual(START)
})

test('다른 탭이 최근 검색어를 바꾸거나 지우면 그 기기에서 새로 읽고 화면에 알린다', () => {
  changeRecent(7, (r) => addRecent(r, '해외'))
  const seen = vi.fn()
  const off = subscribeRecent(seen)
  // 다른 탭이 적거나 지운 것처럼 기기의 값만 바꾸고 storage 이벤트를 보낸다.
  storeRecent(7, ON)
  window.dispatchEvent(new StorageEvent('storage', { key: 'konnect:other' }))
  expect(getRecent(7).items).toEqual(['해외'])
  window.dispatchEvent(new StorageEvent('storage', { key: 'konnect:recent:7' }))
  expect(getRecent(7)).toEqual(ON)
  localStorage.clear()
  window.dispatchEvent(new StorageEvent('storage', { key: null }))
  expect(getRecent(7)).toEqual(START)
  expect(seen).toHaveBeenCalledTimes(2)
  off()
})
