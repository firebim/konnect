import { expect, test } from 'vitest'
import type { Me } from '../../api/types.ts'
import alumni from '../../mocks/profile-alumni.json'
import profile from '../../mocks/profile.json'
import { entryRedirect, firstTabPath } from './entry.ts'

const student = profile as Me
const grad = alumni as Me
const before = { ...student, onboarded: false }

// shell 10절의 경우들. 4-2절 표의 여섯 갈래다.
test.each([
  ['갈래 1: 로그인 안 됨 + /join', null, '/join', null],
  ['갈래 2: 로그인 안 됨 + 상세', null, '/programs/1', '/login'],
  ['갈래 2: 로그인 안 됨 + /login', null, '/login', null],
  ['갈래 3: 온보딩 전 + /', before, '/', '/join'],
  ['갈래 3: 온보딩 전 + /login', before, '/login', '/join'],
  ['갈래 3: 온보딩 전 + /join', before, '/join', null],
  ['갈래 4: 재학생 + /login', student, '/login', '/'],
  ['갈래 4: 졸업생 + /join', grad, '/join', '/board'],
  ['갈래 5: 졸업생 + /', grad, '/', '/board'],
  ['갈래 5: 졸업생 + /calendar', grad, '/calendar', '/board'],
  ['갈래 5: 재학생 + /board', student, '/board', '/'],
  ['갈래 6: 졸업생 + Request', grad, '/share', null],
  ['갈래 6: 재학생 + 대화방', student, '/chat/12', null],
  ['갈래 6: 졸업생 + 상세', grad, '/programs/1', null],
])('%s', (_, me, pathname, to) => {
  expect(entryRedirect(me, pathname)).toBe(to)
})

test('첫 탭은 재학생 홈, 졸업생 Board다', () => {
  expect(firstTabPath('student')).toBe('/')
  expect(firstTabPath('alumni')).toBe('/board')
})
