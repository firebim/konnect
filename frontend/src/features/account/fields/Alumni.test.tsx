import { useState } from 'react'
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { Career } from '../../../api/types.ts'
import { optionLabels, pickOption, renderWithRouter as render, shown } from '../../../components/selectTestUtils.ts'
import { Toaster } from '../../../components/Toast.tsx'
import { AlumAdmField, AlumGradField, CareerField, GradTermField, careerOk } from './Alumni.tsx'

// 지금을 한국 시각 2026-10-26 12:00으로 고정한다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-26T12:00:00+09:00'))
})
afterEach(() => {
  vi.useRealTimers()
})

const select = (name: string, root: HTMLElement = document.body) => within(root).getByRole('combobox', { name })
// 칸을 눌러 목록 창을 열고 선택지 이름을 읽은 뒤 닫는다.
const options = (user: ReturnType<typeof userEvent.setup>, name: string, root?: HTMLElement) => optionLabels(user, select(name, root))
// to년부터 from년까지 내림차순
const years = (to: number, from: number) => Array.from({ length: to - from + 1 }, (_, i) => String(to - i))
const pressed = (group: HTMLElement) =>
  within(group)
    .getAllByRole('button')
    .filter((b) => b.getAttribute('aria-pressed') === 'true')
    .map((b) => b.textContent)
const errorOf = (input: HTMLElement) =>
  (input.getAttribute('aria-describedby') ?? '')
    .split(' ')
    .filter(Boolean)
    .map((id) => document.getElementById(id)!)
    .find((el) => el.getAttribute('role') === 'status')?.textContent

describe('입학년도·졸업년도(온보딩)', () => {
  function Years() {
    const [adm, setAdm] = useState<number | null>(null)
    const [grad, setGrad] = useState<number | null>(null)
    return (
      <>
        <AlumAdmField value={adm} grad={grad} onChange={setAdm} />
        <AlumGradField value={grad} adm={adm} onChange={setGrad} />
      </>
    )
  }

  test("처음에는 흐린 '선택', 입학은 1980~작년·졸업은 1981~올해를 최근 해부터", async () => {
    const user = userEvent.setup()
    render(<Years />)
    expect([shown(select('입학년도')), shown(select('졸업년도'))]).toEqual(['선택', '선택'])
    expect(select('입학년도').className).toContain('unpicked')
    expect(await options(user, '입학년도')).toEqual(years(2025, 1980))
    expect(await options(user, '졸업년도')).toEqual(years(2026, 1981))
    expect(screen.getAllByText('년')).toHaveLength(2)
  })

  test('하나를 고르면 다른 쪽 목록을 걸러 거꾸로 고르지 못한다', async () => {
    const user = userEvent.setup()
    render(<Years />)
    await pickOption(user, select('입학년도'), '2015')
    expect(await options(user, '졸업년도')).toEqual(years(2026, 2016))
    await pickOption(user, select('졸업년도'), '2020')
    expect(await options(user, '입학년도')).toEqual(years(2019, 1980))
    expect([shown(select('입학년도')), shown(select('졸업년도'))]).toEqual(['2015', '2020'])
  })
})

describe('졸업 시기(내 정보 항목 창)', () => {
  test('연도는 입학년도 다음 해~올해, 달은 2월·8월. 하나만 바꿔도 둘을 함께 보낸다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<GradTermField year={2021} term={2} adm={2015} onChange={onChange} />)
    expect(screen.getByRole('group', { name: '졸업 시기' })).toBeTruthy()
    expect(await options(user, '졸업 연도')).toEqual(years(2026, 2016))
    expect(await options(user, '졸업 달')).toEqual(['2월', '8월'])
    expect([shown(select('졸업 연도')), shown(select('졸업 달'))]).toEqual(['2021', '2월'])
    await pickOption(user, select('졸업 달'), '8월')
    expect(onChange).toHaveBeenLastCalledWith(2021, 8)
    await pickOption(user, select('졸업 연도'), '2023')
    expect(onChange).toHaveBeenLastCalledWith(2023, 2)
  })
})

