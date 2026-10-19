import { toast } from '../components/Toast.tsx'
import { ApiError } from './client.ts'

// 저장하지 못하면 화면을 저장 전으로 되돌리고 이 글을 띄운다(base 6-1절). toastApiError(err, SAVE_FAILED)로 쓴다.
export const SAVE_FAILED = '저장하지 못했어요. 다시 시도해 주세요'

let unauthorized: (() => void) | undefined

// shell이 로그인 화면으로 보내는 함수를 맡긴다(shell 4-2절). loader 안의 401은 shell의 guard가 맡는다.
export function onUnauthorized(fn: () => void) {
  unauthorized = fn
}

// 화면이 자기 명세의 code 표로 먼저 고르고(예: 502 mail_failed), 고르지 않은 오류만 여기로 넘긴다(base 6-1절).
// text를 주면 401 not_logged_in 말고는 모두 그 글을 띄운다.
// 422의 detail에는 보낸 값(input)이 들어 있으므로 console이나 수집 도구로 찍지 않는다.
export function toastApiError(err: unknown, text?: string) {
  // ApiError가 아니면 코드 실수라 토스트로 감추지 않는다.
  if (!(err instanceof ApiError)) throw err
  if (err.status === 401 && err.code === 'not_logged_in') {
    unauthorized?.()
    return
  }
  if (text) toast(text)
  else if (err.status === 0 || err.status >= 500) toast('연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요')
  else if (err.status === 422) toast('입력한 값을 확인해 주세요')
  else toast('요청을 처리하지 못했어요. 다시 시도해 주세요')
}
