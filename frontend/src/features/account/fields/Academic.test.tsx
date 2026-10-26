import { useState } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { AcademicStatus, GradPlan } from '../../../api/types.ts'
import { AdmYearField, NameField, SemAdmField, SemesterStepper, StatusField, nextGradPlan } from './Academic.tsx'

// 지금을 한국 시각 2026-10-26 12:00으로 고정한다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

// 칸의 설명으로 이어진 것들(작은 글씨, 빨간 안내)
const describedBy = (input: HTMLElement) =>
  (input.getAttribute('aria-describedby') ?? '')
    .split(' ')
    .filter(Boolean)
    .map((id) => document.getElementById(id)!)
const errorOf = (input: HTMLElement) => describedBy(input).find((el) => el.getAttribute('role') === 'status')?.textContent

describe('이름', () => {
  function Name() {
    const [v, setV] = useState('')
    return <NameField value={v} onChange={setV} />
  }

  test('자리표시 "예: 홍길동", 20자까지', () => {
    render(<Name />)
    const input = screen.getByRole('textbox', { name: '이름' })
    expect(input.getAttribute('placeholder')).toBe('예: 홍길동')
    expect(input.getAttribute('maxlength')).toBe('20')
  })

  test('빈 칸으로 열 때는 안내가 없고, 적었다가 지우면 빨간 안내', async () => {
    const user = userEvent.setup()
    render(<Name />)
    const input = screen.getByRole('textbox', { name: '이름' })
    expect(errorOf(input)).toBeUndefined()
    // 안내가 생길 때 읽히도록 알림 칸은 처음부터 비어 있는 채로 있다.
    expect(screen.getByRole('status').textContent).toBe('')
    await user.type(input, '홍')
    expect(errorOf(input)).toBeUndefined()
    await user.clear(input)
    expect(errorOf(input)).toBe('이름을 적어 주세요')
    expect(input.getAttribute('aria-invalid')).toBe('true')
  })
})

