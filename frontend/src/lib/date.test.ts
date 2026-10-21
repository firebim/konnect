import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { chatTime, clock, daysAgo, daysLeft, formatDate, formatDateTime, formatRange, normDates, relDay, relTime, today } from './date.ts'

// 지금을 한국 시각 2026-10-26(월) 12:00으로 고정한다. 경계를 보는 시험은 그 안에서 다시 정한다.
// 기기 시간대와 관계없는지는 TZ를 바꿔 이 파일을 다시 돌려 본다(UTC 15:00 전후가 한국 날짜의 경계다).
beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

describe('today', () => {
  test('한국 날짜는 UTC 15:00에 바뀐다', () => {
    vi.setSystemTime(new Date('2026-10-26T14:59:59Z'))
    expect(today()).toBe('2026-10-26')
    vi.setSystemTime(new Date('2026-10-26T15:00:00Z'))
    expect(today()).toBe('2026-10-27')
  })

  test('해가 바뀌는 때도 한국 날짜다', () => {
    vi.setSystemTime(new Date('2026-12-31T15:00:00Z'))
    expect(today()).toBe('2027-01-01')
  })
})

describe('formatDate', () => {
  test('올해 날짜는 연도 없이', () => {
    expect(formatDate('2026-10-20')).toBe('10월 20일(화)')
    expect(formatDate('2026-03-09')).toBe('3월 9일(월)')
  })

  test('올해가 아니면 연도를 붙인다', () => {
    expect(formatDate('2025-09-01')).toBe('2025년 9월 1일(월)')
  })

  test('올해는 한국 날짜의 해다', () => {
    // 한국은 이미 2027-01-01이다.
    vi.setSystemTime(new Date('2026-12-31T15:00:00Z'))
    expect(formatDate('2026-12-31')).toBe('2026년 12월 31일(목)')
    expect(formatDate('2027-01-01')).toBe('1월 1일(금)')
  })
})

describe('formatDateTime', () => {
  test('마감 시각이 있으면 24시간제 시각을 붙인다', () => {
    expect(formatDateTime('2026-10-30T18:00')).toBe('10월 30일(금) 18:00')
  })

  test('시각이 없으면 날짜만', () => {
    expect(formatDateTime('2026-10-30')).toBe('10월 30일(금)')
  })
})

describe('formatRange', () => {
  test('둘 다 있음', () => {
    expect(formatRange('2026-10-20', '2026-10-30')).toBe('10월 20일(화) ~ 10월 30일(금)')
  })

  test('끝에 시각이 있으면 시각까지', () => {
    expect(formatRange('2026-10-20', '2026-10-30T18:00')).toBe('10월 20일(화) ~ 10월 30일(금) 18:00')
  })

  test('시작을 모름', () => {
    expect(formatRange(null, '2026-10-30')).toBe('~ 10월 30일(금)')
  })

  test('마감을 모름', () => {
    expect(formatRange('2026-10-20', null)).toBe('10월 20일(화)부터')
  })

  test('둘 다 모르면 빈 값', () => {
    expect(formatRange(null, null)).toBe('')
  })
})

describe('daysLeft', () => {
  test('그 날짜에서 오늘을 뺀 날 수', () => {
    expect(daysLeft('2026-10-29')).toBe(3)
    expect(daysLeft('2026-10-26')).toBe(0)
    expect(daysLeft('2026-10-25')).toBe(-1)
    expect(daysLeft('2026-11-02')).toBe(7)
  })

  test('마감 시각이 붙어 있어도 날짜로 센다', () => {
    expect(daysLeft('2026-10-30T18:00')).toBe(4)
  })

  test('한국 날짜가 바뀌는 경계', () => {
    // 한국 23:30(UTC 14:30)은 아직 26일이다.
    vi.setSystemTime(new Date('2026-10-26T14:30:00Z'))
    expect(daysLeft('2026-10-27')).toBe(1)
    vi.setSystemTime(new Date('2026-10-26T15:00:00Z'))
    expect(daysLeft('2026-10-27')).toBe(0)
  })
})

describe('relDay', () => {
  test('오늘·내일·n일 뒤·n일 전', () => {
    expect(relDay('2026-10-26')).toBe('오늘')
    expect(relDay('2026-10-27')).toBe('내일')
    expect(relDay('2026-10-29')).toBe('3일 뒤')
    expect(relDay('2026-10-25')).toBe('1일 전')
    expect(relDay('2026-10-21')).toBe('5일 전')
  })
})

