import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App, { routes } from '../../App.tsx'
import experienceEmpty from '../../mocks/experience-empty.json'
import alumni from '../../mocks/profile-alumni.json'
import student from '../../mocks/profile.json'
import programAlumni from '../../mocks/program-alumni.json'
import program from '../../mocks/program.json'

// 상세 위와 공지 요약(front.md F15, programs 3-5·3-6절). 앱의 주소 표로 연다. 오늘은 한국 날짜 2026-10-19다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-19T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

type Answer = { status?: number; body: unknown }

// 가짜 서버. 경로마다 줄 응답이고 없는 경로는 404다. 부른 경로는 calls에 남는다.
function serve(answers: Record<string, Answer>) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = /\/api(\/[^?]*)/.exec(input)?.[1] ?? input
      calls.push(path)
      // 상세는 참여 경험도 함께 받는다(front.md F47). 따로 주지 않으면 리뷰가 없는 값이다.
      const a = answers[path] ?? (/^\/programs\/\d+\/experience$/.test(path) ? { body: experienceEmpty } : { status: 404, body: {} })
      return new Response(JSON.stringify(a.body), {
        status: a.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return calls
}

function open(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} />)
  return router
}

const title = () => screen.findByRole('heading', { level: 1, name: program.title })
const text = (selector: string) => document.querySelector(selector)?.textContent

test('재학생 상세 위는 이름표 · 부서, 큰 D-day, 제목, 모집 기간과 담은 인원이다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: program } })
  open('/programs/41230')
  await title()
  expect(text('.dt-meta')).toBe('장학 · 학생지원팀')
  expect(screen.getByText('D-11').className).toBe('row-dday big')
  expect(screen.getByText('10월 20일(화) ~ 10월 30일(금) 18:00 · 14명이 담음')).toBeTruthy()
})

test('졸업생 응답(판정·담기·준비할 일 칸이 없음)도 그리고 담은 인원은 없다', async () => {
  serve({ '/me': { body: alumni }, '/programs/41230': { body: programAlumni } })
  open('/programs/41230')
  await title()
  expect(screen.getByText('10월 20일(화) ~ 10월 30일(금) 18:00')).toBeTruthy()
  expect(screen.queryByText(/명이 담음/)).toBeNull()
  expect(screen.getByText('모집 인원')).toBeTruthy()
})

test('카테고리와 모집 기간을 모르면 부서만, 마감 확인 필요, 원문에서 확인하라는 안내다', async () => {
  const body = { ...program, category: null, apply_start: null, apply_end: null }
  serve({ '/me': { body: student }, '/programs/41230': { body } })
  open('/programs/41230')
  await title()
  expect(text('.dt-meta')).toBe('학생지원팀')
  expect(screen.getByText('마감 확인 필요')).toBeTruthy()
  expect(screen.getByText('모집 기간은 공지 원문에서 확인해 주세요 · 14명이 담음')).toBeTruthy()
})

test.each([
  ['2026-10-20', '10월 20일(화) ~ 채용 시 마감 · 14명이 담음'],
  [null, '채용 시 마감 · 14명이 담음'],
])('마감 날짜 없이 채용 시까지면(시작 %s) D-day 자리와 모집 기간이 채용 시 마감이다', async (start, period) => {
  const body = { ...program, apply_start: start, apply_end: null, until_filled: true }
  serve({ '/me': { body: student }, '/programs/41230': { body } })
  open('/programs/41230')
  await title()
  expect(screen.getByText('채용 시 마감').className).toBe('row-dday unknown')
  expect(screen.getByText(period)).toBeTruthy()
})

test('공지 요약은 새 탭으로 여는 원문 링크와 글 속 날짜를 바꾼 표다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: program } })
  open('/programs/41230')
  await title()
  expect(screen.getByRole('heading', { level: 2, name: '공지 요약' })).toBeTruthy()
  const link = screen.getByRole('link', { name: '공지 원문 ↗' })
  expect(link.getAttribute('href')).toBe(program.url)
  expect(link.getAttribute('target')).toBe('_blank')
  expect(link.getAttribute('rel')).toBe('noopener')
  expect(screen.getByText('모집 인원')).toBeTruthy()
  expect(screen.getByText('11월 2일(월) ~ 12월 18일(금)')).toBeTruthy()
  expect(reasons()).toEqual([])
})

