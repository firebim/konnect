import { useState } from 'react'
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import type { Langs } from '../../../api/types.ts'
import { optionLabels, pickOption, renderWithRouter as render, shown } from '../../../components/selectTestUtils.ts'
import {
  CreditsField,
  GpaField,
  IncomeField,
  LangField,
  ScholarshipsField,
  TopikField,
} from './Grades.tsx'

const errorOf = (input: HTMLElement) =>
  (input.getAttribute('aria-describedby') ?? '')
    .split(' ')
    .filter(Boolean)
    .map((id) => document.getElementById(id)!)
    .find((el) => el.getAttribute('role') === 'status')?.textContent
const pressed = (name: string) => screen.getByRole('button', { name }).getAttribute('aria-pressed')

describe('평균 학점·직전 학기 이수학점', () => {
  function Item({ field: Field }: { field: typeof GpaField }) {
    const [v, setV] = useState('')
    return <Field value={v} onChange={setV} />
  }

  test('평균 학점은 단위 "/ 4.5", 4.6은 빨간 안내', async () => {
    const user = userEvent.setup()
    render(<Item field={GpaField} />)
    const input = screen.getByRole('textbox', { name: '평균 학점' })
    expect(screen.getByText('/ 4.5')).toBeTruthy()
    await user.type(input, '4.6')
    expect(errorOf(input)).toBe('0.00부터 4.50까지, 소수 둘째 자리까지 적어 주세요')
    await user.clear(input)
    // 비우면 입력 안 함이다.
    expect(errorOf(input)).toBeUndefined()
  })

  test('직전 학기 이수학점은 "예: 18"과 단위 "학점", 31은 빨간 안내', async () => {
    const user = userEvent.setup()
    render(<Item field={CreditsField} />)
    const input = screen.getByRole('textbox', { name: '직전 학기 이수학점' })
    expect(input.getAttribute('placeholder')).toBe('예: 18')
    expect(screen.getByText('학점')).toBeTruthy()
    await user.type(input, '31')
    expect(errorOf(input)).toBe('0학점부터 30학점까지 적어 주세요')
  })

  test('온보딩이 쓰는 모양: 평균 학점은 자리표시 "예: 3.8"', () => {
    function Gpa() {
      const [v, setV] = useState('')
      return <GpaField value={v} onChange={setV} placeholder="예: 3.8" />
    }
    render(<Gpa />)
    expect(screen.getByRole('textbox', { name: '평균 학점' }).getAttribute('placeholder')).toBe('예: 3.8')
  })

  test('이수학점 아래의 안내는 칸의 설명으로 읽히고, 31은 안내와 함께 빨간 안내', async () => {
    const user = userEvent.setup()
    function Credits() {
      const [v, setV] = useState('')
      return <CreditsField value={v} onChange={setV} hint="바로 앞 학기에 들은 학점이에요. 지금까지 쌓은 총 학점이 아니에요" />
    }
    render(<Credits />)
    const input = screen.getByRole('textbox', { name: '직전 학기 이수학점' })
    const hint = screen.getByText('바로 앞 학기에 들은 학점이에요. 지금까지 쌓은 총 학점이 아니에요')
    expect(input.getAttribute('aria-describedby')).toBe(hint.id)
    await user.type(input, '31')
    expect(errorOf(input)).toBe('0학점부터 30학점까지 적어 주세요')
    expect(input.getAttribute('aria-describedby')).toContain(hint.id)
  })
})

