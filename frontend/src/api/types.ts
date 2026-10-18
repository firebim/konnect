// 주고받는 데이터 모양. 서버가 생기기 전에는 각 모듈 명세 6절의 칸 이름대로 손으로 더한다(base 6-3절).

// programs 6-2절 GET /api/programs의 items 한 줄
export type ProgramItem = {
  id: number
  title: string
  dept: string
  category: string | null // 카테고리 키(sch 등). 아직 못 정했으면 null
  summary: string | null
  info: string | null
  apply_start: string | null // 'YYYY-MM-DD'
  apply_end: string | null // 'YYYY-MM-DD' 또는 'YYYY-MM-DDTHH:MM'(한국 시각)
  posted_at: string | null
  closed: boolean
  views: number
  saved_count: number
  saved: boolean
  notify: boolean | null
  verdict: 'ok' | 'no' | 'need_info' | 'check'
  reason: string | null
}

// programs 6-8절 GET /api/me/plans. 마감을 모르면 bar_start·bar_end가 둘 다 null이다.
export type PlanProgram = {
  id: number
  title: string
  category: string | null
  bar_start: string | null // 모집 시작일, 없으면 마감 3일 전('YYYY-MM-DD')
  bar_end: string | null // 마감('YYYY-MM-DD', 시각이 붙으면 'YYYY-MM-DDTHH:MM'일 수도 있다)
  closed: boolean
}

export type PlanTask = {
  program_id: number
  no: number
  date: string | null
  text: string
  done: boolean
  is_deadline: boolean
}

export type Plans = { programs: PlanProgram[]; tasks: PlanTask[] }