// 10/25 사용자 정함: 같은 공지를 여러 게시판이 올리면 하나로 묶고 올린 곳의 원문을 모두 보인다
test('같은 공지를 함께 올린 다른 게시판의 원문은 공지 요약 제목 아래 한 줄이고 새 탭으로 연다', async () => {
  const others = [
    { dept: '전자공학부 취업정보', url: 'https://ee.kookmin.ac.kr/2' },
    { dept: '경상대 취업활동', url: 'https://kyungsang.kookmin.ac.kr/3' },
  ]
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, others } } })
  open('/programs/41230')
  await title()
  const line = screen.getByText('같은 공지:').parentElement!
  expect(line.textContent).toBe('같은 공지: 전자공학부 취업정보 ↗ · 경상대 취업활동 ↗')
  const link = screen.getByRole('link', { name: '전자공학부 취업정보 ↗' })
  expect([link.getAttribute('href'), link.getAttribute('target'), link.getAttribute('rel')]).toEqual([
    'https://ee.kookmin.ac.kr/2',
    '_blank',
    'noopener',
  ])
})

test('같은 공지가 없으면 다른 게시판 원문 줄이 없다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: program } })
  open('/programs/41230')
  await title()
  expect(screen.queryByText('같은 공지:')).toBeNull()
})

// 공지 요약 위 까닭 한 줄(10/26 사용자): '* [까닭]. 공지 원문에서 확인해 주세요.' 한 줄만 빨간 글씨(reason-note)로 보인다. 판정 알약이 이미 '원문 확인 필요'라 앞에 되풀이하지 않는다
const MSG = {
  policy: '* 학교 정책상 포스터·첨부를 가져오지 못했어요. 공지 원문에서 확인해 주세요.',
  unread: '* 포스터·첨부의 글자를 읽지 못했어요. 공지 원문에서 확인해 주세요.',
  noConds: '* 공지에서 지원 조건을 찾지 못했어요. 공지 원문에서 확인해 주세요.',
  policyNoConds: '* 학교 정책상 포스터·첨부가 없어 조건을 찾지 못했어요. 공지 원문에서 확인해 주세요.',
  portal: '* 로그인이 필요한 첨부파일은 가져오지 못했어요. 공지 원문에서 확인해 주세요.',
  link: '* 외부 사이트의 내용은 가져오지 못했어요. 공지 원문에서 확인해 주세요.',
  noTable: '* 공지에서 요약할 내용을 찾지 못했어요. 공지 원문에서 확인해 주세요.',
}
const reasons = () => [...document.querySelectorAll('.section p.label')].map((p) => p.textContent).filter((t) => t?.endsWith('공지 원문에서 확인해 주세요.'))

async function reasonsFor(body: object) {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, ...body } } })
  open('/programs/41230')
  await title()
  return reasons()
}

test('포스터·첨부 글자를 읽지 못했으면 그 까닭 한 줄만 보이고 굵은 글씨로 원문 확인 필요를 되풀이하지 않는다', async () => {
  expect(await reasonsFor({ needs_original: true, summary_table: [] })).toEqual([MSG.unread])
  expect(screen.getByText(/글자를 읽지 못했어요/).querySelector('b')).toBeNull()
  expect(screen.getByText(/글자를 읽지 못했어요/).className).toBe('label reason-note')
})

test('학교 정책으로 포스터·첨부를 못 받았으면 표가 없어도 일부만 비어도 같은 한 줄이다', async () => {
  expect(await reasonsFor({ needs_original: true, original_blocked: true, summary_table: [] })).toEqual([MSG.policy])
})

test('학교 정책으로 못 받았고 지원 조건도 없으면 두 까닭을 한 줄로 합친다', async () => {
  const body = { needs_original: true, original_blocked: true, verdict: 'no_conds', conds: [], asks: [] }
  expect(await reasonsFor(body)).toEqual([MSG.policyNoConds])
})

test('본문은 받고 포스터·첨부만 학교 정책으로 못 받은 공지는 빈 칸이 있으면 학교 정책 줄과 원문 확인 칸이다', async () => {
  expect(await reasonsFor({ left_out: ['policy', 'link'], summary_table: [['내용', '채용'], ['일시', '']] })).toEqual([MSG.policy])
  expect(table()).toEqual([['내용', '채용'], ['일시', '원문 확인']])
})

