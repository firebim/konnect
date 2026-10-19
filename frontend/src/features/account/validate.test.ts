import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { check, checkLang, thisYear } from './validate.ts'

// 지금을 한국 시각 2026-10-26 12:00으로 고정한다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

test('올해는 한국 날짜의 해다', () => {
  vi.setSystemTime(new Date('2026-12-31T14:59:59Z'))
  expect(thisYear()).toBe(2026)
  vi.setSystemTime(new Date('2026-12-31T15:00:00Z'))
  expect(thisYear()).toBe(2027)
})

describe('이름은 앞뒤 공백을 뺀 1~20자', () => {
  test.each(['홍길동', ' 홍길동 ', '가'.repeat(20)])('%s는 맞다', (v) => {
    expect(check.name(v)).toBeNull()
  })
  test.each(['', '   '])('빈 값 "%s"', (v) => {
    expect(check.name(v)).toBe('이름을 적어 주세요')
  })
  test('21자', () => {
    expect(check.name('가'.repeat(21))).toBe('이름은 20자까지 적어 주세요')
  })
})

describe('몇 학기 차는 1~8', () => {
  test.each(['1', '8'])('%s는 맞다', (v) => {
    expect(check.semesterNow(v)).toBeNull()
  })
  test.each(['', '0', '9', 'a', '1.5', ' 5'])('"%s"는 틀리다', (v) => {
    expect(check.semesterNow(v)).toBe('1학기부터 8학기까지 적어 주세요')
  })
})

describe('재학생 입학년도는 1990~올해 네 자리', () => {
  test.each(['1990', '2026'])('%s는 맞다', (v) => {
    expect(check.admYear(v)).toBeNull()
  })
  test.each(['', '1989', '2027', '202', '02026', '20.5'])('"%s"는 틀리다', (v) => {
    expect(check.admYear(v)).toBe('1990년부터 올해까지 네 자리로 적어 주세요')
  })
  test('해가 바뀌면 새해도 맞다', () => {
    vi.setSystemTime(new Date('2026-12-31T15:00:00Z'))
    expect(check.admYear('2027')).toBeNull()
  })
})

describe('평균 학점은 0.00~4.50, 소수 둘째 자리까지. 비우면 입력 안 함', () => {
  test.each(['', '0', '3', '3.5', '3.52', '4.50'])('"%s"는 맞다', (v) => {
    expect(check.gpa(v)).toBeNull()
  })
  test.each(['4.6', '4.51', '3.521', '10', '3.', '.5', '-1'])('%s는 틀리다', (v) => {
    expect(check.gpa(v)).toBe('0.00부터 4.50까지, 소수 둘째 자리까지 적어 주세요')
  })
})

describe('직전 학기 이수학점은 0~30 정수. 비우면 입력 안 함', () => {
  test.each(['', '0', '18', '30'])('"%s"는 맞다', (v) => {
    expect(check.credits(v)).toBeNull()
  })
  test.each(['31', '18.5', '018'])('%s는 틀리다', (v) => {
    expect(check.credits(v)).toBe('0학점부터 30학점까지 적어 주세요')
  })
})

describe("경력의 '기타' 업종·직무는 앞뒤 공백을 뺀 1~30자", () => {
  test.each(['가', ' 물류 ', '가'.repeat(30)])('"%s"는 맞다', (v) => {
    expect(check.etc(v)).toBeNull()
  })
  test.each(['', '   ', '가'.repeat(31)])('"%s"는 틀리다', (v) => {
    expect(check.etc(v)).toBe('1자부터 30자까지 적어 주세요')
  })
})

describe('숫자로 적는 어학 성적. 종류를 골랐으면 비울 수 없다', () => {
  test.each([
    ['TOEIC', '10', '990', '995', '10점부터 990점까지 적어 주세요'],
    ['TOEFL iBT', '0', '120', '121', '0점부터 120점까지 적어 주세요'],
    ['TOEIC Speaking', '0', '200', '201', '0점부터 200점까지 적어 주세요'],
  ] as const)('%s', (type, min, max, over, message) => {
    expect(checkLang(type, min)).toBeNull()
    expect(checkLang(type, max)).toBeNull()
    expect(checkLang(type, over)).toBe(message)
    expect(checkLang(type, '')).toBe(message)
  })
  test('TOEIC 9점', () => {
    expect(checkLang('TOEIC', '9')).toBe('10점부터 990점까지 적어 주세요')
  })
})

describe('고르기로 받는 어학 성적. 종류를 골랐으면 골라야 한다', () => {
  test.each([
    ['IELTS', '7.0', '밴드를 골라 주세요'],
    ['OPIc', 'IM2', '등급을 골라 주세요'],
  ] as const)('%s', (type, picked, message) => {
    expect(checkLang(type, picked)).toBeNull()
    expect(checkLang(type, '')).toBe(message)
  })
})
