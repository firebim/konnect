import { toast } from '../components/Toast.tsx'
import { ApiError } from './client.ts'

// 저장하지 못하면 화면을 저장 전으로 되돌리고 이 글을 띄운다(base 6-1절).
export const SAVE_FAILED = '저장하지 못했어요. 다시 시도해 주세요'

// 화면이 자기 명세의 code 표로 먼저 고르고(예: 502 mail_failed), 고르지 않은 오류만 여기로 넘긴다(base 6-1절).
// 401 not_logged_in은 토스트 없이 둔다. /login으로 옮기는 일은 client.ts가 한다(F7).
// 422의 detail에는 보낸 값(input)이 들어 있으므로 console이나 수집 도구로 찍지 않는다.
export function toastApiError(err: unknown) {
  // ApiError가 아니면 코드 실수라 토스트로 감추지 않는다.
  if (!(err instanceof ApiError)) throw err
  if (err.status === 401 && err.code === 'not_logged_in') return
  if (err.status === 0 || err.status >= 500) toast('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')
  else if (err.status === 422) toast('입력한 값을 확인해 주세요')
  else toast('요청을 처리하지 못했어요. 다시 시도해 주세요')
}