test('포스터·첨부만 학교 정책으로 못 받았어도 빈 칸이 없으면 까닭 줄이 없다', async () => {
  expect(await reasonsFor({ left_out: ['policy'], summary_table: [['내용', '채용']] })).toEqual([])
})

test('본교 첨부를 가져오지 않은 공지는 빈 칸이 있을 때만 그 까닭을 보인다', async () => {
  expect(await reasonsFor({ left_out: ['portal'], summary_table: [['내용', '모집'], ['일시', '']] })).toEqual([MSG.portal])
})

test('본교 첨부를 가져오지 않았어도 빈 칸이 없으면 까닭 줄이 없다', async () => {
  expect(await reasonsFor({ left_out: ['portal'], summary_table: [['내용', '모집']] })).toEqual([])
})

test('학교 밖 링크에 내용이 있는 공지는 빈 칸이 있을 때 그 까닭을 보인다', async () => {
  expect(await reasonsFor({ left_out: ['link'], summary_table: [['내용', '채용'], ['일시', '']] })).toEqual([MSG.link])
})

test('다른 까닭 없이 요약 표가 없으면 요약할 내용을 찾지 못했다는 한 줄이다', async () => {
  expect(await reasonsFor({ summary_table: [] })).toEqual([MSG.noTable])
})

// 10/26 사용자: 빈 칸도 이름은 보이고 값은 '-'. 학교 정책으로 포스터·첨부를 못 받은 공지는 '원문 확인'. 연락처뿐이면 표를 그리지 않는다
const summary = () => screen.getByRole('heading', { name: '공지 요약' }).closest('section')!
const table = () => [...summary().querySelectorAll('dl.kv dt')].map((dt) => [dt.textContent, dt.nextElementSibling?.textContent])

test('요약 표의 빈 칸은 이름을 두고 값을 -로 보인다', async () => {
  const body = { ...program, summary_table: [['내용', '근로장학생 모집'], ['일시', ''], ['연락처', '']] }
  serve({ '/me': { body: student }, '/programs/41230': { body } })
  open('/programs/41230')
  await title()
  expect(table()).toEqual([['내용', '근로장학생 모집'], ['일시', '-'], ['연락처', '-']])
})

test('학교 정책으로 포스터·첨부를 못 받은 공지는 빈 칸을 원문 확인으로 보인다', async () => {
  const body = { ...program, needs_original: true, original_blocked: true, summary_table: [['내용', '채용'], ['일시', '']] }
  serve({ '/me': { body: student }, '/programs/41230': { body } })
  open('/programs/41230')
  await title()
  expect(table()).toEqual([['내용', '채용'], ['일시', '원문 확인']])
})

test('요약 표에 연락처 칸뿐이면 표를 그리지 않는다', async () => {
  const body = { ...program, needs_original: true, original_blocked: true, summary_table: [['연락처', '02-000-0000']] }
  serve({ '/me': { body: student }, '/programs/41230': { body } })
  open('/programs/41230')
  await title()
  expect(summary().querySelector('dl.kv')).toBeNull()
})

test('판정이 원문 확인 필요면 회색 알약만 보이고 조건 칩은 보이지 않는다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, verdict: 'check', needs_original: true } } })
  open('/programs/41230')
  await title()
  expect(document.querySelector('.detail-top .verdict-pill')?.textContent).toBe('원문 확인 필요')
  expect(document.querySelectorAll('.detail-top .match-chip')).toHaveLength(0)
})

test('판정이 담당자 문의 필요면 걸리는 조건 칩은 그대로 보인다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, verdict: 'check' } } })
  open('/programs/41230')
  await title()
  expect(document.querySelector('.detail-top .verdict-pill')?.textContent).toBe('담당자 문의 필요')
  expect(document.querySelectorAll('.detail-top .match-chip').length).toBeGreaterThan(0)
})

test('404 program_not_found면 찾을 수 없는 화면이다', async () => {
  serve({ '/me': { body: student }, '/programs/9': { status: 404, body: { detail: { code: 'program_not_found' } } } })
  open('/programs/9')
  expect(await screen.findByRole('heading', { name: '찾을 수 없는 화면이에요' })).toBeTruthy()
})

