import { useState } from 'react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import departments from '../../../mocks/departments.json'
import { DeptField, IntlField, InterestsField, PurposesField } from './Profile.tsx'

const pressed = () =>
  screen
    .getAllByRole('button')
    .filter((b) => b.getAttribute('aria-pressed') === 'true')
    .map((b) => b.textContent)
const names = () => screen.getAllByRole('button').map((b) => b.textContent)

describe('학과', () => {
  function Dept({ onChange }: { onChange?: (v: string) => void }) {
    const [v, setV] = useState<string | null>('경영정보학부')
    return (
      <DeptField
        value={v}
        colleges={departments}
        onChange={(d) => {
          setV(d)
          onChange?.(d)
        }}
      />
    )
  }

  test('검색 칸 아래에 단과대학별로 묶은 목록이 늘 있고, 지금 학과가 골라져 있다', () => {
    render(<Dept />)
    expect(screen.getByRole('textbox', { name: '학과' }).getAttribute('placeholder')).toBe('학과를 검색하세요')
    const sw = screen.getByRole('group', { name: '소프트웨어융합대학' })
    expect(within(sw).getAllByRole('button').map((b) => b.textContent)).toEqual(['소프트웨어학부', '인공지능학부'])
    expect(pressed()).toEqual(['경영정보학부'])
  })

  test('적은 글자가 학과나 단과대학 이름에 든 것만 남는다(영문은 대소문자 무시)', async () => {
    const user = userEvent.setup()
    render(<Dept />)
    const input = screen.getByRole('textbox', { name: '학과' })
    await user.type(input, '소프트')
    expect(names()).toEqual(['소프트웨어학부', '인공지능학부'])
    await user.clear(input)
    await user.type(input, 'ai')
    expect(names()).toEqual(['AI빅데이터융합경영학과'])
  })

  test('적기만 해서는 값이 바뀌지 않고 목록에서 골라야 한다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Dept onChange={onChange} />)
    await user.type(screen.getByRole('textbox', { name: '학과' }), '인공지능학부')
    expect(onChange).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: '인공지능학부' }))
    expect(onChange).toHaveBeenCalledWith('인공지능학부')
    expect(pressed()).toEqual(['인공지능학부'])
  })

  test('결과가 없으면 "검색 결과가 없어요"', async () => {
    const user = userEvent.setup()
    render(<Dept />)
    expect(screen.getByRole('status').textContent).toBe('')
    await user.type(screen.getByRole('textbox', { name: '학과' }), '없는학과')
    expect(screen.queryAllByRole('button')).toEqual([])
    expect(screen.getByRole('status').textContent).toBe('검색 결과가 없어요')
  })
})

describe('신분', () => {
  test("칩 '내국인'·'유학생' 하나를 고른다", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<IntlField value={false} onChange={onChange} />)
    expect(within(screen.getByRole('group', { name: '신분' })).getAllByRole('button').map((b) => b.textContent)).toEqual([
      '내국인',
      '유학생',
    ])
    expect(pressed()).toEqual(['내국인'])
    await user.click(screen.getByRole('button', { name: '유학생' }))
    expect(onChange).toHaveBeenCalledWith(true)
  })
})

describe('관심 분야', () => {
  function Interests({ intl, onChange }: { intl: boolean; onChange?: (v: string[]) => void }) {
    const [v, setV] = useState<string[]>([])
    return (
      <InterestsField
        intl={intl}
        value={v}
        onChange={(x) => {
          setV(x)
          onChange?.(x)
        }}
      />
    )
  }

  test("내국인은 '국제교류', 유학생은 그 대신 '한국어·문화'", () => {
    const { unmount } = render(<Interests intl={false} />)
    expect(names()).toEqual(['장학', '취업·인턴', '국제교류', '교내활동', '학사·전공'])
    unmount()
    render(<Interests intl />)
    expect(names()).toEqual(['장학', '취업·인턴', '교내활동', '학사·전공', '한국어·문화'])
  })

  test('여러 개 고르고, 값은 카테고리 키다. 다시 누르면 뺀다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Interests intl onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: '장학' }))
    await user.click(screen.getByRole('button', { name: '한국어·문화' }))
    expect(onChange).toHaveBeenLastCalledWith(['sch', 'kor'])
    expect(pressed()).toEqual(['장학', '한국어·문화'])
    await user.click(screen.getByRole('button', { name: '장학' }))
    expect(onChange).toHaveBeenLastCalledWith(['kor'])
  })
})

describe('참여 목적', () => {
  test('여섯 칩을 여러 개 고른다', async () => {
    const user = userEvent.setup()
    function Purposes() {
      const [v, setV] = useState<string[]>([])
      return <PurposesField value={v} onChange={setV} />
    }
    render(<Purposes />)
    expect(within(screen.getByRole('group', { name: '참여 목적' })).getAllByRole('button').map((b) => b.textContent)).toEqual([
      '진로 탐색',
      '프로젝트 경험',
      '취업 준비',
      '해외 경험',
      '장학·생활비',
      '전공 심화',
    ])
    await user.click(screen.getByRole('button', { name: '취업 준비' }))
    await user.click(screen.getByRole('button', { name: '전공 심화' }))
    expect(pressed()).toEqual(['취업 준비', '전공 심화'])
  })
})
