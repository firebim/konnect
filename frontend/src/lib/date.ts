// 날짜를 화면 글로 바꾸는 함수는 여기에만 둔다. 입력은 API의 'YYYY-MM-DD'와 마감의 'YYYY-MM-DDTHH:MM'(한국 시각)이다.
// 날짜는 UTC 자정으로만 계산해 기기 시간대를 타지 않는다.

const DAY_MS = 86_400_000
const WEEKDAYS = '일월화수목금토'

// 한국은 서머타임이 없어 UTC+9로 고정한다(서버 core/time.py와 같다).
export const today = (): string => new Date(Date.now() + 9 * 3_600_000).toISOString().slice(0, 10)

const utc = (date: string): number => Date.UTC(+date.slice(0, 4), +date.slice(5, 7) - 1, +date.slice(8, 10))

function fromUtc(ms: number): string {
  const d = new Date(ms)
  const md = `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일(${WEEKDAYS[d.getUTCDay()]})`
  return d.getUTCFullYear() === +today().slice(0, 4) ? md : `${d.getUTCFullYear()}년 ${md}`
}

export const formatDate = (date: string): string => fromUtc(utc(date))

// 마감처럼 시각이 붙을 수도 있는 값. 시각이 없으면 날짜만이다.
export function formatDateTime(value: string): string {
  const time = value.slice(11, 16)
  return time ? `${formatDate(value)} ${time}` : formatDate(value)
}

// 모집 기간. 둘 다 모르면 빈 값이고 안내 문장은 화면이 쓴다.
export function formatRange(start: string | null, end: string | null): string {
  if (start && end) return `${formatDate(start)} ~ ${formatDateTime(end)}`
  if (end) return `~ ${formatDateTime(end)}`
  if (start) return `${formatDate(start)}부터`
  return ''
}

// 시각이 붙어 있어도 날짜로만 센다. 마감이 지났는지는 API의 closed를 쓴다.
export const daysLeft = (date: string): number => (utc(date) - utc(today())) / DAY_MS

export function relDay(date: string): string {
  const n = daysLeft(date)
  if (n === 0) return '오늘'
  if (n === 1) return '내일'
  return n > 0 ? `${n}일 뒤` : `${-n}일 전`
}

// 2026.3.9, 2026.3.9., 2026년 3월 9일, 3월 9일과 뒤에 붙은 요일 '(월)'
const DATE_IN_TEXT = /(?:(\d{4})\.(\d{1,2})\.(\d{1,2})\.?|(?:(\d{4})년\s*)?(\d{1,2})월\s*(\d{1,2})일)(?:\s*\([일월화수목금토]\))?/g

// 공지 원문 속 날짜를 formatDate 모양으로 바꾼다. 연도가 없으면 올해이고, 없는 날짜(2월 30일)는 그대로 둔다.
export function normDates(text: string): string {
  return text.replace(DATE_IN_TEXT, (found, y1, m1, d1, y2, m2, d2) => {
    const month = +(m1 ?? m2) - 1
    const day = +(d1 ?? d2)
    const ms = Date.UTC(+(y1 ?? y2 ?? today().slice(0, 4)), month, day)
    const d = new Date(ms)
    return d.getUTCMonth() === month && d.getUTCDate() === day ? fromUtc(ms) : found
  })
}