// 대표가 아닌 주소의 기록 하나만 바꿔 써서 뒤로 가면 들어오기 전 화면(/reviews/1)이다(shell 4-3절).
// 바꿔 쓴 주소에서 다시 받지 않는다(받으면 그동안 불러오는 중으로 깜빡인다).
test.each([
  ['앱을 열 때', true],
  ['앱 안에서 옮겨 올 때', false],
])('받은 식별자가 주소와 다르면(대표가 아닌 공지) 그 주소만 대표의 식별자로 바꿔 쓴다(%s)', async (_, first) => {
  const calls = serve({ '/me': { body: student }, '/programs/41231': { body: program } })
  const router = createMemoryRouter(routes, {
    initialEntries: first ? ['/reviews/1', '/programs/41231'] : ['/reviews/1'],
    initialIndex: first ? 1 : 0,
  })
  render(<App router={router} />)
  if (!first) {
    await screen.findByRole('heading', { name: '리뷰' })
    await act(() => router.navigate('/programs/41231'))
  }
  await title()
  await waitFor(() => expect(router.state.location.pathname).toBe('/programs/41230'))
  expect(router.state.historyAction).toBe('REPLACE')
  expect(screen.getByRole('heading', { level: 1, name: program.title })).toBeTruthy()
  expect(calls.filter((p) => p.startsWith('/programs'))).toEqual(['/programs/41231', '/programs/41231/experience'])
  await act(() => router.navigate(-1))
  expect(await screen.findByRole('heading', { name: '리뷰' })).toBeTruthy()
})

test.each(['abc', '12a', '..%2Fme'])('주소의 식별자가 숫자가 아니면(%s) 부르지 않고 찾을 수 없는 화면이다', async (id) => {
  const calls = serve({ '/me': { body: student } })
  open(`/programs/${id}`)
  expect(await screen.findByRole('heading', { name: '찾을 수 없는 화면이에요' })).toBeTruthy()
  // 점(/me/plans, /community/summary, /alerts)은 화면 틀이 따로 묻는다. 이 화면에서는 묻지 않아야 하지만 화면 틀이 알아보지 못한다(front.md F8 남은 것).
  expect(calls.filter((p) => p !== '/me/plans' && p !== '/community/summary' && p !== '/alerts')).toEqual(['/me'])
})

test('받지 못하면(500) 그 자리에 안내와 다시 시도다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { status: 500, body: {} } })
  open('/programs/41230')
  expect(await screen.findByText('프로그램을 불러오지 못했어요')).toBeTruthy()
  expect(screen.getByRole('button', { name: '다시 시도' })).toBeTruthy()
})

// 판정 줄, 비어 있는 내 정보 줄, 대신 지원(front.md F16, programs 3-5절)
const chip = (name: string) => screen.getByRole('button', { name })

// 결정 2026-10-26-card-verdict-wording: 카드와 같은 말이고, 기호는 지원 가능의 ✓만 둔다.
test.each([
  ['ok', false, '지원 가능', 'ok', 'M5 12l5 5L20 7'],
  ['no', false, '지원 불가', 'no', undefined],
  ['need_info', false, '정보 입력 필요', 'wait', undefined],
  ['check', false, '담당자 문의 필요', 'wait', undefined],
  ['check', true, '원문 확인 필요', 'none', undefined],
] as const)('판정 %s(원문 못 읽음 %s)의 알약은 모집 기간 아래 줄에 있고 이름·색·기호가 그 판정이다', async (verdict, original, name, color, path) => {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, verdict, needs_original: original } } })
  open('/programs/41230')
  await title()
  const pill = document.querySelector('.detail-top .row-chips .verdict-pill')!
  expect(pill.textContent).toBe(name)
  expect(pill.className).toBe(`verdict-pill ${color}`)
  expect(pill.querySelector('path')?.getAttribute('d')).toBe(path)
  expect(pill.querySelector('i')).toBeNull()
})