// 입력은 API 시각('2026-10-27T09:12:00+09:00'). 지금은 2026-10-26(월) 12:00이다.
describe('daysAgo', () => {
  test('온 시각의 한국 날짜가 오늘에서 며칠 앞인지다', () => {
    expect(daysAgo('2026-10-26T00:00:00+09:00')).toBe(0)
    expect(daysAgo('2026-10-25T23:59:59+09:00')).toBe(1)
    expect(daysAgo('2026-10-20T08:00:00+09:00')).toBe(6)
    expect(daysAgo('2026-10-19T23:00:00+09:00')).toBe(7)
  })

  test('다른 시간대로 적힌 시각도 한국 날짜로 센다', () => {
    // UTC 10-25 15:30은 한국 10-26 00:30이다.
    expect(daysAgo('2026-10-25T15:30:00Z')).toBe(0)
    expect(daysAgo('2026-10-25T14:30:00Z')).toBe(1)
  })

  test('앞선 시각(기기 시계 차이)은 0 이하다', () => {
    expect(daysAgo('2026-10-26T12:30:00+09:00')).toBe(0)
    expect(daysAgo('2026-10-27T01:00:00+09:00')).toBe(-1)
  })
})

describe('relTime', () => {
  test('1분 미만은 방금 전, 60분 미만은 N분 전, 오늘의 그 밖은 N시간 전', () => {
    expect(relTime('2026-10-26T11:59:01+09:00')).toBe('방금 전')
    expect(relTime('2026-10-26T11:59:00+09:00')).toBe('1분 전')
    expect(relTime('2026-10-26T11:00:01+09:00')).toBe('59분 전')
    expect(relTime('2026-10-26T11:00:00+09:00')).toBe('1시간 전')
    expect(relTime('2026-10-26T00:00:00+09:00')).toBe('12시간 전')
  })

  test('자정을 넘으면 몇 분 전이어도 어제다', () => {
    vi.setSystemTime(new Date('2026-10-26T00:10:00+09:00'))
    expect(relTime('2026-10-26T00:00:00+09:00')).toBe('10분 전')
    expect(relTime('2026-10-25T23:59:00+09:00')).toBe('어제')
  })

  test('어제, 7일 미만은 N일 전, 그보다 오래되면 날짜', () => {
    expect(relTime('2026-10-25T00:00:00+09:00')).toBe('어제')
    expect(relTime('2026-10-24T23:59:00+09:00')).toBe('2일 전')
    expect(relTime('2026-10-20T09:00:00+09:00')).toBe('6일 전')
    expect(relTime('2026-10-19T23:59:00+09:00')).toBe('10월 19일(월)')
    expect(relTime('2025-12-31T09:00:00+09:00')).toBe('2025년 12월 31일(수)')
  })

  test('다른 시간대로 와도 한국 날짜로 센다', () => {
    // UTC 15:00은 한국 다음 날 0시다.
    expect(relTime('2026-10-25T15:00:00Z')).toBe('12시간 전')
    expect(relTime('2026-10-25T14:59:59Z')).toBe('어제')
  })

  test('기기 시계가 늦어 앞선 시각이면 방금 전', () => {
    expect(relTime('2026-10-26T12:05:00+09:00')).toBe('방금 전')
  })
})

describe('clock', () => {
  test('오전·오후 12시간제, 정오는 오후 12시, 자정은 오전 12시', () => {
    expect(clock('2026-10-27T09:05:00+09:00')).toBe('오전 9:05')
    expect(clock('2026-10-27T11:59:00+09:00')).toBe('오전 11:59')
    expect(clock('2026-10-27T12:05:00+09:00')).toBe('오후 12:05')
    expect(clock('2026-10-27T00:05:00+09:00')).toBe('오전 12:05')
    expect(clock('2026-10-27T23:59:00+09:00')).toBe('오후 11:59')
  })

  test('한국 시각이다', () => {
    expect(clock('2026-10-27T00:05:00Z')).toBe('오전 9:05')
  })
})

describe('chatTime', () => {
  test('오늘이면 시각, 어제면 어제, 그 전은 날짜', () => {
    expect(chatTime('2026-10-26T00:00:00+09:00')).toBe('오전 12:00')
    expect(chatTime('2026-10-25T23:59:00+09:00')).toBe('어제')
    expect(chatTime('2026-10-25T00:00:00+09:00')).toBe('어제')
    expect(chatTime('2026-10-24T23:59:00+09:00')).toBe('10월 24일(토)')
  })

  test('한국 날짜로 센다', () => {
    expect(chatTime('2026-10-25T15:00:00Z')).toBe('오전 12:00')
    expect(chatTime('2026-10-25T14:59:00Z')).toBe('어제')
  })

  test('기기 시계가 늦어 다음 날 시각이 와도 시각이다(relTime의 방금 전과 같게)', () => {
    vi.setSystemTime(new Date('2026-10-26T23:59:50+09:00'))
    expect(chatTime('2026-10-27T00:00:05+09:00')).toBe('오전 12:00')
  })
})

