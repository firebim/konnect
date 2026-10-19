import { useState } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { AcademicStatus, GradPlan } from '../../../api/types.ts'
import { NameField, SemAdmField, SemesterStepper, StatusField, nextGradPlan } from './Academic.tsx'

// 지금을 한국 시각 2026-10-26 12:00으로 고정한다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

// 칸 아래 빨간 안내는 칸의 설명으로 이어져 있다.
const errorOf = (input: HTMLElement) => {
  const id = input.getAttribute('aria-describedby')
  return id ? document.getElementById(id)?.textContent : undefined
}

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
    await user.type(input, '홍')
    expect(errorOf(input)).toBeUndefined()
    await user.clear(input)
    expect(errorOf(input)).toBe('이름을 적어 주세요')
    expect(input.getAttribute('aria-invalid')).toBe('true')
  })
})

describe('학사상태', () => {
  function Status({ onChange }: { onChange?: (s: AcademicStatus, g: GradPlan | null) => void }) {
    const [s, setS] = useState<AcademicStatus>('재학')
    const [g, setG] = useState<GradPlan | null>(null)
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

  test('졸업예정을 고르면 연도는 올해~3년 뒤, 처음 값은 오늘 뒤 가장 가까운 2월이나 8월', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Status onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: '졸업예정' }))
    expect(onChange).toHaveBeenLastCalledWith('졸업예정', { year: 2027, term: 2 })
    const year = screen.getByRole('combobox', { name: '졸업 예정 연도' }) as HTMLSelectElement
    const term = screen.getByRole('combobox', { name: '졸업 예정 달' }) as HTMLSelectElement
    expect([...year.options].map((o) => o.text)).toEqual(['2026', '2027', '2028', '2029'])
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

  test('한 줄 두 칸과 아래 작은 글씨', () => {
    render(<SemAdm />)
    expect(screen.getByRole('group', { name: '몇 학기 차 / 입학년도' })).toBeTruthy()
    expect(screen.getByRole('textbox', { name: '몇 학기 차' }).getAttribute('placeholder')).toBe('예: 5')
    expect(screen.getByRole('textbox', { name: '입학년도' }).getAttribute('placeholder')).toBe('예: 2023')
    expect(screen.getByText('휴학 중이면 돌아가서 다닐 학기를 적어 주세요')).toBeTruthy()
  })

  test('범위 밖이면 칸마다 빨간 안내, 고치면 사라진다', async () => {
    const user = userEvent.setup()
    render(<SemAdm />)
    const sem = screen.getByRole('textbox', { name: '몇 학기 차' })
    const adm = screen.getByRole('textbox', { name: '입학년도' })
    await user.type(sem, '9')
    await user.type(adm, '1989')
    expect(errorOf(sem)).toBe('1학기부터 8학기까지 적어 주세요')
    expect(errorOf(adm)).toBe('1990년부터 올해까지 네 자리로 적어 주세요')
    await user.clear(sem)
    await user.type(sem, '5')
    await user.clear(adm)
    await user.type(adm, '2023')
    expect(errorOf(sem)).toBeUndefined()
    expect(errorOf(adm)).toBeUndefined()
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