// 10/25 사용자 정함: 충족한 조건의 칩은 숨긴다(걸리는 조건만 보인다)
// 칩 앞 기호(✕, ?)는 두지 않는다(10/26 사용자). 상태는 칩 색과 화면 읽기 이름으로 안다
test('충족 칩은 숨기고 나머지 칩은 모두 보인다. 칩 앞에 기호가 없고 화면 읽기 이름에 상태가 붙는다', async () => {
  const unknown = { label: '수혜 이력 없음', state: 'unknown', tone: 'any', tip: '내 정보로는 판단할 수 없어 직접 확인이 필요해요' }
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, conds: [...program.conds, unknown] } } })
  open('/programs/41230')
  await title()
  const chips = [...document.querySelectorAll('.detail-top .row-chips .match-chip')]
  expect(chips.map((c) => c.className)).toEqual([
    'match-chip match-chip--fail',
    'match-chip match-chip--missing',
    'match-chip match-chip--unknown',
  ])
  expect(screen.getByRole('button', { name: '1~3학년 미충족', description: '나의 학년 4학년 · 1~3학년 대상' }).textContent).toMatch(/^1~3학년/)
  expect(screen.queryByRole('button', { name: '학점 3.0 이상 충족' })).toBeNull()
  expect(chip('소득 8분위 이하 정보 없음').textContent).toMatch(/^소득 8분위 이하/)
  expect(chip('수혜 이력 없음 확인 필요').textContent).toMatch(/^수혜 이력 없음/)
  expect(document.querySelector('.mc-mark')).toBeNull()
})

test('칩을 누르면 설명이 뜨고 한 번에 하나다. 다시 누르거나 바깥을 누르거나 Esc면 닫힌다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: program } })
  open('/programs/41230')
  await title()
  const shown = (c: HTMLElement) => c.getAttribute('aria-expanded')
  const fail = chip('1~3학년 미충족')
  const other = chip('소득 8분위 이하 정보 없음')  // 충족 칩은 보이지 않아 다른 칩으로 오간다
  expect(shown(fail)).toBe('false')
  await userEvent.click(fail)
  expect(shown(fail)).toBe('true')
  await userEvent.click(other)
  expect([shown(fail), shown(other)]).toEqual(['false', 'true'])
  await userEvent.click(other)
  expect(shown(other)).toBe('false')
  await userEvent.click(fail)
  await userEvent.click(screen.getByRole('heading', { level: 1 }))
  expect(shown(fail)).toBe('false')
  await userEvent.click(fail)
  await userEvent.keyboard('{Escape}')
  expect(shown(fail)).toBe('false')
})

test('비어 있는 내 정보마다 질문 문장과 입력하기다', async () => {
  const asks = [...program.asks, { field: 'langs', text: 'TOEIC이나 OPIc 성적 갖고 계신가요?' }]
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, asks } } })
  open('/programs/41230')
  await title()
  expect(screen.getAllByRole('button', { name: '입력하기' })).toHaveLength(2)
  expect(screen.getByRole('button', { name: '입력하기', description: '소득분위를 알려주시면 판단할 수 있어요' })).toBeTruthy()
  expect(screen.getByRole('button', { name: '입력하기', description: 'TOEIC이나 OPIc 성적 갖고 계신가요?' })).toBeTruthy()
})

test('비어 있는 내 정보가 없으면 입력하기 줄이 없다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, asks: [] } } })
  open('/programs/41230')
  await title()
  expect(screen.queryByRole('button', { name: '입력하기' })).toBeNull()
})

test('대신 지원할 프로그램이 있으면 구역 제목과 카드 하나이고 카드 아래 줄은 조회 수다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: program } })
  open('/programs/41230')
  await title()
  expect(screen.getByRole('heading', { level: 2, name: '대신 이건 지원할 수 있어요' })).toBeTruthy()
  expect(screen.getByRole('link', { name: /학과 학습 도우미 모집/ }).getAttribute('href')).toBe('/programs/41502')
  expect(screen.getByRole('img', { name: '조회 31명' })).toBeTruthy()
})

test('대신 지원할 프로그램이 없으면 그 구역이 없다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, alt: null } } })
  open('/programs/41230')
  await title()
  expect(screen.queryByText('대신 이건 지원할 수 있어요')).toBeNull()
})

test('졸업생 상세에는 판정 줄·입력하기·대신 지원이 없다', async () => {
  serve({ '/me': { body: alumni }, '/programs/41230': { body: programAlumni } })
  open('/programs/41230')
  await title()
  expect(document.querySelector('.verdict-pill, .match-chip')).toBeNull()
  expect(screen.queryByRole('button', { name: '입력하기' })).toBeNull()
  expect(screen.queryByText('대신 이건 지원할 수 있어요')).toBeNull()
})