describe('학사상태', () => {
  function Status({
    onChange,
    start = ['재학', null],
  }: {
    onChange?: (s: AcademicStatus, g: GradPlan | null) => void
    start?: [AcademicStatus, GradPlan | null]
  }) {
    const [s, setS] = useState<AcademicStatus>(start[0])
    const [g, setG] = useState<GradPlan | null>(start[1])
    return (
      <StatusField
        status={s}
        gradPlan={g}
        onChange={(s, g) => {
          setS(s)
          setG(g)
          onChange?.(s, g)
        }}
      />
    )
  }
  const pressed = () =>
    screen
      .getAllByRole('button')
      .filter((b) => b.getAttribute('aria-pressed') === 'true')
      .map((b) => b.textContent)

  test('칩 셋, 졸업예정이 아니면 졸업 예정 시점이 없다', () => {
    render(<Status />)
    expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['재학', '휴학', '졸업예정'])
    expect(pressed()).toEqual(['재학'])
    expect(screen.queryByRole('combobox')).toBeNull()
  })

  test('졸업예정을 고르면 연도는 처음 시점의 해~올해로부터 3년 뒤, 처음 값은 오늘 뒤 가장 가까운 2월이나 8월', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Status onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: '졸업예정' }))
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2027, term: 2 })
    const year = screen.getByRole('combobox', { name: '졸업 예정 연도' }) as HTMLSelectElement
    const term = screen.getByRole('combobox', { name: '졸업 예정 달' }) as HTMLSelectElement
    // 이미 지난 올해 2월·8월은 나오지 않는다
    expect([...year.options].map((o) => o.text)).toEqual(['2027', '2028', '2029'])
    expect([...term.options].map((o) => o.text)).toEqual(['2월', '8월'])
    expect([year.value, term.value]).toEqual(['2027', '2'])

    await user.selectOptions(term, '8월')
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2027, term: 8 })
    await user.selectOptions(year, '2029')
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2029, term: 8 })
  })

  test('다른 상태로 바꾸면 졸업 예정 시점을 비운다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Status onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: '졸업예정' }))
    await user.click(screen.getByRole('button', { name: '휴학' }))
    expect(onChange).toHaveBeenLastCalledWith('휴학', null)
    expect(pressed()).toEqual(['휴학'])
    expect(screen.queryByRole('combobox')).toBeNull()
  })

  test('저장된 연도가 목록 밖(해가 바뀜)이면 범위 안의 연도를 보이고, 달만 바꿔도 보이는 연도로 보낸다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Status onChange={onChange} start={['졸업예정', { year: 2025, term: 8 }]} />)
    const year = screen.getByRole('combobox', { name: '졸업 예정 연도' }) as HTMLSelectElement
    expect(year.value).toBe('2027')
    await user.selectOptions(screen.getByRole('combobox', { name: '졸업 예정 달' }), '2월')
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2027, term: 2 })
  })

  test('올해 안에 아직 안 온 달만 보인다: 첫 시점이 올해 8월이면 올해는 8월뿐이고, 올해로 옮기면 8월로 간다', async () => {
    vi.setSystemTime(new Date('2026-03-10T12:00:00+09:00'))
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Status onChange={onChange} start={['졸업예정', null]} />)
    const year = screen.getByRole('combobox', { name: '졸업 예정 연도' }) as HTMLSelectElement
    const term = screen.getByRole('combobox', { name: '졸업 예정 달' }) as HTMLSelectElement
    expect([...year.options].map((o) => o.text)).toEqual(['2026', '2027', '2028', '2029'])
    expect([...term.options].map((o) => o.text)).toEqual(['8월'])

    await user.selectOptions(year, '2028')
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2028, term: 8 })
    expect([...term.options].map((o) => o.text)).toEqual(['2월', '8월'])
    await user.selectOptions(term, '2월')
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2028, term: 2 })
    await user.selectOptions(year, '2026')
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2026, term: 8 })
    expect([...term.options].map((o) => o.text)).toEqual(['8월'])
  })

  test('저장된 시점이 이미 지났으면 첫 시점으로 보인다', () => {
    vi.setSystemTime(new Date('2026-03-10T12:00:00+09:00'))
    render(<Status start={['졸업예정', { year: 2026, term: 2 }]} />)
    expect((screen.getByRole('combobox', { name: '졸업 예정 연도' }) as HTMLSelectElement).value).toBe('2026')
    expect((screen.getByRole('combobox', { name: '졸업 예정 달' }) as HTMLSelectElement).value).toBe('8')
  })

  test('졸업예정인데 시점이 비어 있으면 처음 값을 보이고, 달만 바꿔도 그 연도로 보낸다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Status onChange={onChange} start={['졸업예정', null]} />)
    expect((screen.getByRole('combobox', { name: '졸업 예정 연도' }) as HTMLSelectElement).value).toBe('2027')
    await user.selectOptions(screen.getByRole('combobox', { name: '졸업 예정 달' }), '8월')
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2027, term: 8 })
  })

  test.each([
    ['2026-01-15', ['2026', '2027', '2028', '2029'], ['2월', '8월']],
    ['2026-02-10', ['2026', '2027', '2028', '2029'], ['8월']],
    ['2026-07-31', ['2026', '2027', '2028', '2029'], ['8월']],
    ['2026-08-01', ['2027', '2028', '2029'], ['2월', '8월']],
    ['2026-12-31', ['2027', '2028', '2029'], ['2월', '8월']],
  ])('오늘이 %s면 연도 목록은 %o, 첫 해의 달은 %o', (day, years, terms) => {
    vi.setSystemTime(new Date(`${day}T12:00:00+09:00`))
    render(<Status start={['졸업예정', null]} />)
    const text = (name: string) => [...(screen.getByRole('combobox', { name }) as HTMLSelectElement).options].map((o) => o.text)
    expect(text('졸업 예정 연도')).toEqual(years)
    expect(text('졸업 예정 달')).toEqual(terms)
  })

  test.each([
    ['2026-01-15', { year: 2026, term: 2 }],
    ['2026-02-10', { year: 2026, term: 8 }],
    ['2026-07-31', { year: 2026, term: 8 }],
    ['2026-08-01', { year: 2027, term: 2 }],
    ['2026-12-31', { year: 2027, term: 2 }],
  ])('오늘이 %s면 처음 값은 %o(이번 달은 치지 않는다)', (day, plan) => {
    vi.setSystemTime(new Date(`${day}T12:00:00+09:00`))
    expect(nextGradPlan()).toEqual(plan)
  })
})