describe('어학 성적', () => {
  function Lang({ onChange, start = {} }: { onChange?: (v: Langs) => void; start?: Langs }) {
    const [v, setV] = useState<Langs>(start)
    return (
      <LangField
        value={v}
        onChange={(n) => {
          onChange?.(n)
          setV(n)
        }}
      />
    )
  }

  test('종류 칩 다섯 개를 여러 개 고르고, 고르기 전에는 점수 줄이 없다', async () => {
    const user = userEvent.setup()
    render(<Lang />)
    const group = screen.getByRole('group', { name: '어학 성적' })
    expect(within(group).getAllByRole('button').map((b) => b.textContent)).toEqual([
      'TOEIC',
      'TOEFL iBT',
      'IELTS',
      'TOEIC Speaking',
      'OPIc',
    ])
    expect(screen.queryByRole('textbox')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'TOEIC' }))
    await user.click(screen.getByRole('button', { name: 'OPIc' }))
    expect(pressed('TOEIC')).toBe('true')
    expect(pressed('OPIc')).toBe('true')
  })

  test('숫자 점수 칸은 빈 채로 열려 바로 빨간 안내이고, 범위 밖(TOEIC 995)이나 비워도 빨간 안내', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Lang onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: 'TOEIC' }))
    expect(onChange).toHaveBeenLastCalledWith({ TOEIC: '' })
    const input = screen.getByRole('textbox', { name: 'TOEIC' })
    expect(input.getAttribute('value')).toBe('')
    expect(screen.getByText('점')).toBeTruthy()
    expect(errorOf(input)).toBe('10점부터 990점까지 적어 주세요')
    await user.type(input, '850')
    expect(errorOf(input)).toBeUndefined()
    await user.clear(input)
    await user.type(input, '995')
    expect(errorOf(input)).toBe('10점부터 990점까지 적어 주세요')
    expect(onChange).toHaveBeenLastCalledWith({ TOEIC: '995' })
    await user.clear(input)
    expect(errorOf(input)).toBe('10점부터 990점까지 적어 주세요')
  })

  test("IELTS는 밴드, OPIc은 등급 고르기이고 '선택'으로 열려 고를 때까지 빨간 안내", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Lang onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: 'IELTS' }))
    const ielts = screen.getByRole('combobox', { name: 'IELTS' })
    expect(await optionLabels(user, ielts)).toEqual(['선택', '4.0', '4.5', '5.0', '5.5', '6.0', '6.5', '7.0', '7.5', '8.0', '8.5', '9.0'])
    expect(shown(ielts)).toBe('선택')
    expect(screen.getByText('밴드')).toBeTruthy()
    expect(onChange).toHaveBeenLastCalledWith({ IELTS: '' })
    expect(errorOf(ielts)).toBe('밴드를 골라 주세요')
    await pickOption(user, ielts, '7.5')
    expect(onChange).toHaveBeenLastCalledWith({ IELTS: '7.5' })
    expect(shown(ielts)).toBe('7.5')
    expect(errorOf(ielts)).toBeUndefined()
    // 골랐다가 '선택'으로 되돌리면 다시 빨간 안내
    await pickOption(user, ielts, '선택')
    expect(onChange).toHaveBeenLastCalledWith({ IELTS: '' })
    expect(errorOf(ielts)).toBe('밴드를 골라 주세요')
    // 다른 종류를 더해도 이미 고른 점수는 남아야 하므로 값을 다시 골라 둔 채로 더한다.
    await pickOption(user, ielts, '7.5')

    await user.click(screen.getByRole('button', { name: 'OPIc' }))
    const opic = screen.getByRole('combobox', { name: 'OPIc' })
    // AL이 위, NL이 아래
    expect(await optionLabels(user, opic)).toEqual(['선택', 'AL', 'IH', 'IM3', 'IM2', 'IM1', 'IL', 'NH', 'NM', 'NL'])
    expect(screen.getByText('등급')).toBeTruthy()
    expect(onChange).toHaveBeenLastCalledWith({ IELTS: '7.5', OPIc: '' })
    expect(errorOf(opic)).toBe('등급을 골라 주세요')
  })

  test('점수 줄은 칩 순서대로 놓이고, 칩을 다시 누르면 그 종류를 지운다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Lang onChange={onChange} start={{ OPIc: 'IM2', TOEIC: '850' }} />)
    expect(screen.getAllByRole('textbox').concat(screen.getAllByRole('combobox')).length).toBe(2)
    const rows = screen.getAllByText(/^(TOEIC|OPIc)$/, { selector: 'label' }).map((l) => l.textContent)
    expect(rows).toEqual(['TOEIC', 'OPIc'])
    await user.click(screen.getByRole('button', { name: 'TOEIC' }))
    expect(onChange).toHaveBeenLastCalledWith({ OPIc: 'IM2' })
    expect(screen.queryByRole('textbox', { name: 'TOEIC' })).toBeNull()
  })
})

