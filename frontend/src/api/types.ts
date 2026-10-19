// 주고받는 데이터 모양. 서버가 생기기 전에는 각 모듈 명세 6절의 칸 이름대로 손으로 더한다(base 6-3절).

// programs 6-2절 GET /api/programs
export type ProgramList = { profile_ready: boolean; items: ProgramItem[] }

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