describe('경력', () => {
  const WORKING: Career = {
    status: '재직 중',
    industry: '금융',
    industry_etc: null,
    jobs: ['기획'],
    job_etc: null,
    years: '1~3년 차',
    prev: null,
  }

  function CareerBox({
    start = null,
    share = true,
    onChange,
    onAgreeShare = () => {},
  }: {
    start?: Career | null
    share?: boolean
    onChange?: (c: Career | null) => void
    onAgreeShare?: () => void
  }) {
    const [v, setV] = useState<Career | null>(start)
    return (
      <>
        <CareerField
          value={v}
          share={share}
          onChange={(c) => {
            setV(c)
            onChange?.(c)
          }}
          onAgreeShare={onAgreeShare}
        />
        <Toaster />
      </>
    )
  }
  const statusGroup = () => screen.getByRole('group', { name: '지금 무엇을 하고 있나요 (선택)' })
  const jobsGroup = (root: HTMLElement = document.body) => within(root).getByRole('group', { name: '직무 (최대 2개)' })
  const pickStatus = (user: ReturnType<typeof userEvent.setup>, s: string) =>
    user.click(within(statusGroup()).getByRole('button', { name: s }))

  test('지금 상태 칩 다섯. 처음엔 고른 것이 없고 업종·직무·연차도 없다', () => {
    render(<CareerBox />)
    expect(within(statusGroup()).getAllByRole('button').map((b) => b.textContent)).toEqual([
      '재직 중',
      '창업 또는 프리랜서',
      '취업 준비 중',
      '대학원 진학',
      '기타',
    ])
    expect(pressed(statusGroup())).toEqual([])
    expect(screen.queryByRole('combobox', { name: '업종' })).toBeNull()
    expect(screen.queryByRole('group', { name: '직무 (최대 2개)' })).toBeNull()
    expect(screen.queryByRole('group', { name: '연차' })).toBeNull()
    expect(screen.getByRole('button', { name: '+ 이전 경력 추가 (선택)' })).toBeTruthy()
  })

  test('재직 중이면 업종·직무·연차가 열리고, 업종을 고르면 예시 한 줄', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<CareerBox onChange={onChange} />)
    await pickStatus(user, '재직 중')
    expect(await options(user, '업종')).toEqual([
      '선택',
      'IT·플랫폼',
      'IT 서비스·SI·컨설팅',
      '금융',
      '경영·전략 컨설팅',
      '제조·전자·자동차',
      '유통·소비재·커머스',
      '미디어·콘텐츠·엔터',
      '공공기관·공기업',
      '스타트업',
      '교육·연구',
      '기타',
    ])
    expect(shown(select('업종'))).toBe('선택')
    await pickOption(user, select('업종'), '금융')
    expect(screen.getByText('예: 은행, 증권, 보험, 카드, 핀테크')).toBeTruthy()

    const years = screen.getByRole('group', { name: '연차' })
    expect(within(years).getAllByRole('button').map((b) => b.textContent)).toEqual(['1~3년 차', '4~7년 차', '8년 차 이상'])
    await user.click(within(years).getByRole('button', { name: '4~7년 차' }))
    expect(onChange).toHaveBeenLastCalledWith({
      status: '재직 중',
      industry: '금융',
      industry_etc: null,
      jobs: [],
      job_etc: null,
      years: '4~7년 차',
      prev: null,
    })
  })

  test("업종이 '기타'면 예시 대신 글자 칸. 비어 있는 동안 빨간 안내, 다른 업종으로 바꾸면 적은 글을 지운다", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<CareerBox onChange={onChange} />)
    await pickStatus(user, '창업 또는 프리랜서')
    await pickOption(user, select('업종'), '기타')
    const etc = screen.getByRole('textbox', { name: '기타 업종' })
    expect(etc.getAttribute('placeholder')).toBe('업종을 적어 주세요')
    expect(etc.getAttribute('maxlength')).toBe('30')
    expect(screen.queryByText(/^예: /)).toBeNull()
    // '기타'를 고르는 순간 반드시 적어야 하는 칸이 비어 있다(3-10절).
    expect(errorOf(etc)).toBe('1자부터 30자까지 적어 주세요')
    await user.type(etc, '물류')
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ industry: '기타', industry_etc: '물류' }))
    expect(errorOf(etc)).toBeUndefined()
    await user.clear(etc)
    expect(errorOf(etc)).toBe('1자부터 30자까지 적어 주세요')
    await pickOption(user, select('업종'), 'IT·플랫폼')
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ industry: 'IT·플랫폼', industry_etc: null }))
    expect(screen.queryByRole('textbox', { name: '기타 업종' })).toBeNull()
  })

  test("업종을 '기타' 그대로 다시 골라도 적은 글은 지워지지 않는다", async () => {
    const user = userEvent.setup()
    render(<CareerBox onChange={vi.fn()} />)
    await pickStatus(user, '창업 또는 프리랜서')
    await pickOption(user, select('업종'), '기타')
    await user.type(screen.getByRole('textbox', { name: '기타 업종' }), '물류')
    await pickOption(user, select('업종'), '기타')
    expect(screen.getByRole<HTMLInputElement>('textbox', { name: '기타 업종' }).value).toBe('물류')
  })

  test("업종은 '선택'으로 다시 비울 수 있다", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<CareerBox start={WORKING} onChange={onChange} />)
    await pickOption(user, select('업종'), '선택')
    expect(onChange).toHaveBeenLastCalledWith({ ...WORKING, industry: null })
    expect(screen.queryByText(/^예: /)).toBeNull()
  })

  test('직무는 2개까지 고르고 고른 직무마다 설명 한 줄. 세 번째는 토스트', async () => {
    const user = userEvent.setup()
    render(<CareerBox />)
    await pickStatus(user, '재직 중')
    const jobs = jobsGroup()
    await user.click(within(jobs).getByRole('button', { name: '기획' }))
    await user.click(within(jobs).getByRole('button', { name: '데이터' }))
    expect(screen.getByText('기획: 서비스·상품 기획, PM/PO, 전략기획')).toBeTruthy()
    expect(screen.getByText('데이터: 데이터 분석, 데이터 엔지니어, AI·머신러닝')).toBeTruthy()
    await user.click(within(jobs).getByRole('button', { name: '개발' }))
    expect(await screen.findByText('직무는 2개까지 고를 수 있어요')).toBeTruthy()
    expect(pressed(jobs)).toEqual(['기획', '데이터'])
    await user.click(within(jobs).getByRole('button', { name: '기획' }))
    expect(pressed(jobs)).toEqual(['데이터'])
    expect(screen.queryByText(/^기획: /)).toBeNull()
  })

  test("직무 '기타'는 설명 대신 글자 칸이고, '기타'를 빼면 적은 글을 지운다", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<CareerBox onChange={onChange} />)
    await pickStatus(user, '재직 중')
    await user.click(within(jobsGroup()).getByRole('button', { name: '기타' }))
    const etc = screen.getByRole('textbox', { name: '기타 직무' })
    expect(etc.getAttribute('placeholder')).toBe('직무를 적어 주세요')
    expect(errorOf(etc)).toBe('1자부터 30자까지 적어 주세요')
    expect(screen.queryByText(/^기타: /)).toBeNull()
    await user.type(etc, '리서치')
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ jobs: ['기타'], job_etc: '리서치' }))
    await user.click(within(jobsGroup()).getByRole('button', { name: '기타' }))
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ jobs: [], job_etc: null }))
    expect(screen.queryByRole('textbox', { name: '기타 직무' })).toBeNull()
  })

  test('일하는 상태끼리 바꾸면 그대로 두고, 일하지 않는 상태로 바꾸면 업종·직무·연차를 지운다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<CareerBox start={WORKING} onChange={onChange} />)
    expect(pressed(statusGroup())).toEqual(['재직 중'])
    await pickStatus(user, '창업 또는 프리랜서')
    expect(onChange).toHaveBeenLastCalledWith({ ...WORKING, status: '창업 또는 프리랜서' })
    await pickStatus(user, '대학원 진학')
    expect(onChange).toHaveBeenLastCalledWith({
      status: '대학원 진학',
      industry: null,
      industry_etc: null,
      jobs: [],
      job_etc: null,
      years: null,
      prev: null,
    })
    expect(screen.queryByRole('combobox', { name: '업종' })).toBeNull()
    expect(screen.queryByRole('group', { name: '연차' })).toBeNull()
    await pickStatus(user, '재직 중')
    expect(shown(select('업종'))).toBe('선택')
  })

  test("'+ 이전 경력 추가'를 누르면 제목·'지우기'·업종·직무가 열리고, '지우기'로 없앤다", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<CareerBox start={WORKING} onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: '+ 이전 경력 추가 (선택)' }))
    // 누른 버튼이 사라지므로 초점을 새로 열린 제목으로 옮긴다.
    expect(document.activeElement).toBe(screen.getByRole('heading', { name: '이전 경력 (선택)' }))
    const prev = screen.getByRole('group', { name: '이전 경력 (선택)' })
    await pickOption(user, select('업종', prev), '금융')
    await user.click(within(jobsGroup(prev)).getByRole('button', { name: '개발' }))
    expect(onChange).toHaveBeenLastCalledWith({
      ...WORKING,
      prev: { industry: '금융', industry_etc: null, jobs: ['개발'], job_etc: null },
    })
    await user.click(screen.getByRole('button', { name: '이전 경력 지우기' }))
    expect(onChange).toHaveBeenLastCalledWith(WORKING)
    expect(screen.queryByRole('group', { name: '이전 경력 (선택)' })).toBeNull()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: '+ 이전 경력 추가 (선택)' }))
  })

  test('지금 상태도 이전 경력도 없으면 경력은 null이다', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<CareerBox onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: '+ 이전 경력 추가 (선택)' }))
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ status: null, prev: expect.any(Object) }))
    await user.click(screen.getByRole('button', { name: '이전 경력 지우기' }))
    expect(onChange).toHaveBeenLastCalledWith(null)
  })

  test("동문 정보 제공에 동의하지 않았으면 연차와 이전 경력 자리에 안내와 '동의하기'", async () => {
    const user = userEvent.setup()
    const onAgreeShare = vi.fn()
    render(<CareerBox share={false} onAgreeShare={onAgreeShare} />)
    await pickStatus(user, '재직 중')
    expect(select('업종')).toBeTruthy()
    expect(jobsGroup()).toBeTruthy()
    expect(screen.queryByRole('group', { name: '연차' })).toBeNull()
    expect(screen.queryByRole('button', { name: '+ 이전 경력 추가 (선택)' })).toBeNull()
    expect(screen.getByText('연차·이전 경력은 동문 정보 학과 제공에도 동의하면 입력할 수 있어요')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: '동의하기' }))
    expect(onAgreeShare).toHaveBeenCalledOnce()
  })

  describe("값 검사: '기타'를 골랐으면 적은 글이 1~30자(4-6절)", () => {
    const part = { industry: '기타', industry_etc: '물류', jobs: ['기타'], job_etc: '리서치' }
    test.each([
      ['비어 있음', null],
      ['기타 없음', WORKING],
      ['기타와 글', { ...WORKING, ...part, prev: part }],
    ])('%s: 맞다', (_, c) => {
      expect(careerOk(c)).toBe(true)
    })
    test.each([
      ['업종 기타에 글 없음', { ...WORKING, industry: '기타' }],
      ['직무 기타에 공백만', { ...WORKING, jobs: ['기타'], job_etc: '   ' }],
      ['이전 경력의 업종 기타에 글 없음', { ...WORKING, prev: { ...part, industry_etc: '' } }],
    ])('%s: 틀리다', (_, c) => {
      expect(careerOk(c)).toBe(false)
    })
  })
})
