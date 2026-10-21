// 날짜를 화면 글로 바꾸는 함수는 여기에만 둔다. 입력은 API의 'YYYY-MM-DD'와 마감의 'YYYY-MM-DDTHH:MM'(한국 시각)이다.
// 날짜는 UTC 자정으로만 계산해 기기 시간대를 타지 않는다.

const DAY_MS = 86_400_000
const WEEKDAYS = '일월화수목금토'

// 한국은 서머타임이 없어 UTC+9로 고정한다(서버도 같은 고정 +09:00, server.md S1).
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

export const addDays = (date: string, n: number): string => new Date(utc(date) + n * DAY_MS).toISOString().slice(0, 10)

export function relDay(date: string): string {
  const n = daysLeft(date)
  if (n === 0) return '오늘'
  if (n === 1) return '내일'
  return n > 0 ? `${n}일 뒤` : `${-n}일 전`
}

// 아래 셋의 입력은 API 시각('2026-10-27T09:12:00+09:00')이다. 한국 시각으로 옮긴 값을 getUTC*로 읽는다.
const kst = (at: string): Date => new Date(Date.parse(at) + 9 * 3_600_000)
export const kstDate = (at: string): string => kst(at).toISOString().slice(0, 10)

// 온 날(한국 날짜)이 오늘에서 며칠 앞인지. 앞선 시각(기기 시계 차이)은 0 이하다. 알림함의 묶음(notify 3-1절)이 쓴다.
export const daysAgo = (at: string): number => (utc(today()) - utc(kstDate(at))) / DAY_MS

// 알림·받은 시각(base 7-3절, PLAN-874). 오늘이면 지난 분으로, 그 전은 한국 날짜로 센다. 앞선 시각(기기 시계 차이)은 '방금 전'이다.
export function relTime(at: string): string {
  const days = -daysLeft(kstDate(at))
  if (days <= 0) {
    const m = Math.max(0, Math.floor((Date.now() - Date.parse(at)) / 60_000))
    return m < 1 ? '방금 전' : m < 60 ? `${m}분 전` : `${Math.floor(m / 60)}시간 전`
  }
  if (days === 1) return '어제'
  return days < 7 ? `${days}일 전` : formatDate(kstDate(at))
}

// 대화 시각 '오전 9:05'. 정오는 '오후 12:05', 자정은 '오전 12:05'다.
export function clock(at: string): string {
  const d = kst(at)
  const h = d.getUTCHours()
  return `${h < 12 ? '오전' : '오후'} ${h % 12 || 12}:${String(d.getUTCMinutes()).padStart(2, '0')}`
}

// 채팅 목록 시각. 오늘이면 clock, 어제면 '어제', 그 전은 날짜다. 앞선 날(기기 시계 차이)도 relTime처럼 오늘로 본다.
export function chatTime(at: string): string {
  const days = -daysLeft(kstDate(at))
  return days <= 0 ? clock(at) : days === 1 ? '어제' : formatDate(kstDate(at))
}

// 2026.3.9, 2026.3.9., 2026. 3. 9., 2026년 3월 9일, 3월 9일과 뒤에 붙은 요일 '(월)'·'(월요일)'·'（월）'. 사이 빈칸은 줄을 넘지 않는다.
// 앞뒤에 숫자가 붙은 것(12026.3.9, 2026.10.123, 2024.1.1.5)과 괄호 안 요일 뒤에 글이 더 있는 것('3월 9일(월 오후 2시)', '2026.3.9.(월 14:00)', '(월, 14:00)', '(월·화)')은 바꾸지 않는다.
// 요일 글자 바로 뒤에 한글이 오는 괄호('(수정)', '(토익 성적 제출)')는 요일이 아니므로 날짜만 바꾼다.
const DATE_IN_TEXT =
  /(?<!\d)(?:(\d{4})\.[ \t]*(\d{1,2})\.[ \t]*(\d{1,2})(?!\.?\d)\.?|(?:(\d{4})년[ \t]*)?(\d{1,2})월[ \t]*(\d{1,2})일)(?:[ \t]*[(（]([일월화수목금토])(?:요일)?[)）]|(?!\.?[ \t]*[(（][일월화수목금토](?:요일|(?![가-힣]))))/g

// 공지 원문 속 날짜를 formatDate 모양으로 바꾼다. 연도가 없으면 기준일(게시일, 빈 값이면 오늘)의 해이고, 기준일보다 6개월 넘게 앞이면 다음 해, 6개월 넘게 뒤면 앞 해다.
// 없는 날짜(2월 30일)와 원문 요일이 센 날짜의 요일과 다른 것은 틀린 날짜를 만들지 않으려고 원문 그대로 둔다.
export function normDates(text: string, postedAt: string | null): string {
  const base = postedAt || today()
  const baseYear = +base.slice(0, 4)
  // 6개월 앞·뒤는 월·일 숫자(월×100+일)로 센다. 넘친 날짜 값(2월 29일 → 3월 1일)으로 비교하지 않는다.
  // 기준이 1~6월이면 다음 해로, 7~12월이면 앞 해로 가는 날이 없다.
  const baseMd = +base.slice(5, 7) * 100 + +base.slice(8, 10)
  // 맞지 않은 묶음은 undefined다.
  type Group = string | undefined
  return text.replace(
    DATE_IN_TEXT,
    (found: string, y1: Group, m1: Group, d1: Group, y2: Group, m2: Group, d2: Group, weekday: Group) => {
      const year = y1 ?? y2
      // 두 모양 가운데 하나만 맞으므로 그쪽의 월·일은 늘 있다.
      const month = +(m1 ?? m2!) - 1
      const day = +(d1 ?? d2!)
      const md = (month + 1) * 100 + day
      const shift = md < baseMd - 600 ? 1 : md > baseMd + 600 ? -1 : 0
      const ms = Date.UTC(year ? +year : baseYear + shift, month, day)
      const d = new Date(ms)
      const ok = d.getUTCMonth() === month && d.getUTCDate() === day && (!weekday || weekday === WEEKDAYS[d.getUTCDay()])
      return ok ? fromUtc(ms) : found
    },
  )
}