describe('TOPIK', () => {
  test("칩 '아직 없어요'·'1급'~'6급', 처음엔 아무것도 고르지 않고 '아직 없어요'는 0", async () => {
    const user = userEvent.setup()
    function Topik({ onChange }: { onChange: (v: number) => void }) {
      const [v, setV] = useState<number | null>(null)
      return (
        <TopikField
          value={v}
          onChange={(n) => {
            onChange(n)
            setV(n)
          }}
        />
      )
    }
    const onChange = vi.fn()
    render(<Topik onChange={onChange} />)
    const chips = within(screen.getByRole('group', { name: '한국어능력(TOPIK)' })).getAllByRole('button')
    expect(chips.map((b) => b.textContent)).toEqual(['아직 없어요', '1급', '2급', '3급', '4급', '5급', '6급'])
    expect(chips.every((b) => b.getAttribute('aria-pressed') === 'false')).toBe(true)
    await user.click(screen.getByRole('button', { name: '아직 없어요' }))
    expect(onChange).toHaveBeenLastCalledWith(0)
    expect(pressed('아직 없어요')).toBe('true')
    await user.click(screen.getByRole('button', { name: '3급' }))
    expect(onChange).toHaveBeenLastCalledWith(3)
    expect(pressed('아직 없어요')).toBe('false')
  })
})

describe('소득분위', () => {
  test("고르기 '입력 안 함'·1~10, 단위 '분위', 입력 안 함은 null", async () => {
    const user = userEvent.setup()
    function Income({ onChange }: { onChange: (v: number | null) => void }) {
      const [v, setV] = useState<number | null>(null)
      return (
        <IncomeField
          value={v}
          onChange={(n) => {
            onChange(n)
            setV(n)
          }}
        />
      )
    }
    const onChange = vi.fn()
    render(<Income onChange={onChange} />)
    const select = screen.getByRole('combobox', { name: '소득분위' })
    // 비어 있으면 '입력 안 함'이 흐리지 않은 글자로 보인다
    expect(shown(select)).toBe('입력 안 함')
    expect(select.className).not.toContain('unpicked')
    expect(await optionLabels(user, select)).toEqual(['입력 안 함', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10'])
    expect(screen.getByText('분위')).toBeTruthy()
    await pickOption(user, select, '3')
    expect(onChange).toHaveBeenLastCalledWith(3)
    expect(shown(select)).toBe('3')
    await pickOption(user, select, '입력 안 함')
    expect(onChange).toHaveBeenLastCalledWith(null)
    expect(shown(select)).toBe('입력 안 함')
  })
})

describe('기존 수혜 장학금', () => {
  test('칩 네 개를 여러 개 고르고, 다시 누르면 뺀다', async () => {
    const user = userEvent.setup()
    function Scholarships({ onChange }: { onChange: (v: string[]) => void }) {
      const [v, setV] = useState<string[]>([])
      return (
        <ScholarshipsField
          value={v}
          onChange={(n) => {
            onChange(n)
            setV(n)
          }}
        />
      )
    }
    const onChange = vi.fn()
    render(<Scholarships onChange={onChange} />)
    const chips = within(screen.getByRole('group', { name: '기존 수혜 장학금' })).getAllByRole('button')
    expect(chips.map((b) => b.textContent)).toEqual(['국가장학금', '교내 성적장학금', '교내 근로장학금', '외부 장학금'])
    await user.click(screen.getByRole('button', { name: '국가장학금' }))
    await user.click(screen.getByRole('button', { name: '외부 장학금' }))
    expect(onChange).toHaveBeenLastCalledWith(['국가장학금', '외부 장학금'])
    await user.click(screen.getByRole('button', { name: '국가장학금' }))
    expect(onChange).toHaveBeenLastCalledWith(['외부 장학금'])
  })
})