describe('normDates', () => {
  // 연도 없는 1월 1일~7월 1일 날짜가 2026년이 되는 게시일
  const JAN1 = '2026-01-01'

  test('찾는 네 모양', () => {
    expect(normDates('2026.3.9', JAN1)).toBe('3월 9일(월)')
    expect(normDates('2026.3.9.', JAN1)).toBe('3월 9일(월)')
    expect(normDates('2026년 3월 9일', JAN1)).toBe('3월 9일(월)')
    expect(normDates('3월 9일', JAN1)).toBe('3월 9일(월)')
  })

  test('뒤에 붙은 요일은 함께 바꿔 한 번만 붙는다', () => {
    expect(normDates('2026.3.9(월)', JAN1)).toBe('3월 9일(월)')
    expect(normDates('2026.3.9.(월)', JAN1)).toBe('3월 9일(월)')
    expect(normDates('3월 9일 (월)까지', JAN1)).toBe('3월 9일(월)까지')
  })

  test('올해가 아니면 연도를 붙이고, 연도가 없으면 게시일의 해다', () => {
    expect(normDates('2025.9.1', JAN1)).toBe('2025년 9월 1일(월)')
    expect(normDates('9월 1일', '2026-06-01')).toBe('9월 1일(화)')
  })

  test('글 속 여러 날짜를 모두 바꾸고 나머지 글은 그대로', () => {
    expect(normDates('접수 2026.10.20(화) ~ 2026.10.30(금) 18시까지', JAN1)).toBe(
      '접수 10월 20일(화) ~ 10월 30일(금) 18시까지',
    )
    expect(normDates('날짜 없는 글', JAN1)).toBe('날짜 없는 글')
  })

  test('없는 날짜는 그대로 둔다', () => {
    expect(normDates('2월 30일', JAN1)).toBe('2월 30일')
    expect(normDates('2026.2.30', JAN1)).toBe('2026.2.30')
    expect(normDates('13월 1일', JAN1)).toBe('13월 1일')
  })

  test('앞뒤에 숫자가 붙어 있으면 날짜가 아니다', () => {
    expect(normDates('2026.10.123', JAN1)).toBe('2026.10.123')
    expect(normDates('버전 2024.1.1.5', JAN1)).toBe('버전 2024.1.1.5')
    expect(normDates('12026.3.9', JAN1)).toBe('12026.3.9')
  })

  test("'(월요일)'과 전각 괄호 '（월）'도 함께 바꾼다", () => {
    expect(normDates('2026.3.9(월요일)', JAN1)).toBe('3월 9일(월)')
    expect(normDates('2026.3.9（월）', JAN1)).toBe('3월 9일(월)')
    expect(normDates('3월 9일 (월요일)까지', JAN1)).toBe('3월 9일(월)까지')
  })

  test('점 뒤를 띄어 쓴 날짜도 바꾸고, 줄은 넘지 않는다', () => {
    expect(normDates('2026. 3. 9.', JAN1)).toBe('3월 9일(월)')
    expect(normDates('2026. 3. 9.(월)', JAN1)).toBe('3월 9일(월)')
    expect(normDates('2026. 11. 2 ~ 2026. 12. 18', JAN1)).toBe('11월 2일(월) ~ 12월 18일(금)')
    expect(normDates('2026. 3. 9. 10:00', JAN1)).toBe('3월 9일(월) 10:00')
    expect(normDates('2026.\n3. 9', JAN1)).toBe('2026.\n3. 9')
  })

  test('연도가 없으면 게시일의 해이고, 게시일보다 6개월 넘게 앞일 때만 다음 해다', () => {
    const posted = '2026-10-12'
    expect(normDates('1월 5일(화)', posted)).toBe('2027년 1월 5일(화)')
    expect(normDates('2월 19일', posted)).toBe('2027년 2월 19일(금)')
    expect(normDates('11월 2일', posted)).toBe('11월 2일(월)')
    expect(normDates('10월 11일', posted)).toBe('10월 11일(일)')
    expect(normDates('접수 10월 1일 ~ 10월 30일', posted)).toBe('접수 10월 1일(목) ~ 10월 30일(금)')
    // 꼭 6개월 앞은 그해, 그보다 하루 더 앞이면 다음 해다.
    expect(normDates('4월 12일', posted)).toBe('4월 12일(일)')
    expect(normDates('4월 11일', posted)).toBe('2027년 4월 11일(일)')
  })

  test('게시일이 빈 값이면 오늘(한국 날짜)을 기준으로 같은 규칙이다', () => {
    // 오늘은 2026-10-26이다.
    expect(normDates('1월 5일', null)).toBe('2027년 1월 5일(화)')
    expect(normDates('10월 30일', null)).toBe('10월 30일(금)')
    expect(normDates('10월 20일', '')).toBe('10월 20일(화)')
  })

  test('6개월은 월·일 숫자로 세어 2월 29일이 넘친 날짜로 해를 고르지 않는다', () => {
    // 2027년 3월 5일 기준으로 2월 29일은 6개월 안이라 2027년이고, 2027년에는 없는 날이다.
    expect(normDates('2월 29일', '2027-03-05')).toBe('2월 29일')
    expect(normDates('2월 29일', '2027-10-12')).toBe('2028년 2월 29일(화)')
  })

  test('괄호 안 요일 뒤에 글이 더 있으면 바꾸지 않는다', () => {
    expect(normDates('3월 9일(월 오후 2시)', JAN1)).toBe('3월 9일(월 오후 2시)')
    expect(normDates('2026.3.9(금요일 오후)', JAN1)).toBe('2026.3.9(금요일 오후)')
  })

  test('년·월·요일 앞의 빈칸은 줄을 넘지 않는다', () => {
    expect(normDates('3월\n9일', JAN1)).toBe('3월\n9일')
    expect(normDates('2026년 3월\n9일', JAN1)).toBe('2026년 3월\n9일')
  })

  test('원문 요일이 센 날짜의 요일과 다르면 원문 그대로 둔다', () => {
    expect(normDates('11월 2일(화)', '2026-10-12')).toBe('11월 2일(화)')
    // 2026-01-05는 월요일이지만 게시일 기준으로는 2027-01-05(화)다.
    expect(normDates('1월 5일(월)까지', '2026-10-12')).toBe('1월 5일(월)까지')
    expect(normDates('2026.3.9(화)', JAN1)).toBe('2026.3.9(화)')
    expect(normDates('2026년 3월 9일 (화요일)', JAN1)).toBe('2026년 3월 9일 (화요일)')
  })

  test('점으로 끝나는 날짜도 괄호 안 요일 뒤에 글이 더 있으면 바꾸지 않는다', () => {
    expect(normDates('2026.3.9.(월 오후 2시)', JAN1)).toBe('2026.3.9.(월 오후 2시)')
    expect(normDates('2026. 3. 9.(월 14:00)', JAN1)).toBe('2026. 3. 9.(월 14:00)')
  })

  test('괄호 안 요일 뒤에 쉼표·가운뎃점·NBSP 같은 글이 와도 바꾸지 않는다', () => {
    expect(normDates('3월 9일(월, 14:00)', JAN1)).toBe('3월 9일(월, 14:00)')
    expect(normDates('3월 9일(화, 14:00)', JAN1)).toBe('3월 9일(화, 14:00)')
    expect(normDates('3월 9일(월·화)', JAN1)).toBe('3월 9일(월·화)')
    expect(normDates('3월 9일(월\u00a014:00)', JAN1)).toBe('3월 9일(월\u00a014:00)')
    expect(normDates('3월 9일(월요일오후)', JAN1)).toBe('3월 9일(월요일오후)')
    expect(normDates('3월 9일(월', JAN1)).toBe('3월 9일(월')
  })

  test('요일 글자로 시작할 뿐 요일이 아닌 괄호 앞의 날짜는 바꾼다', () => {
    expect(normDates('3월 9일(수정)', JAN1)).toBe('3월 9일(월)(수정)')
    expect(normDates('2026.3.9(일부 변경)', JAN1)).toBe('3월 9일(월)(일부 변경)')
    expect(normDates('10월 30일 (토익 성적 제출)', '2026-10-12')).toBe('10월 30일(금) (토익 성적 제출)')
  })

  test('기준일보다 6개월 넘게 뒤면 앞 해다', () => {
    // 오늘은 2026-10-26이라 2026년은 연도 없이 쓴다.
    expect(normDates('접수 12월 28일 ~ 1월 15일', '2027-01-05')).toBe('접수 12월 28일(월) ~ 2027년 1월 15일(금)')
    // 꼭 6개월 뒤는 그해, 그보다 하루 더 뒤면 앞 해다.
    expect(normDates('7월 5일', '2027-01-05')).toBe('2027년 7월 5일(월)')
    expect(normDates('7월 6일', '2027-01-05')).toBe('7월 6일(월)')
  })
})
