import { fireEvent, render } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Person } from '../../api/types.ts'
import { Avatar, personText } from './person.tsx'

afterEach(() => {
  vi.unstubAllEnvs()
})

const alumni: Person = { id: 2048, name: '김선배', role: 'alumni', department: '경영정보학부', adm_year: 2015, photo_url: null }
const student: Person = { id: 1024, name: '홍길동', role: 'student', department: '경영정보학부', adm_year: 2023, photo_url: null }

test('사람 정보는 학과와 학번이고, 졸업생은 grad를 주는 곳에서만 졸업을 붙인다', () => {
  expect(personText(student)).toEqual({ name: '홍길동', info: '경영정보학부 23학번' })
  expect(personText(student, { grad: true })).toEqual({ name: '홍길동', info: '경영정보학부 23학번' })
  expect(personText(alumni)).toEqual({ name: '김선배', info: '경영정보학부 15학번' })
  expect(personText(alumni, { grad: true })).toEqual({ name: '김선배', info: '경영정보학부 15학번 졸업' })
})

test('학과가 없으면 학번만', () => {
  expect(personText({ ...alumni, department: null }, { grad: true })).toEqual({ name: '김선배', info: '15학번 졸업' })
})

test('익명은 익명 후배, 탈퇴한 사람(null)은 탈퇴한 사용자', () => {
  expect(personText({ anon: true }, { grad: true })).toEqual({ name: '익명 후배', info: '후배의 요청으로 이름을 가렸어요' })
  expect(personText(null)).toEqual({ name: '탈퇴한 사용자', info: '' })
})

const PHOTO = '/api/users/2048/photo?v=1'

test('사진이 있으면 앞부분을 붙인 그 그림, 받지 못하면 기본 사람 아이콘, 주소가 바뀌면 다시 그림이다', () => {
  vi.stubEnv('BASE_URL', '/konnect/')
  const { container, rerender } = render(<Avatar person={{ ...alumni, photo_url: PHOTO }} className="x" />)
  const img = container.querySelector('img')!
  expect(img.getAttribute('src')).toBe('/konnect/api/users/2048/photo?v=1')
  fireEvent.error(img)
  expect(container.querySelector('img')).toBeNull()
  expect(container.querySelector('.av-def svg')).toBeTruthy()
  rerender(<Avatar person={{ ...alumni, photo_url: '/api/users/2048/photo?v=2' }} className="x" />)
  expect(container.querySelector('img')?.getAttribute('src')).toBe('/konnect/api/users/2048/photo?v=2')
})

test.each([
  ['사진 없음', alumni],
  ['/api/ 밖의 주소', { ...alumni, photo_url: 'https://example.com/a.png' }],
  ['익명', { anon: true as const }],
  ['탈퇴', null],
])('%s이면 기본 사람 아이콘이고 이름 첫 글자를 쓰지 않는다', (_, person) => {
  const { container } = render(<Avatar person={person} className="x" />)
  expect(container.querySelector('img')).toBeNull()
  expect(container.querySelector('.av-def svg')).toBeTruthy()
  expect(container.textContent).toBe('')
})