test('가운데에 두면 말풍선(240px까지)이 화면 밖으로 나갈 칩은 넘치는 쪽 끝에 맞춘다', async () => {
  // 충족 칩은 보이지 않아(10/25) 보이는 칩이 넷이 되게 확인 필요 칩 둘을 더한다
  const tip = '내 정보로는 판단할 수 없어 직접 확인이 필요해요'
  const more = ['재학생', '수혜 이력 없음'].map((label) => ({ label, state: 'unknown', tone: 'any', tip }))
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, conds: [...program.conds, ...more] } } })
  open('/programs/41230')
  await title()
  // jsdom은 배치를 하지 않아 자리를 정해 준다. 화면은 320px이고 줄은 20~300px다.
  const place = (el: Element, left: number, right: number) =>
    Object.defineProperty(el, 'getBoundingClientRect', { value: () => ({ left, right }) })
  Object.defineProperty(document.documentElement, 'clientWidth', { value: 320, configurable: true })
  const chips = [...document.querySelectorAll<HTMLElement>('.match-chip')]
  // 첫 줄 가운데, 첫 줄 오른쪽 끝, 다음 줄 왼쪽 끝, 다음 줄 줄 끝 가까이지만 가운데에 두어도 화면에 들어가는 칩
  const at = [[110, 190], [240, 300], [20, 100], [170, 230]]
  chips.forEach((c, i) => place(c, at[i][0], at[i][1]))
  const edge = async (i: number) => {
    await userEvent.click(chips[i])
    return chips[i].dataset.edge
  }
  expect([await edge(0), await edge(1), await edge(2), await edge(3)]).toEqual([undefined, 'end', 'start', undefined])
  delete (document.documentElement as { clientWidth?: number }).clientWidth
})

test('다른 프로그램으로 옮기면 열린 말풍선을 닫는다', async () => {
  serve({
    '/me': { body: student },
    '/programs/41230': { body: program },
    '/programs/41502': { body: { ...program, id: 41502 } },
  })
  const router = open('/programs/41230')
  await title()
  await userEvent.click(chip('1~3학년 미충족'))
  await act(() => router.navigate('/programs/41502'))
  await waitFor(() => expect(router.state.navigation.state).toBe('idle'))
  expect(chip('1~3학년 미충족').getAttribute('aria-expanded')).toBe('false')
})

// 결정 2026-10-24-fewer-check-verdicts의 조건 없는 공지는 '원문 확인 필요'로 보인다(결정 2026-10-26-card-verdict-wording)
test('조건 없는 공지(no_conds)의 알약은 회색 "원문 확인 필요"이고 공지 요약에 조건을 찾지 못했다는 한 줄이 있다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, verdict: 'no_conds', conds: [], asks: [] } } })
  open('/programs/41230')
  await title()
  const pill = document.querySelector('.detail-top .row-chips .verdict-pill')!
  expect(pill.className).toBe('verdict-pill none')
  expect(pill.textContent).toBe('원문 확인 필요')
  expect(reasons()).toEqual([MSG.noConds])
})

test('조건을 모두 충족한 안내 공지(applies)의 알약은 초록 "나에게 해당"이다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, verdict: 'applies', conds: [], asks: [], alt: null } } })
  open('/programs/41230')
  await title()
  const pill = document.querySelector('.detail-top .row-chips .verdict-pill')!
  expect(pill.className).toBe('verdict-pill ok')
  expect(pill.textContent).toBe('나에게 해당')
  expect(pill.querySelector('svg')).toBeNull()
})

test('안내 공지(guide)는 판정 줄이 없다', async () => {
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, verdict: 'guide', conds: [], asks: [], alt: null } } })
  open('/programs/41230')
  await title()
  expect(document.querySelector('.verdict-pill, .match-chip')).toBeNull()
})

test('직접 확인할 조건(self) 칩은 회색으로 채우고 앞 기호 없이 화면 읽기 이름에 "직접 확인"이 붙는다', async () => {
  const self = { label: '운전면허 소지자', state: 'self', tone: 'any', tip: '본인이 해당하는지 직접 확인해 주세요' }
  serve({ '/me': { body: student }, '/programs/41230': { body: { ...program, conds: [self] } } })
  open('/programs/41230')
  await title()
  const c = screen.getByRole('button', { name: '운전면허 소지자 직접 확인', description: '본인이 해당하는지 직접 확인해 주세요' })
  expect(c.className).toBe('match-chip match-chip--self')
  expect(c.textContent).toMatch(/^운전면허 소지자/)
})