describe('몇 학기 차 / 입학년도', () => {
  function SemAdm() {
    const [sem, setSem] = useState('')
    const [adm, setAdm] = useState('')
    return <SemAdmField sem={sem} adm={adm} onSem={setSem} onAdm={setAdm} />
  }

  // 올해부터 1990년까지, 최신 연도가 위
  const years = Array.from({ length: 2026 - 1990 + 1 }, (_, i) => String(2026 - i))
  const optionsOf = (select: HTMLElement) => [...(select as HTMLSelectElement).options].map((o) => o.text)

  test('한 줄 두 칸과 아래 작은 글씨', () => {
    render(<SemAdm />)
    expect(screen.getByRole('group', { name: '몇 학기 차 / 입학년도' })).toBeTruthy()
    expect(screen.getByRole('textbox', { name: '몇 학기 차' }).getAttribute('placeholder')).toBe('예: 5')
    const adm = screen.getByRole('combobox', { name: '입학년도' })
    expect(screen.getByText('년')).toBeTruthy()
    const hint = screen.getByText('휴학 중이면 돌아가서 다닐 학기를 적어 주세요')
    expect(describedBy(screen.getByRole('textbox', { name: '몇 학기 차' }))).toEqual([hint])
    expect(adm.getAttribute('aria-required')).toBe('true')
  })

  test('입학년도는 처음엔 "선택", 올해부터 1990년까지 최신 연도가 위인 고르기', async () => {
    const user = userEvent.setup()
    render(<SemAdm />)
    const adm = screen.getByRole('combobox', { name: '입학년도' }) as HTMLSelectElement
    expect(optionsOf(adm)).toEqual(['선택', ...years])
    expect(adm.value).toBe('')
    await user.selectOptions(adm, '2023')
    expect(adm.value).toBe('2023')
  })

  test('몇 학기 차가 범위 밖이면 빨간 안내, 고치면 사라진다', async () => {
    const user = userEvent.setup()
    render(<SemAdm />)
    const sem = screen.getByRole('textbox', { name: '몇 학기 차' })
    await user.type(sem, '9')
    expect(errorOf(sem)).toBe('1학기부터 8학기까지 적어 주세요')
    await user.clear(sem)
    await user.type(sem, '5')
    expect(errorOf(sem)).toBeUndefined()
  })
})

describe('입학년도(내 정보 항목 창)', () => {
  function Adm() {
    const [v, setV] = useState('2023')
    return <AdmYearField value={v} onChange={setV} />
  }

  test('지금 값이 골라진 고르기 칸과 단위 년, 올해부터 1990년까지 최신 연도가 위', async () => {
    const user = userEvent.setup()
    render(<Adm />)
    const select = screen.getByRole('combobox', { name: '입학년도' }) as HTMLSelectElement
    expect(screen.getByText('년')).toBeTruthy()
    expect([...select.options].map((o) => o.text)).toEqual(['선택', ...Array.from({ length: 37 }, (_, i) => String(2026 - i))])
    expect(select.value).toBe('2023')
    await user.selectOptions(select, '2026')
    expect(select.value).toBe('2026')
  })
})

describe('이수 학기', () => {
  function Stepper({ start }: { start: number }) {
    const [v, setV] = useState(start)
    return <SemesterStepper value={v} onChange={setV} />
  }
  const minus = () => screen.getByRole('button', { name: '한 학기 줄이기' })
  const plus = () => screen.getByRole('button', { name: '한 학기 늘리기' })

  test('0에서는 −가 흐리고 눌러도 그대로, +로 늘린다', async () => {
    const user = userEvent.setup()
    render(<Stepper start={0} />)
    expect(minus().getAttribute('aria-disabled')).toBe('true')
    await user.click(minus())
    expect(screen.getByText('0')).toBeTruthy()
    await user.click(plus())
    expect(screen.getByText('1')).toBeTruthy()
    expect(minus().getAttribute('aria-disabled')).toBe('false')
  })

  test('8에서는 +가 흐리고 눌러도 그대로', async () => {
    const user = userEvent.setup()
    render(<Stepper start={7} />)
    await user.click(plus())
    expect(plus().getAttribute('aria-disabled')).toBe('true')
    await user.click(plus())
    expect(screen.getByText('8')).toBeTruthy()
  })
})
