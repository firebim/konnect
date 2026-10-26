import type { LangType } from '../../api/types.ts'
import { today } from '../../lib/date.ts'

// 내 정보 칸의 값 검사(account 4-6절). 맞으면 null, 틀리면 칸 아래에 보일 빨간 안내다(3-10절).
// 글자로 적는 칸만 검사한다. 칩·고르기·'−'·'+'는 범위 안의 값만 고를 수 있다.
// 재학생 입학년도는 고르기지만, 아직 안 골랐거나 범위 밖인 값으로 시작하기·완료가 눌리지 않게 여기서도 검사한다.
// 안내 문장은 3-10절의 예(입학년도) 말고는 (제안)이다.

// '올해'는 한국 시간이다.
export const thisYear = (): number => +today().slice(0, 4)

// 0으로 시작하지 않는 정수(0 하나는 된다)
const int = (v: string, min: number, max: number): boolean => /^(0|[1-9]\d*)$/.test(v) && +v >= min && +v <= max

// 평균 학점·직전 학기 이수학점은 비우면 입력 안 함이다.
export const check = {
  name: (v: string): string | null => {
    const n = v.trim()
    return !n ? '이름을 적어 주세요' : n.length > 20 ? '이름은 20자까지 적어 주세요' : null
  },
  // 온보딩의 몇 학기 차. semester_now로 1~8을 그대로 보내고, 서버가 1을 빼 이수 학기로 둔다(6-6절).
  semesterNow: (v: string): string | null => (int(v, 1, 8) ? null : '1학기부터 8학기까지 적어 주세요'),
  admYear: (v: string): string | null =>
    int(v, 1990, thisYear()) ? null : '1990년부터 올해까지 네 자리로 적어 주세요',
  gpa: (v: string): string | null =>
    !v || (/^\d(\.\d{1,2})?$/.test(v) && +v <= 4.5) ? null : '0.00부터 4.50까지, 소수 둘째 자리까지 적어 주세요',
  credits: (v: string): string | null => (!v || int(v, 0, 30) ? null : '0학점부터 30학점까지 적어 주세요'),
  // 경력에서 '기타'를 고른 업종·직무의 글자 칸. 이름처럼 앞뒤 공백을 빼고 센다.
  etc: (v: string): string | null => {
    const n = v.trim().length
    return n >= 1 && n <= 30 ? null : '1자부터 30자까지 적어 주세요'
  },
}

// 어학 성적. 종류를 골랐으면 점수를 비울 수 없다. IELTS·OPIc은 고르기라 고른 값은 늘 범위 안이다.
const LANG_RANGE = { TOEIC: [10, 990], 'TOEFL iBT': [0, 120], 'TOEIC Speaking': [0, 200] } as const

export function checkLang(type: LangType, v: string): string | null {
  if (type === 'IELTS') return v ? null : '밴드를 골라 주세요'
  if (type === 'OPIc') return v ? null : '등급을 골라 주세요'
  const [min, max] = LANG_RANGE[type]
  return int(v, min, max) ? null : `${min}점부터 ${max}점까지 적어 주세요`
}
