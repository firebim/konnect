import { afterEach, expect, test, vi } from 'vitest'
import { changeMyCal, clearMyCal, getMyCal, loadMyCal, mineOn, type MyCalItem } from './myCal.ts'

// 달력에 직접 추가한 내 일정·할 일의 저장 규칙(front.md F93, v2-1106 11-6절)
afterEach(() => {
  vi.unstubAllGlobals()
  clearMyCal(7)
  clearMyCal(8)
  localStorage.clear()
})

const item = (id: string, date: string, time = '', kind: MyCalItem['kind'] = 'event'): MyCalItem => ({ id, kind, title: `가짜 일정 ${id}`, date, time, color: 'mine', done: false })

test('사람 번호마다 konnect:my-cal:{id} 칸에 따로 둔다', () => {
  changeMyCal(7, (l) => [...l, item('a', '2026-10-28')])
  expect(JSON.parse(localStorage.getItem('konnect:my-cal:7')!)).toEqual([item('a', '2026-10-28')])
  expect(getMyCal(8)).toEqual([])
  expect(loadMyCal(7)).toEqual([item('a', '2026-10-28')])
})

test('없거나 망가졌거나 막혔으면 빈 목록이고, 모양이 틀린 줄은 버린다', () => {
  expect(loadMyCal(7)).toEqual([])
  localStorage.setItem('konnect:my-cal:7', '{망가짐')
  expect(loadMyCal(7)).toEqual([])
  localStorage.setItem('konnect:my-cal:7', JSON.stringify([item('a', '2026-10-28'), { ...item('b', '2026-10-29'), color: 'red' }, { id: 'c' }]))
  expect(loadMyCal(7)).toEqual([item('a', '2026-10-28')])
  vi.stubGlobal('localStorage', {
    getItem: () => {
      throw new Error('막힘')
    },
    setItem: () => {
      throw new Error('막힘')
    },
  })
  expect(loadMyCal(7)).toEqual([])
  // 못 쓰면 지금 화면(메모리)에만 남는다.
  expect(() => changeMyCal(8, (l) => [...l, item('a', '2026-10-28')])).not.toThrow()
  expect(getMyCal(8)).toHaveLength(1)
})

test('clearMyCal(id)은 그 사람 칸과 메모리만 지운다', () => {
  changeMyCal(7, (l) => [...l, item('a', '2026-10-28')])
  changeMyCal(8, (l) => [...l, item('b', '2026-10-28')])
  localStorage.setItem('konnect:recent:7', '{"auto":true,"items":[]}')
  clearMyCal(7)
  expect(localStorage.getItem('konnect:my-cal:7')).toBeNull()
  expect(getMyCal(7)).toEqual([])
  expect(getMyCal(8)).toHaveLength(1)
  expect(localStorage.getItem('konnect:recent:7')).not.toBeNull()
})

test('그날 것만 시간 순으로, 시간이 없으면 맨 앞이다', () => {
  const list = [item('a', '2026-10-28', '14:00'), item('b', '2026-10-29'), item('c', '2026-10-28', '09:30'), item('d', '2026-10-28', '', 'todo')]
  expect(mineOn(list, '2026-10-28').map((m) => m.id)).toEqual(['d', 'c', 'a'])
})
